"""Import 26 external press mentions («СМИ о нас») into `/o-nas/smi/` as dedicated
redirect-publications (`entity/publication_wrapper/redirect-url` characteristic),
replacing the legacy gallery dump on `Page("/o-nas/smi/")` with the `bluebird-smi` DataMart.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.dateparse import parse_datetime
from filer.models import File as FilerFile, Folder, Image as FilerImage
from PIL import Image as PilImage

from edw_publisher.blocks import registry as block_registry
from edw_publisher.knowledge.indexer import index_entity
from edw_publisher.knowledge.signals import suspend_knowledge_signals
from edw_publisher.wordpress_importer import (
    FilerMediaImporter,
    WordPressClient,
    register_legacy_redirect,
)

from bluebird.models import ContentBlock, DataMart, EntityFile, EntityImage, Page, Publication, Term


DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "smi_publications.json"


class Command(BaseCommand):
    help = "Импортировать публикации СМИ о «Синей птице» как редирект-публикации и переключить /o-nas/smi/ на витрину bluebird-smi."

    def add_arguments(self, parser):
        parser.add_argument("--wp-url", default="https://autism31.ru", help="Исходный WP сайт для загрузки оригиналов обложек")
        parser.add_argument("--cache-dir", default="", help="Папка кэша import_wordpress (.wp_cache)")
        parser.add_argument("--skip-network", action="store_true", help="Не обращаться к внешнему сайту по сети")
        parser.add_argument(
            "--generate-placeholder-images",
            action="store_true",
            help="Генерировать синтетические обложки в автотестах при отсутствии файлов в Filer",
        )
        parser.add_argument("--skip-rag", action="store_true", help="Пропустить переиндексацию Hybrid RAG (для быстрых тестов)")

    def _ensure_taxonomy_and_datamart(self) -> tuple[Term | None, Term, Term, DataMart]:
        Publication.ensure_redirect_url_term()

        ent_root, _ = Term.objects.get_or_create(
            slug="entity", parent=None, defaults={"name": "Объект", "semantic_rule": Term.OR_RULE, "active": True}
        )
        pub_ent_term = Term.objects.filter(path__in=["entity/publication_wrapper/publication", "entity/publication"]).first()
        if pub_ent_term is None:
            pub_ent_term, _ = Term.objects.get_or_create(
                slug="publication",
                parent=ent_root,
                defaults={"name": "Публикация", "semantic_rule": Term.OR_RULE, "active": True},
            )

        orig_root, _ = Term.objects.get_or_create(
            slug="publication-origin",
            parent=None,
            defaults={"name": "Источник материала", "semantic_rule": Term.XOR_RULE, "active": True},
        )
        press_origin, _ = Term.objects.get_or_create(
            slug="press-mention",
            parent=orig_root,
            defaults={
                "name": "СМИ о «Синей птице»",
                "description": "Телесюжеты, репортажи, интервью и публикации региональных и федеральных СМИ о деятельности БРОО «Синяя птица».",
                "semantic_rule": Term.OR_RULE,
                "active": True,
            },
        )

        genre_root, _ = Term.objects.get_or_create(
            slug="publication-genre",
            parent=None,
            defaults={"name": "Тип материала", "semantic_rule": Term.OR_RULE, "active": True},
        )
        media_genre, _ = Term.objects.get_or_create(
            slug="media-mention",
            parent=genre_root,
            defaults={
                "name": "СМИ о нас",
                "description": "Публикации, телесюжеты и репортажи внешних изданий о работе семейного центра «Синяя птица».",
                "semantic_rule": Term.OR_RULE,
                "active": True,
            },
        )

        dm_smi, _ = DataMart.objects.update_or_create(
            slug="bluebird-smi",
            defaults={
                "name": "СМИ о «Синей птице»",
                "active": True,
                "view_component": "tile",
                "ordering": "-published_at",
                "view_class": "ex-catalog-grid-3-col",
                "limit": 12,
            },
        )
        dm_terms = [media_genre.pk]
        if pub_ent_term is not None:
            dm_terms.append(pub_ent_term.pk)
        dm_smi.terms.set(dm_terms)

        return pub_ent_term, press_origin, media_genre, dm_smi

    def _resolve_cover_image(
        self,
        item: dict[str, Any],
        media_imp: FilerMediaImporter,
        folder: Folder,
        reg_file_cb,
        skip_net: bool,
        placeholder: bool,
    ) -> FilerImage | None:
        img_url = str(item.get("image_url") or "").strip()
        if img_url and not skip_net:
            imp = media_imp.import_url(img_url, title=item["title"], register_redirect_cb=reg_file_cb)
            if imp and imp[1]:
                found = FilerImage.objects.filter(pk=imp[0]).first()
                if found is not None:
                    return found

        # Fallback 1: Match already-imported FilerImage by filename or Elementor stem
        candidates: list[str] = []
        if img_url:
            raw_fn = img_url.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            if raw_fn:
                candidates.append(raw_fn)
        stem = str(item.get("thumb_stem") or "").strip()
        if stem:
            candidates.append(stem)

        for cand in candidates:
            existing = FilerImage.objects.filter(original_filename__icontains=cand).order_by("-_width", "-pk").first()
            if existing is not None:
                return existing

        # Fallback 2: Synthetic placeholder for offline CI tests
        if placeholder:
            fname = f"{item['key']}.webp"
            existing_ph = FilerImage.objects.filter(folder=folder, original_filename=fname).first()
            if existing_ph is not None:
                return existing_ph
            buf = io.BytesIO()
            PilImage.new("RGB", (640, 480), (31, 44, 156)).save(buf, format="WEBP")
            return FilerImage.objects.create(
                folder=folder,
                original_filename=fname,
                name=item["title"][:120],
                file=ContentFile(buf.getvalue(), name=fname),
            )
        return None

    def _resolve_target_url(
        self,
        item: dict[str, Any],
        media_imp: FilerMediaImporter,
        folder: Folder,
        reg_file_cb,
        skip_net: bool,
        placeholder: bool,
    ) -> tuple[str, FilerFile | None]:
        direct = str(item.get("redirect_url") or "").strip()
        if direct:
            return Publication.normalize_redirect_url(direct, strict=True), None

        pdf_wp_url = str(item.get("filer_pdf_wp_url") or "").strip()
        pdf_match = str(item.get("filer_pdf_match") or "").strip()

        existing_pdf = None
        if pdf_match:
            existing_pdf = FilerFile.objects.filter(original_filename__icontains=pdf_match).order_by("-pk").first()

        if existing_pdf is None and pdf_wp_url and not skip_net:
            imp = media_imp.import_url(pdf_wp_url, title=item["title"], register_redirect_cb=reg_file_cb)
            if imp:
                existing_pdf = FilerFile.objects.filter(pk=imp[0]).first()

        if existing_pdf is None and placeholder:
            fname = "belgorodskaya-pravda-02.04.26-1.pdf"
            existing_pdf = FilerFile.objects.filter(folder=folder, original_filename=fname).first()
            if existing_pdf is None:
                existing_pdf = FilerFile.objects.create(
                    folder=folder,
                    original_filename=fname,
                    name=item["title"][:120],
                    file=ContentFile(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n", name=fname),
                )

        if existing_pdf is not None:
            if pdf_wp_url:
                register_legacy_redirect(pdf_wp_url, target_file_id=existing_pdf.pk, note="SMI PDF article")
            return existing_pdf.url, existing_pdf

        return Publication.normalize_redirect_url(pdf_wp_url, strict=True), None

    def handle(self, *args, **opts):
        dataset = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        wp_url = str(opts["wp_url"]).rstrip("/")
        cache_dir = str(opts.get("cache_dir") or "")
        skip_net = bool(opts.get("skip_network"))
        placeholder = bool(opts.get("generate_placeholder_images"))
        skip_rag = bool(opts.get("skip_rag"))

        api_cache = str(Path(cache_dir) / "wp_api") if cache_dir else ""
        media_cache = str(Path(cache_dir) / "wp_media") if cache_dir else ""
        wp_client = WordPressClient(wp_url, cache_dir=api_cache)
        media_imp = FilerMediaImporter(
            wp_client,
            media_cache_dir=media_cache,
            folder_name="СМИ о нас",
            skip_download=skip_net,
        )
        smi_folder, _ = Folder.objects.get_or_create(name="СМИ о нас")

        def _reg_file_redir(old_p: str, fid: int) -> None:
            register_legacy_redirect(old_p, target_file_id=fid, note="Bluebird SMI media")

        imported_pubs: list[Publication] = []
        section_path = dataset.get("section_path") or "/o-nas/smi/"

        with suspend_knowledge_signals(), transaction.atomic():
            pub_ent_term, press_origin, media_genre, dm_smi = self._ensure_taxonomy_and_datamart()

            for item in dataset["items"]:
                legacy_key = f"smi://{item['key']}"
                pub_dt = parse_datetime(item["published_at"])
                target_url, attached_pdf = self._resolve_target_url(
                    item, media_imp, smi_folder, _reg_file_redir, skip_net, placeholder
                )
                cover_img = self._resolve_cover_image(item, media_imp, smi_folder, _reg_file_redir, skip_net, placeholder)

                pub = Publication.objects.filter(legacy_url=legacy_key).first()
                if pub is None:
                    pub = Publication(legacy_url=legacy_key)

                pub.title = item["title"]
                pub.subtitle = item["outlet"]
                pub.lead = item["lead"]
                pub.geo_summary = item["lead"]
                pub.section_path = section_path
                pub.status = "published"
                pub.published_at = pub_dt
                pub.origin_source = "legacy_wp"
                pub.layout_key = "news"
                pub.active = True
                pub.full_clean()
                pub.save()

                pub.set_redirect_url(target_url)

                term_ids = [press_origin.pk, media_genre.pk]
                if pub_ent_term is not None:
                    term_ids.append(pub_ent_term.pk)
                pub.terms.add(*term_ids)
                # Ensure year/month/day & FSM state terms sync cleanly with published_at
                pub.save(force_validate_terms=True)

                if cover_img is not None:
                    EntityImage.objects.filter(entity=pub).exclude(image=cover_img).delete()
                    EntityImage.objects.update_or_create(
                        entity=pub,
                        image=cover_img,
                        defaults={"order": 0},
                    )
                if attached_pdf is not None:
                    EntityFile.objects.update_or_create(
                        entity=pub,
                        file=attached_pdf,
                        defaults={"order": 0},
                    )

                imported_pubs.append(pub)

            # Ensure Page('/o-nas/smi/') exists and embeds bluebird-smi DataMart instead of the old gallery
            o_nas = Page.objects.filter(path="/o-nas/").first()
            smi_page = Page.objects.filter(path=section_path).first()
            if smi_page is None:
                smi_page = Page(
                    slug="smi",
                    parent=o_nas,
                    title="СМИ о нас",
                    menu_title="СМИ о нас",
                    lead="Телесюжеты, репортажи, интервью и публикации региональных и федеральных изданий о проектах, педагогах и подопечных «Синей птицы».",
                    position=30,
                    in_navigation=True,
                    is_published=True,
                    active=True,
                )
                smi_page.full_clean()
                smi_page.save()
            else:
                if not (smi_page.lead or "").strip():
                    smi_page.lead = (
                        "Телесюжеты, репортажи, интервью и публикации региональных и федеральных изданий "
                        "о проектах, педагогах и подопечных «Синей птицы»."
                    )
                smi_page.is_published = True
                smi_page.active = True
                smi_page.save(update_fields=["lead", "is_published", "active"])

            ContentBlock.objects.filter(entity=smi_page).delete()
            ContentBlock.objects.create(
                entity=smi_page,
                position=0,
                block_type="datamart_embed",
                data=block_registry.validate(
                    "datamart_embed",
                    {
                        "data_mart_id": dm_smi.pk,
                        "title": "Публикации и репортажи СМИ о «Синей птице»",
                        "limit": 12,
                        "view": "tile",
                        "template_name": "data_mart_no_tree",
                        "show_tree": False,
                        "date_filter": "toolbar",
                        "date_label": "Период публикаций в СМИ",
                    },
                ),
            )
            register_legacy_redirect("/sinyaya-pticza-eto/smi/", target_url=smi_page.path, note="SMI section")

        Term.objects.rebuild()
        try:
            from edw.admin.modern import invalidate_edw_caches

            invalidate_edw_caches()
        except Exception:
            pass

        if not skip_rag:
            for pub in imported_pubs:
                try:
                    index_entity(pub)
                except Exception:
                    pass
            try:
                index_entity(smi_page)
            except Exception:
                pass

        self.stdout.write(
            self.style.SUCCESS(
                f"[import_smi_publications] Импортировано редирект-публикаций СМИ: {len(imported_pubs)} "
                f"(витрина {dm_smi.slug} подключена на {smi_page.path})."
            )
        )
