"""Inicjalizacja Sentry SDK (dla GlitchTip — serwer mówiący protokołem Sentry).

Odpowiednik :mod:`bpp.rollbar_config`. Sentry startuje WYŁĄCZNIE, gdy
``settings.SENTRY_DSN`` jest niepusty; bez niego ten moduł nic nie robi,
a BPP zachowuje się dokładnie jak przed dodaniem Sentry (sam Rollbar).

Co Sentry łapie (dobrane tak, by odpowiadało temu, co dziś trafia do Rollbara):

* nieobsłużone wyjątki widoków — ``DjangoIntegration``
  (Rollbar: ``CustomRollbarNotifierMiddleware``),
* błędy zadań Celery — ``CeleryIntegration`` (Rollbar: sygnał
  ``task_failure`` w ``django_bpp.celery_tasks``, który dlatego woła
  ``capture_exception(..., pomin_sentry=True)``),
* wpisy ERROR z loggerów, które mają podpięty handler ``sentry``
  w ``LOGGING`` (Rollbar: handler ``rollbar``). Globalne zamienianie każdego
  ``logger.error`` w zdarzenie jest WYŁĄCZONE (``event_level=None``) —
  Rollbar też tego nie robi, a ``zaloguj_polkniety_wyjatek`` zgłasza wyjątek
  sam, więc dostalibyśmy duplikaty,
* jawne zgłoszenia z kodu — :mod:`bpp.zglaszanie_bledow`.

Filtry wyjątków (``django_bpp.rollbar_filters``) obowiązują oba backendy:
``before_send`` czyta tę samą listę z ``settings.ROLLBAR``.

Dane osobowe czyścimy dwiema warstwami:

1. :func:`zamaz_pola_wrazliwe` — po NAZWIE klucza (hasła, tokeny, ciasteczka),
   rekurencyjnie w danych żądania, zmiennych ramek, ``extra``, breadcrumbs.
   Do wersji 2.x robił to ``EventScrubber`` z SDK; sentry-sdk 3.0 go usunął,
   a jego następca (opcja ``data_collection``) filtruje tylko nagłówki,
   ciasteczka, query string i pierwszy poziom zmiennych ramek — treść
   żądania POST (np. pole ``password``) wysłałby w całości,
2. silnik Relay z Sentry (pakiet ``sentry-relay``, ten sam kod w Ruście,
   którego używa sentry.io) — po WARTOŚCI: e-maile, adresy IP, PESEL,
   numery kart, IBAN, tokeny ``Bearer``, hasła w URL-ach, klucze PEM. Działa
   także na zmiennych lokalnych ramek (``repr`` obiektów), komunikatach
   wyjątków i breadcrumbs — zmienne lokalne zostają włączone celowo.

Relay działa w procesie (nie jako osobna usługa). Jeśli się wysypie,
zdarzenie idzie dalej oczyszczone tylko warstwą 1 i z tagiem
``bpp_pii_relay=blad`` — gubienie zgłoszeń błędów byłoby gorsze.
"""

import logging
import os
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import sentry_sdk
from django.conf import settings
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import (
    LoggingIntegration,
    ignore_logger_for_events,
)

from bpp.zglaszanie_bledow import POZIOMY_SENTRY
from django_bpp.pula_polaczen import czy_wyczerpana_pula_polaczen
from django_bpp.version import VERSION

try:
    from sentry_relay.processing import pii_strip_event
except ImportError:  # brak wheela dla platformy — działamy bez warstwy 2
    pii_strip_event = None

logger = logging.getLogger(__name__)
# Komunikaty tego modułu NIE mogą wracać do Sentry: błąd w before_send
# zgłoszony przez handler ``sentry`` znów przeszedłby przez before_send.
# (sentry-sdk 3.x: ``ignore_logger`` wycisza już tylko „Sentry Logs”, zdarzenia
# i breadcrumbs wycisza ``ignore_logger_for_events``.)
ignore_logger_for_events(__name__)

#: Zamiennik zamazanej wartości w query stringach (jak w pyrollbarze).
ZAMAZANE = "********"

#: Zamiennik wartości pola wrażliwego (tak samo zamazuje SDK).
ODFILTROWANE = "[Filtered]"

