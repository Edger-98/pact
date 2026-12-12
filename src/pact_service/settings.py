"""Settings for the PACT service.

Every value that differs between environments comes from an environment
variable, so the same image runs locally, in CI and in production.
"""

from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from pact.build_info import code_commit_from_env

from .env import env_bool, env_int, env_list, env_str

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = env_bool("PACT_DEBUG", default=False)

SECRET_KEY = env_str("PACT_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("PACT_SECRET_KEY must be set when PACT_DEBUG is off.")
    SECRET_KEY = "insecure-dev-only-key"  # noqa: S105

ALLOWED_HOSTS = env_list("PACT_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "rest_framework",
    "pact_service.health",
    "pact_service.ledger",
    "pact_service.policies",
    "pact_service.evaluation",
    "pact_service.access",
    "pact_service.reports",
    "pact_service.validation",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "pact_service.urls"
WSGI_APPLICATION = "pact_service.wsgi.application"
ASGI_APPLICATION = "pact_service.asgi.application"

_db_engine = env_str("PACT_DB_ENGINE", "postgres").lower()
if _db_engine == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env_str("PACT_DB_NAME", "pact"),
            "USER": env_str("PACT_DB_USER", "pact"),
            "PASSWORD": env_str("PACT_DB_PASSWORD", ""),
            "HOST": env_str("PACT_DB_HOST", "localhost"),
            "PORT": env_int("PACT_DB_PORT", 5432),
            "CONN_MAX_AGE": env_int("PACT_DB_CONN_MAX_AGE", 60),
        }
    }
elif _db_engine == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": env_str("PACT_DB_NAME", str(BASE_DIR / "pact.sqlite3")),
        }
    }
else:
    raise ImproperlyConfigured(f"Unsupported PACT_DB_ENGINE {_db_engine!r}.")

_redis_url = env_str("PACT_REDIS_URL")
if _redis_url:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": _redis_url,
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Dotted path to a function that returns the pact.policy.CheckRegistry to use.
PACT_CHECK_REGISTRY = env_str("PACT_CHECK_REGISTRY", "pact.checks.default_registry")

# The git commit of the running code, stamped into the image by CI. Every
# decision records it. When it is missing PACT still runs and records
# "unknown", and the evidence report flags those decisions as a gap.
PACT_CODE_COMMIT = code_commit_from_env()

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en-us"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["pact_service.access.auth.ApiKeyAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["pact_service.access.auth.HasScope"],
    "UNAUTHENTICATED_USER": None,
}

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env_str("PACT_LOG_LEVEL", "INFO")},
}
