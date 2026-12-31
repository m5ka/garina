"""
Django settings for the Oderian dictionary (garina).

Everything that differs between development and production is read from
environment variables; see README.md for the full list.
"""

import os
import secrets
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = env_bool("GARINA_DEBUG", False)

SECRET_KEY = os.environ.get("GARINA_SECRET_KEY")
if not SECRET_KEY and os.environ.get("GARINA_SECRET_KEY_FILE"):
    # Containers: generate a key once and keep it in the data volume.
    key_file = Path(os.environ["GARINA_SECRET_KEY_FILE"])
    if not key_file.exists():
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text(secrets.token_urlsafe(64))
        key_file.chmod(0o600)
    SECRET_KEY = key_file.read_text().strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"
    else:
        raise ImproperlyConfigured("Set GARINA_SECRET_KEY (or GARINA_DEBUG=1 for local development).")

ALLOWED_HOSTS = env_list("GARINA_ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")
if not DEBUG:
    # Container healthchecks call the app directly on these addresses.
    ALLOWED_HOSTS += ["127.0.0.1", "localhost"]
# Where the Vue app runs in development; Django redirects "/" there.
# Two-factor sign-in for editors. On unless explicitly turned off: the local development
# setup (docker-compose.dev.yml, .env) sets GARINA_REQUIRE_2FA=0 so a password is enough there;
# the production compose file pins it on.
GARINA_REQUIRE_2FA = env_bool("GARINA_REQUIRE_2FA", True)

# Wiktionary: words named in etymologies link to their Wiktionary pages once a page is known to
# exist. Pages are checked (in batches) when entries are saved and by `manage.py check_wiktionary`.
# Requests identify themselves with a generic client name; GARINA_WIKTIONARY_CONTACT (an address
# or URL) is added to it if set, as Wikimedia's user-agent policy asks of regular clients.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
GARINA_WIKTIONARY_ONLINE = env_bool("GARINA_WIKTIONARY_ONLINE", True) and not TESTING
GARINA_WIKTIONARY_CONTACT = os.environ.get("GARINA_WIKTIONARY_CONTACT", "").strip()

# The Django admin (/admin) and the API docs (/api/docs) are for development. In production the
# admin is only served with GARINA_ENABLE_ADMIN=1 (then keep it behind an address allowlist),
# and the docs never are.
GARINA_ENABLE_ADMIN = DEBUG or env_bool("GARINA_ENABLE_ADMIN", False)
GARINA_API_DOCS = DEBUG