#: Nazwy pól wrażliwych zawsze zamazywanych. Lista z dawnego
#: ``sentry_sdk.scrubber.DEFAULT_DENYLIST`` (sentry-sdk 2.x, który wziął ją
#: z Relaya) — w 3.0 moduł zniknął, więc trzymamy ją u siebie.
POLA_WRAZLIWE = [
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "auth",
    "credentials",
    "mysql_pwd",
    "privatekey",
    "private_key",
    "token",
    "session",
    "csrftoken",
    "sessionid",
    "x_csrftoken",
    "x_forwarded_for",
    "set_cookie",
    "cookie",
    "authorization",
    "proxy-authorization",
    "x_api_key",
    "aiohttp_session",
    "connect.sid",
    "csrf_token",
    "csrf",
    "_csrf",
    "_csrf_token",
    "phpsessid",
    "_session",
    "symfony",
    "user_session",
    "_xsrf",
    "xsrf-token",
]

#: Pola z adresem IP klienta — zamazywane, gdy ``SENTRY_SEND_DEFAULT_PII``
#: jest wyłączone (dawne ``DEFAULT_PII_DENYLIST``; nagłówki HTTP dochodzą
#: z myślnikami, stąd oba warianty).
POLA_PII = [
    "x_forwarded_for",
    "x-forwarded-for",
    "x_real_ip",
    "x-real-ip",
    "forwarded",
    "ip_address",
    "remote_addr",
]

#: Gdzie NIE szukamy danych osobowych po wartości: kod źródłowy, ścieżki
#: plików i metadane SDK. Tam ich nie ma, a reguła ``@ip`` cięłaby numery
#: wersji, czyniąc traceback i opis środowiska mylącymi.
_POZA_DANYMI = (
    "debug_meta.** || $frame.filename || $frame.abs_path || $frame.module"
    " || $frame.function || $frame.context_line || $frame.pre_context.**"
    " || $frame.post_context.** || $sdk.** || modules.** || release"
)

#: Konfiguracja Relaya (format ``piiConfig`` z Sentry). Reguły ``@…`` są
#: wbudowane w Relay; ``pesel`` i ``nrb`` są nasze:
#:
#: * PESEL łapiemy samym wzorcem 11 cyfr (Relay nie sprawdzi sumy
#:   kontrolnej) — zamaże też np. numer telefonu z prefiksem 48, co
#:   z punktu widzenia RODO jest w porządku,
#: * ``@iban`` nie łapie numeru konta zapisanego w grupach ze spacjami
#:   (``PL61 1090 1014 …``), czyli tak, jak wpisują go ludzie.
#:
#: UWAGA: nieznana nazwa reguły przechodzi w Relayu po cichu i po prostu
#: nic nie czyści, a błędny selektor wywraca całe czyszczenie (zdarzenie
#: idzie wtedy z tagiem ``bpp_pii_relay=blad``) — każda reguła musi mieć
#: przypadek w ``test_sentry_dane_osobowe.py``.
KONFIGURACJA_PII = {
    "rules": {
        "pesel": {
            "type": "pattern",
            "pattern": r"\b\d{11}\b",
            "redaction": {"method": "replace", "text": "[pesel]"},
        },
        "nrb": {
            "type": "pattern",
            "pattern": r"\b(?:PL ?)?\d{2}(?: ?\d{4}){6}\b",
            "redaction": {"method": "replace", "text": "[nrb]"},
        },
    },
    "applications": {
        f"$string && !({_POZA_DANYMI})": [
            "@email:replace",
            "@ip:replace",
            "@creditcard:replace",
            "@iban:replace",
            "@bearer:replace",
            "@urlauth:replace",
            "@pemkey:replace",
            "nrb",
            "pesel",
        ],
    },
}

_initialized = False


