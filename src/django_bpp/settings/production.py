import os

from django.core.exceptions import ImproperlyConfigured
from django_minify_html.middleware import MinifyHtmlMiddleware

from django_bpp.minifikacja import MINIFY_ARGS, minifikuj_html

from .altcha_key_guard import altcha_klucz_niebezpieczny_placeholder
from .base import *  # noqa
from .base import (  # noqa
    ALTCHA_HMAC_KEY,
    ALTCHA_HMAC_KEY_UNSET,
    DJANGO_BPP_ENABLE_TEST_CONFIGURATION,
    DJANGO_BPP_HOSTNAMES,
    INSTALLED_APPS,
    MIDDLEWARE,
    REDIS_HOST,
    REDIS_PORT,
    ROLLBAR,
    SECRET_KEY,
    SECRET_KEY_UNSET,
    ZGLOS_CAPTCHA_ENABLED,
    env,
)
from .secret_key_guard import secret_key_niebezpieczny_placeholder, tryb_buildu

# Fail-closed: produkcja NIE wstaje z placeholderem SECRET_KEY (patrz
# secret_key_guard). Odpala się przy imporcie ustawień, więc gate'uje web,
# celery i migrate — nie tylko komendy z system-checkami.
if secret_key_niebezpieczny_placeholder(
    SECRET_KEY,
    unset_sentinel=SECRET_KEY_UNSET,
    build_stage=tryb_buildu(os.environ),
):
    raise ImproperlyConfigured(
        "DJANGO_BPP_SECRET_KEY nie jest ustawiony lub to placeholder — "
        "produkcja nie wystartuje z publicznie znanym kluczem (ryzyko "
        "forgowania sesji i tokenów resetu hasła). Ustaw realny klucz "
        "(auto-gen w bpp-deploy; ręcznie: `openssl rand -hex 50`)."
    )

# Fail-closed: włączona CAPTCHA z publicznie znanym kluczem HMAC nie chroni
# formularza — produkcja w takiej konfiguracji nie wstaje. Przy wyłączonej
# CAPTCHA (domyślnie, także w buildzie obrazu) klucz nie jest używany.
if ZGLOS_CAPTCHA_ENABLED and altcha_klucz_niebezpieczny_placeholder(
    ALTCHA_HMAC_KEY, unset_sentinel=ALTCHA_HMAC_KEY_UNSET
):
    raise ImproperlyConfigured(
        "ZGLOS_CAPTCHA_ENABLED jest włączone, ale ALTCHA_HMAC_KEY nie jest "
        "ustawiony lub to placeholder. Ustaw realny klucz (auto-gen "
        "w bpp-deploy; ręcznie: `openssl rand -hex 32`) albo wyłącz CAPTCHA."
    )

DEBUG = False
DEBUG_TOOLBAR = False
SENDFILE_BACKEND = "django_sendfile.backends.nginx"

COMPRESS_ENABLED = not DEBUG
COMPRESS_OFFLINE = False


class BppMinifyHtmlMiddleware(MinifyHtmlMiddleware):
    # Uzasadnienie argumentów i obsługi JS: django_bpp/minifikacja.py.
    minify_args = MINIFY_ARGS

    def maybe_minify(self, request, response):
        if self.should_minify(request, response):
            tresc = response.content.decode(response.charset)
            response.content = minifikuj_html(tresc, **self.minify_args)
            if "Content-Length" in response:
                response["Content-Length"] = len(response.content)

    def should_minify(self, request, response):
        # HTMX swap-uje fragmenty przez hx-swap="innerHTML"; minify-html jest
        # zaprojektowane do pełnych dokumentów (z <html>/<body>) i na samych
        # fragmentach potrafi rozjechać strukturę DOM (m.in. usuwa puste
        # elementy, restrukturyzuje listy). Skutek: stopka strony lądowała
        # między pagerem a tabelą po htmx-owym refreshu /pbn_export_queue.
        if request.headers.get("HX-Request") == "true":
            return False
        return super().should_minify(request, response)


MIDDLEWARE = [
    "django_bpp.settings.production.BppMinifyHtmlMiddleware",
] + MIDDLEWARE

SESSION_ENGINE = "django.contrib.sessions.backends.cache"

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": [
            f"redis://{REDIS_HOST}:{REDIS_PORT}",  # noqa
        ],
        "OPTIONS": {
            "DB": env("DJANGO_BPP_REDIS_DB_CACHE"),  # noqa
            "CONNECTION_POOL_CLASS": "redis.BlockingConnectionPool",
            #
            "CONNECTION_POOL_CLASS_KWARGS": {
                "max_connections": 50,
                "timeout": 20,
            },
            "MAX_CONNECTIONS": 1000,
            "PICKLE_VERSION": -1,
        },
    },
    "constance_cache": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": [
            f"redis://{REDIS_HOST}:{REDIS_PORT}/8",  # DB 8 for constance
        ],
        "OPTIONS": {
            "CONNECTION_POOL_CLASS": "redis.BlockingConnectionPool",
            "CONNECTION_POOL_CLASS_KWARGS": {
                "max_connections": 50,
                "timeout": 20,
            },
            "MAX_CONNECTIONS": 1000,
            "PICKLE_VERSION": -1,
        },
    },
}

CACHE_MIDDLEWARE_SECONDS = 3600 * 24

