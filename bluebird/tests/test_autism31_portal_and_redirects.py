"""Automated tests for БРОО «Синяя птица» (autism31-site) Bluebird UI, Zero-PII form, and WP LegacyRedirect matrix."""
from __future__ import annotations

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import override_settings
from filer.models import File as FilerFile, Folder

from edw_publisher.wordpress_importer import decompile_wordpress_html, register_legacy_redirect

from bluebird.models import DataMart, FormDefinition, LegacyRedirect, Page, Person


@pytest.mark.django_db
def test_setup_autism31_portal_ia_datamarts_a11y_and_zero_pii_form(client):
    call_command("setup_autism31_portal", "--skip-network")

    # 1. Core 6 sections + /help/ exist
    for expected_path in (
        "/",
        "/roditelyam/",
        "/roditelyam/konsultaciya/",
        "/proekty/",
        "/otchety/",
        "/o-nas/",
        "/o-nas/komanda/",
        "/news/",
        "/help/",
    ):
        assert Page.objects.filter(path=expected_path, is_published=True, active=True).exists(), expected_path

    # 2. All DataMarts & Team Person records exist
    for dm_slug in ("bluebird-projects", "bluebird-reports", "bluebird-team", "bluebird-news", "bluebird-own-highlights"):
        assert DataMart.objects.filter(slug=dm_slug, active=True).exists(), dm_slug
    assert Person.objects.filter(is_published=True, is_service_agent=False).count() >= 5

    # 3. Zero-PII 152-FZ consultation form invariants
    form = FormDefinition.objects.get(slug="consultation_intake")
    assert form.purge_after_delivery is True
    assert form.require_consent is True
    assert form.require_pow is True
    assert form.ai_triage_enabled is True

    # 4. Home page renders Bluebird UI + GOST R 52872 accessibility bar + staging X-Robots-Tag
    with override_settings(EDW_PUBLISHER_ALLOW_INDEX=False):
        resp = client.get("/")
    assert resp.status_code == 200
    assert resp["X-Robots-Tag"] == "noindex, nofollow, noarchive"
    body = resp.content.decode("utf-8")
    assert 'id="bb-a11y-panel"' in body
    assert 'data-a11y-scale="85"' in body
    assert 'data-a11y-theme="bw"' in body
    assert 'data-close-a11y' in body
    assert 'aria-pressed="false"' in body
    assert "Синяя птица" in body
    assert "bb_a11y" not in resp.cookies

    # 4b. Valid bb_a11y cookie is refreshed with long-lived Max-Age (10 years / RFC 6265bis max rolling window)
    client.cookies["bb_a11y"] = "s:85.t:default.c:0.o:1"
    cookie_resp = client.get("/")
    assert cookie_resp.status_code == 200
    assert "bb_a11y" in cookie_resp.cookies
    assert cookie_resp.cookies["bb_a11y"].value == "s:85.t:default.c:0.o:1"
    assert int(cookie_resp.cookies["bb_a11y"]["max-age"]) == 315_360_000
    del client.cookies["bb_a11y"]

    # 5. /help/ renders QR tabs and 1-click copy requisites without WooCommerce
    help_resp = client.get("/help/")
    assert help_resp.status_code == 200
    help_html = help_resp.content.decode("utf-8")
    assert 'data-qr-tab="sber"' in help_html
    assert 'data-qr-tab="vtb"' in help_html
    assert "data-copy-text=" in help_html

    # 6. /roditelyam/konsultaciya/ renders editorial intro + compact photo BEFORE the Zero-PII form
    call_command("fix_portal_links_and_assets")
    kons_resp = client.get("/roditelyam/konsultaciya/")
    assert kons_resp.status_code == 200
    kons_html = kons_resp.content.decode("utf-8")
    assert "bb-consult-card" in kons_html
    assert "bb-consult-photo" in kons_html
    assert "consultation_intake" in kons_html
    assert kons_html.index("bb-consult-card") < kons_html.index("feedback-consultation_intake")

    # 7. /news/ places v0.2 temporal filter ('Период публикаций') in sidebar above the rubricator
    news_resp = client.get("/news/")
    assert news_resp.status_code == 200
    news_html = news_resp.content.decode("utf-8")
    assert "&quot;data-date-filter&quot;: &quot;sidebar&quot;" in news_html or '"data-date-filter": "sidebar"' in news_html


@pytest.mark.django_db
def test_legacy_redirect_matrix_trailing_slash_wp_query_and_pdf_files(client):
    call_command("setup_autism31_portal", "--skip-network")

    kons_page = Page.objects.get(path="/roditelyam/konsultaciya/")
    help_page = Page.objects.get(path="/help/")

    # Register N -> 1 WooCommerce redirects & WP page ID redirect
    for wc_path in ("/shop/", "/checkout/", "/product/pozhertvovanie/"):
        register_legacy_redirect(wc_path, target_entity=help_page, note="WC retirement")
    register_legacy_redirect(
        "/pervichnaya-konsultaciya/",
        target_entity=kons_page,
        legacy_source_id="wp:page:63",
        note="WP page #63",
    )

    # Register a legacy /wp-content/uploads/...pdf document redirect
    folder, _ = Folder.objects.get_or_create(name="Test Docs")
    pdf_file = FilerFile(folder=folder, original_filename="ustav_2025.pdf", name="Устав БРОО Синяя птица")
    pdf_file.file.save("ustav_2025.pdf", ContentFile(b"%PDF-1.4\n%test\n"), save=True)
    register_legacy_redirect(
        "/wp-content/uploads/2024/05/ustav_2025.pdf",
        target_file_id=pdf_file.pk,
        note="WP PDF upload",
    )

    # 1. N -> 1 WooCommerce -> /help/
    for wc_req in ("/shop/", "/shop", "/checkout/", "/product/pozhertvovanie"):
        r = client.get(wc_req)
        assert r.status_code == 301
        assert r["Location"] == "/help/"

    # 2. Trailing-slash insensitivity & /?p=63 query ID lookup
    r_path = client.get("/pervichnaya-konsultaciya")
    assert r_path.status_code == 301
    assert r_path["Location"] == "/roditelyam/konsultaciya/"

    r_qp = client.get("/?p=63")
    assert r_qp.status_code == 301
    assert r_qp["Location"] == "/roditelyam/konsultaciya/"

    # 3. Direct /wp-content/uploads/...pdf -> Filer URL + hits_count incremented
    r_pdf = client.get("/wp-content/uploads/2024/05/ustav_2025.pdf")
    assert r_pdf.status_code == 301
    assert r_pdf["Location"].endswith("ustav_2025.pdf")
    redir_row = LegacyRedirect.objects.get(old_path="/wp-content/uploads/2024/05/ustav_2025.pdf")
    assert redir_row.hits_count >= 1

    # 4. Percent-encoded Unicode slugs (№ = %E2%84%96 / %e2%84%96 and emoji %f0%9f%92%99)
    register_legacy_redirect(
        "https://autism31.ru/shkola-%e2%84%96-19-i-den-autizma-%f0%9f%92%99/",
        target_entity=kons_page,
        note="WP Unicode slug",
    )
    for uni_req in (
        "/shkola-%E2%84%96-19-i-den-autizma-%F0%9F%92%99/",
        "/shkola-%e2%84%96-19-i-den-autizma-%f0%9f%92%99",
        "/shkola-№-19-i-den-autizma-💙/",
    ):
        r_uni = client.get(uni_req)
        assert r_uni.status_code == 301
        assert r_uni["Location"] == "/roditelyam/konsultaciya/"


