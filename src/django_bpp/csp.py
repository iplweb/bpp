"""Nagłówek Content-Security-Policy (bez zewnętrznych zależności).

Domyślnie polityka jest wysyłana jako ``Content-Security-Policy-Report-Only``
— przeglądarka zgłasza naruszenia (konsola, opcjonalnie ``report-uri``), ale
niczego nie blokuje. Przejście na tryb wymuszający opisuje
``docs/administrator/zaawansowane.md``.

Ustawienia (czytane przy każdym żądaniu, z env przez ``settings/base.py``):

- ``BPP_CSP_ENABLED`` — czy w ogóle wysyłać nagłówek,
- ``BPP_CSP_REPORT_ONLY`` — ``True``: Report-Only, ``False``: wymuszanie,
- ``BPP_CSP_POLICY`` — własna polityka (pusta = :data:`DOMYSLNA_POLITYKA`),
- ``BPP_CSP_REPORT_URI`` — opcjonalny adres zbierania raportów.

Przy ustawionym ``SENTRY_CLIENT_DSN`` host z tego DSN jest dopisywany do
``connect-src`` domyślnej polityki (własnej ``BPP_CSP_POLICY`` nie ruszamy).

Widok może poprosić o dopisanie źródeł zewnętrznego widgetu tylko na swojej
stronie — wewnętrznym nagłówkiem :data:`NAGLOWEK_DODATKOW` z nazwą z
:data:`DODATKI` (np. znaczki metryk — Altmetric, Dimensions, PlumX, scite —
na stronie rekordu; kilka nazw rozdziela się przecinkiem). Dotyczy to także
własnej ``BPP_CSP_POLICY``, ale tylko dyrektyw, które w niej są.

Ostra polityka raportująca
--------------------------

Obok powyższej (łagodnej) polityki middleware może dołożyć drugą, OSTRĄ,
zawsze jako Report-Only: ``script-src`` bez ``'unsafe-inline'``
i ``'unsafe-eval'`` (patrz :func:`zaostrz_polityke`). Nic nie blokuje —
zbiera raporty o tym, co trzeba by poprawić przed wymuszeniem takiej
polityki. Ustawienia:

- ``BPP_CSP_OSTRA_RAPORTUJ`` — czy w ogóle dokładać ostrą politykę,
- ``BPP_CSP_RAPORT_PROCENT`` — jaki procent odpowiedzi ją dostaje,
- ``BPP_CSP_RAPORT_PROCENT_ADMIN`` — to samo dla panelu administracyjnego
  (``BPP_CSP_PREFIKSY_ADMINA``); panel jest zgodny z ostrą polityką, więc
  raportów jest mało — odsetek jest osobny i wyższy (domyślnie 25 %),
  żeby rzadko otwierane formularze też ją dostawały,
- ``BPP_CSP_OSTRA_POMIJAJ_PREFIKSY`` — ścieżki, na których jej nie
  wysyłamy wcale.

Raporty idą pod ``BPP_CSP_REPORT_URI``, a gdy jest pusty — pod endpoint
bezpieczeństwa GlitchTip/Sentry wyliczony z ``SENTRY_CLIENT_DSN``
(:func:`adres_raportow_z_dsn`). Bez adresu raportów ostrej polityki nie
wysyłamy wcale — konsola przeglądarki to za mało, żeby z niej korzystać.
"""

import random
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import DisallowedHost

