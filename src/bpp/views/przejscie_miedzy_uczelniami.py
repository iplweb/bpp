"""Widoki przejścia zalogowanego użytkownika na inną uczelnię (domenę).

Przebieg i reguły bezpieczeństwa: ``bpp.przejscie_miedzy_uczelniami``.
A — domena, na której konto jest zalogowane; B — domena docelowa.
"""

import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from bpp import przejscie_miedzy_uczelniami as przejscie
from bpp.models import Uczelnia

logger = logging.getLogger("bpp.przejscie_miedzy_uczelniami")

KOMUNIKAT_NIEUDANE = (
    "Nie udało się przejść na tę uczelnię bez logowania (odnośnik wygasł, "
    "został już użyty albo otwarto go w innej przeglądarce). Zaloguj się."
)


def _skrot(uczelnia):
    return getattr(uczelnia, "skrot", None)


def _bez_referera(response):
    response["Referrer-Policy"] = "no-referrer"
    return response


def _powrot(dane):
    return przejscie.bezpieczna_sciezka(dane.get(przejscie.PARAMETR_POWROTU))


def _cel_dla_konta(request, uczelnia_id):
    """Uczelnia docelowa, jeśli konto może na nią przejść, inaczej ``None``
    (z komunikatem i wpisem w logu)."""
    biezaca = getattr(request, "_uczelnia", None)
    if przejscie.jest_sesja_loginas(request):
        logger.warning(
            "Przejście na uczelnię %s odrzucone: konto %s w sesji „zaloguj jako”",
            uczelnia_id,
            request.user.username,
        )
        messages.error(
            request,
            "Nie można przejść na inną uczelnię w trakcie logowania jako "
            "inny użytkownik.",
        )
        return None
    dostepne = {u.pk: u for u in przejscie.uczelnie_do_przejscia(request.user, biezaca)}
    cel = dostepne.get(uczelnia_id)
    if cel is None:
        logger.warning(
            "Przejście odrzucone: konto %s nie może przejść z %s na uczelnię o id %s",
            request.user.username,
            _skrot(biezaca),
            uczelnia_id,
        )
        messages.error(request, "Nie masz dostępu do wybranej uczelni.")
    return cel


@never_cache
@require_POST
@login_required
def przejdz_na_uczelnie(request, uczelnia_id):
    """Krok 0 (A): kliknięcie w menu (POST z CSRF) — zapisz inicjację w sesji
    i odeślij na start przejścia na domenie B."""
    sciezka = _powrot(request.POST)
    biezaca = getattr(request, "_uczelnia", None)
    cel = _cel_dla_konta(request, uczelnia_id)
    if cel is None or biezaca is None:
        return _bez_referera(redirect(sciezka))

    nonce = przejscie.zapisz_inicjacje(request, cel)
    return _bez_referera(
        HttpResponseRedirect(
            przejscie.adres_na_uczelni(
                request,
                cel,
                reverse("przejscie_start"),
                {
                    "z": biezaca.pk,
                    przejscie.PARAMETR_INICJACJI: nonce,
                    przejscie.PARAMETR_POWROTU: sciezka,
                },
            )
        )
    )


@never_cache
@require_GET
def przejscie_start(request):
    """Krok 1 (B): zapisz stan w tej przeglądarce i odeślij na A po token.

    Nie wymaga zalogowania na B. Domena A pochodzi wyłącznie z ``Site``
    uczelni źródłowej (parametr ``z``) z ``ALLOWED_HOSTS``, więc nie ma
    open-redirectu.
    """
    sciezka = _powrot(request.GET)
    nonce = request.GET.get(przejscie.PARAMETR_INICJACJI)
    biezaca = getattr(request, "_uczelnia", None)
    try:
        zrodlo = Uczelnia.objects.select_related("site").get(
            pk=int(request.GET.get("z", ""))
        )
    except (ValueError, Uczelnia.DoesNotExist):
        zrodlo = None

    if (
        biezaca is None
        or zrodlo is None
        or zrodlo.pk == biezaca.pk
        or not przejscie.domena_dozwolona(zrodlo.site)
        or not przejscie.poprawny_nonce(nonce)
    ):
        logger.warning(
            "Start przejścia na %s odrzucony: uczelnia źródłowa %r, bieżąca %s",
            request.get_host(),
            request.GET.get("z"),
            _skrot(biezaca),
        )
        return _bez_referera(redirect(sciezka))

    response = HttpResponseRedirect("/")
    stan_hash = przejscie.ustaw_stan(request, response, nonce)
    response["Location"] = przejscie.adres_na_uczelni(
        request,
        zrodlo,
        reverse("przejscie_wydaj_token", args=[biezaca.pk]),
        {
            przejscie.PARAMETR_STANU: stan_hash,
            przejscie.PARAMETR_INICJACJI: nonce,
            przejscie.PARAMETR_POWROTU: sciezka,
        },
    )
    return _bez_referera(response)


