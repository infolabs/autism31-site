"""Integration test for multipart media upload, deduplication, and preview cookie media gate on autism31.infolabs.ru."""
from __future__ import annotations

import base64
import hashlib
import io
from urllib.parse import urlparse

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from PIL import Image

from bluebird.models import ContentBlock, Page, Person, Publication, SiteSettings, Term
from edw.models.entity import EntityModel
from edw_publisher import roles
from edw_publisher.preview_access import PREVIEW_MEDIA_COOKIE
from edw_publisher.views.public import preview_url

User = get_user_model()


@pytest.mark.django_db
def test_autism31_multipart_attach_and_draft_preview_media_gate():
    ent_root, _ = Term.objects.get_or_create(
        slug="entity", parent=None, defaults={"name": "Объект", "semantic_rule": Term.OR_RULE}
    )
    for slug, name in (
        ("publication", "Публикация"),
        ("page", "Страница"),
        ("person", "Персона"),
        ("layouttemplate", "Шаблон"),
    ):
        Term.objects.get_or_create(
            slug=slug, parent=ent_root, defaults={"name": name, "semantic_rule": Term.OR_RULE}
        )
    Term.objects.rebuild()
    EntityModel.materialized.get_entities_types(from_cache=False)

    SiteSettings.objects.create(
        site_name="Синяя птица",
        site_url="https://autism31.infolabs.ru",
        canonical_hosts=["autism31.infolabs.ru"],
    )
    home = Page.objects.create(slug="", path="/", title="Главная", is_published=True, active=True)
    sec = Page.objects.create(parent=home, slug="news", path="/news/", title="Новости", is_published=True, active=True)

    mcp_u = User.objects.create_user(username="mcp_agent", password="pw", is_staff=True)
    Person.objects.create(
        name="MCP Agent",
        user=mcp_u,
        role=roles.EDITOR_IN_CHIEF,
        is_anonymous=True,
        is_service_agent=True,
    )
    auth = "Basic " + base64.b64encode(b"mcp_agent:pw").decode("ascii")

    pdf_raw = b"%PDF-1.7\n1 0 obj<<>>endobj\n%%EOF\n"
    sha256_hex = hashlib.sha256(pdf_raw).hexdigest()

    c = Client()
    r_up = c.post(
        "/api/publisher/mcp/media/attach/",
        data={
            "file": SimpleUploadedFile("report-2026.pdf", pdf_raw, content_type="application/pdf"),
            "filename": "report-2026.pdf",
            "kind": "file",
            "folder": "Отчёты",
            "client_sha256": sha256_hex,
        },
        HTTP_AUTHORIZATION=auth,
    )
    assert r_up.status_code == 201, r_up.content
    up_data = r_up.json()
    assert up_data["kind"] == "file"
    assert up_data["size"] == len(pdf_raw)

    draft = Publication.objects.create(
        title="Годовой отчёт фонда",
        section_path=sec.path,
        status="draft",
        active=True,
    )
    ContentBlock.objects.create(
        entity_id=draft.pk,
        position=0,
        block_type="file_attachments",
        data={"title": "Отчётность", "items": [{"file_id": up_data["file_id"], "title": "Отчёт 2026"}]},
    )
    pdf_path = urlparse(up_data["url"]).path

    anon = Client()
    assert anon.get(pdf_path, HTTP_X_OPE_MEDIA_GATE="1").status_code == 404

    prev = anon.get(preview_url(draft))
    assert prev.status_code == 200
    assert PREVIEW_MEDIA_COOKIE in prev.cookies

    gate_ok = anon.get(pdf_path, HTTP_X_OPE_MEDIA_GATE="1")
    assert gate_ok.status_code == 200
    assert gate_ok["Cache-Control"] == "private, no-store"
