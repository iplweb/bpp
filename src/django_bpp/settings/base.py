import logging
import os
import pkgutil
import random
import re
import string
import sys
from datetime import timedelta
from email.utils import getaddresses
from textwrap import dedent

import environ
from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured

from bpp.auth.microsoft_conf import normalize_microsoft_tenant_id
from bpp.util import slugify_function
from django_bpp.channels_prefix import get_channels_prefix
from django_bpp.compat import zalataj_zaleznosci
from django_bpp.csp import DOMYSLNE_PREFIKSY_ADMINA, DOMYSLNE_PREFIKSY_BEZ_OSTREJ
from django_bpp.motywy_z_konfiguracji import wczytaj_motywy
from django_bpp.poczta_env import poczta_uczelni_z_env
from django_bpp.redis_url import redis_url
from django_bpp.rollbar_filters import zbuduj_exception_level_filters
from django_bpp.version import VERSION

# MUSI pójść przed apps.populate() — patrz django_bpp.compat.
zalataj_zaleznosci()

logger = logging.getLogger(__name__)

SCRIPT_PATH = os.path.abspath(os.path.dirname(__file__))

SITE_ROOT = os.path.abspath(os.path.join(SCRIPT_PATH, "..", ".."))

SECRET_KEY_UNSET = "Please set the DJANGO_BPP_SECRET_KEY variable."
ALTCHA_HMAC_KEY_UNSET = "Please set the ALTCHA_HMAC_KEY variable."


# Ponieważ konieczna jest konfiguracja django-ldap-auth i potrzebne będą kolejne zmienne
# środowiskowe, ponieważ z Pipenv przeszedłem na poetry, ponieważ tych konfiguracji i
# serwerów (testowych, produkcyjnych) robi się coraz więcej -- z tych okazji zaczynam
# migrację konfiguracji na django-environ. Na ten moment przez django-environ pobiorę
# konfigurację LDAPa, docelowo przez django-environ powinna iść cała konfiguracja
# serwisu + docelowo będzie pewnie można zrezygnować z wielu plików konfiguracyjnych
# (local, test, production).


def int_or_none(v):
    try:
        return int(v)
    except ValueError:
        return None


env = environ.Env(
    # casting, default value
    #
    # LDAP
    #
    AUTH_LDAP_SERVER_URI=(str, None),
    # AUTH_LDAP_BIND_DN=(str, None),
    # AUTH_LDAP_BIND_PASSWORD=(str, None),
    # AUTH_LDAP_USER_SEARCH=(str, None),
    AUTH_LDAP_GROUP_SEARCH=(str, "ou=django,ou=groups,dc=auth,dc=local"),
    AUTH_LDAP_USER_SEARCH_QUERY=(str, "userPrincipalName=%(user)s@auth.local"),
    #
    # Microsoft Auth
    #
    MICROSOFT_AUTH_CLIENT_ID=(str, None),
    MICROSOFT_AUTH_CLIENT_SECRET=(str, None),
    MICROSOFT_AUTH_TENANT_ID=(str, None),
    MICROSOFT_AUTH_EXTRA_SCOPES=(str, ""),
    MICROSOFT_AUTH_LINK_BY_EMAIL=(bool, False),
    MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING=(bool, False),
    MICROSOFT_AUTH_UPN_JAKO_EMAIL=(bool, False),
    #
    # Email
    #
    EMAIL_URL=(str, "smtp://127.0.0.1:25"),
    DEFAULT_FROM_EMAIL=(str, "webmaster@localhost"),
    SERVER_EMAIL=(str, "root@localhost"),
    #
    # Administratorzy
    #
    # Placeholder only: set ADMINS in .env. The default is public (e.g. as
    # adminEmail in /cerif-oai/?verb=Identify), so it must not be a real address.
    ADMINS=(str, "Administrator BPP <ustaw-email-admina@example.invalid>"),
    #
    #
    # Theme
    #
    DJANGO_BPP_THEME_NAME=(str, "app-green"),
    #
    # Konfiguracja hosta Redisa
    #
    DJANGO_BPP_REDIS_HOST=(str, "localhost"),
    DJANGO_BPP_REDIS_PORT=(int, 6379),
    # Hasło Redisa (``requirepass``); puste = bez uwierzytelniania
    DJANGO_BPP_REDIS_PASSWORD=(str, ""),
    #
    # Konfiguracja baz Redisa (numerki)
    #
    DJANGO_BPP_REDIS_DB_BROKER=(int, 1),  # Celery broker
    DJANGO_BPP_REDIS_DB_CELERY=(int, 2),
    DJANGO_BPP_REDIS_DB_SESSION=(int, 4),
    DJANGO_BPP_REDIS_DB_CACHE=(int, 5),
    DJANGO_BPP_REDIS_DB_LOCKS=(int, 6),
    DJANGO_BPP_REDIS_DB_CACHEOPS=(int, 7),
    #
    # Konfiguracja Django
    #
    DJANGO_BPP_HOSTNAME=(str, "localhost"),
    # Multi-hosted: comma-separated lista nazw hostów (np. "u1.example,u2.example").
    # Pusta wartość = używaj DJANGO_BPP_HOSTNAME (single-host, backward compat).
    DJANGO_BPP_HOSTNAMES=(str, ""),
    DJANGO_BPP_DB_NAME=(str, "bpp"),
    DJANGO_BPP_DB_USER=(str, "bpp"),
    DJANGO_BPP_DB_PASSWORD=(str, "password"),
    DJANGO_BPP_DB_HOST=(str, "localhost"),
    DJANGO_BPP_DB_PORT=(int, 5432),
    DJANGO_BPP_CONN_MAX_AGE=(int_or_none, 0),
    DJANGO_BPP_DB_DISABLE_SSL=(bool, False),
    # Pula połączeń psycopg (3) w procesie (Django ≥ 5.1). Włączać tylko
    # w appserverze — patrz komentarz przy DATABASES.
    DJANGO_BPP_DB_POOL=(bool, False),
    DJANGO_BPP_DB_POOL_MIN_SIZE=(int, 2),
    DJANGO_BPP_DB_POOL_MAX_SIZE=(int, 10),
    DJANGO_BPP_DB_POOL_TIMEOUT=(float, 10.0),
    DJANGO_BPP_DB_POOL_MAX_LIFETIME=(float, 3600.0),
    # Nagłówek Retry-After (s) odpowiedzi 503 przy wyczerpanej puli.
    DJANGO_BPP_DB_POOL_RETRY_AFTER=(int, 30),
    DJANGO_BPP_TEST_TEMPLATE=(str, ""),
    DJANGO_BPP_SECRET_KEY=(str, SECRET_KEY_UNSET),
    ALTCHA_HMAC_KEY=(str, ALTCHA_HMAC_KEY_UNSET),
    ZGLOS_CAPTCHA_ENABLED=(bool, False),
    ZGLOS_LIMIT_NA_GODZINE=(int, 5),
    ZGLOS_LIMIT_NA_GODZINE_ZALOGOWANI=(int, 10),
    ZGLOS_MAX_LACZNY_ROZMIAR_MB=(int, 50),
    ZGLOS_LIMIT_PLIKOW_MB_NA_GODZINE=(int, 250),
    ZGLOS_TMP_MAX_MB=(int, 2048),
    # Eksport publikacji autora (BibTeX/RIS) zlecany przez anonimów:
    # limit startów na IP na godzinę i limit zadań w kolejce (0 = brak).
    DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_IP_NA_GODZINE=(int, 10),
    DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_W_KOLEJCE=(int, 20),
    # Raporty z weryfikacją (captcha) dla niezalogowanych: jak długo ważne
    # jest jedno przejście weryfikacji (minuty) i na ile pobrań raportu.
    DJANGO_BPP_NOWE_RAPORTY_CAPTCHA_WAZNOSC_MIN=(int, 30),
    DJANGO_BPP_NOWE_RAPORTY_CAPTCHA_LIMIT_POBRAN=(int, 30),
    #
    # Widget wsparcia Freshdesk (Freshworks) — patrz
    # docs/administrator/widget-wsparcia-freshdesk.md
    #
    DJANGO_BPP_FRESHDESK_WIDGET_ID=(str, "205000000433"),
    DJANGO_BPP_FRESHDESK_WIDGET_ID_ANON=(str, ""),
    DJANGO_BPP_FRESHDESK_WIDGET_JWT_SECRET=(str, ""),
    #
    # Content-Security-Policy — patrz docs/administrator/zaawansowane.md
    #
    DJANGO_BPP_CSP_ENABLED=(bool, True),
    DJANGO_BPP_CSP_REPORT_ONLY=(bool, True),
    DJANGO_BPP_CSP_POLICY=(str, ""),
    DJANGO_BPP_CSP_REPORT_URI=(str, ""),
    DJANGO_BPP_CSP_OSTRA_RAPORTUJ=(bool, True),
    DJANGO_BPP_CSP_RAPORT_PROCENT=(float, 5.0),
    DJANGO_BPP_CSP_RAPORT_PROCENT_ADMIN=(float, 25.0),
    DJANGO_BPP_CSP_OSTRA_POMIJAJ_PREFIKSY=(list, list(DOMYSLNE_PREFIKSY_BEZ_OSTREJ)),
    DJANGO_BPP_CSP_PREFIKSY_ADMINA=(list, list(DOMYSLNE_PREFIKSY_ADMINA)),
    DJANGO_BPP_MEDIA_ROOT=(str, os.path.join(os.getenv("HOME", "C:/"), "bpp-media")),
    #
    # Konfiguracja wymuszania zmiany haseł
    #
    DJANGO_BPP_USE_PASSWORD_HISTORY=(bool, True),
    DJANGO_BPP_PASSWORD_HISTORY_COUNT=(int, 12),
    DJANGO_BPP_PASSWORD_MIN_LENGTH=(int, 15),
    DJANGO_BPP_PASSWORD_CHECK_PWNED=(bool, True),
    DJANGO_BPP_PASSWORD_CONTEXT_WORDS=(list, []),
    DJANGO_BPP_PASSWORD_MIN_ZXCVBN_SCORE=(int, 3),
    #
    # Konfiguracja wygaszania sesji
    #
    DJANGO_BPP_SESSION_SECURITY_WARN_AFTER=(int, 540),
    DJANGO_BPP_SESSION_SECURITY_EXPIRE_AFTER=(int, 600),
    #
    # Konfiguracja BPP
    #
    DJANGO_BPP_UZYWAJ_PUNKTACJI_WEWNETRZNEJ=(bool, True),
    DJANGO_BPP_ENABLE_NEW_REPORTS=(int, 1),
    DJANGO_BPP_PUNKTUJ_MONOGRAFIE=(bool, True),
    #
    # Konfiguracja usług Google
    #
    DJANGO_BPP_GOOGLE_ANALYTICS_PROPERTY_ID=(str, ""),
    DJANGO_BPP_GOOGLE_VERIFICATION_CODE=(str, "1111111111111111"),
    #
    # Licznik odsłon Umami (bpp.context_processors.umami). Identyfikator strony
    # wpisuje bpp-deploy; pusty = nic nie jest liczone.
    #
    DJANGO_BPP_UMAMI_ENABLED=(bool, True),
    DJANGO_BPP_UMAMI_WEBSITE_ID=(str, ""),
    DJANGO_BPP_UMAMI_SCRIPT_URL=(str, "/_licznik/s.js"),
    #
    # Konfiguracja widoczności opcji "Oświadczenie KEN"
    #
    DJANGO_BPP_POKAZUJ_OSWIADCZENIE_KEN=(bool, False),
    #
    # Statyczne pliki (CSS, JS, obrazki)
    #
    STATIC_ROOT=(str, os.path.abspath(os.path.join(SCRIPT_PATH, "..", "staticroot"))),
    #
    # Wyświetlanie nazwy wydziału przez jednostki
    #
    DJANGO_BPP_SKROT_WYDZIALU_W_NAZWIE_JEDNOSTKI=(bool, True),
    #
    # Ile dni trzymać wyniki działań Celery - domyślnie tydzień
    #
    CELERY_RESULT_EXPIRES_DAYS=(int, 7),
    #
    # Maksymalna ilość eksportowanych wierszy z Admina
    #
    DJANGO_BPP_MAX_ALLOWED_EXPORT_ITEMS=(int, 1500),
    #
    # Serwer testowy -- ustaw to na True
    #
    DJANGO_BPP_ENABLE_TEST_CONFIGURATION=(bool, False),
    #
    # Rollbar access settings
    #
    ROLLBAR_ACCESS_TOKEN=(str, None),
    # Publiczny token klienta (post_client_item) do frontendowego Rollbara.
    ROLLBAR_CLIENT_ACCESS_TOKEN=(str, ""),
    # Wycisza w Rollbarze smtplib.SMTPAuthenticationError (i tylko ją).
    # Ustawiane PER INSTALACJA, domyślnie WYŁĄCZONE — szczegóły i uzasadnienie
    # zakresu w django_bpp.rollbar_filters. Włączać wyłącznie tam, gdzie
    # administratorzy poczty klienta mają znaną, zgłoszoną awarię po swojej
    # stronie, której nie naprawimy kodem.
    DJANGO_BPP_ROLLBAR_IGNORE_SMTP_AUTH_ERRORS=(bool, False),
    #
    # Sentry / GlitchTip (protokół Sentry) — patrz bpp.sentry_config.
    # Pusty DSN = Sentry wyłączony (zachowanie jak przed jego dodaniem).
    #
    SENTRY_DSN=(str, ""),
    # DSN dla błędów z PRZEGLĄDARKI — publiczny (widać go w HTML), dlatego
    # osobny i nigdy nie brany z SENTRY_DSN. Pusty = nic się nie ładuje.
    SENTRY_CLIENT_DSN=(str, ""),
    # Pusty = to samo środowisko, które dostaje Rollbar
    # (development / production / staging).
    SENTRY_ENVIRONMENT=(str, ""),
    # 0 = bez śledzenia wydajności (serwer GlitchTip jest mały).
    SENTRY_TRACES_SAMPLE_RATE=(float, 0.0),
    SENTRY_SEND_DEFAULT_PII=(bool, False),
    #
    # Liczba reverse-proxy przed Django dopisujących X-Forwarded-For
    # (bpp-deploy: sam nginx = 1). Patrz django_bpp/client_ip.py.
    DJANGO_BPP_TRUSTED_PROXY_COUNT=(int, 1),
    #
    # Liczniki w filtrac
    #
    DYNAMIC_FILTER_COUNTS_ENABLE=(bool, True),
)


ENVFILE_PATHS = []

#
# Jeżeli NIE działąmy z site-packages, to prawdopodobnie działamy ze źródeł; w tej sytuacji skorzystaj z
# pliku .env w głównym katalogu repozytorium:
#
if "site-packages" not in __file__:
    ENVFILE_SOURCEDIR = os.path.abspath(os.path.join(SITE_ROOT, "..", ".env"))
    ENVFILE_PATHS.append(ENVFILE_SOURCEDIR)

#
# Kolejny plik w kolejności to plik w katalogu $HOME/.env oraz $HOME/.env.local:
#
ENVFILE_HOMEDIR = os.path.abspath(os.path.join(os.path.expanduser("~"), ".env"))
ENVFILE_PATHS.append(ENVFILE_HOMEDIR)
ENVFILE_PATHS.append(ENVFILE_HOMEDIR + ".local")

# Jeżeli zmienna jest zdefiniowana w więcej, niż jednym pliku to zmienna będzie nadpisana
# w kolejności plików:

if not os.environ.get("DJANGO_BPP_SKIP_DOTENV"):
    for fn in ENVFILE_PATHS:
        if os.path.exists(fn) and os.path.isfile(fn):
            environ.Env.read_env(fn, overwrite=True)

#
# Czy proces jest interaktywny?
#

PROCESS_INTERACTIVE = sys.stdin.isatty()

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

TIME_ZONE = "Europe/Warsaw"
LANGUAGE_CODE = "pl"
# FD 669: angielska wersja części publicznej. Nazwy języków w ich własnym
# brzmieniu (tak pokazuje je przełącznik). Język wybiera się ciasteczkiem —
# patrz ``django_bpp.jezyk``.
LANGUAGES = (("pl", "Polski"), ("en", "English"))

LOCALE_PATHS = [
    os.path.join(BASE_DIR, "locale"),
]

# SITE_ID służy jako fallback dla SiteResolutionMiddleware gdy hostname
# nie pasuje do żadnego obiektu Site. W multi-hosted ustawia się na ID
# domyślnego Site. static-sitemaps również wymaga tej wartości.
SITE_ID = env("DJANGO_BPP_SITE_ID", default=1, cast=int)
USE_I18N = True
USE_TZ = True

# URL usługi html2docx (sidecar HTTP) używanej jako fallback konwersji DOCX,
# gdy pandoc zawiedzie (np. core dump na VMWare ESX). None => fallback
# wyłączony, degradacja miękka (DocxConversionError). Patrz
# nowe_raporty.docx_export._convert_using_html2docx_service.
HTML2DOCX_URL = env("DJANGO_BPP_HTML2DOCX_URL", default=None)

# URL usługi GROBID (sidecar HTTP, np. ``http://grobid:8070``) — odczyt
# metadanych publikacji z plików PDF: dostawca „Plik PDF” w importerze
# publikacji i uzupełnianie danych w formularzu zgłoszeń. None => funkcja
# wyłączona (nie ma jej w UI). Patrz ``import_common.grobid``.
GROBID_URL = env("DJANGO_BPP_GROBID_URL", default=None)
GROBID_TIMEOUT = env.int("DJANGO_BPP_GROBID_TIMEOUT", default=60)

