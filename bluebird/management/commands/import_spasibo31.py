"""Import all 9 heroine Person profiles, full-res Filer photos, reorganized /proekty/spasibo/ page,
and 301 decommissioning redirects from https://spasibo31.ru/ into БРОО «Синяя птица» (autism31-site).
"""
from __future__ import annotations

import hashlib
import html
import re
import ssl
import urllib.request
from typing import Any

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from filer.models import Folder, Image as FilerImage

from edw_publisher.blocks import registry as block_registry
from edw_publisher.knowledge.indexer import delete_entity_chunks, index_entity
from edw_publisher.knowledge.signals import suspend_knowledge_signals
from edw_publisher.wordpress_importer import register_legacy_redirect

from bluebird.models import ContentBlock, DataMart, LegacyRedirect, LayoutTemplate, Page, Person, Publication, Term

SPASIBO31_BASE = "https://spasibo31.ru"

# Ordered heroines as featured on https://spasibo31.ru/
HEROINES: list[dict[str, Any]] = [
    {
        "code": "888",
        "name": "Виктория Корбан",
        "base_slug": "viktoriya-korban",
        "portrait_path": "/media/filer_public/12/5a/125a1eb5-b27f-46c7-b4e2-9c2a6ae15b1d/20190221-viktoriia-k_kvadrat.jpg",
        "fallback_facts": ["Директор логистической фирмы", "Организатор паб-квизов", "Мама Маши и Миши"],
        "fallback_quote": "«Самое важное — перестать ждать исцеления и начать жить сегодня. Ты не воюешь с болезнью, а учишься идти по жизни с ней за руку»",
    },
    {
        "code": "886",
        "name": "Ольга Димченко",
        "base_slug": "olga-dimchenko",
        "portrait_path": "/media/filer_public/89/68/89688656-a5ec-4fb6-83ac-2bfbd52aec6c/olga.jpg",
        "fallback_facts": ["Директор благотворительной организации «Синяя птица»", "Программист", "Мама Даниила"],
        "fallback_quote": "«Мир мамы не должен заключаться только в ребёнке. Только та мама, которая удовлетворена собой, может вдохновлять и давать силы своему малышу»",
    },
    {
        "code": "881",
        "name": "Галина Выродова",
        "base_slug": "galina-vyrodova",
        "portrait_path": "/media/filer_public/2b/dc/2bdcf319-18ab-4cae-9d79-640a927e42e4/galinaa.jpg",
        "fallback_facts": ["Главный бухгалтер", "Рукодельница", "Мама Сони, Маши и Оли"],
        "fallback_quote": "«Я сходила в парикмахерскую, достала красивую одежду из шкафа. Я много лет занималась только детьми, а сейчас пытаюсь напомнить себе о себе»",
    },
    {
        "code": "880",
        "name": "Виктория Запровская",
        "base_slug": "viktoriya-zaprovskaya",
        "portrait_path": "/media/filer_public/57/2c/572c26ad-284e-4ebf-93be-d90390b4f691/20190212-viktoriia2.jpg",
        "fallback_facts": ["Увлекается спортом", "Занимается саморазвитием", "Мама Сабрины и Глеба"],
        "fallback_quote": "«Если хотите поддержать человека, у которого ребёнок с инвалидностью — избавьте его от жалости и сочувствия. Просто будьте рядом и не давайте советов»",
    },
    {
        "code": "879",
        "name": "Галина Романюк",
        "base_slug": "galina-romanyuk",
        "portrait_path": "/media/filer_public/88/a5/88a5f009-d049-453b-b354-6ba9f2c0a53c/20190302-galinarkvadrat.jpg",
        "fallback_facts": ["Преподаватель математики и информатики", "Мама Артёма и Давида"],
        "fallback_quote": "«Говорят, что испытания даются человеку в соответствии с его силами. Это оказалось удивительно — открывать в себе не изведанный ранее ресурс»",
    },
    {
        "code": "878",
        "name": "Екатерина Немцева",
        "base_slug": "ekaterina-nemtseva",
        "portrait_path": "/media/filer_public/a3/d3/a3d39d41-e13a-4b0a-aefb-1787bd93d37a/ekaterina1kvadrat.jpg",
        "fallback_facts": ["Педагог-хореограф", "Знает четыре языка", "Мама Софии и Гордея"],
        "fallback_quote": "«Не жалейте себя за то, что вам дан особенный ребёнок. Только время, упорство и старание покажут, кто кем стал и в чём был замысел»",
    },
    {
        "code": "875",
        "name": "Людмила Шведова",
        "base_slug": "lyudmila-shvedova",
        "portrait_path": "/media/filer_public/78/a6/78a626ab-6cae-41e6-930d-ed27111bee45/20190212-liudmilaakvadrat.jpg",
        "fallback_facts": ["Соучредитель БРОО «Синяя птица»", "Психолог", "Мама Никифора и Матвея"],
        "fallback_quote": "«Любовь и право быть собой не нужно заслуживать. Каждый цельный, завершённый и достоин счастья и любви»",
    },
    {
        "code": "876",
        "name": "Владислава Мохорева",
        "base_slug": "vladislava-mokhoreva",
        "portrait_path": "/media/filer_public/cc/86/cc86bbc5-6b12-4082-bc19-3b8461c29100/20190219-vladislavakvadrat.jpg",
        "fallback_facts": ["Блогер, менеджер соцсетей БФ «Солнце в руках»", "Мама Вани и Ярослава"],
        "fallback_quote": "«У младшего шило в попе, у меня свои тараканы, а у старшего — лишняя хромосома. Все хороши, живём дальше»",
    },
    {
        "code": "872",
        "name": "Лариса Маркова",
        "base_slug": "larisa-markova",
        "portrait_path": "/media/filer_public/26/57/2657ef91-420e-42e2-8664-28d3d9e7e7b6/20190309-larisa.jpg",
        "fallback_facts": ["Путешественница", "Мама Ефима"],
        "fallback_quote": "«Мы с сыном очень привязаны друг к другу, но я понимаю, что ему нужно учиться быть самостоятельным и отрываться от родителей»",
    },
]

