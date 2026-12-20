"""Idempotent repair of legacy links, RSS feed adapter keys, and missing LegacyRedirects across autism31-site."""
from __future__ import annotations

import re
from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import transaction
from filer.models import File as FilerFile

from bluebird.models import ContentBlock, DataMart, LegacyRedirect, Page, Person, Publication, SyndicationFeed
from edw_publisher.knowledge.signals import suspend_knowledge_signals


# Exact href replacements inside migrated rich_text blocks
EXACT_HREF_REWRITES: tuple[tuple[str, str], ...] = (
    ('href="/ustav-broo-sinyaya-ptica/"', 'href="/otchety/dokumenty/ustav/"'),
    ('href="/ustav-broo-sinyaya-ptica"', 'href="/otchety/dokumenty/ustav/"'),
    ('href="/svidetelstva-o-registraczii/"', 'href="/otchety/dokumenty/svidetelstva/"'),
    ('href="/svidetelstva-o-registraczii"', 'href="/otchety/dokumenty/svidetelstva/"'),
    ('href="/polozhenie-o-prieme-v-chleny-organizacii/"', 'href="/otchety/dokumenty/chlenstvo/"'),
    ('href="/polozhenie-o-prieme-v-chleny-organizacii"', 'href="/otchety/dokumenty/chlenstvo/"'),
    (
        'href="/publichnaya-oferta-dogovora-pozhertvovaniya-ili-dobrovolnogo-vznosa/"',
        'href="/otchety/oferta/"',
    ),
    (
        'href="/publichnaya-oferta-dogovora-pozhertvovaniya-ili-dobrovolnogo-vznosa"',
        'href="/otchety/oferta/"',
    ),
    ('href="/kontakty/"', 'href="/o-nas/kontakty/"'),
    ('href="/kontakty"', 'href="/o-nas/kontakty/"'),
    ('href="/help"', 'href="/help/"'),
    (
        'href="/sites/default/files/2025/05/godovoy_otchet_broo_sinyaya_ptica_za_2024_god.pdf"',
        'href="/otchety/50.html"',
    ),
    ('href="/news/zanyatiya-dlya-detey"', 'href="/news/1288.html"'),
    ('href="/news/zanyatiya-dlya-detey/"', 'href="/news/1288.html"'),
    ('href="/news/semeynye-progulki-dlya-detey-s-autizmom"', 'href="/news/1278.html"'),
    ('href="/news/semeynye-progulki-dlya-detey-s-autizmom/"', 'href="/news/1278.html"'),
    (
        'href="/news/seminar-razvitie-rebenka-s-pomoshchyu-dirfloortimer-proydet-v-belgorode-2-aprelya-2016"',
        'href="/news/1331.html"',
    ),
    (
        'href="/news/inklyuzivnyy-prazdnik-na-den-rozhdeniya-nashey-organizacii"',
        'href="/news/1052.html"',
    ),
    ('href="/quiz/1"', 'href="/news/1489.html"'),
    ('href="http://whatsapp://send?phone=79040948378"', 'href="https://wa.me/79040948378"'),
)


