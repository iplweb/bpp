"""Wejście do panelu Umami (``/umami/``) z logowaniem BPP — część authservera.

Umami nie umie zaufać nagłówkowi z loginem jak Grafana; wymaga tokenu w
``Authorization``. Token dokleja nginx: pyta :func:`bramka` przy
każdym żądaniu do API Umami i przekazuje go dalej. **Przeglądarka tokenu nie
dostaje**, więc nie ma czego unieważniać: wylogowanie z BPP albo odebranie praw
superużytkownika zamyka panel od następnego żądania.

Wszyscy superużytkownicy pracują na jednym koncie Umami (``admin``).
"""

import logging
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from django_bpp.views import is_superuser
from dwuskladnikowe.logowanie import ADRES_USTAWIEN, brakuje_2fa

logger = logging.getLogger(__name__)

KONTO = "admin"
KLUCZ_TOKENU = "bpp.umami_panel.token"
KLUCZ_BLEDU = "bpp.umami_panel.blad"
#: Token Umami sam nie wygasa; odnawiamy go, żeby nie leżał w Redisie bez końca.
WAZNOSC_TOKENU = 3600
#: Panel odpytuje API seriami, a authserver ma dwa procesy — bez tej przerwy
#: niedziałające Umami zablokowałoby też logowanie do Grafany czy Dozzle.
PRZERWA_PO_BLEDZIE = 10
LIMIT_CZASU = (2, 8)

NIE_DZIALA = "Umami nie odpowiada."
ZLE_HASLO = (
    "Umami nie przyjęło logowania. Zaraz po pierwszym uruchomieniu to normalne: "
    "odczekaj minutę i spróbuj ponownie. Jeśli to nie pomoże, hasło w Umami jest "
    "inne niż w ustawieniu UMAMI_ADMIN_PASSWORD."
)
BRAK_TOKENU = (
    "Umami nie wydało tokenu — prawdopodobnie na koncie „admin” włączono "
    "logowanie dwuskładnikowe."
)
BRAK_HASLA = "Statystyki odwiedzin nie są uruchomione w tej instalacji."


class PanelNiedostepny(Exception):
    """Nie da się zalogować do Umami; treść nadaje się do pokazania adminowi."""


def _zaloguj():
    haslo = settings.UMAMI_ADMIN_PASSWORD
    if not haslo:
        raise PanelNiedostepny(BRAK_HASLA)
    try:
        odpowiedz = requests.post(
            f"{settings.UMAMI_PANEL_URL}/api/auth/login",
            json={"username": KONTO, "password": haslo},  # ggignore
            timeout=LIMIT_CZASU,
        )
        if odpowiedz.status_code == 401:
            raise PanelNiedostepny(ZLE_HASLO)
        odpowiedz.raise_for_status()
        token = odpowiedz.json().get("token")
    except requests.RequestException as e:
        # Bez treści wyjątku na stronie; typ wystarczy, żeby zacząć szukać.
        logger.warning("Panel Umami: logowanie nieudane (%s)", type(e).__name__)
        raise PanelNiedostepny(NIE_DZIALA) from e
    if not token:
        raise PanelNiedostepny(BRAK_TOKENU)
    return token


def pobierz_token(odswiez=False):
    """Token konta ``admin`` w Umami; ``odswiez`` pomija zapamiętany."""
    if not odswiez:
        if token := cache.get(KLUCZ_TOKENU):
            return token
        if blad := cache.get(KLUCZ_BLEDU):
            raise PanelNiedostepny(blad)
    try:
        token = _zaloguj()
    except PanelNiedostepny as e:
        cache.delete(KLUCZ_TOKENU)
        cache.set(KLUCZ_BLEDU, str(e), PRZERWA_PO_BLEDZIE)
        raise
    cache.delete(KLUCZ_BLEDU)
    cache.set(KLUCZ_TOKENU, token, WAZNOSC_TOKENU)
    return token


@never_cache
def bramka(request):
    """``is_superuser`` dla nginksa, uzupełnione o panel Umami.

    To ten sam adres, który znają starsze wersje BPP: nowszy bpp-deploy pyta
    o niego także je i po braku ``X-Umami-Panel`` wie, że panelu tam nie ma.
    Z ``?umami=token`` odpowiedź niesie ``X-Umami-Token``; nginx nie przepuszcza
    tego nagłówka na zewnątrz (bpp-deploy, ``_bpp-locations.conf``).
    """
    odpowiedz = is_superuser(request)
    if odpowiedz.status_code != 200:
        return odpowiedz
    odpowiedz["X-Umami-Panel"] = "1"
    if request.GET.get("umami") == "token":
        try:
            odpowiedz["X-Umami-Token"] = pobierz_token()
        except PanelNiedostepny:
            # auth_request rozumie tylko 2xx/401/403, reszta to dla niego 500.
            return HttpResponse("umami niedostępne", status=503)
    return odpowiedz


@never_cache
@require_GET
def wejscie(request):
    """Strona pod adresem ``/umami/login`` — zamiast formularza Umami.

    Trafia tu też panel, któremu Umami odmówiło (np. po zmianie hasła), dlatego
    token jest zawsze pobierany od nowa.
    """
    if not request.user.is_authenticated:
        return redirect("/__external_auth/login/?next=/umami/login")
    if not request.user.is_superuser:
        return render(request, "auth_server/forbidden.html", status=403)
    if brakuje_2fa(request):
        return redirect(ADRES_USTAWIEN)

    # „Wyloguj” w Umami kończy na tej stronie. Bez tego warunku użytkownik
    # wróciłby od razu do panelu.
    if urlsplit(request.headers.get("Referer", "")).path == "/umami/logout":
        return redirect("/")

    try:
        pobierz_token(odswiez=True)
    except PanelNiedostepny as e:
        return render(
            request, "auth_server/umami_niedostepne.html", {"powod": str(e)}, status=503
        )
    return render(request, "auth_server/umami_wejscie.html")


@require_GET
def wejscie_js(request):
    """Skrypt strony wejścia; authserver nie ma plików statycznych."""
    return render(
        request, "auth_server/umami_wejscie.js", content_type="text/javascript"
    )
