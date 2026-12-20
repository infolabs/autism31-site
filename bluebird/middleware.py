"""Staging & robots header guard for autism31.infolabs.ru before DNS cutover."""
from __future__ import annotations

from django.conf import settings


class StagingIndexingGuardMiddleware:
    """Emit ``X-Robots-Tag: noindex, nofollow, noarchive`` whenever ``EDW_PUBLISHER_ALLOW_INDEX`` is False."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not getattr(settings, "EDW_PUBLISHER_ALLOW_INDEX", False):
            response.setdefault("X-Robots-Tag", "noindex, nofollow, noarchive")
        return response
