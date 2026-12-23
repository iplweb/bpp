"""
Minimal Django settings for lightweight auth server.

Only loads apps required for session-based authentication.
Imports shared settings from base.py to ensure consistency with the main app
(same SECRET_KEY, database, session backend).

This auth server is designed to:
- Start quickly (seconds, not minutes)
- Validate Django sessions for nginx auth_request
- Share sessions with the main BPP application
"""

from pathlib import Path

# Import shared configuration from base settings
# These imports define Django settings - they ARE used by Django's settings machinery
# even though they appear "unused" to static analysis tools
from django_bpp.settings.production import (  # noqa: F401
    # Allowed hosts (dziedzicz z production zamiast otwierać "*")
    ALLOWED_HOSTS,
    # User model
    AUTH_USER_MODEL,
    # Polityka django-axes — ta sama ochrona brute-force co w głównej apce
    AXES_CLIENT_IP_CALLABLE,
    AXES_COOLOFF_TIME,
    AXES_FAILURE_LIMIT,
    AXES_LOCKOUT_PARAMETERS,
    AXES_RESET_ON_SUCCESS,
    # Liczba zaufanych proxy przed aplikacją — z niej client_ip wyznacza
    # adres klienta dla axes (ta sama wartość co w głównej aplikacji)
    BPP_TRUSTED_PROXY_COUNT,
    # CSRF trusted origins for login form
    CSRF_TRUSTED_ORIGINS,
    DATABASES,
    DEFAULT_AUTO_FIELD,
    # Redis settings
    REDIS_URL,
    # Rollbar configuration
    ROLLBAR,
    # Critical shared settings (Django reads these from module namespace)
    SECRET_KEY,
    # Sentry / GlitchTip (bpp.sentry_config, wołane z BppConfig.ready)
    SENTRY_DSN,
    SENTRY_ENVIRONMENT,
    SENTRY_SEND_DEFAULT_PII,
    SENTRY_TRACES_SAMPLE_RATE,
    SESSION_COOKIE_HTTPONLY,
    SESSION_COOKIE_SECURE,
    SESSION_EXPIRE_AT_BROWSER_CLOSE,
    # Session settings
    SESSION_SERIALIZER,
    TIME_ZONE,
    # Timezone
    USE_TZ,
    # env function for reading environment variables
    env,
)

DEBUG = False

# Minimal apps - only what's needed for auth
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "axes",  # Brute-force lockout także na tym (osobnym) formularzu logowania
    "bpp",  # Required for AUTH_USER_MODEL = "bpp.BppUser"
    # Wymagane przez "bpp": Django przy inicjalizacji silnika szablonów
    # ŁADUJE ZACHŁANNIE wszystkie moduły bpp/templatetags/*.py (niezależnie
    # od tego, czy renderowany szablon ich używa). bpp/templatetags/
    # bpp_formdefaults.py importuje na top-levelu formdefaults.models, więc
    # bez "formdefaults" w INSTALLED_APPS samo wyrenderowanie formularza
    # logowania authservera wywala się na RuntimeError ("Model class ...
    # doesn't declare an explicit app_label"). Patrz traceback przy
    # /__external_auth/login/ → 500.
    "formdefaults",
    # Czy konto ma 2FA. Drugi krok obsługuje główna aplikacja (wspólna sesja).
    "dwuskladnikowe",
]

# Minimal middleware (includes CSRF for login form)
MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # AxesMiddleware ostatnie — renderuje odpowiedź "konto zablokowane".
    "axes.middleware.AxesMiddleware",
]

# Ten serwer nie definiuje własnych AUTHENTICATION_BACKENDS (dotąd leciał gołym
# ModelBackendem przez Django default). Axes wymaga AxesStandaloneBackend jako
# PIERWSZEGO, żeby zawetować zablokowaną parę (login, IP) zanim ModelBackend
# sprawdzi hasło. Tabela AccessAttempt jest współdzielona z główną apką (ta sama
# baza), więc lockout obowiązuje spójnie na obu powierzchniach logowania.
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# Brak django.contrib.admin w tym serwisie — wyłączamy integrację z adminem axes.
AXES_ENABLE_ADMIN = False

# AXES_LOCKOUT_TEMPLATE świadomie NIE jest dziedziczone z base: szablon
# "axes_lockout.html" rozszerza base.html, który wymaga context processorów BPP
# (uczelnia, konfiguracja, menu), a ten serwis ma tylko dwa minimalne. Lockout
# zwraca tu domyślny, tekstowy komunikat axes — akceptowalne, bo formularz jest
# techniczny (nginx auth_request), nie jest to powierzchnia dla użytkownika.

ROOT_URLCONF = "django_bpp.urls_auth_server"

# Minimal template configuration for login form
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            Path(__file__).resolve().parent.parent / "templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ],
        },
    },
]

# Use cache-based sessions (same as production.py)
# This uses Redis cache for session storage
SESSION_ENGINE = "django.contrib.sessions.backends.cache"

# Cache configuration for sessions
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "DB": env("DJANGO_BPP_REDIS_DB_CACHE"),
            "CONNECTION_POOL_CLASS": "redis.BlockingConnectionPool",
            "CONNECTION_POOL_CLASS_KWARGS": {
                "max_connections": 10,
                "timeout": 10,
            },
        },
    },
}

# Login URLs for the SSO login form (nginx auth_request -> error_page 401)
LOGIN_URL = "/__external_auth/login/"
LOGIN_REDIRECT_URL = "/"

# Panel statystyk odwiedzin (django_bpp.umami_panel). Hasło konta „admin” w Umami
# zna w BPP tylko ten serwis.
UMAMI_PANEL_URL = env("DJANGO_BPP_UMAMI_PANEL_URL", default="http://umami:3000/umami")
UMAMI_ADMIN_PASSWORD = env("UMAMI_ADMIN_PASSWORD", default="")

# Logging - minimal but useful for debugging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}
