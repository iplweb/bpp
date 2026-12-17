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
from django.views.decorators.http import require_GET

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


@never_cache
@require_GET
def przejscie_start(request):
    """Krok 1 (B): zapisz stan w tej przeglądarce i odeślij na A po token.

    Nie wymaga zalogowania na B. Domena A pochodzi wyłącznie z ``Site``
    uczelni źródłowej (parametr ``z``), więc nie ma open-redirectu.
    """
    sciezka = przejscie.bezpieczna_sciezka(request.GET.get("next"))
    biezaca = getattr(request, "_uczelnia", None)
    try:
        zrodlo = Uczelnia.objects.select_related("site").get(
            pk=int(request.GET.get("z", ""))
        )
    except (ValueError, Uczelnia.DoesNotExist):
        zrodlo = None

    if biezaca is None or zrodlo is None or zrodlo.pk == biezaca.pk:
        logger.warning(
            "Start przejścia na %s odrzucony: uczelnia źródłowa %r, bieżąca %s",
            request.get_host(),
            request.GET.get("z"),
            _skrot(biezaca),
        )
        return _bez_referera(redirect(sciezka))

    response = HttpResponseRedirect("/")
    stan_hash = przejscie.ustaw_stan(request, response)
    response["Location"] = przejscie.adres_na_uczelni(
        request,
        zrodlo,
        reverse("przejdz_na_uczelnie", args=[biezaca.pk]),
        {przejscie.PARAMETR_STANU: stan_hash, "next": sciezka},
    )
    return _bez_referera(response)


@never_cache
@require_GET
@login_required
def przejdz_na_uczelnie(request, uczelnia_id):
    """Krok 2 (A): wystaw token dla zalogowanego konta, związany ze stanem
    przeglądarki z kroku 1, i odeślij na B.

    GET jest tu bezpieczny: token wraca wyłącznie do przeglądarki, która
    ma pasujące ciasteczko stanu na B, i loguje ją na jej własne konto.
    """
    sciezka = przejscie.bezpieczna_sciezka(request.GET.get("next"))
    stan_hash = request.GET.get(przejscie.PARAMETR_STANU)
    biezaca = getattr(request, "_uczelnia", None)

    if not przejscie.poprawny_hash_stanu(stan_hash):
        logger.warning(
            "Przejście odrzucone: konto %s, brak lub zły parametr stanu",
            request.user.username,
        )
        messages.error(request, KOMUNIKAT_NIEUDANE)
        return _bez_referera(redirect(sciezka))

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
        return _bez_referera(redirect(sciezka))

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
        return _bez_referera(redirect(sciezka))

    token = przejscie.wystaw_token(request, cel, sciezka, stan_hash)
    logger.info(
        "Konto %s przechodzi z uczelni %s na %s (%s)",
        request.user.username,
        _skrot(biezaca),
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
    except przejscie.OdmowaPrzejscia as e:
        logger.warning("Przejście na %s odrzucone: %s", request.get_host(), e)
        messages.error(request, KOMUNIKAT_NIEUDANE)
        response = redirect(reverse("login_form"))
    else:
        login(request, user, backend=backend)
        logger.info(
            "Konto %s zalogowane na %s przez przejście z innej uczelni (backend %s)",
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