def test_elementor_html_decompiler_strips_bloat_and_extracts_lead():
    sample_elementor = """
    <div class="elementor elementor-15"><style>.elementor-15{color:red}</style>
      <div class="e-con-inner">
        <p>Белгородская региональная общественная организация «Синяя птица» помогает детям с РАС и их семьям с 2015 года.</p>
        <ul>
          <li>Бесплатные первичные консультации для родителей и маршруты ранней помощи</li>
          <li>Инклюзивные творческие мастерские и адаптивная физкультура</li>
        </ul>
      </div>
    </div>
    """
    blocks, lead, facts = decompile_wordpress_html(sample_elementor, base_url="https://autism31.ru")
    assert any(bt == "rich_text" for bt, _ in blocks)
    rich_html = dict(blocks)["rich_text"]["html"]
    assert "elementor-15" not in rich_html
    assert "<style>" not in rich_html
    assert "Синяя птица" in lead
    assert len(facts) >= 2


@pytest.mark.django_db
def test_import_spasibo31_mothers_datamart_and_decommission_redirects(client):
    call_command("setup_autism31_portal", "--skip-network")
    team_before = Person.objects.filter(section_path="/o-nas/komanda/", is_published=True).count()

    call_command("import_spasibo31", "--skip-network")

    # 1. All 9 mothers exist under /proekty/spasibo/ with layout_key='person_story' without altering /o-nas/komanda/ count
    mothers = list(Person.objects.filter(section_path="/proekty/spasibo/", is_published=True).order_by("sort_order"))
    assert len(mothers) == 9
    assert Person.objects.filter(section_path="/o-nas/komanda/", is_published=True).count() == team_before
    assert DataMart.objects.filter(slug="bluebird-spasibo-mothers", active=True).exists()

    # 2. Reorganized /proekty/spasibo/ hub page renders 200
    hub_resp = client.get("/proekty/spasibo/")
    assert hub_resp.status_code == 200
    hub_html = hub_resp.content.decode("utf-8")
    assert "Спецпроект «Спасибо за тебя»" in hub_html
    assert "Наталья Малыхина" in hub_html

    # 3. Individual mother portrait page & Markdown mirror render 200
    vk_resp = client.get("/proekty/spasibo/viktoriya-korban/")
    assert vk_resp.status_code == 200
    assert "Виктория Корбан" in vk_resp.content.decode("utf-8")
    vk_md = client.get("/proekty/spasibo/viktoriya-korban.md")
    assert vk_md.status_code == 200

    # 4. Decommissioned spasibo31.ru host 301 redirects & prefixed LegacyRedirect routes
    r_host_story = client.get("/888.html", HTTP_HOST="spasibo31.ru")
    assert r_host_story.status_code == 301
    assert r_host_story["Location"].endswith("/proekty/spasibo/viktoriya-korban/")

    r_host_root = client.get("/", HTTP_HOST="www.spasibo31.ru")
    assert r_host_root.status_code == 301
    assert r_host_root["Location"].endswith("/proekty/spasibo/")

    for pref_url in ("/spasibo31/888.html", "/proekty/spasibo/888.html"):
        r_pref = client.get(pref_url)
        assert r_pref.status_code == 301
        assert r_pref["Location"] == "/proekty/spasibo/viktoriya-korban/"


@pytest.mark.django_db
def test_universal_gallery_and_lightbox_rendering_and_caption_sanitization(client):
    import io
    from PIL import Image as PilImage
    from filer.models import Image as FilerImage
    from edw_publisher.templatetags.publisher_tags import clean_media_caption
    from bluebird.models import ContentBlock, Publication

    call_command("setup_autism31_portal", "--skip-network")

    # 1. Verify caption sanitizer filters WP technical junk while keeping human prose
    assert clean_media_caption("% postname%") == ""
    assert clean_media_caption("elzh2474.jpg__750x415_q75_crop-True_subsampling-2_upscale") == ""
    assert clean_media_caption("IMG_20260601_111851") == ""
    assert clean_media_caption("Снимок экрана 2026-04-03 155952") == ""
    assert clean_media_caption("7b4963e409bbce7f10204d0562d7a6f5") == ""
    assert clean_media_caption("🔹") == ""
    assert clean_media_caption("Публичный годовой отчёт за 2025 год") == "Публичный годовой отчёт за 2025 год"

    # 2. Create test images with 16:9 slide, 16:10 collage, and A4 portrait dimensions
    folder, _ = Folder.objects.get_or_create(name="test-gallery")

    def _make_filer_img(name: str, w: int, h: int) -> FilerImage:
        buf = io.BytesIO()
        PilImage.new("RGB", (w, h), (32, 44, 156)).save(buf, format="WEBP")
        return FilerImage.objects.create(
            folder=folder,
            original_filename=name,
            file=ContentFile(buf.getvalue(), name=name),
        )

    im_slide = _make_filer_img("slide-16x9.webp", 960, 540)
    im_photo = _make_filer_img("photo-16x10.webp", 800, 500)
    im_cert = _make_filer_img("cert-a4.webp", 420, 594)
    im_fig = _make_filer_img("figure-doc.webp", 600, 400)

    pub = Publication.objects.create(
        title="Тест универсальной галереи",
        section_path="/otchety/",
        status="published",
        active=True,
    )
    ContentBlock.objects.create(
        entity=pub,
        position=0,
        block_type="figure",
        data={
            "file_id": im_fig.pk,
            "align": "wide",
            "caption": "Творческая мастерская центра",
            "author": "Наталья Малыхина",
            "alt": "Творческая мастерская",
        },
    )
    ContentBlock.objects.create(
        entity=pub,
        position=1,
        block_type="gallery",
        data={
            "title": "Фотоматериалы",
            "layout": "showcase",
            "items": [
                {"file_id": im_slide.pk, "caption": "Годовой отчёт организации", "author": "", "alt": "Слайд отчёта"},
                {"file_id": im_photo.pk, "caption": "% postname%", "author": "", "alt": "IMG_20260601_111851"},
                {"file_id": im_cert.pk, "caption": "img024.jpg", "author": "Архив центра", "alt": "Свидетельство"},
            ],
        },
    )

    resp = client.get(pub.get_detail_url())
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")

    # Assets & universal hooks
    assert "edw_publisher/gallery.css" in html
    assert "edw_publisher/gallery.js" in html
    assert 'data-edw-gallery' in html
    assert 'data-gallery-view="showcase"' in html
    assert 'data-gallery-count="3"' in html
    assert 'data-gallery-filmstrip' in html
    assert 'data-edw-lightbox="entity-figures"' in html

    # Aspect-aware fit hints prevent cropping 16:9 slides and vertical A4 certificates
    assert 'data-orientation="wide"' in html
    assert 'data-orientation="portrait"' in html
    assert 'data-fit="contain"' in html
    assert 'data-fit="cover"' in html

    # Human captions kept, WP filename/placeholder junk suppressed
    assert "Годовой отчёт организации" in html
    assert "Творческая мастерская центра" in html
    assert "% postname%" not in html
    assert "img024.jpg" not in html


