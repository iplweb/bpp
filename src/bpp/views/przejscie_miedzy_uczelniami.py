"""Widoki przejścia zalogowanego użytkownika na inną uczelnię (domenę).

Logika i reguły dostępu: ``bpp.przejscie_miedzy_uczelniami``.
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

logger = logging.getLogger("bpp.przejscie_miedzy_uczelniami")


def _skrot(uczelnia):
    return getattr(uczelnia, "skrot", None)


@never_cache
@require_POST
@login_required
def przejdz_na_uczelnie(request, uczelnia_id):
    """Domena A: wystaw token i przekieruj na endpoint domeny uczelni B."""
    sciezka = przejscie.bezpieczna_sciezka(request.POST.get("next"))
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
        return redirect(sciezka)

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
        return redirect(sciezka)

    token = przejscie.wystaw_token(request, cel, sciezka)
    logger.info(
        "Konto %s przechodzi z uczelni %s na %s (%s)",
        request.user.username,
        _skrot(biezaca),
        cel.skrot,
        cel.site.domain,
    )
    response = HttpResponseRedirect(przejscie.adres_docelowy(request, cel, token))
    response["Referrer-Policy"] = "no-referrer"
    return response


@never_cache
@require_GET
def przejscie_z_uczelni(request):
    """Domena B: zweryfikuj i zużyj token, zaloguj, przekieruj dalej."""
    token = request.GET.get(przejscie.PARAMETR_TOKENU, "")
    try:
        user, backend, sciezka = przejscie.zrealizuj_token(request, token)
    except przejscie.OdmowaPrzejscia as e:
        logger.warning(
            "Przejście na %s odrzucone: %s",
            request.get_host(),
            e,
        )
        messages.error(
            request,
            "Nie udało się przejść na tę uczelnię bez logowania (odnośnik "
            "wygasł albo został już użyty). Zaloguj się.",
        )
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
    response["Referrer-Policy"] = "no-referrer"
    return response
