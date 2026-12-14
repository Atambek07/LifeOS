"""Base settings shared by every environment (SDD §11.3)."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    environ.Env.read_env(_env_file)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-only-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "unfold",  # admin theme; must precede django.contrib.admin
    "unfold.contrib.filters",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    # LifeOS
    "common",
    "apps.accounts",
    "apps.tasks",
    "apps.schedule",
    "apps.habits",
    "apps.goals",
    "apps.journal",
    "apps.time_tracking",
    "apps.analytics",
    "apps.reviews",
    "apps.wellness",
    "apps.notifications",
    "apps.prayers",
    "apps.life",
    "apps.ai_assistant",
    "apps.dashboard",
]

MIDDLEWARE = [
    "common.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],  # admin/index.html: the admin dashboard
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database (SDD §4.1) -------------------------------------------------------
DATABASES = {"default": env.db("DATABASE_URL", default="postgres://lifeos:lifeos@localhost:5432/lifeos")}
if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    # Bare-venv convenience only; Docker/CI/production use PostgreSQL.
    _name = str(DATABASES["default"]["NAME"])
    if _name != ":memory:" and not Path(_name).is_absolute():
        DATABASES["default"]["NAME"] = str(BASE_DIR / _name)
DATABASES["default"]["ATOMIC_REQUESTS"] = False
# 0: under ASGI persistent connections leak one per worker thread and exhaust Postgres slots.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=0)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Cache / Redis ----------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# --- Auth --------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
REGISTRATION_OPEN = env.bool("REGISTRATION_OPEN", default=True)
# OAuth Web client id from Google Cloud; empty turns "Sign in with Google" off.
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", default="")

# --- I18N / time (SDD §2, ADR-003, ADR-014) ----------------------------------------
LANGUAGE_CODE = "ru"
LANGUAGES = [("ru", "Русский"), ("en", "English"), ("ky", "Кыргызча")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = env("MEDIA_ROOT", default=str(BASE_DIR / "media"))

# --- DRF (SDD §7.1) ---------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "user": env("THROTTLE_USER", default="300/min"),
        "auth": env("THROTTLE_AUTH", default="10/min"),
        "ai": env("THROTTLE_AI", default="20/min"),
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "LifeOS API",
    "DESCRIPTION": "Personal Life Management System — REST API v1",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "TaskStatusEnum": "apps.tasks.models.TaskStatus",
        "EventStatusEnum": "apps.schedule.models.EventStatus",
        "HabitLogStatusEnum": "apps.habits.models.LogStatus",
        "TrackingTypeEnum": "apps.habits.models.TrackingType",
        "GoalStatusEnum": "apps.goals.models.GoalStatus",
        "MilestoneStatusEnum": "apps.goals.models.MilestoneStatus",
        "TimeEntryStatusEnum": "apps.time_tracking.models.EntryStatus",
        "ReviewStatusEnum": "apps.reviews.models.ReviewStatus",
        "AIActionStatusEnum": "apps.ai_assistant.models.ActionStatus",
        "AIMessageStatusEnum": "apps.ai_assistant.models.MessageStatus",
        "ReminderStatusEnum": "apps.notifications.models.ReminderStatus",
    },
}

# --- Admin (Unfold theme) ------------------------------------------------------------
UNFOLD = {
    "SITE_TITLE": "LifeOS Admin",
    "SITE_HEADER": "LifeOS",
    "SITE_SYMBOL": "spa",
    "DASHBOARD_CALLBACK": "apps.dashboard.admin_dashboard.dashboard_callback",
    "SIDEBAR": {"show_search": True, "show_all_applications": True},
}

# --- JWT (ADR-004) ----------------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=10)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=14)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}
REFRESH_COOKIE = {
    "name": "lifeos_refresh",
    "path": "/api/v1/auth/",
    "secure": env.bool("REFRESH_COOKIE_SECURE", default=True),
    "samesite": "Lax",
}

# --- CORS / CSRF ------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "accept-language",
    "authorization",
    "content-type",
    "idempotency-key",
    "x-csrftoken",
    "x-request-id",
]
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
CSRF_COOKIE_HTTPONLY = False  # frontend reads it for double-submit on cookie endpoints
CSRF_COOKIE_SAMESITE = "Lax"

# --- Security headers -------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
ADMIN_URL = env("DJANGO_ADMIN_URL", default="admin/")
# Built React app (frontend/dist) served by Django itself: single-container hosting such as Render.
FRONTEND_DIST = env("FRONTEND_DIST", default="")

# --- Celery -----------------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL or "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = None
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TIMEZONE = "UTC"
# AI calls run on their own queue so a slow provider never delays reminders (SDD §9.2).
CELERY_TASK_ROUTES = {"apps.ai_assistant.tasks.ai_generate_response": {"queue": "ai"}}
CELERY_BEAT_SCHEDULE = {
    "purge-idempotency-records": {
        "task": "common.tasks.purge_idempotency_records",
        "schedule": 3600.0,
    },
    "dispatch-due-reminders": {
        "task": "apps.notifications.tasks.dispatch_due_reminders",
        "schedule": 60.0,
    },
    "overload-check-all": {
        "task": "apps.wellness.tasks.overload_check_all",
        "schedule": 6 * 3600.0,
    },
    "remind-weekly-review": {
        "task": "apps.reviews.tasks.remind_weekly_review",
        "schedule": 3600.0,
    },
    "expire-ai-actions": {
        "task": "apps.ai_assistant.tasks.expire_actions",
        "schedule": 3600.0,
    },
    "extend-prayers": {
        "task": "apps.prayers.tasks.extend_prayers",
        "schedule": 6 * 3600.0,
    },
    "plan-exam-preparation": {
        "task": "apps.life.tasks.plan_preparation_all",
        "schedule": 6 * 3600.0,
    },
    "health-check": {
        "task": "apps.notifications.tasks.health_check",
        "schedule": 30 * 60.0,
    },
    "telegram-daily-digests": {
        "task": "apps.notifications.tasks.send_daily_digests",
        "schedule": 60.0,
    },
    "purge-old-notifications": {
        "task": "apps.notifications.tasks.purge_old_notifications",
        "schedule": 24 * 3600.0,
    },
}

# --- Telegram (reminders to the user's chat; empty token = off) ------------------------
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
# Folder with daily pg_dump files whose age the watchdog checks; empty = no backup check.
BACKUP_DIR = env("BACKUP_DIR", default="/backups")

# --- AI assistant (SDD §9) ----------------------------------------------------------
# Disabled unless a provider is configured; the rest of LifeOS never depends on it (NFR-013).
AI_ENABLED = env.bool("AI_ENABLED", default=False)
# fake | anthropic | openrouter | ollama
AI_PROVIDER = env("AI_PROVIDER", default="anthropic")
# Empty means "the default model of the chosen provider" (see providers/defaults.py).
AI_MODEL = env("AI_MODEL", default="")
AI_EFFORT = env("AI_EFFORT", default="medium")
AI_TIMEOUT_S = env.float("AI_TIMEOUT_S", default=60.0)
AI_MAX_TOOL_ITERATIONS = env.int("AI_MAX_TOOL_ITERATIONS", default=5)
AI_MONTHLY_TOKEN_LIMIT = env.int("AI_MONTHLY_TOKEN_LIMIT", default=2_000_000)
# The Anthropic SDK reads ANTHROPIC_API_KEY itself; nothing is stored in settings.
# OpenRouter and Ollama go through the OpenAI-compatible provider below.
OPENROUTER_API_KEY = env("OPENROUTER_API_KEY", default="")
OPENROUTER_BASE_URL = env("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")
# Speech-to-text for Telegram voice notes (OpenRouter /audio/transcriptions).
STT_MODEL = env("STT_MODEL", default="openai/whisper-1")
# Inside Docker the host's Ollama is not on localhost: compose maps host.docker.internal.
OLLAMA_BASE_URL = env("OLLAMA_BASE_URL", default="http://host.docker.internal:11434/v1")
# Without a Celery worker (bare-metal dev) the assistant can answer inside the request.
AI_RUN_INLINE = env.bool("AI_RUN_INLINE", default=False)

# --- Logging (SDD §6.4) -----------------------------------------------------------
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "common.logging.RequestIdFilter"},
        "redact": {"()": "common.logging.RedactFilter"},
    },
    "formatters": {"json": {"()": "common.logging.JsonFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["request_id", "redact"],
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}