# EPO Open Patent Services (OPS) — import patentów po numerze publikacji
# w importerze publikacji. Klucz i sekret aplikacji z darmowego konta
# „OPS free” na https://developers.epo.org/. Bez obu wartości dostawca
# „EPO (patenty)” jest niewidoczny. Patrz importer_publikacji.providers.epo.
EPO_OPS_KEY = env("DJANGO_BPP_EPO_OPS_KEY", default=None)
EPO_OPS_SECRET = env("DJANGO_BPP_EPO_OPS_SECRET", default=None)
EPO_OPS_TIMEOUT = env.int("DJANGO_BPP_EPO_OPS_TIMEOUT", default=30)

# Pliki licencji pokazywane na publicznej stronie /licencje/. W obrazach
# Dockera leżą w /app (obok /app/src), w checkoucie deweloperskim w korzeniu
# repozytorium — w obu przypadkach dwa poziomy nad BASE_DIR (src/django_bpp).
# Brak pliku nie jest błędem: strona pokaże wtedy krótką informację.
_KORZEN_REPO = os.path.abspath(os.path.join(BASE_DIR, "..", ".."))
BPP_LICENSE_PATH = env(
    "DJANGO_BPP_LICENSE_PATH", default=os.path.join(_KORZEN_REPO, "LICENSE")
)
BPP_THIRD_PARTY_LICENSES_PATH = env(
    "DJANGO_BPP_THIRD_PARTY_LICENSES_PATH",
    default=os.path.join(_KORZEN_REPO, "THIRD_PARTY_LICENSES.txt"),
)

STATIC_URL = "/static/"

ADMIN_MEDIA_PREFIX = "/static/admin/"
STATICFILES_DIRS = (
    # Put strings here, like "/home/html/static" or "C:/www/django/static".
    # Always use forward slashes, even on Windows.
    # Don't forget to use absolute paths, not relative paths.
)

# List of finder classes that know how to find static files in
# various locations.
STATICFILES_FINDERS = (
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "bpp.finders.YarnFinder",
    "compressor.finders.CompressorFinder",
    #    'django.contrib.staticfiles.finders.DefaultStorageFinder',
)

# Storage backends (Django 5.x). `staticfiles` → tolerancyjny
# ManifestStaticFilesStorage (issue #269): content-hash cache-busting całego
# long-taila statyków; szczegóły i powód tolerancji w django_bpp/storage.py.
# `default` (media) zostaje na domyślnym Django FileSystemStorage.
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django_bpp.storage.TolerantManifestStaticFilesStorage",
    },
}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            os.path.join(BASE_DIR, "templates"),
        ],
        "OPTIONS": {
            "loaders": [
                "admin_tools.template_loaders.Loader",
                "dbtemplates.loader.Loader",
                # Taka kolejnosc "laoders", i nie cache'ujemy tych dwóch powyżej, bo:
                # - dbtemplates ma swoje cacheowanie i uzywa wbudowanego backendu
                # - wbudowany backend domyslnie to 'locmem'
                # - jezeli uruchomie denorm_queue i serwer, to nie ma wymiany danych miedzy
                #   nimi obydwoma.
                # - pliki moga sie cache'owac, zarowno na testach jak i na produkcji,
                # - ... gdyz na testach jest DummyCacheBackend, a produkcja uzywa redis.
                # - rozchodzi sie o to, ze denorm_queue i reszta procesow musi miec podobna
                #   zawartosc cache-backendu,
                # - ... ktorej nie zapewni LocMem, bo on jest tylko na jeden proces.
                (
                    "django.template.loaders.cached.Loader",
                    [
                        "django.template.loaders.filesystem.Loader",
                        "django.template.loaders.app_directories.Loader",
                    ],
                ),
            ],
            "context_processors": [
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.debug",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.request",
                "django.template.context_processors.static",
                "django.contrib.messages.context_processors.messages",
                "django_bpp.context_processors.conditional_password_status",
                "bpp.context_processors.uczelnia.uczelnia",
                "ewaluacja_common.context_processors.okres_ewaluacji",
                "bpp.context_processors.config.bpp_configuration",
                "bpp.context_processors.constance_config.constance_config",
                "bpp.context_processors.global_nav.user",
                "bpp.context_processors.google_analytics.google_analytics",
                "bpp.context_processors.umami.umami",
                "bpp.context_processors.rollbar.rollbar_client",
                "bpp.context_processors.sentry.sentry_client",
                "bpp.context_processors.pbn_token_aktualny.pbn_token_aktualny",
                "bpp.context_processors.microsoft_auth.microsoft_auth_status",
                "bpp.context_processors.orcid.orcid_auth_status",
                "bpp.context_processors.oidc.oidc_auth_status",
                "bpp.context_processors.external_auth.external_auth_status",
                "bpp.context_processors.testing.testing",
                "bpp.context_processors.freshdesk.freshdesk_widget",
                "cookielaw.context_processors.cookielaw",
                # Zapamiętany na żądaniu wariant
                # ``django_countdown.context_processors.countdown_context``.
                "bpp.context_processors.countdown.countdown_context",
                "nowe_raporty.menu.raporty_menu",
                "django_bpp.jezyk.kontekst_jezyka",
                "ai_search.context_processors.ai_search_flags",
            ],
        },
    },
]

MIDDLEWARE = [
    # First (outermost): fixes Content-Length of X-Accel-Redirect responses
    # from django-sendfile as the very last step; under ASGI a mismatch makes
    # uvicorn raise "Response content shorter than Content-Length".
    "django_bpp.middleware.OffloadedFileContentLengthMiddleware",
    # Pamięć na czas żądania (``bpp.util.pamiec_zadania.zapamietaj``) — na
    # zewnątrz reszty, żeby obejmowała middleware, widok i render szablonu.
    "bpp.util.pamiec_zadania.PamiecZadaniaMiddleware",
    # Język z ciasteczka (nie z Accept-Language); admin zawsze po polsku.
    "django_bpp.jezyk.JezykInterfejsuMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Zaraz po SecurityMiddleware: nagłówek CSP trafia też do odpowiedzi
    # zwracanych wcześnie przez kolejne middleware (przekierowania, blokady).
    "django_bpp.csp.ContentSecurityPolicyMiddleware",
    "bpp.middleware.MaliciousRequestBlockingMiddleware",  # Block malicious requests (pagination, PHP, .git, etc.) early
    "django.contrib.sessions.middleware.SessionMiddleware",
    # Zaraz po sesji (tam chowa stronę), na zewnątrz reszty: ma widzieć komplet
    # odpowiedzi, też przekierowania na logowanie.
    "django_bpp.pobieranie.PobieranieMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Zaraz po auth: konto zablokowane w trakcie sesji zostaje wylogowane,
    # zanim cokolwiek dalej zobaczy request.user.
    "django_bpp.middleware.WylogujNieaktywnychMiddleware",
    # Right after auth (needs request.user), outside every middleware that may
    # redirect to a login page: anonymous HTMX requests get HX-Redirect to the
    # login page instead of a login form swapped into a fragment.
    "django_bpp.middleware.HtmxLoginRedirectMiddleware",
    # Konto, które musi mieć 2FA, a jeszcze go nie ustawiło — tylko strony
    # ustawień. Przed wszystkim, co pokazuje dane.
    "dwuskladnikowe.middleware.Wymog2FAMiddleware",
    "bpp.middleware.SiteResolutionMiddleware",  # After auth - resolves Site/Uczelnia from hostname
    "bpp.middleware.UzytkownikHistoriiMiddleware",  # After auth - author of history entries
    "bpp.middleware.UzytkownikMonitoringuMiddleware",  # Po auth: kto w GlitchTipie
    "bpp.middleware.PodgladJakoGoscMiddleware",  # After auth - konfigurator wyglądu
    # After auth: okres ewaluacji z adresu URL (/ewaluacja_metryki/2026-2030/...)
    "ewaluacja_common.url_okres.OkresWUrlMiddleware",
    # After auth - needs request.user. BPP-owa podklasa: przepuszcza /health/
    # (healthcheck kontenera) mimo blokady przerwy technicznej.
    "django_bpp.middleware.CountdownBlockingMiddleware",
    # After auth middleware to have request.user. BPP-owa podklasa: dopóki
    # kreator niedokończony, kto nie ma dostępu do kroku → logowanie admina.
    "bpp_setup_wizard.middleware.BppFirstRunWizardMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_bpp.middleware.ConditionalPasswordChangeMiddleware",
    "dj_pagination.middleware.PaginationMiddleware",
    "session_security.middleware.SessionSecurityMiddleware",
    "bpp.middleware.NotificationsMiddleware",
    # 'rollbar.contrib.django.middleware.RollbarNotifierMiddleware',
    "bpp.middleware.CustomRollbarNotifierMiddleware",
    "oauth_mcp.middleware.ApiReadOnlyForBearerMiddleware",
    # Trashed record -> 410 Gone page. Below Rollbar so its process_exception
    # runs first (an expected signal, not an error to report).
    "bpp.middleware.RekordUsunietyMiddleware",
    # Wyczerpana pula połączeń z bazą -> 503 z Retry-After. Też pod Rollbarem:
    # przeciążenie (np. zalew scrapera) to nie błąd do zgłaszania.
    "django_bpp.pula_polaczen.PrzeciazonaPulaPolaczenMiddleware",
    # AxesMiddleware MUSI być ostatnie — przechwytuje AxesBackendPermissionDenied
    # z backendu logowania i renderuje odpowiedź "konto zablokowane".
    "axes.middleware.AxesMiddleware",
]

# Kreator pierwszego uruchomienia przepuszcza tylko `/admin/`. Strony admina
# dociągają jednak treść z endpointów spoza tego prefiksu (widgety HTMX
# dashboardu, menu admin_tools, grappelli, ping session_security) — bez tych
# wyjątków dostawały 302 na krok kreatora i wstawiały jego stronę w kafelki
# dashboardu (#873). Podobnie requesty, które przeglądarka wysyła sama
# (ikony) — nie są „wyjściem z kreatora" (FD#499). Domyślne prefiksy silnika
# (`/static/`, `/media/`, `/admin/`…) dokłada sam.
FIRST_RUN_WIZARD_SKIP_PREFIXES = (
    "/admin-dashboard/",
    "/admin_tools/",
    "/grappelli/",
    "/session_security/",
    "/favicon.ico",
    "/apple-touch-icon",
    # Healthcheck musi odpowiadać 200 także na niedokonfigurowanej instalacji.
    "/health/",
    # Endpointy dev-only django-dev-helpers (/__autologin__/, /__dev_reload__/)
    # — autologin jest z definicji anonimowy, nie może trafić na logowanie.
    "/__",
    # Drugi krok logowania: użytkownik jest tu jeszcze anonimowy, więc kreator
    # odesłałby go z powrotem na logowanie.
    "/accounts/login/2fa/",
    # Wymuszone ustawianie 2FA — inaczej dwa middleware odsyłałyby do siebie.
    "/bpp/profil/2fa/",
    # Licencje oprogramowania — publiczne także przed konfiguracją.
    "/licencje/",
)

INTERNAL_IPS = ("127.0.0.1",)

ROOT_URLCONF = "django_bpp.urls"

# Python dotted path to the WSGI application used by Django's runserver.
WSGI_APPLICATION = "django_bpp.wsgi.application"


def _elem_in_sys_argv(possible):
    argv = " ".join(sys.argv)
    for elem in possible:
        if elem in argv:
            return True


TESTING = os.environ.get("DJANGO_BPP_TESTING", "") or _elem_in_sys_argv(
    [
        "jenkins",
        "py.test",
        "pytest",
        "helpers/pycharm/_jb_pytest_runner.py",
        "manage.py test",
    ]
)
MIGRATING = _elem_in_sys_argv(["makemigrations", "migrate"])

if TESTING:
    CELERY_ALWAYS_EAGER = True
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_EAGER_PROPAGATES_EXCEPTIONS = True

INSTALLED_APPS = [
    # "django_werkzeug",
    # bpp_setup_wizard BEFORE first_run_wizard so BPP-side templates
    # (first_run_wizard/admin_user.html in bpp_setup_wizard.templates)
    # override the vendor-neutral defaults shipped by the package.
    "bpp_setup_wizard",  # BPP-specific step + BPP-styled templates
    "first_run_wizard",  # Pluggable first-run wizard engine (PyPI)
    "daphne",
    "tinymce",
    "django_polish_inflection",
    "formtools",
    "denorm.apps.DenormAppConfig",
    "reversion",
    "reversion_compare",
    "historia_zmian",  # źródło zmiany rewizji (FD#587)
    "djangoql",
    "cacheops",
    "constance",
    "constance.backends.database",
    "channels",
    "dynamic_admin_columns",
    "django.contrib.humanize",
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sessions",
    "django.contrib.sites",
    "django_countdown",  # System odliczania do zamknięcia serwisu
    "django.contrib.sitemaps",
    "django.contrib.postgres",
    "long_running",
    "import_pracownikow",
    "import_list_if",
    "password_policies",
    "axes",  # Ochrona przed brute-force logowaniem (lockout po nieudanych próbach)
    "celery",
    "django_celery_results",
    "flexible_reports",
    "cookielaw",
    "taggit",
    "columns",
    "zglos_publikacje.apps.ZglosPublikacjeConfig",
    # FD 697: osiągnięcia artystyczne (przed adminem — rejestracja reversion).
    "osiagniecia_artystyczne.apps.OsiagnieciaArtystyczneConfig",
    "formdefaults.apps.FormdefaultsConfig",
    "raport_slotow",
    "ranking_autorow",
    # Musi być PRZED django-autocomplete-light do momentu
    # dal 3.3.0-release, musi być naprawiony o ten błąd:
    # https://github.com/yourlabs/django-autocomplete-light/issues/981
    "bpp",
    # Po "bpp" — komenda refresh_sitemap z bpp zastępuje tę z biblioteki.
    "static_sitemaps",
    "ai_search",
    "crossref_bpp",
    "pbn_api",
    "dspace_api",
    "cerif_export",
    "pbn_export_queue",
    "pbn_komparator_zrodel",
    "dal",
    "dal_select2",
    "grappelli",
    "django_bpp.apps.BppAdminConfig",  # replaced `django.contrib.admin`
    "dj_pagination",
    "admin_tools",
    "admin_tools.theming",
    "admin_tools.menu",
    "admin_tools.dashboard",
    "django_tables2",
    # 'FOR_REMOVAL_autocomplete_light',
    "messages_extends",
    "multiseek",
    "django_extensions",
    "crispy_forms",
    "crispy_bootstrap5",
    "crispy_bootstrap3",  # dla django-rest-api HTML
    "crispy_forms_foundation",
    "powiazania_autorow",
    "compressor",
    "session_security",
    "channels_broadcast",
    # django-liveops — nastepca `long_running`. Routing live/cancel/restart
    # jest generyczny (op_type) i mieszka w samym pakiecie (liveops.urls),
    # wiec nie potrzebujemy juz zadnej warstwy posredniej po stronie BPP.
    "liveops",
    "integrator2",
    "nowe_raporty",
    "rozbieznosci_dyscyplin",
    "loginas",
    "rozbieznosci",
    "webmaster_verification",
    "favicon",
    "miniblog",
    "siteblog",
    "import_dyscyplin",
    "mptt",
    "rest_framework",
    "oauth_mcp",
    "oauth2_provider",
    "mcp_server",
    "django_filters",
    "api_v1",
    "adminsortable2",
    "import_export",
    "ewaluacja_common",
    "ewaluacja2021",
    "ewaluacja_liczba_n",
    "ewaluacja_metryki",
    "ewaluacja_optymalizacja",
    "ewaluacja_optymalizuj_publikacje",
    "ewaluacja_dwudyscyplinowcy",
    "kompletnosc_polon",
    # UWAGA: NIE USUWAĆ aplikacji test_bpp z INSTALLED_APPS!
    #
    # Mimo nazwy sugerującej "tylko do testów", test_bpp dostarcza realnych
    # modeli Django (TestOperation, TestObjectThatDoesNotExist) używanych przez
    # testy aplikacji `long_running`. Aplikacja `long_running` operuje na
    # modelach przez ContentType i wymaga prawdziwych tabel w bazie danych —
    # tych modeli nie da się zastąpić mockami.
    #
    # Aplikacja MUSI być zarejestrowana bezwarunkowo (również w produkcji),
    # bo baseline.sql oraz migracje zakładają istnienie tabel
    # test_bpp_testoperation oraz test_bpp_testobjectthatdoesnotexist.
    # W produkcji tabele pozostają puste i nieużywane — narzut = 0.
    #
    # Pełny opis: src/test_bpp/README.md
    "test_bpp",
    #
    "dbtemplates",
    #
    "oswiadczenia",
    "komparator_pbn",
    "import_polon",
    "polon_api",
    "import_list_ministerialnych",
    "import_punktacji_zrodel",
    "snapshot_odpiec",
    "stan_systemu",
    "deduplikator_autorow",
    "deduplikator_publikacji",
    "deduplikator_zrodel",
    "importer_autorow_pbn",
    "przemapuj_prace_autora",
    "przemapuj_zrodla_pbn",
    "przemapuj_zrodlo",
    "pbn_downloader_app",
    "pbn_uzgadnianie",
    "pbn_wysylka_oswiadczen",
    "pbn_integrator",
    "pbn_import",
    "orcid_integration",
    "dwuskladnikowe",
    "komparator_pbn_udzialy",
    "komparator_publikacji_pbn",
    "admin_dashboard",
    "importer_publikacji",
    "import_sqlite",
    "django_pg_baseline",
]