def wyczysc_dane_osobowe(event, konfiguracja=None):
    """Czyści dane osobowe po wartości silnikiem Relay (warstwa 2).

    Nigdy nie gubi zdarzenia: gdy Relay jest niedostępny albo się wysypie,
    zwraca zdarzenie bez tej warstwy (warstwa 1 już przeszła),
    z tagiem ``bpp_pii_relay``, żeby było to widać w GlitchTipie.
    """
    if konfiguracja is None:
        konfiguracja = KONFIGURACJA_PII

    if pii_strip_event is None:
        _oznacz(event, "brak")
        return event

    try:
        wynik = pii_strip_event(konfiguracja, event)
    except Exception:
        # Celowo szeroko: biblioteka w Ruście rzuca własne wyjątki, a błąd
        # serializacji też ma nie zabić zgłoszenia. Logujemy z tracebackiem
        # (logger wyłączony z Sentry — patrz ignore_logger_for_events wyżej).
        logger.exception(
            "Czyszczenie danych osobowych (Relay) nie powiodło się; "
            "zdarzenie idzie bez tej warstwy"
        )
        _oznacz(event, "blad")
        return event

    # _meta to adnotacje Relaya „co wycięto” — GlitchTip ich nie pokazuje.
    wynik.pop("_meta", None)
    # Relay normalizuje tagi do listy par; reszta BPP (i testy) zakłada
    # słownik, który SDK wysyła zawsze — wracamy do tej postaci.
    tagi = wynik.get("tags")
    if isinstance(tagi, list):
        wynik["tags"] = {
            para[0]: para[1]
            for para in tagi
            if isinstance(para, list) and len(para) == 2
        }
    return wynik


def zamaz_w_tekscie(tekst):
    """Tekst bez danych osobowych, wg tych samych reguł co zdarzenia Sentry.

    Dla treści wysyłanych poza BPP (np. pytanie do modelu AI). Inaczej niż
    :func:`wyczysc_dane_osobowe` nie przepuszcza tekstu, gdy Relay nie działa:
    rzuca wyjątek, a wywołujący ma wtedy nic nie wysyłać.
    """
    if pii_strip_event is None:
        raise RuntimeError("Brak pakietu sentry-relay: nie można usunąć danych.")
    return pii_strip_event(KONFIGURACJA_PII, {"extra": {"tekst": tekst}})["extra"][
        "tekst"
    ]


def _oznacz(event, stan):
    tagi = event.setdefault("tags", {})
    if isinstance(tagi, dict):
        tagi["bpp_pii_relay"] = stan


def lista_pol_do_zamazania():
    """Pola wrażliwe: domyślne Sentry + nasza lista dla Rollbara + ``code``.

    ``code`` (kod autoryzacyjny OAuth) w Rollbarze wymaga osobnego transformu,
    bo pyrollbar trzyma pod tą nazwą linię kodu ramki tracebacku. Sentry
    trzyma ją pod ``context_line``, więc tu wystarczy zwykły wpis na liście.
    """
    pola = list(POLA_WRAZLIWE)
    pola += settings.ROLLBAR.get("scrub_fields") or []
    pola.append("code")
    # bez duplikatów, z zachowaniem kolejności
    return list(dict.fromkeys(pole.lower() for pole in pola))


def _zamaz_slownik(slownik, pola):
    """Zamazuje w miejscu wartości kluczy z ``pola``, rekurencyjnie."""
    if isinstance(slownik, list):
        for element in slownik:
            _zamaz_slownik(element, pola)
        return
    if not isinstance(slownik, dict):
        return
    for klucz, wartosc in slownik.items():
        if isinstance(klucz, str) and klucz.lower() in pola:
            slownik[klucz] = ODFILTROWANE
        else:
            _zamaz_slownik(wartosc, pola)


