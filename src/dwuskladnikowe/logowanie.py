"""Zatrzymanie logowania między hasłem a drugim składnikiem.

Po poprawnym haśle konto z 2FA **nie jest logowane**: w sesji zapisujemy, kto
przeszedł pierwszy krok, i kierujemy na :data:`ADRES_DRUGIEGO_KROKU`. Dopiero
tam, po sprawdzeniu składnika, wołane jest ``login()``. Żaden inny kod nie musi
więc wiedzieć o stanie „zalogowany połowicznie”.

Miejsca, które przyjmują hasło (nowe trzeba podpiąć tak samo):

- formularz BPP i formularz authservera — :class:`DrugiKrokMixin`,
- ``/admin/login/`` — ``bpp.admin_site.BppAdminSite.login``,
- ORCID — ``orcid_integration.views.orcid_callback``,
- HTTP Basic w API — ``api_v1.authentication`` (odmowa).

Microsoft i OIDC są pominięte celowo: tam drugi składnik wymusza uczelnia
u swojego dostawcy tożsamości. Moduł ładuje też authserver (minimalne
``INSTALLED_APPS``), stąd stały adres zamiast ``reverse()``.
"""

import time
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.http import HttpResponseRedirect
from django.utils.crypto import constant_time_compare

from dwuskladnikowe.logika import ma_drugi_skladnik

ADRES_DRUGIEGO_KROKU = "/accounts/login/2fa/"

SESJA_OCZEKUJE = "2fa_oczekuje"
SESJA_POTWIERDZONO = "2fa_potwierdzono"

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


class DrugiKrokMixin:
    """Dla podklas ``LoginView``."""

    def form_valid(self, form):
        user = form.get_user()
        if ma_drugi_skladnik(user):
            return rozpocznij_drugi_krok(self.request, user, self.get_success_url())
        return super().form_valid(form)