PG_BASELINE = {
    "BASELINE_DIR": os.path.abspath(os.path.join(SITE_ROOT, "..", "baseline-sql")),
    # Budowa baseline od zera przechodzi przez migracje 0001-0439, ktore
    # tworza funkcje w plpython3u — stockowy postgres go nie ma. Testy i CI
    # chodza na stockowym postgres:18.6 (pyproject.toml), bo plpython
    # zniknal w 0442. Obraz zamrozony: repo iplweb/bpp-dbserver archiwalne.
    "REBUILD_IMAGE": "iplweb/bpp_dbserver:psql-16.13",
    # bpp-specific exclusions on top of the generic django_session default.
    "PG_DUMP_EXTRA_EXCLUDE_TABLE_DATA": [
        "django_cache*",
        "easy_thumbnails_*",
        # nowe_raporty seeds default reports via a post_migrate handler
        # (NoweRaportyConfig.ready -> seed_reports/create_entries), which fires
        # during a baseline rebuild because that runs migrate with TESTING=False.
        # That application data must NOT live in the schema baseline: the dump is
        # loaded as-is into every test DB, and the nowe_raporty tests assume these
        # tables start empty. Production is unaffected — post_migrate re-seeds
        # idempotently on a real deploy. See nowe_raporty/seeding/.
        "flexible_reports_*",
        "nowe_raporty_definicjaraportu*",
    ],
    # dbtemplates inserts rows via data-migration — we keep them in the
    # dump, but freeze their timestamps for a deterministic diff.
    "FREEZE_TIMESTAMPS_EXTRA": [
        ("django_template", ["creation_date", "last_changed"]),
    ],
}

# Profile użytkowników
AUTH_USER_MODEL = "bpp.BppUser"

GRAPPELLI_INDEX_DASHBOARD = "django_bpp.dashboard.CustomIndexDashboard"
GRAPPELLI_ADMIN_TITLE = "BPP"
ADMIN_TOOLS_MENU = "django_bpp.menu.CustomMenu"

PROJECT_ROOT = BASE_DIR

MULTISEEK_REGISTRY = "bpp.multiseek_registry"

# FD#522: modele do wyboru w polu „Podstawowy model” źródła danych raportu
# (Raporty → Źródła danych), w tej kolejności; pierwszy jest domyślny. Bez
# tego ustawienia lista zawiera wszystkie modele w bazie (kilkaset pozycji).
# Źródłem danych raportów jest realnie Rekord (po autorach filtruje się
# w ramach Rekordu); gdy powstanie raport po samych autorach, wystarczy
# dopisać tu model. To filtr formularza: źródła danych zapisane wcześniej
# z innym modelem działają dalej i dają się edytować.
FLEXIBLE_REPORTS_BASE_MODELS = [
    "bpp.Rekord",
]

AUTOSLUG_SLUGIFY_FUNCTION = slugify_function

LOGIN_REDIRECT_URL = "/"

LOGOUT_REDIRECT_URL = LOGIN_REDIRECT_URL

# django
MEDIA_URL = "/media/"

INTERNAL_IPS = ("127.0.0.1",)

TEST_RUNNER = "django.test.runner.DiscoverRunner"

PROJECT_APPS = ("bpp",)


# Ustawienia ModelBakery


def autoslug_gen():
    return "".join(
        random.choice(string.ascii_uppercase + string.digits) for _ in range(50)
    )


BAKER_CUSTOM_FIELDS_GEN = {
    "autoslug.fields.AutoSlugField": autoslug_gen,
    # Baker szuka generatora po DOKŁADNEJ klasie pola, nie po klasie bazowej.
    "bpp.stary_slug.AutoSlugFieldZHistoria": autoslug_gen,
    "django.contrib.postgres.fields.array.ArrayField": lambda: [],
    "django.contrib.postgres.search.SearchVectorField": lambda: None,
}
BAKER_CUSTOM_CLASS = "bpp.tests.bpp_baker.BPP_Baker"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTOCOL", "https")

MAT_VIEW_REFRESH_COUNTDOWN = 30

STATIC_ROOT = env("STATIC_ROOT")

COMPRESS_CSS_FILTERS = [
    "compressor.filters.css_default.CssAbsoluteFilter",
    "compressor.filters.cssmin.CSSMinFilter",
]
# Bez filtra JS: wszystkie nietrywialne wejscia (bundle.js itd.) sa juz
# zminifikowane przez esbuild na etapie grunt build. rJSMinFilter
# re-minifikowal 1,5 MB bundle'a przy `manage.py compress` na starcie
# kontenera (zysk ~0 bajtow), a regexowe minifikatory potrafia zepsuc
# nowoczesna skladnie emitowana przez AST-owy esbuild. {% compress js %}
# zostaje — daje konkatenacje + hashowane nazwy plikow (cache-busting).
COMPRESS_JS_FILTERS = []

COMPRESS_ROOT = STATIC_ROOT

# Jedyne źródło prawdy dla listy motywów kolorystycznych front-endu:
# (wartość pliku SCSS bez rozszerzenia, etykieta widoczna w adminie uczelni).
# Admin (UczelniaAdminForm) czyta tę listę, a COMPRESS_OFFLINE_CONTEXT poniżej
# jest z niej wyliczany — dodanie motywu = jeden wpis tutaj (+ ręcznie target
# w Gruntfile.js). Walidacja wyboru żyje w formularzu, NIE w `choices` pola
# modelu, dzięki czemu zmiana listy nie wymaga migracji.
BPP_THEMES = [
    ("app-green", "Zielony"),
    ("app-green-auto", "Zielony (jasny lub ciemny wg ustawień systemu)"),
    ("app-green-ciemny", "Zielony ciemny"),
    ("app-blue", "Niebieski"),
    ("app-blue-auto", "Niebieski (jasny lub ciemny wg ustawień systemu)"),
    ("app-blue-ciemny", "Niebieski ciemny"),
    ("app-orange", "Pomarańczowy"),
    ("app-orange-auto", "Pomarańczowy (jasny lub ciemny wg ustawień systemu)"),
    ("app-orange-ciemny", "Pomarańczowy ciemny"),
    ("app-vizja", "Bursztynowo-granatowy (VIZJA)"),
    (
        "app-vizja-auto",
        "Bursztynowo-granatowy (jasny lub ciemny wg ustawień systemu; VIZJA)",
    ),
    ("app-vizja-ciemny", "Bursztynowo-granatowy ciemny (VIZJA)"),
    ("app-mwsl", "Pomarańczowo-granatowy (MWSL)"),
    (
        "app-mwsl-auto",
        "Pomarańczowo-granatowy (jasny lub ciemny wg ustawień systemu; MWSL)",
    ),
    ("app-mwsl-ciemny", "Pomarańczowo-granatowy ciemny (MWSL)"),
    ("app-uafm", "Czerwono-błękitny"),
    ("app-uafm-auto", "Czerwono-błękitny (jasny lub ciemny wg ustawień systemu)"),
    ("app-uafm-ciemny", "Czerwono-błękitny ciemny"),
]

# Motywy z konfiguratora wyglądu (src/bpp/static/scss/motywy/*.json) — bez
# wpisu tutaj ani targetu w Gruntfile.js (kompiluje je task `motywy`).
BPP_THEMES += wczytaj_motywy(zajete=[value for value, _label in BPP_THEMES])

# Kompilator motywów konfiguratora wyglądu (osobny kontener, patrz
# bpp/motyw_kompilator.py). Pusty = dev: jednorazowe `node serwer.js`.
BPP_MOTYW_KOMPILATOR_URL = os.environ.get("DJANGO_BPP_MOTYW_KOMPILATOR_URL", "")

COMPRESS_OFFLINE_CONTEXT = [
    {
        "THEME_NAME": f"scss/{value}.css",
        "STATIC_URL": STATIC_URL,
        "LANGUAGE_CODE": "pl",
    }
    for value, _label in BPP_THEMES
]

# Lista hostów obsługiwanych przez deployment.
# Konfiguracja jawnie XOR: ustaw ALBO DJANGO_BPP_HOSTNAME (single, bez
# przecinka), ALBO DJANGO_BPP_HOSTNAMES (multi-host, CSV z minimum dwoma
# hostami). Ustawienie obu = ImproperlyConfigured (intencja niejasna).
_hostname = os.environ.get("DJANGO_BPP_HOSTNAME", "").strip()
_hostnames_csv = os.environ.get("DJANGO_BPP_HOSTNAMES", "").strip()

if _hostname and _hostnames_csv:
    raise ImproperlyConfigured(
        "Ustaw albo DJANGO_BPP_HOSTNAME (single host, bez przecinka), albo "
        "DJANGO_BPP_HOSTNAMES (multi-host, comma-separated, minimum dwa). "
        "Oba naraz są niejednoznaczne — wybierz jedno."
    )

if _hostnames_csv:
    if "," not in _hostnames_csv:
        raise ImproperlyConfigured(
            f"DJANGO_BPP_HOSTNAMES musi zawierać minimum dwa hosty "
            f"oddzielone przecinkiem (otrzymano: {_hostnames_csv!r}). "
            f"Dla single-host użyj DJANGO_BPP_HOSTNAME."
        )
    DJANGO_BPP_HOSTNAMES = [h.strip() for h in _hostnames_csv.split(",") if h.strip()]
    if len(DJANGO_BPP_HOSTNAMES) < 2:
        raise ImproperlyConfigured(
            f"DJANGO_BPP_HOSTNAMES po sparsowaniu daje mniej niż dwa hosty "
            f"(otrzymano: {DJANGO_BPP_HOSTNAMES!r}). "
            f"Dla single-host użyj DJANGO_BPP_HOSTNAME."
        )
elif _hostname:
    if "," in _hostname:
        raise ImproperlyConfigured(
            f"DJANGO_BPP_HOSTNAME nie może zawierać przecinka "
            f"(otrzymano: {_hostname!r}). Dla multi-host użyj "
            f"DJANGO_BPP_HOSTNAMES."
        )
    DJANGO_BPP_HOSTNAMES = [_hostname]
else:
    # Żadne nie ustawione — fallback do default ("localhost") z env declaration
    DJANGO_BPP_HOSTNAMES = [env("DJANGO_BPP_HOSTNAME")]

# Canonical/primary hostname — pierwszy z listy. Używany m.in. przez
# Rollbar jako identyfikacja deployment'u (oznaczenie instalacji); per-request
# vhost gdzie padło zgłoszenie ma osobny klucz w extra_data middleware'u.
DJANGO_BPP_HOSTNAME = DJANGO_BPP_HOSTNAMES[0]

ALLOWED_HOSTS = [
    "127.0.0.1",
    "appserver",
    "appserver:8000",
    "test.unexistenttld",
    *DJANGO_BPP_HOSTNAMES,
]

CSRF_TRUSTED_ORIGINS = ["https://" + h for h in DJANGO_BPP_HOSTNAMES]

# Optional extra CSRF origins for dev with non-standard ports
# (comma-separated, e.g. "https://bpp.localnet:10443,https://localhost:10443")
DJANGO_BPP_CSRF_EXTRA_ORIGINS = env("DJANGO_BPP_CSRF_EXTRA_ORIGINS", default="")
if DJANGO_BPP_CSRF_EXTRA_ORIGINS:
    CSRF_TRUSTED_ORIGINS.extend(
        origin.strip()
        for origin in DJANGO_BPP_CSRF_EXTRA_ORIGINS.split(",")
        if origin.strip()
    )

REDIS_HOST = env("DJANGO_BPP_REDIS_HOST")
REDIS_PORT = env("DJANGO_BPP_REDIS_PORT")
REDIS_PASSWORD = env("DJANGO_BPP_REDIS_PASSWORD") or None
# Adres serwera Redisa bez numeru bazy, z hasłem (zakodowanym do URL-a),
# jeśli jest ustawione. Wszystkie połączenia z Redisem budujemy z niego.
REDIS_URL = redis_url(REDIS_HOST, REDIS_PORT, REDIS_PASSWORD)

CELERY_BROKER_URL = f"{REDIS_URL}/{env('DJANGO_BPP_REDIS_DB_BROKER')}"
CELERY_RESULT_BACKEND = f"{REDIS_URL}/{env('DJANGO_BPP_REDIS_DB_CELERY')}"
BROKER_URL = CELERY_BROKER_URL  # legacy alias for any third-party code

# UWAGA NA NAZWĘ: aplikacja Celery ładuje ustawienia bez ``namespace``
# (``config_from_object`` w celery_tasks.py), więc rozpoznaje stare nazwy
# (``BROKER_TRANSPORT_OPTIONS``, ``CELERY_ROUTES``…), a ``CELERY_BROKER_*``
# pomija BEZ OSTRZEŻENIA. Pod nazwą ``CELERY_BROKER_TRANSPORT_OPTIONS`` to
# ustawienie nie działało i obowiązywała domyślna 1 godzina. Pilnuje tego
# test src/django_bpp/tests/test_celery_visibility_timeout.py.
#
# Po tym czasie Redis uznaje zadanie POBRANE, ale NIEPOTWIERDZONE za zgubione
# i wystawia je ponownie. Zadanie już wykonywane jest potwierdzone (nie ma
# ``acks_late``), więc jego czas trwania nie ma tu znaczenia. Niepotwierdzone
# są zadania czekające w rezerwie workera oraz odroczone (``countdown``/
# ``eta``) — jeśli czekają dłużej niż ten limit, wykonają się w kilku
# kopiach. Wartość musi więc przekraczać najdłuższe odroczenie: ponowienia
# kolejki eksportu PBN sięgają 6 godzin (pbn_export_queue).
BROKER_TRANSPORT_OPTIONS = {
    "visibility_timeout": 3600 * 8,
}

CELERY_RESULT_EXTENDED = False
CELERY_RESULT_EXPIRES = timedelta(days=env("CELERY_RESULT_EXPIRES_DAYS"))

CELERYD_HIJACK_ROOT_LOGGER = False

CELERY_TRACK_STARTED = False

# Workerzy emituja eventy lifecycle (online/heartbeat/offline + task-received/
# started/succeeded/failed) na brokerze. Bez tego Flower nie widzi workerow.
CELERY_WORKER_SEND_TASK_EVENTS = True

# --- Importer publikacji ---------------------------------------------------
# Watchdog sesji importu: sesja w stanie in-flight (FETCHING/CREATING) dłużej
# niż tyle sekund jest uznawana za martwą (zgubiony/ubity worker Celery — task
# nie wykona bloku except) i przy kolejnym pollu przełączana na IMPORT_FAILED.
# Patrz importer_publikacji.models.ImportSession.is_stalled(). Świadomie duży
# margines, żeby nie ubijać legalnie długiego dopasowania autorów.
IMPORTER_STALL_TIMEOUT = env("IMPORTER_STALL_TIMEOUT", default=180, cast=int)

# Twardy timeout (sekundy) requestu HTTP do API CrossRef przy pobieraniu DOI.
# Bez tego obowiązuje domyślny 30 s biblioteki `crossref` — ustawiamy jawnie,
# żeby był widoczny i konfigurowalny. Patrz crossref_bpp.models.
CROSSREF_API_TIMEOUT = env("CROSSREF_API_TIMEOUT", default=30, cast=int)

# Dostawca „PubMed” importera (NCBI E-utilities). Zapytania zawsze mają
# ``tool=bpp``; adres e-mail kontaktu i klucz API NCBI są opcjonalne — klucz
# podnosi limit z 3 do 10 zapytań na sekundę. Puste = nie wysyłamy.
NCBI_EUTILS_EMAIL = env("DJANGO_BPP_NCBI_EUTILS_EMAIL", default="")
NCBI_EUTILS_API_KEY = env("DJANGO_BPP_NCBI_EUTILS_API_KEY", default="")

# Retencja (w dniach) plików XLS importu pracowników. Komenda zarządzająca
# `usun_stare_pliki_importu_pracownikow` kasuje blob `plik_xls` importów
# starszych niż tyle dni, zostawiając sam rekord i wiersze (historia
# dopasowań pozostaje dostępna, plik źródłowy nie).
# Patrz import_pracownikow.management.commands.usun_stare_pliki_importu_pracownikow.
IMPORT_PRACOWNIKOW_RETENCJA_DNI = env(
    "IMPORT_PRACOWNIKOW_RETENCJA_DNI", default=90, cast=int
)

# All denorm tasks (flush_via_queue, flush_batch, _flush_requeue and the legacy
# flush_single) go to the dedicated "denorm" queue. Previously only the legacy
# flush_single was routed here, so the actual recomputation ran on the default
# "celery" queue. Every worker that should process denorm MUST consume both
# queues (production: CELERY_QUEUE=celery,denorm; run-site: worker_extra_args).
CELERY_ROUTES = [
    {"denorm.tasks.*": {"queue": "denorm"}},
]

