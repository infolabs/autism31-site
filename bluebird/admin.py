"""Admin registrations for БРОО «Синяя птица» (EDW storage + edw-publisher)."""
from django.contrib import admin

from edw_publisher.admin import (
    BaseAIDecisionTraceAdmin,
    BaseAIJobAdmin,
    BaseAIModelArtifactAdmin,
    BaseContentRevisionAdmin,
    BaseDataMartAdmin,
    BaseEditorialEventAdmin,
    BaseEntityParentAdmin,
    BaseExternalPublicationSyncAdmin,
    BaseFormDefinitionAdmin,
    BaseFormSubmissionAdmin,
    BaseKnowledgeChunkAdmin,
    BaseLayoutTemplateAdmin,
    BaseLegacyRedirectAdmin,
    BasePageAdmin,
    BasePersonAdmin,
    BasePollAdmin,
    BasePublicationAdmin,
    BaseSiteSettingsAdmin,
    BaseSyndicationFeedAdmin,
    BaseTelemetryRollupAdmin,
    BaseTermAdmin,
    configure_publisher_admin_dashboard,
)

from .models import (
    AIDecisionTrace,
    AIJob,
    AIModelArtifact,
    ContentRevision,
    DataMart,
    DataMartImage,
    DataMartRelation,
    EditorialEvent,
    Entity,
    ExternalPublicationSync,
    FormDefinition,
    FormSubmission,
    KnowledgeChunk,
    LayoutTemplate,
    LegacyRedirect,
    Page,
    Person,
    Poll,
    Publication,
    SiteSettings,
    SyndicationFeed,
    TelemetryRollup,
    Term,
)

Term._meta.verbose_name = "Термин"
Term._meta.verbose_name_plural = "Тематическая модель"


class DataMartImageInline(admin.TabularInline):
    model = DataMartImage
    extra = 0
    classes = ("collapse",)


class DataMartRelationInline(admin.TabularInline):
    model = DataMartRelation
    autocomplete_fields = ("term",)
    raw_id_fields = ("subjects",)
    extra = 0
    classes = ("collapse",)


@admin.register(Term)
class TermAdmin(BaseTermAdmin):
    pass


@admin.register(DataMart)
class DataMartAdmin(BaseDataMartAdmin):
    inlines = [DataMartImageInline, DataMartRelationInline]


@admin.register(Entity)
class EntityAdmin(BaseEntityParentAdmin):
    base_model = Entity
    child_models = (Publication, Page, Person, LayoutTemplate)


@admin.register(Publication)
class PublicationAdmin(BasePublicationAdmin):
    base_model = Entity


@admin.register(Page)
class PageAdmin(BasePageAdmin):
    base_model = Entity


@admin.register(Person)
class PersonAdmin(BasePersonAdmin):
    base_model = Entity


@admin.register(LayoutTemplate)
class LayoutTemplateAdmin(BaseLayoutTemplateAdmin):
    base_model = Entity


@admin.register(SiteSettings)
class SiteSettingsAdmin(BaseSiteSettingsAdmin):
    pass


@admin.register(SyndicationFeed)
class SyndicationFeedAdmin(BaseSyndicationFeedAdmin):
    pass


@admin.register(EditorialEvent)
class EditorialEventAdmin(BaseEditorialEventAdmin):
    pass


@admin.register(AIJob)
class AIJobAdmin(BaseAIJobAdmin):
    pass


@admin.register(AIDecisionTrace)
class AIDecisionTraceAdmin(BaseAIDecisionTraceAdmin):
    pass


@admin.register(AIModelArtifact)
class AIModelArtifactAdmin(BaseAIModelArtifactAdmin):
    pass


@admin.register(TelemetryRollup)
class TelemetryRollupAdmin(BaseTelemetryRollupAdmin):
    pass


@admin.register(Poll)
class PollAdmin(BasePollAdmin):
    pass


@admin.register(ExternalPublicationSync)
class ExternalPublicationSyncAdmin(BaseExternalPublicationSyncAdmin):
    pass


@admin.register(FormDefinition)
class FormDefinitionAdmin(BaseFormDefinitionAdmin):
    pass


@admin.register(FormSubmission)
class FormSubmissionAdmin(BaseFormSubmissionAdmin):
    pass


@admin.register(ContentRevision)
class ContentRevisionAdmin(BaseContentRevisionAdmin):
    pass


@admin.register(KnowledgeChunk)
class KnowledgeChunkAdmin(BaseKnowledgeChunkAdmin):
    pass


@admin.register(LegacyRedirect)
class LegacyRedirectAdmin(BaseLegacyRedirectAdmin):
    pass


configure_publisher_admin_dashboard(admin.site, app_label="bluebird")