#: Umiarkowana polityka startowa. Szablony ładują skrypty/style z własnego
#: originu; z zewnątrz tylko: Google Analytics (opcjonalny), widget
#: wsparcia Freshworks/Freshdesk i front-endowy Rollbar (wysyłka raportów).
#: Szablony mają dużo skryptów i styli inline, a htmx/plotly korzystają z ewaluacji kodu — stąd na razie
#: ``'unsafe-inline'`` i ``'unsafe-eval'``.
DOMYSLNA_POLITYKA = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' "
        "https://www.googletagmanager.com "
        "https://*.freshworks.com https://*.freshdesk.com",
        "style-src 'self' 'unsafe-inline' "
        "https://*.freshworks.com https://*.freshdesk.com "
        # Czcionki z internetu w motywie z konfiguratora wyglądu.
        "https://fonts.bunny.net https://fonts.googleapis.com",
        "img-src 'self' data: blob: https:",
        "font-src 'self' data: https://*.freshworks.com "
        "https://fonts.bunny.net https://fonts.gstatic.com",
        "connect-src 'self' https://api.rollbar.com "
        "https://*.google-analytics.com https://*.analytics.google.com "
        "https://www.googletagmanager.com "
        "https://*.freshworks.com https://*.freshdesk.com",
        "frame-src 'self' https://*.freshworks.com https://*.freshdesk.com",
        "worker-src 'self' blob:",
        "frame-ancestors 'self'",
        "object-src 'none'",
        "base-uri 'self'",
    ]
)

#: Źródła dopisywane do polityki WYŁĄCZNIE na stronach, które o nie proszą
#: (nagłówek :data:`NAGLOWEK_DODATKOW` ustawiony przez widok). Dzięki temu
#: np. domeny Altmetric nie poluzowują polityki stron bez znaczka ani
#: instalacji, które znaczka nie włączyły.
#:
#: Altmetric: ``embed.js`` z CloudFrontu dociąga właściwy skrypt i arkusz
#: z ``embed.altmetric.com``, a dane znaczka pobiera przez JSONP (czyli jako
#: skrypt) z ``api.altmetric.com``. Obrazki (``badges``/``cdn.altmetric.com``)
#: mieści już ``img-src https:``. Celowo NIE dopuszczamy wysyłki raportów
#: błędów skryptu Altmetric do ich Sentry (``connect-src``) — znaczek działa
#: bez tego, a to kolejne dane wysyłane do strony trzeciej.
DODATKI = {
    "altmetric": {
        "script-src": (
            "https://d1bxh8uas1mnw7.cloudfront.net",
            "https://embed.altmetric.com",
            "https://api.altmetric.com",
        ),
        "style-src": ("https://embed.altmetric.com",),
    },
    # Dimensions: ``badge.js`` pobiera ``fetch``-em ``/config.json`` ze swojego
    # hosta, dociąga arkusz ``badge.css`` (czcionki w nim są ``data:``), a liczby
    # cytowań czyta XHR-em (CORS) z ``metrics-api.dimensions.ai``. Znaczek to
    # SVG wstawiany inline — obrazków z zewnątrz nie ma.
    "dimensions": {
        "script-src": ("https://badge.dimensions.ai",),
        "style-src": ("https://badge.dimensions.ai",),
        "connect-src": (
            "https://badge.dimensions.ai",
            "https://metrics-api.dimensions.ai",
        ),
    },
    # PlumX: nowy widżet ``<plumx-widget>`` (``plumx-widget.js``) pobiera dane
    # ``fetch``-em z ``api.plu.mx``, a style wstrzykuje jako ``<style>`` inline
    # (``style-src 'unsafe-inline'`` jest w polityce). Celowo NIE stary
    # ``cdn.plu.mx/widget-popup.js``: przy jQuery 3 na stronie dociąga jQuery
    # 1.10.2 z ``ajax.googleapis.com`` — trzecia domena i stara biblioteka.
    "plumx": {
        "script-src": ("https://plumx.elsevier.com",),
        "connect-src": ("https://api.plu.mx",),
    },
    # scite: skrypt z ``cdn.scite.ai`` pyta ``fetch``-em (POST) API
    # ``api.scite.ai``, ikony bierze z czcionki na ``cdn.scite.ai``. Style
    # wstrzykuje inline; ich ``@import`` czcionki IBM Plex z Google Fonts
    # mieści już domyślne ``style-src``/``font-src`` (bez niej znaczek działa).
    "scite": {
        "script-src": ("https://cdn.scite.ai",),
        "connect-src": ("https://api.scite.ai",),
        "font-src": ("https://cdn.scite.ai",),
    },
    # Sekcja „Osiągnięcia (RAD-on)” na stronie autora pobiera dane
    # z RAD-on OpenData w przeglądarce (radon-profil.js, fetch).
    "radon": {
        "connect-src": ("https://radon.nauka.gov.pl",),
    },
}