@pytest.mark.django_db
def test_import_obnimaya_krylyami_rebuilds_project_card_with_stories_and_person_links(client):
    from bluebird.models import Publication

    call_command("setup_autism31_portal", "--skip-network")
    call_command("import_obnimaya_krylyami", "--generate-placeholder-photos", "--skip-rag")

    pub = Publication.objects.get(title="Фотопроект «Обнимая крыльями»")
    assert pub.entityimage_set.count() == 1
    assert len(pub.key_facts) == 4

    resp = client.get(pub.get_detail_url())
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")

    assert "Екатерина Севрюкова" in body
    assert "Степан Семернин" in body
    assert "Слово авторов фотопроекта" in body
    assert "Павел Колядин" in body
    assert 'data-gallery-count="27"' in body
    assert "/o-nas/komanda/olga-dimchenko/" in body
    # Redesigned breadcrumbs include Home + parent Проекты section, monochrome vector calendar, and serif title accent
    assert 'href="/proekty/"' in body
    assert 'class="bb-meta-icon"' in body
    assert "📅" not in body
    assert 'class="bb-title-accent"' in body

    # Dedicated special-project Page /proekty/obnimaya-krylyami/ is live and listed alongside «Спасибо за тебя» under Проекты
    r_page = client.get("/proekty/obnimaya-krylyami/")
    assert r_page.status_code == 200
    page_body = r_page.content.decode("utf-8")
    assert "Екатерина Севрюкова" in page_body
    assert 'data-gallery-count="27"' in page_body
    assert 'href="/proekty/spasibo/"' in page_body
    assert 'href="/proekty/obnimaya-krylyami/"' in page_body


@pytest.mark.django_db
def test_unpack_portal_pdfs_populates_routes_reviews_and_annual_reports(client):
    from bluebird.models import Publication

    call_command("setup_autism31_portal", "--skip-network")
    pub49 = Publication.objects.create(pk=49, title="Отчёт 2023", section_path="/otchety/", status="published", active=True)
    pub50 = Publication.objects.create(pk=50, title="Отчёт 2024", section_path="/otchety/", status="published", active=True)
    pub46 = Publication.objects.create(pk=46, title="Отчёты Минюст", section_path="/otchety/", status="published", active=True)

    call_command("unpack_portal_pdfs", "--generate-placeholder-assets", "--skip-rag")

    r_routes = client.get("/roditelyam/marshruty-pomoshhi/")
    assert r_routes.status_code == 200
    routes_html = r_routes.content.decode("utf-8")
    assert "Базовый алгоритм семьи: первые 5 шагов" in routes_html
    assert "Оформление инвалидности ребёнку" in routes_html
    assert 'href="/roditelyam/"' in routes_html

    r_rev = client.get("/o-nas/otzyvy/")
    assert r_rev.status_code == 200
    rev_html = r_rev.content.decode("utf-8")
    assert "Галина Пятых" in rev_html
    assert "Голоса родителей: 2025 год от «первых лиц»" in rev_html

    for pub_obj, marker in ((pub49, "8 584 648,49"), (pub50, "18 130 539,01"), (pub46, "Стандарт информационной открытости НКО")):
        resp = client.get(pub_obj.get_detail_url())
        assert resp.status_code == 200
        assert marker in resp.content.decode("utf-8")

    r_minyust = client.get("/otchety/minyust/")
    assert r_minyust.status_code == 200
    minyust_html = r_minyust.content.decode("utf-8")
    assert "Стандарт информационной открытости НКО" in minyust_html
    assert 'href="/otchety/minyust/"' in minyust_html

    # Verify ope_media_gate allows /media/avatars/person-<pk>-<hash>-<size>.webp derivatives for live specialists
    import io
    from PIL import Image as PilImage
    from filer.models import Image as FilerImage
    from edw_publisher.seo.og import person_avatar_url

    folder, _ = Folder.objects.get_or_create(name="test-avatars")
    buf = io.BytesIO()
    PilImage.new("RGB", (500, 600), (32, 44, 156)).save(buf, format="WEBP")
    f_img = FilerImage.objects.create(folder=folder, original_filename="spec.webp", file=ContentFile(buf.getvalue(), name="spec.webp"))
    spec = Person.objects.filter(section_path="/o-nas/komanda/", is_published=True, active=True).first()
    spec.photo = f_img
    spec.save(update_fields=["photo"])
    from django.test import RequestFactory
    from bluebird.media_gate import ope_media_gate

    av_url = person_avatar_url(spec, size=240)
    assert av_url.startswith("/media/avatars/person-")
    req = RequestFactory().get(av_url, HTTP_X_OPE_MEDIA_GATE="1")
    gate_resp = ope_media_gate(req, relpath=av_url.removeprefix("/media/"))
    assert gate_resp.status_code == 200
    assert gate_resp["X-Accel-Redirect"].startswith("/_internal_media/avatars/person-")


@pytest.mark.django_db
def test_search_modal_and_search_page_render_bluebird_example_queries(client):
    call_command("setup_autism31_portal", "--skip-network")

    help_resp = client.get("/help/")
    assert help_resp.status_code == 200
    help_html = help_resp.content.decode("utf-8")
    assert "Примеры поисковых запросов" in help_html
    assert 'data-kb-example="маршруты помощи и ПМПК"' in help_html
    assert 'data-kb-example="первичная консультация для семьи"' in help_html
    assert 'aria-label="Главная страница"' in help_html
    assert "<span>Главная</span>" not in help_html

    search_resp = client.get("/search/")
    assert search_resp.status_code == 200
    search_html = search_resp.content.decode("utf-8")
    assert "Поиск по материалам" in search_html
    assert 'class="bb-breadcrumbs-nav"' in search_html
    assert 'class="mk-breadcrumbs__item is-current"' in search_html
    assert 'aria-label="Главная страница"' in search_html
    assert "<span>Главная</span>" not in search_html
    assert "bb-eyebrow__dot" not in search_html
    assert "mk-breadcrumbs__sep" not in search_html
    assert 'class="bb-title-accent"' in search_html
    assert "Маршруты помощи и ПМПК" in search_html
    assert "электронный документооборот ОСК" not in search_html


