"""Zatrzymuje sesję, która ma najpierw ustawić wymagane 2FA."""

from django.http import HttpResponse, HttpResponseRedirect
from django.urls import NoReverseMatch, reverse
from django.utils.deprecation import MiddlewareMixin
from loginas.utils import is_impersonated_session

from dwuskladnikowe.logowanie import (
    ADRES_USTAWIEN,
    SESJA_WYMOG_DALEJ,
    brakuje_2fa,
)

#: Potrzebne samym stronom ustawień (albo sondom), nie dają dostępu do danych.
DOZWOLONE_PREFIKSY = (
    ADRES_USTAWIEN,
    "/static/",
    "/session_security/",
    "/health/",
    "/favicon.ico",
    "/apple-touch-icon",
)
#: Wylogowanie, język i zmiana hasła (może być wymuszona równocześnie z 2FA).
DOZWOLONE_WIDOKI = (
    "logout",
    "admin:logout",
    "set_language",
    "password_change",
    "password_change_done",
    "admin:password_change",
    "admin:password_change_done",
)


def _dozwolone(sciezka):
    if sciezka.startswith(DOZWOLONE_PREFIKSY):
        return True
    for nazwa in DOZWOLONE_WIDOKI:
        try:
            if sciezka == reverse(nazwa):
                return True
        except NoReverseMatch:
            continue  # nie każda konfiguracja ma wszystkie te widoki
    return False


class Wymog2FAMiddleware(MiddlewareMixin):
    def process_request(self, request):
        if (
            not request.user.is_authenticated
            # „Zaloguj jako”: administrator nie ustawi 2FA za kogoś.
            or is_impersonated_session(request)
            or not brakuje_2fa(request)
        ):
            return None
        # Dla szablonów: wyjaśnienie, skąd się tu wzięli.
        request.brakuje_2fa = True
        if _dozwolone(request.path_info):
            return None
        if request.headers.get("HX-Request"):
            # Przekierowanie HTMX wkleiłby w fragment strony.
            odpowiedz = HttpResponse()
            odpowiedz["HX-Redirect"] = ADRES_USTAWIEN
            return odpowiedz
        if request.method == "GET" and "text/html" in request.headers.get("Accept", ""):
            request.session[SESJA_WYMOG_DALEJ] = request.get_full_path()
        return HttpResponseRedirect(ADRES_USTAWIEN)