CELERYBEAT_SCHEDULE = {
    "cleanup-integrator2-files": {
        "task": "integrator2.tasks.remove_old_integrator_files",
        "schedule": timedelta(days=1),
    },
    "zaktualizuj-liczbe-cytowan": {
        "task": "bpp.tasks.zaktualizuj_liczbe_cytowan",
        "schedule": timedelta(days=5),
    },
    "pbn-api-kolejka-wyczysc-wpisy-bez-rekordow": {
        # Zadanie żyje w pbn_export_queue.tasks, NIE w pbn_api.tasks — wpis
        # wskazywał na nieistniejącą nazwę, więc beat co tydzień wysyłał
        # zadanie, którego żaden worker nie potrafił rozwiązać (czyli kolejka
        # nigdy nie była czyszczona). Ta sama klasa błędu co brak wpisu dla
        # retencji plików importu pracowników.
        "task": "pbn_export_queue.tasks.kolejka_wyczysc_wpisy_bez_rekordow",
        "schedule": timedelta(days=7),
    },
    "scan-for-duplicates-daily": {
        "task": "deduplikator_autorow.scan_for_duplicates",
        "schedule": crontab(hour=3, minute=0),  # Daily at 3 AM
    },
    "cleanup-oswiadczenia-export-files": {
        "task": "oswiadczenia.tasks.remove_old_oswiadczenia_export_files",
        "schedule": timedelta(days=1),
    },
    "cleanup-eksport-autora-files": {
        "task": "bpp.tasks.usun_stare_eksporty_autora",
        "schedule": timedelta(days=1),
    },
    # Retencja porzuconych plików tmp kreatora zgłoszeń publikacji (anonimowy
    # formularz — porzucone uploady zostałyby na wolumenie media bez ograniczeń;
    # anty-DoS na dysk, bpp #551). Kasuje sieroty starsze niż 6 h z osobnego
    # katalogu tmp, nie ruszając finalnych załączników. Worker montuje media
    # (jak sąsiednie cleanup-*), więc kasowanie działa.
    "wyczysc-zglos-tmp-pliki": {
        "task": "zglos_publikacje.tasks.wyczysc_zglos_tmp_pliki",
        "schedule": timedelta(hours=1),
    },
    # UWAGA na kolizję harmonogramów: o 3:30 startuje `rebuild_kolejnosc`
    # zaplanowany przez OFELIĘ (repozytorium bpp-deploy,
    # docker-compose.application.yml) — całkowicie niezależny scheduler, który
    # nic nie wie o Celery beat i nie ma jak się z nim zsynchronizować. Dwa
    # ciężkie zadania startujące w tej samej minucie biły się o CPU bazy.
    # Przesuwamy stronę, którą kontrolujemy z TEGO repo (beat), na 4:30:
    # godzina po Ofelii i pół godziny po `powiazania-autorow-przelicz-codziennie`
    # (4:00), które jest krótkie (czysty SQL, minuty).
    "rebuild-pbn-author-match-cache": {
        "task": "importer_autorow_pbn.tasks.auto_rebuild_match_cache_task",
        "schedule": crontab(hour=4, minute=30),  # Daily at 4:30 AM
    },
    # Strażnik pobierania z API POL-on: przerywa pobieranie, w którym od
    # 5 minut nie ma postępu (zawieszone zapytanie, zabity worker).
    "polon-api-straz-pobierania": {
        "task": "polon_api.tasks.straz_pobierania_polon",
        "schedule": timedelta(minutes=1),
    },
    "pbn-export-queue-watchdog": {
        "task": "pbn_export_queue.tasks.queue_watchdog",
        "schedule": timedelta(minutes=10),
    },
    "pbn-export-queue-report-technical-errors": {
        "task": "pbn_export_queue.tasks.report_technical_errors_to_rollbar",
        "schedule": crontab(hour=8, minute=0),  # Daily at 8 AM
    },
    "powiazania-autorow-przelicz-codziennie": {
        "task": "powiazania_autorow.calculate_author_connections",
        "schedule": crontab(hour=4, minute=0),  # Daily at 4 AM
    },
    # Retencja logów logowania (RODO): kasuj LoginEvent starsze niż 24 mies.
    # Raz w miesiącu, 1. dnia o 2:00. CRUDEvent (historia edycji) NIE jest
    # ruszany.
    "easyaudit-purge-stare-logi-logowania": {
        "task": "bpp.tasks.usun_stare_logi_logowania_easyaudit",
        "schedule": crontab(hour=2, minute=0, day_of_month=1),
    },
    # Retencja nieudanych prób logowania (django-axes): kasuj AccessAttempt
    # starsze niż 90 dni. AXES_RESET_ON_SUCCESS czyści tylko po udanym
    # logowaniu tej samej pary (login, IP) — wpisy od botów skanujących
    # /admin/login/ nie mają „swojego" udanego logowania i rosłyby bez końca.
    # Raz w tygodniu (niedziela 2:30), tabela rośnie powoli.
    "axes-purge-stare-proby-logowania": {
        "task": "bpp.tasks.usun_stare_proby_logowania_axes",
        "schedule": crontab(hour=2, minute=30, day_of_week=0),
    },
    # Retencja plików XLS importu pracowników (IMPORT_PRACOWNIKOW_RETENCJA_DNI,
    # domyślnie 90 dni). Kasuje sam blob, zostawiając rekord importu i wiersze.
    # Komenda zarządzająca istniała od dawna, ale NIKT jej nie wołał (ani beat,
    # ani Ofelia) — bloby nie były kasowane nigdy. Trzymamy wpis w kodzie, a
    # nie w labelu Ofelii, żeby harmonogram był wersjonowany razem z aplikacją.
    "import-pracownikow-usun-stare-pliki": {
        "task": "import_pracownikow.tasks.usun_stare_pliki_importu_pracownikow",
        "schedule": crontab(hour=1, minute=15),  # Daily at 1:15 AM
    },
    # Retencja osieroconych rejestracji DCR (bpp #656). Otwarta rejestracja
    # klientów MCP (RFC 7591, POST /o/register/) tworzy Application przy każdym
    # udanym żądaniu i nic tego nigdy nie usuwało — tabela rosła monotonicznie.
    # Kasuje wyłącznie rejestracje oznaczone prefiksem `dcr-`, które nie mają
    # ŻADNEGO tokenu ani grantu (czyli nigdy nie dokończyły flow) i są starsze
    # niż 7 dni. Aplikacje w użyciu są nietykalne — skasowanie kaskadowałoby na
    # tokeny i wylogowało użytkownika.
    "oauth-mcp-usun-osierocone-rejestracje-dcr": {
        "task": "oauth_mcp.tasks.usun_osierocone_aplikacje_oauth",
        "schedule": crontab(hour=1, minute=45),  # Daily at 1:45 AM
    },
    # Odśwież cache'owany, zwarty opis schematu (dla LLM) wyszukiwania przez
    # AI — zawiera suggest_options z bazy (wartości słownikowe), więc bez
    # regeneracji trzymałby stare dane aż do wygaśnięcia TTL.
    "ai-search-regenerate-schemas": {
        "task": "ai_search.tasks.regenerate_schemas",
        "schedule": crontab(hour=3, minute=45),  # Daily at 3:45 AM
    },
    # Siatka bezpieczeństwa dla importu POLON/absencji z pliku zabezpieczonego
    # hasłem: odszyfrowaną kopię kasuje sam przebieg importu, ale nie gdy
    # import anulowano przed startem, worker zginął twardo albo kasowanie
    # się nie udało. Co 15 minut kasujemy pliki zakończonych importów oraz
    # niezakończonych starszych niż doba.
    "import-polon-usun-zalegle-pliki-z-haslem": {
        "task": "import_polon.tasks.usun_zalegle_pliki_z_haslem_importu_polon",
        "schedule": crontab(minute="*/15"),
    },
    # Typowe dyscypliny uczelni (najczęściej przypisywane w pracach z ostatnich
    # lat) — podpowiedź w importerze i formularzu zgłoszeń, gdy autor nie ma
    # dyscypliny na rok pracy (FD#620). Wynik siedzi w cache na dobę; przy
    # pustym cache liczony na żądanie. Lekkie zapytanie GROUP BY.
    "odswiez-typowe-dyscypliny": {
        "task": "bpp.tasks.odswiez_typowe_dyscypliny",
        "schedule": crontab(hour=5, minute=15),  # Daily at 5:15 AM
    },
}


#
SESSION_REDIS_HOST = REDIS_HOST
SESSION_REDIS_PORT = REDIS_PORT
SESSION_REDIS_PASSWORD = REDIS_PASSWORD
SESSION_REDIS_DB = env("DJANGO_BPP_REDIS_DB_SESSION")
SESSION_REDIS_PREFIX = "session"

ALLOWED_TAGS = ("b", "em", "i", "strong", "strike", "u", "sup", "font", "sub")

SESSION_SECURITY_PASSIVE_URLS = ["/messages/"]

DATABASES = {
    "default": {
        # "ENGINE": "django.db.backends.postgresql_psycopg2",
        "ENGINE": "django_bpp.db_connclosed_fix",
        "NAME": env("DJANGO_BPP_DB_NAME"),
        "USER": env("DJANGO_BPP_DB_USER"),
        "PASSWORD": env("DJANGO_BPP_DB_PASSWORD"),
        "HOST": env("DJANGO_BPP_DB_HOST"),
        "PORT": env("DJANGO_BPP_DB_PORT"),
        "CONN_MAX_AGE": env("DJANGO_BPP_CONN_MAX_AGE"),
    },
}

# Pula połączeń w procesie (psycopg 3 + Django ≥ 5.1). Bez niej każde
# żądanie otwiera nowe połączenie: na produkcji ok. 9 ms na samo logowanie
# SCRAM (pomiar UMLub 07.12.2026). Domyślnie wyłączona i włączana zmienną
# środowiskową tylko w appserverze: ``denorm_queue`` trzyma LISTEN na swoim
# połączeniu, którego nie wolno oddać do puli, a procesy Celery i polecenia
# ``manage.py`` nic na puli nie zyskują. Pula wymaga ``CONN_MAX_AGE = 0``.
if env("DJANGO_BPP_DB_POOL"):
    options = DATABASES["default"].setdefault("OPTIONS", {})
    options["pool"] = {
        "min_size": env("DJANGO_BPP_DB_POOL_MIN_SIZE"),
        "max_size": env("DJANGO_BPP_DB_POOL_MAX_SIZE"),
        "timeout": env("DJANGO_BPP_DB_POOL_TIMEOUT"),
        "max_lifetime": env("DJANGO_BPP_DB_POOL_MAX_LIFETIME"),
    }
    DATABASES["default"]["CONN_MAX_AGE"] = 0
    # Sprawdzaj połączenie przy pobraniu z puli. Połączenie może po cichu
    # umrzeć, gdy leży bezczynne: pgbouncer w bpp-deploy ustawia bazie
    # ``idle_session_timeout`` (domyślnie 10 min), a ``min_size`` połączeń
    # pula trzyma bez końca. Bez sprawdzenia pierwsze żądanie po ciszy
    # dostałoby błąd bazy. Koszt: jedno krótkie zapytanie na żądanie.
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# Wyczerpana pula (``psycopg_pool.PoolTimeout``) to przeciążenie, nie błąd:
# ``django_bpp.pula_polaczen`` odpowiada wtedy 503 z tym ``Retry-After``.
DJANGO_BPP_DB_POOL_RETRY_AFTER = env("DJANGO_BPP_DB_POOL_RETRY_AFTER")

if (DATABASES["default"]["HOST"] in ["localhost", "127.0.0.1"]) or (
    env("DJANGO_BPP_DB_DISABLE_SSL")
):
    options = DATABASES["default"].get("OPTIONS", {})
    options["sslmode"] = "disable"
    DATABASES["default"]["OPTIONS"] = options

# Pozwól pluginowi testcontainers (i potencjalnie innym setupom) zażądać
# stworzenia testowej bazy jako klonu bazy źródłowej:
# CREATE DATABASE test_bpp WITH TEMPLATE <template>. Używane by
# preloadowany baseline (mountowany do /docker-entrypoint-initdb.d/
# w kontenerze) został natychmiast dostępny dla testów bez ponownego
# uruchamiania psql.
_test_template = env("DJANGO_BPP_TEST_TEMPLATE")
if _test_template:
    test_settings = DATABASES["default"].get("TEST", {})
    test_settings["TEMPLATE"] = _test_template
    DATABASES["default"]["TEST"] = test_settings

SECRET_KEY = env("DJANGO_BPP_SECRET_KEY")

# ALTCHA — proof-of-work CAPTCHA na anonimowym formularzu zgłoszeń publikacji.
# Model klucza jak SECRET_KEY: sentinel default, realny klucz z env (auto-gen
# w bpp-deploy). Captcha domyślnie WYŁĄCZONA (opt-in). Brak hard-raise — miękki
# system-check WARNING (zglos_publikacje/checks.py) sygnalizuje placeholder.
ALTCHA_HMAC_KEY = env("ALTCHA_HMAC_KEY")
ZGLOS_CAPTCHA_ENABLED = env("ZGLOS_CAPTCHA_ENABLED")
# Formularz zgłoszeń publikacji: limit zakończonych zgłoszeń na godzinę
# (anonim — per IP klienta, zalogowany — per konto; 0 = brak limitu) oraz
# łączny limit rozmiaru załączników jednego zgłoszenia (MB).
ZGLOS_LIMIT_NA_GODZINE = env("ZGLOS_LIMIT_NA_GODZINE")
ZGLOS_LIMIT_NA_GODZINE_ZALOGOWANI = env("ZGLOS_LIMIT_NA_GODZINE_ZALOGOWANI")
ZGLOS_MAX_LACZNY_ROZMIAR_MB = env("ZGLOS_MAX_LACZNY_ROZMIAR_MB")
# Pliki kroku 2 kreatora zgłoszeń trafiają na dysk od razu, zanim zgłoszenie
# zostanie zakończone (i policzone do ZGLOS_LIMIT_NA_GODZINE). Bez tych limitów
# anonim mógłby, porzucając kreator w kolejnych sesjach, zapełnić wolumen
# media. Limit na klienta (IP anonima / konto) w MB na godzinę i łączny próg
# katalogu plików tymczasowych w MB; 0 = brak limitu.
ZGLOS_LIMIT_PLIKOW_MB_NA_GODZINE = env("ZGLOS_LIMIT_PLIKOW_MB_NA_GODZINE")
ZGLOS_TMP_MAX_MB = env("ZGLOS_TMP_MAX_MB")
# Eksport publikacji autora zlecany przez anonimów: limit nowych zadań na IP
# klienta na godzinę oraz limit jednocześnie oczekujących/przetwarzanych
# zadań anonimowych (0 = brak limitu). Zalogowanych i redakcji nie dotyczy.
EKSPORT_AUTORA_LIMIT_ANON_IP_NA_GODZINE = env(
    "DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_IP_NA_GODZINE"
)
EKSPORT_AUTORA_LIMIT_ANON_W_KOLEJCE = env(
    "DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_W_KOLEJCE"
)
# Raporty z włączoną opcją „Weryfikacja (captcha) dla niezalogowanych”
# (``DefinicjaRaportu``): jedno przejście weryfikacji jest ważne tyle minut
# i na tyle pobrań (wyświetlenie, sortowanie, eksport) — patrz
# ``nowe_raporty/captcha.py``.
NOWE_RAPORTY_CAPTCHA_WAZNOSC_MIN = env("DJANGO_BPP_NOWE_RAPORTY_CAPTCHA_WAZNOSC_MIN")
NOWE_RAPORTY_CAPTCHA_LIMIT_POBRAN = env("DJANGO_BPP_NOWE_RAPORTY_CAPTCHA_LIMIT_POBRAN")
INSTALLED_APPS += ["django_altcha"]

# Widget wsparcia Freshdesk: osobne widgety dla zalogowanych i anonimów.
# Pusty ID = brak widgetu dla danej grupy. Gdy ustawiony jest sekret JWT
# (Freshdesk: Admin > Security > Widget settings), zalogowany użytkownik jest
# uwierzytelniany w widgecie tokenem z /freshdesk/widget-token/.
FRESHDESK_WIDGET_ID = env("DJANGO_BPP_FRESHDESK_WIDGET_ID")
FRESHDESK_WIDGET_ID_ANON = env("DJANGO_BPP_FRESHDESK_WIDGET_ID_ANON")
FRESHDESK_WIDGET_JWT_SECRET = env("DJANGO_BPP_FRESHDESK_WIDGET_JWT_SECRET")

# Klucz Fernet do szyfrowania sekretów integracji w bazie (tokeny PBN,
# hasło Clarivate, sekret ORCID, hasło DSpace) — pola EncryptedTextField.
# Wygeneruj: python -c "from cryptography.fernet import Fernet;
#   print(Fernet.generate_key().decode())"
# Można podać kilka kluczy rozdzielonych przecinkami: pierwszy szyfruje,
# kolejne tylko odszyfrowują (rotacja: manage.py zaszyfruj_sekrety --rotuj).
FIELD_ENCRYPTION_KEY = env("DJANGO_BPP_FIELD_ENCRYPTION_KEY", default="")
# Dawna nazwa klucza — nadal obsługiwana (odczyt; szyfruje, gdy brak
# DJANGO_BPP_FIELD_ENCRYPTION_KEY).
DSPACE_CREDENTIALS_KEY = env("DSPACE_CREDENTIALS_KEY", default="")

# Bezpiecznik „lokalna kopia produkcji": wstrzymuje AUTOMATY wysyłające do PBN
# (ponowienie kolejki po zalogowaniu, watchdog, łańcuch „następny z kolejki",
# wycofanie/wysyłka zlecane przez kosz). Ręczna wysyłka rekordu działa dalej.
# Produkcja: wyłączone. ``settings/local.py`` włącza to domyślnie — deweloper
# z kopią bazy klienta i prawdziwym tokenem nie może niczego wysłać do PBN
# przypadkiem. Patrz ``pbn_export_queue/bezpiecznik.py``.
PBN_WSTRZYMAJ_AUTOMATY = env(
    "DJANGO_BPP_PBN_WSTRZYMAJ_AUTOMATY", default=False, cast=bool
)

SENDFILE_URL = MEDIA_URL

# Polityka haseł wg NIST SP 800-63B (rev. 4): długość zamiast reguł
# złożoności, bez cyklicznej rotacji.
PASSWORD_MIN_LENGTH = env("DJANGO_BPP_PASSWORD_MIN_LENGTH")