@pytest.mark.django_db
def test_double_underscore_thumbnails_rss_feed_and_legacy_link_repairs(client):
    import io
    from django.test import RequestFactory
    from PIL import Image as PilImage
    from filer.models import Image as FilerImage
    from easy_thumbnails.files import get_thumbnailer
    from bluebird.media_gate import ope_media_gate
    from bluebird.models import ContentBlock, Publication

    call_command("setup_autism31_portal", "--skip-network")

    # 1. RSS feed /feeds/main.xml returns 200 OK XML
    feed_resp = client.get("/feeds/main.xml")
    assert feed_resp.status_code == 200
    assert b"<rss" in feed_resp.content

    # 2. ope_media_gate allows easy_thumbnails derivative when original filename itself contains "__"
    folder, _ = Folder.objects.get_or_create(name="test-double-underscore")
    buf = io.BytesIO()
    PilImage.new("RGB", (800, 600), (40, 80, 160)).save(buf, format="WEBP")
    orig_name = "95d42e3cde_fit-in1280x800filters_no_upscale__f5925_18.webp"
    f_img = FilerImage.objects.create(
        folder=folder,
        original_filename=orig_name,
        file=ContentFile(buf.getvalue(), name=orig_name),
    )
    pub = Publication.objects.create(
        title="Декабрь 2025 в Синей птице",
        section_path="/otchety/",
        status="published",
        active=True,
    )
    ContentBlock.objects.create(
        entity=pub,
        position=0,
        block_type="figure",
        data={"file_id": f_img.pk, "align": "wide", "caption": "", "alt": "", "author": ""},
    )
    ContentBlock.objects.create(
        entity=pub,
        position=1,
        block_type="rich_text",
        data={
            "html": (
                '<p><a href="/kontakty">Контакты</a> · '
                '<a href="/sites/default/files/2025/05/godovoy_otchet_broo_sinyaya_ptica_za_2024_god.pdf">Отчёт</a></p>'
            )
        },
    )
    thumb = get_thumbnailer(f_img).get_thumbnail({"size": (1600, 1200)})
    thumb_url = thumb.url
    assert "__" in f_img.file.name
    assert thumb_url.startswith("/media/filer_public_thumbnails/")
    req = RequestFactory().get(thumb_url, HTTP_X_OPE_MEDIA_GATE="1")
    gate_resp = ope_media_gate(req, relpath=thumb_url.removeprefix("/media/"))
    assert gate_resp.status_code == 200
    assert gate_resp["X-Accel-Redirect"].startswith("/_internal_media/filer_public_thumbnails/")

    # 3. fix_portal_links_and_assets rewrites legacy hrefs and registers 301 LegacyRedirects
    call_command("fix_portal_links_and_assets")
    pub_resp = client.get(pub.get_detail_url())
    assert pub_resp.status_code == 200
    body = pub_resp.content.decode("utf-8")
    assert 'href="/o-nas/kontakty/"' in body
    assert 'href="/otchety/50.html"' in body

    r_redir = client.get("/kontakty")
    assert r_redir.status_code == 301
    assert r_redir["Location"].endswith("/o-nas/kontakty/")

    # 4. Parent section /roditelyam/ renders subsection navigation cards (.bb-subnav-card)
    r_rod = client.get("/roditelyam/")
    assert r_rod.status_code == 200
    rod_html = r_rod.content.decode("utf-8")
    assert "bb-subnav-card" in rod_html
    assert 'href="/roditelyam/konsultaciya/"' in rod_html
    assert 'href="/roditelyam/marshruty-pomoshhi/"' in rod_html
    assert 'href="/roditelyam/gos-zanyatiya/"' in rod_html

    # 5. Homepage DataMart uses limit=8 (2 full rows of 4 columns)
    from bluebird.models import DataMart as BluebirdDataMart

    dm_home = BluebirdDataMart.objects.get(slug="bluebird-own-highlights")
    assert dm_home.limit == 8

    # 6. Spasibo mother story strips leading duplicate uncaptioned portrait figure
    mother = Person.objects.create(
        name="Виктория Корбан",
        slug="viktoriya-korban-test",
        section_path="/proekty/spasibo/",
        layout_key="person_story",
        is_published=True,
        active=True,
    )
    ContentBlock.objects.create(
        entity=mother,
        position=0,
        block_type="figure",
        data={"file_id": f_img.pk, "align": "wide", "caption": "", "alt": "Виктория Корбан", "author": "Наталья Малыхина"},
    )
    ContentBlock.objects.create(
        entity=mother,
        position=1,
        block_type="rich_text",
        data={"html": "<p>История семьи Виктории Корбан.</p>"},
    )
    call_command("fix_portal_links_and_assets")
    rem_types = list(ContentBlock.objects.filter(entity_id=mother.pk).order_by("position").values_list("block_type", flat=True))
    assert rem_types == ["rich_text"]

    # 7. Contacts page /o-nas/kontakty/ renders structured editorial contact cards + ad-clipped Yandex Map without stock clipart
    r_cnt = client.get("/o-nas/kontakty/")
    assert r_cnt.status_code == 200
    cnt_html = r_cnt.content.decode("utf-8")
    assert "bb-contacts-people" in cnt_html
    assert "bb-map-banner" in cnt_html
    assert "yandex.ru/map-widget/v1/?um=constructor%3A0a6a919f1986657ac67af871ba40d18356b3d0cd383b301041cfad7696b93068" in cnt_html
    assert "+7 (4722) 37-17-85" in cnt_html
    assert "+7 (910) 224-75-74" in cnt_html
    assert "elementor-icon-list" not in cnt_html
    assert "perf-wp-theme" not in cnt_html


