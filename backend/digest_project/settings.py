import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")

APP_NAME = os.environ.get("APP_NAME", "Daily Digest")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "daily-digest-local-dev-key-change-in-production")
DEBUG = os.environ.get("APP_ENV", "development").lower() != "production"

ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]", "testserver"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "digest.apps.DigestConfig",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "digest.middleware.NoCacheFrontendMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "digest_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "digest_project.wsgi.application"
ASGI_APPLICATION = "digest_project.asgi.application"

# SQLite database path
_raw_db_url = os.environ.get("DATABASE_URL", "")
if _raw_db_url.startswith("sqlite:///"):
    _db_rel = _raw_db_url.replace("sqlite:///", "", 1)
    _db_path = Path(_db_rel)
    if not _db_path.is_absolute():
        _db_path = (PROJECT_ROOT / _db_path).resolve()
else:
    _db_path = (PROJECT_ROOT / "data" / "daily_digest.db").resolve()

_db_path.parent.mkdir(parents=True, exist_ok=True)

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(_db_path),
        "OPTIONS": {
            "timeout": 20,
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS for local web V1 & future Android client
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_METHODS = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]

# DRF settings: client-agnostic JSON API without browser session CSRF requirement on /api/*
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "EXCEPTION_HANDLER": "digest.views.safe_api_exception_handler",
}

# Daily Digest Ingestion Settings
FRONTEND_DIR = PROJECT_ROOT / "frontend"
SOURCES_SEED_PATH = Path(os.environ.get("SOURCES_SEED_PATH", str(PROJECT_ROOT / "data" / "sources.json")))
if not SOURCES_SEED_PATH.is_absolute():
    SOURCES_SEED_PATH = (PROJECT_ROOT / SOURCES_SEED_PATH).resolve()

DEFAULT_REFRESH_INTERVAL_MINUTES = int(os.environ.get("DEFAULT_REFRESH_INTERVAL_MINUTES", "60"))
FEED_REQUEST_TIMEOUT_SECONDS = int(os.environ.get("FEED_REQUEST_TIMEOUT_SECONDS", "12"))
FEED_MAX_ITEMS_PER_SOURCE = int(os.environ.get("FEED_MAX_ITEMS_PER_SOURCE", "40"))
FEED_USER_AGENT = os.environ.get("USER_AGENT", "DailyDigest/1.0 (+http://localhost:8000)")
REFRESH_COOLDOWN_SECONDS = int(os.environ.get("REFRESH_COOLDOWN_SECONDS", "15"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}