#: Wewnętrzny nagłówek odpowiedzi: lista nazw z :data:`DODATKI` (po
#: przecinku). Middleware go zdejmuje — nie trafia do przeglądarki. Nagłówek,
#: a nie atrybut odpowiedzi, bo ``cache_publiczny`` zapamiętuje nagłówki
#: i odtwarza je przy trafieniu (atrybut by przepadł).
NAGLOWEK_DODATKOW = "X-BPP-CSP-Dodatki"

#: Wewnętrzny nagłówek odpowiedzi: origin, do którego formularz tej strony
#: może wysłać dane (``form-action`` ostrej polityki), np. PBN albo ORCID
#: z ustawień uczelni. Ustawia go :func:`dopusc_wysylke_formularza`;
#: middleware go zdejmuje.
NAGLOWEK_FORM_ACTION = "X-BPP-CSP-Form-Action"

NAGLOWEK_WYMUSZAJACY = "Content-Security-Policy"
NAGLOWEK_REPORT_ONLY = "Content-Security-Policy-Report-Only"


def origin_z_dsn(dsn):
    """``https://klucz@host:port/1`` → ``https://host:port``; "" gdy nie DSN."""
    if not isinstance(dsn, str):
        return ""
    try:
        czesci = urlsplit(dsn.strip())
    except ValueError:  # np. niedomknięty nawias IPv6 w adresie
        return ""
    host = czesci.netloc.rpartition("@")[2]
    # Średnik/przecinek/odstęp rozbiłyby nagłówek CSP na inne dyrektywy.
    if czesci.scheme not in ("http", "https") or not host:
        return ""
    if any(znak in host for znak in "; ,\t\r\n"):
        return ""
    return f"{czesci.scheme}://{host}"


def adres_raportow_z_dsn(dsn):
    """Endpoint raportów CSP GlitchTip/Sentry wyliczony z DSN.

    ``https://klucz@host/42`` → ``https://host/api/42/security/?sentry_key=klucz``
    (DSN z prefiksem ścieżki, ``https://klucz@host/sentry/42``, daje
    ``https://host/sentry/api/42/security/…``). "" gdy DSN niepoprawny.
    """
    origin = origin_z_dsn(dsn)
    if not origin:
        return ""
    czesci = urlsplit(dsn.strip())
    klucz = czesci.netloc.rpartition("@")[0].partition(":")[0]
    prefiks, _, projekt = czesci.path.rstrip("/").rpartition("/")
    if not klucz or not projekt.isdigit():
        return ""
    # Klucz i prefiks trafiają do nagłówka — bez znaków, które by go rozbiły.
    if any(znak in klucz + prefiks for znak in "; ,\t\r\n?#&"):
        return ""
    return f"{origin}{prefiks}/api/{projekt}/security/?sentry_key={klucz}"


def adres_raportow():
    """Adres raportów ostrej polityki: jawny ``BPP_CSP_REPORT_URI`` albo
    endpoint z ``SENTRY_CLIENT_DSN``; "" gdy nie ma żadnego."""
    jawny = getattr(settings, "BPP_CSP_REPORT_URI", "")
    if jawny:
        return jawny
    return adres_raportow_z_dsn(getattr(settings, "SENTRY_CLIENT_DSN", ""))


def domyslna_polityka():
    origin = origin_z_dsn(getattr(settings, "SENTRY_CLIENT_DSN", ""))
    if not origin:
        return DOMYSLNA_POLITYKA
    return DOMYSLNA_POLITYKA.replace(
        "connect-src 'self' ", f"connect-src 'self' {origin} ", 1
    )


