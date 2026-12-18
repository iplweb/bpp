"""Język interfejsu publicznej części BPP (FD 669: wersja angielska).

Wybór języka zapisuje ciasteczko ``settings.LANGUAGE_COOKIE_NAME`` (widok
``set_language`` z Django, podpięty w ``urls.py`` pod ``/jezyk/``).
Adresy URL nie mają prefiksu językowego.

Dlaczego własne middleware zamiast ``django.middleware.locale.LocaleMiddleware``:

* język bierzemy WYŁĄCZNIE z ciasteczka — nagłówek ``Accept-Language``
  przeglądarki jest ignorowany. Bez wyboru odwiedzający zawsze widzi stronę
  po polsku (tak jak dotąd), niezależnie od ustawień swojej przeglądarki;
* panel administracyjny zostaje po polsku także wtedy, gdy ktoś wybrał
  angielski na stronie publicznej — tłumaczenia obejmują tylko część
  publiczną, a w adminie wyszłaby mieszanka (angielskie teksty Django obok
  polskich nazw pól BPP).
"""

from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.utils import translation
from django.views.decorators.csrf import csrf_exempt
from django.views.i18n import set_language

#: Początki ścieżek, które zawsze renderujemy po polsku (panel admina).
SCIEZKI_ZAWSZE_PO_POLSKU = (
    "/admin/",
    "/admin-dashboard/",
    "/admin_tools/",
    "/grappelli/",
)


def jezyk_z_ciasteczka(request):
    """Kod języka z ciasteczka albo ``settings.LANGUAGE_CODE``."""
    kod = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
    dostepne = {kod_jezyka for kod_jezyka, _nazwa in settings.LANGUAGES}
    if kod in dostepne:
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


# Formularz przełącznika jest na KAŻDEJ stronie (top_bar.html). Token CSRF
# w treści strony wyłączyłby cache publicznych stron (``cache_publiczny``
# nie zapisuje treści z tokenem), a zmiana języka niczego nie narusza —
# dlatego widok jest zwolniony z CSRF.
ustaw_jezyk = csrf_exempt(set_language)
