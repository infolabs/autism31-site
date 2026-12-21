"""Idempotent bootstrap of БРОО «Синяя птица» DataMarts, Team CVs, Zero-PII Form, QR assets, and MCP roles."""
from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from edw_publisher import roles
from edw_publisher.blocks import registry as block_registry
from edw_publisher.editorial import ensure_relation_terms
from edw_publisher.knowledge.signals import suspend_knowledge_signals
from edw_publisher.wordpress_importer import (
    FilerMediaImporter,
    WordPressClient,
    clean_wp_title,
    register_legacy_redirect,
)

from bluebird.context_processors import ngo_portal_context
from bluebird.models import (
    ContentBlock,
    DataMart,
    FormDefinition,
    FormField,
    LayoutTemplate,
    LegacyRedirect,
    Page,
    Person,
    Poll,
    PollOption,
    Publication,
    SiteSettings,
    SyndicationFeed,
    Term,
)

PERSON_COMPETENCIES: list[tuple[str, str, str]] = [
    (
        "management-consulting",
        "Руководство, проекты и консультации",
        "Координация семейного центра, управление грантовыми проектами, первичное консультирование родителей и сопровождение семей.",
    ),
    (
        "speech-defectology",
        "Логопедия и дефектология",
        "Индивидуальные и групповые занятия с логопедом и учителем-дефектологом, развитие речи и альтернативной коммуникации.",
    ),
    (
        "psychology",
        "Детская и семейная психология",
        "Психологическая диагностика, коррекционные занятия с детьми с РАС и ресурсная поддержка родителей.",
    ),
    (
        "creative-workshops",
        "Инклюзивные студии и мастерские",
        "Театральная студия, музыка, танцы, изобразительное искусство, швейная и декоративно-прикладная мастерские.",
    ),
    (
        "adaptive-pe",
        "Адаптивная физическая культура",
        "Занятия по адаптивной физкультуре (АФК), сенсомоторному развитию и координации движений.",
    ),
    (
        "pedagogy-tutoring",
        "Учебные дисциплины и тьюторство",
        "Подготовка к школе, учебные занятия, социально-бытовое ориентирование и тьюторское сопровождение.",
    ),
]

_CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "j", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "cz", "ч": "ch", "ш": "sh", "щ": "shh",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def translit_slug(text: str) -> str:
    raw = "".join(_CYR_MAP.get(ch, ch) for ch in (text or "").lower())
    return slugify(raw)[:80] or "person"


def classify_specialist_competencies(position_text: str) -> list[str]:
    low = (position_text or "").lower()
    matched: list[str] = []
    if any(w in low for w in ("директор", "проект", "консультант", "ресурс", "бухгалтер")):
        matched.append("management-consulting")
    if any(w in low for w in ("логопед", "дефектолог")):
        matched.append("speech-defectology")
    if "психолог" in low:
        matched.append("psychology")
    if any(w in low for w in ("театр", "танц", "музык", "изобразитель", "декоратив", "швей", "творч")):
        matched.append("creative-workshops")
    if "адаптивной физической" in low or "афк" in low:
        matched.append("adaptive-pe")
    if any(w in low for w in ("ассистент", "математик", "русскому", "английскому", "бытовому", "учебн")):
        matched.append("pedagogy-tutoring")
    return matched or ["pedagogy-tutoring"]


_EAEL_MEMBER_RE = re.compile(
    r'<div\b[^>]*class=["\'][^"\']*eael-team-item\b[^"\']*["\'][^>]*>(.*?)</div>\s*</div>\s*</div>',
    re.I | re.S,
)
_NAME_RE = re.compile(r'class=["\'][^"\']*eael-team-member-name[^"\']*["\'][^>]*>(.*?)</h\d>', re.I | re.S)
_POS_RE = re.compile(r'class=["\'][^"\']*eael-team-member-position[^"\']*["\'][^>]*>(.*?)</h\d>', re.I | re.S)
_IMG_SRC_RE = re.compile(r'<img\b[^>]*src=["\']([^"\']+)["\']', re.I)


def parse_team_members_from_wp_html(raw_html: str) -> list[dict[str, str]]:
    """Extract specialist cards from Elementor ``eael-team-item`` blocks."""
    out: list[dict[str, str]] = []
    seen_names: set[str] = set()
    parts = re.split(r'class=["\'][^"\']*eael-team-item-inner[^"\']*["\']', raw_html or "")
    for chunk in parts[1:]:
        nm_m = _NAME_RE.search(chunk)
        ps_m = _POS_RE.search(chunk)
        if not nm_m:
            continue
        name = clean_wp_title(nm_m.group(1))
        pos = clean_wp_title(ps_m.group(1) if ps_m else "")
        if not name or name in seen_names:
            continue
        if "уборщиц" in pos.lower():
            continue
        img_m = _IMG_SRC_RE.search(chunk.split("eael-team-content", 1)[0])
        img_url = html.unescape(img_m.group(1)).strip() if img_m else ""
        seen_names.add(name)
        out.append({"name": name, "position": pos or "Специалист семейного центра", "photo_url": img_url})
    return out


