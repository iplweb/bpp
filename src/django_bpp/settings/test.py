# Konfiguracja dla testów (pytest).
#
# Cienka warstwa nad ``local.py``: testy dziedziczą całą konfigurację
# deweloperską (DummyCache, DEBUG, eager Celery, easyaudit, dev-helpers),
# a tutaj nakładamy WYŁĄCZNIE rzeczy specyficzne dla przebiegu testowego.
# Wybierane przez ``--ds=django_bpp.settings.test`` w ``pytest.ini``.
#
# Wcześniej te modyfikacje siedziały w ``local.py`` pod strażą
# ``if "pytest" in sys.modules`` — bo ``local.py`` pełnił podwójną rolę
# (dev + testy). Po rozdzieleniu strażnik jest zbędny: ten plik ładuje się
# tylko dla testów, więc nakładamy je bezwarunkowo.

import os
import tempfile

from .local import *  # noqa
from .local import CACHES, INSTALLED_APPS, LIVEOPS, MIDDLEWARE, TEMPLATES  # noqa

# local.py wstrzymuje automaty wysyłki do PBN (bezpiecznik lokalnej kopii) —
# testy kolejki sprawdzają właśnie te automaty, więc tutaj działają normalnie.
# Bezwarunkowo, żeby zmienna środowiskowa dewelopera nie zmieniała wyniku testów.
PBN_WSTRZYMAJ_AUTOMATY = False

# MEDIA_ROOT per-proces (worker xdist). Domyślnie testy dziedziczyły
# MEDIA_ROOT = <repo>/src/media z local.py — JEDEN wspólny katalog w drzewie
# źródeł dla wszystkich workerów. Skutki (audyt
# docs/deweloper/audyt-testy-rownoleglosc-2026-07.md, pkt 1): kolizje plików
# między workerami (maskowane sufiksami dedupe FileSystemStorage — ~1800
# wyciekłych plików) oraz, groźniejsze, pytest importował uploadowany do
# MEDIA_ROOT conftest.py (obok powstawał __pycache__), co potrafiło wywalić
# kolekcję całej suity ImportError-em. Każdy worker dostaje własny izolowany
# tempdir (mkdtemp — dwie równoległe sesje pytest na jednym hoście się nie
# zderzą), a ścieżka jest PINOWANA w zmiennej środowiskowej per worker.
# Env var (a nie PID w nazwie katalogu): subprocess Daphne
# (channels_live_server) na macOS startuje przez multiprocessing *spawn*
# i RE-IMPORTUJE settings z nowym PID-em — klucz z PID-em dałby mu inny
# MEDIA_ROOT niż workerowi pytest (a na Linuksie/CI fork dziedziczy moduł
# → ten sam; rozjazd mac-vs-CI). Env var dziedziczą oba mechanizmy, więc
# worker i jego dzieci widzą ten sam katalog. Nazwa zmiennej zawiera id
# workera, bo kontroler xdist też importuje settings (jako "master")
# i jego wartość nie może przeciec do workerów gwN przez dziedziczone
# środowisko.
_media_worker = os.environ.get("PYTEST_XDIST_WORKER", "master")
_media_env = f"DJANGO_BPP_TEST_MEDIA_ROOT_{_media_worker}"
MEDIA_ROOT = os.environ.get(_media_env)
if not MEDIA_ROOT:
    MEDIA_ROOT = tempfile.mkdtemp(prefix=f"bpp-test-media-{_media_worker}-")
    os.environ[_media_env] = MEDIA_ROOT
os.makedirs(MEDIA_ROOT, exist_ok=True)
SENDFILE_ROOT = MEDIA_ROOT

# Flagi eager Celery jawnie i jednoznacznie w testach. base.py ustawia je pod
# TESTING, ale local.py:64 bezwarunkowo resetuje CELERY_ALWAYS_EAGER = False
# (podwójna rola local.py: dev + testy). Fallback = .delay() cicho publikuje do
# wspólnego brokera Redis DB 1 bez konsumenta → task nigdy się nie wykona
# (silent no-op zależny od kolejności). Patrz audyt pkt 6.
CELERY_ALWAYS_EAGER = True
CELERY_TASK_ALWAYS_EAGER = True
CELERY_EAGER_PROPAGATES_EXCEPTIONS = True

