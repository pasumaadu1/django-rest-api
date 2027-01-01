"""
Django REST API Lab — Enterprise Zero-Trust Security + Full Production Stack Settings.
Phase 1: Stateless JWT (simplejwt), RBAC Scopes, Object-Level Permissions
Phase 2: Argon2 Password Hashing, Fernet PII Encryption, Audit Logging
Phase 3: Environment-gated HTTPS/HSTS/CSP/Secure Cookies, SSL DB, Strict SECRET_KEY
"""
import os
from datetime import timedelta
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"
USE_HTTPS = os.environ.get("USE_HTTPS", "False").lower() == "true"

# Phase 3: Production-ல் (DEBUG=False) hardcoded/insecure SECRET_KEY அனுமதிக்கப்படாது!
_env_secret = os.environ.get("DJANGO_SECRET_KEY", "")
if not DEBUG and (not _env_secret or _env_secret.startswith("django-insecure-")):
    raise ImproperlyConfigured(
        "Production-ல் (DJANGO_DEBUG=False) பாதுகாப்பான DJANGO_SECRET_KEY environment variable கட்டாயம்!"
    )
SECRET_KEY = _env_secret or "django-insecure-local-dev-only-never-use-in-prod"

ALLOWED_HOSTS = os.environ.get(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,0.0.0.0,testserver"
).split(",")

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
    # Django REST Framework, Token Auth, JWT & OpenAPI/Swagger UI
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    # நமது API செயலி
    "tasks",
]

MIDDLEWARE = [
    "tasks.middleware.ObservabilityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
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

# ---------------------------------------------------------------------------
# Database அமைப்பு (PostgreSQL + Optional SSL verify-full + Connection Pooling)
# ---------------------------------------------------------------------------
if os.environ.get("POSTGRES_HOST"):
    pg_options = {}
    pg_sslmode = os.environ.get("POSTGRES_SSLMODE", "")
    if pg_sslmode:
        # Production-ல் POSTGRES_SSLMODE=verify-full அமைக்கலாம்
        pg_options["sslmode"] = pg_sslmode

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB", "django_api_db"),
            "USER": os.environ.get("POSTGRES_USER", "django_user"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "django_pass"),
            "HOST": os.environ.get("POSTGRES_HOST", "db"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": pg_options,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {"timeout": 20},
        }
    }

# ---------------------------------------------------------------------------
# Phase 2: Argon2 Password Hashing (முதன்மை) + PBKDF2 (பழைய கடவுச்சொற்கள் ஆதரவு)
# ---------------------------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

# ---------------------------------------------------------------------------
# Cache & Celery அமைப்புகள்
# ---------------------------------------------------------------------------
REDIS_URL = os.environ.get("REDIS_URL", "")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "django-rest-api-lab-cache",
        }
    }

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "False").lower() == "true"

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
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Phase 3: Cookie & Transport Security (Local HTTP பாதிக்கப்படாமல் USE_HTTPS-ஆல் கட்டுப்படுத்தப்படும்)
# ---------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

if USE_HTTPS:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000  # 1 ஆண்டு
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---------------------------------------------------------------------------
# DRF & Phase 1 Stateless JWT (SimpleJWT) அமைப்புகள்
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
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
    "EXCEPTION_HANDLER": "tasks.exceptions.centralized_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ALGORITHM": "HS256",
    "ISSUER": "django-rest-api-zero-trust",
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Django REST API — 100% Zero-Trust Security + Full Production Stack",
    "DESCRIPTION": (
        "Stateless JWT, Object-Level Permissions, RBAC Scopes, Argon2, Fernet PII Encryption, "
        "Audit Logging, Distributed Tracing, Prometheus/Grafana & DevSecOps CI."
    ),
    "VERSION": "3.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Function-based @api_view endpoints-க்கான drf-spectacular W001/W002 குறிப்புகளை அமைதிப்படுத்தல்
SILENCED_SYSTEM_CHECKS = ["drf_spectacular.W001", "drf_spectacular.W002"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "api.observability": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
