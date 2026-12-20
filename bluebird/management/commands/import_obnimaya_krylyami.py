"""Rebuild Publication(pk=40) «Фотопроект "Обнимая крыльями"» (/proekty/40.html)
from its 29-page anniversary PDF album into a full editorial longread with 27 studio
portraits in django-filer, interactive showcase gallery, 27 paired child & specialist
chapters (cross-linked via data-entity-ref to live Person profiles), authors' word,
EntityImage cover for DataMart cards, and clean cross-link from /news/84.html.
"""
from __future__ import annotations

import html
import io
import json
from pathlib import Path
from typing import Any

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from filer.models import File as FilerFile, Folder, Image as FilerImage
from PIL import Image as PilImage

from edw.models.term import TermModel as Term
from edw_publisher.knowledge.indexer import index_entity
from edw_publisher.knowledge.signals import suspend_knowledge_signals

from bluebird.models import ContentBlock, DataMart, EntityImage, LegacyRedirect, Page, Person, Publication


DATA_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "obnimaya_krylyami.json"


def _render_paragraphs(paras: list[str]) -> str:
    out: list[str] = []
    for raw in paras:
        lines = [html.escape(ln.strip()) for ln in raw.splitlines() if ln.strip()]
        if not lines:
            continue
        out.append("<p>" + "<br>".join(lines) + "</p>")
    return "\n".join(out)


