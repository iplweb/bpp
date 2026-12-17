"""Widoki przejścia zalogowanego użytkownika na inną uczelnię (domenę).

Przebieg i reguły bezpieczeństwa: ``bpp.przejscie_miedzy_uczelniami``.
A — domena, na której konto jest zalogowane; B — domena docelowa.
"""

import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_deny
from django.views.decorators.http import require_GET, require_http_methods

from bpp import przejscie_miedzy_uczelniami as przejscie
from bpp.models import Uczelnia

logger = logging.getLogger("bpp.przejscie_miedzy_uczelniami")

KOMUNIKAT_NIEUDANE = (
    "Nie udało się przejść na tę uczelnię bez logowania (odnośnik wygasł, "
    "został już użyty albo otwarto go w innej przeglądarce). Kliknij "
    "„przejdź na …” jeszcze raz albo zaloguj się zwykłym sposobem."
)


def _skrot(uczelnia):
    return getattr(uczelnia, "skrot", None)


def _bez_referera(response):
    response["Referrer-Policy"] = "no-referrer"
    return response


def _powrot(dane):
    return przejscie.bezpieczna_sciezka(dane.get(przejscie.PARAMETR_POWROTU))


#: Dokąd trafia przeglądarka po każdej odmowie i anulowaniu. Celowo stała,
#: a nie ``powrot`` z adresu: podesłany odnośnik nie może tą drogą otworzyć
#: np. ``/accounts/login/``, które przy SSO samo loguje u dostawcy tożsamości
#: (i mogłoby podmienić konto). ``powrot`` obowiązuje tylko po udanym
#: przejściu albo po kliknięciu w menu (POST z CSRF).
NEUTRALNA_STRONA = "/"


def _na_wlasnej_domenie(request):
    """Czy żądanie przyszło na domenę z ``Site`` bieżącej uczelni (nie na
    dodatkowy adres rozwiązywany przez ``SITE_ID``) — ciasteczko stanu żyje
    tylko pod domeną kanoniczną."""
    biezaca = getattr(request, "_uczelnia", None)
    return biezaca is not None and przejscie.jest_na_domenie_uczelni(request, biezaca)


def _cel_dla_konta(request, uczelnia_id, komunikat=True):
    """Uczelnia docelowa, jeśli konto może na nią przejść, inaczej ``None``
    (z wpisem w logu i — gdy ``komunikat`` — komunikatem na tej domenie)."""
    biezaca = getattr(request, "_uczelnia", None)
    if przejscie.jest_sesja_loginas(request):
        logger.warning(
            "Przejście na uczelnię %s odrzucone: konto %s w sesji „zaloguj jako”",
            uczelnia_id,
            request.user.username,
        )
        if komunikat:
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
        if komunikat:
            messages.error(request, "Nie masz dostępu do wybranej uczelni.")
    return cel


@never_cache
@require_http_methods(["GET", "POST"])
def przejdz_na_uczelnie(request, uczelnia_id):
    """Krok 0 (A): kliknięcie w menu (POST z CSRF) — zapisz inicjację w sesji
    i odeślij na start przejścia na domenie B.

    GET niczego nie rozpoczyna (wraca na stronę) — trafia tu np. powrót po
    zalogowaniu, gdy sesja wygasła przed kliknięciem."""
    dane = request.POST if request.method == "POST" else request.GET
    sciezka = _powrot(dane)
    if not request.user.is_authenticated:
        return _bez_referera(redirect_to_login(sciezka))
    if request.method != "POST":
        return _bez_referera(redirect(NEUTRALNA_STRONA))

    biezaca = getattr(request, "_uczelnia", None)
    if not _na_wlasnej_domenie(request):
        logger.warning(
            "Przejście odrzucone: konto %s na hoście %s bez własnej uczelni",
            request.user.username,
            request.get_host(),
        )
        return _bez_referera(redirect(sciezka))
    cel = _cel_dla_konta(request, uczelnia_id)
    if cel is None:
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
        not _na_wlasnej_domenie(request)
        or zrodlo is None
        or zrodlo.pk == biezaca.pk
        or not przejscie.domena_dozwolona(zrodlo.site)
        or not przejscie.poprawny_nonce(nonce)
    ):
        logger.warning(
            "Start przejścia na %s odrzucony: uczelnia źródłowa %r, bieżąca %s",
            request.get_host(),
            request.GET.get("z", "")[:40],
            _skrot(biezaca),
        )
        return _bez_referera(redirect(NEUTRALNA_STRONA))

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


def _anuluj_na_uczelni(request, uczelnia_id):
    """Odeślij przeglądarkę na B, żeby skasowała ciasteczko stanu.

    Każda odmowa kroku 2 kończy się tu: podejrzany adres (hash stanu) nie
    ma już do czego pasować, zanim ktokolwiek zdąży go użyć."""
    docelowa = Uczelnia.objects.select_related("site").filter(pk=uczelnia_id).first()
    if docelowa is None or not przejscie.domena_dozwolona(docelowa.site):
        return _bez_referera(redirect(NEUTRALNA_STRONA))
    return _bez_referera(
        HttpResponseRedirect(
            przejscie.adres_na_uczelni(
                request, docelowa, reverse("przejscie_anuluj"), {}
            )
        )
    )


