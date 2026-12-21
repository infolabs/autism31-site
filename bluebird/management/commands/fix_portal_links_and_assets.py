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
                "/o-nas/komanda/": {"grid_class": "ex-catalog-grid-team"},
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

            # 7. Rebuild /o-nas/kontakty/ replacing raw Elementor dump & huge stock clipart (pk=90, 91) with editorial layout
            p_contacts = page_by_path.get("/o-nas/kontakty/")
            if p_contacts is not None:
                c_blocks = list(ContentBlock.objects.filter(entity_id=p_contacts.pk).order_by("position"))
                needs_contacts_rebuild = (
                    not c_blocks
                    or any(b.block_type == "figure" for b in c_blocks)
                    or any("elementor-" in str((b.data or {}).get("html") or "") for b in c_blocks)
                    or any('edw-entity-ref">Профиль' in str((b.data or {}).get("html") or "") for b in c_blocks)
                    or any(str((b.data or {}).get("html") or "").count("data-entity-ref=") > 2 for b in c_blocks)
                    or not any("bb-map-banner" in str((b.data or {}).get("html") or "") for b in c_blocks)
                )
                if needs_contacts_rebuild:
                    from edw_publisher.blocks import registry as block_registry
                    from edw_publisher.seo.og import person_avatar_url
                    from bluebird.models import FormDefinition

                    olga_p = Person.objects.filter(
                        slug="olga-dimchenko", section_path="/o-nas/komanda/", active=True
                    ).first()
                    elvira_p = Person.objects.filter(
                        slug="elvira-markovich", section_path="/o-nas/komanda/", active=True
                    ).first()
                    olga_av = (person_avatar_url(olga_p, size=240) if olga_p else "") or "/static/bluebird/brand/default-card.svg"
                    elvira_av = (person_avatar_url(elvira_p, size=240) if elvira_p else "") or "/static/bluebird/brand/default-card.svg"
                    olga_ref = f' data-entity-ref="{olga_p.pk}"' if olga_p else ""
                    elvira_ref = f' data-entity-ref="{elvira_p.pk}"' if elvira_p else ""
                    olga_url = olga_p.get_detail_url() if olga_p else "/o-nas/komanda/"
                    elvira_url = elvira_p.get_detail_url() if elvira_p else "/o-nas/komanda/"

                    contacts_lead = (
                        "Адрес семейного центра в Белгороде (пр-т Богдана Хмельницкого, 50), прямые телефоны "
                        "консультанта семей и руководителя организации, электронная почта и схема проезда."
                    )
                    p_contacts.lead = contacts_lead
                    p_contacts.meta_description = contacts_lead[:250]
                    p_contacts.geo_summary = (
                        "Семейный центр БРОО «Синяя птица» расположен в Белгороде по адресу проспект Богдана Хмельницкого, 50. "
                        "Первичная консультация семей: Эльвира Маркович, +7 (4722) 37-17-85. "
                        "Исполнительный директор: Ольга Николаевна Димченко, +7 (910) 224-75-74. Почта: autism-31@yandex.ru."
                    )
                    p_contacts.key_facts = [
                        "Адрес центра: 308009, г. Белгород, пр-т Богдана Хмельницкого, 50 (455 кв. м, безбарьерная среда)",
                        "Запись на бесплатную первичную консультацию: +7 (4722) 37-17-85 (Эльвира Маркович)",
                        "Руководство, партнёрство и СМИ: +7 (910) 224-75-74 (Ольга Димченко), autism-31@yandex.ru",
                    ]
                    p_contacts.save(update_fields=["lead", "meta_description", "geo_summary", "key_facts"])

                    contacts_html = (
                        '<div class="bb-contacts-people">'
                        '<article class="bb-contact-card">'
                        '<div class="bb-contact-card__head">'
                        f'<img class="bb-contact-card__avatar" src="{elvira_av}" alt="Эльвира Маркович" width="76" height="76" loading="eager">'
                        "<div>"
                        '<span class="bb-contact-card__badge">Первичная консультация семей</span>'
                        f'<h2 class="bb-contact-card__name"><a href="{elvira_url}"{elvira_ref}>Эльвира Маркович</a></h2>'
                        '<p class="bb-contact-card__role">Консультант семейного центра</p>'
                        "</div></div>"
                        '<a class="bb-contact-card__phone" href="tel:+74722371785">+7 (4722) 37-17-85</a>'
                        '<p class="bb-contact-card__desc">'
                        "Запись родителей на бесплатную первичную встречу, подбор коррекционных занятий "
                        "(логопед, дефектолог, психолог, АФК), творческих мастерских и родительского клуба «Со-общение»."
                        "</p>"
                        '<div class="bb-contact-card__actions">'
                        '<a class="bb-btn bb-btn--primary bb-btn--sm" href="/roditelyam/konsultaciya/">Записаться на консультацию →</a>'
                        f'<a class="bb-btn bb-btn--outline bb-btn--sm" href="{elvira_url}">Профиль специалиста</a>'
                        "</div></article>"
                        '<article class="bb-contact-card bb-contact-card--accent">'
                        '<div class="bb-contact-card__head">'
                        f'<img class="bb-contact-card__avatar" src="{olga_av}" alt="Ольга Димченко" width="76" height="76" loading="eager">'
                        "<div>"
                        '<span class="bb-contact-card__badge">Руководство, партнёрство и СМИ</span>'
                        f'<h2 class="bb-contact-card__name"><a href="{olga_url}"{olga_ref}>Ольга Димченко</a></h2>'
                        '<p class="bb-contact-card__role">Исполнительный директор БРОО «Синяя птица»</p>'
                        "</div></div>"
                        '<a class="bb-contact-card__phone" href="tel:+79102247574">+7 (910) 224-75-74</a>'
                        '<p class="bb-contact-card__desc">'
                        "Грантовые и благотворительные программы, корпоративное партнёрство, "
                        "взаимодействие с профильными ведомствами и комментарии для средств массовой информации."
                        "</p>"
                        '<div class="bb-contact-card__actions">'
                        '<a class="bb-btn bb-btn--outline bb-btn--sm" href="mailto:autism-31@yandex.ru">Написать на почту</a>'
                        f'<a class="bb-btn bb-btn--outline bb-btn--sm" href="{olga_url}">Профиль руководителя</a>'
                        "</div></article>"
                        "</div>"
                        '<div class="bb-contacts-venue">'
                        '<div class="bb-venue-card">'
                        "<h2>Семейный центр и реквизиты связи</h2>"
                        '<table class="bb-req-table"><tbody>'
                        "<tr><th>Адрес центра</th><td>308009, г. Белгород, проспект Богдана Хмельницкого, д. 50</td></tr>"
                        '<tr><th>Электронная почта</th><td><a href="mailto:autism-31@yandex.ru">autism-31@yandex.ru</a></td></tr>'
                        '<tr><th>Сообщество ВК</th><td><a href="https://vk.com/broobluebird" target="_blank">vk.com/broobluebird ↗</a></td></tr>'
                        "<tr><th>Доступная среда</th><td>455 кв. м в центре города, безбарьерный вход для маломобильных посетителей</td></tr>"
                        "<tr><th>Юр. сведения</th><td>БРОО «Синяя птица» · ОГРН 1153100000547 · ИНН 3123369763</td></tr>"
                        "</tbody></table>"
                        '<div class="bb-contact-card__actions" style="padding-top:18px;">'
                        '<a class="bb-btn bb-btn--primary bb-btn--sm" href="https://yandex.ru/maps/?text=%D0%91%D0%B5%D0%BB%D0%B3%D0%BE%D1%80%D0%BE%D0%B4%2C+%D0%BF%D1%80%D0%BE%D1%81%D0%BF%D0%B5%D0%BA%D1%82+%D0%91%D0%BE%D0%B3%D0%B4%D0%B0%D0%BD%D0%B0+%D0%A5%D0%BC%D0%B5%D0%BB%D1%8C%D0%BD%D0%B8%D1%86%D0%BA%D0%BE%D0%B3%D0%BE%2C+50" target="_blank">Открыть в Яндекс Картах ↗</a>'
                        '<a class="bb-btn bb-btn--outline bb-btn--sm" href="https://2gis.ru/belgorod/search/%D0%BF%D1%80%D0%BE%D1%81%D0%BF%D0%B5%D0%BA%D1%82%20%D0%91%D0%BE%D0%B3%D0%B4%D0%B0%D0%BD%D0%B0%20%D0%A5%D0%BC%D0%B5%D0%BB%D1%8C%D0%BD%D0%B8%D1%86%D0%BA%D0%BE%D0%B3%D0%BE%2C%2050" target="_blank">Маршрут в 2ГИС ↗</a>'
                        '<a class="bb-btn bb-btn--outline bb-btn--sm" href="/otchety/rekvizity/">Банковские реквизиты →</a>'
                        "</div></div>"
                        '<div class="bb-venue-card">'
                        "<h2>Как добраться и записаться</h2>"
                        '<img class="bb-venue-photo" src="/static/bluebird/photos/hero-sensory.webp" alt="Занятия в семейном центре БРОО Синяя птица на пр-те Б. Хмельницкого, 50" loading="lazy">'
                        '<ul class="bb-venue-notes">'
                        "<li><strong>Общественный транспорт:</strong> остановка «Стадион» по проспекту Богдана Хмельницкого, вход с первого этажа.</li>"
                        "<li><strong>Очные встречи по записи:</strong> позвоните консультанту или оставьте заявку онлайн — мы подберём спокойное и удобное время для вашей семьи.</li>"
                        "<li><strong>Бесплатная помощь:</strong> первичная консультация и занятия в рамках программ центра проводятся для семей без оплаты.</li>"
                        "</ul></div></div>"
                        '<section class="bb-map-section" aria-label="Схема проезда">'
                        '<div class="bb-map-section__head">'
                        "<div>"
                        '<div class="bb-map-section__eyebrow">Схема проезда</div>'
                        '<h2 class="bb-map-section__title">Семейный центр «Синяя птица» на карте Белгорода</h2>'
                        '<p class="bb-map-section__addr">308009, г. Белгород, проспект Богдана Хмельницкого, д. 50 · остановка «Стадион»</p>'
                        "</div>"
                        '<a class="bb-btn bb-btn--outline bb-btn--sm" href="https://yandex.ru/maps/?text=%D0%91%D0%B5%D0%BB%D0%B3%D0%BE%D1%80%D0%BE%D0%B4%2C+%D0%BF%D1%80%D0%BE%D1%81%D0%BF%D0%B5%D0%BA%D1%82+%D0%91%D0%BE%D0%B3%D0%B4%D0%B0%D0%BD%D0%B0+%D0%A5%D0%BC%D0%B5%D0%BB%D1%8C%D0%BD%D0%B8%D1%86%D0%BA%D0%BE%D0%B3%D0%BE%2C+50" target="_blank">Построить маршрут ↗</a>'
                        "</div>"
                        '<div class="bb-map-banner">'
                        '<div class="bb-map-badge"><span class="bb-map-badge__pill"><span class="bb-map-badge__dot" aria-hidden="true"></span>БРОО «Синяя птица» · пр-т Б. Хмельницкого, 50</span></div>'
                        '<iframe src="https://yandex.ru/map-widget/v1/?um=constructor%3A0a6a919f1986657ac67af871ba40d18356b3d0cd383b301041cfad7696b93068&amp;source=constructor" width="100%" height="530" frameborder="0" title="Карта проезда в семейный центр БРОО Синяя птица (Белгород, проспект Богдана Хмельницкого, 50)"></iframe>'
                        "</div></section>"
                    )

                    ContentBlock.objects.filter(entity_id=p_contacts.pk).delete()
                    ContentBlock.objects.create(
                        entity=p_contacts,
                        position=0,
                        block_type="rich_text",
                        data=block_registry.validate("rich_text", {"html": contacts_html}),
                    )
                    if FormDefinition.objects.filter(slug="consultation_intake", is_active=True).exists():
                        ContentBlock.objects.create(
                            entity=p_contacts,
                            position=1,
                            block_type="form_embed",
                            data=block_registry.validate(
                                "form_embed",
                                {
                                    "form_slug": "consultation_intake",
                                    "title": "Записаться на бесплатную первичную консультацию",
                                },
                            ),
                        )
                    updated_blocks += 1

            # 8. Upgrade bare path references in FAQ and Callout blocks + compact 4-card homepage news teaser
            p_home = page_by_path.get("/")
            if p_home is not None:
                for dm_blk in ContentBlock.objects.filter(entity_id=p_home.pk, block_type="datamart_embed"):
                    d_dm = dict(dm_blk.data or {})
                    if (
                        d_dm.get("limit") != 4
                        or d_dm.get("grid_class") != "ex-dm-teaser"
                        or d_dm.get("date_filter") != "off"
                    ):
                        d_dm["limit"] = 4
                        d_dm["grid_class"] = "ex-dm-teaser"
                        d_dm["date_filter"] = "off"
                        dm_blk.data = d_dm
                        dm_blk.save(update_fields=["data"])
                        updated_blocks += 1

                for fq in ContentBlock.objects.filter(entity_id=p_home.pk, block_type="faq"):
                    items = list((fq.data or {}).get("items") or [])
                    changed_fq = False
                    for it in items:
                        ans = str(it.get("answer") or "")
                        if "/roditelyam/konsultaciya/" in ans and "[" not in ans:
                            it["answer"] = (
                                "Запишитесь на [бесплатную первичную консультацию](/roditelyam/konsultaciya/) "
                                "онлайн или по телефону координатора [+7 (4722) 37-17-85](tel:+74722371785). "
                                "Специалист поможет выстроить индивидуальный [маршрут ранней помощи](/roditelyam/marshruty-pomoshhi/) "
                                "без ожидания и сложных формальностей."
                            )
                            changed_fq = True
                        elif "(/otchety/)" in ans:
                            it["answer"] = (
                                "В разделе [«Отчёты и официальные документы»](/otchety/) ежемесячно публикуются "
                                "ведомости поступлений и расходов, а также годовые публичные отчёты, отмеченные "
                                "«Золотым стандартом» отчётности НКО и рейтингом RAEX."
                            )
                            changed_fq = True
                    if changed_fq:
                        d_fq = dict(fq.data or {})
                        d_fq["items"] = items
                        fq.data = d_fq
                        fq.save(update_fields=["data"])
                        updated_blocks += 1

            p_help = page_by_path.get("/help/")
            if p_help is not None:
                for co in ContentBlock.objects.filter(entity_id=p_help.pk, block_type="callout"):
                    txt = str((co.data or {}).get("text") or "")
                    if "(/otchety/)" in txt or ("autism-31@yandex.ru" not in txt and "почту центра" in txt):
                        d_co = dict(co.data or {})
                        d_co["text"] = (
                            "Все поступившие пожертвования и целевые расходы ежемесячно публикуются в разделе "
                            "[«Отчёты и документы»](/otchety/). Для корпоративных благотворителей и договоров "
                            "пожертвования напишите на почту [autism-31@yandex.ru](mailto:autism-31@yandex.ru)."
                        )
                        co.data = d_co
                        co.save(update_fields=["data"])
                        updated_blocks += 1

            if p_rod is not None:
                for co in ContentBlock.objects.filter(entity_id=p_rod.pk, block_type="callout"):
                    txt = str((co.data or {}).get("text") or "")
                    if "[" not in txt and "37-17-85" in txt:
                        d_co = dict(co.data or {})
                        d_co["text"] = (
                            "Начните с [бесплатной первичной консультации](/roditelyam/konsultaciya/) координатора "
                            "семейного центра «Синяя птица» (г. Белгород, пр-т Б. Хмельницкого, 50, "
                            "тел. [+7 (4722) 37-17-85](tel:+74722371785)): мы спокойно разберём вашу ситуацию, "
                            "подскажем порядок обращения в службы ранней помощи и ПМПК и подберём занятия."
                        )
                        co.data = d_co
                        co.save(update_fields=["data"])
                        updated_blocks += 1

            # 9. Enrich /proekty/ (bluebird-projects) rubrication tree & editorial card metadata
            from bluebird.models import Term as _BluebirdTerm

            dir_root, _ = _BluebirdTerm.objects.get_or_create(
                slug="help-direction",
                parent=None,
                defaults={"name": "Направление программы", "semantic_rule": _BluebirdTerm.OR_RULE, "active": True},
            )
            if hasattr(dir_root, "attributes") and not dir_root.attributes.is_characteristic:
                dir_root.attributes.is_characteristic = True
                dir_root.save()

            sup_root, _ = _BluebirdTerm.objects.get_or_create(
                slug="project-support",
                parent=None,
                defaults={"name": "Поддержка и формат проекта", "semantic_rule": _BluebirdTerm.OR_RULE, "active": True},
            )
            if hasattr(sup_root, "attributes") and not sup_root.attributes.is_characteristic:
                sup_root.attributes.is_characteristic = True
                sup_root.save()

            sup_terms: dict[str, _BluebirdTerm] = {}
            for s_slug, s_name, s_desc in (
                ("presidential-grant", "Фонд президентских грантов", "Социальные программы БРОО «Синяя птица», реализованные с использованием гранта Президента РФ."),
                ("regional-subsidy", "Субсидия Белгородской области", "Проекты поддержки детей с РАС и их семей при поддержке бюджета Белгородской области."),
                ("asi-nko-sokrat", "Программа «НКО-СОКРАТ» (АСИ)", "Стажировки и профессиональный обмен опытом при поддержке Агентства социальной информации."),
                ("special-project", "Спецпроекты центра и партнёров", "Документальные, просветительские и партнёрские проекты БРОО «Синяя птица»."),
            ):
                st_obj, _ = _BluebirdTerm.objects.get_or_create(
                    slug=s_slug,
                    parent=sup_root,
                    defaults={"name": s_name, "description": s_desc, "semantic_rule": _BluebirdTerm.OR_RULE, "active": True},
                )
                sup_terms[s_slug] = st_obj

            dir_terms = {t.slug: t for t in _BluebirdTerm.objects.filter(parent=dir_root)}

            dm_proj = DataMart.objects.filter(slug="bluebird-projects").first()
            if dm_proj is not None:
                dm_proj.terms.add(dir_root.pk, sup_root.pk)

            project_enrichment_by_slug = {
                "/inklyuzivnaya-tvorcheskaya-studiya-sinyaya-ptica/": {
                    "subtitle": "Фонд президентских грантов · ТОП-100 лучших проектов России",
                    "dirs": ["creative-studios"],
                    "supports": ["presidential-grant"],
                },
                "/inklyuzivnaya-tvorcheskaya-studiya-sinyaya-ptica-v-2019/": {
                    "subtitle": "Инклюзивные театральные и творческие мастерские · 2019",
                    "dirs": ["creative-studios"],
                    "supports": ["presidential-grant"],
                },
                "/resursnyy-centr-dlya-roditeley-detey-s-mentalnymi-narusheniyami/": {
                    "subtitle": "Консультационная, психологическая и правовая поддержка семей · ФПГ",
                    "lead_fix": ("родилетей", "родителей"),
                    "dirs": ["family-resource"],
                    "supports": ["presidential-grant"],
                },
                "/proekt-inklyuzivnoy-studii-teatralnogo-tvorchestva-sinyaya-ptica/": {
                    "subtitle": "Первая театральная студия для детей с РАС в Белгороде · ФПГ",
                    "dirs": ["creative-studios"],
                    "supports": ["presidential-grant"],
                },
                "/shkola-nastavnikov-volonterov-dlya-detey-s-mentalnymi-narusheniyami/": {
                    "subtitle": "Подготовка волонтёров и тьюторов сопровождения · Субсидия региона",
                    "dirs": ["mentors-volunteers"],
                    "supports": ["regional-subsidy"],
                },
                "/stazhirovka-v-inklyuzivnyh-masterskih-prostye-veshchi-g-sankt-peterburg/": {
                    "subtitle": "Профессиональная стажировка команды центра · НКО-СОКРАТ (АСИ)",
                    "dirs": ["mentors-volunteers", "creative-studios"],
                    "supports": ["asi-nko-sokrat"],
                },
                "/resursnyy-centr-podderzhki-tvorchestva-dosuga-i-poleznoy-zanyatosti-dlya-detey-s-mentalnymi/": {
                    "subtitle": "Комплексная площадка мастерских, досуга и обучения специалистов · ФПГ",
                    "lead_replace": (
                        "Комплексная площадка БРОО «Синяя птица» для творческой реализации детей и подростков "
                        "с ментальными особенностями, полезной занятости в мастерских и методического сопровождения семей."
                    ),
                    "dirs": ["family-resource", "creative-studios"],
                    "supports": ["presidential-grant"],
                },
                "/shkola-nastavnikov-volonterov-dlya-pomoshchi-detyam-s-autizmom-iili-invalidnostyu-g-belgorod/": {
                    "subtitle": "Индивидуальное наставничество и социализация детей с РАС",
                    "lead_fix": ("с кратким название", "с кратким названием"),
                    "dirs": ["mentors-volunteers"],
                    "supports": ["regional-subsidy"],
                },
                "/fotoproekty/fotoproekt-obnimaya-krylyami/": {
                    "subtitle": "Юбилейный документальный фотопроект к 10-летию центра · 27 историй",
                    "dirs": ["photo-stories"],
                    "supports": ["special-project"],
                },
            }

            for proj in Publication.objects.filter(terms__path="publication-genre/program-project", active=True).distinct():
                spec = project_enrichment_by_slug.get(proj.legacy_url or "")
                upd_fields: list[str] = []
                if spec:
                    if spec.get("subtitle") and proj.subtitle != spec["subtitle"]:
                        proj.subtitle = spec["subtitle"]
                        upd_fields.append("subtitle")
                    if spec.get("lead_replace") and proj.lead != spec["lead_replace"]:
                        proj.lead = spec["lead_replace"]
                        upd_fields.append("lead")
                    elif spec.get("lead_fix"):
                        bad, good = spec["lead_fix"]
                        if bad in (proj.lead or ""):
                            proj.lead = (proj.lead or "").replace(bad, good)
                            upd_fields.append("lead")
                        for blk in ContentBlock.objects.filter(entity_id=proj.pk, block_type="rich_text"):
                            raw_h = str((blk.data or {}).get("html") or "")
                            if bad in raw_h:
                                blk_d = dict(blk.data or {})
                                blk_d["html"] = raw_h.replace(bad, good)
                                blk.data = blk_d
                                blk.save(update_fields=["data"])
                                updated_blocks += 1
                    if upd_fields:
                        proj.save(update_fields=upd_fields)

                    add_tids = [dir_terms[d].pk for d in spec.get("dirs", ()) if d in dir_terms]
                    add_tids.extend(sup_terms[s].pk for s in spec.get("supports", ()) if s in sup_terms)
                    if add_tids:
                        proj.terms.add(*add_tids)
                else:
                    low_txt = f"{proj.title} {proj.subtitle} {proj.lead}".lower()
                    if not proj.terms.filter(parent=dir_root).exists():
                        if any(k in low_txt for k in ("фотопроект", "фотоистор")):
                            proj.terms.add(dir_terms["photo-stories"].pk)
                        elif any(k in low_txt for k in ("наставник", "волонтер", "волонтёр", "стажиров")):
                            proj.terms.add(dir_terms["mentors-volunteers"].pk)
                        elif any(k in low_txt for k in ("студи", "мастерск", "театр", "творч")):
                            proj.terms.add(dir_terms["creative-studios"].pk)
                        elif "family-resource" in dir_terms:
                            proj.terms.add(dir_terms["family-resource"].pk)
                    if not proj.terms.filter(parent=sup_root).exists():
                        if "президентск" in low_txt:
                            proj.terms.add(sup_terms["presidential-grant"].pk)
                        elif "субсиди" in low_txt:
                            proj.terms.add(sup_terms["regional-subsidy"].pk)
                        elif "сократ" in low_txt or "агентств" in low_txt:
                            proj.terms.add(sup_terms["asi-nko-sokrat"].pk)
                        else:
                            proj.terms.add(sup_terms["special-project"].pk)

            # 10. Editorial two-column layout for /roditelyam/konsultaciya/ (intro + compact photo first, form below)
            p_kons = page_by_path.get("/roditelyam/konsultaciya/")
            if p_kons is not None:
                kons_blocks = list(ContentBlock.objects.filter(entity_id=p_kons.pk).order_by("position", "id"))
                needs_kons_rebuild = (
                    not kons_blocks
                    or kons_blocks[0].block_type == "form_embed"
                    or any(b.block_type == "figure" for b in kons_blocks)
                    or not any("bb-consult-card" in str((b.data or {}).get("html") or "") for b in kons_blocks)
                )
                if needs_kons_rebuild:
                    from edw_publisher.blocks import registry as block_registry
                    from edw_publisher.seo.og import person_avatar_url
                    from bluebird.models import FormDefinition
                    from filer.models import File as _FilerFile

                    consult_photo_url = ""
                    for b in kons_blocks:
                        if b.block_type == "figure":
                            fid = (b.data or {}).get("file_id")
                            if fid:
                                f_obj = _FilerFile.objects.filter(pk=fid).first()
                                if f_obj and f_obj.url:
                                    consult_photo_url = f_obj.url
                                    break
                        elif b.block_type == "rich_text":
                            m_img = re.search(
                                r'class="bb-consult-photo"[^>]*src="([^"]+)"|src="([^"]*kons-[^"]+)"',
                                str((b.data or {}).get("html") or ""),
                            )
                            if m_img:
                                consult_photo_url = m_img.group(1) or m_img.group(2)
                                break
                    if not consult_photo_url:
                        f_kons = _FilerFile.objects.filter(file__icontains="kons-").order_by("pk").first()
                        if f_kons and f_kons.url:
                            consult_photo_url = f_kons.url
                        else:
                            consult_photo_url = "/static/bluebird/photos/hero-sensory.webp"

                    elvira_p = Person.objects.filter(slug="elvira-markovich", active=True).first()
                    elvira_photo_url = (
                        (person_avatar_url(elvira_p, size=240) if elvira_p else "")
                        or (elvira_p.photo.url if (elvira_p and elvira_p.photo) else "")
                        or "/static/bluebird/brand/default-card.svg"
                    )
                    elvira_profile_url = elvira_p.get_detail_url() if elvira_p else "/o-nas/komanda/"
                    elvira_ref_attr = f' data-entity-ref="{elvira_p.pk}"' if elvira_p else ""

                    kons_intro_html = (
                        '<section class="bb-consult-card" aria-label="Как проходит первичная консультация">'
                        '<div class="bb-consult-card__main">'
                        '<div class="bb-consult-eyebrow">Очная навигационная встреча · бесплатно</div>'
                        '<p class="bb-consult-lead">'
                        "В жизни каждого родителя, который столкнулся с такими словами, как «ментальные нарушения» "
                        "и «аутизм», наступает ступор. Что делать? Как помочь своему ребёнку? Куда идти?"
                        "</p>"
                        "<p>"
                        "Если вы пришли на эту страницу, вы уже немного знаете о нас и нашей «Синей птице». "
                        "Наша первоочередная задача — понять, как мы можем помочь в каждом конкретном случае."
                        "</p>"
                        "<p>"
                        "Для этого вам необходимо прийти на личную консультацию к нашему специалисту — "
                        f'<a href="{elvira_profile_url}"{elvira_ref_attr}><strong>Эльвире Михайловне Маркович</strong></a>. '
                        "Она выслушает вас и даст рекомендации, которые помогут понять, куда двигаться дальше."
                        "</p>"
                        "<p>"
                        "Надеемся, что каждый обратившийся к нам найдёт хоть и небольшой, но ценный островок "
                        "уверенности, поддержки и развития. Вместе мы сможем многое!"
                        "</p>"
                        '<div class="bb-consult-facts">'
                        '<div class="bb-consult-fact">'
                        '<span class="bb-consult-fact__label">Запись по телефону</span>'
                        '<a class="bb-consult-fact__val" href="tel:+74722371785">+7 (4722) 37-17-85</a>'
                        '<span class="bb-consult-fact__sub">Будние дни, с 09:00 до 14:00</span>'
                        "</div>"
                        '<div class="bb-consult-fact">'
                        '<span class="bb-consult-fact__label">Место встречи</span>'
                        '<span class="bb-consult-fact__val">пр-т Б. Хмельницкого, 50</span>'
                        '<a class="bb-consult-fact__link" href="/o-nas/kontakty/">г. Белгород · схема проезда →</a>'
                        "</div>"
                        "</div>"
                        '<div class="bb-consult-actions">'
                        '<a class="bb-btn bb-btn--accent bb-btn--sm" href="#feedback-consultation_intake">Записаться онлайн ↓</a>'
                        '<a class="bb-btn bb-btn--outline bb-btn--sm" href="/roditelyam/marshruty-pomoshhi/">Маршруты помощи семье →</a>'
                        "</div>"
                        "</div>"
                        '<aside class="bb-consult-card__aside">'
                        '<figure class="bb-consult-figure">'
                        f'<img class="bb-consult-photo" src="{consult_photo_url}" alt="Личная первичная консультация родителя со специалистом семейного центра Синяя птица" loading="lazy">'
                        '<figcaption class="bb-consult-caption">Очная первичная встреча в семейном центре «Синяя птица»</figcaption>'
                        "</figure>"
                        '<div class="bb-consult-person">'
                        f'<img class="bb-consult-person__avatar" src="{elvira_photo_url}" alt="Эльвира Маркович" loading="lazy">'
                        '<div class="bb-consult-person__body">'
                        f'<a class="bb-consult-person__name" href="{elvira_profile_url}">Эльвира Михайловна Маркович</a>'
                        '<div class="bb-consult-person__role">Консультант семейного центра</div>'
                        '<div class="bb-consult-person__note">Первичный приём семей, подбор маршрута помощи, коррекционных занятий и мастерских</div>'
                        f'<a class="bb-consult-person__cta" href="{elvira_profile_url}">Профиль специалиста →</a>'
                        "</div>"
                        "</div>"
                        "</aside>"
                        "</section>"
                    )

                    ContentBlock.objects.filter(entity_id=p_kons.pk).delete()
                    ContentBlock.objects.create(
                        entity=p_kons,
                        position=0,
                        block_type="rich_text",
                        data=block_registry.validate("rich_text", {"html": kons_intro_html}),
                    )
                    if FormDefinition.objects.filter(slug="consultation_intake", is_active=True).exists():
                        ContentBlock.objects.create(
                            entity=p_kons,
                            position=1,
                            block_type="form_embed",
                            data=block_registry.validate(
                                "form_embed",
                                {
                                    "form_slug": "consultation_intake",
                                    "title": "Онлайн-запись на первичную консультацию",
                                },
                            ),
                        )
                    updated_blocks += 1

            # 11. Ensure /news/ (bluebird-news) exposes full Тип материала rubrication alongside Источник материала
            genre_root = _BluebirdTerm.objects.filter(slug="publication-genre", parent__isnull=True).first()
            dm_news = DataMart.objects.filter(slug="bluebird-news").first()
            if genre_root is not None and dm_news is not None:
                digest_genre, _ = _BluebirdTerm.objects.get_or_create(
                    slug="inclusive-digest",
                    parent=genre_root,
                    defaults={
                        "name": "Инклюзивное образование",
                        "semantic_rule": _BluebirdTerm.OR_RULE,
                        "active": True,
                    },
                )
                news_genre = _BluebirdTerm.objects.filter(slug="news", parent=genre_root).first()
                ext_origin = _BluebirdTerm.objects.filter(path="publication-origin/external-digest").first()
                genre_child_ids = list(genre_root.get_children().values_list("pk", flat=True))
                untagged_qs = Publication.objects.exclude(terms__in=genre_child_ids)
                if untagged_qs.exists():
                    ThroughModel = Publication.terms.through
                    ext_pks = (
                        set(untagged_qs.filter(terms=ext_origin).values_list("pk", flat=True))
                        if ext_origin is not None
                        else set()
                    )
                    all_untagged_pks = list(untagged_qs.values_list("pk", flat=True))
                    m2m_rows = []
                    for pub_pk in all_untagged_pks:
                        target_tid = (
                            digest_genre.pk
                            if (pub_pk in ext_pks or news_genre is None)
                            else news_genre.pk
                        )
                        m2m_rows.append(ThroughModel(entity_id=pub_pk, term_id=target_tid))
                    if m2m_rows:
                        ThroughModel.objects.bulk_create(m2m_rows, ignore_conflicts=True)
                dm_news.terms.add(genre_root.pk)

            _BluebirdTerm.objects.rebuild()
            try:
                from django.contrib.sites.models import Site

                Site.objects.update_or_create(
                    pk=1,
                    defaults={"domain": "autism31.ru", "name": "БРОО «Синяя птица»"},
                )
            except Exception:
                pass
            try:
                from edw.admin.modern import invalidate_edw_caches

                invalidate_edw_caches()
            except Exception:
                pass

        try:
            cache.clear()
        except Exception:
            pass

        self.stdout.write(
            self.style.SUCCESS(
                f"[fix_portal_links_and_assets] Готово: фидов={updated_feeds}, блоков={updated_blocks}, редиректов={upserted_redirects}."
            )
        )