@pytest.mark.django_db
def test_import_smi_publications_redirect_datamart_and_http_302(client):
    from django.test import RequestFactory
    from edw.rest.serializers.entity import EntitySummarySerializer
    from edw_publisher.views.public import preview_url
    from bluebird.models import ContentBlock, DataMart, Page, Publication

    call_command("setup_autism31_portal", "--skip-network")
    call_command("import_smi_publications", "--skip-network", "--generate-placeholder-images", "--skip-rag")

    # 1. /o-nas/smi/ embeds bluebird-smi DataMart instead of legacy photo gallery
    smi_page = Page.objects.get(path="/o-nas/smi/")
    blocks = list(ContentBlock.objects.filter(entity=smi_page).order_by("position"))
    assert [b.block_type for b in blocks] == ["datamart_embed"]
    dm_smi = DataMart.objects.get(slug="bluebird-smi")
    assert blocks[0].data["data_mart_id"] == dm_smi.pk

    page_resp = client.get("/o-nas/smi/")
    assert page_resp.status_code == 200
    page_html = page_resp.content.decode("utf-8")
    assert "Публикации и репортажи СМИ" in page_html
    assert "Фотоматериалы" not in page_html

    # 2. All 26 external press mentions imported with redirect-url characteristic & cover images
    smi_pubs = list(Publication.objects.filter(section_path="/o-nas/smi/", status="published", active=True))
    assert len(smi_pubs) == 26
    for p in smi_pubs:
        assert p.get_redirect_url()
        assert p.entityimage_set.exists()

    # 3. EntitySummarySerializer emits entity/publication_wrapper/redirect-url for django-edw target="_blank"
    ext_pub = Publication.objects.get(legacy_url="smi://smi-05-vesti-belgorod-efir-02-04-2026")
    req = RequestFactory().get("/o-nas/smi/", HTTP_HOST="autism31.ru", secure=True)
    summary = EntitySummarySerializer(ext_pub, context={"request": req, "data_mart": dm_smi}).data
    char_paths = {c["path"]: c["values"] for c in summary["short_characteristics"]}
    assert char_paths.get("entity/publication_wrapper/redirect-url") == ["https://belgorodtv.ru/?p=405635"]
    assert summary["extra"]["is_redirect"] is True
    assert summary["extra"]["redirect_domain"] == "belgorodtv.ru"
    assert "bb-ext-badge" in summary["media"]

    # 4. Public GET /o-nas/smi/<pk>.html counts view in cache and returns HTTP 302 to external media URL
    from django.core.cache import cache
    from bluebird.models import Entity

    cache.delete(f"edwpub:views:{ext_pub.pk}")
    r_pub = client.get(ext_pub.get_detail_url(), HTTP_USER_AGENT="Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) Chrome/130.0")
    assert r_pub.status_code == 302
    assert r_pub["Location"] == "https://belgorodtv.ru/?p=405635"
    assert int(cache.get(f"edwpub:views:{ext_pub.pk}") or 0) >= 1

    # 5. Newspaper PDF item redirects to local django-filer PDF URL
    pdf_pub = Publication.objects.get(legacy_url="smi://smi-06-belgorodskaya-pravda-14")
    r_pdf = client.get(pdf_pub.get_detail_url())
    assert r_pdf.status_code == 302
    assert r_pdf["Location"].startswith("/media/")
    assert r_pdf["Location"].lower().endswith(".pdf")

    # 6. Signed editorial preview still renders HTML card (HTTP 200) for editors
    r_prev = client.get(preview_url(ext_pub))
    assert r_prev.status_code == 200
    assert ext_pub.title in r_prev.content.decode("utf-8")

    # 7. External SMI redirect items do not leak into homepage bluebird-own-highlights DataMart
    dm_own = DataMart.objects.get(slug="bluebird-own-highlights")
    qs_own = Entity.objects.semantic_filter(list(dm_own.terms.values_list("id", flat=True)))
    qs_smi = Entity.objects.semantic_filter(list(dm_smi.terms.values_list("id", flat=True)))
    assert not qs_own.filter(pk=ext_pub.pk).exists()
    assert qs_smi.filter(pk=ext_pub.pk).exists()


@pytest.mark.django_db
def test_bulk_s1_autotag_admin_action_and_cli_for_workers_and_parents(client, monkeypatch):
    from django.contrib.auth import get_user_model
    from django.urls import reverse
    from edw_publisher.ai import backends as ai_backends
    from bluebird.models import Person, Term

    # Avoid waiting on live staging pull-worker heartbeat against isolated pytest test_ DB
    monkeypatch.setattr(ai_backends.PullWorkerBackend, "available", lambda self: False)

    call_command("setup_autism31_portal", "--skip-network")
    call_command("import_spasibo31", "--skip-network")

    pg_root = Term.objects.get(slug="person-group")
    assert pg_root.semantic_rule == Term.XOR_RULE

    mother = Person.objects.filter(section_path="/proekty/spasibo/", active=True).first()
    assert mother is not None
    assert mother.layout_key == "person_story"

    worker = Person.objects.filter(section_path="/o-nas/komanda/", is_service_agent=False, active=True).first()
    assert worker is not None

    # 1. Verify CLI batch autotag_s1 runs across all workers and parents without breaking XOR groups or person_story layout
    call_command("autotag_s1", "--kind", "person")
    mother.refresh_from_db()
    worker.refresh_from_db()
    assert mother.layout_key == "person_story"
    assert mother.terms.filter(slug="spasibo-mothers").exists()
    assert not mother.terms.filter(slug="team").exists()
    assert worker.terms.filter(slug="team").exists()
    assert not worker.terms.filter(slug="spasibo-mothers").exists()

    # 2. Verify Django Admin changelist action bulk_ai_autotag_entities (confirmation + apply_bulk=1)
    User = get_user_model()
    chief = User.objects.create_superuser("chief_bulk_s1", "chief@example.org", "pass12345")
    Person.objects.create(
        slug="chief-bulk-s1-agent",
        user=chief,
        name="Главред теста S1",
        role="editor_in_chief",
        is_service_agent=True,
        is_published=False,
        active=True,
    )
    client.force_login(chief)
    changelist_url = reverse("admin:bluebird_person_changelist")

    # Step A: open bulk action confirmation screen
    r_confirm = client.post(
        changelist_url,
        {
            "action": "bulk_ai_autotag_entities",
            "_selected_action": [str(worker.pk), str(mother.pk)],
        },
    )
    assert r_confirm.status_code == 200
    assert "Массовая ИИ-авторазметка терминов EDW" in r_confirm.content.decode("utf-8")

    # Step B: apply bulk S1 auto-tagging
    r_apply = client.post(
        changelist_url,
        {
            "action": "bulk_ai_autotag_entities",
            "apply_bulk": "1",
            "mode": "add",
            "_selected_action": [str(worker.pk), str(mother.pk)],
        },
        follow=True,
    )
    assert r_apply.status_code == 200
    assert "ИИ-авторазметка Laya" in r_apply.content.decode("utf-8")


