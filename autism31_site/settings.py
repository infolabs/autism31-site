"""Settings of the БРОО «Синяя птица» (autism31.ru) NGO portal on django-edw 0.2.0 + edw-publisher."""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _secret(name: str, default: str = "") -> str:
    path = os.environ.get(f"{name}_FILE")
    if path and os.path.exists(path):
        return Path(path).read_text(encoding="utf-8").strip()
    val = os.environ.get(name, "")
    if val:
        return val
    ope_file = Path("/run/secrets/autism31") / name.lower()
    if ope_file.is_file():
        return ope_file.read_text(encoding="utf-8").strip()
    local_file = BASE_DIR / "dev" / "secrets" / name.lower()
    if local_file.is_file():
        return local_file.read_text(encoding="utf-8").strip()
    return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


CANONICAL_PRODUCTION_HOST = os.environ.get("CANONICAL_PRODUCTION_HOST", "autism31.ru").strip().lower()

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = _secret("DJANGO_SECRET_KEY", "dev-only-bluebird-not-secret" if DEBUG else "")
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
for _required_host in (
    CANONICAL_PRODUCTION_HOST,
    f"www.{CANONICAL_PRODUCTION_HOST}" if CANONICAL_PRODUCTION_HOST else "",
    "spasibo31.ru",
    "www.spasibo31.ru",
):
    if _required_host and _required_host not in ALLOWED_HOSTS and "*" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_required_host)

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.environ.get("DJANGO_CSRF_TRUSTED", "http://127.0.0.1:8020").split(",")
    if o.strip()
]
if CANONICAL_PRODUCTION_HOST:
    for _origin in (
        f"https://{CANONICAL_PRODUCTION_HOST}",
        f"http://{CANONICAL_PRODUCTION_HOST}",
        f"https://www.{CANONICAL_PRODUCTION_HOST}",
        f"http://www.{CANONICAL_PRODUCTION_HOST}",
    ):
        if _origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(_origin)

USE_X_FORWARDED_HOST = os.environ.get("USE_X_FORWARDED_HOST", "1") == "1"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_COOKIE_NAME = os.environ.get("CSRF_COOKIE_NAME", "bb_csrftoken")
SESSION_COOKIE_NAME = os.environ.get("SESSION_COOKIE_NAME", "bb_sessionid")
if os.environ.get("DJANGO_HTTPS_ONLY", "0") == "1":
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True

EDW_APP_LABEL = "bluebird"
SITE_ID = 1
EDW_PUBLISHER_ALLOW_INDEX = _env_bool("EDW_PUBLISHER_ALLOW_INDEX", False)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.sitemaps",
    "django.contrib.postgres",
    "polymorphic",
    "rest_framework",
    "django_filters",
    "mptt",
    "django_mptt_admin",
    "easy_thumbnails",
    "filer",
    "post_office",
    "classytags",
    "bluebird.apps.BluebirdConfig",
    "edw",
    "edw_publisher",
    "edw_intelligence",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "bluebird.middleware.StagingIndexingGuardMiddleware",
    "edw_publisher.telemetry.TelemetryMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "autism31_site.urls"
WSGI_APPLICATION = "autism31_site.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "bluebird" / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "bluebird.context_processors.ngo_portal_context",
    ]},
}]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("DB_PORT", "5432"),
        "NAME": os.environ.get("DB_NAME", "autism31"),
        "USER": os.environ.get("DB_USER", "autism31"),
        "PASSWORD": _secret("DB_PASSWORD"),
        "CONN_MAX_AGE": 60,
    },
}

if "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "autism31-pytest",
        },
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/2"),
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient", "IGNORE_EXCEPTIONS": True},
            "KEY_PREFIX": "autism31",
        },
    }
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"