def zamaz_pola_wrazliwe(event, pola, send_default_pii=False):
    """Warstwa 1: zamazuje pola wrażliwe po NAZWIE klucza (w miejscu).

    Zakres jak dawny ``EventScrubber(recursive=True)`` z sentry-sdk 2.x:
    nagłówki, ciasteczka i dane żądania, ``extra``, ``user``, dane
    breadcrumbs, zmienne ramek i dane spanów. Bez ``send_default_pii``
    zamazuje też pola z adresem IP klienta.

    :param pola: nazwy pól (małe litery), np. z :func:`lista_pol_do_zamazania`.
    """
    pola = set(pola)
    if not send_default_pii:
        pola.update(POLA_PII)

    request = event.get("request")
    if isinstance(request, dict):
        for czesc in ("headers", "cookies", "data"):
            _zamaz_slownik(request.get(czesc), pola)

    _zamaz_slownik(event.get("extra"), pola)

    user = event.get("user")
    if isinstance(user, dict):
        if not send_default_pii:
            user.pop("ip_address", None)
        _zamaz_slownik(user, pola)

    breadcrumbs = event.get("breadcrumbs")
    if isinstance(breadcrumbs, dict):
        _zamaz_pole_elementow(breadcrumbs.get("values"), "data", pola)
    _zamaz_pole_elementow(_ramki(event), "vars", pola)
    _zamaz_pole_elementow(event.get("spans"), "data", pola)
    return event


def _zamaz_pole_elementow(elementy, pole, pola):
    """Zamazuje ``element[pole]`` w każdym słowniku z ``elementy``."""
    for element in elementy or []:
        if isinstance(element, dict):
            _zamaz_slownik(element.get(pole), pola)


def _ramki(event):
    """Ramki wszystkich stacktrace'ów zdarzenia (wyjątki i wątki)."""
    stosy = []
    if isinstance(event.get("stacktrace"), dict):
        stosy.append(event["stacktrace"])
    for klucz in ("exception", "threads"):
        sekcja = event.get(klucz)
        if isinstance(sekcja, dict):
            for wartosc in sekcja.get("values") or []:
                if isinstance(wartosc, dict) and isinstance(
                    wartosc.get("stacktrace"), dict
                ):
                    stosy.append(wartosc["stacktrace"])
    for stos in stosy:
        yield from stos.get("frames") or []


def zamaz_parametry_url(wartosc, pola):
    """Zamazuje wartości wrażliwych parametrów w URL-u lub query stringu.

    Warstwa 1 czyści słowniki (dane POST, nagłówki, ciasteczka, zmienne
    ramek), ale NIE parametry w ``query_string`` ani w nagłówku
    ``Referer`` — a tam bywa ``?code=`` z /orcid/callback/.
    """
    if not isinstance(wartosc, str) or not wartosc:
        return wartosc

    czy_url = "?" in wartosc or "://" in wartosc
    if czy_url:
        czesci = urlsplit(wartosc)
        query = czesci.query
    else:
        query = wartosc

    if not query:
        return wartosc

    pary = parse_qsl(query, keep_blank_values=True)
    if not any(klucz.lower() in pola for klucz, _ in pary):
        return wartosc

    nowe = urlencode(
        [(k, ZAMAZANE if k.lower() in pola else v) for k, v in pary],
        safe="*",
    )
    if czy_url:
        return urlunsplit(czesci._replace(query=nowe))
    return nowe


def _zamaz_request(request, pola):
    """Zamazuje parametry w ``query_string`` i nagłówku ``Referer`` zdarzenia."""
    if not isinstance(request, dict):
        return
    if "query_string" in request:
        request["query_string"] = zamaz_parametry_url(request["query_string"], pola)
    naglowki = request.get("headers")
    if isinstance(naglowki, dict):
        for nazwa in list(naglowki):
            if nazwa.lower() == "referer":
                naglowki[nazwa] = zamaz_parametry_url(naglowki[nazwa], pola)


def _poziom_z_filtrow(exc, filtry):
    for klasa, poziom in filtry:
        if isinstance(exc, klasa):
            return poziom
    return None


# Polecenia ``manage.py``, których zdarzeń nie wysyłamy wcale: ręczne
# i maszynowe skrypty w ``manage.py shell -c "…"``. Kto je uruchamia,
# i tak widzi traceback na wyjściu, a w GlitchTipie każdy taki błąd
# odpalał alert „nowy błąd” na produkcji (np. źle zacytowany skrypt
# puszczony przez ``ssh``).
POLECENIA_BEZ_ZGLOSZEN = frozenset({"shell", "shell_plus"})

# Ustawiona na niepustą wartość (np. ``1``) wyłącza to pomijanie — do
# sprawdzania z ``manage.py shell``, czy zgłoszenia dochodzą do GlitchTipa.
ZMIENNA_WYSYLAJ_Z_SHELLA = "BPP_SENTRY_WYSYLAJ_Z_SHELLA"

