import hashlib
import logging
from urllib.parse import urlencode

from django.apps import apps
from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, logout
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext, gettext_lazy
from django.views import View
from django.views.decorators.cache import never_cache

from django_bpp.external_auth import (
    EXTERNAL_AUTH_BACKENDS,
    MICROSOFT_BACKEND,
    MICROSOFT_LEGACY_BACKEND,
    OIDC_BACKEND,
    ORCID_BACKEND,
)
from dwuskladnikowe.logowanie import ADRES_USTAWIEN, DrugiKrokMixin, brakuje_2fa

logger = logging.getLogger(__name__)


class HTMXAwareLoginView(DrugiKrokMixin, LoginView):
    """BPP login form view.

    HTMX requests never get this form rendered into a fragment:
    ``django_bpp.middleware.HtmxLoginRedirectMiddleware`` answers them (and
    every login redirect of an anonymous HTMX request) with ``HX-Redirect``,
    which makes the browser navigate to the login page as a whole.
    """


def _redirect_preserving_next(request, base_url):
    """Przekieruj na ``base_url``, przekazując dalej ``next`` tylko wtedy,
    gdy wskazuje na ten host (obcy adres jest pomijany)."""
    nxt = request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(
        nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return HttpResponseRedirect(f"{base_url}?{urlencode({'next': nxt})}")
    return HttpResponseRedirect(base_url)


@method_decorator(never_cache, name="dispatch")
class MicrosoftLoginRedirectView(View):
    """Domyślne logowanie przy globalnym Microsofcie: odbicie na Microsoft
    z ``next`` przefiltrowanym przez ``_redirect_preserving_next``.

    Wcześniejszy ``RedirectView`` przekierowywał każdą metodę, także POST
    (np. formularz lub zakładka wysyłające POST na ``/accounts/login/``).
    POST zostaje więc obsłużony tak samo jak GET: bez czytania treści
    żądania (``next`` tylko z adresu), sam redirect (303 → przeglądarka
    przechodzi dalej GET-em), więc nic się nie zmienia po stronie serwera.
    """

    def get(self, request, *args, **kwargs):
        return _redirect_preserving_next(
            request, reverse("microsoft_auth:to-auth-redirect")
        )

    def post(self, request, *args, **kwargs):
        response = self.get(request, *args, **kwargs)
        response.status_code = 303
        return response


@method_decorator(never_cache, name="dispatch")
class InstitutionalLoginView(View):
    """Per-uczelnia dyspozytor logowania (używany jako ``login_form``).

    Precedencja: OIDC (gateowany po skrócie uczelni) > Microsoft (globalny) >
    formularz BPP. Dzięki temu w instalacji wielouczelnianej domena uczelni z
    OIDC odbija na Keycloaka, domeny pod Microsoftem na Microsoft, a reszta
    dostaje lokalny formularz — wszystko z jednego procesu, decydowane na
    podstawie ``request._uczelnia``.

    ``oidc_enabled_for_request`` to wspólne źródło prawdy z context processorem
    rysującym menu, więc to, co widać, zgadza się z tym, dokąd kieruje login.
    """

    def dispatch(self, request, *args, **kwargs):
        from oidc_integration.access import oidc_enabled_for_request

        if oidc_enabled_for_request(request):
            return _redirect_preserving_next(
                request, reverse("oidc_authentication_init")
            )
        if apps.is_installed("microsoft_auth"):
            return _redirect_preserving_next(
                request, reverse("microsoft_auth:to-auth-redirect")
            )

        # Brak logowania instytucjonalnego dla tej uczelni — formularz BPP.
        from bpp.forms import MyAuthenticationForm

        return HTMXAwareLoginView.as_view(authentication_form=MyAuthenticationForm)(
            request, *args, **kwargs
        )


class MicrosoftLogoutView(View):
    """
    Custom logout view for Microsoft authentication.

    This view properly handles logout by:
    1. Clearing the Django session using logout()
    2. Redirecting to Microsoft logout endpoint with post_logout_redirect_uri

    Świadomość OIDC: w trybie mieszanym (``microsoft_auth`` +
    ``oidc_integration``) to TEN widok obsługuje ``/logout/`` dla wszystkich
    backendów (patrz ``django_bpp/urls.py``). Dlatego sam rozpoznaje sesję
    OIDC i kieruje ją na RP-Initiated Logout Keycloaka zamiast na logout
    Microsoftu — inaczej user zalogowany przez Keycloaka zostawałby z żywą
    sesją SSO w Keycloaku (cicha re-autoryzacja przy kolejnym logowaniu).
    """

    def get(self, request):
        return self._logout(request)

    def post(self, request):
        return self._logout(request)

    def _oidc_logout_url(self, request):
        """URL wylogowania z Keycloaka dla sesji OIDC, albo ``None`` dla innych.

        Sesja OIDC rozpoznawana po ``BACKEND_SESSION_KEY`` == ścieżce backendu
        OIDC — co jest możliwe tylko, gdy ``oidc_integration`` jest aktywne, więc
        osobny ``apps.is_installed`` jest zbędny. MUSI być wołane PRZED
        ``logout()``: ``build_provider_logout_url`` czyta ``oidc_id_token`` z
        sesji, której ``logout()`` już by nie miał.
        """
        from oidc_integration.views import OIDC_BACKEND_PATH

        if request.session.get(BACKEND_SESSION_KEY) != OIDC_BACKEND_PATH:
            return None

        from oidc_integration.logout import build_provider_logout_url

        return build_provider_logout_url(request)

    def _logout(self, request):
        """Perform the logout process"""
        # If user is not authenticated, redirect to post-logout URI without calling logout
        if not request.user.is_authenticated:
            post_logout_redirect_uri = self._get_post_logout_redirect_uri(request)
            logger.info(
                "User not authenticated, redirecting directly to post-logout URI"
            )
            return HttpResponseRedirect(post_logout_redirect_uri)

        # Sesja OIDC → wyloguj z Keycloaka, nie z Microsoftu (URL przed logout(),
        # bo czyta id_token z sesji).
        oidc_logout_url = self._oidc_logout_url(request)
        if oidc_logout_url is not None:
            logout(request)
            logger.info("OIDC session cleared from Django, redirecting to Keycloak")
            return HttpResponseRedirect(oidc_logout_url)

        # Clear Django session first
        logout(request)
        logger.info("User session cleared from Django")

        # Build the Microsoft logout URL with redirect
        logout_url = "https://login.microsoftonline.com/common/oauth2/v2.0/logout"

        # Determine the post-logout redirect URI
        post_logout_redirect_uri = self._get_post_logout_redirect_uri(request)

        # Build the full logout URL with parameters
        params = {"post_logout_redirect_uri": post_logout_redirect_uri}

        full_logout_url = f"{logout_url}?{urlencode(params)}"

        logger.info(f"Redirecting to Microsoft logout: {full_logout_url}")

        return HttpResponseRedirect(full_logout_url)

    def _get_post_logout_redirect_uri(self, request):
        """
        Get the URI to redirect to after Microsoft logout.

        Priority:
        1. MICROSOFT_AUTH_LOGOUT_REDIRECT_URL setting
        2. LOGIN_REDIRECT_URL setting
        3. Home page ('/')
        """
        if hasattr(settings, "MICROSOFT_AUTH_LOGOUT_REDIRECT_URL"):
            redirect_path = settings.MICROSOFT_AUTH_LOGOUT_REDIRECT_URL
        elif hasattr(settings, "LOGIN_REDIRECT_URL"):
            redirect_path = settings.LOGIN_REDIRECT_URL
        else:
            redirect_path = "/"

        # Build absolute URI
        return request.build_absolute_uri(redirect_path)


EXTERNAL_PROVIDER_URLS = {
    MICROSOFT_BACKEND: (
        "Microsoft",
        "https://myaccount.microsoft.com/",
    ),
    MICROSOFT_LEGACY_BACKEND: (
        "Microsoft",
        "https://myaccount.microsoft.com/",
    ),
    ORCID_BACKEND: (
        "ORCID",
        "https://orcid.org/my-orcid",
    ),
}


class SmartPasswordChangeView(View):
    """Przekierowuje do odpowiedniej strony zmiany hasła
    w zależności od backendu, którym użytkownik się zalogował."""

    @staticmethod
    def _external_provider_info(backend):
        """Zwróć ``(nazwa_dostawcy, url_panelu_konta)`` dla zewnętrznego backendu.

        Dla OIDC (Keycloak) URL panelu konta zależy od instalacji (wyliczany z
        issuera realmu), więc bierzemy go z ustawień, a nie z mapy statycznej.
        Każdy backend z ``EXTERNAL_AUTH_BACKENDS`` MUSI dostać tu odpowiedź — brak
        wpisu nie może kończyć się ``KeyError`` (to był właśnie błąd 500 dla kont
        zalogowanych przez Keycloaka). Pusty URL jest dopuszczalny: szablon po
        prostu nie pokaże wtedy przycisku „Zarządzaj kontem".
        """
        if backend in EXTERNAL_PROVIDER_URLS:
            return EXTERNAL_PROVIDER_URLS[backend]
        if backend == OIDC_BACKEND:
            return (
                gettext_lazy("system logowania uczelni (Keycloak)"),
                getattr(settings, "OIDC_ACCOUNT_CONSOLE_URL", "") or "",
            )
        # Nieznany zewnętrzny backend: nie wywalaj 500, pokaż ogólny komunikat.
        return (gettext_lazy("zewnętrznego dostawcę tożsamości"), "")

    def dispatch(self, request, *args, **kwargs):
        backend = request.session.get(BACKEND_SESSION_KEY, "")
        if backend in EXTERNAL_AUTH_BACKENDS:
            provider, url = self._external_provider_info(backend)
            return render(
                request,
                "registration/password_change_external.html",
                {"provider": provider, "url": url},
            )
        # Klasyczne logowanie -- oryginalny formularz password_policies
        from password_policies.views import PasswordChangeFormView

        from django_bpp.forms import BppPasswordChangeForm

        return PasswordChangeFormView.as_view(form_class=BppPasswordChangeForm)(
            request, *args, **kwargs
        )


def is_superuser(request):
    """Authorization endpoint for nginx auth_request.

    Returns:
    - 401 Unauthorized: user not authenticated (nginx -> formularz logowania)
    - 403 Forbidden: user authenticated but not superuser, or has to set up
      required 2FA first (nginx -> strona ``brak_uprawnien``)
    - 200 OK: user is superuser (with X-WEBAUTH-* headers)
    """
    if not request.user.is_authenticated:
        return HttpResponse("unauthorized", status=401)

    if not request.user.is_superuser:
        return HttpResponse("forbidden", status=403)

    if brakuje_2fa(request):
        # nginx -> ``brak_uprawnien``, a stamtąd do ustawiania 2FA.
        return HttpResponse("2fa required", status=403)

    resp = HttpResponse("ok")
    resp["X-WEBAUTH-USER"] = request.user.get_username()
    resp["X-WEBAUTH-EMAIL"] = request.user.email or ""
    resp["X-WEBAUTH-NAME"] = request.user.get_full_name() or request.user.get_username()
    return resp


def brak_uprawnien(request):
    """Strona 403 dla zalogowanych, którzy nie są superuserami.

    ``is_superuser`` zwraca nginksowi samo 403 — bez tej strony użytkownik
    widziałby generyczny błąd webserwera i nie dowiedziałby się, że problem
    leży w koncie, na które jest właśnie zalogowany (typowo: konto redaktora
    zamiast administratora). nginx wchodzi tu wewnętrznym przekierowaniem
    (``error_page 403``), więc adres w przeglądarce się nie zmienia, a status
    odpowiedzi pozostaje 403 — celowo, żeby nie udawać sukcesu przed
    klientami innymi niż przeglądarka.

    Superużytkownik, który ma dopiero ustawić wymagane 2FA, trafia na stronę
    ustawień w głównej aplikacji.
    """
    if request.user.is_authenticated and brakuje_2fa(request):
        return HttpResponseRedirect(ADRES_USTAWIEN)
    return render(request, "auth_server/forbidden.html", status=403)


class RateLimitedPasswordResetFormView:
    """Owija ``PasswordResetFormView`` limitami żądań (M5, audyt 2026-07).

    Bez limitu endpoint resetu hasła pozwala na wysyłkę nieograniczonej liczby
    maili resetu na dowolny adres, wzmacnianą przez kolejkę Celery. Dwa
    liczniki cache-based (okno godzinne; w produkcji cache to Redis):

    - per IP (``RATELIMIT_MAX``) — przekroczenie daje 429, zanim w ogóle
      patrzymy na e-mail;
    - per adres e-mail (``EMAIL_RATELIMIT_MAX``, klucz z hasha
      znormalizowanego adresu) — przekroczenie NIE zmienia odpowiedzi:
      użytkownik dostaje to samo przekierowanie co zwykle, tylko mail nie
      wychodzi. Formularz (``BppPasswordResetForm``) nie zdradza też, czy
      konto istnieje.

    Liczniki są atomowe (``cache.add`` + ``cache.incr``). Pod DummyCache
    (dev/test) throttling jest no-op — świadomie, spójnie z resztą
    throttlingu w projekcie.
    """

    RATELIMIT_MAX = 5
    EMAIL_RATELIMIT_MAX = 3
    RATELIMIT_WINDOW = 60 * 60  # 1 godzina

    @classmethod
    def _zuzyj_limit(cls, key, limit):
        """Atomowo zwiększa licznik ``key``; ``True`` gdy mieści się w limicie."""
        cache.add(key, 0, cls.RATELIMIT_WINDOW)
        try:
            count = cache.incr(key)
        except ValueError:
            # Klucz wygasł między add() a incr() albo backend nie przechowuje
            # danych (DummyCache) — traktujemy jak pierwsze żądanie w oknie.
            cache.set(key, 1, cls.RATELIMIT_WINDOW)
            count = 1
        return count <= limit

    @staticmethod
    def _klucz_email(email):
        znormalizowany = (email or "").strip().lower()
        skrot = hashlib.sha256(znormalizowany.encode("utf-8")).hexdigest()
        return f"pwreset-rl-email:{skrot}"

    @classmethod
    def as_view(cls, **initkwargs):
        from password_policies.views import PasswordResetFormView

        from django_bpp.client_ip import get_client_ip
        from django_bpp.forms import BppPasswordResetForm

        class _LimitowanyPerEmail(PasswordResetFormView):
            form_class = BppPasswordResetForm

            def form_valid(self, form):
                klucz = cls._klucz_email(form.cleaned_data.get("email"))
                if not cls._zuzyj_limit(klucz, cls.EMAIL_RATELIMIT_MAX):
                    # Ta sama odpowiedź co przy wysyłce — bez maila.
                    return HttpResponseRedirect(self.get_success_url())
                return super().form_valid(form)

        base_view = _LimitowanyPerEmail.as_view(**initkwargs)

        def _view(request, *args, **kwargs):
            if request.method == "POST":
                ip = get_client_ip(request) or "unknown"
                if not cls._zuzyj_limit(f"pwreset-rl:{ip}", cls.RATELIMIT_MAX):
                    resp = HttpResponse(
                        gettext(
                            "Zbyt wiele żądań resetu hasła z tego adresu. "
                            "Spróbuj ponownie później."
                        ),
                        status=429,
                        content_type="text/plain; charset=utf-8",
                    )
                    resp["Retry-After"] = str(cls.RATELIMIT_WINDOW)
                    return resp
            return base_view(request, *args, **kwargs)

        return _view
