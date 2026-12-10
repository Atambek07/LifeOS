"""Test settings. Uses DATABASE_URL when given (CI: PostgreSQL), otherwise SQLite."""

import os

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-secret-key-not-for-production-use-only-000000"
SIMPLE_JWT["SIGNING_KEY"] = SECRET_KEY

if not os.environ.get("DATABASE_URL"):
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    "user": "10000/min",
    "auth": "10000/min",  # not from env: the dev container sets THROTTLE_AUTH=10/min for the live app
    "ai": "10000/min",
}
REFRESH_COOKIE["secure"] = False
CELERY_TASK_ALWAYS_EAGER = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
LOGGING["root"]["level"] = "WARNING"

TELEGRAM_BOT_TOKEN = ""
BACKUP_DIR = ""
OPENROUTER_API_KEY = ""
AI_ENABLED = True
AI_PROVIDER = "fake"  # deterministic scripted provider, never calls the network