LANGUAGE_CODE = "ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = Path(os.environ.get("STATIC_ROOT", BASE_DIR / "staticfiles"))
STATICFILES_DIRS = [BASE_DIR / "bluebird" / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
FILE_UPLOAD_PERMISSIONS = 0o644
DATA_UPLOAD_MAX_MEMORY_SIZE = 28 * 1024 * 1024

FILER_ENABLE_PERMISSIONS = False
THUMBNAIL_HIGH_RESOLUTION = True
THUMBNAIL_PRESERVE_EXTENSIONS = ("png", "gif", "webp")
THUMBNAIL_QUALITY = 85
THUMBNAIL_PROCESSORS = (
    "easy_thumbnails.processors.colorspace",
    "easy_thumbnails.processors.autocrop",
    "filer.thumbnail_processors.scale_and_crop_with_subject_location",
    "easy_thumbnails.processors.filters",
)

EMAIL_HOST = os.environ.get("EMAIL_HOST", "").strip()
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587") or "587")
EMAIL_USE_TLS = _env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = _env_bool("EMAIL_USE_SSL", False)
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = _secret("EMAIL_HOST_PASSWORD")
EMAIL_TIMEOUT = int(os.environ.get("EMAIL_TIMEOUT", "10") or "10")
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_HOST
    else "django.core.mail.backends.console.EmailBackend",
)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "noreply@autism31.ru").strip()
DEFAULT_TO_EMAIL = os.environ.get("DEFAULT_TO_EMAIL", "autism-31@yandex.ru").strip()
SERVER_EMAIL = os.environ.get("SERVER_EMAIL", DEFAULT_FROM_EMAIL).strip()

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.BasicAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_FILTER_BACKENDS": ["edw.rest.filters.backends.EDWFilterBackend"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 12,
}
EDW_REST_PAGINATION = {"entity_default_limit": 12, "entity_max_limit": 100}

EDW_REST = {
    "read_only": True,
    "resource_read_only": {
        "data_mart": False,
        "term": False,
    },
    "resource_permission_classes": {
        "data_mart": ("rest_framework.permissions.DjangoModelPermissionsOrAnonReadOnly",),
        "term": ("rest_framework.permissions.DjangoModelPermissionsOrAnonReadOnly",),
    },
    "write_backend": {
        "data_mart": "bluebird.policy.PublisherEdwWriteBackend",
        "term": "bluebird.policy.PublisherEdwWriteBackend",
    },
    "enable_rebuild_urls": False,
    "entity_queryset_filter": "bluebird.policy.filter_public_entities",
    "attachments_access_mode": "public",
    "allowed_entity_models": ("publication", "person"),
}

EDW_AI = {
    "enabled": True,
    "job_model": "bluebird.AIJob",
    "trace_model": "bluebird.AIDecisionTrace",
    "artifact_model": "bluebird.AIModelArtifact",
    "decision_chain": [c for c in os.environ.get("AI_CHAIN", "laya_http,pull_worker,stub").split(",") if c],
    "laya_url": os.environ.get("LAYA_URL", "http://s1-infolabs-ope:8916"),
    "laya_model": os.environ.get("LAYA_MODEL", "s1-v0.6.0"),
    "jev_enabled": False,
    "tag_roots": ["publication-origin", "publication-genre", "help-direction"],
    "person_tag_roots": ["person-group", "person-competency"],
    "worker_token": _secret("AI_WORKER_TOKEN"),
    "gate_profile": "publisher_full",
}

