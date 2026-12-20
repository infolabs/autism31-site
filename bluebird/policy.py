"""Public visibility & controlled MCP write policy for the autism31-site EDW REST contour."""
from __future__ import annotations

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from edw.admin.modern import invalidate_edw_caches
from edw.rest.viewsets import EdwConfigurableViewSetMixin
from edw_publisher import editorial, roles
from edw_publisher.models import live_q


def filter_public_entities(queryset, request=None, view=None):
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_staff", False):
        return queryset
    from .models import LayoutTemplate, Page, Person, Publication

    pub_ids = Publication.objects.filter(live_q()).values("pk")
    page_ids = Page.objects.filter(is_published=True, no_index=False).values("pk")
    person_ids = Person.objects.filter(
        active=True, is_published=True, is_anonymous=False, is_service_agent=False
    ).values("pk")
    return queryset.filter(Q(pk__in=pub_ids) | Q(pk__in=page_ids) | Q(pk__in=person_ids)).exclude(
        pk__in=LayoutTemplate.objects.values("pk")
    )


def _datamart_in_use_references(datamart_pk: int) -> list[str]:
    from .models import ContentBlock, SyndicationFeed

    refs: list[str] = []
    for blk in (
        ContentBlock.objects.filter(block_type="datamart_embed", data__data_mart_id=int(datamart_pk))
        .select_related("entity")[:5]
    ):
        ent = blk.entity.get_real_instance() if blk.entity and hasattr(blk.entity, "get_real_instance") else blk.entity
        refs.append(f"блок витрины в «{ent}» (#{blk.entity_id})")
    for feed in SyndicationFeed.objects.filter(data_mart_id=int(datamart_pk))[:5]:
        refs.append(f"фид синдикации «{feed.title}» ({feed.path})")
    return refs


class PublisherEdwWriteBackend:
    """Controlled write backend for DataMart and Term REST/MCP mutations."""

    def handle_write(self, view, action: str, request, *args, **kwargs):
        method_name = "update" if (action == "partial_update" and kwargs.get("partial")) else action
        if getattr(request, "_edw_write_backend_active", False):
            return getattr(super(EdwConfigurableViewSetMixin, view), method_name)(request, *args, **kwargs)

        user = getattr(request, "user", None)
        resource = getattr(view, "rest_resource_name", "") or ""
        is_chief = bool(user and roles.has_role(user, roles.EDITOR_IN_CHIEF))
        policy = editorial.effective_mcp_publish_policy(user)

        if action in ("destroy", "bulk_destroy") and not is_chief and policy != "allow_publish":
            raise PermissionDenied(
                "Политика MCP «draft_only» запрещает удаление витрин и терминов без роли главного редактора."
            )

        pre_target = None
        if action in ("update", "partial_update", "destroy"):
            try:
                pre_target = view.get_object()
            except Exception:
                pre_target = None

        if action == "destroy" and pre_target is not None:
            if bool(getattr(getattr(pre_target, "system_flags", None), "delete_restriction", False)):
                raise ValidationError({"detail": f"Объект «{pre_target.name}» защищён системным флагом."})
            if hasattr(pre_target, "get_children") and pre_target.get_children().exists():
                raise ValidationError({"detail": f"Объект «{pre_target.name}» содержит дочерние узлы."})

        if resource == "data_mart" and action == "destroy" and pre_target is not None:
            refs = _datamart_in_use_references(pre_target.pk)
            if refs:
                raise ValidationError({"detail": f"Витрина используется на портале ({'; '.join(refs)})."})

        request._edw_write_backend_active = True
        try:
            if resource == "data_mart" and action == "destroy" and pre_target is not None:
                with transaction.atomic():
                    pre_target.terms.clear()
                    pre_target.exclude_terms.clear()
                    if hasattr(pre_target, "relations"):
                        pre_target.relations.all().delete()
                    response = getattr(super(EdwConfigurableViewSetMixin, view), method_name)(request, *args, **kwargs)
            else:
                response = getattr(super(EdwConfigurableViewSetMixin, view), method_name)(request, *args, **kwargs)
        finally:
            request._edw_write_backend_active = False

        if 200 <= getattr(response, "status_code", 0) < 300:
            try:
                invalidate_edw_caches()
            except Exception:
                pass
        return response
