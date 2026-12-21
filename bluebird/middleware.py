"""Canonical www->apex 301 router, decommissioned spasibo31.ru 301 router, host-aware robots guard, & a11y cookie refresh."""
from __future__ import annotations

import re
from urllib.parse import unquote

from django.conf import settings
from django.http import HttpResponse, HttpResponsePermanentRedirect

A11Y_COOKIE_NAME = "bb_a11y"
A11Y_COOKIE_MAX_AGE = 315_360_000  # 10 years (clamped by browsers to their RFC 6265bis max, e.g. 400 days rolling)
A11Y_COOKIE_RE = re.compile(r"^s:(85|100|125|150)\.t:(default|bw|wb|blue)\.c:(0|1)\.o:(0|1)$")

SPASIBO31_HOSTS = frozenset({"spasibo31.ru", "www.spasibo31.ru"})
SPASIBO31_PATH_MAP: dict[str, str] = {
    "/888.html": "/proekty/spasibo/viktoriya-korban/",
    "/886.html": "/proekty/spasibo/olga-dimchenko-spasibo/",
    "/881.html": "/proekty/spasibo/galina-vyrodova/",
    "/880.html": "/proekty/spasibo/viktoriya-zaprovskaya/",
    "/879.html": "/proekty/spasibo/galina-romanyuk/",
    "/878.html": "/proekty/spasibo/ekaterina-nemtseva/",
    "/875.html": "/proekty/spasibo/lyudmila-shvedova/",
    "/876.html": "/proekty/spasibo/vladislava-mokhoreva/",
    "/872.html": "/proekty/spasibo/larisa-markova/",
    "/884.html": "/proekty/spasibo/",
    "/": "/proekty/spasibo/",
}


class StagingIndexingGuardMiddleware:
    """Handle ``www.autism31.ru -> autism31.ru`` and ``spasibo31.ru`` 301 redirects, host-aware indexing, and ``bb_a11y`` cookies."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_host = (request.get_host() or "").split(":", 1)[0].strip().lower()
        canonical_host = str(getattr(settings, "CANONICAL_PRODUCTION_HOST", "autism31.ru") or "autism31.ru").strip().lower()

        # 1. Redirect 3rd-level www.<canonical_host> -> 2nd-level <canonical_host> preserving scheme, path, and query
        if canonical_host and raw_host == f"www.{canonical_host}":
            scheme = "https" if request.is_secure() else "http"
            return HttpResponsePermanentRedirect(f"{scheme}://{canonical_host}{request.get_full_path()}")

        # 2. Redirect decommissioned spasibo31.ru / www.spasibo31.ru paths to the «Спасибо за тебя» section
        if raw_host in SPASIBO31_HOSTS:
            req_path = "/" + (request.path or "/").lstrip("/")
            normalized = req_path.rstrip("/") if req_path != "/" and req_path.endswith(".html/") else req_path
            dest_path = SPASIBO31_PATH_MAP.get(normalized) or SPASIBO31_PATH_MAP.get(normalized.rstrip("/")) or "/proekty/spasibo/"
            site_base = str(getattr(settings, "EDW_PUBLISHER", {}).get("SITE_URL", f"https://{canonical_host}")).rstrip("/")
            return HttpResponsePermanentRedirect(f"{site_base}{dest_path}")

        allow_index = bool(
            getattr(settings, "EDW_PUBLISHER_ALLOW_INDEX", False)
            or (canonical_host and raw_host == canonical_host)
        )

        # 3. Allow search/GEO indexing on canonical production host even while staging mirrors remain noindex
        if request.path == "/robots.txt" and allow_index and not getattr(settings, "EDW_PUBLISHER_ALLOW_INDEX", False):
            from edw_publisher.seo import geo, site as seo_site

            txt = geo.robots_txt(request, allow_index=True)
            configured_root = seo_site.site_url(request)
            canonical_root = f"{'https' if request.is_secure() else 'http'}://{canonical_host}"
            if configured_root and configured_root != canonical_root and ".infolabs.ru" in configured_root:
                txt = txt.replace(configured_root, canonical_root)
            return HttpResponse(txt, content_type="text/plain; charset=utf-8")

        response = self.get_response(request)
        if not allow_index:
            response.setdefault("X-Robots-Tag", "noindex, nofollow, noarchive")

        if (
            request.method in ("GET", "HEAD")
            and not request.path.startswith(("/api/", "/edw/api/", "/static/", "/media/"))
            and A11Y_COOKIE_NAME not in response.cookies
        ):
            raw_cookie = unquote(request.COOKIES.get(A11Y_COOKIE_NAME, ""))
            if raw_cookie and A11Y_COOKIE_RE.fullmatch(raw_cookie) and raw_cookie != "s:100.t:default.c:0.o:0":
                content_type = response.get("Content-Type", "")
                if "text/html" in content_type:
                    response.set_cookie(
                        A11Y_COOKIE_NAME,
                        raw_cookie,
                        max_age=A11Y_COOKIE_MAX_AGE,
                        path="/",
                        secure=request.is_secure(),
                        httponly=False,
                        samesite="Lax",
                    )
        return response