DATA_UPLOAD_MAX_MEMORY_SIZE = 2621440 * 3  # 7.5 MB
DATA_UPLOAD_MAX_NUMBER_FIELDS = 50000

CACHEOPS = {
    "bpp.bppmultiseekvisibility": {"ops": ("get", "fetch", "count", "exists")},
    "pbn_api.scientist": {"ops": ("get", "fetch", "count", "exists")},
    "pbn_api.journal": {"ops": ("get", "fetch", "count", "exists")},
    "pbn_api.publisher": {"ops": ("get", "fetch", "count", "exists")},
    "pbn_api.publication": {"ops": ("get", "fetch", "count", "exists")},
    "dbtemplates.template": {"ops": ("fetch", "get", "count", "exists")},
    "bpp.szablondlaopisubibliograficznego": {
        "ops": ("fetch", "get", "count", "exists")
    },
    "siteblog.article": {"ops": ("get", "fetch", "count", "exists")},
    "contenttypes.contenttype": {"ops": ("get", "fetch", "count", "exists")},
    "ewaluacja_common.rodzaj_autora": {"ops": ("fetch", "get", "count", "exists")},
    "bpp.rzeczownik": {"ops": ("fetch", "get", "count", "exists")},
    "django_countdown.SiteCountdown": {"ops": ("fetch", "get", "count", "exists")},
    "bpp.uczelnia": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.jednostka": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.wydawnictwo_ciagle_streszczenie": {"ops": ("get", "fetch", "count", "exists")},
    # `SiteResolutionMiddleware` rozstrzyga domenę → Site przy KAŻDYM
    # requeście (także anonimowym). Celowo nie używa `get_current_site`, bo
    # ono priorytetyzuje SITE_ID (założenie single-site), a BPP jest
    # multi-host — a więc omija też wbudowany SITE_CACHE Django. Cacheops
    # daje ten cache z powrotem, z automatyczną inwalidacją przy zapisie
    # Site (czego ręczny cache.set z TTL by nie zapewnił).
    "sites.site": {"ops": ("get", "fetch", "count", "exists")},
    # Filtr szablonowy `has_group` robi Group.objects.get(name=...) przy
    # każdym wywołaniu — a wywołuje się go w szablonach wielokrotnie.
    "auth.group": {"ops": ("get", "fetch", "count", "exists")},
    # Słowniki: małe, rzadko zmieniane, a odpytywane jako FK praktycznie
    # z każdej publikacji. Cacheops inwaliduje je przy zapisie, więc edycja
    # w adminie jest widoczna natychmiast.
    "bpp.tytul": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.jezyk": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.typ_kbn": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.charakter_formalny": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.funkcja_autora": {"ops": ("get", "fetch", "count", "exists")},
    "bpp.dyscyplina_naukowa": {"ops": ("get", "fetch", "count", "exists")},
    # `bpp.konferencja` CELOWO nie jest tu wymieniona. Wygląda na słownik, ale
    # rośnie razem z danymi z PBN, a `pbn_integrator.utils.conferences` robi
    # bezwarunkowy save() na KAŻDYM rekordzie przy każdym przebiegu integratora
    # (nie „zapisz gdy się zmieniło"). Cache'owanie dałoby tysiące inwalidacji
    # na przebieg — koszt większy niż zysk z czytań.
}

CACHEOPS_DEFAULTS = {"timeout": 60 * 60}

ALLOWED_HOSTS = [
    "127.0.0.1",
    "appserver",
    "appserver:8000",
    *DJANGO_BPP_HOSTNAMES,
]

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Nagłówki bezpieczeństwa transportu (defense-in-depth). nginx wymusza HTTPS
# na wszystkich vhostach — poniższe chronią na wypadek pojedynczego żądania,
# które trafiłoby do Django plaintextem (SSL-strip/MITM). SECURE_SSL_REDIRECT
# rozpoznaje HTTPS poprawnie dzięki SECURE_PROXY_SSL_HEADER powyżej.
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000  # 1 rok
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# preload wymaga ręcznego zgłoszenia domeny do list przeglądarek i jest
# trudno odwracalny — świadomie zostawiony do decyzji wdrożeniowej.
SECURE_HSTS_PRELOAD = False


if (
    ".console." not in EMAIL_BACKEND  # noqa
    and ".dummy." not in EMAIL_BACKEND  # noqa
    and ".locmem." not in EMAIL_BACKEND  # noqa
):
    # Użyj djcelery_email wyłacznie gdy ustawiony jest "prawdziwy" backend;
    # worker wysyła przez backend z EMAIL_URL (FD#672: SMTPUczelniBackend).
    CELERY_EMAIL_BACKEND = EMAIL_BACKEND  # noqa
    EMAIL_BACKEND = "djcelery_email.backends.CeleryEmailBackend"
    INSTALLED_APPS.append("djcelery_email")  # noqa

# django-easy-audit

INSTALLED_APPS.append("easyaudit")  # noqa
MIDDLEWARE.append(  # noqa
    "easyaudit.middleware.easyaudit.EasyAuditMiddleware",
)


ROLLBAR["environment"] = "production"  # noqa

if DJANGO_BPP_ENABLE_TEST_CONFIGURATION:  # noqa
    ROLLBAR["environment"] = "staging"  # noqa

# Sentry/GlitchTip: domyślnie to samo środowisko co Rollbar.
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT") or ROLLBAR["environment"]
