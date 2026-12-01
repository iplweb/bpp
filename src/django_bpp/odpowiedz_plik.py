"""Sygnał „strona zostaje” dla formularzy wysyłanych zwyczajnie.

Gdy odpowiedź na zwykłe wysłanie okaże się plikiem, strona się nie przeładuje
i przeglądarka nie wie, kiedy zdjąć blokadę podwójnego wysłania. Skrypt
``bpp/js/blokada-wysylania.js`` dokłada do takiego formularza pole z losowym
tokenem, a odpowiedź, która strony nie zastępuje, niesie krótkożyjące ciasteczko
``bpp_odp_<token>``: ``plik`` albo ``blad`` (status >= 400). Token w nazwie: kilka
kart i formularzy naraz się nie myli.

Strony i przekierowania ciasteczka nie dostają — blokada ma zostać do zmiany
strony. Oznaczone eksporty idą inną drogą (``django_bpp/pobieranie.py``).
"""

import re

from django.conf import settings

POLE = "bpp_odpowiedz"
PREFIKS = "bpp_odp_"
MAX_AGE = 60
TOKEN = re.compile(r"[0-9a-f]{32}", re.ASCII)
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


def _token_z_pola(request):
    # ``_post`` istnieje tylko, gdy ktoś (CsrfViewMiddleware, widok) już sparsował
    # formularz. Samo sięgnięcie po ``request.POST`` czytałoby treść żądania —
    # a ta bywa dużym plikiem albo należy do widoku czytającego ``request.body``.
    if request.method != "POST" or "_post" not in request.__dict__:
        return None
    token = request.POST.get(POLE, "")
    return token if TOKEN.fullmatch(token) else None


def _zastepuje_strone(response):
    if 300 <= response.status_code < 400:
        return True
    if response.status_code in (204, 205):
        return False
    if response.get("Content-Disposition", "").lower().startswith("attachment"):
        return False
    return response.get("Content-Type", "").lower().startswith(WYSWIETLANE)


class OdpowiedzPlikMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        token = _token_z_pola(request)
        if token and not _zastepuje_strone(response):
            response.set_cookie(
                PREFIKS + token,
                "blad" if response.status_code >= 400 else "plik",
                max_age=MAX_AGE,
                path="/",
                samesite="Lax",
                secure=settings.SESSION_COOKIE_SECURE,
                httponly=False,
            )
        return response