FALLBACK_TEAM: list[dict[str, str]] = [
    {"name": "Ольга Димченко", "position": "Исполнительный директор", "photo_url": ""},
    {"name": "Лилия Соколова", "position": "Заместитель исполнительного директора по воспитательной и коррекционной работе", "photo_url": ""},
    {"name": "Екатерина Серкина", "position": "Заместитель исполнительного директора по учебной деятельности", "photo_url": ""},
    {"name": "Лидия Злобина", "position": "Заместитель исполнительного директора по реализации проектов", "photo_url": ""},
    {"name": "Светлана Добрейкина", "position": "Заместитель исполнительного директора по привлечению ресурсов", "photo_url": ""},
    {"name": "Татьяна Войтович", "position": "Заместитель исполнительного директора по творческой работе", "photo_url": ""},
    {"name": "Эльвира Маркович", "position": "Консультант первичного приёма семей", "photo_url": ""},
]


class Command(BaseCommand):
    help = "Настроить витрины DataMart, команду специалистов, Zero-PII форму записи, QR-реквизиты и роли MCP для Синей птицы."

    def add_arguments(self, parser):
        parser.add_argument("--wp-url", default="https://autism31.ru", help="Исходный WP сайт для догрузки фото команды и QR")
        parser.add_argument("--cache-dir", default="", help="Папка кэша import_wordpress (.wp_cache)")
        parser.add_argument("--skip-network", action="store_true", help="Не обращаться к внешнему WP по сети (режим автотестов)")

    def handle(self, *args, **opts):
        with suspend_knowledge_signals():
            return self._run_setup(*args, **opts)

    def _run_setup(self, *args, **opts):
        wp_url = str(opts["wp_url"]).rstrip("/")
        cache_dir = str(opts["cache_dir"] or "")
        skip_net = bool(opts["skip_network"])

        api_cache = str(Path(cache_dir) / "wp_api") if cache_dir else ""
        media_cache = str(Path(cache_dir) / "wp_media") if cache_dir else ""

        wp_client = WordPressClient(wp_url, cache_dir=api_cache)
        media_imp = FilerMediaImporter(
            wp_client,
            media_cache_dir=media_cache,
            folder_name="Синяя птица",
            skip_download=skip_net,
        )

        def _reg_file_redir(old_p: str, fid: int) -> None:
            register_legacy_redirect(old_p, target_file_id=fid, note="Bluebird asset")

        with transaction.atomic():
            self._seed_site_settings()
            terms = self._seed_taxonomy_and_layouts()
            team_count = self._seed_team_persons(wp_client, media_imp, _reg_file_redir, api_cache, skip_net, terms)
            dms = self._seed_datamarts(terms)
            self._seed_consultation_form()
            self._wire_portal_pages(dms, media_imp, _reg_file_redir, skip_net)
            self._seed_feeds(dms["own_highlights"])
            self._seed_accounts()

        Term.objects.rebuild()
        try:
            from edw.admin.modern import invalidate_edw_caches

            invalidate_edw_caches()
        except Exception:
            pass

        self.stdout.write(
            self.style.SUCCESS(
                f"[setup_autism31_portal] Готово: специалистов={team_count}, витрин={len(dms)}, "
                f"редиректов={LegacyRedirect.objects.count()}."
            )
        )

    def _seed_site_settings(self) -> SiteSettings:
        from django.contrib.sites.models import Site

        site_url = os.environ.get("SITE_URL", "https://autism31.ru")
        Site.objects.update_or_create(
            pk=1,
            defaults={"domain": "autism31.ru", "name": "БРОО «Синяя птица»"},
        )
        obj = SiteSettings.objects.first() or SiteSettings()
        obj.site_name = "БРОО «Синяя птица»"
        obj.site_url = site_url
        obj.canonical_hosts = ["autism31.ru", "www.autism31.ru"]
        obj.mcp_publish_policy = os.environ.get("MCP_PUBLISH_POLICY", "draft_only")
        obj.knowledge_search_enabled = True
        obj.knowledge_mode = "auto"
        obj.organization_json = {
            "@context": "https://schema.org",
            "@type": "NGO",
            "name": "БРОО «Синяя птица»",
            "legalName": "Белгородская региональная общественная организация «Синяя птица»",
            "url": site_url,
            "email": ngo_portal_context(None)["ngo_email"],
            "address": {
                "@type": "PostalAddress",
                "addressLocality": "Белгород",
                "streetAddress": "проспект Б. Хмельницкого, д. 50",
                "addressCountry": "RU",
            },
        }
        obj.llms_intro = (
            "Официальный портал Белгородской региональной общественной организации «Синяя птица» — "
            "системная помощь детям с расстройствами аутистического спектра (РАС) и другими ментальными "
            "нарушениями и их семьям: маршруты ранней помощи, бесплатные первичные консультации, "
            "инклюзивные мастерские, ресурсный центр и прозрачная публичная отчётность."
        )
        obj.save()
        return obj

    def _seed_taxonomy_and_layouts(self) -> dict[str, Term]:
        ensure_relation_terms()
        Publication.ensure_redirect_url_term()
        ent_root, _ = Term.objects.get_or_create(
            slug="entity", parent=None, defaults={"name": "Объект", "semantic_rule": Term.OR_RULE, "active": True}
        )
        t_map: dict[str, Term] = {}
        for eslug, ename in (
            ("page", "Страница"),
            ("publication", "Публикация"),
            ("person", "Персона"),
            ("layouttemplate", "Шаблон"),
        ):
            t_obj, _ = Term.objects.get_or_create(
                slug=eslug, parent=ent_root, defaults={"name": ename, "semantic_rule": Term.OR_RULE, "active": True}
            )
            t_map[f"entity/{eslug}"] = t_obj
        Term.objects.rebuild()
        from edw.models.entity import EntityModel

        EntityModel.materialized.get_entities_types(from_cache=False)

        # Routing & layout taxonomy
        vl, _ = Term.objects.get_or_create(
            slug="view-layout", parent=None, defaults={"name": "Представление", "semantic_rule": Term.XOR_RULE}
        )
        for lslug, lname in (
            ("page-layout", "Страница"),
            ("publication-layout", "Публикация"),
            ("person-layout", "Персона"),
        ):
            Term.objects.get_or_create(slug=lslug, parent=vl, defaults={"name": lname, "semantic_rule": Term.XOR_RULE})

        for key, title, kind in (
            ("page", "Страница раздела (Bluebird UI)", "page"),
            ("home", "Главная страница «Синей птицы»", "page"),
            ("help", "Страница пожертвований, QR СБП и реквизитов", "page"),
            ("bez-hlebnyh-kroshek", "Страница без хлебных крошек", "page"),
            ("shirokij", "Широкоформатная витринная страница", "page"),
            ("publication", "Материал / проект / отчёт", "publication"),
            ("article", "Развёрнутая статья / годовой отчёт", "publication"),
            ("news", "Новость / событие центра", "publication"),
            ("person", "Профиль специалиста команды", "person"),
            ("person_story", "История героини спецпроекта «Спасибо за тебя»", "person"),
        ):
            lt = LayoutTemplate.objects.filter(key=key).first()
            if lt is None:
                lt = LayoutTemplate(
                    key=key,
                    title=title,
                    target=kind,
                    is_default=key in ("page", "publication", "person"),
                    active=True,
                )
                lt.save()

        # Publication taxonomy roots
        orig_root, _ = Term.objects.get_or_create(
            slug="publication-origin",
            parent=None,
            defaults={"name": "Источник материала", "semantic_rule": Term.XOR_RULE, "active": True},
        )
        for slug, name, desc in (
            ("own", "Материалы «Синей птицы»", "Собственные новости, анонсы занятий, проекты и публичные отчёты БРОО «Синяя птица»."),
            ("external-digest", "Архивный дайджест инклюзивного образования", "Внешние публикации и новости инклюзивного образования."),
            ("press-mention", "СМИ о «Синей птице»", "Телесюжеты, репортажи, интервью и публикации региональных и федеральных СМИ о деятельности БРОО «Синяя птица»."),
        ):
            obj, _ = Term.objects.get_or_create(
                slug=slug, parent=orig_root, defaults={"name": name, "description": desc, "semantic_rule": Term.OR_RULE}
            )
            if not (obj.description or "").strip():
                obj.description = desc
                obj.save(update_fields=["description"])
            t_map[slug] = obj

        genre_root, _ = Term.objects.get_or_create(
            slug="publication-genre",
            parent=None,
            defaults={"name": "Тип материала", "semantic_rule": Term.OR_RULE, "active": True},
        )
        for slug, name, desc in (
            ("news", "Новости и события", "События семейного центра, праздники, мастер-классы, победы в грантах и анонсы для родителей."),
            ("program-project", "Программы и грантовые проекты", "Долгосрочные программы помощи детям с РАС, инклюзивные студии и грантовые проекты."),
            ("monthly-report", "Ежемесячные отчёты", "Ежемесячные отчёты о поступлениях пожертвований и расходовании средств."),
            ("annual-report", "Годовые публичные отчёты", "Публичные годовые отчёты о деятельности БРОО «Синяя птица»."),
            ("financial-report", "Финансовые отчёты о пожертвованиях", "Сводные финансовые ведомости о целевых поступлениях и расходах."),
            ("minjust-report", "Отчёты в Минюст России", "Официальная отчётность некоммерческой организации в Управление Минюста России."),
            ("media-mention", "СМИ о нас", "Публикации, телесюжеты и репортажи внешних изданий о работе семейного центра «Синяя птица»."),
        ):
            obj, _ = Term.objects.get_or_create(
                slug=slug, parent=genre_root, defaults={"name": name, "description": desc, "semantic_rule": Term.OR_RULE}
            )
            if not (obj.description or "").strip():
                obj.description = desc
                obj.save(update_fields=["description"])
            t_map[slug] = obj

        dir_root, _ = Term.objects.get_or_create(
            slug="help-direction",
            parent=None,
            defaults={"name": "Направление программы", "semantic_rule": Term.OR_RULE, "active": True},
        )
        if hasattr(dir_root, "attributes") and not dir_root.attributes.is_characteristic:
            dir_root.attributes.is_characteristic = True
            dir_root.save()
        t_map["root/help-direction"] = dir_root
        for slug, name, desc in (
            ("creative-studios", "Инклюзивные студии и мастерские", "Театральная студия, швейная, художественная и творческие мастерские для детей с РАС."),
            ("family-resource", "Ресурсный центр и поддержка семей", "Первичные консультации родителей, маршруты помощи, психологическая и ресурсная поддержка."),
            ("mentors-volunteers", "Школа наставников и стажировки", "Обучение волонтёров, тьюторов, наставников и стажировки специалистов."),
            ("photo-stories", "Фотопроекты и истории семей", "Социальные фотопроекты «Спасибо за тебя», «Обнимая крыльями» и истории семей."),
        ):
            obj, _ = Term.objects.get_or_create(
                slug=slug, parent=dir_root, defaults={"name": name, "description": desc, "semantic_rule": Term.OR_RULE}
            )
            if not (obj.description or "").strip():
                obj.description = desc
                obj.save(update_fields=["description"])
            t_map[slug] = obj

        sup_root, _ = Term.objects.get_or_create(
            slug="project-support",
            parent=None,
            defaults={"name": "Поддержка и формат проекта", "semantic_rule": Term.OR_RULE, "active": True},
        )
        if hasattr(sup_root, "attributes") and not sup_root.attributes.is_characteristic:
            sup_root.attributes.is_characteristic = True
            sup_root.save()
        t_map["root/project-support"] = sup_root
        for slug, name, desc in (
            ("presidential-grant", "Фонд президентских грантов", "Социальные программы БРОО «Синяя птица», реализованные с использованием гранта Президента РФ."),
            ("regional-subsidy", "Субсидия Белгородской области", "Проекты поддержки детей с РАС и их семей при поддержке бюджета Белгородской области."),
            ("asi-nko-sokrat", "Программа «НКО-СОКРАТ» (АСИ)", "Стажировки и профессиональный обмен опытом при поддержке Агентства социальной информации."),
            ("special-project", "Спецпроекты центра и партнёров", "Документальные, просветительские и партнёрские проекты БРОО «Синяя птица»."),
        ):
            obj, _ = Term.objects.get_or_create(
                slug=slug, parent=sup_root, defaults={"name": name, "description": desc, "semantic_rule": Term.OR_RULE}
            )
            if not (obj.description or "").strip():
                obj.description = desc
                obj.save(update_fields=["description"])
            t_map[f"support/{slug}"] = obj

        # Person taxonomy roots (XOR_RULE so staff directory /o-nas/komanda/ and documentary mothers /proekty/spasibo/ stay mutually exclusive)
        pg_root, _ = Term.objects.get_or_create(
            slug="person-group",
            parent=None,
            defaults={"name": "Группы специалистов", "semantic_rule": Term.XOR_RULE, "active": True},
        )
        if pg_root.semantic_rule != Term.XOR_RULE:
            pg_root.semantic_rule = Term.XOR_RULE
            pg_root.save(update_fields=["semantic_rule"])
        team_term, _ = Term.objects.get_or_create(
            slug="team",
            parent=pg_root,
            defaults={
                "name": "Команда «Синей птицы»",
                "semantic_rule": Term.OR_RULE,
                "description": "Педагоги, логопеды, психологи, дефектологи и руководители проектов БРОО «Синяя птица».",
            },
        )
        t_map["person-team"] = team_term

        spasibo_term, _ = Term.objects.get_or_create(
            slug="spasibo-mothers",
            parent=pg_root,
            defaults={
                "name": "Героини спецпроекта «Спасибо за тебя»",
                "semantic_rule": Term.OR_RULE,
                "description": "Девять документальных историй мам особенных детей Белгорода (спецпроект «Спасибо за тебя»).",
            },
        )
        t_map["person-spasibo"] = spasibo_term

        comp_root, _ = Term.objects.get_or_create(
            slug="person-competency",
            parent=None,
            defaults={"name": "Направления специалистов", "semantic_rule": Term.OR_RULE, "active": True},
        )
        if hasattr(comp_root, "attributes") and not comp_root.attributes.is_characteristic:
            comp_root.attributes.is_characteristic = True
            comp_root.save()

        for cslug, cname, cdesc in PERSON_COMPETENCIES:
            ct, _ = Term.objects.get_or_create(
                slug=cslug,
                parent=comp_root,
                defaults={"name": cname, "description": cdesc, "semantic_rule": Term.OR_RULE},
            )
            t_map[f"comp/{cslug}"] = ct

        return t_map

    def _seed_team_persons(
        self,
        wp_client: WordPressClient,
        media_imp: FilerMediaImporter,
        reg_file_cb,
        api_cache: str,
        skip_net: bool,
        terms: dict[str, Term],
    ) -> int:
        raw_html = ""
        pages_cache_file = Path(api_cache) / "pages.json" if api_cache else None
        if pages_cache_file and pages_cache_file.is_file():
            for p in json.loads(pages_cache_file.read_text(encoding="utf-8")):
                if int(p.get("id") or 0) == 18:
                    raw_html = ((p.get("content") or {}).get("rendered")) or ""
                    break
        elif not skip_net:
            try:
                pages = wp_client.fetch_collection("pages", fields="id,slug,title,content")
                for p in pages:
                    if int(p.get("id") or 0) == 18:
                        raw_html = ((p.get("content") or {}).get("rendered")) or ""
                        break
            except Exception:
                raw_html = ""

        members = parse_team_members_from_wp_html(raw_html) or list(FALLBACK_TEAM)
        # Put Executive Director Olga Dimchenko first in sort_order
        members.sort(key=lambda m: (0 if "исполнительный директор" == m["position"].strip().lower() else 1))

        person_ent_term = Term.objects.filter(path__in=["entity/person_wrapper/person", "entity/person"]).first()
        team_term = terms["person-team"]

        count = 0
        for idx, m in enumerate(members, start=1):
            pslug = translit_slug(m["name"])
            photo_fid = None
            if m.get("photo_url"):
                imp = media_imp.import_url(m["photo_url"], title=m["name"], register_redirect_cb=reg_file_cb)
                if imp and imp[1]:
                    photo_fid = imp[0]

            pos_cap = m["position"][:1].upper() + m["position"][1:] if m["position"] else "Специалист"
            bio_txt = f"{m['name']} — {pos_cap.lower()} семейного центра БРОО «Синяя птица» (г. Белгород)."
            defaults: dict[str, Any] = {
                "name": m["name"],
                "section_path": "/o-nas/komanda/",
                "position": pos_cap[:200],
                "headline": f"{pos_cap} · БРОО «Синяя птица»"[:250],
                "bio": bio_txt,
                "geo_summary": bio_txt,
                "sort_order": idx * 10,
                "is_published": True,
                "is_anonymous": False,
                "is_service_agent": False,
                "active": True,
            }
            if photo_fid:
                defaults["photo_id"] = photo_fid

            person, _ = Person.objects.update_or_create(slug=pslug, defaults=defaults)
            t_ids = [team_term.pk]
            if person_ent_term:
                t_ids.append(person_ent_term.pk)
            for cslug in classify_specialist_competencies(pos_cap):
                ct = terms.get(f"comp/{cslug}")
                if ct:
                    t_ids.append(ct.pk)
            person.terms.add(*t_ids)
            count += 1

        return count

    def _seed_datamarts(self, terms: dict[str, Term]) -> dict[str, DataMart]:
        pub_ent_term = Term.objects.filter(path__in=["entity/publication_wrapper/publication", "entity/publication"]).first()
        person_ent_term = Term.objects.filter(path__in=["entity/person_wrapper/person", "entity/person"]).first()

        # 1. Projects DataMart (includes help-direction & project-support roots so left rubrication tree renders both axes)
        dm_projects, _ = DataMart.objects.update_or_create(
            slug="bluebird-projects",
            defaults={
                "name": "Программы, мастерские и проекты",
                "active": True,
                "view_component": "tile",
                "ordering": "-published_at",
                "limit": 12,
            },
        )
        proj_terms = [
            terms["program-project"].pk,
            terms["root/help-direction"].pk,
            terms["root/project-support"].pk,
        ]
        if pub_ent_term:
            proj_terms.append(pub_ent_term.pk)
        dm_projects.terms.set(proj_terms)

        # 2. Reports DataMart (Note: publication-genre has OR_RULE, so selecting multiple report genres unites them!)
        dm_reports, _ = DataMart.objects.update_or_create(
            slug="bluebird-reports",
            defaults={
                "name": "Публичные, ежемесячные и финансовые отчёты",
                "active": True,
                "view_component": "list",
                "ordering": "-published_at",
                "limit": 20,
            },
        )
        rep_terms = [
            terms["monthly-report"].pk,
            terms["annual-report"].pk,
            terms["financial-report"].pk,
            terms["minjust-report"].pk,
        ]
        if pub_ent_term:
            rep_terms.append(pub_ent_term.pk)
        dm_reports.terms.set(rep_terms)

        # 3. Team DataMart
        dm_team, _ = DataMart.objects.update_or_create(
            slug="bluebird-team",
            defaults={
                "name": "Команда и специалисты",
                "active": True,
                "view_component": "tile",
                "ordering": "sort_order",
                "limit": 48,
            },
        )
        team_terms = [terms["person-team"].pk]
        if person_ent_term:
            team_terms.append(person_ent_term.pk)
        dm_team.terms.set(team_terms)

        # 4. Full News & Archive Digest DataMart
        dm_news, _ = DataMart.objects.update_or_create(
            slug="bluebird-news",
            defaults={
                "name": "Новости центра и информационный архив",
                "active": True,
                "view_component": "tile",
                "ordering": "-published_at",
                "limit": 12,
            },
        )
        news_terms = [terms["own"].pk, terms["external-digest"].pk]
        if pub_ent_term:
            news_terms.append(pub_ent_term.pk)
        dm_news.terms.set(news_terms)

        # 5. Home page own highlights DataMart (only Bluebird's own news & reports, never external digest)
        dm_own, _ = DataMart.objects.update_or_create(
            slug="bluebird-own-highlights",
            defaults={
                "name": "Актуальные события и отчёты «Синей птицы»",
                "active": True,
                "view_component": "tile",
                "ordering": "-published_at",
                "view_class": "hide-sidebar",
                "limit": 8,
            },
        )
        own_terms = [terms["own"].pk]
        if pub_ent_term:
            own_terms.append(pub_ent_term.pk)
        dm_own.terms.set(own_terms)

        # 6. «Спасибо за тебя» Mothers Stories DataMart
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
        spasibo_terms = [terms["person-spasibo"].pk]
        if person_ent_term:
            spasibo_terms.append(person_ent_term.pk)
        dm_spasibo.terms.set(spasibo_terms)

        # 7. «СМИ о нас» External Press Redirects DataMart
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
        smi_terms = [terms["media-mention"].pk]
        if pub_ent_term:
            smi_terms.append(pub_ent_term.pk)
        dm_smi.terms.set(smi_terms)

        return {
            "projects": dm_projects,
            "reports": dm_reports,
            "team": dm_team,
            "news": dm_news,
            "own_highlights": dm_own,
            "spasibo_mothers": dm_spasibo,
            "smi": dm_smi,
        }

    def _seed_consultation_form(self) -> FormDefinition:
        form_def, _ = FormDefinition.objects.update_or_create(
            slug="consultation_intake",
            defaults={
                "title": "Запись на бесплатную первичную консультацию",
                "description": (
                    "Оставьте контактный телефон или почту — координатор семейного центра свяжется с вами в рабочее время "
                    "(будни, с 9:00 до 14:00) в течение 1–2 рабочих дней и поможет выбрать удобное время встречи. "
                    "Пожалуйста, не прикладывайте медицинские выписки: сразу после доставки координатору заявка автоматически удаляется из базы сайта."
                ),
                "submit_label": "Отправить заявку на консультацию",
                "success_message": (
                    "Спасибо! Ваша заявка передана координатору семейного центра «Синяя птица». "
                    "Мы свяжемся с вами в течение 1–2 рабочих дней (в будни с 9:00 до 14:00). "
                    "Если вопрос срочный, позвоните нам: +7 (4722) 37-17-85."
                ),
                "is_active": True,
                "log_submissions": True,
                "send_email": True,
                "mail_to": os.environ.get("DEFAULT_TO_EMAIL", ngo_portal_context(None)["ngo_email"]),
                "mail_subject": "Запись на первичную консультацию — Синяя птица",
                "purge_after_delivery": True,
                "require_consent": True,
                "consent_label": (
                    "Даю согласие БРОО «Синяя птица» на обработку указанных контактных данных исключительно для связи "
                    "и записи на консультацию в соответствии с [Политикой обработки персональных данных (152-ФЗ)](/otchety/personal-data/)"
                ),
                "require_pow": True,
                "ai_triage_enabled": True,
                "ai_spam_quarantine_threshold": 0.95,
                "ai_spam_suspect_threshold": 0.55,
                "ai_routing_term_root": "help-direction",
            },
        )
        fields_spec = [
            (10, "parent_name", "Как к вам обращаться (имя родителя / близкого)", "text", True, "Например: Анна", ""),
            (20, "contact", "Телефон или e-mail для связи", "contact", True, "+7 (...) или адрес почты", ""),
            (30, "child_age", "Возраст ребёнка", "text", True, "Например: 3 года 6 месяцев", ""),
            (
                40,
                "topic",
                "Какой вопрос сейчас самый важный",
                "select",
                True,
                "",
                "Первичная консультация и маршрут помощи\nЗанятия с логопедом / дефектологом / психологом\nИнклюзивные творческие мастерские и АФК\nПоддержка родителей и сообщество\nДругой вопрос",
            ),
            (
                50,
                "preferred_time",
                "Удобное время для звонка и комментарий (без медицинских выписок)",
                "textarea",
                False,
                "Например: будни после 14:00",
                "Пожалуйста, не указывайте в форме номера документов и подробные медицинские диагнозы — вы сможете обсудить всё лично на встрече.",
            ),
        ]
        for pos, fname, flabel, ftype, req, ph, extra in fields_spec:
            defaults: dict[str, Any] = {
                "position": pos,
                "label": flabel,
                "field_type": ftype,
                "required": req,
                "placeholder": ph,
            }
            if ftype == "select":
                defaults["choices_text"] = extra
            else:
                defaults["help_text"] = extra
            FormField.objects.update_or_create(
                form_definition=form_def,
                name=fname,
                defaults=defaults,
            )
        return form_def

    def _wire_portal_pages(self, dms: dict[str, DataMart], media_imp: FilerMediaImporter, reg_file_cb, skip_net: bool) -> None:
        # Ensure skeleton pages exist even when setup_autism31_portal runs standalone in tests before import_wordpress
        ia_path = Path(__file__).resolve().parents[2] / "ia_autism31.json"
        ia_cfg = json.loads(ia_path.read_text(encoding="utf-8"))

        home = Page.objects.filter(path="/").first()
        if home is None:
            home = Page.objects.create(
                title=ia_cfg["site_title"],
                slug="",
                parent=None,
                layout_key="home",
                is_published=True,
                active=True,
            )
        elif home.layout_key != "home":
            home.layout_key = "home"
            home.save(update_fields=["layout_key"])

        pages_by_path: dict[str, Page] = {p.path: p for p in Page.objects.all()}
        pages_by_path["/"] = home

        for sk in ia_cfg.get("skeleton_pages", []):
            p_path = sk["path"]
            if p_path in pages_by_path:
                pg = pages_by_path[p_path]
                upd: list[str] = []
                if sk.get("layout_key") and pg.layout_key != sk["layout_key"]:
                    pg.layout_key = sk["layout_key"]
                    upd.append("layout_key")
                if sk.get("menu_title") and pg.menu_title != sk["menu_title"]:
                    pg.menu_title = sk["menu_title"]
                    upd.append("menu_title")
                if upd:
                    pg.save(update_fields=upd)
                continue
            parent_p = sk.get("parent_path", "/")
            parent_obj = None if parent_p == "/" and p_path.count("/") == 2 else pages_by_path.get(parent_p)
            pg = Page(
                slug=sk["slug"],
                parent=parent_obj,
                title=sk["title"],
                menu_title=sk.get("menu_title", ""),
                lead=sk.get("lead", ""),
                layout_key=sk.get("layout_key", ""),
                position=int(sk.get("position", 0)),
                in_navigation=bool(sk.get("in_navigation", True)),
                is_published=True,
                active=True,
            )
            pg.full_clean()
            pg.save()
            pages_by_path[pg.path] = pg

        def _set_blocks(pg: Page, specs: list[tuple[str, dict[str, Any]]]) -> None:
            ContentBlock.objects.filter(entity=pg).delete()
            for pos, (bt, bd) in enumerate(specs):
                ContentBlock.objects.create(
                    entity=pg,
                    position=pos,
                    block_type=bt,
                    data=block_registry.validate(bt, bd),
                )

        # 1. Home page '/' — live EDW highlights DataMart + editorial FAQ below photographic sections
        _set_blocks(
            home,
            [
                (
                    "datamart_embed",
                    {
                        "data_mart_id": dms["own_highlights"].pk,
                        "title": "Последние события и отчёты «Синей птицы»",
                        "limit": 4,
                        "view": "tile",
                        "template_name": "data_mart_no_tree",
                        "show_tree": False,
                        "grid_class": "ex-dm-teaser",
                        "date_filter": "off",
                    },
                ),
                (
                    "faq",
                    {
                        "title": "Частые вопросы родителей и благотворителей",
                        "items": [
                            {
                                "question": "С чего начать семье, если у ребёнка подозревают или диагностировали РАС?",
                                "answer": "Запишитесь на [бесплатную первичную консультацию](/roditelyam/konsultaciya/) онлайн или по телефону координатора [+7 (4722) 37-17-85](tel:+74722371785). Специалист поможет выстроить индивидуальный [маршрут ранней помощи](/roditelyam/marshruty-pomoshhi/) без ожидания и сложных формальностей.",
                            },
                            {
                                "question": "Платные ли первичные консультации и занятия в центре «Синяя птица»?",
                                "answer": "Первичные консультации и занятия в рамках действующих грантовых и благотворительных программ проводятся для семей бесплатно благодаря поддержке жертвователей и партнёров.",
                            },
                            {
                                "question": "Как проверить, на что направляются благотворительные пожертвования?",
                                "answer": "В разделе [«Отчёты и официальные документы»](/otchety/) ежемесячно публикуются ведомости поступлений и расходов, а также годовые публичные отчёты, отмеченные «Золотым стандартом» отчётности НКО и рейтингом RAEX.",
                            },
                        ],
                    },
                ),
            ],
        )

        # 2. /proekty/
        if "/proekty/" in pages_by_path:
            _set_blocks(
                pages_by_path["/proekty/"],
                [
                    (
                        "datamart_embed",
                        {
                            "data_mart_id": dms["projects"].pk,
                            "title": "Программы, студии и социальные проекты",
                            "limit": 12,
                            "view": "tile",
                            "template_name": "data_mart",
                            "show_tree": True,
                        },
                    ),
                ],
            )

        # 3. /otchety/ (with v0.2 interactive temporal toolbar + rubric facet sidebar)
        if "/otchety/" in pages_by_path:
            _set_blocks(
                pages_by_path["/otchety/"],
                [
                    (
                        "datamart_embed",
                        {
                            "data_mart_id": dms["reports"].pk,
                            "title": "Ежемесячные, годовые и финансовые отчёты",
                            "limit": 20,
                            "view": "list",
                            "template_name": "data_mart_no_tree",
                            "show_tree": False,
                            "date_filter": "toolbar",
                            "date_label": "Период отчётов",
                        },
                    ),
                ],
            )

        # 4. /o-nas/komanda/
        if "/o-nas/komanda/" in pages_by_path:
            _set_blocks(
                pages_by_path["/o-nas/komanda/"],
                [
                    (
                        "datamart_embed",
                        {
                            "data_mart_id": dms["team"].pk,
                            "title": "Специалисты семейного центра",
                            "limit": 48,
                            "view": "tile",
                            "template_name": "data_mart_no_tree",
                            "show_tree": False,
                        },
                    ),
                ],
            )

        # 5. /news/ (with v0.2 temporal toolbar + origin facet separating Bluebird news from archive digest)
        if "/news/" in pages_by_path:
            _set_blocks(
                pages_by_path["/news/"],
                [
                    (
                        "datamart_embed",
                        {
                            "data_mart_id": dms["news"].pk,
                            "title": "Новости центра и информационный архив",
                            "limit": 12,
                            "view": "tile",
                            "template_name": "data_mart",
                            "show_tree": True,
                            "date_filter": "toolbar",
                            "date_label": "Период публикаций",
                        },
                    ),
                ],
            )

        # 5b. /o-nas/smi/ — external press redirect publications DataMart
        if "/o-nas/smi/" in pages_by_path:
            _set_blocks(
                pages_by_path["/o-nas/smi/"],
                [
                    (
                        "datamart_embed",
                        {
                            "data_mart_id": dms["smi"].pk,
                            "title": "Публикации и репортажи СМИ о «Синей птице»",
                            "limit": 12,
                            "view": "tile",
                            "template_name": "data_mart_no_tree",
                            "show_tree": False,
                            "date_filter": "toolbar",
                            "date_label": "Период публикаций в СМИ",
                        },
                    ),
                ],
            )

        # 6. /roditelyam/konsultaciya/ — append Zero-PII consultation_intake form_embed after intro blocks
        if "/roditelyam/konsultaciya/" in pages_by_path:
            kons_pg = pages_by_path["/roditelyam/konsultaciya/"]
            existing_blocks = list(ContentBlock.objects.filter(entity=kons_pg).order_by("position", "id"))
            has_form = any(b.block_type == "form_embed" for b in existing_blocks)
            if not has_form:
                for idx, blk in enumerate(existing_blocks):
                    if blk.position != idx:
                        blk.position = idx
                        blk.save(update_fields=["position"])
                ContentBlock.objects.create(
                    entity=kons_pg,
                    position=len(existing_blocks),
                    block_type="form_embed",
                    data=block_registry.validate(
                        "form_embed",
                        {
                            "form_slug": "consultation_intake",
                            "title": "Онлайн-запись на первичную консультацию",
                        },
                    ),
                )

        # 7. /help/ — import QR images & downloadable bank slips into Filer + LegacyRedirect
        if "/help/" in pages_by_path:
            help_pg = pages_by_path["/help/"]
            help_pg.layout_key = "help"
            help_pg.save(update_fields=["layout_key"])

            slip_items: list[dict[str, Any]] = []
            if not skip_net:
                for qr_path, qr_title in (
                    ("/wp-content/uploads/2024/05/large_qr-kod.jpg", "QR-код Сбербанк / СБП — БРОО Синяя птица"),
                    ("/wp-content/uploads/2024/05/vtb_oplata_po_qr-kodu.jpg", "QR-код ВТБ / СБП — БРОО Синяя птица"),
                ):
                    media_imp.import_url(qr_path, title=qr_title, register_redirect_cb=reg_file_cb)

                for slip_path, slip_title in (
                    ("/wp-content/uploads/files/kvit_sb_blue_bird.pdf", "Квитанция для пожертвования в отделении Сбербанка (PDF)"),
                    ("/wp-content/uploads/files/kvit_blue_bird.rtf", "Заполненный бланк банковской квитанции «Синяя птица» (RTF)"),
                ):
                    imp = media_imp.import_url(slip_path, title=slip_title, register_redirect_cb=reg_file_cb)
                    if imp:
                        slip_items.append({"file_id": imp[0], "title": slip_title, "description": "Готовый бланк с реквизитами БРОО «Синяя птица»"})

            help_blocks: list[tuple[str, dict[str, Any]]] = []
            if slip_items:
                help_blocks.append(
                    (
                        "file_attachments",
                        {
                            "title": "Квитанции для оплаты в отделении банка",
                            "items": slip_items,
                        },
                    )
                )
            help_blocks.append(
                (
                    "callout",
                    {
                        "style": "info",
                        "title": "Ежемесячная публичная отчётность",
                        "text": "Все поступившие пожертвования и целевые расходы ежемесячно публикуются в разделе [«Отчёты и документы»](/otchety/). Для корпоративных благотворителей и договоров пожертвования напишите на почту [autism-31@yandex.ru](mailto:autism-31@yandex.ru).",
                    },
                )
            )
            _set_blocks(help_pg, help_blocks)

    def _seed_feeds(self, own_dm: DataMart) -> None:
        SyndicationFeed.objects.update_or_create(
            slug="main",
            defaults={
                "title": "БРОО «Синяя птица» — Новости и отчёты",
                "path": "/feeds/main.xml",
                "adapter_key": "rss2_media",
                "data_mart": own_dm,
                "limit": 40,
                "is_active": True,
            },
        )

    def _seed_accounts(self) -> None:
        User = get_user_model()
        chief_pwd = os.environ.get("CHIEF_ADMIN_PASSWORD", "").strip()
        if chief_pwd:
            chief, created = User.objects.get_or_create(
                username="chief",
                defaults={"email": ngo_portal_context(None)["ngo_email"], "is_staff": True, "is_superuser": True},
            )
            if created or not chief.is_superuser:
                chief.is_staff = True
                chief.is_superuser = True
            chief.set_password(chief_pwd)
            chief.save()
            Person.objects.update_or_create(
                slug="chief-service",
                defaults={
                    "user": chief,
                    "name": "Главный редактор «Синей птицы»",
                    "role": roles.EDITOR_IN_CHIEF,
                    "is_service_agent": True,
                    "is_published": False,
                    "active": True,
                },
            )

        mcp_pwd = os.environ.get("MCP_AGENT_PASSWORD", "").strip()
        if mcp_pwd:
            mcp_user, _ = User.objects.get_or_create(
                username="mcp_agent",
                defaults={"email": "mcp-bluebird@infolabs.ru", "is_staff": True, "is_superuser": False},
            )
            mcp_user.is_staff = True
            mcp_user.is_superuser = False
            mcp_user.set_password(mcp_pwd)
            mcp_user.save()

            # Explicit least-privilege permissions for webmaster MCP contour (NEVER FormSubmission!)
            allowed_models = (Page, Publication, Person, ContentBlock, DataMart, Term, Poll, PollOption, FormDefinition, LegacyRedirect)
            cts = ContentType.objects.get_for_models(*allowed_models).values()
            perms = Permission.objects.filter(content_type__in=list(cts))
            mcp_user.user_permissions.set(perms)

            Person.objects.update_or_create(
                slug="mcp-bluebird-agent",
                defaults={
                    "user": mcp_user,
                    "name": "ИИ-вебмастер «Синей птицы» (MAX)",
                    "role": roles.EDITOR,
                    "is_service_agent": True,
                    "is_published": False,
                    "active": True,
                },
            )