# constance_cache (Redis DB 8) — per-worker KEY_PREFIX. Prefiks istniał
# (commit 137fec4df) i zginął w refaktorze test/local 55e0b1aa6 — regresja z
# audytu pkt 7. Bez niego pierwszy realny klucz constance wskrzesza
# cross-worker leak (worker A cache'uje wartość, worker B ją czyta mimo innej
# własnej bazy). Kopiujemy strukturę, by nie mutować obiektów współdzielonych
# z local.py.
CACHES = {**CACHES}
CACHES["constance_cache"] = {
    **CACHES["constance_cache"],
    "KEY_PREFIX": os.environ.get("PYTEST_XDIST_WORKER", "master"),
}

# django-liveops: w testach uruchamiaj operacje SYNCHRONICZNIE w wątku
# żądania (bez Redis/Celery workera). run() biegnie od razu, p.track/p.result
# działają, a terminalny stan (result_context/duplicates_found) zapisuje się
# zanim asserty go czytają. Push przez WebSocket i tak trafia w pustą grupę —
# nieszkodliwe dla testów logiki skanu.
LIVEOPS = {**LIVEOPS, "RUNNER": "eager"}

# Setup wizard middleware nie ma sensu w testach (i przeszkadza fixture'om).
MIDDLEWARE = [
    m
    for m in MIDDLEWARE
    if m != "bpp_setup_wizard.middleware.BppFirstRunWizardMiddleware"
]

# Testy nie powinny korzystać z cacheops — paczka monkey-patchuje
# globalnie Manager.get / QuerySet.* i potrafi wywalać
# NotSupportedError / ForeignKeyViolation przy losowej kolejności
# xdist workerów (queryset-y dzielą stan `combinator` między testami).
# Usunięcie cacheops z INSTALLED_APPS wyłącza monkey-patching — produkcja
# dalej używa cacheops z pełnym CACHEOPS dict w production.py.
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "cacheops"]

# Sam INSTALLED_APPS-prune NIE wystarczy: dekorator @cached (cacheops.simple)
# jest niezależny od `cacheops` w INSTALLED_APPS, nadal pisze/czyta z Redis
# db=7. Pod xdist Redis jest jeden na sesję pytest, więc workery widzą
# nawzajem swoje cache'owane wyniki — np. `get_uczelnia_context_data`
# cache'uje `recently_updated` z PK-ami publikacji workera A, worker B
# renderuje homepage z tymi linkami i potem dostaje 404 na
# `/bpp/rekord/<ct>,<pk>/`. Wyłączenie CACHEOPS_ENABLED zamienia `@cached`
# w no-op (cacheops/simple.py:54) i propaguje się też na `invalidate_*`,
# które same sprawdzają tę flagę.
CACHEOPS_ENABLED = False

# Loadery szablonów jak na produkcji (base.py): dyskowe w ``cached.Loader``.
# local.py zdejmuje cache, żeby w dev szablony przeładowywały się po edycji,
# a test.py dziedziczy po local.py — więc w testach KAŻDY render parsował
# szablon od nowa (np. ``admin_tools/menu/item.html`` ~100x na stronę admina,
# raz na pozycję menu). Skompilowane drzewo węzłów ma cykle referencji, więc
# lądowało w śmieciach dla cyklicznego GC: ~85% obiektów zbieranych po
# testach to były węzły szablonów, a worker xdist puchł do ~1,8 GB.
# admin_tools i dbtemplates zostają bez cache (jak w base.py): dbtemplates
# czyta z bazy, a testy zmieniają szablony w DB w trakcie przebiegu.
TEMPLATES[0]["OPTIONS"]["loaders"] = [
    "admin_tools.template_loaders.Loader",
    "dbtemplates.loader.Loader",
    (
        "django.template.loaders.cached.Loader",
        [
            "django.template.loaders.filesystem.Loader",
            "django.template.loaders.app_directories.Loader",
        ],
    ),
]

# django-axes wyłączone w testach: Client.login() woła authenticate() bez
# `request`, na co AxesStandaloneBackend reaguje AxesBackendRequestParameterRequired
# i wywróciłby wszystkie fixture'y logujące się przez client.login(). Testy, które
# faktycznie sprawdzają lockout (src/bpp/tests/test_axes_lockout.py), włączają axes
# punktowo przez @override_settings(AXES_ENABLED=True) i logują się POST-em do
# widoku logowania (który request przekazuje).
AXES_ENABLED = False