_URUCHAMIACZE_MANAGE = frozenset({"manage.py", "django-admin", "django-admin.py"})


def polecenie_manage(argv=None):
    """Nazwa polecenia ``manage.py`` bieżącego procesu albo None.

    None dla procesów, które nie są poleceniem ``manage.py`` (serwer WWW,
    worker Celery, pytest).
    """
    argv = sys.argv if argv is None else argv
    if len(argv) < 2 or os.path.basename(argv[0]) not in _URUCHAMIACZE_MANAGE:
        return None
    if argv[1].startswith("-"):
        return None
    return argv[1]


def _opis_zdarzenia(event, hint):
    exc_info = (hint or {}).get("exc_info")
    if exc_info and exc_info[1] is not None:
        return f"{type(exc_info[1]).__name__}: {exc_info[1]}"
    wiadomosc = event.get("message")
    if isinstance(wiadomosc, dict):
        wiadomosc = wiadomosc.get("formatted") or wiadomosc.get("message")
    if not wiadomosc:
        wiadomosc = (event.get("logentry") or {}).get("message")
    return wiadomosc or "zdarzenie bez opisu"


def _ostrzez_o_pominieciu(polecenie, event, hint):
    """Powiedz uruchamiającemu, że zgłoszenie nie poszło — inaczej test
    „czy GlitchTip działa” z ``manage.py shell`` wyglądałby na udany."""
    print(
        f"[GlitchTip] Pominięto zgłoszenie z manage.py {polecenie} "
        f"(nie zostanie wysłane): {_opis_zdarzenia(event, hint)}\n"
        f"[GlitchTip] Żeby wysłać: {ZMIENNA_WYSYLAJ_Z_SHELLA}=1; "
        f"test wysyłki: manage.py test_sentry",
        file=sys.stderr,
    )


def zbuduj_before_send(filtry, pola, hostname, send_default_pii=False):
    """Zwraca hook ``before_send`` dla ``sentry_sdk.init``.

    :param filtry: lista ``(klasa_wyjątku, poziom)`` w formacie
        ``ROLLBAR["exception_level_filters"]``; poziom ``"ignored"`` = nie
        wysyłaj wcale, inny = nadpisz poziom zdarzenia.
    :param pola: pola wrażliwe (małe litery) do zamazania w query stringach.
    :param hostname: ``DJANGO_BPP_HOSTNAME`` — tag identyfikujący instalację
        (w Rollbarze ``custom.DJANGO_BPP_HOSTNAME``).
    :param send_default_pii: ``SENTRY_SEND_DEFAULT_PII`` — gdy False,
        zamazujemy także adresy IP klienta.

    Zdarzenia z poleceń :data:`POLECENIA_BEZ_ZGLOSZEN` są odrzucane
    (z ostrzeżeniem na stderr; wyłącza to :data:`ZMIENNA_WYSYLAJ_Z_SHELLA`),
    a te z pozostałych poleceń ``manage.py`` dostają tag ``polecenie``.
    """

    def before_send(event, hint):
        polecenie = polecenie_manage()
        if polecenie in POLECENIA_BEZ_ZGLOSZEN and not os.environ.get(
            ZMIENNA_WYSYLAJ_Z_SHELLA
        ):
            _ostrzez_o_pominieciu(polecenie, event, hint)
            return None

        exc_info = (hint or {}).get("exc_info")
        if exc_info and exc_info[1] is not None:
            # Wyczerpana pula połączeń z bazą to przeciążenie, nie błąd.
            # Z widoków łapie ją już ``PrzeciazonaPulaPolaczenMiddleware``
            # (503); tu odsiewamy przypadki spoza widoku (middleware, ASGI).
            if czy_wyczerpana_pula_polaczen(exc_info[1]):
                return None
            poziom = _poziom_z_filtrow(exc_info[1], filtry)
            if poziom == "ignored":
                return None
            if poziom is not None:
                event["level"] = POZIOMY_SENTRY.get(poziom, poziom)

        event.setdefault("tags", {})
        if isinstance(event["tags"], dict):
            event["tags"].setdefault("DJANGO_BPP_HOSTNAME", hostname)
            if polecenie is not None:
                event["tags"].setdefault("polecenie", polecenie)

        zamaz_pola_wrazliwe(event, pola, send_default_pii)
        _zamaz_request(event.get("request"), pola)
        return wyczysc_dane_osobowe(event)

    return before_send