@pytest.mark.django_db
def test_projects_datamart_rubrication_tree_and_rich_card_metadata(client):
    import json
    from django.urls import reverse
    from bluebird.models import DataMart, Publication, Term

    call_command("setup_autism31_portal", "--skip-network")

    dm_proj = DataMart.objects.get(slug="bluebird-projects")
    proj_genre = Term.objects.get(path="publication-genre/program-project")
    dir_studio = Term.objects.get(path="help-direction/creative-studios")
    sup_fpg = Term.objects.get(path="project-support/presidential-grant")

    proj = Publication.objects.create(
        title="Инклюзивная творческая студия «Синяя птица»",
        subtitle="Фонд президентских грантов · ТОП-100 лучших проектов России",
        lead="Комплексные занятия театральным и прикладным творчеством для детей с РАС (ТОП-100 лучших проектов России).",
        section_path="/proekty/",
        status="published",
        active=True,
    )
    proj.terms.add(proj_genre.pk, dir_studio.pk, sup_fpg.pk)

    # 1. Term-tree endpoint exposes both 'help-direction' and 'project-support' rubrication branches
    tree_resp = client.get(reverse("edw:data-mart-term-tree", args=[dm_proj.pk, "json"]))
    assert tree_resp.status_code == 200
    tree_nodes = {n["slug"]: n for n in json.loads(tree_resp.content)}
    assert tree_nodes["help-direction"]["structure"] == "limb"
    assert len(tree_nodes["help-direction"]["children"]) == 4
    assert tree_nodes["project-support"]["structure"] == "limb"
    assert len(tree_nodes["project-support"]["children"]) == 4

    # 2. Card summary extra prioritizes specific program rubrics and combines subtitle + lead
    extra = proj.get_summary_extra()
    assert "Инклюзивные студии и мастерские" in extra["rubrics"]
    assert "Фонд президентских грантов" in extra["rubrics"]
    assert "ТОП-100 лучших проектов России" in extra["short_subtitle"]
    assert "Комплексные занятия" in extra["short_subtitle"]


@pytest.mark.django_db
def test_production_domain_autism31_ru_www_301_redirect_and_host_aware_indexing(client):
    from django.contrib.sites.models import Site

    call_command("setup_autism31_portal", "--skip-network")

    assert Site.objects.get(pk=1).domain == "autism31.ru"

    # 1. 3rd-level www.autism31.ru redirects 301 to 2nd-level autism31.ru preserving scheme, path, and query string
    r_www_http = client.get("/proekty/?utm_source=vk", HTTP_HOST="www.autism31.ru")
    assert r_www_http.status_code == 301
    assert r_www_http["Location"] == "http://autism31.ru/proekty/?utm_source=vk"

    r_www_https = client.get("/roditelyam/konsultaciya/", HTTP_HOST="www.autism31.ru", secure=True)
    assert r_www_https.status_code == 301
    assert r_www_https["Location"] == "https://autism31.ru/roditelyam/konsultaciya/"

    # 2. Canonical 2nd-level autism31.ru opens 200 OK and allows indexing even when staging default is False
    with override_settings(EDW_PUBLISHER_ALLOW_INDEX=False):
        r_prod = client.get("/", HTTP_HOST="autism31.ru", secure=True)
        assert r_prod.status_code == 200
        assert "X-Robots-Tag" not in r_prod

        r_prod_robots = client.get("/robots.txt", HTTP_HOST="autism31.ru", secure=True)
        assert r_prod_robots.status_code == 200
        robots_body = r_prod_robots.content.decode("utf-8")
        assert "Allow: /" in robots_body
        assert "Sitemap: https://autism31.ru/sitemap.xml" in robots_body
        assert "X-Robots-Tag" not in r_prod_robots

        # 3. Staging mirror autism31.infolabs.ru remains protected from duplicate search indexing
        r_stage = client.get("/", HTTP_HOST="autism31.infolabs.ru", secure=True)
        assert r_stage.status_code == 200
        assert r_stage["X-Robots-Tag"] == "noindex, nofollow, noarchive"

        r_stage_robots = client.get("/robots.txt", HTTP_HOST="autism31.infolabs.ru", secure=True)
        assert r_stage_robots.status_code == 200
        assert "Disallow: /" in r_stage_robots.content.decode("utf-8")