# Ważność linku resetu hasła (``django_bpp.reset_hasla``): doba, jak
# wcześniej w ``django-password-policies``.
PASSWORD_RESET_TIMEOUT = 24 * 60 * 60

# django-password-policies: bez wymogu liter, cyfr i znaków specjalnych.
# Zostają: zakaz >3 jednakowych znaków z rzędu, popularnych ciągów
# (qwerty, 12345…), adresu e-mail jako hasła i historia haseł.
PASSWORD_MIN_LETTERS = 0
PASSWORD_MIN_NUMBERS = 0
PASSWORD_MIN_SYMBOLS = 0
PASSWORD_MIN_ENTROPY_SHORT = 0
PASSWORD_MIN_ENTROPY_LONG = 0

# Walidatory Django -- obowiązują tam, gdzie nie ma formularza
# password_policies: admin, kreator pierwszego uruchomienia, createsuperuser.
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation."
        "UserAttributeSimilarityValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": PASSWORD_MIN_LENGTH},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {
        "NAME": "django_bpp.password_validation.SimplePatternPasswordValidator",
        "OPTIONS": {"min_unique_chars": 5},
    },
    {"NAME": "django_bpp.password_validation.ContextWordsPasswordValidator"},
    {"NAME": "django_bpp.password_validation.PersonalDataPasswordValidator"},
    {"NAME": "django_bpp.password_validation.ZxcvbnPasswordValidator"},
    {"NAME": "django_bpp.password_validation.PwnedPasswordValidator"},
]

# Dodatkowe słowa kontekstowe zakazane w hasłach (obok „bpp”, „bibliografia”,
# nazwy/skrótu uczelni i domeny); lista rozdzielona przecinkami.
BPP_HASLA_SLOWA_KONTEKSTOWE = env("DJANGO_BPP_PASSWORD_CONTEXT_WORDS")

# Sprawdzanie haseł w Have I Been Pwned metodą k-anonimowości (wysyłany
# jest tylko krótki prefiks skrótu). Wymaga dostępu HTTPS (port 443) do
# serwisu Have I Been Pwned — szczegóły w docs/administrator/zaawansowane.md.
BPP_HASLA_SPRAWDZAJ_WYCIEKI = env("DJANGO_BPP_PASSWORD_CHECK_PWNED")

# Minimalna ocena siły hasła wg zxcvbn (0–4, liczona lokalnie; 0 wyłącza).
# 3 ≈ hasło wymagające ok. 10^8–10^10 prób przy zgadywaniu offline.
BPP_HASLA_MIN_SILA_ZXCVBN = env("DJANGO_BPP_PASSWORD_MIN_ZXCVBN_SCORE")

# Rotacja haseł domyślnie wyłączona (0). Instalacja, która jej potrzebuje,
# ustawia liczbę sekund, np. 2592000 = 30 dni.
PASSWORD_DURATION_SECONDS = int(os.getenv("DJANGO_BPP_PASSWORD_DURATION_SECONDS", "0"))
# Krok 2 przejścia między uczelniami musi dojść do widoku także przy
# wymuszonej zmianie hasła — widok sam odmawia i anuluje stan na drugiej
# domenie; przekierowanie na zmianę hasła zostawiłoby ten stan żywy.
_SCIEZKI_BEZ_WYMUSZANIA_ZMIANY = [r"^/przejdz-na-uczelnie/\d+/token/$"]
PASSWORD_CHANGE_MIDDLEWARE_EXCLUDED_PATHS = _SCIEZKI_BEZ_WYMUSZANIA_ZMIANY

PASSWORD_USE_HISTORY = env("DJANGO_BPP_USE_PASSWORD_HISTORY")

PASSWORD_HISTORY_COUNT = env("DJANGO_BPP_PASSWORD_HISTORY_COUNT")

SESSION_SERIALIZER = "django.contrib.sessions.serializers.JSONSerializer"

MESSAGE_STORAGE = "messages_extends.storages.FallbackStorage"

TEST_NON_SERIALIZED_APPS = ["django.contrib.contenttypes", "django.contrib.auth"]


def can_login_as(request, target_user):
    return request.user.is_superuser


CAN_LOGIN_AS = can_login_as

#

MEDIA_ROOT = env("DJANGO_BPP_MEDIA_ROOT")

SENDFILE_ROOT = MEDIA_ROOT

GOOGLE_ANALYTICS_PROPERTY_ID = env("DJANGO_BPP_GOOGLE_ANALYTICS_PROPERTY_ID")

UMAMI_ENABLED = env("DJANGO_BPP_UMAMI_ENABLED")
UMAMI_WEBSITE_ID = env("DJANGO_BPP_UMAMI_WEBSITE_ID").strip()
# Skrypt wysyła odsłony na <katalog skryptu>/api/send.
UMAMI_SCRIPT_URL = env("DJANGO_BPP_UMAMI_SCRIPT_URL")

WEBMASTER_VERIFICATION = {"google": env("DJANGO_BPP_GOOGLE_VERIFICATION_CODE")}

SESSION_EXPIRE_AT_BROWSER_CLOSE = True

UZYWAJ_PUNKTACJI_WEWNETRZNEJ = env("DJANGO_BPP_UZYWAJ_PUNKTACJI_WEWNETRZNEJ")

THEME_NAME = env("DJANGO_BPP_THEME_NAME")

ENABLE_NEW_REPORTS = env("DJANGO_BPP_ENABLE_NEW_REPORTS")

SESSION_SECURITY_WARN_AFTER = env("DJANGO_BPP_SESSION_SECURITY_WARN_AFTER")

SESSION_SECURITY_EXPIRE_AFTER = env("DJANGO_BPP_SESSION_SECURITY_EXPIRE_AFTER")

PUNKTUJ_MONOGRAFIE = env("DJANGO_BPP_PUNKTUJ_MONOGRAFIE")


# dla django-model-utils SplitField. BPP używa „<!-- tutaj -->” zamiast
# upstream-owego „<!-- split -->”, więc help_text na siteblog.Article.article_body
# różni się od tego zaszytego w siteblog/0001_initial. To no-op drift —
# `makemigrations siteblog` bez argumentów wygeneruje 0002_alter_article_body
# w site-packages (ALTER TABLE jest no-op, bo help_text nie wpływa na schemat).
# Plik nigdy nie trafia do git, prod-`migrate` go nie zaaplikuje (nie istnieje
# w pakiecie). Ignoruj i nie commituj.
SPLIT_MARKER = "<!-- tutaj -->"

# django-crispy-forms: użyj crispy-forms-foundation

CRISPY_ALLOWED_TEMPLATE_PACKS = "foundation-6"

CRISPY_TEMPLATE_PACK = "foundation-6"

CRISPY_CLASS_CONVERTERS = {
    "inputelement": None,
    "errorcondition": "is-invalid-input",
}

SILENCED_SYSTEM_CHECKS = ["urls.W003"]

# Sposób generowania inline dla powiązań rekordu autora z rekordem
# publikacji

INLINE_DLA_AUTOROW = os.getenv("DJANGO_BPP_INLINE_DLA_AUTOROW", "stacked")

BPP_DODAWAJ_JEDNOSTKE_PRZY_ZAPISIE_PRACY = True

YARN_FILE_PATTERNS = {
    "jquery": ["dist/jquery.min.js"],
    "jqueryui": ["jquery-ui.min.js", "jquery-ui.css"],
    "what-input": ["dist/what-input.js"],
    "jquery.cookie": ["jquery.cookie.js"],
    "foundation-sites": [
        "dist/js/foundation.min.js",
        "dist/js/foundation.min.js.map",
        # testy
        "dist/css/normalize.min.css",
        "dist/css/foundation.min.css",
    ],
    "foundation-datepicker": [
        "foundation/fonts/*",
        "css/foundation-datepicker.min.css",
        "js/foundation-datepicker.min.js",
        "js/locales/foundation-datepicker.pl.js",
    ],
    "datatables.net": ["js/jquery.dataTables.js"],
    "datatables.net-zf": [
        "js/dataTables.foundation.js",
        "css/dataTables.foundation.css",
    ],
    "select2": [
        "dist/css/select2.min.css",
        "dist/js/select2.full.min.js",
        "dist/js/i18n/pl.js",
    ],
    "jinplace": ["js/jinplace.js"],
    "jquery-circle-progress": ["dist/circle-progress.min.js"],
    "select2-foundation-theme": ["dist/select2-foundation-theme.css"],
    "plotly.js": ["dist/plotly.min.js", "dist/plotly-locale-pl.js"],
    "htmx.org": ["dist/htmx.min.js"],
    # Wykresy w ewaluacja_optymalizacja (dawniej ładowane z cdn.jsdelivr.net).
    "chart.js": ["dist/chart.umd.min.js"],
    "tone": ["build/Tone.js", "build/Tone.js.map"],
    # Do developerki:
    "qunit": ["qunit/qunit.js", "qunit/qunit.css"],
    "sinon": ["pkg/sinon.js"],
}

REST_FRAMEWORK = {
    # Use Django's standard `django.contrib.auth` permissions,
    # or allow read-only access for unauthenticated users.
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.DjangoModelPermissionsOrAnonReadOnly"
    ],
    # Własna podklasa LimitOffsetPagination z twardym ``max_limit`` — patrz
    # api_v1.pagination (goły LimitOffsetPagination nie ma żadnego cap-a).
    "DEFAULT_PAGINATION_CLASS": "api_v1.pagination.BppLimitOffsetPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "oauth_mcp.authentication.StrictOAuth2Authentication",
        "rest_framework.authentication.SessionAuthentication",
        "api_v1.authentication.BasicAuthenticationBez2FA",
    ],
    # Globalny throttling pozostaje WYŁĄCZONY (mpasternak, 6.06.2020) — brak
    # DEFAULT_THROTTLE_CLASSES, więc większość endpointów nie jest limitowana.
    # Limitujemy WYŁĄCZNIE kosztowne endpointy wyszukiwania (opt-in per-viewset
    # przez api_v1.throttling: /szukaj/ pełnotekstowe oraz /autor/ z filtrem
    # nazwisko__icontains). Rate'y (klucze == scope) dają rozdzielne progi
    # anon/user; pod DummyCache (dev/test) throttling jest no-op.
    "DEFAULT_THROTTLE_RATES": {
        "search_anon": "60/minute",
        "search_user": "240/minute",
    },
    # Domyślne get_ident DRF (inne throttle niż Search*) — ta sama liczba
    # proxy co BPP_TRUSTED_PROXY_COUNT; bez tego DRF bierze cały nagłówek XFF.
    "NUM_PROXIES": env("DJANGO_BPP_TRUSTED_PROXY_COUNT"),
}

BPP_WALIDUJ_AFILIACJE_AUTOROW = (
    os.getenv("DJANGO_BPP_WALIDUJ_AFILIACJE_AUTOROW", "tak") == "tak"
)

# ASGI_APPLICATION = "django_bpp.routing.application"
ASGI_APPLICATION = "django_bpp.asgi.application"

# Channel-layer key prefix (get_channels_prefix imported at top). Production:
# "asgi" (channels_redis default). Under pytest-xdist: "asgi-test-<worker>" so
# colliding per-user group names cannot cross-talk between workers sharing one
# Redis. See django_bpp.channels_prefix and
# docs/deweloper/testy-channels-broadcast.md.
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [REDIS_URL],
            "prefix": get_channels_prefix(),
        },
    },
}

# django-liveops: długo-działające operacje (np. skan duplikatów źródeł,
# import list ministerialnych) z live-progressem przez WebSocket + HTMX.
# RUNNER="celery" dispatchuje run() jako shared_task na tym samym workerze co
# reszta BPP (autodiscover). Live push wymaga Redis channel-layer
# (skonfigurowany wyżej). W testach RUNNER jest nadpisywany na "eager"
# (settings/test.py) — operacja biegnie synchronicznie bez Redis/workera.
# THROTTLE_HZ — max liczba pushy % na sekunde. REQUIRED_GROUP bramkuje
# wszystkie operacje live; od 0.2.0 liveops ZWALNIA superuserów z tej bramki
# (parytet z braces/adminem), wiec mozna jej uzyc bez regresji.
LIVEOPS = {
    "BASE_TEMPLATE": "base.html",
    "RUNNER": "celery",
    "THROTTLE_HZ": 10,
    "REQUIRED_GROUP": "wprowadzanie danych",
}

# Pozwól anonimowym użytkownikom łączyć się z WebSocketem notyfikacji
# (/asgi/notifications/) i subskrybować globalny kanał "__all__".
#
# django-channels-broadcast domyślnie (CHANNELS_BROADCAST_ENABLE_ANONYMOUS=False)
# odrzuca anonimów w NotificationsConsumer.connect() przez self.close() PRZED
# self.accept() — uvicorn zwraca wtedy HTTP 403 na handshake, a przeglądarka
# raportuje NS_ERROR_WEBSOCKET_CONNECTION_REFUSED. Stary lokalny src/notifications/
# consumer akceptował połączenie bezwarunkowo, więc po przepięciu na pakiet
# zewnętrzny (refactor f6e0fa6cf) anonimowy front przestał się łączyć. Ta flaga
# przywraca poprzednie zachowanie. Kanał "__all__" jest globalnym broadcastem —
# nie publikuj na nim danych wrażliwych.
CHANNELS_BROADCAST_ENABLE_ANONYMOUS = True

# Autoryzator subskrypcji kanałów-stron (?extraChannels=). Bez niego
# channels_broadcast używa domyślnego _deny_all, który ODRZUCA każdą
# subskrypcję extraChannels — a paski postępu operacji long_running
# (import POLON, absencje, raporty…) subskrybują właśnie tak
# (extraChannels=[operation.pk]). Skutkiem braku było: dane importują się,
# ale pasek postępu stoi i strona nie przekierowuje po zakończeniu —
# użytkownik musiał ręcznie odświeżać. Autoryzator przepuszcza kanał-stronę
# operacji (i kanał importu dyscyplin) wyłącznie jej właścicielowi.
# Kanały liveop.* jadą tokenem (subscription_token) i omijają ten autoryzator.
CHANNELS_BROADCAST_SUBSCRIPTION_AUTHORIZER = (
    "long_running.authorizers.authorize_operation_channel"
)

# Gniazdo otwiera każda strona, więc na zwykłej stronie ma się łączyć bez
# zapytań do bazy (po restarcie wszystkie otwarte karty łączą się naraz).
# Zaległe powiadomienia (Notification) BPP zapisuje tylko dla kanałów
# konkretnych operacji i tylko dla nich ich szukamy — wynik operacji
# zakończonej, zanim przeglądarka się podłączyła, nadal dochodzi.
CHANNELS_BROADCAST_REPLAY_AUDIENCE_CHANNELS = False
# Nazwa użytkownika w sesji (Redis) zamiast czytania konta z bazy. Strona
# czekająca na operację nadal sprawdza konto w bazie.
CHANNELS_BROADCAST_SESSION_IDENTITY = True


# django-compressor nazywa każdy plik wyjściowy 12-znakowym hashem jego
# TREŚCI (compressor.base.Compressor.get_filepath →
# get_hexdigest(content, 12)): np. "CACHE/js/58a8c0714e59.js". Nazwa pliku
# zmienia się WTEDY I TYLKO WTEDY, gdy zmienia się treść — to wystarczający,
# poprawny cache-busting współgrający z nagłówkiem `immutable`.
#
# Katalog był wcześniej wersjonowany (`CACHE-{VERSION}`) w intencji wymuszenia
# odświeżenia cache na deploy. Był to jednak DRUGI, zbędny mechanizm bustujący
# HURTEM: każde wydanie zmieniało ścieżkę WSZYSTKICH statyków (nowy katalog),
# więc `immutable` + zmiana ścieżki kazały przeglądarkom pobrać ~305 KB gzip
# JS/CSS ponownie po każdym deployu, nawet gdy ani bajt JS/CSS się nie zmienił.
# Content-hash w nazwie pliku już gwarantuje bust dokładnie zmienionych plików,
# więc katalog jest statyczny:
COMPRESS_OUTPUT_DIR = "CACHE"

DBTEMPLATES_USE_REVERSION = True
DBTEMPLATES_USE_REVERSION_COMPARE = True

# Porównanie wersji (reversion-compare, strona „Historia" w adminie): klucze
# obce porównujemy po ID. Domyślnie biblioteka uznaje KAŻDE pole FK za
# zmienione, gdy w wersji zmieniło się cokolwiek (np. sam tytuł), i zalewa
# diff niezmienionymi słownikami.
REVERSION_COMPARE_FOREIGN_OBJECTS_AS_ID = True

# Nasza tabela django_template ma kilka wierszy (override'y frontendu), a admin
# rozwiazuje ~150 szablonow na strone. Bez tej flagi dbtemplates pytalby DB o
# kazda taka nazwe (pod DummyCache w dev = ~300 zapytan/strone). Loader trzyma
# w procesie zbior istniejacych nazw i omija DB dla reszty. Patrz
# django-dbtemplates-iplweb >= 4.4.0 (DBTEMPLATES_SKIP_UNKNOWN_NAMES).
DBTEMPLATES_SKIP_UNKNOWN_NAMES = True

DENORM_DISABLE_AUTOTIME_DURING_FLUSH = True
DENORM_AUTOTIME_FIELD_NAMES = [
    "ostatnio_zmieniony",
]

MAX_NO_AUTHORS_ON_BROWSE_JEDNOSTKA_PAGE = 500
"""
Maksymalna ilość autorów wyświetlanych w danej grupie na podstronie przeglądania danych jednostki. W przypadku
przekroczenia tej liczby, dana podgrupa autorów ("aktualni pracownicy","współpracowali kiedyś" itp) nie zostanie
wyświetlona.
"""

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