SPASIBO_MANIFESTO_HTML = (
    "<p>Каждая из этих женщин однажды столкнулась с вопросом «Как дальше жить?», когда было больно, страшно и одиноко. "
    "Но оказалось, что это только часть большого целого — в котором есть место спокойствию, счастью, профессии, "
    "творчеству, перспективам и любви. Однажды приходит ясность и появляется другой вопрос: «Для чего мне это?». "
    "И ответ тоже приходит.</p>"
    "<p>Чтобы стать сильной и научиться управлять своей жизнью. Найти своё главное дело. Стать добрее и помогать другим "
    "семьям. Узнать, что можешь гораздо больше, чем привыкла о себе думать. Быть любящей мамой и оставаться активной, "
    "успешной, свободной и счастливой.</p>"
    "<p>В каждой фотоистории отмечены две точки пути: первый снимок символизирует момент растерянности и страха перед "
    "диагнозом, а второй — время внутренней силы, радости за своего ребёнка и гордости от совместно пройденного маршрута. "
    "Этим женщинам не нужны жалость и сочувствие: в их жизни с особенным ребёнком нет драмы — это сложный, честный и "
    "благодарный путь.</p>"
)

SPASIBO_CREDITS_HTML = (
    '<div class="bb-spasibo-credits">'
    "<div>"
    "<h3>Команда спецпроекта</h3>"
    "<ul>"
    '<li>Автор идеи и руководитель проекта — <a href="/o-nas/komanda/olga-dimchenko/">Ольга Димченко</a></li>'
    "<li>Автор текстов — <strong>Ольга Алфёрова</strong></li>"
    "<li>Фотограф — <strong>Наталья Малыхина</strong></li>"
    "<li>Редактор — <strong>Любовь Шаталова</strong></li>"
    "</ul>"
    "</div>"
    "<div>"
    "<h3>Партнёры спецпроекта</h3>"
    "<ul>"
    '<li><a href="https://infolabs.ru/" target="_blank" rel="noopener">ООО «ЛИТ» (Инфолабс)</a> — цифровая платформа проекта</li>'
    "<li>Танцевальный клуб <strong>FADS</strong></li>"
    "<li>Студия <strong>«Тропикано»</strong></li>"
    "</ul>"
    "</div>"
    "</div>"
)

_BOILERPLATE_PHRASES = (
    "Подпишитесь на рассылку",
    "Открытый Белгород",
    "Обновите ваш браузер",
    "Настоящий ресурс может содержать",
)


