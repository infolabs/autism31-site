"""Unpack remaining portal PDF stubs into full, structured editorial web pages:
1. /roditelyam/marshruty-pomoshhi/ (Page) — 11 family life-situation routes from 35-page PDF
2. /roditelyam/gos-zanyatiya/ (Page) — structured 3-track state services guide + infographic
3. /o-nas/otzyvy/ (Page) — 26 parent testimonials + 5 partner reviews + 16-photo gallery from 2025 PDF
4. /otchety/49.html (Publication) — 2023 Public Annual Report (KPIs, cover, revenues/expenses, 7 projects)
5. /otchety/50.html (Publication) — 2024 Public Annual Report (KPIs, director quote, slides, chronology, financials, projects)
6. /otchety/46.html (Publication) — Ministry of Justice NKO statutory reports (intro + deduplicated 2016–2025 PDFs)
"""
from __future__ import annotations

import html
import io
import json
import re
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


DATA_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "unpacked_portal_pdfs.json"


def _find_existing_file_id(entity_id: int, fallback_substr: str = "") -> int | None:
    for b in ContentBlock.objects.filter(entity_id=entity_id, block_type__in=("file_attachments", "figure")):
        d = b.data or {}
        if b.block_type == "figure" and d.get("file_id"):
            if FilerFile.objects.filter(pk=d["file_id"]).exists():
                return int(d["file_id"])
        for it in d.get("items") or []:
            fid = it.get("file_id")
            if fid and FilerFile.objects.filter(pk=fid).exists():
                return int(fid)
    if fallback_substr:
        f = FilerFile.objects.filter(original_filename__icontains=fallback_substr).first()
        if f:
            return f.pk
    return None


def _replace_blocks(entity, blocks_payload: list[tuple[str, dict[str, Any]]]) -> None:
    ContentBlock.objects.filter(entity_id=entity.pk).delete()
    for pos, (btype, bdata) in enumerate(blocks_payload):
        ContentBlock.objects.create(
            entity=entity,
            position=pos,
            block_type=btype,
            data=bdata,
        )


