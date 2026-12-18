"""Język interfejsu publicznej części BPP (FD 669: wersja angielska).

Wybór języka zapisuje ciasteczko ``settings.LANGUAGE_COOKIE_NAME`` (widok
``ustaw_jezyk`` pod ``/jezyk/``). Adresy URL nie mają prefiksu językowego.

Dlaczego własne middleware zamiast ``django.middleware.locale.LocaleMiddleware``:

* język bierzemy WYŁĄCZNIE z ciasteczka — nagłówek ``Accept-Language``
  przeglądarki jest ignorowany. Bez wyboru odwiedzający zawsze widzi stronę
  po polsku (tak jak dotąd), niezależnie od ustawień swojej przeglądarki;
* panel administracyjny zostaje po polsku także wtedy, gdy ktoś wybrał
  angielski na stronie publicznej — tłumaczenia obejmują tylko część
  publiczną, a w adminie wyszłaby mieszanka (angielskie teksty Django obok
  polskich nazw pól BPP).

Dlaczego przełącznik to ODNOŚNIKI (GET), a nie formularz POST, jak w
``django.views.i18n.set_language``:

* formularz w menu górnym jest na każdej stronie — token CSRF w treści
  wyłączyłby cache publicznych stron (``cache_publiczny``), a dodatkowy
  ``<form>`` i przycisk ``type="submit"`` mylą testy i skrypty, które
  biorą „jedyny formularz” albo „pierwszy przycisk wysyłania” na stronie;
* odnośnik ma ``hreflang``, jest pełnej wielkości jak inne pozycje menu
  i dostaje kolory paska z każdego motywu.

Zmiana języka przez GET niczego nie narusza (tylko ciasteczko). Roboty
omijają ``/jezyk/`` (``robots.txt``, ``rel="nofollow"``), a pobieranie
z wyprzedzeniem (Speculation Rules) dostaje pustą odpowiedź bez ciasteczka.
POST z polami ``language`` i ``next`` (jak w ``set_language``) też działa.
"""

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from django.middleware.locale import LocaleMiddleware
from django.utils import translation
from django.utils.functional import lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from bpp.speculation_rules import czy_prefetch

#: Początki ścieżek, które zawsze renderujemy po polsku (panel admina).

#: Rozwinięta nazwa systemu w języku interfejsu — JEDYNE miejsce, w którym
#: ją ustalamy (FD 669). Skrót „BPP” zostaje marką; w wersji angielskiej
#: dopisujemy go w nawiasie, żeby angielska nazwa nie gubiła marki.
NAZWA_SYSTEMU = {
    "pl": "Bibliografia Publikacji Pracowników",
    "en": "Bibliography of Staff Publications (BPP)",
}


def nazwa_systemu():
    """Rozwinięta nazwa systemu w bieżącym języku (domyślnie polska)."""
    return NAZWA_SYSTEMU.get(translation.get_language(), NAZWA_SYSTEMU["pl"])


#: Krótki tytuł serwisu (``<title>``, og:site_name) ze skrótem uczelni.
TYTUL_SERWISU = {
    "pl": "Bibliografia Publikacji {skrot}",
    "en": "{system} – {skrot}",
}


def tytul_serwisu(skrot):
    """Krótki tytuł serwisu w bieżącym języku, np. „Bibliografia Publikacji
    UAFM” / „Bibliography of Staff Publications (BPP) – UAFM”."""
    wzor = TYTUL_SERWISU.get(translation.get_language(), TYTUL_SERWISU["pl"])
    return wzor.format(system=nazwa_systemu(), skrot=skrot or "")


#: Leniwa wersja do stałych modułów i tekstów liczonych przy imporcie.
nazwa_systemu_lazy = lazy(nazwa_systemu, str)


def jezyk_do_klucza_cache():
    """Język do kluczy cache stron i fragmentów; dla ``en`` z wersją
    tłumaczeń z panelu, żeby po ich zmianie nie wisiała stara strona."""
    jezyk = translation.get_language() or ""
    if jezyk == "en":
        from bpp import tlumaczenia_z_bazy

        return f"en-{tlumaczenia_z_bazy.wersja()}"
    return jezyk


def kontekst_jezyka(request):
    """Procesor kontekstu: ``nazwa_systemu`` i ``jezyk_cache`` (język do
    kluczy ``{% cache %}``) w szablonach."""
    return {
        "nazwa_systemu": nazwa_systemu_lazy(),
        "jezyk_cache": jezyk_do_klucza_cache(),
    }


SCIEZKI_ZAWSZE_PO_POLSKU = (
    "/admin/",
    "/admin-dashboard/",
    "/admin_tools/",
    "/grappelli/",
)


def dostepne_jezyki():
    return {kod for kod, _nazwa in settings.LANGUAGES}


def jezyk_z_ciasteczka(request):
    """Kod języka z ciasteczka albo ``settings.LANGUAGE_CODE``."""
    kod = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
    if kod in dostepne_jezyki():
        return kod
    return settings.LANGUAGE_CODE


class JezykInterfejsuMiddleware(LocaleMiddleware):
    """Aktywuje język z ciasteczka; admin zawsze po polsku (patrz docstring)."""

    def process_request(self, request):
        if request.path_info.startswith(SCIEZKI_ZAWSZE_PO_POLSKU):
            kod = settings.LANGUAGE_CODE
        else:
            kod = jezyk_z_ciasteczka(request)
        translation.activate(kod)
        request.LANGUAGE_CODE = translation.get_language()
        if request.LANGUAGE_CODE == "en":
            # Tłumaczenia wpisane w panelu (bpp.Tlumaczenie): odczyt wersji
            # z cache co kilka sekund, baza tylko po zmianie.
            from bpp import tlumaczenia_z_bazy

            tlumaczenia_z_bazy.odswiez()


def _bezpieczny_adres_powrotu(request, adres):
    if adres and url_has_allowed_host_and_scheme(
        adres,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return adres
    return "/"


@csrf_exempt
@never_cache
@require_http_methods(["GET", "POST"])
def ustaw_jezyk(request):
    """Zapisz wybrany język w ciasteczku i wróć na stronę ``next``."""
    if czy_prefetch(request):
        # Najechanie kursorem na odnośnik nie może zmieniać języka.
        return HttpResponse(status=204)

    dane = request.POST if request.method == "POST" else request.GET
    odpowiedz = HttpResponseRedirect(
        _bezpieczny_adres_powrotu(request, dane.get("next"))
    )
    kod = dane.get("language")
    if kod in dostepne_jezyki():
        odpowiedz.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            kod,
            max_age=settings.LANGUAGE_COOKIE_AGE,
            path=settings.LANGUAGE_COOKIE_PATH,
            domain=settings.LANGUAGE_COOKIE_DOMAIN,
            secure=settings.LANGUAGE_COOKIE_SECURE,
            httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
            samesite=settings.LANGUAGE_COOKIE_SAMESITE,
        )
    return odpowiedz