# django-import-export, używaj transakcji:
IMPORT_EXPORT_USE_TRANSACTIONS = True


#
# Konfiguracja LDAP
#

AUTH_LDAP_SERVER_URI = env("AUTH_LDAP_SERVER_URI")

if AUTH_LDAP_SERVER_URI:
    AUTH_LDAP_BIND_DN = env("AUTH_LDAP_BIND_DN")
    AUTH_LDAP_BIND_PASSWORD = env("AUTH_LDAP_BIND_PASSWORD")

    try:
        import ldap
    except ImportError as e:
        raise ImproperlyConfigured(
            f"""W pliku konfiguracyjnym zdefiniowano zmienną AUTH_LDAP_SERVER_URI,
        co wskazuje na chęć skorzystania z autoryzacji serwerem LDAP. Niestety, biblioteka `ldap` języka
        Python nie jest możliwa do zaimportowania. Upewnij się, ze zainstalowano pakiet `bpp-iplweb[ldap]`.
        Wyjątek przy imporcie: {e}
        """
        ) from e
    from django_auth_ldap.config import GroupOfNamesType, LDAPSearch

    AUTH_LDAP_USER_SEARCH = LDAPSearch(
        env("AUTH_LDAP_USER_SEARCH"),
        ldap.SCOPE_SUBTREE,
        env("AUTH_LDAP_USER_SEARCH_QUERY"),
    )

    # Set up the basic group parameters.
    AUTH_LDAP_GROUP_SEARCH = LDAPSearch(
        env("AUTH_LDAP_GROUP_SEARCH"),
        ldap.SCOPE_SUBTREE,
        "(objectClass=groupOfNames)",
    )
    AUTH_LDAP_GROUP_TYPE = GroupOfNamesType(name_attr="cn")

    AUTH_LDAP_GROUP_TYPE = GroupOfNamesType(name_attr="cn")

    # This is the default, but I like to be explicit.
    AUTH_LDAP_ALWAYS_UPDATE_USER = True

    # Use LDAP group membership to calculate group permissions.
    AUTH_LDAP_FIND_GROUP_PERMS = True

    # Cache distinguished names and group memberships for an hour to minimize
    # LDAP traffic.
    AUTH_LDAP_CACHE_TIMEOUT = 3600

    # Keep ModelBackend around for per-user permissions and maybe a local
    # superuser.
    AUTHENTICATION_BACKENDS = (
        "django_auth_ldap.backend.LDAPBackend",
        "django.contrib.auth.backends.ModelBackend",
    )

#
# Koniec konfiguracji LDAP
#

#
# Konfiguracja django-microsoft-auth (Office365)
#

MICROSOFT_AUTH_CLIENT_ID = env("MICROSOFT_AUTH_CLIENT_ID")

if MICROSOFT_AUTH_CLIENT_ID:
    try:
        import microsoft_auth  # noqa
    except ImportError as e:
        raise ImproperlyConfigured(
            dedent(
                f"""
                W pliku konfiguracyjnym zdefiniowano zmienną MICROSOFT_AUTH_CLIENT_ID,
                co wskazuje na chęć skorzystania z autoryzacji serwerem Microsoft (Office 365,
                Teams, etc). Niestety, biblioteka `microsoft_auth` języka Python nie jest
                możliwa do zaimportowania. Upewnij się, ze zainstalowano pakiet
                `django_microsoft_auth`. Wyjątek przy próbie importu: {e}"""
            )
        ) from e
    MICROSOFT_AUTH_CLIENT_SECRET = env("MICROSOFT_AUTH_CLIENT_SECRET")
    # Zalecany konkretny katalog Entra ID (GUID lub domena). Pusty ->
    # "common" (tryb wielokatalogowy): start nie jest blokowany, ale system
    # check bpp.W201 i komunikat dla superusera ostrzegają o konfiguracji.
    MICROSOFT_AUTH_TENANT_ID = normalize_microsoft_tenant_id(
        env("MICROSOFT_AUTH_TENANT_ID")
    )
    # Automatyczne wiązanie nowego konta Microsoft z istniejącym kontem BPP
    # z uprawnieniami / hasłem lokalnym po samym e-mailu — domyślnie wyłączone.
    MICROSOFT_AUTH_LINK_BY_EMAIL = env("MICROSOFT_AUTH_LINK_BY_EMAIL")
    # Tryb wielokatalogowy: domyślnie logują się wyłącznie konta Microsoft już
    # powiązane z BPP (bez wiązania po e-mailu i zakładania nowych kont).
    MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING = env(
        "MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING"
    )
    # Konto Microsoft bez skrzynki (token bez claimu ``email``): dopasuj je
    # po UPN (``preferred_username``), o ile ma postać adresu e-mail. Tylko
    # przy konkretnym katalogu (MICROSOFT_AUTH_TENANT_ID) — domyślnie wyłączone.
    MICROSOFT_AUTH_UPN_JAKO_EMAIL = env("MICROSOFT_AUTH_UPN_JAKO_EMAIL")
    MICROSOFT_AUTH_LOGIN_TYPE = "ma"
    MICROSOFT_AUTH_EXTRA_SCOPES = env("MICROSOFT_AUTH_EXTRA_SCOPES")

    # Zgodnie z dokumentacją z https://django-microsoft-auth.readthedocs.io/en/latest/usage.html,
    # wstaw microsoft_auth po contrib_sites.
    contrib_sites_index = INSTALLED_APPS.index("django.contrib.sites")
    INSTALLED_APPS = (
        INSTALLED_APPS[: contrib_sites_index + 1]
        + ["microsoft_auth"]
        + INSTALLED_APPS[contrib_sites_index + 1 :]
    )

    # Context processor removed - using MicrosoftAuthRedirect view instead
    # to avoid unnecessary network traffic on every page load

    AUTHENTICATION_BACKENDS = [
        "bpp.auth.microsoft.BppMicrosoftAuthenticationBackend",
        "django.contrib.auth.backends.ModelBackend",
    ]

    # Konfiguracja w urls.py doda microsoft_auth.urls do ścieżki jezeli wykryje
    # aplikację `microsoft_auth` w INSTALLED_APPS

    # password_policies pozostaje aktywne -- ConditionalPasswordChangeMiddleware
    # rozróżnia OAuth (Microsoft, ORCID) od logowania klasycznego i pomija
    # egzekwowanie polityki haseł dla użytkowników zalogowanych zewnętrznie.

# Konfiguracja logout redirect dla Microsoft Auth
# To jest URL, na który użytkownik zostanie przekierowany po wylogowaniu z Microsoft
# Musi być zarejestrowany w aplikacji Azure AD jako Reply URL
MICROSOFT_AUTH_LOGOUT_REDIRECT_URL = "/"

# Callback logowania Microsoft przekierowuje na ``next`` z podpisanego stanu;
# hook odrzuca adresy spoza tego hosta. Ustawienie jest nieszkodliwe, gdy
# biblioteka ``microsoft_auth`` nie jest używana.
MICROSOFT_AUTH_CALLBACK_HOOK = "bpp.auth.microsoft_hooks.bezpieczny_next"

#
# Koniec konfiguracji django-microsoft-auth
#

#
# Weryfikacja ilości backendów autoryzacyjnych.
#
# Zweryfikuj, ile backendów konfiguracyjnych jest skonfigurowanych. Jeżeli
# teoretycznie zbyt dużo, zwróć błąd:
#

if AUTH_LDAP_SERVER_URI and MICROSOFT_AUTH_CLIENT_ID:
    raise ImproperlyConfigured(
        """W pliku konfiguracyjnym jest określony zarówno parametry
    AUTH_LDAP_SERVER_URI jak i MICROSOFT_AUTH_CLIENT_ID. Na ten moment oprogramowanie BPP nie wie,
    co zrobić z listą backendów autoryzacyjnych. Skontaktuj się z autorem programu jeżeli potrzebujesz
    koniecznie obydwu, ewentualnie usuń tą linię z pliku konfiguracyjnego django_bpp/settings/base.py
    jeżeli faktycznie wiesz, co robisz. """
    )

#
# Koniec weryfikacji konfiguracji ilości backendów autoryzacyjnych
#

#
# ORCID authentication backend — always available, enabled per-Uczelnia
#
if "AUTHENTICATION_BACKENDS" not in dir():
    AUTHENTICATION_BACKENDS = [
        "django.contrib.auth.backends.ModelBackend",
    ]
AUTHENTICATION_BACKENDS = list(AUTHENTICATION_BACKENDS) + [
    "orcid_integration.backends.OrcidAuthenticationBackend",
]

#
# Konfiguracja logowania OpenID Connect (Keycloak) — opcjonalna i ADDYTYWNA.
#
# Aktywuje się TYLKO gdy w środowisku jest komplet DJANGO_BPP_OIDC_*_{CLIENT_ID,
# CLIENT_SECRET,ISSUER} (z prefiksem skrótu uczelni lub bez). Nie przejmuje
# strony logowania — dokłada się jako kolejna metoda obok hasła/Microsoft/ORCID.
# Backend jest DOPISYWANY do listy (ModelBackend zostaje → logowanie hasłem
# działa równolegle).
#
from oidc_integration.conf import (  # noqa: E402
    discover_oidc_config,
    fetch_well_known_endpoints,
)

_OIDC_CONFIG = discover_oidc_config()
OIDC_LOGIN_ENABLED = _OIDC_CONFIG is not None
OIDC_LOGIN_SKROT = (_OIDC_CONFIG or {}).get("skrot") or ""

# App zawsze zainstalowany — model/tabela OIDCIdentity muszą istnieć
# niezależnie od env (routing i backend zostają warunkowe po _OIDC_CONFIG).
if "oidc_integration" not in INSTALLED_APPS:
    INSTALLED_APPS = list(INSTALLED_APPS) + ["oidc_integration"]

# Defaulty bezpieczne również dla instalacji bez OIDC.
OIDC_REQUIRE_EMAIL_VERIFIED = (_OIDC_CONFIG or {}).get("require_email_verified", True)
OIDC_GRACE_BIND_ENABLED = (_OIDC_CONFIG or {}).get("grace_bind", False)
# Domeny, dla których adres z instytucjonalnego claimu (`mail`) jest wiarygodny
# bez oglądania się na `email_verified` — ten flag dotyczy claimu `email`, a ten
# w realmach LDAP-owych bywa adresem PRYWATNYM (patrz a2124bf34). Pusta lista =
# bramka wyłączona, zachowanie jak dotąd.
OIDC_TRUSTED_EMAIL_DOMAINS = (_OIDC_CONFIG or {}).get("trusted_email_domains", ())
# Pozwól grace-bindowi związać konto Z UPRAWNIENIAMI (is_staff/superuser, grupy,
# uprawnienia, token PBN, hasło lokalne). Działa WYŁĄCZNIE dla adresu zaufanego
# po domenie — sam ten flag, bez OIDC_TRUSTED_EMAIL_DOMAINS, jest no-opem
# (blokada wzajemna, żeby nie dało się tego otworzyć przez przypadek).
OIDC_GRACE_BIND_PRIVILEGED = (_OIDC_CONFIG or {}).get("grace_bind_privileged", False)

if _OIDC_CONFIG:
    OIDC_OP_ISSUER = _OIDC_CONFIG["issuer"]

    OIDC_RP_CLIENT_ID = _OIDC_CONFIG["client_id"]
    OIDC_RP_CLIENT_SECRET = _OIDC_CONFIG["client_secret"]

    # Źródła claimów (konfigurowalne env-em, default mail-first / username z
    # preferred_username) — czytane przez BppOIDCBackend.
    OIDC_EMAIL_CLAIMS = _OIDC_CONFIG["email_claims"]
    OIDC_USERNAME_CLAIMS = _OIDC_CONFIG["username_claims"]

    # Endpointy: preferuj .well-known (źródło prawdy serwera), z fallbackiem na
    # konwencję Keycloaka gdy IdP nieosiągalny przy starcie.
    _oidc_endpoints = (
        fetch_well_known_endpoints(_OIDC_CONFIG["issuer"]) or _OIDC_CONFIG["endpoints"]
    )
    OIDC_OP_AUTHORIZATION_ENDPOINT = _oidc_endpoints["authorization"]
    OIDC_OP_TOKEN_ENDPOINT = _oidc_endpoints["token"]
    OIDC_OP_USER_ENDPOINT = _oidc_endpoints.get("userinfo", "")
    OIDC_OP_JWKS_ENDPOINT = _oidc_endpoints["jwks"]
    # end_session: wylogowanie z Keycloaka (RP-Initiated Logout).
    OIDC_OP_LOGOUT_ENDPOINT = _oidc_endpoints.get("end_session", "")
    OIDC_OP_LOGOUT_URL_METHOD = "oidc_integration.logout.build_provider_logout_url"

    # Panel konta Keycloaka (Account Console) — konwencja {issuer}/account.
    # Tam użytkownik OIDC zmienia hasło; w BPP nie ma takiej możliwości, więc
    # SmartPasswordChangeView kieruje go pod ten URL zamiast formularza BPP.
    OIDC_ACCOUNT_CONSOLE_URL = _OIDC_CONFIG["issuer"].rstrip("/") + "/account"

    # Keycloak podpisuje id_token RS256; scope email konieczny do auto-create.
    OIDC_RP_SIGN_ALGO = "RS256"
    OIDC_RP_SCOPES = "openid email profile"
    OIDC_CREATE_USER = True
    # Zapamiętaj id_token w sesji — potrzebny jako id_token_hint przy logout.
    OIDC_STORE_ID_TOKEN = True
    # Limit czasu (połączenie, odczyt) żądań do IdP z callbacku (token,
    # userinfo, JWKS). Callback jest dostępny dla anonima; domyślne None
    # w mozilla-django-oidc pozwala zawieszonemu IdP trzymać worker bez końca.
    OIDC_TIMEOUT = (5, 15)

    AUTHENTICATION_BACKENDS = list(AUTHENTICATION_BACKENDS) + [
        "oidc_integration.backends.BppOIDCBackend",
    ]

#
# Koniec konfiguracji OpenID Connect
#

#
# django-axes — ochrona przed zgadywaniem hasła (brute-force / credential stuffing)
#
# AxesStandaloneBackend NIE uwierzytelnia sam — tylko sprawdza, czy dana próba
# nie jest już zablokowana, i musi stać PIERWSZY na liście, żeby zawetować
# zablokowane logowanie zanim trafi ono do LDAP / Microsoft / ORCID / Model.
# (Używamy "Standalone", bo własne backendy zostają — w przeciwieństwie do
# AxesBackend, który zastąpiłby uwierzytelnianie ModelBackendem.)
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
] + list(AUTHENTICATION_BACKENDS)

# Polityka lockoutu (PCI-DSS 8.3.4: ≤10 prób, blokada ≥30 min):
AXES_FAILURE_LIMIT = 10  # 10 nieudanych prób...
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]  # ...na parę (login, IP)
AXES_COOLOFF_TIME = timedelta(hours=1)  # auto-odblokowanie po godzinie
AXES_RESET_ON_SUCCESS = True  # udane logowanie zeruje licznik nieudanych prób
AXES_ENABLE_ADMIN = True  # podgląd/odblokowanie prób z panelu admina
# Bez tego axes zwraca gołe HttpResponse z jednym zdaniem (biała strona, bez
# nawigacji) — dla użytkownika nieodróżnialne od awarii serwera. Szablon
# renderuje się w layoucie BPP; kontekst od axes: failure_limit, username,
# cooloff_time (ISO8601), cooloff_timedelta.
AXES_LOCKOUT_TEMPLATE = "axes_lockout.html"
# UWAGA: AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT zostaje na domyślnym
# True — każda próba logowania W TRAKCIE blokady odświeża attempt_time, więc
# cooloff liczy się od OSTATNIEJ próby, nie od pierwszej. Uparte klikanie
# "Zaloguj" nie odblokuje konta nigdy; szablon lockoutu mówi o tym wprost.
# IP klienta zza nginx: bierzemy OSTATNI wpis X-Forwarded-For (doklejony przez
# nginx z $remote_addr = realny klient, niefalsyfikowalny). Bez tego axes użyłby
# REMOTE_ADDR = IP nginxa i komponent (ip_address) lockoutu zlałby się do jednej
# wartości dla wszystkich. Patrz django_bpp/client_ip.py.
AXES_CLIENT_IP_CALLABLE = "django_bpp.client_ip.get_client_ip"
# Ile proxy przed Django dokleja wpis do X-Forwarded-For (IP klienta = N-ty
# wpis od prawej). Domyślnie 1 (nginx z bpp-deploy jest brzegiem). Większa
# wartość tylko gdy przed nginx stoi kolejne proxy, które samo dokleja
# $remote_addr — inaczej klient wybiera sobie IP.
BPP_TRUSTED_PROXY_COUNT = env("DJANGO_BPP_TRUSTED_PROXY_COUNT")
# Handler bazodanowy (domyślny) działa jednolicie w dev/test/prod; cache handler
# byłby no-op pod DummyCache (dev/test). Tabela AccessAttempt daje wgląd w adminie.
#
# Blokujemy po KOMBINACJI (login + IP), nie po samym loginie — twardy lockout
# konta jest wektorem DoS (atakujący celowo blokuje ofiarę złym hasłem; NIST
# SP 800-63B przed tym ostrzega). Atakującemu z jednego IP zostaje ~10 prób na
# godzinę na konto — grubo poniżej pułapu NIST (100/h), a ofiara nie traci
# dostępu globalnie: wystarczy, że zaloguje się z innej sieci.
#