GARINA_FRONTEND_URL = os.environ.get("GARINA_FRONTEND_URL", "http://localhost:5173" if DEBUG else "")
CSRF_TRUSTED_ORIGINS = env_list(
    "GARINA_CSRF_TRUSTED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173" if DEBUG else ""
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "django_otp.plugins.otp_email",
    "accounts",
    "dictionary",
    "wiki",
    "library",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serves the Django admin's static files (collected at image build time).
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Adds request.user.is_verified(): True only once a second factor was checked.
    "django_otp.middleware.OTPMiddleware",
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
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("GARINA_DB_PATH", BASE_DIR / "db.sqlite3"),
        "OPTIONS": {
            # WAL lets readers continue while an editor saves; IMMEDIATE avoids lock upgrade errors.
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = os.environ.get("GARINA_STATIC_ROOT", BASE_DIR / "staticfiles")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# No request the app makes is anywhere near this (Caddy also refuses bodies over 1 MB, except
# uploads of pictures, PDFs and recordings, which are files and not counted here).
DATA_UPLOAD_MAX_MEMORY_SIZE = 512 * 1024

# Pictures for meanings: uploaded, re-encoded, kept beside the database (in the data volume).
GARINA_PICTURES_DIR = Path(os.environ.get("GARINA_PICTURES_DIR") or Path(DATABASES["default"]["NAME"]).parent / "pictures")
# PDFs of works (backend/library/files.py), likewise.
GARINA_DOCUMENTS_DIR = Path(os.environ.get("GARINA_DOCUMENTS_DIR") or Path(DATABASES["default"]["NAME"]).parent / "documents")
# Spoken words and sentences (backend/dictionary/recordings.py), likewise.
GARINA_RECORDINGS_DIR = Path(os.environ.get("GARINA_RECORDINGS_DIR") or Path(DATABASES["default"]["NAME"]).parent / "recordings")

# --- Sessions & cookies ---------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# Three days without use; each use starts them again (accounts.security.keep_signed_in).
SESSION_COOKIE_AGE = 60 * 60 * 24 * 3
CSRF_COOKIE_SAMESITE = "Lax"
# The SPA reads the CSRF cookie and echoes it in the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("GARINA_HSTS_SECONDS", 60 * 60 * 24 * 30))
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

# Set when running behind a reverse proxy (Caddy, nginx) that sets these headers.
if env_bool("GARINA_BEHIND_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    GARINA_TRUST_X_FORWARDED_FOR = True

# --- Logging ------------------------------------------------------------
# Everything goes to the console (Coolify shows container logs). Without this, errors in
# production are not recorded anywhere.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        # requests for other host names (scanners): not worth a log line each
        "django.security.DisallowedHost": {"handlers": [], "propagate": False},
        "dictionary": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "accounts": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

# --- Two-factor -----------------------------------------------------------
OTP_TOTP_ISSUER = "Oderian dictionary"
OTP_TOTP_THROTTLE_FACTOR = 1  # exponential back-off after wrong codes

# --- Email: only for sign-in codes, for accounts set up with `--email` -------
# Any SMTP server with STARTTLS, e.g. Amazon SES (email-smtp.<region>.amazonaws.com).
GARINA_EMAIL_HOST = os.environ.get("GARINA_EMAIL_HOST", "").strip()
GARINA_EMAIL_FROM = os.environ.get("GARINA_EMAIL_FROM", "").strip()
if GARINA_EMAIL_HOST:
    if not GARINA_EMAIL_FROM:
        raise ImproperlyConfigured("Set GARINA_EMAIL_FROM (the sender address) along with GARINA_EMAIL_HOST.")
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": GARINA_EMAIL_HOST,
                "port": int(os.environ.get("GARINA_EMAIL_PORT") or 587),
                "username": os.environ.get("GARINA_EMAIL_USER", ""),
                "password": os.environ.get("GARINA_EMAIL_PASSWORD", ""),
                "use_tls": True,
                "timeout": 10,  # well under gunicorn's 30 s: sign-in waits for the email to be sent
            },
        }
    }
elif DEBUG or TESTING:
    # Development: emails are printed in the server's console.
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
else:
    MAILERS = {}  # email codes are unavailable: a valid choice, so no warning about it
    SILENCED_SYSTEM_CHECKS = ["mail.W001"]

OTP_EMAIL_SENDER = GARINA_EMAIL_FROM or "garina@localhost"
OTP_EMAIL_SUBJECT = "Your sign-in code for the Oderian dictionary"  # no code here: lock screens show subjects
OTP_EMAIL_BODY_TEMPLATE = """Your sign-in code is {{ token }}

It works once, for five minutes. Enter it only on the dictionary's own site.

If you weren't signing in, someone else knows your password: change it.
"""
OTP_EMAIL_TOKEN_VALIDITY = 5 * 60
OTP_EMAIL_COOLDOWN_DURATION = 60  # seconds between emails to one account
OTP_EMAIL_THROTTLE_FACTOR = 1

# --- Caching (used for login throttling) ----------------------------------
CACHES = {
    "default": {
        # File-based so that throttling counts are shared between worker processes.
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": os.environ.get("GARINA_CACHE_DIR", BASE_DIR / ".cache"),
        # The default (300) culls entries at random once full, which would let a flood of
        # made-up usernames wipe the throttle counters.
        "OPTIONS": {"MAX_ENTRIES": 100_000, "CULL_FREQUENCY": 10},
    }
}
