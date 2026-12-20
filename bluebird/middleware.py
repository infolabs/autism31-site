"""Staging robots guard & rolling long-lived accessibility cookie refresh."""
from __future__ import annotations

import re
from urllib.parse import unquote

from django.conf import settings

A11Y_COOKIE_NAME = "bb_a11y"
A11Y_COOKIE_MAX_AGE = 315_360_000  # 10 years (clamped by browsers to their RFC 6265bis max, e.g. 400 days rolling)
A11Y_COOKIE_RE = re.compile(r"^s:(85|100|125|150)\.t:(default|bw|wb|blue)\.c:(0|1)\.o:(0|1)$")


class StagingIndexingGuardMiddleware:
    """Emit ``X-Robots-Tag`` on staging and refresh first-party ``bb_a11y`` cookie lifetime.

    Refreshing ``bb_a11y`` via HTTP ``Set-Cookie`` whenever the client sends a valid
    accessibility preference cookie keeps the rolling max lifetime active across
    Chrome/Firefox and prevents Safari ITP from capping client-side JS cookies to 7 days.
    When the user clicks «Сбросить», the cookie is cleared on the client and never re-set here.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not getattr(settings, "EDW_PUBLISHER_ALLOW_INDEX", False):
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