def dopisz_dodatki(polityka, nazwy):
    """Dopisz źródła z :data:`DODATKI` do ISTNIEJĄCYCH dyrektyw polityki.

    Nieznane nazwy są pomijane (nagłówek ustawia kod, ale nie ufamy mu
    ślepo). Dyrektywy, której w polityce nie ma, NIE tworzymy: wtedy
    obowiązuje ``default-src``, a nowa dyrektywa z samymi domenami dodatku
    zaostrzyłaby politykę zamiast ją rozszerzyć.
    """
    zrodla = {}
    for nazwa in nazwy:
        for dyrektywa, wartosci in DODATKI.get(nazwa, {}).items():
            zrodla.setdefault(dyrektywa, []).extend(wartosci)
    if not zrodla:
        return polityka

    wynik = []
    for czesc in polityka.split(";"):
        czesc = czesc.strip()
        if not czesc:
            continue
        dyrektywa = czesc.split(None, 1)[0].lower()
        for zrodlo in zrodla.get(dyrektywa, ()):
            if zrodlo not in czesc.split():
                czesc = f"{czesc} {zrodlo}"
        wynik.append(czesc)
    return "; ".join(wynik)


def dopisz_websocket(polityka, request):
    """Dopisz do ISTNIEJĄCEGO ``connect-src`` adres WebSocketów tej strony
    (``wss://host`` albo ``ws://host`` przy HTTP).

    CSP3 zalicza ``ws(s)://`` własnego hosta do ``'self'``, ale starsze
    przeglądarki (np. Safari sprzed 15.4) nie — blokowały połączenie
    kanałów powiadomień i zgłaszały je jako naruszenie.
    """
    if request is None:
        return polityka
    try:
        host = request.get_host()
    except DisallowedHost:
        return polityka  # Django i tak odrzuci to żądanie
    # Średnik/przecinek/odstęp rozbiłyby nagłówek CSP na inne dyrektywy.
    if not host or any(znak in host for znak in "; ,\t\r\n'\""):
        return polityka
    zrodlo = f"{'wss' if request.is_secure() else 'ws'}://{host}"
    wynik = []
    for czesc in polityka.split(";"):
        czesc = czesc.strip()
        if not czesc:
            continue
        if czesc.split(None, 1)[0].lower() == "connect-src" and (
            zrodlo not in czesc.split()
        ):
            czesc = f"{czesc} {zrodlo}"
        wynik.append(czesc)
    return "; ".join(wynik)


def _polityka_bez_raportow(dodatki=(), request=None, ostra=False, form_action=()):
    polityka = getattr(settings, "BPP_CSP_POLICY", "") or domyslna_polityka()
    if ostra:
        polityka = dopisz_form_action(polityka, form_action)
    return dopisz_websocket(dopisz_dodatki(polityka, dodatki), request)


def origin_adresu(adres):
    """``https://host[:port]`` z adresu albo "" — gdy adres nie jest
    poprawnym http(s) albo zawiera znaki, które rozbiłyby nagłówek CSP."""
    try:
        czesci = urlsplit(adres or "")
    except ValueError:
        return ""  # niepoprawny adres = brak wyjątku
    if czesci.scheme not in ("https", "http") or not czesci.netloc:
        return ""
    if "@" in czesci.netloc or any(z in czesci.netloc for z in "; ,'\"\t\r\n"):
        return ""
    return f"{czesci.scheme}://{czesci.netloc}"


def dopusc_wysylke_formularza(odpowiedz, adres):
    """Strona z formularzem, który (przez przekierowanie) kończy na
    ``adres`` — np. logowanie do PBN albo ORCID z ustawień uczelni."""
    origin = origin_adresu(adres)
    if origin:
        odpowiedz[NAGLOWEK_FORM_ACTION] = origin
    return odpowiedz


def dopisz_form_action(polityka, zrodla=()):
    """``form-action 'self'`` (plus ``zrodla``), gdy polityka nie ma tej
    dyrektywy.

    ``default-src`` jej nie obejmuje, więc bez niej formularz (także po
    przekierowaniu) może wysłać dane dokądkolwiek. Wyjątki dokłada strona
    przez :func:`dopusc_wysylke_formularza`.
    """
    for czesc in polityka.split(";"):
        tokeny = czesc.split()
        if tokeny and tokeny[0].lower() == "form-action":
            return polityka
    return "; ".join([polityka, " ".join(["form-action", "'self'", *zrodla])])


