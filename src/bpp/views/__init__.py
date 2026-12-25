import datetime
import sys
from pathlib import Path

from django import shortcuts
from django.conf import settings

try:
    pass
except ImportError:
    pass

from django.http import JsonResponse
from django.http.response import HttpResponse, HttpResponseServerError
from django.utils.translation import get_language
from django.views.decorators.http import condition, require_POST
from django.views.decorators.vary import vary_on_headers
from django.views.defaults import page_not_found, permission_denied
from django_sendfile import sendfile

from bpp.models import Uczelnia
from bpp.util import sanitize_multiseek_title
from bpp.views.cache_publiczny import cache_publiczny


@cache_publiczny()
def root(request):
    """Wyświetl stronę główną z pierwszą dostępną w bazie danych
    uczelnią, lub wyświetl komunikat jeżeli nie ma żadnych uczelni wpisanych do
    bazy danych.

    Dla anonimów strona idzie z ``cache_publiczny`` — tak jak
    ``UczelniaView``, który renderuje ten sam szablon. Komunikat po
    wylogowaniu (przekierowanie tutaj) obsługuje sam dekorator.
    """
    uczelnia = Uczelnia.objects.get_for_request(request)

    if uczelnia is None:
        return shortcuts.render(request, "browse/brak_uczelni.html")

    # Użyj wspólnej funkcji z bpp.views.browse aby uniknąć duplikacji kodu
    from bpp.liczniki_strony_glownej import liczniki_do_szablonu
    from bpp.views.browse import get_uczelnia_context_data
    from bpp.views.browse.uczelnia import seo_uczelni

    context = get_uczelnia_context_data(uczelnia, jezyk=get_language())
    # FD#635: teksty liczników w języku strony, po cache'u kontekstu.
    context["liczniki"] = liczniki_do_szablonu(context.get("liczniki_policzone"))
    context["show_zglos_button"] = uczelnia.sprawdz_uprawnienie(
        "formularz_zglaszania_publikacji", request
    )
    context["show_zglos_osiagniecie_button"] = uczelnia.sprawdz_uprawnienie(
        "formularz_zglaszania_osiagniec_artystycznych", request, "ignoruj_grupe"
    )
    # Poza cache'em kontekstu: metadane zależą od hosta i języka.
    context["seo"] = seo_uczelni(request, uczelnia)

    return shortcuts.render(request, "browse/uczelnia.html", context)


def _favicon_uczelni(request):
    uczelnia = getattr(request, "_uczelnia", None)
    if uczelnia is None:
        uczelnia = Uczelnia.objects.filter(pk=1).first()
    return uczelnia.favicon_ico if uczelnia is not None else None


def _favicon_etag(request):
    plik = _favicon_uczelni(request)
    return getattr(plik, "name", None) or None


# Bez cache po stronie serwera (dawniej cache_page na godzinę — po zmianie
# ikony serwował starą): ETag = nazwa pliku (nowy plik = nowa nazwa), więc
# przeglądarka dostaje tanie 304, dopóki ikona się nie zmieni.
@condition(etag_func=_favicon_etag)
def favicon(request):
    plik = _favicon_uczelni(request)
    if plik is None:
        return HttpResponse("create Uczelnia object first")

    try:
        odpowiedz = sendfile(request, plik.path)
    except ValueError:
        return HttpResponse("icon image is not set")
    odpowiedz["Cache-Control"] = "public, max-age=0, must-revalidate"
    return odpowiedz


@require_POST
def update_multiseek_title(request):
    """Zmiana tytułu raportu wyszukiwarki w sesji — tylko POST z tokenem
    CSRF (JS: multiseek-tytul.js, multiseek-wyniki-ramka.js)."""
    v = sanitize_multiseek_title(request.POST.get("value"))
    request.session["MULTISEEK_TITLE"] = v
    return JsonResponse(v, safe=False)


# !/usr/bin/env python
# vim:ts=4:sw=4:et:ft=python
#
# Caching decorator for Django /jsi18n/
# http://wtanaka.com/django/jsi18ncache
#
# Copyright (C) 2009 Wesley Tanaka <http://wtanaka.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

TEN_YEARS = datetime.timedelta(days=3650)