@pytest.mark.django_db
def test_prelaunch_audit_remediation_p0_p1_p2(client, monkeypatch):
    import io
    import json
    from django.contrib.auth import get_user_model
    from django.test import RequestFactory
    from PIL import Image as PilImage
    from filer.models import Image as FilerImage
    from edw_publisher.ai import backends as ai_backends
    from edw_publisher.ai.form_triage import build_anonymized_form_state
    from edw_publisher.ai.s1_coprocessor import simulate_form_triage
    from edw_publisher.views.studio import preflight_check
    from bluebird.models import ContentBlock, KnowledgeChunk, Publication

    monkeypatch.setattr(ai_backends.PullWorkerBackend, "available", lambda self: False)

    call_command("setup_autism31_portal", "--skip-network")

    User = get_user_model()
    auditor = User.objects.create_superuser("preflight_auditor", "audit@example.org", "pass12345")
    rf = RequestFactory()

    def _run_preflight(pg: Page) -> dict:
        req = rf.get("/api/publisher/studio/preflight/", {"entity_kind": "page", "entity_id": str(pg.pk)}, HTTP_HOST="autism31.ru", secure=True)
        req.user = auditor
        return json.loads(preflight_check(req).content)

    otchety_parent = Page.objects.get(path="/otchety/")
    proekty_parent = Page.objects.get(path="/proekty/")

    # Seed pre-remediation pages & legacy WP template macros
    oferta_pg, _ = Page.objects.update_or_create(
        slug="oferta",
        parent=otchety_parent,
        defaults={"title": "Публичная оферта о заключении договора пожертвования", "is_published": True, "active": True},
    )
    dup_terms_pg, _ = Page.objects.update_or_create(
        slug="usloviya-pozhertvovanij",
        parent=otchety_parent,
        defaults={"title": "Условия сервиса сбора пожертвований", "is_published": True, "active": True},
    )
    ContentBlock.objects.create(
        entity=dup_terms_pg,
        position=0,
        block_type="rich_text",
        data={"html": "<p>Получатель: #LEGAL_NAME#, р/с #BANK_ACCOUNT#, БИК #BANK_BIC#.</p>"},
    )
    KnowledgeChunk.objects.update_or_create(
        entity=dup_terms_pg,
        chunk_index=0,
        defaults={
            "entity_kind": "page",
            "url": dup_terms_pg.path,
            "title": dup_terms_pg.title,
            "content": "Шаблон #LEGAL_NAME#",
            "content_hash": "test-dup-terms-hash",
        },
    )

    pd_pg, _ = Page.objects.update_or_create(
        slug="personal-data",
        parent=otchety_parent,
        defaults={
            "title": "Политика обработки персональных данных",
            "lead": "Оператор #LEGAL_NAME#",
            "is_published": True,
            "active": True,
        },
    )
    ContentBlock.objects.create(
        entity=pd_pg,
        position=0,
        block_type="rich_text",
        data={"html": "<p>Организация «#LEGAL_NAME#», отзыв согласия: #ADMIN_EMAIL#, сайт #SITE_URL#.</p>"},
    )

    # Preflight check MUST reject unresolved #UPPERCASE_MACRO# placeholders before remediation
    pre_report = _run_preflight(pd_pg)
    assert pre_report["passed"] is False
    assert any("#LEGAL_NAME#" in err for err in pre_report["errors"])

    # Canonical pages & duplicate publications (#40, #46)
    Page.objects.update_or_create(
        slug="obnimaya-krylyami",
        parent=proekty_parent,
        defaults={"title": "Фотопроект «Обнимая крыльями»", "is_published": True, "active": True},
    )
    Page.objects.update_or_create(
        slug="minyust",
        parent=otchety_parent,
        defaults={"title": "Отчёты в Минюст России", "is_published": True, "active": True},
    )
    pub40 = Publication.objects.create(title="Фотопроект «Обнимая крыльями»", section_path="/proekty/", status="published", active=True)
    pub46 = Publication.objects.create(title="Отчёты в Минюст", section_path="/otchety/", status="published", active=True)

    # Archival publication with fixed 500px table & empty figure alt + untagged archive posts
    folder, _ = Folder.objects.get_or_create(name="audit-remediation-test")
    buf = io.BytesIO()
    PilImage.new("RGB", (640, 480), (32, 44, 156)).save(buf, format="WEBP")
    f_img = FilerImage.objects.create(
        folder=folder,
        original_filename="audit-doc.webp",
        file=ContentFile(buf.getvalue(), name="audit-doc.webp"),
    )
    fin_pub = Publication.objects.create(
        title="Отчёты о пожертвованиях в 2015–2019 годах",
        section_path="/otchety/",
        status="published",
        active=True,
    )
    ContentBlock.objects.create(
        entity=fin_pub,
        position=0,
        block_type="rich_text",
        data={"html": '<table style="width: 500px;" width="500"><tr><td>Пожертвования</td><td>150 000 ₽</td></tr></table>'},
    )
    ContentBlock.objects.create(
        entity=fin_pub,
        position=1,
        block_type="figure",
        data={"file_id": f_img.pk, "align": "wide", "caption": "", "alt": "", "author": ""},
    )

    untagged_monthly = Publication.objects.create(
        title="Октябрь 2023 в Синей птице",
        section_path="/news/",
        status="published",
        active=True,
    )
    untagged_event = Publication.objects.create(
        title="Праздник осени в семейном центре",
        section_path="/news/",
        status="published",
        active=True,
    )

    register_legacy_redirect("/wp-content/uploads/2024/05/large_qr-kod.jpg", target_file_id=f_img.pk, note="WP QR Sber")

    # Run Track 1 pre-launch audit remediation
    call_command("remediate_prelaunch_audit")

    # P0-01: Privacy Policy populated with Zero-PII 152-FZ text and zero macros
    pd_pg.refresh_from_db()
    post_report = _run_preflight(pd_pg)
    assert post_report["passed"] is True
    assert not post_report["errors"]
    r_pd = client.get("/otchety/personal-data/")
    assert r_pd.status_code == 200
    pd_html = r_pd.content.decode("utf-8")
    assert "#LEGAL_NAME#" not in pd_html
    assert "#ADMIN_EMAIL#" not in pd_html
    assert "3123369763" in pd_html
    assert "1153100000547" in pd_html
    assert "Zero-PII" in pd_html
    assert "autism-31@yandex.ru" in pd_html

    # P0-02: Unfilled Leyka donation-service-terms retired & 301-redirected to /otchety/oferta/
    dup_terms_pg.refresh_from_db()
    assert dup_terms_pg.is_published is False
    assert dup_terms_pg.active is False
    assert KnowledgeChunk.objects.filter(entity_id=dup_terms_pg.pk).count() == 0
    for old_offer_url in ("/otchety/usloviya-pozhertvovanij/", "/donation-service-terms/"):
        r_dup = client.get(old_offer_url)
        assert r_dup.status_code == 301
        assert r_dup["Location"] == "/otchety/oferta/"

    # P0-04 & Section 7: Clickable Privacy Policy link, SLA, Zero-PII parent_name masking, and 0 false-positive quarantines
    form = FormDefinition.objects.get(slug="consultation_intake")
    assert form.ai_spam_quarantine_threshold == pytest.approx(0.95)
    r_kons = client.get("/roditelyam/konsultaciya/")
    assert r_kons.status_code == 200
    kons_html = r_kons.content.decode("utf-8")
    assert 'href="/otchety/personal-data/"' in kons_html
    assert "1–2 рабочих дн" in kons_html

    anon_state = build_anonymized_form_state(
        form,
        {
            "parent_name": "Анна Сергеевна Иванова",
            "contact": "+7 910 000-00-00",
            "child_age": "4 года",
            "topic": "Первичная консультация и маршрут помощи",
            "preferred_time": "будни после 14:00",
        },
        field_specs=list(form.fields.all()),
    )
    combined_state = f"{anon_state['lead']} {anon_state['text']}"
    assert "Анна Сергеевна Иванова" not in combined_state
    assert "+7 910 000-00-00" not in combined_state
    assert "4 года" in combined_state
    assert "Первичная консультация" in combined_state

    sim = simulate_form_triage(
        {
            "slug": "consultation_intake",
            "samples": [
                "будни после 14:00",
                "После 14:00",
                "Нужна помощь, с чего начать?",
                "",
                "Предлагаем SEO продвижение казино и базы клиентов http://a.example http://b.example http://c.example http://d.example",
            ],
        }
    )
    rows = sim["simulations"]
    for legit_idx in (0, 1, 2, 3):
        assert rows[legit_idx]["verdict"] == "clean", rows[legit_idx]
        assert rows[legit_idx]["would_deliver_smtp"] is True
    assert rows[4]["verdict"] in ("suspect", "quarantine")

    # P0-05: /help/ uses static WebP QR assets without /wp-content/uploads/ dependency while keeping legacy 301
    r_help = client.get("/help/")
    assert r_help.status_code == 200
    help_html = r_help.content.decode("utf-8")
    assert "bluebird/brand/qr-sber-sbp.webp" in help_html
    assert "bluebird/brand/qr-vtb-sbp.webp" in help_html
    assert "/wp-content/uploads/" not in help_html
    r_old_qr = client.get("/wp-content/uploads/2024/05/large_qr-kod.jpg")
    assert r_old_qr.status_code == 301

    # P1-01: HTML <meta name="robots"> matches staging vs canonical production host
    with override_settings(EDW_PUBLISHER_ALLOW_INDEX=False):
        stage_html = client.get("/", HTTP_HOST="autism31.infolabs.ru", secure=True).content.decode("utf-8")
        assert '<meta name="robots" content="noindex, nofollow">' in stage_html
        prod_html = client.get("/", HTTP_HOST="autism31.ru", secure=True).content.decode("utf-8")
        assert '<meta name="robots" content="index, follow">' in prod_html

    # P1-02: Duplicate cards #40 & #46 redirect to canonical section pages
    assert client.get(pub40.get_detail_url()).status_code == 302
    assert client.get(pub40.get_detail_url())["Location"] == "/proekty/obnimaya-krylyami/"
    assert client.get(pub46.get_detail_url()).status_code == 302
    assert client.get(pub46.get_detail_url())["Location"] == "/otchety/minyust/"

    # P1-03: 2025 Annual Public Report card created with verified figures
    rep2025 = Publication.objects.get(legacy_url="report://annual-2025")
    assert rep2025.terms.filter(path="publication-genre/annual-report").exists()
    r_2025 = client.get(rep2025.get_detail_url())
    assert r_2025.status_code == 200
    rep2025_html = r_2025.content.decode("utf-8")
    assert "12 832 407,51" in rep2025_html
    assert "11 550 268,23" in rep2025_html
    assert "Золотой стандарт" in rep2025_html

    # P1-04: All publications have publication-origin/* and monthly digest gained monthly-report
    assert not Publication.objects.exclude(terms__path__startswith="publication-origin/").exists()
    assert untagged_monthly.terms.filter(path="publication-origin/own").exists()
    assert untagged_monthly.terms.filter(path="publication-genre/monthly-report").exists()
    assert untagged_event.terms.filter(path="publication-origin/own").exists()

    # Sections 5.2, 6.2, 6.4: Hub GEO populated, 500px table wrapped in .table-responsive, empty figure alt filled
    for hub_path in ("/roditelyam/", "/proekty/", "/otchety/", "/news/"):
        hp = Page.objects.get(path=hub_path)
        assert hp.geo_summary
        assert len(hp.key_facts) >= 3
        assert _run_preflight(hp)["geo_score"] == 100

    fin_html = client.get(fin_pub.get_detail_url()).content.decode("utf-8")
    assert "width: 500px" not in fin_html
    assert 'width="500"' not in fin_html
    assert 'class="table-responsive"' in fin_html
    fig_blk = ContentBlock.objects.get(entity_id=fin_pub.pk, block_type="figure")
    assert fig_blk.data["alt"]

    # Contacts key-value table.bb-req-table is never wrapped in .table-responsive (prevents mobile 420px min-width overflow)
    kontakty_pg = Page.objects.get(path="/o-nas/kontakty/")
    ContentBlock.objects.filter(entity=kontakty_pg).delete()
    ContentBlock.objects.create(
        entity=kontakty_pg,
        position=0,
        block_type="rich_text",
        data={"html": '<div class="bb-venue-card"><div class="table-responsive"><table class="bb-req-table"><tr><th>Адрес</th><td>Белгород</td></tr></table></div></div>'},
    )
    call_command("remediate_prelaunch_audit")
    kontakty_html = client.get("/o-nas/kontakty/").content.decode("utf-8")
    assert '<table class="bb-req-table">' in kontakty_html
    assert '<div class="table-responsive"><table class="bb-req-table">' not in kontakty_html


