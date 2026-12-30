"""
Django REST API Lab திட்டத்திற்கான மைய அமைப்புகள் (Project Settings).
17 Production API கருத்துகள்:
Rate Limiting (Fixed & Sliding Window), Token Auth, Caching, Pagination, CORS,
Observability, OpenAPI/Swagger UI, GZip Compression, Async Queue & DB Connection Pooling.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-local-dev-key-change-in-production",
)

DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"

ALLOWED_HOSTS = os.environ.get(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,0.0.0.0,testserver"
).split(",")

# அனுமதிக்கப்பட்ட CORS Origin-கள்
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Django REST Framework, Token Auth & OpenAPI/Swagger UI
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    # நமது API செயலி
    "tasks",
]

MIDDLEWARE = [
    # Observability (X-Request-ID, X-Response-Time-Ms, Live Metrics)
    "tasks.middleware.ObservabilityMiddleware",
    # Payload Compression (GZip: பெரிய JSON பதில்களை 80-95% சுருக்கும்)
    "django.middleware.gzip.GZipMiddleware",
    # CORS பாதுகாப்பு Middleware
    "tasks.middleware.SimpleCORSMiddleware",
    "django.middleware.security.SecurityMiddleware",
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
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database Connection Pooling:
# CONN_MAX_AGE=60 -> ஒவ்வொரு request-க்கும் புதிய DB connection திறக்காமல் 60 வினாடிகள் மறுபயன்பாடு செய்யும்
# (Production PostgreSQL-ல் இதோடு PgBouncer அல்லது psycopg_pool பயன்படுத்துவார்கள்)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"timeout": 20},
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "django-rest-api-lab-cache",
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

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Django REST Framework அமைப்புகள்
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "demo_strict": "5/min",
    },
    # OpenAPI 3.0 Schema (Swagger UI & ReDoc)
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Django REST API — Production Concepts Lab",
    "DESCRIPTION": (
        "17 Production API கருத்துகளை (Rate Limiting, Sliding Window, Concurrency, "
        "Idempotency, Caching, Circuit Breaker, GZip Compression, Async Task Queue, "
        "DB Connection Pooling, Webhooks, Observability) நேரடியாகச் சோதிக்கும் API."
    ),
    "VERSION": "2.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "loggers": {
        "api.observability": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