def zbuduj_polityke(dodatki=(), request=None):
    polityka = _polityka_bez_raportow(dodatki, request)
    report_uri = getattr(settings, "BPP_CSP_REPORT_URI", "")
    if report_uri:
        polityka = f"{polityka}; report-uri {report_uri}"
    return polityka


#: Słowa kluczowe usuwane z dyrektyw skryptów w ostrej polityce.
_LUZNE_SKRYPTY = ("'unsafe-inline'", "'unsafe-eval'")

#: Reguły pobierania z wyprzedzeniem (``<script type="speculationrules">``)
#: są skryptem inline — bez ``'unsafe-inline'`` potrzebują tego słowa.
_REGULY_SPEKULACJI = "'inline-speculation-rules'"

#: Blok reguł w HTML-u — także po minifikacji (``type=speculationrules``).
_BLOK_REGUL = re.compile(rb"""\stype=["']?speculationrules\b""", re.I)


def ma_reguly_spekulacji(response):
    """Czy strona zawiera ``<script type="speculationrules">``.

    Słowo ``'inline-speculation-rules'`` znają tylko Chrome i Edge; Firefox
    i Safari ostrzegają w konsoli o „nieprawidłowym hoście”. Dokładamy je
    więc tylko tam, gdzie reguły naprawdę są (strony publiczne z
    ``{% speculation_rules %}``; panel /admin/ ich nie ma). Treści
    strumieniowanej nie przeglądamy — wtedy słowo zostaje, na wszelki
    wypadek.
    """
    if getattr(response, "streaming", False):
        return True
    return _BLOK_REGUL.search(response.content) is not None


def zaostrz_polityke(polityka, reguly_spekulacji=True):
    """Polityka z ``script-src`` (i ``script-src-elem``/``-attr``) bez
    ``'unsafe-inline'`` i ``'unsafe-eval'``.

    ``style-src`` zostaje bez zmian: atrybuty ``style=""`` są w szablonach
    i bibliotekach wszędzie, raporty o nich zagłuszyłyby te o skryptach,
    a wstrzyknięty styl jest dużo mniej groźny niż wstrzyknięty skrypt.

    Gdy polityka nie ma ``script-src``, a ``default-src`` jest luźne,
    dokładamy ``script-src`` z zaostrzonych źródeł ``default-src``.

    ``reguly_spekulacji=False``: bez ``'inline-speculation-rules'`` (strona
    nie ma reguł — patrz :func:`ma_reguly_spekulacji`).
    """
    dodatkowe = [_REGULY_SPEKULACJI] if reguly_spekulacji else []
    wynik = []
    default_src = None
    ma_script_src = False
    for czesc in polityka.split(";"):
        tokeny = czesc.split()
        if not tokeny:
            continue
        dyrektywa = tokeny[0].lower()
        if dyrektywa == "default-src":
            default_src = tokeny[1:]
        if dyrektywa in ("script-src", "script-src-elem", "script-src-attr"):
            ma_script_src = ma_script_src or dyrektywa == "script-src"
            tokeny = [t for t in tokeny if t.lower() not in _LUZNE_SKRYPTY]
            if dyrektywa != "script-src-attr" and _REGULY_SPEKULACJI not in tokeny:
                tokeny.extend(dodatkowe)
        wynik.append(" ".join(tokeny))
    if not ma_script_src and default_src is not None:
        zrodla = [t for t in default_src if t.lower() not in _LUZNE_SKRYPTY]
        if zrodla != default_src:
            wynik.append(" ".join(["script-src", *zrodla, *dodatkowe]))
    return "; ".join(wynik)


def zbuduj_ostra_polityke(
    dodatki, adres, request=None, form_action=(), reguly_spekulacji=True
):
    polityka = zaostrz_polityke(
        _polityka_bez_raportow(dodatki, request, ostra=True, form_action=form_action),
        reguly_spekulacji=reguly_spekulacji,
    )
    return f"{polityka}; report-uri {adres}"


#: Domyślne prefiksy ścieżek bez ostrej polityki: API (JSON, nie strony).
DOMYSLNE_PREFIKSY_BEZ_OSTREJ = ("/api/",)

