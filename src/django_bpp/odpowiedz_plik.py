"""Sygnał „serwer odpowiedział” dla formularzy, które mogą zwrócić plik.

Przy odpowiedzi-pliku strona się nie przeładowuje, więc przeglądarka nie wie,
kiedy zdjąć blokadę podwójnego wysłania. Skrypt ``bpp/js/blokada-wysylania.js``
dokłada do takiego formularza pole z losowym tokenem, a odpowiedź niesie
krótkożyjące ciasteczko ``bpp_odp_<token>``, które skrypt odczytuje i kasuje.
Token w nazwie ciasteczka: kilka kart i formularzy naraz się nie myli.

Wartość ciasteczka:

- ``plik``: strona została w przeglądarce (załącznik, 204),
- ``strona``: odpowiedź zastąpi stronę (także strona błędu),
- ``blad``: status >= 400 w odpowiedzi, która strony nie zastępuje,
- ``dalej-<skrót adresu>``: przekierowanie (raporty: POST → GET z plikiem);
  właściwą wartość ustawi odpowiedź na GET pod tym adresem.
"""

import hashlib
import re
from urllib.parse import unquote, urljoin, urlsplit

from django.conf import settings

POLE = "bpp_odpowiedz"
PREFIKS = "bpp_odp_"
MAX_AGE = 60
# Przekierowanie czeka na wolny raport: proxy_read_timeout nginx-a to 300 s.
MAX_AGE_DALEJ = 360
TOKEN = re.compile(r"[0-9a-f]{32}", re.ASCII)
DALEJ = re.compile(r"dalej-[0-9a-f]{32}", re.ASCII)
PRZEKIEROWANIA = (301, 302, 303)
# Typy, które przeglądarka wyświetla zamiast zapisywać.
WYSWIETLANE = (
    "text/html",
    "text/plain",
    "image/",
    "application/json",
    "application/pdf",
    "application/xhtml+xml",
    "application/xml",
    "text/xml",
)


def _znacznik_adresu(sciezka, zapytanie):
    adres = f"{unquote(sciezka)}?{zapytanie}"
    return "dalej-" + hashlib.sha256(adres.encode()).hexdigest()[:32]


def _token_z_pola(request):
    # ``_post`` istnieje tylko, gdy ktoś (CsrfViewMiddleware, widok) już sparsował
    # formularz. Samo sięgnięcie po ``request.POST`` czytałoby treść żądania —
    # a ta bywa dużym plikiem albo należy do widoku czytającego ``request.body``.
    if request.method != "POST" or "_post" not in request.__dict__:
        return None
    token = request.POST.get(POLE, "")
    return token if TOKEN.fullmatch(token) else None


def _tokeny_czekajace_na_adres(request):
    """Przekierowanie po wysłaniu formularza doprowadziło pod ten adres."""
    if request.method != "GET":
        return []
    czekajace = {
        nazwa.removeprefix(PREFIKS): wartosc
        for nazwa, wartosc in request.COOKIES.items()
        if nazwa.startswith(PREFIKS) and DALEJ.fullmatch(wartosc)
    }
    if not czekajace:
        return []
    moj = _znacznik_adresu(request.path, request.META.get("QUERY_STRING", ""))
    return [t for t, w in czekajace.items() if w == moj and TOKEN.fullmatch(t)]


def _wynik(request, response):
    if response.status_code in PRZEKIEROWANIA and response.has_header("Location"):
        cel = urlsplit(urljoin(request.build_absolute_uri(), response["Location"]))
        if cel.netloc == request.get_host():
            return _znacznik_adresu(cel.path, cel.query)
        return "strona"
    if response.status_code in (204, 205):
        return "plik"
    typ = response.get("Content-Type", "").lower()
    zalacznik = response.get("Content-Disposition", "").lower().startswith("attachment")
    if not zalacznik and typ.startswith(WYSWIETLANE):
        return "strona"
    return "blad" if response.status_code >= 400 else "plik"


class OdpowiedzPlikMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Przed widokiem: dalsze warstwy mogą przepisać adres żądania.
        tokeny = _tokeny_czekajace_na_adres(request)
        response = self.get_response(request)
        token = _token_z_pola(request)
        if token:
            tokeny.append(token)
        if tokeny:
            wynik = _wynik(request, response)
            max_age = MAX_AGE_DALEJ if wynik.startswith("dalej-") else MAX_AGE
            for token in tokeny:
                response.set_cookie(
                    PREFIKS + token,
                    wynik,
                    max_age=max_age,
                    path="/",
                    samesite="Lax",
                    secure=settings.SESSION_COOKIE_SECURE,
                    httponly=False,
                )
        return response