def _clean_text(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", html.unescape(raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


def _to_original_filer_url(raw_src: str) -> tuple[str, str]:
    """Return (full_res_original_url, fallback_rendered_url) on spasibo31.ru."""
    clean = (raw_src or "").split("?", 1)[0].strip()
    rendered = f"{SPASIBO31_BASE}{clean}" if clean.startswith("/") else clean
    orig = clean
    if "/media/filer_public_thumbnails/filer_public/" in orig:
        orig = orig.replace("/media/filer_public_thumbnails/filer_public/", "/media/filer_public/")
        orig = re.sub(r"__\d+x\d+.*$", "", orig)
    elif "/media/filer_public/" in orig:
        orig = re.sub(r"\.\d+x\d+_q\d+.*$", "", orig)
    orig_full = f"{SPASIBO31_BASE}{orig}" if orig.startswith("/") else orig
    return orig_full, rendered


class Command(BaseCommand):
    help = "Импортировать 9 историй мам с https://spasibo31.ru/, реорганизовать /proekty/spasibo/ и настроить 301-редиректы."

    def add_arguments(self, parser):
        parser.add_argument("--skip-network", action="store_true", help="Офлайн-режим (для автотестов без внешней сети)")

    def handle(self, *args, **opts):
        skip_net = bool(opts["skip_network"])
        with suspend_knowledge_signals():
            imported, spasibo_page = self._run_import(skip_net=skip_net)

        if not skip_net:
            try:
                index_entity(spasibo_page)
                for person_obj in imported:
                    index_entity(person_obj)
            except Exception as exc:
                self.stderr.write(f"[import_spasibo31] Предупреждение индексации RAG: {exc}")

        self.stdout.write(
            self.style.SUCCESS(
                f"[import_spasibo31] Импортировано историй мам: {len(imported)}, "
                "страница /proekty/spasibo/ реорганизована, дубли стабов объединены, 301-редиректы зарегистрированы."
            )
        )

    def _fetch_bytes(self, url: str) -> bytes | None:
        ctx = ssl.create_default_context()
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (BluebirdImporter/1.0)"})
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=25) as resp:
                if resp.status == 200:
                    return resp.read()
        except Exception:
            return None
        return None

    def _download_filer_image(self, folder: Folder, primary_url: str, fallback_url: str, title: str, skip_net: bool) -> int | None:
        if skip_net:
            return None
        raw = self._fetch_bytes(primary_url)
        used_url = primary_url
        if not raw and fallback_url and fallback_url != primary_url:
            raw = self._fetch_bytes(fallback_url)
            used_url = fallback_url
        if not raw:
            return None

        sha1 = hashlib.sha1(raw).hexdigest()
        existing = FilerImage.objects.filter(sha1=sha1).first()
        if existing is not None:
            return existing.pk

        fname = used_url.rstrip("/").rsplit("/", 1)[-1] or f"spasibo_{sha1[:10]}.jpg"
        fname = re.sub(r"[^A-Za-z0-9._-]+", "_", fname)[:100]
        if "." not in fname:
            fname += ".jpg"
        img = FilerImage(folder=folder, original_filename=fname, name=title[:250])
        img.file.save(fname, ContentFile(raw), save=True)
        return img.pk

    def _parse_story_html(self, raw_html: str) -> dict[str, Any]:
        lead_m = re.search(r'<p class=["\']lead["\'][^>]*>(.*?)</p>', raw_html, re.S | re.I)
        lead_quote = _clean_text(lead_m.group(1)) if lead_m else ""
        lead_norm = re.sub(r"\W+", "", lead_quote.lower())

        # Split around Alder page-builder containers (first container is header, rest are body rows)
        containers = re.split(r'<div class="container ob-publication">', raw_html)[1:]
        facts: list[str] = []
        stream: list[tuple[str, Any]] = []
        html_buf: list[str] = []

        def _flush_html() -> None:
            if html_buf:
                stream.append(("rich_text", {"html": "\n".join(html_buf)}))
                html_buf.clear()

        for chunk in containers:
            chunk = chunk.split("<footer", 1)[0].split("subscribe-block", 1)[0]
            for m in re.finditer(
                r"<(p|blockquote)\b[^>]*>(.*?)</\1>|<div class=\"publication-image\"[^>]*>(.*?)</div>",
                chunk,
                re.S | re.I,
            ):
                if m.group(1):
                    tag = m.group(1).lower()
                    inner = m.group(2)
                    plain = _clean_text(inner)
                    if not plain or any(bp in plain for bp in _BOILERPLATE_PHRASES):
                        continue
                    # Skip duplicate header lead quote
                    if lead_norm and re.sub(r"\W+", "", plain.lower()) == lead_norm:
                        continue
                    # First bold em-dash paragraph is the mother's short dossier (facts)
                    if not facts and tag == "p" and ("—" in plain or "–" in plain or "-" in plain) and (
                        "<strong" in inner.lower() or "<b" in inner.lower()
                    ):
                        lines = [
                            re.sub(r"^[\s—–\-]+", "", _clean_text(part)).strip()
                            for part in re.split(r"<br\s*/?>", inner, flags=re.I)
                        ]
                        facts = [ln for ln in lines if ln]
                        continue
                    if tag == "blockquote":
                        html_buf.append(f"<blockquote><p>{plain}</p></blockquote>")
                    else:
                        html_buf.append(f"<p>{plain}</p>")
                else:
                    img_box = m.group(3)
                    src_m = re.search(r'\ssrc=["\']([^"\']+)["\']', img_box, re.I)
                    cap_m = re.search(r"<small[^>]*>(.*?)</small>", img_box, re.S | re.I)
                    if src_m:
                        _flush_html()
                        orig_u, rend_u = _to_original_filer_url(src_m.group(1))
                        caption = _clean_text(cap_m.group(1)) if cap_m else ""
                        stream.append(("image", {"orig_url": orig_u, "fallback_url": rend_u, "caption": caption}))

        _flush_html()
        return {"lead": lead_quote, "facts": facts, "stream": stream}

    @transaction.atomic
    def _run_import(self, *, skip_net: bool) -> tuple[list[Person], Page]:
        # Ensure taxonomy, LayoutTemplate 'person_story', and DataMart 'bluebird-spasibo-mothers' exist
        person_ent_term = Term.objects.filter(path__in=["entity/person_wrapper/person", "entity/person"]).first()
        pg_root, _ = Term.objects.get_or_create(
            slug="person-group",
            parent=None,
            defaults={"name": "Группы специалистов", "semantic_rule": Term.OR_RULE, "active": True},
        )
        spasibo_term, _ = Term.objects.get_or_create(
            slug="spasibo-mothers",
            parent=pg_root,
            defaults={
                "name": "Героини спецпроекта «Спасибо за тебя»",
                "semantic_rule": Term.OR_RULE,
                "description": "Девять документальных историй мам особенных детей Белгорода (спецпроект «Спасибо за тебя»).",
            },
        )
        lt = LayoutTemplate.objects.filter(key="person_story").first()
        if lt is None:
            lt = LayoutTemplate(
                key="person_story",
                title="История героини спецпроекта «Спасибо за тебя»",
                target="person",
                is_default=False,
                active=True,
            )
            lt.save()

        dm_spasibo, _ = DataMart.objects.update_or_create(
            slug="bluebird-spasibo-mothers",
            defaults={
                "name": "Героини спецпроекта «Спасибо за тебя»",
                "active": True,
                "view_component": "tile",
                "ordering": "sort_order",
                "view_class": "hide-sidebar",
                "limit": 12,
            },
        )
        dm_terms = [spasibo_term.pk]
        if person_ent_term:
            dm_terms.append(person_ent_term.pk)
        dm_spasibo.terms.set(dm_terms)

        folder, _ = Folder.objects.get_or_create(name="Спецпроект Спасибо за тебя")
        created_persons: list[Person] = []
        code_to_person: dict[str, Person] = {}

        for idx, item in enumerate(HEROINES, start=1):
            code = item["code"]
            base_slug = item["base_slug"]
            # Avoid colliding with specialist CV slug under /o-nas/komanda/ (e.g. Olga Dimchenko)
            team_conflict = Person.objects.filter(slug=base_slug).exclude(section_path="/proekty/spasibo/").first()
            target_slug = f"{base_slug}-spasibo" if team_conflict else base_slug

            parsed = {"lead": "", "facts": [], "stream": []}
            if not skip_net:
                raw_bytes = self._fetch_bytes(f"{SPASIBO31_BASE}/{code}.html")
                if raw_bytes:
                    parsed = self._parse_story_html(raw_bytes.decode("utf-8", errors="replace"))

            facts = parsed["facts"] or list(item["fallback_facts"])
            quote = parsed["lead"] or item["fallback_quote"]
            role_line = " · ".join(facts)[:245]

            orig_portrait, rend_portrait = _to_original_filer_url(item["portrait_path"])
            portrait_fid = self._download_filer_image(
                folder, orig_portrait, rend_portrait, f"{item['name']} — портрет", skip_net
            )

            # Extract first narrative paragraph for short_bio / geo_summary
            first_para = ""
            for btype, bpayload in parsed["stream"]:
                if btype == "rich_text" and isinstance(bpayload, dict):
                    first_para = _clean_text(str(bpayload.get("html") or ""))[:320]
                    break
            if not first_para:
                first_para = f"{item['name']} — героиня документального спецпроекта БРОО «Синяя птица» «Спасибо за тебя». {quote}"

            defaults: dict[str, Any] = {
                "name": item["name"],
                "section_path": "/proekty/spasibo/",
                "layout_key": "person_story",
                "position": role_line,
                "headline": quote[:250],
                "bio": quote,
                "geo_summary": quote[:480],
                "key_facts": facts,
                "seo_title": f"{item['name']} — Спецпроект «Спасибо за тебя» · БРОО «Синяя птица»"[:250],
                "meta_description": f"{item['name']}: {quote}"[:315],
                "sort_order": idx * 10,
                "is_published": True,
                "is_anonymous": False,
                "is_service_agent": False,
                "active": True,
            }
            if portrait_fid:
                defaults["photo_id"] = portrait_fid

            person, _ = Person.objects.update_or_create(slug=target_slug, defaults=defaults)
            t_ids = [spasibo_term.pk]
            if person_ent_term:
                t_ids.append(person_ent_term.pk)
            person.terms.add(*t_ids)

            # Assemble ContentBlocks (narrative rich_text + full-res figure photographs)
            ContentBlock.objects.filter(entity=person).delete()
            pos = 0
            stream = parsed["stream"] or [
                ("rich_text", {"html": f"<p>{first_para}</p>"}),
            ]
            # Drop leading uncaptioned portrait image block — heroine portrait is already featured in .bb-story-hero header
            if (
                stream
                and stream[0][0] == "image"
                and isinstance(stream[0][1], dict)
                and not (stream[0][1].get("caption") or "").strip()
            ):
                stream = stream[1:]
            for skind, spayload in stream:
                if not isinstance(spayload, dict):
                    continue
                if skind == "rich_text":
                    ContentBlock.objects.create(
                        entity=person,
                        position=pos,
                        block_type="rich_text",
                        data=block_registry.validate("rich_text", {"html": str(spayload.get("html") or "")}),
                    )
                    pos += 1
                elif skind == "image":
                    fid = self._download_filer_image(
                        folder,
                        str(spayload.get("orig_url") or ""),
                        str(spayload.get("fallback_url") or ""),
                        f"{item['name']} — фото проекта",
                        skip_net,
                    )
                    if fid:
                        ContentBlock.objects.create(
                            entity=person,
                            position=pos,
                            block_type="figure",
                            data=block_registry.validate(
                                "figure",
                                {
                                    "file_id": fid,
                                    "caption": (spayload.get("caption") or "")[:490],
                                    "author": "Наталья Малыхина",
                                    "alt": (spayload.get("caption") or item["name"])[:245],
                                    "align": "wide",
                                },
                            ),
                        )
                        pos += 1

            # Cross-link specialist CV <-> personal story when both exist (e.g. Olga Dimchenko)
            if team_conflict is not None:
                story_url = person.get_detail_url()
                cross_html = (
                    f'<p>Личная история Ольги Димченко опубликована в документальном спецпроекте '
                    f'<a href="{story_url}">«Спасибо за тебя»: читать историю →</a></p>'
                )
                if not ContentBlock.objects.filter(entity=team_conflict, block_type="rich_text").exists():
                    ContentBlock.objects.create(
                        entity=team_conflict,
                        position=0,
                        block_type="rich_text",
                        data=block_registry.validate("rich_text", {"html": cross_html}),
                    )

            created_persons.append(person)
            code_to_person[code] = person

            # Register LegacyRedirect rows for prefixed spasibo31 decommissioning paths
            for legacy_p in (f"/spasibo31/{code}.html", f"/proekty/spasibo/{code}.html"):
                register_legacy_redirect(
                    legacy_p,
                    target_entity=person,
                    legacy_source_id=f"spasibo31:{code}",
                    note=f"spasibo31.ru/{code}.html -> {person.name}",
                )

        # Reorganize /proekty/spasibo/ hub page cleanly
        proekty_parent = Page.objects.filter(path="/proekty/").first()
        spasibo_page = Page.objects.filter(path="/proekty/spasibo/").first()
        if spasibo_page is None:
            spasibo_page = Page(
                slug="spasibo",
                parent=proekty_parent,
                title="Спецпроект «Спасибо за тебя»",
                menu_title="Спецпроект «Спасибо за тебя»",
                position=20,
                in_navigation=True,
                is_published=True,
                active=True,
            )
        spasibo_page.title = "Спецпроект «Спасибо за тебя»"
        spasibo_page.menu_title = "Спецпроект «Спасибо за тебя»"
        spasibo_page.lead = (
            "Девять документальных историй о женщинах Белгорода — мамах особенных детей. "
            "А ещё они работают, занимаются творчеством и спортом, открывают общественные организации, "
            "путешествуют, получают новое образование и создают проекты, меняющие город."
        )
        spasibo_page.is_published = True
        spasibo_page.active = True
        spasibo_page.save()

        ContentBlock.objects.filter(entity=spasibo_page).delete()
        page_blocks: list[tuple[str, dict[str, Any]]] = [
            ("rich_text", {"html": SPASIBO_MANIFESTO_HTML}),
            (
                "datamart_embed",
                {
                    "data_mart_id": dm_spasibo.pk,
                    "title": "Истории мам — героини проекта",
                    "limit": 12,
                    "view": "tile",
                    "ordering": "sort_order",
                    "template_name": "data_mart_no_tree",
                    "grid_class": "ex-catalog-grid-3-col",
                    "show_tree": False,
                },
            ),
            ("rich_text", {"html": SPASIBO_CREDITS_HTML}),
        ]
        for bpos, (btype, bdata) in enumerate(page_blocks):
            ContentBlock.objects.create(
                entity=spasibo_page,
                position=bpos,
                block_type=btype,
                data=block_registry.validate(btype, bdata),
            )

        for hub_legacy in ("/spasibo31/", "/spasibo31/884.html", "/proekty/spasibo/884.html", "/spasibo-za-tebya/"):
            register_legacy_redirect(
                hub_legacy,
                target_entity=spasibo_page,
                legacy_source_id="spasibo31:hub",
                note="spasibo31.ru hub -> /proekty/spasibo/",
            )

        # Consolidate duplicate WordPress stub publications in /proekty/spasibo/ into the new Person profiles
        by_name = {p.name.strip().lower(): p for p in created_persons}
        for stub_pub in list(Publication.objects.filter(section_path="/proekty/spasibo/")):
            matched_person = by_name.get((stub_pub.title or "").strip().lower())
            if matched_person is None:
                continue
            old_detail = stub_pub.get_detail_url()
            old_legacy = (stub_pub.legacy_url or "").strip()
            LegacyRedirect.objects.filter(target_entity_id=stub_pub.pk).update(target_entity=matched_person)
            if old_legacy:
                register_legacy_redirect(
                    old_legacy,
                    target_entity=matched_person,
                    note=f"WP spasibo stub #{stub_pub.pk} -> {matched_person.name}",
                )
            register_legacy_redirect(
                old_detail,
                target_entity=matched_person,
                note=f"Retired spasibo stub #{stub_pub.pk} -> {matched_person.name}",
            )
            stub_pub.status = "archived"
            stub_pub.active = False
            stub_pub.legacy_url = ""
            stub_pub.save(update_fields=["status", "active", "legacy_url"])
            delete_entity_chunks(stub_pub.pk)

        # Rewrite any outbound http(s)://spasibo31.ru/... links inside existing ContentBlock HTML across the portal
        spasibo_link_re = re.compile(r'https?://(?:www\.)?spasibo31\.ru(?:/(\d+)\.html|/?)', re.I)
        for blk in ContentBlock.objects.filter(block_type="rich_text", data__html__icontains="spasibo31.ru"):
            old_html = blk.data.get("html") or ""

            def _repl(match: re.Match) -> str:
                cid = match.group(1)
                if cid and cid in code_to_person:
                    return code_to_person[cid].get_detail_url()
                return "/proekty/spasibo/"

            new_html = spasibo_link_re.sub(_repl, old_html)
            if new_html != old_html:
                blk.data = block_registry.validate("rich_text", {"html": new_html})
                blk.save(update_fields=["data"])

        Term.objects.rebuild()
        try:
            from edw.admin.modern import invalidate_edw_caches

            invalidate_edw_caches()
        except Exception:
            pass

        return created_persons, spasibo_page