def javascript_catalog(request, domain="djangojs", packages=None):
    import django.views.i18n

    response = django.views.i18n.javascript_catalog(
        request, domain=domain, packages=packages
    )
    from django.utils.translation import check_for_language

    if (
        request.GET
        and "language" in request.GET
        and check_for_language(request.GET["language"])
    ):
        expires = datetime.datetime.now() + TEN_YEARS
        response["Expires"] = expires.strftime("%a, %d %b %Y %H:%M:%S GMT")
        response["Cache-Control"] = "public"
    return response


def handler404(request, exception):
    return page_not_found(request, exception, "404.html")


def handler403(request, exception=None):
    return permission_denied(request, exception, "403.html")


def handler500(request):
    # Wyczerpana pula połączeń poza widokiem (np. ``SiteResolutionMiddleware``
    # pyta o ``Site`` przed widokiem, gdzie ``process_exception`` nie działa)
    # — też 503 z ``Retry-After`` zamiast 500. Django woła ten handler
    # wewnątrz ``except``, więc wyjątek jest w ``sys.exc_info()``.
    from django_bpp.pula_polaczen import (
        czy_wyczerpana_pula_polaczen,
        odpowiedz_przeciazenia,
        zglos_przeciazenie,
    )

    wyjatek = sys.exc_info()[1]
    if czy_wyczerpana_pula_polaczen(wyjatek):
        zglos_przeciazenie(request, wyjatek)
        return odpowiedz_przeciazenia()

    # Serwuje pre-renderowany 500.html z STATIC_ROOT (generuje go
    # `generate_500_page` w fazie 2 entrypointu kontenera).
    # Renderowanie 50x.html w runtime było rekurencyjne: Django stdlib
    # `server_error()` woła `template.render()` bez request, więc context
    # processory nie odpalają, `THEME_NAME` jest pusty, kompresor próbuje
    # otworzyć STATIC_ROOT jako plik → IsADirectoryError.
    static_500 = Path(settings.STATIC_ROOT) / "500.html"
    try:
        body = static_500.read_text(encoding="utf-8")
    except OSError:
        body = (
            "<!doctype html><html lang='pl'><meta charset='utf-8'>"
            "<title>Błąd 500</title>"
            "<h1>Wystąpił błąd serwera</h1>"
            "<p>Spróbuj ponownie za chwilę.</p>"
        )
    return HttpResponseServerError(body, content_type="text/html; charset=utf-8")


def _read_static_robots(settings):
    """Zwróć treść statycznego robots.txt (lista Disallow).

    Najpierw STATIC_ROOT (produkcja po collectstatic), w razie braku —
    przez staticfiles finders (dev/test, gdzie collectstatic nie biegł).
    """
    import os

    candidate = os.path.join(settings.STATIC_ROOT or "", "robots.txt")
    if os.path.exists(candidate):
        path = candidate
    else:
        from django.contrib.staticfiles import finders

        path = finders.find("robots.txt")

    if not path:
        # Nie powinno się zdarzyć — robots.txt jest w src/bpp/static/.
        return "User-agent: *\n"

    with open(path, encoding="utf-8") as f:
        return f.read()


@vary_on_headers("Host")
def robots_txt(request):
    """Serwuj robots.txt z host-zależną dyrektywą Sitemap.

    W konfiguracji testowej blokujemy całość (Disallow: /) i nie ogłaszamy
    sitemapy. W produkcji do listy Disallow dopisujemy bezwzględny URL
    sitemapy zbudowany z hosta requestu — poprawny dla każdego z domen
    multi-hosted (hardcode jednej domeny byłby błędny dla pozostałych).

    `vary_on_headers("Host")` jest KONIECZNE: widok jest owinięty w
    `cache_page` (urls.py), a odpowiedź zależy teraz od hosta. Bez
    `Vary: Host` pierwszy request po wygaśnięciu cache (np. wewnętrzny
    `appserver:8000` albo probe po IP) zabetonowałby swój host w
    sitemapie serwowanej WSZYSTKIM domenom na 24h. Vary keyuje cache
    per-host.
    """
    from django.conf import settings

    if getattr(settings, "DJANGO_BPP_ENABLE_TEST_CONFIGURATION", False):
        return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")

    body = _read_static_robots(settings).rstrip("\n")
    sitemap_url = request.build_absolute_uri("/sitemap.xml")
    body = f"{body}\n\nSitemap: {sitemap_url}\n"
    return HttpResponse(body, content_type="text/plain")
