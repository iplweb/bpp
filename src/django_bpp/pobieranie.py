"""Pobieranie pliku skryptem (fetch), bez podmieniania strony.

``bpp/js/blokada-wysylania.js`` wysyła formularze eksportu z nagłówkiem
``X-BPP-Pobieranie``. Plik zapisuje sam; gdy odpowiedź plikiem nie jest,
middleware pomaga w dwóch przypadkach:

- **strona HTML** (błędy walidacji, komunikat po przekierowaniu): użytkownik ma ją
  zobaczyć, ale POST-u nie wolno powtórzyć, a komunikaty Django zostały już w niej
  zużyte. Treść czeka w sesji i zostaje oddana przy najbliższym wejściu na ten sam
  adres (ciasteczko ``bpp_strona``, jednorazowo),
- **przekierowanie na logowanie** (wygasła sesja): 401, bo skrypt nie odróżniłby
  strony logowania od zwykłej, a logowania zewnętrznego w ogóle nie zobaczy.

Musi stać wewnątrz ``SessionMiddleware``.
"""

import time
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.http import HttpResponse
from django.utils.crypto import get_random_string

from django_bpp.middleware import REDIRECT_STATUSES, login_paths

NAGLOWEK = "X-BPP-Pobieranie"
NAGLOWEK_STRONA = "X-BPP-Strona"
CIASTECZKO = "bpp_strona"
KLUCZ_SESJI = "bpp_strona"
WAZNOSC_SEKUNDY = 60
MAX_STRON = 3
# Większa strona nie trafia do sesji; skrypt otworzy wtedy jej adres od nowa.
MAX_ROZMIAR = 2 * 1024 * 1024
ZACHOWANE_NAGLOWKI = ("Content-Type", "Content-Language", "X-Frame-Options")


def _adres(request):
    return f"{unquote(request.path)}?{request.META.get('QUERY_STRING', '')}"


def _swieze(strony):
    od = time.time() - WAZNOSC_SEKUNDY
    return {t: s for t, s in strony.items() if s["czas"] > od}


def _schowaj(request, adres, response):
    if len(response.content) > MAX_ROZMIAR:
        return response
    token = get_random_string(32)
    strony = _swieze(request.session.get(KLUCZ_SESJI, {}))
    strony[token] = {
        "adres": adres,
        "czas": time.time(),
        "tresc": response.content.decode(response.charset),
        "naglowki": {n: response[n] for n in ZACHOWANE_NAGLOWKI if n in response},
    }
    request.session[KLUCZ_SESJI] = dict(list(strony.items())[-MAX_STRON:])
    response[NAGLOWEK_STRONA] = "1"
    response.set_cookie(
        CIASTECZKO,
        token,
        max_age=WAZNOSC_SEKUNDY,
        path="/",
        samesite="Lax",
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
    )
    return response


def _oddaj(request, adres):
    """Strona schowana dla tego adresu (jednorazowo) albo ``None``."""
    token = request.COOKIES.get(CIASTECZKO)
    if not token or request.method != "GET":
        return None
    strony = _swieze(request.session.get(KLUCZ_SESJI, {}))
    strona = strony.get(token)
    if strona is None or strona["adres"] != adres:
        return None
    del strony[token]
    request.session[KLUCZ_SESJI] = strony
    response = HttpResponse(strona["tresc"], headers=strona["naglowki"])
    response["Cache-Control"] = "private, no-cache"
    response.delete_cookie(CIASTECZKO, path="/", samesite="Lax")
    return response


def _to_strona(response):
    return (
        200 <= response.status_code < 300
        and not response.streaming
        and response.get("Content-Type", "").lower().startswith("text/html")
        and not response.has_header("Content-Disposition")
    )


class PobieranieMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Przed widokiem: dalsze warstwy mogą przepisać adres żądania.
        adres = _adres(request)
        if request.headers.get(NAGLOWEK) != "1":
            skryptowe = "HX-Request" in request.headers or (
                request.headers.get("X-Requested-With") == "XMLHttpRequest"
            )
            schowana = None if skryptowe else _oddaj(request, adres)
            return schowana or self.get_response(request)

        response = self.get_response(request)
        if (
            response.status_code in REDIRECT_STATUSES
            and urlsplit(response.get("Location", "")).path in login_paths()
        ):
            return HttpResponse(status=401)
        if _to_strona(response):
            return _schowaj(request, adres, response)
        return response