class Command(BaseCommand):
    help = "Fix legacy broken links in ContentBlocks, repair RSS feed adapter_key, and register missing LegacyRedirects."

    def handle(self, *args, **options):
        updated_feeds = 0
        updated_blocks = 0
        upserted_redirects = 0

        with suspend_knowledge_signals(), transaction.atomic():
            # 1. Repair RSS feed adapter_key ('rss2' -> 'rss2_media')
            updated_feeds = SyndicationFeed.objects.filter(adapter_key__in=("rss2", "rss")).update(
                adapter_key="rss2_media"
            )

            # 2. Repair inline legacy links in ContentBlock rich_text HTML
            for blk in ContentBlock.objects.filter(block_type="rich_text").iterator():
                data = dict(blk.data or {})
                raw_html = data.get("html") or ""
                if not raw_html:
                    continue
                new_html = raw_html
                for old_frag, new_frag in EXACT_HREF_REWRITES:
                    if old_frag in new_html:
                        new_html = new_html.replace(old_frag, new_frag)

                # Decommissioned 2017 /forum link on /o-nas/partneram/
                if 'href="/forum"' in new_html:
                    new_html = re.sub(
                        r'<a\s+href="/forum"[^>]*>.*?</a>',
                        '<a href="/o-nas/kontakty/" rel="noopener">Контакты БРОО «Синяя птица»</a>',
                        new_html,
                        flags=re.I | re.S,
                    )

                # Redundant 2016 Drupal gallery link on /news/1321.html (gallery block is rendered right below)
                if 'href="/gallery/prazdnik-2-aprelya"' in new_html:
                    new_html = re.sub(
                        r'<p>\s*<a\s+href="/gallery/prazdnik-2-aprelya"[^>]*>.*?</a>\s*</p>',
                        "<p><strong>Фотоальбом с праздника представлен в галерее ниже.</strong></p>",
                        new_html,
                        flags=re.I | re.S,
                    )
                    new_html = new_html.replace('href="/gallery/prazdnik-2-aprelya"', 'href="/news/1321.html"')

                # Decommissioned 2016 Drupal quiz module links on /news/1489.html
                if 'href="/quiz/1/take"' in new_html:
                    new_html = re.sub(
                        r'<p[^>]*>\s*<a\s+href="/quiz/1/take"[^>]*>Тестирование и Галерея</a>\s*</p>',
                        '<p class="rtecenter"><a href="/proekty/" rel="noopener">Фотопроекты и программы «Синей птицы» →</a></p>',
                        new_html,
                        flags=re.I | re.S,
                    )
                    new_html = re.sub(
                        r'<p>\s*<a\s+href="/quiz/1/take"[^>]*>.*?</a>\s*</p>',
                        "",
                        new_html,
                        flags=re.I | re.S,
                    )
                    new_html = new_html.replace('href="/quiz/1/take"', 'href="/proekty/"')

                if new_html != raw_html:
                    data["html"] = new_html
                    blk.data = data
                    blk.save(update_fields=["data"])
                    updated_blocks += 1

            # 3. Register LegacyRedirect coverage (both with and without trailing slash) for external bookmarks
            page_by_path = {p.path: p for p in Page.objects.filter(active=True)}
            pub_by_pk = {
                p.pk: p
                for p in Publication.objects.filter(pk__in=(50, 1052, 1278, 1288, 1321, 1331, 1489), active=True)
            }
            pdf_2024 = FilerFile.objects.filter(original_filename__icontains="2024").filter(
                original_filename__iendswith=".pdf"
            ).first()

            def _ensure_redirect(old_p: str, *, entity=None, file_obj=None, fallback_url: str = "", note: str = ""):
                nonlocal upserted_redirects
                variants = [old_p]
                if not old_p.endswith((".pdf", ".html", "/")):
                    variants.append(old_p + "/")
                elif old_p.endswith("/") and old_p != "/":
                    variants.append(old_p.rstrip("/"))
                for vp in variants:
                    norm = LegacyRedirect.normalize_old_path(vp)
                    defaults = {
                        "target_entity": entity,
                        "target_file": file_obj,
                        "target_url": fallback_url,
                        "http_status": 301,
                        "is_active": True,
                        "note": note[:200],
                    }
                    LegacyRedirect.objects.update_or_create(old_path=norm, defaults=defaults)
                    upserted_redirects += 1

            _ensure_redirect(
                "/kontakty",
                entity=page_by_path.get("/o-nas/kontakty/"),
                fallback_url="/o-nas/kontakty/",
                note="Legacy Drupal/WP contacts path",
            )
            _ensure_redirect(
                "/ustav-broo-sinyaya-ptica",
                entity=page_by_path.get("/otchety/dokumenty/ustav/"),
                fallback_url="/otchety/dokumenty/ustav/",
                note="Legacy WP charter slug",
            )
            _ensure_redirect(
                "/svidetelstva-o-registraczii",
                entity=page_by_path.get("/otchety/dokumenty/svidetelstva/"),
                fallback_url="/otchety/dokumenty/svidetelstva/",
                note="Legacy WP certificates slug",
            )
            _ensure_redirect(
                "/polozhenie-o-prieme-v-chleny-organizacii",
                entity=page_by_path.get("/otchety/dokumenty/chlenstvo/"),
                fallback_url="/otchety/dokumenty/chlenstvo/",
                note="Legacy WP membership rules slug",
            )
            _ensure_redirect(
                "/publichnaya-oferta-dogovora-pozhertvovaniya-ili-dobrovolnogo-vznosa",
                entity=page_by_path.get("/otchety/oferta/"),
                fallback_url="/otchety/oferta/",
                note="Legacy WP public offer slug",
            )
            _ensure_redirect(
                "/forum",
                entity=page_by_path.get("/o-nas/partneram/"),
                fallback_url="/o-nas/partneram/",
                note="Legacy 2017 forum archive path",
            )
            _ensure_redirect(
                "/sites/default/files/2025/05/godovoy_otchet_broo_sinyaya_ptica_za_2024_god.pdf",
                entity=pub_by_pk.get(50) if pdf_2024 is None else None,
                file_obj=pdf_2024,
                fallback_url="/otchety/50.html",
                note="Legacy Drupal 2024 annual report PDF path",
            )
            _ensure_redirect(
                "/news/zanyatiya-dlya-detey",
                entity=pub_by_pk.get(1288),
                fallback_url="/news/1288.html",
                note="Legacy Drupal 2016 news slug",
            )
            _ensure_redirect(
                "/news/semeynye-progulki-dlya-detey-s-autizmom",
                entity=pub_by_pk.get(1278),
                fallback_url="/news/1278.html",
                note="Legacy Drupal 2016 news slug",
            )
            _ensure_redirect(
                "/news/seminar-razvitie-rebenka-s-pomoshchyu-dirfloortimer-proydet-v-belgorode-2-aprelya-2016",
                entity=pub_by_pk.get(1331),
                fallback_url="/news/1331.html",
                note="Legacy Drupal 2016 seminar slug",
            )
            _ensure_redirect(
                "/news/inklyuzivnyy-prazdnik-na-den-rozhdeniya-nashey-organizacii",
                entity=pub_by_pk.get(1052),
                fallback_url="/news/1052.html",
                note="Legacy Drupal 2016 anniversary slug",
            )
            _ensure_redirect(
                "/gallery/prazdnik-2-aprelya",
                entity=pub_by_pk.get(1321),
                fallback_url="/news/1321.html",
                note="Legacy Drupal 2016 April 2 gallery path",
            )
            _ensure_redirect(
                "/quiz/1",
                entity=pub_by_pk.get(1489),
                fallback_url="/news/1489.html",
                note="Legacy Drupal 2016 exhibition quiz path",
            )
            _ensure_redirect(
                "/quiz/1/take",
                entity=pub_by_pk.get(1489),
                fallback_url="/news/1489.html",
                note="Legacy Drupal 2016 exhibition quiz take path",
            )

            # 4. Polish subsection lead summaries and populate /roditelyam/ CTA + /roditelyam/poleznye-ssylki/ directory
            curated_leads: dict[str, str] = {
                "/roditelyam/soobshchestvo/": (
                    "Родительский клуб «Со-общение»: регулярные встречи с психологами, обмен опытом, "
                    "творческие мастерские и бережная взаимная поддержка семей."
                ),
                "/roditelyam/poleznye-ssylki/": (
                    "Проверенные федеральные и региональные порталы для родителей: запись к врачам, "
                    "комиссия ПМПК, МСЭ, дополнительное образование и научно-доказательная база по РАС."
                ),
                "/o-nas/partnery/": (
                    "Благотворительные фонды, государственные учреждения, социально ответственный бизнес и друзья, "
                    "благодаря которым занятия в центре бесплатны для семей."
                ),
                "/o-nas/partneram/": (
                    "Корпоративное благотворительное партнёрство, целевая поддержка инклюзивных мастерских "
                    "и совместные социальные программы в Белгородской области."
                ),
                "/o-nas/smi/": (
                    "Телесюжеты, репортажи, интервью и публикации региональных и федеральных изданий "
                    "о проектах, педагогах и подопечных «Синей птицы»."
                ),
                "/o-nas/kontakty/": (
                    "Адрес семейного центра в Белгороде (пр-т Б. Хмельницкого, 50), телефоны координаторов, "
                    "электронная почта и схема проезда."
                ),
                "/otchety/rekvizity/": (
                    "Официальные банковские реквизиты БРОО «Синяя птица», ИНН, ОГРН и платёжные данные "
                    "для физических и юридических лиц."
                ),
                "/otchety/oferta/": (
                    "Условия публичной оферты о заключении договора благотворительного пожертвования "
                    "в пользу программ помощи детям с РАС."
                ),
                "/otchety/personal-data/": (
                    "Политика конфиденциальности и порядок обработки персональных данных "
                    "в соответствии с Федеральным законом № 152-ФЗ."
                ),
            }
            for p_path, clean_lead in curated_leads.items():
                pg = page_by_path.get(p_path)
                if pg is not None and pg.lead != clean_lead:
                    pg.lead = clean_lead
                    pg.meta_description = clean_lead[:250]
                    pg.save(update_fields=["lead", "meta_description"])

            # Helpful guidance callout below subsection cards on /roditelyam/
            p_rod = page_by_path.get("/roditelyam/")
            if p_rod is not None and not ContentBlock.objects.filter(entity_id=p_rod.pk).exists():
                ContentBlock.objects.create(
                    entity=p_rod,
                    position=0,
                    block_type="callout",
                    data={
                        "style": "info",
                        "title": "Не знаете, с чего начать маршрут помощи?",
                        "text": (
                            "Начните с бесплатной первичной консультации координатора семейного центра «Синяя птица» "
                            "(г. Белгород, пр-т Б. Хмельницкого, 50, тел. +7 (4722) 37-17-85): мы спокойно разберём "
                            "вашу ситуацию, подскажем порядок обращения в службы ранней помощи и ПМПК и подберём занятия."
                        ),
                    },
                )
                updated_blocks += 1

            # Populate /roditelyam/poleznye-ssylki/ if empty
            p_links = page_by_path.get("/roditelyam/poleznye-ssylki/")
            if p_links is not None and not ContentBlock.objects.filter(entity_id=p_links.pk).exists():
                ContentBlock.objects.create(
                    entity=p_links,
                    position=0,
                    block_type="feature_cards",
                    data={
                        "title": "Государственные сервисы и проверенные ресурсы о РАС",
                        "subtitle": "Порталы с доказательной информацией, электронной записью к специалистам и правовой навигацией для семей Белгородской области.",
                        "columns": "3",
                        "items": [
                            {
                                "badge": "Федеральный центр",
                                "icon": "",
                                "title": "Федеральный ресурсный центр по РАС МГППУ",
                                "text": "Методические пособия для родителей и педагогов, маршруты школьной и дошкольной инклюзии, вебинары и научно-доказательные практики.",
                                "tags": ["РАС", "Методики"],
                                "url": "https://autism-frc.ru/",
                                "link_label": "Открыть autism-frc.ru",
                            },
                            {
                                "badge": "Здравоохранение 31",
                                "icon": "",
                                "title": "Электронная регистратура Белгородской области",
                                "text": "Запись к участковому педиатру, детскому неврологу, психиатру и профильным специалистам государственных поликлиник региона.",
                                "tags": ["Белгород", "Врачи"],
                                "url": "https://2dr.ru/",
                                "link_label": "Перейти на 2dr.ru",
                            },
                            {
                                "badge": "Кружки и секции 31",
                                "icon": "",
                                "title": "Навигатор дополнительного образования детей",
                                "text": "Региональный реестр бесплатных кружков, творческих студий и адаптированных программ дополнительного образования для детей с ОВЗ.",
                                "tags": ["Допобразование", "ОВЗ"],
                                "url": "https://р31.навигатор.дети/",
                                "link_label": "Открыть Навигатор 31",
                            },
                            {
                                "badge": "Госуслуги и МСЭ",
                                "icon": "",
                                "title": "Портал Госуслуг и Социальный фонд России",
                                "text": "Подача заявлений в ПМПК, оформление выплат и технических средств реабилитации по ИПРА, обжалование решений бюро МСЭ.",
                                "tags": ["Льготы", "ИПРА и МСЭ"],
                                "url": "https://www.gosuslugi.ru/",
                                "link_label": "Перейти на Госуслуги",
                            },
                            {
                                "badge": "Защита прав детей",
                                "icon": "",
                                "title": "Уполномоченный по правам ребёнка в Белгородской области",
                                "text": "Консультационная и правовая помощь семьям с детьми-инвалидами и детьми с ОВЗ при защите права на образование и реабилитацию.",
                                "tags": ["Правовая помощь", "Регион"],
                                "url": "https://deti31.ru/",
                                "link_label": "Открыть deti31.ru",
                            },
                            {
                                "badge": "База знаний для семей",
                                "icon": "",
                                "title": "Фонд «Обнажённые сердца» и журнал «Антон тут рядом»",
                                "text": "Библиотека статей с доказательной эффективностью о раннем вмешательстве, альтернативной коммуникации (АДК), сенсорной среде и взрослении.",
                                "tags": ["Доказательный подход", "АДК"],
                                "url": "https://nakedheart.online/",
                                "link_label": "Открыть библиотеку",
                            },
                        ],
                    },
                )
                updated_blocks += 1

            # 5. Align DataMart page sizes with grid column counts (4-col no-sidebar -> 8; 3-col sidebar -> 12; 9 mothers -> 3x3)
            dm_limits = {
                "bluebird-own-highlights": 8,
                "bluebird-news": 12,
                "bluebird-projects": 12,
            }
            for dm_slug, target_lim in dm_limits.items():
                DataMart.objects.filter(slug=dm_slug).exclude(limit=target_lim).update(limit=target_lim)

            embed_targets: dict[str, dict[str, object]] = {
                "/": {"limit": 8},
                "/news/": {"limit": 12},
                "/proekty/": {"limit": 12},
                "/proekty/spasibo/": {"grid_class": "ex-catalog-grid-3-col"},
            }
            for pg_path, patch in embed_targets.items():
                pg = page_by_path.get(pg_path)
                if pg is None:
                    continue
                for emb in ContentBlock.objects.filter(entity_id=pg.pk, block_type="datamart_embed"):
                    d_emb = dict(emb.data or {})
                    changed = False
                    for k_p, v_p in patch.items():
                        if d_emb.get(k_p) != v_p:
                            d_emb[k_p] = v_p
                            changed = True
                    if changed:
                        emb.data = d_emb
                        emb.save(update_fields=["data"])
                        updated_blocks += 1

            # 6. Remove duplicate leading uncaptioned vertical portrait figure on «Спасибо за тебя» mother pages
            for mother in Person.objects.filter(section_path="/proekty/spasibo/", active=True):
                m_blocks = list(ContentBlock.objects.filter(entity_id=mother.pk).order_by("position", "id"))
                if not m_blocks:
                    continue
                first_b = m_blocks[0]
                if first_b.block_type == "figure" and not ((first_b.data or {}).get("caption") or "").strip():
                    first_b.delete()
                    updated_blocks += 1
                    for new_pos, rem_b in enumerate(m_blocks[1:]):
                        if rem_b.position != new_pos:
                            rem_b.position = new_pos
                            rem_b.save(update_fields=["position"])

        try:
            cache.clear()
        except Exception:
            pass

        self.stdout.write(
            self.style.SUCCESS(
                f"[fix_portal_links_and_assets] Готово: фидов={updated_feeds}, блоков={updated_blocks}, редиректов={upserted_redirects}."
            )
        )
