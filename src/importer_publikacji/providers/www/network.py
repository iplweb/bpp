"""Pobieranie strony WWW + walidacja URL (z ochroną przed SSRF).

Cała logika bezpieczeństwa mieszka w :mod:`bpp.util.bezpieczny_http`
(wspólna dla wszystkich providerów importera). Ten moduł zachowuje
dotychczasowe nazwy funkcji używane przez providery WWW, DSpace i
Omega-PSIR oraz dodaje wygodę dla wklejanych adresów (``http://`` i adres
bez schematu → ``https://``).
"""

import requests
from bs4 import BeautifulSoup

from bpp.util import bezpieczny_http, przypinanie_dns
from bpp.util.bezpieczny_http import NiedozwolonyAdres
from bpp.util.ssrf import ip_is_public

FETCH_TIMEOUT = bezpieczny_http.TIMEOUT
MAX_REDIRECTS = bezpieczny_http.MAX_PRZEKIEROWAN
MAX_RESPONSE_BYTES = bezpieczny_http.MAX_BAJTOW
TOTAL_DEADLINE = bezpieczny_http.DEADLINE

#: Limity dla strony HTML. Parser buduje drzewo wielokrotnie większe od
#: tekstu: 10 MB samych ``<b>`` (10 KB po gzip) to ok. 2 GB pamięci workera
#: i minuty pracy. Strony publikacji mają kilkaset KB i kilkadziesiąt tysięcy
#: znaczników; ponad limit — odmowa przed parsowaniem.
MAX_HTML_BYTES = 5 * 1024 * 1024
MAX_ZNACZNIKOW_HTML = 200_000

#: Komunikat dla redaktora, gdy strona przekracza limity.
ZA_DUZA_STRONA_MESSAGE = (
    "Strona jest za duża albo ma za dużo znaczników HTML, żeby importer "
    "mógł ją przetworzyć. Podaj adres strony jednej publikacji."
)

_pin = przypinanie_dns._pin
_pin_host = przypinanie_dns.przypnij_host
_ip_is_public = ip_is_public


#: Komunikat dla użytkownika, gdy URL ma niedozwolony schemat albo port.
HTTPS_ONLY_MESSAGE = (
    "Importer pobiera dane wyłącznie przez HTTPS na standardowym porcie 443. "
    "Podaj adres zaczynający się od „https://” bez numeru portu "
    "(adresy „http://” bez portu są automatycznie zamieniane na „https://”)."
)


def _safe_resolve(hostname: str | None) -> list[str] | None:
    """Adresy IPv4 hosta, gdy KAŻDY jest publiczny; inaczej ``None``."""
    if not hostname:
        return None
    try:
        return bezpieczny_http.bezpieczne_adresy(hostname)
    except NiedozwolonyAdres:
        return None


def _host_is_safe(hostname: str | None) -> bool:
    """True tylko gdy KAŻDY adres, na który rozwiązuje się host, jest
    publicznym IPv4."""
    return _safe_resolve(hostname) is not None


def _schemat_i_port(url: str) -> str:
    """Zamień ``http://host[:80]/…`` na ``https://host/…``; inne schematy i
    porty zostawia bez zmian (odrzuci je walidacja).

    Działa na napisie, bez ``urlparse``: kanoniczną postać i tak buduje
    :func:`bezpieczny_http.sprawdz_url`."""
    schemat, sep, reszta = url.partition("://")
    if not sep or schemat.lower() != "http":
        return url
    koniec = len(reszta)
    for znak in "/?#":
        i = reszta.find(znak)
        if i != -1:
            koniec = min(koniec, i)
    autorytet, ogon = reszta[:koniec], reszta[koniec:]
    if autorytet.endswith(":80"):
        autorytet = autorytet[:-3]
    elif ":" in autorytet.rpartition("@")[2]:
        # Inny port przy http:// — nie przepisujemy, walidacja odrzuci.
        return url
    return f"https://{autorytet}{ogon}"


def _normalizuj(url: str) -> str:
    """Kanoniczny adres https albo :class:`NiedozwolonyAdres` z czytelnym
    komunikatem."""
    url = _schemat_i_port(url)
    if url.partition("://")[0].lower() != "https":
        raise NiedozwolonyAdres(HTTPS_ONLY_MESSAGE)
    try:
        return bezpieczny_http.sprawdz_url(url)
    except NiedozwolonyAdres as e:
        if "port" in str(e):
            raise NiedozwolonyAdres(HTTPS_ONLY_MESSAGE) from None
        raise


def _https_only(url: str) -> str | None:
    """Kanoniczny adres ``https`` na porcie 443 albo ``None``.

    * ``https://host/…`` lub ``https://host:443/…`` → postać kanoniczna;
    * ``http://host/…`` lub ``http://host:80/…`` → ``https://host/…``;
    * inny schemat lub port, dane logowania, adres IP, IPv6, znaki
      niedozwolone → ``None``.
    """
    try:
        return _normalizuj(url)
    except NiedozwolonyAdres:
        return None


def url_transport_error(url: str) -> str | None:
    """Czytelny komunikat, gdy URL (z jawnym schematem) jest niedozwolony;
    ``None`` gdy jest w porządku albo nie ma schematu (o reszcie decyduje
    zwykła walidacja)."""
    url = (url or "").strip()
    if "://" not in url:
        return None
    try:
        _normalizuj(url)
    except NiedozwolonyAdres as e:
        return str(e)
    return None


def safe_get(
    url: str,
    *,
    timeout: int = FETCH_TIMEOUT,
    headers: dict | None = None,
) -> requests.Response | None:
    """GET przez :func:`bezpieczny_http.get` — finalna odpowiedź 2xx albo
    ``None`` (adres niedozwolony na dowolnym hopie, błąd sieci, 4xx/5xx,
    za duże ciało, przekroczony czas, za dużo przekierowań)."""
    try:
        resp = bezpieczny_http.get(url, timeout=timeout, headers=headers)
    except (NiedozwolonyAdres, requests.RequestException):
        return None
    if not 200 <= resp.status_code < 300:
        return None
    return resp


class ZaDuzaStrona(Exception):
    """Strona przekracza :data:`MAX_HTML_BYTES` albo
    :data:`MAX_ZNACZNIKOW_HTML`."""


def _fetch_page(
    url: str,
) -> tuple[str, BeautifulSoup] | None:
    """Pobierz stronę i zwróć (html, soup). SSRF-guard w ``safe_get``.

    Rzuca :class:`ZaDuzaStrona`, gdy strona przekracza limity rozmiaru
    albo liczby znaczników (sprawdzane przed parsowaniem)."""
    try:
        resp = bezpieczny_http.get(url, max_bajtow=MAX_HTML_BYTES)
    except bezpieczny_http.ZbytDuzaOdpowiedz:
        raise ZaDuzaStrona from None
    except (NiedozwolonyAdres, requests.RequestException):
        return None
    if not 200 <= resp.status_code < 300:
        return None
    html = resp.text
    if html.count("<") > MAX_ZNACZNIKOW_HTML:
        raise ZaDuzaStrona
    soup = BeautifulSoup(html, "html.parser")
    return html, soup


def _validate_url(url: str) -> str | None:
    """Waliduj i znormalizuj URL. ``None`` gdy URL jest niepoprawny albo
    wskazuje na adres nie-publiczny (sprawdzane też ponownie przy fetchu)."""
    url = (url or "").strip()
    if not url:
        return None
    if "://" not in url:
        url = "https://" + url
    url = _https_only(url)
    if url is None:
        return None
    if not _host_is_safe(bezpieczny_http.host_z_url(url)):
        return None
    return url