#: Panel administracyjny i jego zaplecze (grappelli, admin_tools, kokpit):
#: ostra polityka z osobnym odsetkiem ``BPP_CSP_RAPORT_PROCENT_ADMIN``.
DOMYSLNE_PREFIKSY_ADMINA = (
    "/admin/",
    "/admin-dashboard/",
    "/admin_tools/",
    "/grappelli/",
)


def _wylosowano(nazwa_ustawienia="BPP_CSP_RAPORT_PROCENT", domyslnie=5):
    try:
        procent = float(getattr(settings, nazwa_ustawienia, domyslnie))
    except (TypeError, ValueError):
        return False  # niepoprawna wartość = nie raportujemy
    if procent <= 0:
        return False
    return random.random() * 100 < procent


def czy_ostra_polityka(request, response):
    """Czy do tej odpowiedzi dołożyć ostrą politykę raportującą."""
    if not getattr(settings, "BPP_CSP_OSTRA_RAPORTUJ", True):
        return False
    # Raporty CSP dotyczą dokumentów — JSON, pliki itp. pomijamy.
    if "text/html" not in response.get("Content-Type", ""):
        return False
    prefiksy = getattr(
        settings, "BPP_CSP_OSTRA_POMIJAJ_PREFIKSY", DOMYSLNE_PREFIKSY_BEZ_OSTREJ
    )
    if any(request.path.startswith(p) for p in prefiksy if p):
        return False
    admin = getattr(settings, "BPP_CSP_PREFIKSY_ADMINA", DOMYSLNE_PREFIKSY_ADMINA)
    if any(request.path.startswith(p) for p in admin if p):
        return _wylosowano("BPP_CSP_RAPORT_PROCENT_ADMIN", 25)
    return _wylosowano()


def _zdejmij_naglowki_wewnetrzne(response):
    """Nazwy dodatków i originy ``form-action`` ustawione przez widok.
    Nagłówki są wewnętrzne — nie wysyłamy ich przeglądarce."""
    dodatki = []
    if response.has_header(NAGLOWEK_DODATKOW):
        dodatki = [
            nazwa.strip()
            for nazwa in response[NAGLOWEK_DODATKOW].split(",")
            if nazwa.strip()
        ]
        del response[NAGLOWEK_DODATKOW]
    form_action = []
    if response.has_header(NAGLOWEK_FORM_ACTION):
        origin = origin_adresu(response[NAGLOWEK_FORM_ACTION])
        if origin:
            form_action.append(origin)
        del response[NAGLOWEK_FORM_ACTION]
    return dodatki, form_action


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        dodatki, form_action = _zdejmij_naglowki_wewnetrzne(response)
        if not getattr(settings, "BPP_CSP_ENABLED", False):
            return response
        if getattr(settings, "BPP_CSP_REPORT_ONLY", True):
            naglowek = NAGLOWEK_REPORT_ONLY
        else:
            naglowek = NAGLOWEK_WYMUSZAJACY
        # Widok może ustawić własną politykę — nie nadpisujemy jej.
        if NAGLOWEK_WYMUSZAJACY in response or NAGLOWEK_REPORT_ONLY in response:
            return response
        polityka = zbuduj_polityke(dodatki, request)

        ostra = None
        if czy_ostra_polityka(request, response):
            adres = adres_raportow()
            if adres:
                ostra = zbuduj_ostra_polityke(
                    dodatki,
                    adres,
                    request,
                    form_action,
                    reguly_spekulacji=ma_reguly_spekulacji(response),
                )

        if ostra is None:
            response[naglowek] = polityka
        elif naglowek == NAGLOWEK_REPORT_ONLY:
            # Dwie polityki pod tą samą nazwą nagłówka: słownik nagłówków
            # Django trzyma jedną wartość na nazwę, a CSP3 („parse
            # a serialized CSP list”) dopuszcza listę polityk rozdzieloną
            # przecinkami — przeglądarka sprawdza każdą osobno.
            response[naglowek] = f"{polityka}, {ostra}"
        else:
            response[naglowek] = polityka
            response[NAGLOWEK_REPORT_ONLY] = ostra
        return response
