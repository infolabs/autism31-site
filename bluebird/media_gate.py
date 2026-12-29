"""Read-only X-Accel-Redirect media gate for external HTTPS nginx on autism31-site."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.core.cache import cache
from django.db.models import TextField
from django.db.models.functions import Cast
from django.http import Http404, HttpResponse
from edw_publisher.models import live_q
from edw_publisher.preview_access import is_preview_authorized_media
from filer.models import File as FilerFile

from bluebird.models import (
    ContentBlock,
    DataMartImage,
    EntityFile,
    EntityImage,
    LegacyRedirect,
    Page,
    Person,
    Publication,
    SiteSettings,
)

_ALLOWED_RELPATH_RE = re.compile(
    r"^(?:filer_public|filer_public_thumbnails|avatars|og_covers|logo|uploads)/"
    r"[A-Za-z0-9_,@()+./#-]+\.(?:png|jpe?g|gif|webp|ico|svg|pdf|docx?|xlsx?|pptx?|rtf|odt|zip|mp4|webm|vtt)$",
    re.IGNORECASE,
)


def _extract_original_filer_relpath(relpath: str) -> str:
    if relpath.startswith("filer_public_thumbnails/"):
        stripped = relpath.removeprefix("filer_public_thumbnails/")
        if "__" not in stripped:
            return stripped
        media_root = Path(settings.MEDIA_ROOT)
        parts = stripped.split("__")
        for idx in range(len(parts) - 1, 0, -1):
            candidate = "__".join(parts[:idx])
            try:
                if (media_root / candidate).is_file():
                    return candidate
            except OSError:
                continue
        return stripped.rsplit("__", 1)[0]
    return relpath


def _is_public_live_asset(relpath: str) -> bool:
    cache_key = "ope:mediagate:bb:v4:" + hashlib.sha1(relpath.encode("utf-8")).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        return bool(cached)

    allowed = False
    full_media_url = f"/media/{relpath}"

    if relpath == "favicon.ico" or relpath.startswith("logo/"):
        allowed = True
    elif relpath.startswith("avatars/"):
        m_av = re.match(r"^avatars/person-(\d+)-[0-9a-f]+-\d+\.webp$", relpath, re.IGNORECASE)
        if m_av:
            allowed = Person.objects.filter(
                pk=int(m_av.group(1)),
                active=True,
                is_published=True,
                is_anonymous=False,
                is_service_agent=False,
            ).exists()
    elif relpath.startswith("og_covers/"):
        allowed = (
            Publication.objects.filter(active=True).filter(live_q()).filter(og_image_path=full_media_url).exists()
            or Page.objects.filter(active=True, is_published=True, og_image_path=full_media_url).exists()
        )
    else:
        orig_rel = _extract_original_filer_relpath(relpath)
        file_ids = list(FilerFile.objects.filter(file=orig_rel).values_list("pk", flat=True))
        if file_ids and LegacyRedirect.objects.filter(is_active=True, target_file_id__in=file_ids).exists():
            allowed = True

        if not allowed and file_ids:
            ss = SiteSettings.objects.first()
            if ss is not None:
                ss_fids = {
                    fid
                    for fid in (
                        ss.favicon_id,
                        ss.logo_id,
                        ss.logo_inverse_id,
                        ss.og_watermark_id,
                        ss.og_overlay_id,
                        ss.default_og_image_id,
                    )
                    if fid
                }
                if ss_fids.intersection(file_ids):
                    allowed = True
            if not allowed and Page.objects.filter(active=True, is_published=True, og_image_id__in=file_ids).exists():
                allowed = True

        if not allowed:
            live_pub_ids = list(Publication.objects.filter(active=True).filter(live_q()).values_list("pk", flat=True))
            live_page_ids = list(Page.objects.filter(active=True, is_published=True).values_list("pk", flat=True))
            live_person_ids = list(Person.objects.filter(active=True, is_published=True).values_list("pk", flat=True))
            live_entity_ids = live_pub_ids + live_page_ids + live_person_ids

            if file_ids and live_entity_ids:
                if (
                    EntityImage.objects.filter(entity_id__in=live_entity_ids, image_id__in=file_ids).exists()
                    or EntityFile.objects.filter(entity_id__in=live_entity_ids, file_id__in=file_ids).exists()
                    or (live_person_ids and Person.objects.filter(pk__in=live_person_ids, photo_id__in=file_ids).exists())
                    or DataMartImage.objects.filter(data_mart__active=True, image_id__in=file_ids).exists()
                ):
                    allowed = True

            if not allowed and live_pub_ids:
                from edw.models.related import AdditionalEntityCharacteristicOrMarkModel

                if AdditionalEntityCharacteristicOrMarkModel.objects.filter(
                    entity_id__in=live_pub_ids,
                    term__slug="redirect-url",
                    value=full_media_url,
                ).exists():
                    allowed = True

            if not allowed and live_entity_ids:
                blocks_qs = ContentBlock.objects.filter(entity_id__in=live_entity_ids).annotate(
                    data_text=Cast("data", output_field=TextField())
                )
                if blocks_qs.filter(data_text__contains=orig_rel).exists():
                    allowed = True
                elif file_ids:
                    for fid in file_ids:
                        if (
                            blocks_qs.filter(data__file_id=fid).exists()
                            or blocks_qs.filter(data__image_id=fid).exists()
                            or blocks_qs.filter(data__poster_file_id=fid).exists()
                            or blocks_qs.filter(data_text__contains=f'"file_id": {fid}').exists()
                            or blocks_qs.filter(data_text__contains=f'"file_id":{fid}').exists()
                        ):
                            allowed = True
                            break

    cache.set(cache_key, allowed, 120 if allowed else 30)
    return allowed


def ope_media_gate(request, relpath: str):
    if request.method not in ("GET", "HEAD"):
        return HttpResponse(status=405)
    if request.META.get("HTTP_X_OPE_MEDIA_GATE") != "1":
        raise Http404

    clean_rel = (relpath or "").lstrip("/")
    if (
        not _ALLOWED_RELPATH_RE.fullmatch(clean_rel)
        or any(part.startswith(".") or not part for part in clean_rel.split("/"))
    ):
        raise Http404

    media_root = Path(settings.MEDIA_ROOT).resolve()
    candidate = Path(settings.MEDIA_ROOT) / clean_rel
    if candidate.is_symlink():
        raise Http404
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise Http404 from exc
    if not resolved.is_file() or media_root not in resolved.parents:
        raise Http404

    is_staff = bool(getattr(request, "user", None) and request.user.is_authenticated and request.user.is_staff)
    is_public = _is_public_live_asset(clean_rel)
    if not is_public and not (is_staff or is_preview_authorized_media(request, clean_rel)):
        raise Http404

    resp = HttpResponse(status=200)
    del resp["Content-Type"]
    resp["X-Accel-Redirect"] = "/_internal_media/" + quote(clean_rel, safe="/")
    resp["Cache-Control"] = "public, max-age=604800" if is_public else "private, no-store"
    return resp