class Command(BaseCommand):
    help = "Unpack remaining PDF-stub pages & annual reports into full editorial web layouts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--assets-dir",
            default="",
            help="Directory containing extracted WebP slides & review photos.",
        )
        parser.add_argument(
            "--generate-placeholder-assets",
            action="store_true",
            help="Create lightweight synthetic WebP images when assets-dir is omitted (for CI/unit tests).",
        )
        parser.add_argument(
            "--skip-rag",
            action="store_true",
            help="Skip ONNX Hybrid RAG chunk re-indexing.",
        )

    def _ensure_img(
        self,
        folder: Folder,
        filename: str,
        assets_dir: Path | None,
        placeholder: bool,
        size: tuple[int, int] = (1600, 900),
    ) -> FilerImage | None:
        existing = FilerImage.objects.filter(folder=folder, original_filename=filename).order_by("-pk").first()
        raw: bytes | None = None
        if assets_dir and (assets_dir / filename).is_file():
            raw = (assets_dir / filename).read_bytes()
        elif existing is not None:
            return existing
        elif placeholder:
            buf = io.BytesIO()
            PilImage.new("RGB", size, (32, 44, 156)).save(buf, format="WEBP")
            raw = buf.getvalue()
        if raw is None:
            return existing
        if existing is not None:
            try:
                if existing.size == len(raw):
                    return existing
            except Exception:
                pass
            existing.file.save(filename, ContentFile(raw), save=True)
            return existing
        return FilerImage.objects.create(
            folder=folder,
            original_filename=filename,
            name=filename.rsplit(".", 1)[0],
            file=ContentFile(raw, name=filename),
        )

    def handle(self, *args, **options):
        data: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        assets_opt = (options.get("assets_dir") or "").strip()
        assets_dir = Path(assets_opt) if assets_opt else None
        placeholder = bool(options.get("generate_placeholder_assets"))

        folder_reports, _ = Folder.objects.get_or_create(name="Годовые отчёты")
        folder_reviews, _ = Folder.objects.get_or_create(name="Отзывы и партнёры")

        touched_entities: list[Any] = []

        with suspend_knowledge_signals(), transaction.atomic():
            # ==================================================================
            # 1. /roditelyam/marshruty-pomoshhi/ — 11 Family Life-Situation Routes
            # ==================================================================
            p_routes = Page.objects.filter(path="/roditelyam/marshruty-pomoshhi/").first()
            if p_routes is not None:
                pdf_routes_id = _find_existing_file_id(p_routes.pk, "marshruty_pomoschi")
                p_routes.lead = (
                    "Пошаговый навигатор для родителей Белгородской области в 11 жизненных ситуациях: "
                    "от первой диагностики и служб ранней помощи до ПМПК, оформления инвалидности, детского сада, школы и кружков."
                )
                p_routes.geo_summary = (
                    "Сборник из 11 пошаговых маршрутов помощи семьям, воспитывающим детей с расстройствами аутистического спектра (РАС) "
                    "и другими ментальными нарушениями в Белгородской области: куда обратиться, какие документы подготовить и как защитить права ребёнка."
                )
                p_routes.key_facts = [
                    "11 пошаговых инструкций: диагностика, ранняя помощь (0–4 года), ПМСС, запись к врачу, МСЭ, детский сад, школа, ПМПК и Навигатор31",
                    "Прямые контакты учреждений образования, здравоохранения и комиссий ПМПК г. Белгорода и Белгородской области",
                    "Актуальные перечни документов и законные сроки рассмотрения обращений (включая 30-дневный порядок обжалования МСЭ)",
                ]
                p_routes.meta_description = p_routes.lead[:250]
                p_routes.save()

                toc_chips = "".join(
                    f'<a class="bb-wings-toc__chip" href="#{r["id"]}"><strong>{r["num"]}</strong> {html.escape(r["title"])}</a>'
                    for r in data["family_routes"]
                )
                route_cards: list[str] = []
                for r in data["family_routes"]:
                    bullets: list[str] = []
                    for blk in r["blocks"]:
                        clean = re.sub(r"^[•❖➢\-]+\s*", "", blk).strip()
                        if not clean or clean.isupper() and len(clean) < 45:
                            continue
                        bullets.append(f"<li>{html.escape(clean)}</li>")
                    ul_html = "<ul>" + "".join(bullets[:10]) + "</ul>" if bullets else ""
                    route_cards.append(
                        f'<article class="bb-route-card" id="{r["id"]}">'
                        f'<div class="bb-route-card__head">'
                        f'<div class="bb-route-card__title-wrap">'
                        f'<span class="bb-route-card__num">Маршрут {r["num"]}</span>'
                        f'<h2 class="bb-route-card__title">{html.escape(r["title"])}</h2>'
                        f"</div>"
                        f'<span class="mk-cv-tag">{html.escape(r["pages"])}</span>'
                        f"</div>"
                        f'<p class="bb-route-card__sub">{html.escape(r["summary"])}</p>'
                        f"{ul_html}"
                        f"</article>"
                    )

                routes_blocks: list[tuple[str, dict[str, Any]]] = [
                    (
                        "step_timeline",
                        {
                            "title": "Базовый алгоритм семьи: первые 5 шагов",
                            "subtitle": "Если вы заметили трудности в развитии речи, контакта, игры или поведения ребёнка в возрасте 1,5–3 лет и старше.",
                            "items": [
                                {"step": "01", "badge": "Скрининг и врачи", "title": "Обращение к педиатру, неврологу и детскому психиатру", "text": "В 2 года в поликлиниках проводится скрининг на РАС. Запишитесь через Госуслуги, портал 2dr.ru или по номеру 122 для комплексного обследования (психиатр, невролог, сурдолог, генетик)."},
                                {"step": "02", "badge": "0–4 года", "title": "Подключение к службам ранней помощи", "text": "Не дожидаясь оформления инвалидности, обратитесь в Службу ранней помощи системы образования (детский сад № 82 «Родничок», НМИЦ на ул. Попова, 25а) или Дом ребёнка (ул. Архиерейская, 6)."},
                                {"step": "03", "badge": "ПМПК", "title": "Получение заключения ПМПК для детского сада и школы", "text": "Территориальная (ул. Попова, 25а) или Центральная ПМПК определяет адаптированную образовательную программу (АООП), необходимость логопеда, дефектолога, психолога и тьютора."},
                                {"step": "04", "badge": "МСЭ и ИПРА", "title": "Оформление инвалидности и индивидуальной программы реабилитации", "text": "Поликлиника оформляет направление по форме 088/у и передаёт его в Бюро МСЭ. При несогласии с решением семья вправе обжаловать его в течение 30 дней."},
                                {"step": "05", "badge": "Сообщество и занятия", "title": "Комплексная поддержка семьи в БРОО «Синяя птица»", "text": "Запишитесь на бесплатную первичную консультацию координатора семейного центра, чтобы подобрать коррекционные занятия, мастерские и родительский клуб «Со-общение»."},
                            ],
                        },
                    ),
                    (
                        "rich_text",
                        {
                            "html": (
                                '<nav class="bb-wings-toc" aria-label="Оглавление маршрутов помощи">'
                                '<h2 class="bb-wings-toc__title">Все 11 маршрутов по жизненным ситуациям — быстрый переход</h2>'
                                f'<div class="bb-wings-toc__grid">{toc_chips}</div>'
                                "</nav>"
                                f'<div class="bb-routes-stack">{"".join(route_cards)}</div>'
                            )
                        },
                    ),
                    (
                        "faq",
                        {
                            "title": "Частые вопросы родителей по маршрутам помощи",
                            "items": [
                                {
                                    "question": "Нужно ли ждать оформления инвалидности, чтобы начать бесплатные занятия ранней помощи?",
                                    "answer": "Нет. Службы ранней помощи системы образования и здравоохранения Белгородской области, а также первичная консультация в БРОО «Синяя птица» доступны семьям сразу при выявлении особенностей развития, без справки МСЭ.",
                                },
                                {
                                    "question": "Обязана ли школа или детский сад предоставить логопеда и дефектолога по заключению ПМПК?",
                                    "answer": "Да. Заключение ПМПК является для родителя рекомендательным, но после предъявления его в образовательную организацию становится обязательным для исполнения учреждением: создаются специальные условия, расписание специалистов и адаптированная программа (АООП).",
                                },
                                {
                                    "question": "В какой срок можно обжаловать отказ Бюро медико-социальной экспертизы (МСЭ)?",
                                    "answer": "Решение первичного Бюро МСЭ можно обжаловать в Главное бюро МСЭ по Белгородской области в течение 30 дней (1 месяца) с момента получения решения — через бюро, проводившее освидетельствование, в Главное бюро напрямую или через портал Госуслуг.",
                                },
                                {
                                    "question": "Как записать ребёнка с ОВЗ на бесплатные кружки дополнительного образования?",
                                    "answer": "Через региональный портал «Навигатор дополнительного образования Белгородской области» (Навигатор31) с авторизацией через Госуслуги: в фильтрах поиска можно выбрать муниципалитет, возраст и адаптированные программы для детей с особенностями здоровья.",
                                },
                            ],
                        },
                    ),
                    (
                        "callout",
                        {
                            "style": "accent",
                            "title": "Нужна личная помощь с выбором маршрута в Белгороде?",
                            "text": "Консультант семейного центра «Синяя птица» бесплатно поможет разобрать вашу ситуацию, подготовить документы на ПМПК или МСЭ и подобрать занятия. Запись по телефону +7 (4722) 37-17-85 или онлайн на странице первичной консультации.",
                        },
                    ),
                ]
                if pdf_routes_id:
                    routes_blocks.append((
                        "file_attachments",
                        {
                            "title": "Полный сборник маршрутов для скачивания и печати",
                            "items": [
                                {
                                    "file_id": pdf_routes_id,
                                    "title": "Сборник маршрутов помощи в жизненных ситуациях, связанных с жизнеустройством ребёнка с ментальными нарушениями (35 стр.)",
                                    "description": "Подробное методическое пособие БРОО «Синяя птица» со всеми адресами районных служб, бланками и приложениями.",
                                }
                            ],
                        },
                    ))
                _replace_blocks(p_routes, routes_blocks)
                touched_entities.append(p_routes)

            # ==================================================================
            # 2. /roditelyam/gos-zanyatiya/ — State Free Classes Guide + Figure
            # ==================================================================
            p_gos = Page.objects.filter(path="/roditelyam/gos-zanyatiya/").first()
            if p_gos is not None:
                fig_gos_id = _find_existing_file_id(p_gos.pk, "155858")
                p_gos.lead = (
                    "Куда обратиться в Белгороде за бесплатной ранней помощью и коррекционными занятиями "
                    "в государственных учреждениях в зависимости от возраста ребёнка (от рождения до 18 лет)."
                )
                p_gos.geo_summary = (
                    "Памятка для семей Белгорода и Белгородской области о государственных службах бесплатной ранней и коррекционной помощи "
                    "детям с ОВЗ и ментальными нарушениями (0–3 года, 1–4 года, 3–18 лет) и правах ребёнка по заключению ПМПК."
                )
                p_gos.key_facts = [
                    "От рождения до 3 лет: Служба ранней помощи МБДОУ Детский сад № 82 «Родничок» и МБУ «ЦППМСП» г. Белгорода",
                    "От 1 года до 4 лет: Центр ранней помощи ОГКУЗ «Белгородский дом ребёнка специализированный» (ул. Архиерейская, 6)",
                    "От 3 до 18 лет: Региональный центр психолого-медико-социального сопровождения (ул. Привольная, 1)",
                ]
                p_gos.meta_description = p_gos.lead[:250]
                p_gos.save()

                gos_blocks: list[tuple[str, dict[str, Any]]] = [
                    (
                        "feature_cards",
                        {
                            "title": "Государственные учреждения бесплатной помощи по возрасту ребёнка",
                            "subtitle": "Сохраните контакты профильных центров Белгорода или откройте памятку в полном размере ниже.",
                            "columns": "3",
                            "items": [
                                {
                                    "badge": "От рождения до 3 лет",
                                    "icon": "",
                                    "title": "Службы ранней помощи в системе образования",
                                    "text": "1) МБДОУ Детский сад № 82 «Родничок»: г. Белгород, пр-т Славы, д. 129А, тел. +7 (4722) 32-31-11. 2) Отдел сопровождения детей с ОВЗ МБУ «ЦППМСП»: г. Белгород, ул. Попова, д. 25А, тел. +7 (4722) 38-06-91.",
                                    "tags": ["0–3 года", "Бесплатно", "Образование"],
                                    "url": "/roditelyam/marshruty-pomoshhi/#route-02",
                                    "link_label": "Маршрут ранней помощи",
                                },
                                {
                                    "badge": "От 1 года до 4 лет",
                                    "icon": "",
                                    "title": "Центр ранней помощи детям и сопровождения семей",
                                    "text": "ОГКУЗ «Белгородский дом ребёнка специализированный»: г. Белгород, ул. Архиерейская, д. 6, тел. +7 (4722) 54-91-01. Междисциплинарная помощь малышам с задержкой речевого и психомоторного развития.",
                                    "tags": ["1–4 года", "Здравоохранение"],
                                    "url": "/roditelyam/marshruty-pomoshhi/#route-03",
                                    "link_label": "Как записаться",
                                },
                                {
                                    "badge": "От 3 до 18 лет",
                                    "icon": "",
                                    "title": "Региональный центр психолого-медико-социального сопровождения",
                                    "text": "ОГБУ «БРЦ ПМСС»: г. Белгород, ул. Привольная, д. 1, тел. +7 (4722) 20-53-89. Диагностика, коррекционно-развивающие занятия с психологом, логопедом, дефектологом и Центральная ПМПК.",
                                    "tags": ["3–18 лет", "ПМСС и ЦПМПК"],
                                    "url": "/roditelyam/marshruty-pomoshhi/#route-04",
                                    "link_label": "Порядок обращения",
                                },
                            ],
                        },
                    ),
                    (
                        "callout",
                        {
                            "style": "info",
                            "title": "Важное право семьи при наличии заключения ПМПК",
                            "text": "Если у ребёнка есть заключение ПМПК, где рекомендованы занятия с коррекционными педагогами (логопедом, дефектологом, педагогом-психологом), образовательная организация обязана включить эти занятия в адаптированную образовательную программу, составить расписание и обеспечить кадровые и методические условия.",
                        },
                    ),
                ]
                if fig_gos_id:
                    gos_blocks.append((
                        "figure",
                        {
                            "file_id": fig_gos_id,
                            "align": "center",
                            "caption": "Памятка БРОО «Синяя птица»: бесплатные коррекционные занятия в государственных учреждениях г. Белгорода",
                            "author": "",
                            "alt": "Бесплатные коррекционные занятия в государственных учреждениях Белгорода",
                        },
                    ))
                _replace_blocks(p_gos, gos_blocks)
                touched_entities.append(p_gos)

            # ==================================================================
            # 3. /o-nas/otzyvy/ — 26 Parent Reviews + 5 Partner Quotes + Photos
            # ==================================================================
            p_rev = Page.objects.filter(path="/o-nas/otzyvy/").first()
            if p_rev is not None:
                pdf_rev_id = _find_existing_file_id(p_rev.pk, "otzyvy-2025")
                p_rev.lead = (
                    "2025 год от «первых лиц»: живые истории мам и пап наших воспитанников, слова благодарности педагогам "
                    "и оценка работы семейного центра партнёрами и коллегами по некоммерческому сектору."
                )
                p_rev.geo_summary = (
                    "Сборник подлинных отзывов родителей подопечных БРОО «Синяя птица», корпоративных благотворителей, "
                    "экспертов НКО и Уполномоченного по правам ребёнка в Белгородской области по итогам работы центра."
                )
                p_rev.key_facts = [
                    "26 развёрнутых отзывов семей о динамике речи, социализации, бытовых навыках и родительском клубе",
                    "Официальная оценка Уполномоченного по правам ребёнка в Белгородской области Галины Пятых",
                    "Отзывы постоянных партнёров и благотворителей центра",
                ]
                p_rev.meta_description = p_rev.lead[:250]
                p_rev.save()

                rev_photo_items = []
                for idx in range(1, 17):
                    fn = f"otzyvy-2025-{idx:02d}.webp"
                    im = self._ensure_img(folder_reviews, fn, assets_dir, placeholder, size=(1200, 900))
                    if im is not None:
                        rev_photo_items.append({
                            "file_id": im.pk,
                            "caption": "",
                            "author": "Архив БРОО «Синяя птица»",
                            "alt": f"Занятия и события семейного центра Синяя птица — кадр {idx}",
                        })

                partner_cards_html = "".join(
                    '<article class="bb-review-card bb-review-card--partner">'
                    f'<p class="bb-review-card__quote">«{html.escape(pr["quote"])}»</p>'
                    '<div class="bb-review-card__foot">'
                    f'<span class="bb-review-card__author">{html.escape(pr["author"])}</span>'
                    f'<span class="bb-review-card__role">{html.escape(pr["role"])}</span>'
                    "</div></article>"
                    for pr in data["partner_reviews_2025"]
                )

                parent_cards_html = "".join(
                    '<article class="bb-review-card">'
                    f'<p class="bb-review-card__quote">«{html.escape(rv["quote"])}»</p>'
                    '<div class="bb-review-card__foot">'
                    f'<span class="bb-review-card__author">{html.escape(rv["author"])}</span>'
                    '<span class="bb-review-card__role">Семья подопечного БРОО «Синяя птица»</span>'
                    "</div></article>"
                    for rv in data["parent_reviews_2025"]
                )

                gp = data["galina_pyatykh_comment"]
                rev_blocks: list[tuple[str, dict[str, Any]]] = [
                    (
                        "metrics_kpi",
                        {
                            "title": "Обратная связь семей и партнёров",
                            "items": [
                                {"value": "26", "unit": "семей", "label": "поделились личными историями перемен за 2025 год", "note": ""},
                                {"value": "200+", "unit": "детей", "label": "получают бесплатную комплексную помощь в одном месте", "note": ""},
                                {"value": "17", "unit": "направлений", "label": "от логопеда и АФК до кулинарной, швейной и театральной студий", "note": ""},
                                {"value": "5", "unit": "партнёров", "label": "официальные отклики коллег по сектору и бизнеса", "note": ""},
                            ],
                        },
                    ),
                    (
                        "official_comment",
                        {
                            "person_id": None,
                            "logo_file_id": None,
                            "origin_name": gp["origin_name"],
                            "bind_to": gp["bind_to"],
                            "text": gp["text"],
                            "origin_url": "",
                        },
                    ),
                    (
                        "rich_text",
                        {
                            "html": (
                                "<h2>Партнёры и коллеги по сектору о «Синей птице»</h2>"
                                f'<div class="bb-reviews-grid">{partner_cards_html}</div>'
                            )
                        },
                    ),
                ]
                if rev_photo_items:
                    rev_blocks.append((
                        "gallery",
                        {
                            "title": "Жизнь центра глазами родителей и педагогов",
                            "layout": "showcase",
                            "items": rev_photo_items,
                        },
                    ))
                rev_blocks.append((
                    "rich_text",
                    {
                        "html": (
                            "<h2>Голоса родителей: 2025 год от «первых лиц»</h2>"
                            "<p>Каждая цитата ниже — прямая речь мам и пап из ежегодного сборника обратной связи семейного центра «Синяя птица».</p>"
                            f'<div class="bb-reviews-grid">{parent_cards_html}</div>'
                        )
                    },
                ))
                if pdf_rev_id:
                    rev_blocks.append((
                        "file_attachments",
                        {
                            "title": "Оригинальный иллюстрированный сборник отзывов",
                            "items": [
                                {
                                    "file_id": pdf_rev_id,
                                    "title": "Сборник «Отзывы 2025 года — 2025 год от первых лиц» (12 полос, с фотографиями семей)",
                                    "description": "Полная PDF-версия буклета с отзывами родителей, благотворителей и партнёров БРОО «Синяя птица».",
                                }
                            ],
                        },
                    ))
                _replace_blocks(p_rev, rev_blocks)
                touched_entities.append(p_rev)

            # ==================================================================
            # 4. /otchety/49.html — Public Annual Report 2023
            # ==================================================================
            pub49 = Publication.objects.filter(pk=49).first()
            if pub49 is not None:
                pdf49_id = _find_existing_file_id(49, "2023_god")
                cover23 = self._ensure_img(folder_reports, "otchet_2023_p1.webp", assets_dir, placeholder)

                pub49.title = "Годовой публичный отчёт за 2023 год"
                pub49.lead = (
                    "Финансовый и программный отчёт БРОО «Синяя птица» за 2023 год: источники финансирования, "
                    "структура целевых расходов и итоги реализации 7 грантовых и региональных социальных проектов."
                )
                pub49.geo_summary = (
                    "Публичный годовой отчёт БРОО «Синяя птица» за 2023 год: поступления составили 8 584 648,49 руб., "
                    "целевые программные расходы (с учётом переходящих грантов 2022 года) — 10 406 750,73 руб. по 7 проектам поддержки детей с РАС."
                )
                pub49.key_facts = [
                    "Поступления за 2023 год: 8 584 648,49 ₽ (Фонд президентских грантов, областные субсидии, бизнес и частные доноры)",
                    "Целевые расходы за 2023 год: 10 406 750,73 ₽ (с учётом переходящих целевых средств проектов 2022–2023 гг.)",
                    "Реализованы 7 проектов: «Шпаргалка», «ProТворчество», «ProРазвитие», «ProСпорт», «ProНавыки», Центр поддержки родителей и «Рюкзачок»",
                ]
                pub49.meta_description = pub49.lead[:250]
                if cover23 is not None:
                    try:
                        pub49.og_image_path = cover23.url
                    except Exception:
                        pass
                pub49.save()

                if cover23 is not None:
                    EntityImage.objects.filter(entity=pub49).exclude(image=cover23).delete()
                    EntityImage.objects.update_or_create(entity=pub49, image=cover23, defaults={"order": 0})

                b49: list[tuple[str, dict[str, Any]]] = [
                    (
                        "metrics_kpi",
                        {
                            "title": "Ключевые финансовые показатели 2023 года",
                            "items": [
                                {"value": "8,58", "unit": "млн ₽", "label": "поступления грантов, субсидий и пожертвований за 2023 год", "note": ""},
                                {"value": "10,41", "unit": "млн ₽", "label": "целевые расходы на занятия, специалистов и оснащение центра", "note": ""},
                                {"value": "7", "unit": "проектов", "label": "грантовых и региональных программ помощи детям и родителям", "note": ""},
                                {"value": "80,5%", "unit": "бюджета", "label": "оплата труда педагогов, логопедов, психологов и дефектологов", "note": ""},
                            ],
                        },
                    ),
                ]
                if cover23 is not None:
                    b49.append((
                        "figure",
                        {
                            "file_id": cover23.pk,
                            "align": "wide",
                            "caption": "Обложка публичного годового отчёта БРОО «Синяя птица» за 2023 год",
                            "author": "",
                            "alt": "Публичный годовой отчёт БРОО Синяя птица за 2023 год",
                        },
                    ))
                b49.extend([
                    (
                        "comparison_table",
                        {
                            "title": "Поступления денежных средств за 2023 год",
                            "headers": ["Источник финансирования", "Направление / проект", "Сумма, ₽"],
                            "rows": [
                                {"cells": ["Грант Фонда президентских грантов", "Учебный клуб «Шпаргалка»", "4 766 385,39"], "highlight": False},
                                {"cells": ["Субсидия администрации Белгородской области", "Адаптивный клуб «ProСпорт»", "900 000,00"], "highlight": False},
                                {"cells": ["Субсидия администрации Белгородской области", "Центр социально-бытовой и трудовой адаптации «ProНавыки»", "999 635,00"], "highlight": False},
                                {"cells": ["Пожертвование ООО «Белэнергомаш-БЗЭМ»", "Адаптивный клуб пешего туризма «Рюкзачок»", "164 051,36"], "highlight": False},
                                {"cells": ["Пожертвования юридических лиц", "Текущая уставная деятельность организации", "1 522 000,00"], "highlight": False},
                                {"cells": ["Пожертвования физических лиц", "Текущая уставная деятельность и софинансирование", "232 576,74"], "highlight": False},
                                {"cells": ["ИТОГО поступлений в 2023 году", "Все целевые источники", "8 584 648,49"], "highlight": True},
                            ],
                            "caption": "Помимо поступлений 2023 года, в отчётном периоде расходовались переходящие остатки целевых грантов ФПГ и Фонда Потанина 2022 года.",
                        },
                    ),
                    (
                        "comparison_table",
                        {
                            "title": "Структура расходов за 2023 год",
                            "headers": ["Статья расходов", "Сумма, ₽"],
                            "rows": [
                                {"cells": ["Заработная плата специалистов и педагогов", "7 736 237,40"], "highlight": False},
                                {"cells": ["Страховые взносы", "637 149,51"], "highlight": False},
                                {"cells": ["Оборудование и методические пособия для занятий", "376 484,74"], "highlight": False},
                                {"cells": ["Аренда бассейнов для адаптивного плавания", "345 600,00"], "highlight": False},
                                {"cells": ["Расходные материалы для мастерских и занятий", "297 587,52"], "highlight": False},
                                {"cells": ["Коммунальные расходы центра", "227 943,05"], "highlight": False},
                                {"cells": ["Возврат неиспользованных остатков по завершённым грантам и субсидиям", "197 920,07"], "highlight": False},
                                {"cells": ["Техника и компьютерное оснащение", "181 349,00"], "highlight": False},
                                {"cells": ["Оплата обучения родителей", "175 000,00"], "highlight": False},
                                {"cells": ["Офисные, канцелярские расходы, мебель и банковское обслуживание", "231 479,44"], "highlight": False},
                                {"cells": ["ИТОГО расходов за 2023 год", "10 406 750,73"], "highlight": True},
                            ],
                            "caption": "Данные приведены в полном соответствии с публичным финансовым отчётом БРОО «Синяя птица» за 2023 год.",
                        },
                    ),
                    (
                        "feature_cards",
                        {
                            "title": "Целевые программы и проекты 2023 года",
                            "subtitle": "Распределение средств по ключевым проектам помощи детям и родителям.",
                            "columns": "2",
                            "items": [
                                {"badge": "2 547 385 ₽", "icon": "", "title": "Центр коррекции и адаптации «ProРазвитие»", "text": "Поддержан Фондом Владимира Потанина: регулярные занятия специалистов, методические пособия, фанерная мастерская и обучение родителей.", "tags": ["Фонд Потанина"], "url": "", "link_label": ""},
                                {"badge": "2 160 424 ₽", "icon": "", "title": "Учебный клуб «Шпаргалка»", "text": "Поддержан Фондом президентских грантов: подготовка к школе, школьные предметы в адаптированном формате, закупка ноутбуков, МФУ и пособий.", "tags": ["ФПГ"], "url": "", "link_label": ""},
                                {"badge": "2 349 490 ₽", "icon": "", "title": "Инклюзивный центр «ProТворчество»", "text": "Фонд президентских грантов и корпоративные доноры: театральная студия, декорации и костюмы для спектаклей, тренажёры и творческие мастерские.", "tags": ["ФПГ", "Творчество"], "url": "", "link_label": ""},
                                {"badge": "1 095 300 ₽", "icon": "", "title": "Центр социально-бытовой адаптации «ProНавыки»", "text": "Два этапа областной субсидии (2022–2023 и 2023–2024): кулинарная мастерская, социально-бытовое ориентирование и культурно-досуговые выезды.", "tags": ["Субсидия региона"], "url": "", "link_label": ""},
                                {"badge": "926 118 ₽", "icon": "", "title": "Адаптивный клуб «ProСпорт»", "text": "Субсидия Белгородской области и частные пожертвования: аренда бассейнов для адаптивного плавания, тренеры по АФК и спортивный инвентарь.", "tags": ["АФК и плавание"], "url": "", "link_label": ""},
                                {"badge": "630 204 ₽", "icon": "", "title": "Центр поддержки родителей и турклуб «Рюкзачок»", "text": "Психологическая опора для родителей (458 161 ₽) и адаптивный клуб пешего туризма «Рюкзачок» при поддержке ООО «Белэнергомаш-БЗЭМ» (172 043 ₽).", "tags": ["Семья и туризм"], "url": "", "link_label": ""},
                            ],
                        },
                    ),
                ])
                if pdf49_id:
                    b49.append((
                        "file_attachments",
                        {
                            "title": "Оригинал отчёта в формате PDF",
                            "items": [
                                {
                                    "file_id": pdf49_id,
                                    "title": "Публичный годовой отчёт БРОО «Синяя птица» за 2023 год (13 страниц)",
                                    "description": "Полная постатейная расшифровка поступлений и расходов по каждому гранту и проекту за 2023 год.",
                                }
                            ],
                        },
                    ))
                _replace_blocks(pub49, b49)
                touched_entities.append(pub49)

            # ==================================================================
            # 5. /otchety/50.html — Public Annual Report 2024
            # ==================================================================
            pub50 = Publication.objects.filter(pk=50).first()
            if pub50 is not None:
                pdf50_id = _find_existing_file_id(50, "2024-god")
                olga = Person.objects.filter(slug="olga-dimchenko", active=True).first()
                slides24 = []
                slide_meta = [
                    ("otchet_2024_p1.webp", "Обложка публичного годового отчёта БРОО «Синяя птица» за 2024 год"),
                    ("otchet_2024_p4.webp", "Хронология 2024 года: восстановление после обстрела, капремонт и возвращение к очным занятиям"),
                    ("otchet_2024_p6.webp", "Ключевые цифры помощи семьям и детям в 2024 году"),
                    ("otchet_2024_p8.webp", "Руководители направлений и педагогическая команда центра"),
                    ("otchet_2024_p9.webp", "Специалисты коррекционного и творческого блоков «Синей птицы»"),
                ]
                for s_fn, s_cap in slide_meta:
                    im = self._ensure_img(folder_reports, s_fn, assets_dir, placeholder)
                    if im is not None:
                        slides24.append((im, s_cap))

                cover24 = slides24[0][0] if slides24 else None
                pub50.title = "Годовой публичный отчёт за 2024 год"
                pub50.lead = (
                    "Как «Синяя птица» прошла сложнейший 2024 год: восстановление и капитальный ремонт центра в Белгороде, "
                    "помощь более чем 200 детям и 232 родителям, 4 реализованных проекта и полный финансовый отчёт."
                )
                pub50.geo_summary = (
                    "Публичный годовой отчёт БРОО «Синяя птица» за 2024 год: на сопровождении 449 семей, бесплатные занятия посещали более 200 детей "
                    "и 232 родителя по 20 направлениям; совокупный бюджет с остатком составил 19 737 484,04 руб., целевые расходы — 18 130 539,01 руб."
                )
                pub50.key_facts = [
                    "449 семей на сопровождении, более 200 детей и 232 родителя бесплатно получили комплексную помощь в 2024 году",
                    "Капитальный ремонт и полное оснащение семейного центра мебелью, техникой и средствами безопасности (бронеплёнка, аптечки)",
                    "Реализованы 4 крупных проекта и выиграны 3 новых гранта; целевые расходы года составили 18 130 539,01 ₽",
                ]
                pub50.meta_description = pub50.lead[:250]
                if cover24 is not None:
                    try:
                        pub50.og_image_path = cover24.url
                    except Exception:
                        pass
                pub50.save()

                if cover24 is not None:
                    EntityImage.objects.filter(entity=pub50).exclude(image=cover24).delete()
                    EntityImage.objects.update_or_create(entity=pub50, image=cover24, defaults={"order": 0})

                b50: list[tuple[str, dict[str, Any]]] = [
                    (
                        "metrics_kpi",
                        {
                            "title": "2024 год «Синей птицы» в главных цифрах",
                            "items": [
                                {"value": "449", "unit": "семей", "label": "состоят на сопровождении и получают поддержку центра", "note": ""},
                                {"value": "200+", "unit": "детей", "label": "регулярно и бесплатно посещали 20 видов занятий", "note": ""},
                                {"value": "232", "unit": "родителя", "label": "прошли консультации психолога, курс «Ранняя пташка» и тренинги", "note": ""},
                                {"value": "18,13", "unit": "млн ₽", "label": "направлено на работу специалистов и полное обустройство центра", "note": ""},
                            ],
                        },
                    ),
                    (
                        "expert_quote",
                        {
                            "person_id": olga.pk if olga else None,
                            "name": "Ольга Николаевна Димченко",
                            "position": "исполнительный директор БРОО «Синяя птица»",
                            "text": (
                                "2024 год был сложным для нашей организации, как и для всех жителей Белгородской области. "
                                "Благодаря администрации Белгорода и региона в нашем Центре был сделан капитальный ремонт, "
                                "а благодаря Фонду президентских грантов, областным субсидиям и щедрому благотворительному пожертвованию "
                                "Центр полностью укомплектован оборудованием и мебелью. Окружённые поддержкой партнёров и неравнодушных людей, "
                                "мы сохранили уверенность наших семей в том, что они не останутся без помощи. Спасибо всем, кто «подхватил» нас "
                                "в трудный момент и помог снова расправить крылья!"
                            ),
                        },
                    ),
                ]
                if slides24:
                    b50.append((
                        "gallery",
                        {
                            "title": "Иллюстрированные страницы годового отчёта 2024",
                            "layout": "showcase",
                            "items": [
                                {"file_id": im.pk, "caption": cap, "author": "", "alt": cap}
                                for im, cap in slides24
                            ],
                        },
                    ))
                b50.extend([
                    (
                        "step_timeline",
                        {
                            "title": "Хронология 2024 года",
                            "subtitle": "Как команда и семьи сохранили непрерывность занятий и обновили семейный центр.",
                            "items": [
                                {"step": "Январь", "badge": "Восстановление", "title": "Оперативный ремонт после обстрела 30 декабря и старт занятий", "text": "Заменили повреждённые окна, устранили последствия обстрела и уже к середине января возобновили первые очные занятия года."},
                                {"step": "Февраль", "badge": "Безопасность", "title": "Защитные блоки и обучение первой помощи", "text": "Установили защитные укрытия по периметру, а все сотрудники и родители прошли практические курсы оказания первой помощи."},
                                {"step": "Март", "badge": "Дистант", "title": "Временный переход на дистанционное сопровождение", "text": "В период обострения оперативной обстановки педагоги поддерживали детей и родителей онлайн без остановки программ."},
                                {"step": "Май – Июль", "badge": "Капремонт", "title": "Капитальный ремонт центра и очные площадки-партнёры", "text": "В основном помещении стартовал капитальный ремонт за счёт бюджета г. Белгорода, а с июля очные занятия развернулись на базе СОШ № 37 и Научной библиотеки."},
                                {"step": "Октябрь", "badge": "Новоселье", "title": "Возвращение в полностью обновлённый и оснащённый Центр", "text": "Закуплены новая мебель, техника, оснащение актового зала и мастерских; возобновлены все 20 направлений занятий и мероприятий."},
                            ],
                        },
                    ),
                    (
                        "comparison_table",
                        {
                            "title": "Поступления и финансовые ресурсы 2024 года",
                            "headers": ["Источник финансирования", "Целевое назначение / проект", "Сумма, ₽"],
                            "rows": [
                                {"cells": ["Целевой остаток с 2023 года", "«Учебный клуб \"Шпаргалка\"», «ProНавыки», уставная деятельность", "3 851 194,94"], "highlight": False},
                                {"cells": ["Грант Фонда президентских грантов", "«Опора: комплексный центр поддержки семей, воспитывающих детей с ментальными нарушениями»", "8 050 112,60"], "highlight": False},
                                {"cells": ["Субсидия администрации Белгородской области", "«Родительская опора: центр поддержки родителей»", "900 000,00"], "highlight": False},
                                {"cells": ["Субсидия администрации Белгородской области", "«Центр социально-бытовой и трудовой адаптации \"ProНавыки\" 2.0»", "999 689,20"], "highlight": False},
                                {"cells": ["Пожертвования юридических лиц и благотворителей", "Комплексное оснащение и уставная деятельность центра", "5 280 000,00"], "highlight": False},
                                {"cells": ["Пожертвования физических лиц и доход по депозиту", "Уставная деятельность (559 225,47 ₽ + 97 261,82 ₽)", "656 487,29"], "highlight": False},
                                {"cells": ["ИТОГО ресурсов 2024 года", "С учётом переходящего целевого остатка", "19 737 484,04"], "highlight": True},
                            ],
                            "caption": "",
                        },
                    ),
                    (
                        "comparison_table",
                        {
                            "title": "Расход денежных средств за 2024 год",
                            "headers": ["Статья расходов", "Сумма, ₽"],
                            "rows": [
                                {"cells": ["Оплата труда педагогов и специалистов (с налогами и страховыми взносами)", "10 384 399,05"], "highlight": False},
                                {"cells": ["Обустройство Центра: техника, мебель, оснащение актового зала", "4 643 834,04"], "highlight": False},
                                {"cells": ["Расходные материалы, инвентарь и пособия для занятий", "1 298 648,75"], "highlight": False},
                                {"cells": ["Обучение сотрудников (596 000 ₽) и обучение родителей (247 320 ₽)", "843 320,00"], "highlight": False},
                                {"cells": ["Офисные, коммунальные, командировочные расходы и ПО", "514 852,29"], "highlight": False},
                                {"cells": ["Безопасность семейного центра (бронеплёнка на окна, аптечки)", "117 584,90"], "highlight": False},
                                {"cells": ["Банковская комиссия и возврат остатка по гранту", "48 311,10"], "highlight": False},
                                {"cells": ["ИТОГО расходов за 2024 год", "18 130 539,01"], "highlight": True},
                            ],
                            "caption": "Для продолжения бесплатной комплексной помощи более чем 500 семьям организации ежегодно требуется около 15 млн рублей.",
                        },
                    ),
                    (
                        "feature_cards",
                        {
                            "title": "Ключевые проекты и результаты 2024 года",
                            "subtitle": "В 2024 году команда реализовала 4 масштабных проекта и выиграла 3 новых гранта.",
                            "columns": "3",
                            "items": [
                                {"badge": "161 ребёнок", "icon": "", "title": "Учебный клуб «Шпаргалка»", "text": "Подготовка к школе, математика, русский и английский языки, чтение, информатика и АФК для ребят от 5 до 18 лет. После завершения гранта проект продолжен за счёт пожертвований.", "tags": ["5–18 лет", "Школа"], "url": "", "link_label": ""},
                                {"badge": "232 родителя", "icon": "", "title": "«Опора» и «Родительская опора»", "text": "Комплексная психологическая поддержка семей, курс «Ранняя пташка», стабилизация эмоционального ресурса родителей и навигация по маршрутам реабилитации.", "tags": ["ФПГ", "Родителям"], "url": "", "link_label": ""},
                                {"badge": "64 волонтёра", "icon": "", "title": "«ProНавыки» и «ProНавыки 2.0»", "text": "Кулинарная и швейная мастерские, самообслуживание, финансовая грамотность, командная работа и практика для студентов помогающих профессий.", "tags": ["Мастерские", "СБО"], "url": "", "link_label": ""},
                            ],
                        },
                    ),
                ])
                if pdf50_id:
                    b50.append((
                        "file_attachments",
                        {
                            "title": "Полная иллюстрированная версия отчёта",
                            "items": [
                                {
                                    "file_id": pdf50_id,
                                    "title": "Годовой публичный отчёт БРОО «Синяя птица» за 2024 год (23 полосы, PDF)",
                                    "description": "Иллюстрированный годовой отчёт с фотографиями команды, историями детей и финансовыми таблицами.",
                                }
                            ],
                        },
                    ))
                _replace_blocks(pub50, b50)
                touched_entities.append(pub50)

            # ==================================================================
            # 6. /otchety/minyust/ (Page) & /otchety/46.html — Ministry of Justice NKO Statutory Reports (2016–2025)
            # ==================================================================
            minjust_folder, _ = Folder.objects.get_or_create(name="Синяя птица")
            ff_2023 = FilerFile.objects.filter(original_filename="2023.pdf").order_by("-pk").first()
            if assets_dir and (assets_dir / "2023.pdf").is_file():
                raw_2023 = (assets_dir / "2023.pdf").read_bytes()
                if ff_2023 is None:
                    ff_2023 = FilerFile.objects.create(
                        folder=minjust_folder,
                        original_filename="2023.pdf",
                        name="Отчёт в Минюст России за 2023 год",
                        file=ContentFile(raw_2023, name="2023.pdf"),
                    )
                LegacyRedirect.objects.update_or_create(
                    old_path="/wp-content/uploads/2026/03/2023.pdf",
                    defaults={
                        "target_file": ff_2023,
                        "target_entity": None,
                        "target_url": "",
                        "http_status": 301,
                        "is_active": True,
                        "note": "MinJust 2023 PDF",
                    },
                )

            pub46 = Publication.objects.filter(pk=46).first()
            minjust_by_year: dict[str, int] = {}
            seen_fids: set[int] = set()
            if pub46 is not None:
                att_b = ContentBlock.objects.filter(entity_id=46, block_type="file_attachments").first()
                if att_b is not None:
                    for it in (att_b.data or {}).get("items") or []:
                        fid = it.get("file_id")
                        if not fid or int(fid) in seen_fids:
                            continue
                        ff = FilerFile.objects.filter(pk=fid).first()
                        if ff is None:
                            continue
                        seen_fids.add(int(fid))
                        yr_match = re.search(r"(20\d{2})", (ff.original_filename or "") + " " + (it.get("title") or ""))
                        yr = yr_match.group(1) if yr_match else str(len(minjust_by_year))
                        minjust_by_year.setdefault(yr, int(fid))
            if ff_2023 is not None and "2023" not in minjust_by_year:
                minjust_by_year["2023"] = int(ff_2023.pk)

            sorted_minjust_items = [
                {
                    "file_id": fid,
                    "title": f"Отчётность БРОО «Синяя птица» в Минюст России за {yr} год",
                    "description": f"Официальная ежегодная отчётность некоммерческой организации за {yr} отчётный год (Управление Минюста России по Белгородской области).",
                }
                for yr, fid in sorted(minjust_by_year.items(), key=lambda kv: kv[0], reverse=True)
            ]

            minjust_title = "Отчёты в Министерство юстиции Российской Федерации"
            minjust_lead = (
                "Ежегодная обязательная отчётность БРОО «Синяя птица» перед Управлением Минюста России "
                "по Белгородской области о продолжении уставной деятельности, органах управления и целевом использовании имущества."
            )
            minjust_geo = (
                "Архив официальных ежегодных отчётов БРОО «Синяя птица» (ОГРН 1153100000547, ИНН 3123369763) "
                "в Министерство юстиции РФ за 2016–2025 годы в соответствии со статьёй 32 Федерального закона № 7-ФЗ «О некоммерческих организациях»."
            )
            minjust_facts = [
                "Публикуется ежегодно в соответствии со ст. 32 Федерального закона № 7-ФЗ «О некоммерческих организациях»",
                "Содержит сведения о персональном составе руководящих органов и целевом расходовании денежных средств",
                "Архив включает официальные ежегодные отчёты организации за 2016–2025 годы",
            ]
            b46: list[tuple[str, dict[str, Any]]] = [
                (
                    "callout",
                    {
                        "style": "info",
                        "title": "Стандарт информационной открытости НКО (7-ФЗ)",
                        "text": "В соответствии с Федеральным законом № 7-ФЗ «О некоммерческих организациях» БРОО «Синяя птица» ежегодно представляет в Управление Министерства юстиции РФ по Белгородской области отчётность по формам ОН0001 / ОН0002 (и единой форме отчётности НКО) и публикует копии документов в открытом доступе.",
                    },
                ),
            ]
            if sorted_minjust_items:
                b46.append((
                    "file_attachments",
                    {
                        "title": "Официальные отчёты в Минюст России по годам (2016–2025)",
                        "items": sorted_minjust_items,
                    },
                ))

            if pub46 is not None:
                from datetime import datetime, timezone as dt_tz

                pub46.title = minjust_title
                pub46.lead = minjust_lead
                pub46.geo_summary = minjust_geo
                pub46.key_facts = minjust_facts
                pub46.meta_description = minjust_lead[:250]
                if not pub46.published_at or pub46.published_at.year < 2025:
                    pub46.published_at = datetime(2026, 4, 15, 10, 0, tzinfo=dt_tz.utc)
                pub46.save()
                _replace_blocks(pub46, b46)
                touched_entities.append(pub46)

            otchety_parent = Page.objects.filter(path="/otchety/").first()
            if otchety_parent is not None:
                minyust_page = Page.objects.filter(path="/otchety/minyust/").first()
                if minyust_page is None:
                    minyust_page = Page(parent=otchety_parent, slug="minyust")
                minyust_page.parent = otchety_parent
                minyust_page.slug = "minyust"
                minyust_page.title = minjust_title
                minyust_page.menu_title = "Отчёты в Минюст России"
                minyust_page.position = 15
                minyust_page.in_navigation = True
                minyust_page.in_sitemaps = True
                minyust_page.is_published = True
                minyust_page.active = True
                minyust_page.lead = minjust_lead
                minyust_page.geo_summary = minjust_geo
                minyust_page.key_facts = minjust_facts
                minyust_page.meta_description = minjust_lead[:250]
                minyust_page.save()

                page_term = Term.objects.filter(path="entity/page").first()
                if page_term is not None and not minyust_page.terms.filter(pk=page_term.pk).exists():
                    minyust_page.terms.add(page_term)

                _replace_blocks(minyust_page, b46)
                touched_entities.append(minyust_page)

                LegacyRedirect.objects.update_or_create(
                    old_path="/dokumenty-i-otchety/otchety-v-upravlenie-minyusta-rossii/",
                    defaults={
                        "target_entity": minyust_page,
                        "target_url": "",
                        "http_status": 301,
                        "is_active": True,
                        "note": "Отчёты в Минюст России",
                    },
                )

                # Upgrade /otchety/ hub: remove redundant static card duplicating .bb-subnav and keep full-width report list
                ContentBlock.objects.filter(
                    entity_id=otchety_parent.pk,
                    block_type="rich_text",
                    data__html__icontains="Официальные документы организации:",
                ).delete()
                for emb in ContentBlock.objects.filter(entity_id=otchety_parent.pk, block_type="datamart_embed"):
                    d_emb = dict(emb.data or {})
                    if d_emb.get("show_tree") is not False or d_emb.get("template_name") != "data_mart_no_tree":
                        d_emb["show_tree"] = False
                        d_emb["template_name"] = "data_mart_no_tree"
                        emb.data = d_emb
                        emb.save(update_fields=["data"])

            # Assign exact report genre terms (instead of adding all OR-group terms to every report)
            base_rep_terms = list(Term.objects.filter(path__in=("entity/publication", "publication-origin/own")))
            all_rep_genres = list(
                Term.objects.filter(
                    path__in=(
                        "publication-genre/monthly-report",
                        "publication-genre/annual-report",
                        "publication-genre/financial-report",
                        "publication-genre/minjust-report",
                    )
                )
            )
            genre_by_slug = {t.slug: t for t in all_rep_genres}
            for rep_pub, target_slug in ((pub49, "annual-report"), (pub50, "annual-report"), (pub46, "minjust-report")):
                if rep_pub is None:
                    continue
                target_t = genre_by_slug.get(target_slug)
                wrong_genres = [t.pk for t in all_rep_genres if t.slug != target_slug]
                if wrong_genres:
                    rep_pub.terms.remove(*wrong_genres)
                wanted = [t.pk for t in base_rep_terms] + ([target_t.pk] if target_t else [])
                if wanted:
                    rep_pub.terms.add(*wanted)

        if not options.get("skip_rag"):
            for ent in touched_entities:
                try:
                    index_entity(ent)
                except Exception as exc:
                    self.stderr.write(f"[unpack_portal_pdfs] RAG index warning for {ent.pk}: {exc}")

        try:
            from django.core.cache import cache

            cache.clear()
        except Exception:
            pass

        self.stdout.write(
            self.style.SUCCESS(
                f"[unpack_portal_pdfs] Обновлено страниц и отчётов: {len(touched_entities)}."
            )
        )
