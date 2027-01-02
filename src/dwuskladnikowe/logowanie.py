"""Zatrzymanie logowania między hasłem a drugim składnikiem.

Po poprawnym haśle konto z 2FA **nie jest logowane**: w sesji zapisujemy, kto
przeszedł pierwszy krok, i kierujemy na :data:`ADRES_DRUGIEGO_KROKU`. Dopiero
tam, po sprawdzeniu składnika, wołane jest ``login()``. Żaden inny kod nie musi
więc wiedzieć o stanie „zalogowany połowicznie”.

Miejsca, które przyjmują hasło (nowe trzeba podpiąć tak samo):

- formularze BPP, przeglądarki API i authservera — :class:`DrugiKrokMixin`,
- ``/admin/login/`` — ``bpp.admin_site.BppAdminSite.login``,
- ORCID — ``orcid_integration.views.orcid_callback``,
- HTTP Basic w API — ``api_v1.authentication`` (odmowa).

Microsoft i OIDC są pominięte celowo: tam drugi składnik wymusza uczelnia
u swojego dostawcy tożsamości.

Konto, od którego administrator WYMAGA 2FA, a które go nie ma, loguje się samym
hasłem, ale sesja dostaje znacznik :data:`SESJA_WYMOG`. Dopóki on jest,
``dwuskladnikowe.middleware`` wpuszcza tylko na strony ustawiania 2FA, a
authserver — nigdzie. Moduł ładuje też authserver (minimalne
``INSTALLED_APPS``), stąd stały adres zamiast ``reverse()``.
"""

import time
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, get_user_model, login
from django.http import HttpResponseRedirect
from django.utils.crypto import constant_time_compare

from django_bpp.external_auth import EXTERNAL_AUTH_BACKENDS, ORCID_BACKEND
from dwuskladnikowe.logika import ma_drugi_skladnik, wymagane_2fa

ADRES_DRUGIEGO_KROKU = "/accounts/login/2fa/"
ADRES_USTAWIEN = "/bpp/profil/2fa/"

SESJA_OCZEKUJE = "2fa_oczekuje"
SESJA_POTWIERDZONO = "2fa_potwierdzono"
#: Konto musi ustawić 2FA, zanim zrobi cokolwiek innego.
SESJA_WYMOG = "2fa_wymog"
#: Dokąd użytkownik szedł, zanim odesłaliśmy go do ustawiania 2FA.
SESJA_WYMOG_DALEJ = "2fa_wymog_dalej"

#: Ile czasu jest na drugi krok po podaniu hasła.
WAZNOSC_PIERWSZEGO_KROKU_S = 10 * 60
#: Jak długo po potwierdzeniu tożsamości wolno zmieniać ustawienia 2FA.
WAZNOSC_POTWIERDZENIA_S = 15 * 60


@dataclass(frozen=True)
class PierwszyKrok:
    user: object
    backend: str
    dalej: str


def rozpocznij_drugi_krok(
    request, user, dalej, backend=None, adres=ADRES_DRUGIEGO_KROKU
):
    """Zapamiętuje poprawne hasło i odsyła na drugi krok. Nikogo nie loguje.

    ``dalej`` musi być już sprawdzone (adres w tym serwisie). ``adres`` —
    strona drugiego kroku (panel administracyjny ma własną).
    """
    request.session.cycle_key()
    request.session[SESJA_OCZEKUJE] = {
        "pk": user.pk,
        "backend": backend or user.backend,
        "dalej": str(dalej),
        "czas": time.time(),
        # Zmiana hasła między krokami unieważnia pierwszy krok.
        "odcisk": user.get_session_auth_hash(),
    }
    return HttpResponseRedirect(adres)


def pierwszy_krok(request):
    """Kto podał hasło w tej sesji, albo ``None`` (brak, przeterminowane)."""
    wpis = request.session.get(SESJA_OCZEKUJE)
    if not wpis or time.time() - wpis["czas"] > WAZNOSC_PIERWSZEGO_KROKU_S:
        return None
    if wpis["backend"] not in settings.AUTHENTICATION_BACKENDS:
        return None
    user = get_user_model().objects.filter(pk=wpis["pk"], is_active=True).first()
    if user is None or not constant_time_compare(
        user.get_session_auth_hash(), wpis["odcisk"]
    ):
        return None
    return PierwszyKrok(user=user, backend=wpis["backend"], dalej=wpis["dalej"])


def adres_powrotu(request):
    """Dokąd zmierzało logowanie — także przeterminowane, żeby po ponownym
    podaniu hasła trafić tam, gdzie się szło."""
    return (request.session.get(SESJA_OCZEKUJE) or {}).get("dalej", "")


def zakoncz_logowanie(request, krok):
    request.session.pop(SESJA_OCZEKUJE, None)
    login(request, krok.user, backend=krok.backend)
    zapisz_potwierdzenie(request)


def zapisz_potwierdzenie(request):
    request.session[SESJA_POTWIERDZONO] = {"pk": request.user.pk, "czas": time.time()}


def tozsamosc_potwierdzona(request):
    wpis = request.session.get(SESJA_POTWIERDZONO)
    return (
        bool(wpis)
        and wpis["pk"] == request.user.pk
        and time.time() - wpis["czas"] <= WAZNOSC_POTWIERDZENIA_S
    )


# --- Wymóg 2FA -----------------------------------------------------------------


def _zwolnione(user, backend):
    """Drugi składnik wymusza dostawca (Microsoft, Keycloak), a konto ORCID bez
    hasła BPP nie ma czym potwierdzić zmiany ustawień (``views.potwierdz``)."""
    if backend not in EXTERNAL_AUTH_BACKENDS:
        return False
    if backend != ORCID_BACKEND:
        return True
    # Leniwie: moduł ciągnie password_policies, których authserver nie ma.
    from django_bpp.reset_hasla import ma_haslo_lokalne

    return not ma_haslo_lokalne(user)


def oznacz_wymog(request, user):
    """Oznacza sesję, jeśli konto musi mieć 2FA, a go nie ma."""
    if (
        not _zwolnione(user, request.session.get(BACKEND_SESSION_KEY))
        and wymagane_2fa(user)
        and not ma_drugi_skladnik(user)
    ):
        request.session[SESJA_WYMOG] = True
    else:
        request.session.pop(SESJA_WYMOG, None)


def po_zalogowaniu(sender, request, user, **kwargs):
    """Sygnał ``user_logged_in`` — wspólny dla wszystkich dróg logowania."""
    if request is not None and hasattr(request, "session"):
        oznacz_wymog(request, user)


def brakuje_2fa(request):
    """Czy ta sesja ma najpierw ustawić 2FA. Bez znacznika — zero zapytań."""
    if not request.session.get(SESJA_WYMOG):
        return False
    # Składnik już dodany albo administrator zdjął wymóg.
    oznacz_wymog(request, request.user)
    return SESJA_WYMOG in request.session


def potwierdz_po_hasle(request):
    """Kto przed chwilą podał hasło i musi ustawić 2FA, nie podaje go znowu."""
    if SESJA_WYMOG in request.session:
        zapisz_potwierdzenie(request)


class DrugiKrokMixin:
    """Dla podklas ``LoginView``."""

    def form_valid(self, form):
        user = form.get_user()
        if ma_drugi_skladnik(user):
            return rozpocznij_drugi_krok(self.request, user, self.get_success_url())
        odpowiedz = super().form_valid(form)
        potwierdz_po_hasle(self.request)
        return odpowiedz
