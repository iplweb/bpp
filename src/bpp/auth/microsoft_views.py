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

Ciasteczko powstaje na hoście, z którego wystartowało logowanie, a Microsoft
odsyła odpowiedź na adres zwrotny zbudowany przez bibliotekę z
``Site.objects.get_current()`` (``SITE_ID``). Start logowania na innym hoście
(alias, ``www``, domena innej uczelni) najpierw przekierowuje więc na host
adresu zwrotnego, z tym samym (zwalidowanym) ``next`` — dopiero tam powstaje
``state`` i ciasteczko.

Odpowiedzi callbacku nie odbijają treści z parametrów żądania: błąd
z Microsoftu (``error``, ``error_description``) trafia tylko do logów (sam kod
błędu i kod ``AADSTS``, bez opisu, który bywa z adresem e-mail), a użytkownik
dostaje stały komunikat. Callback z przekierowaniem (``from-auth-redirect``)
odsyła wtedy na formularz logowania BPP (``local_login_form``), a komunikat
pokazuje przez ``django.contrib.messages`` — powód odmowy od backendu, jeśli
go podał, w przeciwnym razie stały tekst dla kodu błędu.

Moduł importuje ``microsoft_auth``, więc ładuje się go tylko wtedy, gdy
pakiet jest zainstalowany (``bpp.auth.microsoft_urls``).
"""

import json
import logging
import re
import secrets
from urllib.parse import urlencode, urlsplit, urlunsplit

from django.contrib import messages as django_messages
from django.contrib.sites.models import Site
from django.core.signing import dumps
from django.middleware.csrf import CSRF_TOKEN_LENGTH, get_token
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from microsoft_auth import views
from microsoft_auth.client import MicrosoftClient
from microsoft_auth.utils import get_scheme

from bpp.auth.microsoft import komunikat_odmowy_dodany

logger = logging.getLogger(__name__)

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


def domena_callbacku(request):
    """Domena adresu zwrotnego — ta sama, którą wybiera biblioteka
    (``MicrosoftClient._get_redirect_uri``)."""
    try:
        site = Site.objects.get_current(request)
    except Site.DoesNotExist:
        site = Site.objects.first()
    return site.domain if site is not None else None


def _sciezka_wzgledna(next_url):
    """``next`` (już zwalidowane dla bieżącego hosta) jako ścieżka względna."""
    if not next_url:
        return None
    czesci = urlsplit(next_url)
    # Wiodące ukośniki zwijamy do jednego — ``//host`` byłoby adresem
    # względnym względem protokołu, czyli obcym hostem.
    sciezka = "/" + czesci.path.lstrip("/")
    return urlunsplit(("", "", sciezka, czesci.query, czesci.fragment))


def adres_startu_na_hoscie_callbacku(request, next_url):
    """Adres tego samego startu logowania na hoście adresu zwrotnego albo
    ``None``, gdy żądanie już jest na tym hoście."""
    domena = domena_callbacku(request)
    if domena is None or request.get_host().lower() == domena.lower():
        return None
    parametry = {}
    sciezka = _sciezka_wzgledna(next_url)
    if sciezka:
        parametry["next"] = sciezka
    url = f"{get_scheme(request)}://{domena}{request.path}"
    if parametry:
        url += "?" + urlencode(parametry)
    return url


@never_cache
def to_ms_redirect(request):
    """Początek logowania: przekierowanie do Microsoftu z ciasteczkiem nonce."""
    from bpp.views.microsoft_auth_redirect import _safe_next

    next_url = _safe_next(request, request.GET.get("next"))
    na_host_callbacku = adres_startu_na_hoscie_callbacku(request, next_url)
    if na_host_callbacku is not None:
        return redirect(na_host_callbacku)

    signed_state, nonce = podpisany_state(request, next_url)
    microsoft = MicrosoftClient(state=signed_state, request=request)
    auth_url = microsoft.authorization_url()[0]
    return ustaw_ciasteczko_nonce(redirect(auth_url), nonce)


KOMUNIKATY_BLEDOW = {
    "bad_state": (
        "Sesja logowania wygasła albo została rozpoczęta w innej przeglądarce. "
        "Spróbuj zalogować się ponownie."
    ),
    "missing_code": (
        "Microsoft nie przekazał danych logowania. Spróbuj zalogować się ponownie."
    ),
    "login_failed": (
        "Nie udało się zalogować kontem Microsoft. Spróbuj ponownie później "
        "albo skontaktuj się z administratorem."
    ),
    "microsoft_error": (
        "Logowanie przez Microsoft nie powiodło się. Spróbuj ponownie później "
        "albo skontaktuj się z administratorem."
    ),
}

_KOD_BLEDU = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_KOD_AADSTS = re.compile(r"AADSTS\d{1,8}")


def _kod_bledu_do_logu(error):
    if isinstance(error, str) and _KOD_BLEDU.fullmatch(error):
        return error
    return "<nieprawidłowy>"


def _kod_aadsts_do_logu(error_description):
    if isinstance(error_description, str):
        trafienie = _KOD_AADSTS.search(error_description)
        if trafienie:
            return trafienie.group(0)
    return "-"


class _StateZwiazanyZPrzegladarka:
    # Stałe komunikaty po polsku zamiast tekstów biblioteki; klucze to
    # wszystkie kody błędów, jakie może zobaczyć użytkownik.
    messages = KOMUNIKATY_BLEDOW

    # Microsoft odsyła wynik formularzem POST z własnej domeny, więc callback
    # nie może wymagać tokenu CSRF (biblioteka też ma tu ``csrf_exempt``).
    # Przed podrobionym POST-em chronią podpisany ``state`` i ``nonce``
    # z ciasteczka. Nadpisany ``dispatch`` musi powtórzyć oba dekoratory —
    # ``as_view()`` bierze atrybuty tylko z efektywnego ``dispatch``.
    @method_decorator(csrf_exempt)
    @method_decorator(never_cache)
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def _check_csrf(self, state):
        # Jak w bibliotece, ale bez logowania zawartości ``state`` (token
        # CSRF, nonce) — i z porównaniem nonce z ciasteczkiem.
        token = state.get("token", "")
        if not (
            isinstance(token, str)
            and len(token) == CSRF_TOKEN_LENGTH
            and re.search("[a-zA-Z0-9]", token)
            and nonce_pasuje(self.request, state)
        ):
            self.context["message"] = {"error": "bad_state"}

    def _check_microsoft_response(self, error, error_description):
        if "error" in self.context["message"] or error is None:
            return
        # Szczegóły tylko do logu: kod błędu OAuth i kod AADSTS, bez opisu
        # (bywa w nim adres e-mail użytkownika).
        logger.warning(
            "Logowanie Microsoft: błąd %s (%s)",
            _kod_bledu_do_logu(error),
            _kod_aadsts_do_logu(error_description),
        )
        self.context["message"] = {"error": "microsoft_error"}

    def _odpowiedz_bledu(self, response):
        return response

    def post(self, request):
        response = super().post(request)
        if response.status_code >= 400:
            response = self._odpowiedz_bledu(response)
            response["X-Content-Type-Options"] = "nosniff"
        response.delete_cookie(NONCE_COOKIE, path=NONCE_COOKIE_PATH, samesite="None")
        return response


class AuthenticateCallbackView(
    _StateZwiazanyZPrzegladarka, views.AuthenticateCallbackView
):
    pass


class AuthenticateCallbackRedirect(
    _StateZwiazanyZPrzegladarka, views.AuthenticateCallbackRedirect
):
    def _odpowiedz_bledu(self, response):
        # Biblioteka zwraca tu JSON jako ``text/html`` ze statusem 400.
        # Zamiast tego: powrót na formularz logowania BPP z komunikatem.
        # Nie ``login_form`` — przy logowaniu Microsoft odbija on z powrotem
        # na Microsoft, a ten (z aktywną sesją) od razu na ten sam błąd.
        from bpp.views.microsoft_auth_redirect import _safe_next

        if not komunikat_odmowy_dodany(self.request):
            kod = json.loads(str(self.context["message"]))["microsoft_auth"].get(
                "error"
            )
            django_messages.error(
                self.request,
                KOMUNIKATY_BLEDOW.get(kod, KOMUNIKATY_BLEDOW["login_failed"]),
                fail_silently=True,
            )
        url = reverse("local_login_form")
        next_url = _safe_next(self.request, self.context.get("next"))
        if next_url:
            url += "?" + urlencode({"next": next_url})
        return redirect(url)