EDW_PUBLISHER = {
    "PAGE_MODEL": "bluebird.Page",
    "PUBLICATION_MODEL": "bluebird.Publication",
    "PERSON_MODEL": "bluebird.Person",
    "LAYOUT_MODEL": "bluebird.LayoutTemplate",
    "BLOCK_MODEL": "bluebird.ContentBlock",
    "SITE_SETTINGS_MODEL": "bluebird.SiteSettings",
    "FEED_MODEL": "bluebird.SyndicationFeed",
    "AI_JOB_MODEL": "bluebird.AIJob",
    "AI_TRACE_MODEL": "bluebird.AIDecisionTrace",
    "AI_MODEL_ARTIFACT_MODEL": "bluebird.AIModelArtifact",
    "EDITORIAL_EVENT_MODEL": "bluebird.EditorialEvent",
    "TELEMETRY_MODEL": "bluebird.TelemetryRollup",
    "EXTERNAL_SYNC_MODEL": "bluebird.ExternalPublicationSync",
    "POLL_MODEL": "bluebird.Poll",
    "POLL_OPTION_MODEL": "bluebird.PollOption",
    "POLL_VOTE_MODEL": "bluebird.PollVote",
    "FORM_DEFINITION_MODEL": "bluebird.FormDefinition",
    "FORM_FIELD_MODEL": "bluebird.FormField",
    "FORM_SUBMISSION_MODEL": "bluebird.FormSubmission",
    "REVISION_MODEL": "bluebird.ContentRevision",
    "KNOWLEDGE_CHUNK_MODEL": "bluebird.KnowledgeChunk",
    "LEGACY_REDIRECT_MODEL": "bluebird.LegacyRedirect",
    "SITE_NAME": "БРОО «Синяя птица»",
    "SITE_URL": os.environ.get("SITE_URL", "https://autism31.ru"),
    "ADMIN_FAVICON_URL": "/static/bluebird/brand/favicon-bluebird.svg?v=2",
    "ADMIN_LOGO_URL": "/static/bluebird/brand/logo-bluebird-admin.svg",
    "ADMIN_BRAND_BADGE": "Редакция портала",
    "TEMPLATE_DIRS_PREFIX": "layouts",
    "ALLOW_DB_TEMPLATES": _env_bool("ALLOW_DB_TEMPLATES", True),
    "ARTICLE_TYPE": "Article",
    "MCP_PUBLISH_POLICY": os.environ.get("MCP_PUBLISH_POLICY", "draft_only"),
    "OG_IMAGE": {
        "enabled": True,
        "style": "photo_overlay",
        "page_cards_enabled": True,
        "brand_label": "БРОО «Синяя птица»",
        "default_preset": "dark",
        "watermark_static": "bluebird/brand/og-watermark-white.png",
        "default_image": "bluebird/brand/default-card.svg",
    },
    "DESIGN_SYSTEM": {
        "theme_name": "bluebird-ui",
        "tokens": {
            "brand_primary": "#202C9C",
            "brand_eyes": "#9EC0FF",
            "brand_accent": "#DA4117",
            "surface_warm": "#F7F4F2",
            "surface_card": "#FFFFFF",
            "text_primary": "#111111",
            "text_muted": "#525866",
            "border_subtle": "#E5E2DC",
        },
        "allowed_css_classes": [
            "container", "row", "g-4", "col-lg-8", "col-lg-4", "col-md-6",
            "bb-card", "bb-badge", "bb-btn", "bb-btn--primary", "bb-btn--accent",
            "bb-requisites", "table-responsive",
        ],
        "icon_library": "Inline SVG / Semantic badges",
        "notes": (
            "Используйте типизированные блоки feature_cards, file_attachments (для PDF-отчётов), "
            "gallery, metrics_kpi, faq, step_timeline и datamart_embed вместо сырого HTML в rich_text."
        ),
    },
    "FEEDBACK": {
        "recipients": [
            e.strip()
            for e in os.environ.get("FEEDBACK_RECIPIENTS", DEFAULT_TO_EMAIL).split(",")
            if e.strip()
        ]
    },
    "FORMS": {
        "min_fill_seconds": int(os.environ.get("FORMS_MIN_FILL_SECONDS", "3")),
        "pow_required": _env_bool("FORMS_POW_REQUIRED", True),
        "pow_difficulty_bits": int(os.environ.get("FORMS_POW_BITS", "12")),
        "rate_limit_per_hour": int(os.environ.get("FORMS_RATE_LIMIT_PER_HOUR", "15")),
    },
    "KNOWLEDGE": {
        "enabled": _env_bool("KNOWLEDGE_ENABLED", True),
        "mode": os.environ.get("KNOWLEDGE_MODE", "auto"),
        "public_ui": _env_bool("KNOWLEDGE_PUBLIC_UI", True),
        "embedding_backend": os.environ.get("KNOWLEDGE_EMBED_BACKEND", "http"),
        "embedding_preset": os.environ.get("KNOWLEDGE_EMBED_PRESET", "pro"),
        "embedding_url": os.environ.get("KNOWLEDGE_EMBED_URL", "http://127.0.0.1:8915"),
        "embedding_model_name": os.environ.get("KNOWLEDGE_MODEL_NAME", "qwen3-embedding-0.6b-int8"),
        "embedding_dim": int(os.environ.get("KNOWLEDGE_EMBED_DIM", "1024") or "1024"),
    },
}

