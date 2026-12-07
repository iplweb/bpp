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
:data:`DODATKI` (np. znaczek Altmetric na stronie rekordu). Dotyczy to także
własnej ``BPP_CSP_POLICY``, ale tylko dyrektyw, które w niej są.
"""

from urllib.parse import urlsplit

from django.conf import settings

#: Umiarkowana polityka startowa. Szablony ładują skrypty/style z własnego
#: originu; z zewnątrz tylko: Google Analytics (opcjonalny), widget
#: dostępności UserWay, widget wsparcia Freshworks/Freshdesk i front-endowy
#: Rollbar (wysyłka raportów). Szablony mają dużo skryptów i styli inline,
#: a htmx/plotly korzystają z ewaluacji kodu — stąd na razie
#: ``'unsafe-inline'`` i ``'unsafe-eval'``.
DOMYSLNA_POLITYKA = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' "
        "https://www.googletagmanager.com https://*.userway.org "
        "https://*.freshworks.com https://*.freshdesk.com",
        "style-src 'self' 'unsafe-inline' https://*.userway.org "
        "https://*.freshworks.com https://*.freshdesk.com "
        # Czcionki z internetu w motywie z konfiguratora wyglądu.
        "https://fonts.bunny.net https://fonts.googleapis.com",
        "img-src 'self' data: blob: https:",
        "font-src 'self' data: https://*.userway.org https://*.freshworks.com "
        "https://fonts.bunny.net https://fonts.gstatic.com",
        "connect-src 'self' https://api.rollbar.com "
        "https://*.google-analytics.com https://*.analytics.google.com "
        "https://www.googletagmanager.com https://*.userway.org "
        "https://*.freshworks.com https://*.freshdesk.com",
        "frame-src 'self' https://*.userway.org https://*.freshworks.com "
        "https://*.freshdesk.com",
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
}

#: Wewnętrzny nagłówek odpowiedzi: lista nazw z :data:`DODATKI` (po
#: przecinku). Middleware go zdejmuje — nie trafia do przeglądarki. Nagłówek,
#: a nie atrybut odpowiedzi, bo ``cache_publiczny`` zapamiętuje nagłówki
#: i odtwarza je przy trafieniu (atrybut by przepadł).
NAGLOWEK_DODATKOW = "X-BPP-CSP-Dodatki"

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


def zbuduj_polityke(dodatki=()):
    polityka = getattr(settings, "BPP_CSP_POLICY", "") or domyslna_polityka()
    polityka = dopisz_dodatki(polityka, dodatki)
    report_uri = getattr(settings, "BPP_CSP_REPORT_URI", "")
    if report_uri:
        polityka = f"{polityka}; report-uri {report_uri}"
    return polityka


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        dodatki = []
        if response.has_header(NAGLOWEK_DODATKOW):
            dodatki = [
                nazwa.strip()
                for nazwa in response[NAGLOWEK_DODATKOW].split(",")
                if nazwa.strip()
            ]
            # Nagłówek wewnętrzny — nie wysyłamy go przeglądarce.
            del response[NAGLOWEK_DODATKOW]
        if not getattr(settings, "BPP_CSP_ENABLED", False):
            return response
        if getattr(settings, "BPP_CSP_REPORT_ONLY", True):
            naglowek = NAGLOWEK_REPORT_ONLY
        else:
            naglowek = NAGLOWEK_WYMUSZAJACY
        # Widok może ustawić własną politykę — nie nadpisujemy jej.
        if NAGLOWEK_WYMUSZAJACY in response or NAGLOWEK_REPORT_ONLY in response:
            return response
        response[naglowek] = zbuduj_polityke(dodatki)
        return response