def konfiguracja_zbierania(pola, send_default_pii):
    """Opcja ``data_collection`` (sentry-sdk 3.x) odpowiadająca temu, co SDK
    2.x robiło przy ``send_default_pii``.

    Bez PII: bez danych użytkownika i jego IP (``user_info``), bez ciasteczek.
    Nagłówki i query string SDK filtruje swoją listą + naszymi polami (SDK
    dopasowuje je jako podciągi). Treść żądań i zmienne ramek zostają —
    czyści je :func:`zamaz_pola_wrazliwe` i Relay w ``before_send``.
    """
    terminy = list(pola)
    if not send_default_pii:
        terminy += POLA_PII
    odfiltruj = {"mode": "denylist", "terms": terminy}
    return {
        "user_info": send_default_pii,
        "cookies": odfiltruj if send_default_pii else {"mode": "off"},
        "http_headers": {"request": odfiltruj},
        "url_query_params": odfiltruj,
        "stack_frame_variables": True,
    }


def opcje_sentry():
    """Argumenty dla ``sentry_sdk.init`` wyliczone z ustawień Django."""
    pola = lista_pol_do_zamazania()
    send_default_pii = bool(getattr(settings, "SENTRY_SEND_DEFAULT_PII", False))
    traces = float(getattr(settings, "SENTRY_TRACES_SAMPLE_RATE", 0.0) or 0.0)
    srodowisko = getattr(settings, "SENTRY_ENVIRONMENT", "") or settings.ROLLBAR.get(
        "environment", "development"
    )

    return {
        "dsn": settings.SENTRY_DSN,
        "environment": srodowisko,
        "release": VERSION,
        # None (a nie 0.0) = śledzenie wydajności całkiem wyłączone, bez
        # tworzenia niewysyłanych transakcji. UWAGA: spany (sentry-sdk 3.x)
        # NIE przechodzą przez before_send — włączając śledzenie, dodaj
        # ``before_send_span`` z tym samym czyszczeniem.
        "traces_sample_rate": traces if traces > 0 else None,
        "data_collection": konfiguracja_zbierania(pola, send_default_pii),
        # Tylko integracje wymienione niżej (+ domyślne: dedupe, excepthook,
        # stdlib…). Automatyczne włączanie WYŁĄCZONE: m.in. integracje MCP
        # i Starlette łapałyby wyjątki narzędzi MCP, które mcp_server celowo
        # NIE zgłasza (BppError, limitowanie zgłoszeń przy awariach — patrz
        # mcp_server.aplikacja / routing), czyli otwierałyby anonimowy kanał
        # wyczerpujący kwotę serwera.
        "auto_enabling_integrations": False,
        "integrations": [
            DjangoIntegration(),
            CeleryIntegration(),
            # sentry-sdk 3.x: ``level`` to poziom „Sentry Logs” (osobny kanał,
            # z pominięciem before_send, czyli bez czyszczenia danych
            # osobowych) — wyłączony; breadcrumbs od INFO jak dotąd.
            LoggingIntegration(
                level=None, event_level=None, breadcrumb_level=logging.INFO
            ),
        ],
        "before_send": zbuduj_before_send(
            settings.ROLLBAR.get("exception_level_filters") or [],
            set(pola),
            getattr(settings, "DJANGO_BPP_HOSTNAME", "unknown"),
            send_default_pii,
        ),
    }


def configure_sentry():
    """Zainicjalizuj Sentry, jeśli ``SENTRY_DSN`` jest ustawiony.

    Bezpieczne przy wielokrotnym wywołaniu. Zwraca True, gdy Sentry działa.
    """
    global _initialized
    if _initialized:
        return True

    if not getattr(settings, "SENTRY_DSN", ""):
        return False

    sentry_sdk.init(**opcje_sentry())
    _initialized = True
    return True