@never_cache
@require_GET
def przejscie_wydaj_token(request, uczelnia_id):
    """Krok 2 (A): wystaw token — tylko dla przejścia rozpoczętego w tej
    sesji (nonce z kroku 0), związany ze stanem przeglądarki z kroku 1.

    Bez ``login_required``: niezalogowany też dostaje anulowanie (zamiast
    strony logowania z hashem stanu w ``?next=``)."""
    sciezka = _powrot(request.GET)
    stan_hash = request.GET.get(przejscie.PARAMETR_STANU)
    nonce = request.GET.get(przejscie.PARAMETR_INICJACJI)

    if not request.user.is_authenticated or not _na_wlasnej_domenie(request):
        logger.warning(
            "Token przejścia nie wydany: brak zalogowania na %s albo adres "
            "spoza domeny uczelni",
            request.get_host(),
        )
        return _anuluj_na_uczelni(request, uczelnia_id)

    cel = _cel_dla_konta(request, uczelnia_id, komunikat=False)
    if cel is None:
        return _anuluj_na_uczelni(request, uczelnia_id)

    if not przejscie.poprawny_hash_stanu(stan_hash) or not (
        przejscie.zuzyj_inicjacje(request, nonce, cel)
    ):
        logger.warning(
            "Token przejścia na %s nie wydany: konto %s nie rozpoczęło tego "
            "przejścia w tej sesji (brak/zły nonce lub stan)",
            cel.skrot,
            request.user.username,
        )
        return _anuluj_na_uczelni(request, uczelnia_id)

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


def _skasuj_stan(request, response):
    response.delete_cookie(
        przejscie.nazwa_ciasteczka_stanu(request), path="/", samesite="Lax"
    )
    return _bez_referera(response)


@never_cache
@require_GET
def przejscie_anuluj(request):
    """B: przejście odrzucone na A — skasuj ciasteczko stanu i powiedz o tym."""
    messages.error(request, KOMUNIKAT_NIEUDANE)
    return _skasuj_stan(request, redirect(NEUTRALNA_STRONA))


def _odmowa_kroku3(request, e):
    logger.warning("Przejście na %s odrzucone: %s", request.get_host(), e)
    if isinstance(e, przejscie.InneKontoZalogowane):
        nazwa = getattr(e.zalogowany, "username", None)
        messages.error(
            request,
            (
                f"Na tej uczelni jest już zalogowane konto „{nazwa}”. "
                if nazwa
                else "Na tej uczelni jest już zalogowane inne konto. "
            )
            + "Wyloguj się z niego, jeżeli chcesz przejść na inne konto.",
        )
    else:
        messages.error(request, KOMUNIKAT_NIEUDANE)
    return _skasuj_stan(request, redirect(NEUTRALNA_STRONA))


@never_cache
@xframe_options_deny
@require_http_methods(["GET", "POST"])
def przejscie_z_uczelni(request):
    """Krok 3 (B).

    GET — sprawdź token i stan, NIKOGO nie loguj; pokaż stronę potwierdzenia
    z nazwą konta. POST (CSRF tej domeny) — „Przejdź”: sprawdź jeszcze raz,
    zużyj token, zaloguj; „Anuluj”: zużyj token bez logowania.

    Dzięki temu nawet wymuszone (podesłane) przejście nie loguje po cichu —
    zatrzymuje się na stronie, która mówi, na jakie konto.
    """
    if request.method == "POST":
        token = request.POST.get(przejscie.PARAMETR_TOKENU, "")
        if request.POST.get("decyzja") != "przejdz":
            przejscie.odrzuc_token(request, token)
            logger.info(
                "Przejście na %s anulowane przez użytkownika", request.get_host()
            )
            return _skasuj_stan(request, redirect(NEUTRALNA_STRONA))
        try:
            user, backend, sciezka = przejscie.zrealizuj_token(request, token)
        except przejscie.OdmowaPrzejscia as e:
            return _odmowa_kroku3(request, e)
        if user is not None:
            login(request, user, backend=backend)
            logger.info(
                "Konto %s zalogowane na %s przez przejście z innej uczelni "
                "(backend %s)",
                user.username,
                request.get_host(),
                backend,
            )
        # Stan jest jednorazowy — po zalogowaniu kasujemy go.
        return _skasuj_stan(request, redirect(sciezka))

    token = request.GET.get(przejscie.PARAMETR_TOKENU, "")
    try:
        user, _backend, sciezka = przejscie.zrealizuj_token(request, token, zuzyj=False)
    except przejscie.OdmowaPrzejscia as e:
        return _odmowa_kroku3(request, e)
    if user is None:
        return _skasuj_stan(request, redirect(sciezka))
    response = render(
        request,
        "przejscie_miedzy_uczelniami/potwierdzenie.html",
        {
            "konto": user,
            "uczelnia": request._uczelnia,
            "token": token,
            # Token jest w adresie tej strony — bez skryptów firm
            # trzecich, które wysyłają adres strony (analityka, UserWay).
            "GOOGLE_ANALYTICS_PROPERTY_ID": "",
            "USERWAY_WLACZONY": False,
        },
    )
    # ``same-origin``, nie ``no-referrer``: przy ``no-referrer`` przeglądarka
    # wysyła formularz z ``Origin: null`` i Django odrzuca go jako CSRF.
    # Adres z tokenem i tak nie wychodzi poza tę domenę.
    response["Referrer-Policy"] = "same-origin"
    return response