#
# Konfiguracja serwera pocztowego
#
EMAIL_CONFIG = env.email("EMAIL_URL")
vars().update(EMAIL_CONFIG)
SERVER_EMAIL = env("SERVER_EMAIL")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")
# Dokąd idą odpowiedzi na maile z BPP, gdy nadawca to skrzynka, której nikt nie
# czyta (``bpp.poczta.SMTPUczelniBackend``). Puste: odpowiedź do nadawcy.
EMAIL_REPLY_TO = env.str("EMAIL_REPLY_TO", default="").strip()

# Per uczelnia (FD#672): DEFAULT_FROM_EMAIL_<SKROT>, SERVER_EMAIL_<SKROT>,
# EMAIL_URL_<SKROT> — patrz ``bpp.poczta`` i ``django_bpp.poczta_env``.
POCZTA_UCZELNI = poczta_uczelni_z_env(os.environ)
if EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":  # noqa: F821
    # Ten sam backend SMTP, ale umie wysłać przez serwer uczelni (FD#672).
    EMAIL_BACKEND = "bpp.poczta.SMTPUczelniBackend"

#
# Koniec konfiguracji serwera pocztowego
#

#
# Konta administratorów i managerów
#

ADMINS = getaddresses([env("ADMINS")])
MANAGERS = ADMINS

#
# Koniec konfiguracji kont administratora i managera
#

#
# django-easy-audit
#

#
# Uwaga: domyślnie easy-audit NIE jest włączony. Włącza go dopiero
# konfiguracja produkcyjna za pomocą poniższego kodu:
#
# INSTALLED_APPS.append("easyaudit")  # noqa
# MIDDLEWARE.append(  # noqa
#     "easyaudit.middleware.easyaudit.EasyAuditMiddleware",
# )
DJANGO_EASY_AUDIT_PROPAGATE_EXCEPTIONS = True

DJANGO_EASY_AUDIT_WATCH_REQUEST_EVENTS = False
DJANGO_EASY_AUDIT_ADMIN_SHOW_REQUEST_EVENTS = False
DJANGO_EASY_AUDIT_READONLY_EVENTS = True
# Backend zapisu maskujący pola EncryptedTextField (sekrety integracji)
# w ``changed_fields`` i ``object_json_repr`` — patrz bpp/easyaudit_shim.py.
DJANGO_EASY_AUDIT_LOGGING_BACKEND = "bpp.easyaudit_shim.BackendMaskujacySekrety"
DJANGO_EASY_AUDIT_CRUD_DIFFERENCE_CALLBACKS = [
    "bpp.util.dont_log_anonymous_crud_events"
]
DJANGO_EASY_AUDIT_REGISTERED_CLASSES = [
    "zglos_publikacje.Zgloszenie_Publikacji",
    "bpp.Wydawnictwo_Zwarte",
    "bpp.Wydawnictwo_Ciagle",
    "bpp.Wydawnictwo_Zwarte_Streszczenie",
    "bpp.Wydawnictwo_Ciagle_Streszczenie",
    "bpp.Patent",
    "bpp.Praca_Doktorska",
    "bpp.Praca_Habilitacyjna",
    "bpp.Autor",
    "bpp.Autor_Jednostka",
    "bpp.Autor_Dyscyplina",
    "bpp.Jednostka",
    "bpp.Uczelnia",
    "bpp.Zrodlo",
    "bpp.Jezyk",
    "bpp.Charakter_Formalny",
    "bpp.Typ_Odpowiedzialnosci",
    "bpp.Dyscyplina_Naukowa",
]

#
# Koniec django-easy-audit
#


SILENCED_SYSTEM_CHECKS.append("admin.E117")

# NOTE: BPP used to override ``dynamic_admin_columns`` migrations via
# ``MIGRATION_MODULES`` because the package's old ``0001_initial`` ran a
# plain ``CreateModel`` that collided with the ``dynamic_columns_*``
# tables every BPP database already carries (legacy in-tree app +
# baseline-loaded test DBs). Since django-dynamic-admin-columns 0.5.0
# that migration is idempotent (creates the tables only when absent,
# via the schema editor so the user FK resolves through
# ``AUTH_USER_MODEL``), so the override is no longer needed and BPP
# consumes the package's migrations directly. Schema-level work for the
# legacy per-user upgrade still lives in
# ``bpp.0416_rename_dynamic_columns_to_admin``.

DYNAMIC_ADMIN_COLUMNS_ALLOWED_IMPORT_PATHS = [
    "bpp.admin.wydawnictwo_ciagle",
    "bpp.admin.wydawnictwo_zwarte",
    "bpp.admin.autor",
]

DYNAMIC_ADMIN_COLUMNS_FORBIDDEN_COLUMN_NAMES = [
    ".*_cache$",
    ".*_sort$",
    "search_index",
    "legacy_data",
    "slug",
    "^cached_.*",
]

#
# Widoczność opcji "Oświadczenie KEN"
#

BPP_POKAZUJ_OSWIADCZENIE_KEN = env("DJANGO_BPP_POKAZUJ_OSWIADCZENIE_KEN")

#
# Dodanie modułów w namespace 'bpp_plugins' do INSTALLED_APPS
#


try:
    import bpp_plugins

    INSTALL_PLUGINS = True
except ImportError:
    INSTALL_PLUGINS = False

if INSTALL_PLUGINS:

    def iter_namespace(ns_pkg):
        return pkgutil.iter_modules(ns_pkg.__path__, ns_pkg.__name__ + ".")

    DISCOVERED_PLUGINS = [name for finder, name, ispkg in iter_namespace(bpp_plugins)]

    if DISCOVERED_PLUGINS:
        logger.info(
            "Znaleziono i aktywowano następujące pluginy BPP: %s", DISCOVERED_PLUGINS
        )

    [INSTALLED_APPS.append(x) for x in DISCOVERED_PLUGINS]

#
# TinyMCE
#
TINYMCE_DEFAULT_CONFIG = {
    "height": "320px",
    "width": "780px",
    "promotion": False,
    # TinyMCE 7 bez klucza licencyjnego działa w trybie ewaluacyjnym
    # i ostrzega w konsoli -- korzystamy z licencji open source (GPL).
    "license_key": "gpl",
    "menubar": "file edit view insert format tools table help",
    # Od TinyMCE 6 "paste" i "print" są w rdzeniu edytora (nie ma ich
    # jako wtyczek), a "spellchecker" usunięto -- przeglądarki mają własny.
    "plugins": "advlist autolink lists link image charmap preview anchor "
    "searchreplace visualblocks code fullscreen insertdatetime media table "
    "help wordcount",
    "browser_spellcheck": True,
    "toolbar": "undo redo | bold italic underline strikethrough | fontfamily "
    "fontsize blocks | alignleft aligncenter alignright alignjustify | "
    "outdent indent | numlist bullist | forecolor backcolor removeformat | "
    "charmap | fullscreen preview print | image media link anchor | code",
}

#
# django-static-sitemaps
# Przy kilku uczelniach każda ma własną mapę w swojej domenie
# (django_bpp.mapy_strony). DJANGO_BPP_ENABLE_SITEMAPS=False wyłącza mapy.
#

ENABLE_SITEMAPS = env("DJANGO_BPP_ENABLE_SITEMAPS", default=True, cast=bool)

if ENABLE_SITEMAPS:
    STATICSITEMAPS_ROOT_SITEMAP = "django_bpp.sitemaps.django_bpp_sitemaps"
    STATICSITEMAPS_REFRESH_AFTER = 24 * 60
    # Katalog (STATIC_ROOT) zna SitemapStorage, a ROOT_DIR musi być pusty:
    # static_sitemaps dokleja go też do nazwy pliku, a Django (od 4.2.14)
    # odrzuca w Storage.save() nazwy bezwzględne i zawierające "..".
    STATICSITEMAPS_STORAGE = "django_bpp.storage.SitemapStorage"
    STATICSITEMAPS_ROOT_DIR = ""
    # Bez tego indeks linkuje pliki przez http:// (adresy w samych plikach
    # są już https -- patrz BppSitemap.protocol).
    STATICSITEMAPS_FORCE_PROTOCOL = "https"
else:
    if "static_sitemaps" in INSTALLED_APPS:
        INSTALLED_APPS.remove("static_sitemaps")

#
# "Audyt" bezpieczeństwa
#

CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = True

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = True

LANGUAGE_COOKIE_SECURE = True
# Wybór języka (FD 669) pamiętamy rok — domyślnie ciasteczko sesyjne.
LANGUAGE_COOKIE_AGE = 365 * 24 * 60 * 60

X_FRAME_OPTIONS = "SAMEORIGIN"

# Content-Security-Policy (django_bpp.csp.ContentSecurityPolicyMiddleware).
# Domyślnie WŁĄCZONE w trybie Report-Only — przeglądarka tylko raportuje
# naruszenia, niczego nie blokuje. Pusta polityka = domyślna z django_bpp.csp.
BPP_CSP_ENABLED = env("DJANGO_BPP_CSP_ENABLED")
BPP_CSP_REPORT_ONLY = env("DJANGO_BPP_CSP_REPORT_ONLY")
BPP_CSP_POLICY = env("DJANGO_BPP_CSP_POLICY")
BPP_CSP_REPORT_URI = env("DJANGO_BPP_CSP_REPORT_URI")
# Druga, ostra polityka (script-src bez 'unsafe-inline'/'unsafe-eval'), zawsze
# Report-Only, dla części odpowiedzi (osobny, niższy odsetek dla panelu
# administracyjnego) — raporty do
# BPP_CSP_REPORT_URI albo do GlitchTip z SENTRY_CLIENT_DSN.
BPP_CSP_OSTRA_RAPORTUJ = env("DJANGO_BPP_CSP_OSTRA_RAPORTUJ")
BPP_CSP_RAPORT_PROCENT = env("DJANGO_BPP_CSP_RAPORT_PROCENT")
BPP_CSP_RAPORT_PROCENT_ADMIN = env("DJANGO_BPP_CSP_RAPORT_PROCENT_ADMIN")
BPP_CSP_OSTRA_POMIJAJ_PREFIKSY = env("DJANGO_BPP_CSP_OSTRA_POMIJAJ_PREFIKSY")
BPP_CSP_PREFIKSY_ADMINA = env("DJANGO_BPP_CSP_PREFIKSY_ADMINA")

DATA_UPLOAD_MAX_NUMBER_FIELDS = 5000

# Twardy, parse-time limit liczby plików na jedno żądanie (Django default to
# 100). Jedyny formularz w BPP przyjmujący wiele plików naraz to kreator
# zgłaszania publikacji (MultipleFileField, max 5 plików); reszta wgrywa
# pojedyncze pliki. Ustawiamy 10 (margines nad 5) — Django odrzuca nadmiar
# już przy parsowaniu multiparta, zanim pliki wylądują w /tmp, ograniczając
# anonimowy DoS przez masowe uploady. Twardy cap na bajty daje nginx
# (client_max_body_size).
DATA_UPLOAD_MAX_NUMBER_FILES = 10

# django-formdefaults: pozwól wszystkim staff-userom edytować systemowe
# wartości domyślne formularzy (domyślnie pakiet wpuszcza tylko superuserów).
FORMDEFAULTS_CAN_EDIT_SYSTEM_WIDE = "bpp.formdefaults_perms.can_edit_system_wide"

DJANGO_BPP_SKROT_WYDZIALU_W_NAZWIE_JEDNOSTKI = env(
    "DJANGO_BPP_SKROT_WYDZIALU_W_NAZWIE_JEDNOSTKI"
)

# polish-inflection: słowo spoza słownika SGJP → passthrough (nie błąd renderu)
POLISH_INFLECTION_STRICT = False

# Nazwy, których polish-inflection nie odmieni: obce słowo i literówka
# w nazwie z pakietu zewnętrznego. Błędy odmiany zwykłych polskich nazw
# poprawiamy w polish-inflection, nie tutaj.
_BIERNIK_WYJATKI = {
    "Ignorowany Scientist (PBN)": "Ignorowanego Scientista (PBN)",
    "Wartość domyslna dla pola formularza": "Wartość domyślną dla pola formularza",
}
POLISH_INFLECTION_PHRASE_OVERRIDES = {
    (fraza, "biernik"): forma for fraza, forma in _BIERNIK_WYJATKI.items()
}

#
# Po zalogowaniu się do PBN ustalamy, że token jest ważny [TYLE] godzin
#

PBN_TOKEN_HOURS_GRACE_TIME = 24

# „Uzgodnij z PBN”: po tylu godzinach od pobrania dane z PBN uznajemy za
# stare — ekran ostrzega i wskazuje, jak je odświeżyć (uruchomić wolno).
PBN_UZGADNIANIE_DANE_AKTUALNE_GODZIN = 24
# Ile zapytań do PBN naraz przy pobieraniu danych do uzgadniania (jak
# „Pobieranie danych z PBN”: 8 wątków).
PBN_UZGADNIANIE_WATKI = 8

#
# Ograniczanie eksportu z Admina
#

BPP_MAX_ALLOWED_EXPORT_ITEMS = env("DJANGO_BPP_MAX_ALLOWED_EXPORT_ITEMS")

#
# Pagination configuration for dj_pagination
#
# This controls how many page numbers are shown around the current page
# With WINDOW=2, it shows: first ... [current-2] [current-1] current [current+1] [current+2] ... last
# This results in maximum 8 elements in the pagination
PAGINATION_DEFAULT_WINDOW = 2
PAGINATION_DEFAULT_MARGIN = 1

#
#
#

DJANGO_BPP_ENABLE_TEST_CONFIGURATION = env("DJANGO_BPP_ENABLE_TEST_CONFIGURATION")
# DJANGO_BPP_ENABLE_TEST_CONFIGURATION = True


#
# ROLLBAR settings
#

# pyrollbar dopasowuje pola po nazwie klucza (case-insensitive) NA DOWOLNYM
# POZIOMIE ZAGNIEŻDŻENIA: matcher jest budowany jako `type="suffix"` nad
# ŚCIEŻKĄ klucza, więc wpis trafia w każdy klucz o tej nazwie, gdziekolwiek
# w payloadzie. (Poprzedni komentarz twierdził tu „NIE po sufiksie" — to była
# nieprawda i to ona doprowadziła do zamazywania CAŁYCH tracebacków przez
# niewinnie wyglądający wpis "code"; patrz bpp.rollbar_config.)
#
# Podana lista PODMIENIA domyślną listę pyrollbara, więc odtwarzamy tu jego
# domyślny zestaw i DOKŁADAMY sekrety OAuth/MCP i PBN: DOT oznacza jako
# wrażliwe tylko password/client_secret, a Rollbar bez tej listy wysłałby
# aktywny refresh_token / code / code_verifier / token przy nieoczekiwanym 500
# na /o/token/ czy /o/revoke_token/.
#
# UWAGA: ta lista zasila TAKŻE `ScrubUrlTransform`
# (`params_to_scrub=SETTINGS["scrub_fields"]`), czyszczący parametry w query
# stringach. Zdjęcie czegoś stąd rozbraja — dla tego pola — również czyszczenie
# URL-i, i to WSZĘDZIE (ten transform skanuje każdy string, nie tylko klucz
# "url"). Dlatego usunięcie "code" wymagało dołożenia własnego
# `ScrubUrlTransform` w bpp.rollbar_config.
ROLLBAR_SCRUB_FIELDS = [
    # domyślne pyrollbara (zachowujemy — nasza lista je nadpisuje):
    "pw",
    "passwd",
    "password",
    "secret",
    "confirm_password",
    "confirmPassword",
    "password_confirmation",
    "passwordConfirmation",
    "access_token",
    "accessToken",
    "auth",
    "authentication",
    "authorization",
    # sekrety OAuth/MCP (dokładne nazwy pól — exact match):
    "token",
    "refresh_token",
    "refreshToken",
    # UWAGA: "code" celowo NIE jest tutaj. pyrollbar trzyma pod tą nazwą także
    # LINIĘ KODU ŹRÓDŁOWEGO każdej ramki tracebacku, a dopasowanie idzie po
    # sufiksie ścieżki klucza — więc wpis na tej liście zamazywał wszystkie
    # tracebacki na "****". Kod autoryzacyjny OAuth zamazuje zamiast tego
    # bpp.rollbar_config.ScrubKoduAutoryzacyjnego, który pomija ramki stosu.
    "code_verifier",
    "codeVerifier",
    "client_secret",
    "clientSecret",
    "secret_key",
    "api_key",
    # sekrety PBN / nagłówki uwierzytelniające (defense-in-depth, #4/#5):
    "user_token",
    "app_token",
    "x-user-token",
    "x-app-token",
    "cookie",
    "set-cookie",
    "pbn_token",
    # tokeny sesji/formularzy i jednorazowe:
    "csrfmiddlewaretoken",
    "sessionid",
    "ott",
    # sekrety integracji trzymane w modelu Uczelnia:
    "pbn_app_token",
    "orcid_client_secret",
    "dspace_api_password",
    "clarivate_password",
    # hasło do zaszyfrowanego pliku Excel w imporcie POLON/absencji (pole
    # formularza ``haslo_do_pliku`` + zmienna lokalna ``haslo`` w ramkach):
    "haslo_do_pliku",
    "haslo",
    # formularze haseł Django (zmiana, reset, ustawienie w adminie) i podpis
    # z linku resetu hasła (zmienne ramek przy wysyłce maila):
    "old_password",
    "new_password1",
    "new_password2",
    "password1",
    "password2",
    "signature",
]

