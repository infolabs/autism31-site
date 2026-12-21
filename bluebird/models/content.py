"""autism31.ru content and service models on edw-publisher mixins."""
from django.db import models

from edw.ai.models import BaseAIDecisionTrace, BaseAIJob, BaseAIModelArtifact
from edw_publisher.models import (
    BaseContentBlock,
    BaseContentRevision,
    BaseEditorialEvent,
    BaseExternalPublicationSync,
    BaseFormDefinition,
    BaseFormField,
    BaseFormSubmission,
    BaseKnowledgeChunk,
    BaseLegacyRedirect,
    BasePoll,
    BasePollOption,
    BasePollVote,
    BaseSitePortalSettings,
    BaseSyndicationFeed,
    BaseTelemetryRollup,
    LayoutTemplateMixin,
    PageMixin,
    PersonMixin,
    PublicationMixin,
)

from .core import Entity, EntityManager


class Page(PageMixin, Entity):
    objects = EntityManager()

    class Meta:
        verbose_name = "Страница"
        verbose_name_plural = "Страницы"


class Publication(PublicationMixin, Entity):
    ORDERING_MODES = (
        ("-published_at", "Сначала новые"),
        ("published_at", "Сначала старые"),
        ("title", "По алфавиту"),
    )

    objects = EntityManager()

    class Meta:
        verbose_name = "Публикация"
        verbose_name_plural = "Публикации"

    def validate_terms(self, origin, **kwargs):
        super().validate_terms(origin, **kwargs)
        if not self.pk:
            return
        from edw.models.term import TermModel

        if self.terms.filter(path="publication-genre/program-project").exists():
            extra_tids: list[int] = []
            if not self.terms.filter(path__startswith="help-direction/").exists():
                def_dir = TermModel.objects.filter(path="help-direction/family-resource").first()
                if def_dir is not None:
                    extra_tids.append(def_dir.pk)
            if not self.terms.filter(path__startswith="project-support/").exists():
                def_sup = TermModel.objects.filter(path="project-support/special-project").first()
                if def_sup is not None:
                    extra_tids.append(def_sup.pk)
            if extra_tids:
                self.terms.add(*extra_tids)


class Person(PersonMixin, Entity):
    ORDERING_MODES = (
        ("sort_order", "По порядку"),
        ("name", "По алфавиту"),
        ("-created_at", "Сначала новые"),
    )

    objects = EntityManager()

    class Meta:
        verbose_name = "Персона"
        verbose_name_plural = "Персоналии и специалисты"


class LayoutTemplate(LayoutTemplateMixin, Entity):
    objects = EntityManager()

    class Meta:
        verbose_name = "Шаблон вёрстки"
        verbose_name_plural = "Шаблоны вёрстки"


class ContentBlock(BaseContentBlock):
    class Meta(BaseContentBlock.Meta):
        abstract = False


class SiteSettings(BaseSitePortalSettings):
    class Meta(BaseSitePortalSettings.Meta):
        abstract = False


class SyndicationFeed(BaseSyndicationFeed):
    class Meta(BaseSyndicationFeed.Meta):
        abstract = False


class ExternalPublicationSync(BaseExternalPublicationSync):
    class Meta(BaseExternalPublicationSync.Meta):
        abstract = False


class EditorialEvent(BaseEditorialEvent):
    class Meta(BaseEditorialEvent.Meta):
        abstract = False


class AIJob(BaseAIJob):
    class Meta(BaseAIJob.Meta):
        abstract = False


class AIDecisionTrace(BaseAIDecisionTrace):
    class Meta(BaseAIDecisionTrace.Meta):
        abstract = False


class TelemetryRollup(BaseTelemetryRollup):
    class Meta(BaseTelemetryRollup.Meta):
        abstract = False
        indexes = [models.Index(fields=["bucket", "route"])]


class Poll(BasePoll):
    class Meta(BasePoll.Meta):
        abstract = False


class PollOption(BasePollOption):
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name="options", verbose_name="Опрос")

    class Meta(BasePollOption.Meta):
        abstract = False


class PollVote(BasePollVote):
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name="votes", verbose_name="Опрос")
    option = models.ForeignKey(PollOption, on_delete=models.CASCADE, related_name="votes", verbose_name="Вариант")

    class Meta(BasePollVote.Meta):
        abstract = False
        constraints = [
            models.UniqueConstraint(
                fields=["poll", "option", "voter_token"],
                name="bluebird_poll_vote_unique",
            ),
        ]


class FormDefinition(BaseFormDefinition):
    class Meta(BaseFormDefinition.Meta):
        abstract = False


class FormField(BaseFormField):
    form_definition = models.ForeignKey(
        FormDefinition,
        on_delete=models.CASCADE,
        related_name="fields",
        verbose_name="Форма",
    )

    class Meta(BaseFormField.Meta):
        abstract = False
        constraints = [
            models.UniqueConstraint(
                fields=["form_definition", "name"],
                name="bluebird_form_field_unique_name",
            ),
        ]


class FormSubmission(BaseFormSubmission):
    form_definition = models.ForeignKey(
        FormDefinition,
        on_delete=models.CASCADE,
        related_name="submissions",
        verbose_name="Форма",
    )

    class Meta(BaseFormSubmission.Meta):
        abstract = False
        indexes = [
            models.Index(fields=["form_definition", "status", "-created_at"]),
        ]


class ContentRevision(BaseContentRevision):
    class Meta(BaseContentRevision.Meta):
        abstract = False
        indexes = [
            models.Index(fields=["state", "-revision_number"]),
        ]


class KnowledgeChunk(BaseKnowledgeChunk):
    class Meta(BaseKnowledgeChunk.Meta):
        abstract = False


class AIModelArtifact(BaseAIModelArtifact):
    class Meta(BaseAIModelArtifact.Meta):
        abstract = False


class LegacyRedirect(BaseLegacyRedirect):
    class Meta(BaseLegacyRedirect.Meta):
        abstract = False