# ALTCHA captcha WYŁĄCZONA w testach. KRYTYCZNE: test.py robi `from .local
# import *`, a local.py ma ZGLOS_CAPTCHA_ENABLED = True — bez tego jawnego
# False cała suita dostałaby captchę ON (pole ALTCHA na kroku 0 kreatora
# zgłoszeń). Testy captchy włączają ją punktowo przez @override_settings.
ZGLOS_CAPTCHA_ENABLED = False
# Stały test-key (nie efemeryczny z local.py) — dla testów captchy, które
# włączają ZGLOS_CAPTCHA_ENABLED przez @override_settings.
ALTCHA_HMAC_KEY = "test-altcha-hmac-key-deterministic-0123456789abcdef"
# Limit zgłoszeń na godzinę WYŁĄCZONY w testach (wszystkie żądania idą
# z 127.0.0.1). Testy limitu włączają go przez @override_settings.
ZGLOS_LIMIT_NA_GODZINE = 0
ZGLOS_LIMIT_NA_GODZINE_ZALOGOWANI = 0

# Szybki hasher haseł. Domyślny PBKDF2 kosztuje ~177 ms na JEDNO
# `make_password` (zmierzone na tej bazie kodu) — a suitę zalewają fikstury
# tworzące użytkowników: `admin_user` / `admin_client` / `admin_page` mają
# łącznie ~2600 wystąpień w plikach testowych, a każdy test, który którąś z
# nich zamawia, płaci za pełne przeliczenie PBKDF2 w `create_superuser`.
#
# Zmierzone na `src/bpp/tests/test_admin` (626 testów, `-n 8`):
#   PBKDF2: 40,86 s wall / 264,6 s CPU
#   MD5:    30,92 s wall / 169,7 s CPU   → −24% wall, −36% CPU
#
# Zysk jest największy tam, gdzie testy są CPU-bound — czyli na shardach CI
# (runnery mają ~4 rdzenie). Suita Playwright, która czeka głównie na
# przeglądarkę, zyskuje na czasie ściany niewiele, ale i tak oddaje ~9% CPU.
#
# Bezpieczne: żaden test nie asertuje algorytmu hashowania, a
# `set_password` / `check_password` / `password_policies` chodzą przez API
# hasherów Django i działają z dowolnym z nich. MD5 jest tu WYŁĄCZNIE
# testowy — produkcja bierze domyślną listę hasherów z base.py.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Walidator wycieków (HIBP) idzie do sieci — w testach wyłączony; testy
# walidatora włączają go jawnie i mockują requests.
BPP_HASLA_SPRAWDZAJ_WYCIEKI = False

# Testy nigdy nie wysyłają do Sentry/GlitchTip, nawet gdy deweloper ma
# SENTRY_DSN w swoim .env (testy bpp.zglaszanie_bledow inicjalizują SDK same,
# z atrapą transportu).
SENTRY_DSN = ""
SENTRY_CLIENT_DSN = ""

# Testy nie liczą odsłon; testy licznika ustawiają identyfikator same.
UMAMI_WEBSITE_ID = ""

# Ostra polityka CSP jest losowana — w testach domyślnie nigdy (stabilne
# nagłówki); testy ostrej polityki ustawiają procent same.
BPP_CSP_RAPORT_PROCENT = 0

# Wiązanie parametrów po stronie serwera + prepared statements. Domyślnie
# psycopg wkleja wartości do tekstu SQL, więc Postgres parsuje i planuje
# każde zapytanie od nowa; testy w kółko wysyłają te same zapytania, a samo
# planowanie to ~1/3 czasu pracy bazy. Z tym ustawieniem, od drugiego
# wykonania tego samego zapytania na połączeniu, Postgres używa gotowego
# planu: pełna suita przy ``-n 24`` — czas pracy bazy 372 s → 168 s.
# Tylko testy: na produkcji (pula połączeń w procesie) zmierzone 12.2026 na
# serwerze testowym UP — strony nie zyskały nic (czas idzie w Pythona), a
# zapytania na nierównych danych zwalniały przez plan ogólny (+12%).
# Uwaga przy pisaniu SQL-a: z wiązaniem po stronie serwera parametr nie może
# stać tam, gdzie Postgres nie przyjmuje parametru (``SET … = %s``, DDL) —
# zamiast ``SET LOCAL x = %s`` użyj ``SELECT set_config('x', %s, true)``.
DATABASES["default"].setdefault("OPTIONS", {}).update(  # noqa: F405
    server_side_binding=True,
    prepare_threshold=2,
)

# POL-on API: szczegóły pracowników po jednym (atrapy sesji HTTP w testach
# zakładają kolejność zapytań); pobieranie równoległe ma osobne testy.
POLON_API_ROWNOLEGLE_ZAPYTANIA = 1

# Serwer z testów przeglądarkowych (Daphne) to osobny proces i nie widzi
# skrzynki w pamięci, którą podstawia pytest. Bez tego łączyłby się z SMTP.
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