ROLLBAR = {
    "access_token": env("ROLLBAR_ACCESS_TOKEN"),
    "environment": "development",
    "code_version": VERSION,
    "root": BASE_DIR,
    "scrub_fields": ROLLBAR_SCRUB_FIELDS,
    "ignorable_404_urls": (
        re.compile(r"/favicon\.ico"),
        re.compile(r".*\{\{\s*clickURL\s*\}\}$"),
    ),
    "exception_level_filters": zbuduj_exception_level_filters(
        ignoruj_bledy_uwierzytelniania_smtp=env(
            "DJANGO_BPP_ROLLBAR_IGNORE_SMTP_AUTH_ERRORS"
        ),
    ),
}

#
# Sentry / GlitchTip — inicjalizacja w bpp.sentry_config.configure_sentry()
# (z BppConfig.ready, obok Rollbara), TYLKO gdy SENTRY_DSN jest niepusty.
# Oba backendy mogą działać równolegle; zgłoszenia z kodu idą przez
# bpp.zglaszanie_bledow do każdego skonfigurowanego.
#
SENTRY_DSN = env("SENTRY_DSN")
SENTRY_CLIENT_DSN = env("SENTRY_CLIENT_DSN")
# production.py przelicza to ponownie po ustawieniu środowiska Rollbara.
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT") or ROLLBAR["environment"]
SENTRY_TRACES_SAMPLE_RATE = env("SENTRY_TRACES_SAMPLE_RATE")
SENTRY_SEND_DEFAULT_PII = env("SENTRY_SEND_DEFAULT_PII")

# Publiczny token klienta (post_client_item) do frontendowego Rollbara.
# INNY niż sekretny ROLLBAR["access_token"] (post_server_item) — ten można
# bezpiecznie renderować w przeglądarce. Pusty = front-end Rollbar wyłączony.
ROLLBAR_CLIENT_ACCESS_TOKEN = env("ROLLBAR_CLIENT_ACCESS_TOKEN")

DYNAMIC_FILTER_COUNTS_ENABLE = env("DYNAMIC_FILTER_COUNTS_ENABLE")

# =============================================================================
# LOGGING CONFIGURATION
# =============================================================================

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        # Format z timestampem - dla wszystkiego co nie pochodzi z pbn_import.
        # Korelacja logów między workerami w produkcji wymaga timestampu w
        # samym logu, nie tylko z systemd/celery (które dorzuca swój dopiero
        # przy stdout, ale nie do plików ani Rollbara).
        "default": {
            "format": ("[%(asctime)s] [%(levelname)s] %(name)s: %(message)s"),
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
        "pbn_import": {
            # Format użytkownika końcowego — bez timestampu, bo pbn_import
            # piszący do konsoli przy interaktywnym imporcie ma być czytelny.
            "format": "[%(levelname)s] %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "formatter": "default",
        },
        "pbn_import_console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "formatter": "pbn_import",
        },
        # Sends ERROR+ records to Rollbar through the already initialized
        # rollbar module (bpp.rollbar_config.configure_rollbar() in
        # BppConfig.ready); no token here. Attached only to loggers whose
        # errors have no other path to Rollbar (see denorm_queue below).
        "rollbar": {
            "class": "rollbar.logger.RollbarHandler",
            "level": "ERROR",
        },
        # Odpowiednik handlera "rollbar" dla Sentry/GlitchTip. Bez SENTRY_DSN
        # (sentry_sdk nie zainicjalizowany) nic nie wysyła. Podpinany do tych
        # samych loggerów co "rollbar" — patrz bpp.sentry_config.
        "sentry": {
            "class": "sentry_sdk.integrations.logging.EventHandler",
            "level": "ERROR",
        },
    },
    "loggers": {
        # Eventy bezpieczeństwa Django (DisallowedHost, SuspiciousOperation,
        # bad CSRF token, etc.) - widoczne na WARNING+
        "django.security": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # 4xx i 5xx z requests - WARNING bo INFO byłby spamem.
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # Celery workery - retry, ack, errors. INFO to dobry kompromis.
        "celery": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        # pbn_import - format bez timestampu (UI-style)
        "pbn_import": {
            "handlers": ["pbn_import_console"],
            "level": "INFO",
            "propagate": False,
        },
        # Logger dla pbn_api - WARNING+ na konsolę. W szczególności
        # `_check_error_response` w transport.py loguje pełne body
        # i headers przy odpowiedziach >= 400, co jest kluczowe przy
        # diagnostyce błędów typu „400 Bad Request" bez czytelnego body.
        "pbn_api": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # Czasy odczytu PDF: GROBID i dociąganie danych z CrossRef/PBN
        # (importer publikacji, „Zgłoś publikację”) — jedna linia na plik.
        "odczyt_pdf": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        # Czekanie na połączenie z puli (appserver) — jedna linia na minutę,
        # tylko gdy ktoś czekał.
        "django_bpp.pomiar_puli": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        # OIDC (Keycloak). Domyślnie WARNING — zwykła praca milczy. Diagnostyka
        # claimów realmu (`_log_claims_debug` w backends.py zrzuca KAŻDY klucz
        # i wartość) wymaga opt-in: ustaw DJANGO_BPP_OIDC_DEBUG_CLAIMS=1 i zaloguj
        # się przez Keycloaka, żeby zobaczyć faktyczne nazwy claimów na stderr.
        # ⚠️ DEBUG loguje też wartości (adresy e-mail, login) — włączaj tylko
        # do diagnostyki, nie zostawiaj na produkcji.
        "oidc_integration": {
            "handlers": ["console"],
            "level": (
                "DEBUG"
                if os.getenv("DJANGO_BPP_OIDC_DEBUG_CLAIMS") == "1"
                else "WARNING"
            ),
            # propagate=True (inaczej niż sąsiednie loggery): root nie ma tu
            # własnego handlera, więc propagacja nie dubluje wyjścia, a pozwala
            # pytestowemu `caplog` (łapie na rootcie) widzieć zrzut claimów.
            "propagate": True,
        },
        # WeasyPrint. Loguje na INFO postęp renderowania („Step 1..7") przez
        # logger-dziecko `weasyprint.progress`. Problem: `weasyprint/html.py`
        # buduje trzy wbudowane arkusze user-agent (html5_ua, html5_ua_form,
        # html5_ph) przez `CSS(string=...)` na poziomie MODUŁU, więc sam import
        # — bez generowania jakiegokolwiek PDF-a — sypie 3× „Step 2 - Fetching
        # and parsing CSS - CSS string" („CSS string" to fallback `%s`, gdy
        # arkusz nie ma ani pliku, ani URL-a). Razy każdy proces importujący
        # weasyprint (worker gunicorna, celery, beat, denorm-queue, a przy
        # runserverze jeszcze ×2 przez autoreload) daje to spam przy starcie.
        # `weasyprint/logger.py` wiesza NullHandler tylko na `weasyprint`, NIE
        # na `weasyprint.progress`, więc rekordy szły dotąd do roota (handler
        # na INFO ustawiany przez Celery/gunicorna).
        # WARNING na rodzicu wycisza też `.progress`, a zostawia to, co realnie
        # przydatne: nieosiągalne obrazki/fonty i błędy składni CSS.
        "weasyprint": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # denorm_queue daemon (the LISTEN/NOTIFY -> Celery bridge). It is a
        # plain management command, not a Celery task or a request, so its
        # errors reach Rollbar/Sentry only through these handlers. It
        # reconnects on its own after a database restart and only WARNs; it
        # logs an ERROR when
        # the database stays unreachable longer than DENORM_QUEUE_OUTAGE_GRACE
        # (django-denorm-iplweb, default 15 min), then every
        # DENORM_QUEUE_OUTAGE_REPEAT (default 30 min).
        "denorm.management.commands.denorm_queue": {
            "handlers": ["console", "rollbar", "sentry"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

#
# Cacheops nawet na staging serwerze wymaga tych ustawień, bo potrafi łączyć
# się z redisem nawet, gdy generalna konfiguracja jest nie ustawiona
#

CACHEOPS_REDIS = {
    "host": REDIS_HOST,  # redis-server is on same machine
    "port": REDIS_PORT,  # default redis port
    "db": env("DJANGO_BPP_REDIS_DB_CACHEOPS"),
    "password": REDIS_PASSWORD,
    # 'socket_timeout': 3,   # connection timeout in seconds, optional
    # 'unix_socket_path': '' # replaces host and port
}

#
# Django-Constance - dynamiczne ustawienia techniczne
#
CONSTANCE_BACKEND = "constance.backends.database.DatabaseBackend"
CONSTANCE_DATABASE_CACHE_BACKEND = "constance_cache"

# Ustawienia per-uczelnia przeniesione do modelu Uczelnia:
# UZYWAJ_PUNKTACJI_WEWNETRZNEJ, POKAZUJ_INDEX_COPERNICUS, POKAZUJ_PUNKTACJA_SNIP,
# POKAZUJ_OSWIADCZENIE_KEN, SKROT_WYDZIALU_W_NAZWIE_JEDNOSTKI,
# UCZELNIA_UZYWA_WYDZIALOW, GOOGLE_ANALYTICS_PROPERTY_ID,
# GOOGLE_VERIFICATION_CODE, WYDRUK_MARGINES_*
# Puste CONSTANCE_CONFIG zachowane dla backward compat z django-constance.
CONSTANCE_CONFIG = {}
CONSTANCE_CONFIG_FIELDSETS = {}

#
# django-oauth-toolkit (DOT) — Authorization Server dla serwera MCP (`/o/`).
# NIE dodawaj `ALLOWED_GRANT_TYPES` — taki klucz nie istnieje w DOT i
# zostałby po cichu zignorowany. Granty kontroluje DCR (Task 6/7) i atrybut
# `Application.authorization_grant_type`.
#
OAUTH2_PROVIDER = {
    "PKCE_REQUIRED": True,
    # RFC 9700: tylko PKCE S256 (``plain`` odrzucane) — zgodnie z metadanymi
    # ``code_challenge_methods_supported`` w ``oauth_mcp.views_metadata``.
    "COMPLIANT_BCP_RFC9700_PKCE_METHOD": True,
    # RFC 9700 / RFC 6750 §5.3: token dostępu NIE w query stringu — tylko
    # nagłówek ``Authorization: Bearer``.
    "COMPLIANT_BCP_RFC9700_ACCESS_TOKEN_TRANSPORT": True,
    "DEFAULT_SCOPES": ["read"],
    # ``write`` daje tylko /api/v1/redakcja/ (tworzenie i poprawianie prac),
    # i to wyłącznie redaktorom — patrz ``api_v1.redakcja.uprawnienia``.
    # Reszta API zostaje tylko do odczytu także z tym zakresem
    # (``oauth_mcp.middleware.ApiReadOnlyForBearerMiddleware``).
    "SCOPES": {
        "read": "Odczyt danych BPP w Twoim imieniu",
        "write": "Tworzenie i poprawianie rekordów prac w Twoim imieniu "
        "(tylko gdy masz uprawnienia redaktora)",
    },
    "ROTATE_REFRESH_TOKEN": True,
    "ACCESS_TOKEN_EXPIRE_SECONDS": 60 * 30,  # 30 min
    "REFRESH_TOKEN_EXPIRE_SECONDS": 60 * 60 * 24 * 7,  # 7 dni (NIE None!)
    # RFC 8707: klient MCP zgodny ze spec 2025-06-18 MUSI wysyłać
    # `resource=https://<host>/mcp`, więc tokeny są zawężone do adresu
    # serwera MCP. Domyślny walidator DOT dopasowuje PREFIKSEM ŚCIEŻKI, przez
    # co żądanie wewnętrzne serwera MCP do własnego `/api/v1/` dostawało 401 —
    # zalogowana ścieżka `/mcp/auth` była martwa dla każdego zgodnego klienta.
    # Nasz walidator egzekwuje ORIGIN (schemat+host+port), bo `/mcp`
    # i `/api/v1/` to jeden Resource Server; pełne uzasadnienie w docstringu
    # `oauth_mcp.audience`.
    "RESOURCE_SERVER_TOKEN_RESOURCE_VALIDATOR": (
        "oauth_mcp.audience.waliduj_audience_po_originie"
    ),
}

# --- Wyszukiwanie przez AI (ai_search) ---
BPP_AI_SEARCH_ENABLED = env("BPP_AI_SEARCH_ENABLED", default=False, cast=bool)
# Dostawca modelu: "mistral" (domyślny; firma z UE, płatny), "anthropic"
# (płatny), "deepseek" (najtańszy, dane poza UE) albo "openai" — dowolny
# serwer zgodny z API OpenAI, lokalny (Ollama, llama.cpp, vLLM, LM Studio, LocalAI) lub w chmurze.
BPP_AI_BACKEND = env("BPP_AI_BACKEND", default="mistral")
# Puste = model domyślny dostawcy (ai_search.backends.DEFAULT_MODELS).
BPP_AI_MODEL = env("BPP_AI_MODEL", default="")
# Wymagane dla "openai" (np. http://localhost:11434/v1 dla Ollamy). Dla
# "mistral" puste = serwer w Unii Europejskiej, dla "deepseek" = jego API.
BPP_AI_BASE_URL = env("BPP_AI_BASE_URL", default="")
# Klucz API dostawcy (pusty dla serwerów bez uwierzytelniania, np. Ollamy).
BPP_AI_API_KEY = env("BPP_AI_API_KEY", default="")
# Ceny modelu spoza BPP_AI_PRICING: USD za 1M tokenów wejścia i wyjścia.
# "0" i "0" = darmowy. Model bez znanej ceny nie zostanie uruchomiony
# (wyjątek: serwer lokalny jest darmowy bez ustawiania czegokolwiek).
BPP_AI_PRICE_INPUT = env("BPP_AI_PRICE_INPUT", default="", cast=str)
BPP_AI_PRICE_OUTPUT = env("BPP_AI_PRICE_OUTPUT", default="", cast=str)
BPP_AI_DAILY_BUDGET_PLN = env("BPP_AI_DAILY_BUDGET_PLN", default="10", cast=str)
# Dzienny limit jednej osoby, żeby nie wyczerpała wspólnego limitu wszystkim.
BPP_AI_USER_DAILY_BUDGET_PLN = env(
    "BPP_AI_USER_DAILY_BUDGET_PLN", default="2", cast=str
)
BPP_AI_MONTHLY_BUDGET_PLN = env("BPP_AI_MONTHLY_BUDGET_PLN", default="50", cast=str)
# Dokąd idą zgłoszenia użytkowników z czatu z bazą. Puste = bez zgłoszeń.
BPP_AI_ZGLOSZENIA_EMAIL = env("BPP_AI_ZGLOSZENIA_EMAIL", default="support@iplweb.pl")
BPP_AI_MAX_RETRIES = env("BPP_AI_MAX_RETRIES", default=1, cast=int)
BPP_AI_LLM_TIMEOUT = env("BPP_AI_LLM_TIMEOUT", default=30, cast=int)
BPP_AI_SCHEMA_CACHE_TTL = env("BPP_AI_SCHEMA_CACHE_TTL", default=86400, cast=int)
BPP_AI_FX_CACHE_TTL = env("BPP_AI_FX_CACHE_TTL", default=86400, cast=int)
BPP_AI_FX_FALLBACK = env("BPP_AI_FX_FALLBACK", default="4.5", cast=str)
# Próg kardynalności dla wartości relacji-słowników w opisie schematu dla
# LLM (0 = brak wartości).
BPP_AI_MAX_FK_OPTIONS = env("BPP_AI_MAX_FK_OPTIONS", default=100, cast=int)
# Cennik per model, USD za 1M tokenów. `intro_until` (ISO date) -> do tej daty
# obowiązują ceny intro. cache_read/cache_write to mnożniki ceny input.
BPP_AI_PRICING = {
    # Cennik 24.12.2026: 0,21 / 0,60 USD, odczyt z cache 0,025; na serwerze
    # w UE wszystko o 10% drożej. Mnożnik cache zaokrąglony w górę.
    "mistral-5-flash": {
        "input": "0.231",
        "output": "0.66",
        "cache_read_mult": "0.12",
        "cache_write_mult": "1",
    },
    # Cennik 24.12.2026: 0,105 / 0,30 USD, cache 0,0125; UE o 10% drożej.
    "mistral-5-nano": {
        "input": "0.1155",
        "output": "0.33",
        "cache_read_mult": "0.12",
        "cache_write_mult": "1",
    },
    "claude-haiku-5-5": {
        "input": "0.10",
        "output": "0.50",
        "cache_read_mult": "0.1",
        "cache_write_mult": "1.25",
    },
    # Cennik 24.12.2026, stawka szczytowa (dni robocze 1-4 i 6-10 UTC); poza
    # szczytem jest o połowę taniej, więc koszt w dzienniku bywa zawyżony.
    "deepseek-flash": {
        "input": "0.30",
        "output": "1.20",
        "cache_read_mult": "0.02",
        "cache_write_mult": "1",
    },
    # Cennik 24.12.2026: 0,15 / 0,60 USD, na serwerze w UE o 10% drożej.
    # Ceny odczytu z cache dla tego modelu Mistral nie podaje, więc liczymy
    # pełną — koszt w dzienniku może być zawyżony, nigdy zaniżony.
    "mistral-small-2603": {
        "input": "0.165",
        "output": "0.66",
        "cache_read_mult": "1",
        "cache_write_mult": "1",
    },
    "claude-sonnet-5": {
        "input": "3.0",
        "output": "15.0",
        "intro_input": "2.0",
        "intro_output": "10.0",
        "intro_until": "2026-08-31",
        "cache_read_mult": "0.1",
        "cache_write_mult": "1.25",
    },
}