# Optional YooKassa extension hook (off by default on initial launch; QR + 1-click bank transfer active)
YOOKASSA_ENABLED = _env_bool("YOOKASSA_ENABLED", False)
YOOKASSA_SHOP_ID = os.environ.get("YOOKASSA_SHOP_ID", "").strip()

EDW_INTELLIGENCE = {
    "NODE_SLUG": os.environ.get("INTEL_NODE_SLUG", "autism31"),
    "BUS_ENABLED": _env_bool("INTEL_BUS_ENABLED", bool(_secret("INTEL_MATRIX_ACCESS_TOKEN"))),
    "MATRIX_HOMESERVER_URL": os.environ.get("INTEL_MATRIX_HOMESERVER_URL", "https://mrx.infolabs.ru:18443"),
    "MATRIX_USER_ID": _secret("INTEL_MATRIX_USER_ID"),
    "MATRIX_ACCESS_TOKEN": _secret("INTEL_MATRIX_ACCESS_TOKEN"),
    "MATRIX_ROOM_ID": _secret("INTEL_MATRIX_ROOM_ID"),
    "MATRIX_GOVERNANCE_ROOM_ID": _secret("INTEL_MATRIX_GOVERNANCE_ROOM_ID"),
    "MATRIX_GOVERNOR_MXIDS": _secret("INTEL_MATRIX_GOVERNOR_MXIDS"),
    "MCP_ASSIGNMENT_POLICY": os.environ.get("INTEL_MCP_POLICY", "draft_only"),
}

_INTEL_LOG_HANDLERS = ["console"]
_INTEL_LOG_DIR = Path(os.environ.get("INTEL_LOG_DIR", str(Path(MEDIA_ROOT) / ".logs")))
_INTEL_LOG_FILE: Path | None = None
try:
    _INTEL_LOG_DIR.mkdir(parents=True, exist_ok=True)
    _cand_log = _INTEL_LOG_DIR / "edw_intelligence.log"
    with open(_cand_log, "a", encoding="utf-8"):
        pass
    _INTEL_LOG_FILE = _cand_log
    _INTEL_LOG_HANDLERS.append("intel_file")
except OSError:
    _INTEL_LOG_FILE = None

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "edw_structured": {
            "format": "%(asctime)s %(levelname)s [%(name)s] %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "edw_structured"},
        **(
            {
                "intel_file": {
                    "class": "logging.handlers.RotatingFileHandler",
                    "filename": str(_INTEL_LOG_FILE),
                    "maxBytes": 5 * 1024 * 1024,
                    "backupCount": 5,
                    "encoding": "utf-8",
                    "formatter": "edw_structured",
                }
            }
            if _INTEL_LOG_FILE is not None
            else {}
        ),
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "edw_publisher": {"handlers": _INTEL_LOG_HANDLERS, "level": "INFO", "propagate": False},
        "edw_intelligence": {"handlers": _INTEL_LOG_HANDLERS, "level": "INFO", "propagate": False},
    },
}
