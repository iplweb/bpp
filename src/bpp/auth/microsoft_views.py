"""Widoki logowania Microsoft z ``state`` związanym z przeglądarką.

Biblioteka django-microsoft-auth podpisuje ``state``, ale w callbacku sprawdza
tylko kształt zawartego w nim tokenu. Podpisany ``state`` nie jest więc związany
z przeglądarką, która zaczęła logowanie. BPP dokłada do ``state`` losowy
``nonce`` i zapisuje go w ciasteczku; callback przyjmuje odpowiedź Microsoftu
tylko wtedy, gdy ``nonce`` ze ``state`` zgadza się z ciasteczkiem.

Microsoft odsyła wynik formularzem POST (``response_mode=form_post``) z innej
domeny, dlatego ciasteczko musi mieć ``SameSite=None`` (a więc i ``Secure``).
Przeglądarki traktują ``http://localhost`` jako bezpieczny kontekst, więc
logowanie na lokalnej instancji działa tak samo.

Moduł importuje ``microsoft_auth``, więc ładuje się go tylko wtedy, gdy
pakiet jest zainstalowany (``bpp.auth.microsoft_urls``).
"""

import secrets

from django.core.signing import dumps
from django.middleware.csrf import get_token
from django.shortcuts import redirect
from django.utils.crypto import constant_time_compare
from microsoft_auth import views
from microsoft_auth.client import MicrosoftClient

NONCE_COOKIE = "bpp_ms_nonce"
NONCE_MAX_AGE = 300  # tyle samo, ile ważny jest podpis state w bibliotece
NONCE_COOKIE_PATH = "/microsoft/"


def podpisany_state(request, next_url=None):
    """Zwróć ``(podpisany_state, nonce)`` dla nowego logowania Microsoft."""
    nonce = secrets.token_urlsafe(32)
    state = {"token": get_token(request), "nonce": nonce}
    if next_url:
        state["next"] = next_url
    return dumps(state, salt="microsoft_auth"), nonce


def ustaw_ciasteczko_nonce(response, nonce):
    response.set_cookie(
        NONCE_COOKIE,
        nonce,
        max_age=NONCE_MAX_AGE,
        path=NONCE_COOKIE_PATH,
        secure=True,
        httponly=True,
        samesite="None",
    )
    return response


def nonce_pasuje(request, state):
    nonce = state.get("nonce")
    cookie = request.COOKIES.get(NONCE_COOKIE)
    if not isinstance(nonce, str) or not nonce or not cookie:
        return False
    return constant_time_compare(nonce, cookie)


def to_ms_redirect(request):
    """Początek logowania: przekierowanie do Microsoftu z ciasteczkiem nonce."""
    from bpp.views.microsoft_auth_redirect import _safe_next

    signed_state, nonce = podpisany_state(
        request, _safe_next(request, request.GET.get("next"))
    )
    microsoft = MicrosoftClient(state=signed_state, request=request)
    auth_url = microsoft.authorization_url()[0]
    return ustaw_ciasteczko_nonce(redirect(auth_url), nonce)


class _StateZwiazanyZPrzegladarka:
    def _check_csrf(self, state):
        super()._check_csrf(state)
        if "error" not in self.context["message"] and not nonce_pasuje(
            self.request, state
        ):
            self.context["message"] = {"error": "bad_state"}

    def post(self, request):
        response = super().post(request)
        response.delete_cookie(NONCE_COOKIE, path=NONCE_COOKIE_PATH, samesite="None")
        return response


class AuthenticateCallbackView(
    _StateZwiazanyZPrzegladarka, views.AuthenticateCallbackView
):
    pass


class AuthenticateCallbackRedirect(
    _StateZwiazanyZPrzegladarka, views.AuthenticateCallbackRedirect
):
    pass