class Command(BaseCommand):
    help = "Rebuild /proekty/40.html («Фотопроект 'Обнимая крыльями'») into a full editorial page with 27 paired stories."

    def add_arguments(self, parser):
        parser.add_argument(
            "--photos-dir",
            default="",
            help="Directory containing obnimaya-krylyami-01.webp .. obnimaya-krylyami-27.webp",
        )
        parser.add_argument(
            "--generate-placeholder-photos",
            action="store_true",
            help="Generate lightweight synthetic WebP frames when photos-dir is omitted (for CI/unit tests).",
        )
        parser.add_argument(
            "--skip-rag",
            action="store_true",
            help="Skip ONNX Hybrid RAG chunk re-indexing (useful in unit tests).",
        )

    def _ensure_photo(self, folder: Folder, filename: str, photos_dir: Path | None, placeholder: bool) -> FilerImage | None:
        existing = FilerImage.objects.filter(folder=folder, original_filename=filename).order_by("-pk").first()
        raw_bytes: bytes | None = None
        if photos_dir and (photos_dir / filename).is_file():
            raw_bytes = (photos_dir / filename).read_bytes()
        elif existing is not None:
            return existing
        elif placeholder:
            buf = io.BytesIO()
            PilImage.new("RGB", (800, 600), (32, 44, 156)).save(buf, format="WEBP")
            raw_bytes = buf.getvalue()
        if raw_bytes is None:
            return existing

        if existing is not None:
            try:
                if existing.size == len(raw_bytes):
                    return existing
            except Exception:
                pass
            existing.file.save(filename, ContentFile(raw_bytes), save=True)
            return existing

        return FilerImage.objects.create(
            folder=folder,
            original_filename=filename,
            name=filename.rsplit(".", 1)[0],
            file=ContentFile(raw_bytes, name=filename),
        )

    def handle(self, *args, **options):
        dataset: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        photos_dir_opt = (options.get("photos_dir") or "").strip()
        photos_dir = Path(photos_dir_opt) if photos_dir_opt else None
        placeholder = bool(options.get("generate_placeholder_photos"))

        folder, _ = Folder.objects.get_or_create(name="Фотопроект «Обнимая крыльями»")

        # Map person slug -> Person pk for live <a data-entity-ref="ID"> cross-links
        person_by_slug: dict[str, int] = {
            p.slug: p.pk
            for p in Person.objects.filter(active=True, is_published=True)
        }

        with suspend_knowledge_signals(), transaction.atomic():
            pub = Publication.objects.filter(pk=40).first()
            if pub is None:
                pub = Publication.objects.filter(
                    title__icontains="Обнимая крыльями",
                    section_path__startswith="/proekty",
                ).first()
            if pub is None:
                pub = Publication.objects.create(
                    title=dataset["title"],
                    section_path="/proekty/",
                    status="published",
                    active=True,
                )

            # Preserve existing PDF attachment file_id if present
            pdf_file_id: int | None = None
            for b in ContentBlock.objects.filter(entity_id=pub.pk, block_type="file_attachments"):
                for it in (b.data or {}).get("items") or []:
                    if it.get("file_id") and FilerFile.objects.filter(pk=it["file_id"]).exists():
                        pdf_file_id = int(it["file_id"])
                        break
            if pdf_file_id is None:
                cand_pdf = FilerFile.objects.filter(original_filename__icontains="obnimaya-krylyami").first()
                if cand_pdf:
                    pdf_file_id = cand_pdf.pk

            # Ensure Publication belongs to bluebird-projects DataMart terms if DataMart exists
            dm = DataMart.objects.filter(slug="bluebird-projects").first()
            if dm is not None and dm.active_terms_ids:
                existing_tids = set(pub.terms.values_list("id", flat=True))
                missing_tids = [tid for tid in dm.active_terms_ids if tid not in existing_tids]
                if missing_tids:
                    pub.terms.add(*missing_tids)

            # Upload/resolve 27 studio photographs
            story_images: dict[int, FilerImage] = {}
            for st in dataset["stories"]:
                idx = int(st["idx"])
                im = self._ensure_photo(folder, st["photo"], photos_dir, placeholder)
                if im is not None:
                    story_images[idx] = im

            cover_img = story_images.get(1)
            pub.title = dataset["title"]
            pub.lead = dataset["lead"]
            pub.geo_summary = dataset["geo_summary"]
            pub.key_facts = dataset["key_facts"]
            pub.meta_description = dataset["lead"][:250]
            if cover_img is not None:
                try:
                    pub.og_image_path = cover_img.url
                except Exception:
                    pass
            pub.save()

            if cover_img is not None:
                EntityImage.objects.filter(entity=pub).exclude(image=cover_img).delete()
                EntityImage.objects.update_or_create(
                    entity=pub,
                    image=cover_img,
                    defaults={"order": 0},
                )

            # Assemble typed ContentBlocks
            blocks_payload: list[tuple[str, dict[str, Any]]] = []

            # 1. Key project numbers (metrics_kpi)
            blocks_payload.append((
                "metrics_kpi",
                {
                    "title": "Фотопроект в цифрах",
                    "items": [
                        {"value": "10", "unit": "лет", "label": "юбилей БРОО «Синяя птица», к которому создан проект", "note": ""},
                        {"value": "27", "unit": "историй", "label": "парных портретов воспитанников и сотрудников центра", "note": ""},
                        {"value": "54", "unit": "героя", "label": "дети, подростки, педагоги, психологи, логопеды и мастера", "note": ""},
                        {"value": "29", "unit": "полос", "label": "полный печатный фотоальбом ИД «Мир Белогорья»", "note": ""},
                    ],
                },
            ))

            # 2. Opening Manifesto + 27-pair quick navigation chips
            toc_chips: list[str] = []
            for st in dataset["stories"]:
                idx = int(st["idx"])
                c_short = html.escape(st["child_name"])
                s_short = html.escape(st["staff_name"])
                toc_chips.append(
                    f'<a class="bb-wings-toc__chip" href="#pair-{idx:02d}">'
                    f"<strong>{idx:02d}</strong> {c_short} · {s_short}</a>"
                )
            intro_html = (
                '<div class="bb-wings-manifesto">\n'
                + _render_paragraphs(dataset["intro_paragraphs"])
                + "\n</div>\n"
                + '<nav class="bb-wings-toc" aria-label="Герои фотопроекта">\n'
                + '<h2 class="bb-wings-toc__title">Все 27 историй детей и сотрудников — быстрый переход</h2>\n'
                + '<div class="bb-wings-toc__grid">'
                + "".join(toc_chips)
                + "</div>\n</nav>"
            )
            blocks_payload.append(("rich_text", {"html": intro_html}))

            # 3. Interactive Overview Showcase Gallery of all 27 studio portraits
            if story_images:
                gal_items = []
                for st in dataset["stories"]:
                    idx = int(st["idx"])
                    im = story_images.get(idx)
                    if im is None:
                        continue
                    pair_label = f"{st['child_name']} ({st['child_age']}) и {st['staff_name']} ({st['staff_role']})"
                    gal_items.append({
                        "file_id": im.pk,
                        "caption": pair_label,
                        "author": "Павел Колядин",
                        "alt": f"{st['child_name']} и {st['staff_name']} — фотопроект Обнимая крыльями",
                    })
                if gal_items:
                    blocks_payload.append((
                        "gallery",
                        {
                            "title": "Фотовыставка «Обнимая крыльями» — все 27 портретов",
                            "layout": "showcase",
                            "items": gal_items,
                        },
                    ))

            # 4. All 27 paired documentary chapters (Child story -> Studio Portrait figure -> Staff story)
            for st in dataset["stories"]:
                idx = int(st["idx"])
                c_name_esc = html.escape(st["child_name"])
                c_age_esc = html.escape(st["child_age"])
                s_name_esc = html.escape(st["staff_name"])
                s_role_esc = html.escape(st["staff_role"])

                child_html = (
                    f'<div class="bb-wings-chapter-head" id="pair-{idx:02d}">'
                    f'<span class="bb-wings-chapter-num">История {idx:02d} из 27</span>'
                    f"</div>\n"
                    f'<div class="bb-wings-voice bb-wings-voice--child">'
                    f'<div class="bb-wings-voice__head">'
                    f'<h2 class="bb-wings-voice__name">{c_name_esc}</h2>'
                    f'<span class="bb-wings-voice__meta">{c_age_esc}</span>'
                    f"</div>\n"
                    f"{_render_paragraphs(st['child_paras'])}"
                    f"</div>"
                )
                blocks_payload.append(("rich_text", {"html": child_html}))

                im = story_images.get(idx)
                if im is not None:
                    blocks_payload.append((
                        "figure",
                        {
                            "file_id": im.pk,
                            "align": "wide",
                            "caption": f"{st['child_name']} и {st['staff_name']}",
                            "author": "Павел Колядин",
                            "alt": f"{st['child_name']} и {st['staff_name']}",
                        },
                    ))

                person_pk = person_by_slug.get(st.get("staff_person_slug") or "")
                if person_pk:
                    staff_heading = f'<a data-entity-ref="{person_pk}">{s_name_esc}</a>'
                else:
                    staff_heading = s_name_esc

                staff_html = (
                    f'<div class="bb-wings-voice bb-wings-voice--staff">'
                    f'<div class="bb-wings-voice__head">'
                    f'<h3 class="bb-wings-voice__name">{staff_heading}</h3>'
                    f'<span class="bb-wings-voice__meta">{s_role_esc}</span>'
                    f"</div>\n"
                    f"{_render_paragraphs(st['staff_paras'])}"
                    f"</div>"
                )
                blocks_payload.append(("rich_text", {"html": staff_html}))

            # 5. Authors' word (Page 2 of the PDF)
            author_cards: list[str] = []
            for au in dataset["authors"]:
                author_cards.append(
                    '<div class="bb-wings-author-card">'
                    f"<h3>{html.escape(au['name'])}</h3>"
                    f'<div class="bb-wings-author-role">{html.escape(au["role"])}</div>'
                    f"{_render_paragraphs(au['paragraphs'])}"
                    "</div>"
                )
            authors_html = (
                "<h2>Слово авторов фотопроекта</h2>\n"
                '<p>Над юбилейным фотопроектом «Обнимая крыльями» к 10-летию «Синей птицы» работала редакционная команда ИД «Мир Белогорья».</p>\n'
                '<div class="bb-wings-authors">'
                + "\n".join(author_cards)
                + "</div>"
            )
            blocks_payload.append(("rich_text", {"html": authors_html}))

            # 6. Original downloadable 29-page PDF album
            if pdf_file_id is not None:
                blocks_payload.append((
                    "file_attachments",
                    {
                        "title": "Печатная версия фотоальбома",
                        "items": [
                            {
                                "file_id": pdf_file_id,
                                "title": "Фотоальбом «Обнимая крыльями» — полная печатная вёрстка к 10-летию БРОО «Синяя птица» (29 полос)",
                                "description": "Оригинальный иллюстрированный PDF-альбом, подготовленный совместно с ИД «Мир Белогорья».",
                            }
                        ],
                    },
                ))

            ContentBlock.objects.filter(entity_id=pub.pk).delete()
            for pos, (btype, bdata) in enumerate(blocks_payload):
                ContentBlock.objects.create(
                    entity=pub,
                    position=pos,
                    block_type=btype,
                    data=bdata,
                )

            # Promote «Фотопроект "Обнимая крыльями"» to a first-class special-project Page
            # (/proekty/obnimaya-krylyami/) under /proekty/ right alongside «Спасибо за тебя» (/proekty/spasibo/)
            proekty_parent = Page.objects.filter(path="/proekty/").first()
            wings_page: Page | None = None
            if proekty_parent is not None:
                Page.objects.filter(path="/proekty/spasibo/").exclude(position=10).update(position=10)
                wings_page = Page.objects.filter(path="/proekty/obnimaya-krylyami/").first()
                if wings_page is None:
                    wings_page = Page(parent=proekty_parent, slug="obnimaya-krylyami")
                wings_page.parent = proekty_parent
                wings_page.slug = "obnimaya-krylyami"
                wings_page.title = dataset["title"]
                wings_page.menu_title = dataset["title"]
                wings_page.position = 20
                wings_page.in_navigation = True
                wings_page.in_sitemaps = True
                wings_page.is_published = True
                wings_page.active = True
                wings_page.lead = dataset["lead"]
                wings_page.geo_summary = dataset["geo_summary"]
                wings_page.key_facts = dataset["key_facts"]
                wings_page.meta_description = dataset["lead"][:250]
                wings_page.save()

                page_term = Term.objects.filter(path="entity/page").first()
                if page_term is not None and not wings_page.terms.filter(pk=page_term.pk).exists():
                    wings_page.terms.add(page_term)

                if cover_img is not None:
                    EntityImage.objects.filter(entity=wings_page).exclude(image=cover_img).delete()
                    EntityImage.objects.update_or_create(
                        entity=wings_page,
                        image=cover_img,
                        defaults={"order": 0},
                    )

                ContentBlock.objects.filter(entity_id=wings_page.pk).delete()
                for pos, (btype, bdata) in enumerate(blocks_payload):
                    ContentBlock.objects.create(
                        entity=wings_page,
                        position=pos,
                        block_type=btype,
                        data=bdata,
                    )

                for old_p in ("/fotoproekty/fotoproekt-obnimaya-krylyami/", "/fotoproekty/obnimaya-krylyami/"):
                    LegacyRedirect.objects.update_or_create(
                        old_path=old_p,
                        defaults={
                            "target_entity": wings_page,
                            "target_url": "",
                            "http_status": 301,
                            "is_active": True,
                            "note": "Фотопроект «Обнимая крыльями»",
                        },
                    )

            target_ref_pk = wings_page.pk if wings_page is not None else pub.pk

            # Clean companion news post Publication(pk=84) if present so it cross-links cleanly to the special project
            pub84 = Publication.objects.filter(pk=84).first()
            if pub84 is not None:
                rt84 = ContentBlock.objects.filter(entity_id=84, block_type="rich_text").order_by("position").first()
                if rt84 is not None:
                    rt84.data = {
                        "html": (
                            "<p>Апрель — месяц информирования об аутизме. Время говорить о тех, кто часто остаётся неуслышанным.</p>\n"
                            f'<p>Мы делимся юбилейным <a data-entity-ref="{target_ref_pk}">фотопроектом «Обнимая крыльями»</a>, '
                            "который подготовила к 10-летию нашей организации команда ИД «Мир Белогорья» "
                            "(корреспонденты Анастасия Состина и Оксана Придворева, фотокорреспондент Павел Колядин).</p>\n"
                            "<p>В кадрах есть всё — эмоции, таланты, дружба и маленькие ежедневные победы. "
                            "Каждый ребёнок может быть собой, если взрослые умеют главное: принимать, поддерживать и верить.</p>\n"
                            "<p>«Обнимая крыльями» — не просто фотографии: к каждому из 27 портретов написана живая история ребёнка и сотрудника центра. "
                            "Здесь нет случайных людей — здесь огромный труд и стремление, когда «не получается» превращается в «я смог»!</p>\n"
                            f'<p><a data-entity-ref="{target_ref_pk}">Читать все 27 историй фотопроекта «Обнимая крыльями» →</a> · '
                            '<a href="/help/">Поддержать программы центра →</a></p>'
                        )
                    }
                    rt84.save(update_fields=["data"])

        # Re-index updated entities in Hybrid RAG in a single batch
        if not options.get("skip_rag"):
            try:
                index_entity(pub)
                if wings_page is not None:
                    index_entity(wings_page)
                if pub84 is not None:
                    index_entity(pub84)
            except Exception as exc:
                self.stderr.write(f"[import_obnimaya_krylyami] RAG index skipped: {exc}")

        self.stdout.write(
            self.style.SUCCESS(
                f"[import_obnimaya_krylyami] Готово: pub={pub.pk} ({pub.get_detail_url()}), "
                f"фото={len(story_images)}, блоков={len(blocks_payload)}."
            )
        )