@never_cache
@require_GET
@login_required
def przejscie_wydaj_token(request, uczelnia_id):
    """Krok 2 (A): wystaw token — tylko dla przejścia rozpoczętego w tej
    sesji (nonce z kroku 0), związany ze stanem przeglądarki z kroku 1."""
    sciezka = _powrot(request.GET)
    stan_hash = request.GET.get(przejscie.PARAMETR_STANU)
    nonce = request.GET.get(przejscie.PARAMETR_INICJACJI)

    cel = _cel_dla_konta(request, uczelnia_id)
    if cel is None:
        return _bez_referera(redirect(sciezka))

    if not przejscie.poprawny_hash_stanu(stan_hash) or not (
        przejscie.zuzyj_inicjacje(request, nonce, cel)
    ):
        logger.warning(
            "Token przejścia na %s nie wydany: konto %s nie rozpoczęło tego "
            "przejścia w tej sesji (brak/zły nonce lub stan)",
            cel.skrot,
            request.user.username,
        )
        messages.error(request, KOMUNIKAT_NIEUDANE)
        return _bez_referera(redirect(sciezka))

    token = przejscie.wystaw_token(request, cel, sciezka, stan_hash, nonce)
    logger.info(
        "Konto %s przechodzi z uczelni %s na %s (%s)",
        request.user.username,
        _skrot(getattr(request, "_uczelnia", None)),
        cel.skrot,
        cel.site.domain,
    )
    return _bez_referera(
        HttpResponseRedirect(
            przejscie.adres_na_uczelni(
                request,
                cel,
                reverse("przejscie_z_uczelni"),
                {przejscie.PARAMETR_TOKENU: token},
            )
        )
    )


@never_cache
@require_GET
def przejscie_z_uczelni(request):
    """Krok 3 (B): zweryfikuj token i stan, zaloguj, przekieruj dalej."""
    token = request.GET.get(przejscie.PARAMETR_TOKENU, "")
    try:
        user, backend, sciezka = przejscie.zrealizuj_token(request, token)
    except przejscie.InneKontoZalogowane as e:
        logger.warning("Przejście na %s odrzucone: %s", request.get_host(), e)
        messages.error(
            request,
            f"Na tej uczelni jest już zalogowane konto „{e.zalogowany.username}”. "
            "Wyloguj się z niego, jeżeli chcesz przejść na inne konto.",
        )
        response = redirect("/")
    except przejscie.OdmowaPrzejscia as e:
        logger.warning("Przejście na %s odrzucone: %s", request.get_host(), e)
        messages.error(request, KOMUNIKAT_NIEUDANE)
        response = redirect(reverse("login_form"))
    else:
        if user is not None:
            login(request, user, backend=backend)
            logger.info(
                "Konto %s zalogowane na %s przez przejście z innej uczelni "
                "(backend %s)",
                user.username,
                request.get_host(),
                backend,
            )
        response = redirect(sciezka)
    # Stan jest jednorazowy — kasujemy go niezależnie od wyniku.
    response.delete_cookie(
        przejscie.nazwa_ciasteczka_stanu(request), path="/", samesite="Lax"
    )
    return _bez_referera(response)