@pytest.mark.django_db
def test_bluebird_branding_and_1200x630_og_covers_for_pages_and_publications(client):
    import io
    from pathlib import Path
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.contrib.sites.models import Site
    from django.utils import timezone
    from filer.models import Image as FilerImage
    from PIL import Image
    from bluebird.models import EntityImage, Publication, SiteSettings

    call_command("setup_autism31_portal", "--skip-network")
    Site.objects.update_or_create(pk=1, defaults={"domain": "autism31.infolabs.ru", "name": "БРОО «Синяя птица»"})

    buf = io.BytesIO()
    Image.new("RGB", (1280, 720), (32, 44, 156)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    wm_img = FilerImage.objects.create(
        original_filename="wm-bb.png",
        file=ContentFile(png_bytes, name="wm-bb.png"),
    )
    fav_file = FilerFile.objects.create(
        original_filename="fav-bb.svg",
        file=ContentFile(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"></svg>', name="fav-bb.svg"),
    )
    ss, _ = SiteSettings.objects.update_or_create(
        pk=1,
        defaults={
            "site_name": "БРОО «Синяя птица»",
            "site_url": "https://autism31.infolabs.ru",
            "favicon": fav_file,
            "og_watermark": wm_img,
            "og_style": "photo_overlay",
            "og_page_cards_enabled": True,
        },
    )
    assert ss.pk == 1

    # 1. Anchor Pages (/, /proekty/, /help/) emit 1200x630 branded JPEG cards and pass ope_media_gate
    for p_path in ("/", "/proekty/", "/help/"):
        pg = Page.objects.get(path=p_path)
        resp = client.get(p_path)
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        pg.refresh_from_db()
        assert pg.og_image_path.startswith(f"/media/og_covers/page_{pg.pk}_")
        assert pg.og_image_path.endswith(".jpg")
        assert f'property="og:image" content="https://autism31.infolabs.ru{pg.og_image_path}"' in html
        assert 'property="og:image:width" content="1200"' in html
        assert 'property="og:image:height" content="630"' in html
        assert 'name="twitter:card" content="summary_large_image"' in html
        assert fav_file.url in html

        disk_card = Path(settings.MEDIA_ROOT) / pg.og_image_path.removeprefix("/media/")
        assert disk_card.is_file()
        with Image.open(disk_card) as im:
            assert im.size == (1200, 630)

        gate_resp = client.get(pg.og_image_path, HTTP_X_OPE_MEDIA_GATE="1")
        assert gate_resp.status_code == 200
        assert gate_resp["X-Accel-Redirect"].startswith("/_internal_media/og_covers/page_")

    # 2. Publication generates 1200x630 photo_overlay JPEG while preserving clean photo in JSON-LD
    cover_img = FilerImage.objects.create(
        original_filename="award-2025.png",
        file=ContentFile(png_bytes, name="award-2025.png"),
    )
    pub = Publication.objects.create(
        title="«Золотой стандарт» публичного годового отчёта",
        lead="Награда конкурса годовых отчётов НКО.",
        section_path="/news/",
        status="published",
        published_at=timezone.now(),
        active=True,
    )
    EntityImage.objects.create(entity=pub, image=cover_img, order=0)

    pub_resp = client.get(pub.get_detail_url())
    assert pub_resp.status_code == 200
    pub_html = pub_resp.content.decode("utf-8")
    pub.refresh_from_db()
    assert pub.og_image_path.startswith(f"/media/og_covers/pub_{pub.pk}_")
    assert pub.og_image_path.endswith(".jpg")
    assert f'property="og:image" content="https://autism31.infolabs.ru{pub.og_image_path}"' in pub_html
    assert cover_img.url in pub_html

    assert client.get(pub.og_image_path, HTTP_X_OPE_MEDIA_GATE="1").status_code == 200
    assert client.get(fav_file.url, HTTP_X_OPE_MEDIA_GATE="1").status_code == 200

    # 3. /admin/sites/site/1/change/ shows shortcut link to SiteSettings
    User = get_user_model()
    admin_user = User.objects.create_superuser("bb_og_admin", "og@autism31.ru", "pass-bb-12345")
    client.force_login(admin_user)
    site_resp = client.get("/admin/sites/site/1/change/")
    assert site_resp.status_code == 200
    assert "/admin/bluebird/sitesettings/" in site_resp.content.decode("utf-8")
















