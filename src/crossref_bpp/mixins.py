"""Stare adresy dodawania rekordu z CrossRef w adminie → importer publikacji.

Ekran „Pobierz z CrossRef” (``…/pobierz-z-crossref/``, także wariant
``…/pobierz-z-crossref-pbn/``) i formularz „Dodaj” wypełniany po
``?identyfikator_doi=`` zastąpił importer publikacji. Stare adresy mogą
jeszcze siedzieć w zakładkach i w instrukcjach — przekierowujemy je na
importer, od razu na źródło CrossRef, z DOI z adresu, jeśli był podany.
"""

from urllib.parse import urlencode

from django.http import HttpResponseRedirect
from django.urls import re_path, reverse

from bpp import const

#: Nazwa dostawcy CrossRef w importerze publikacji (``?provider=``).
IMPORTER_PROVIDER_CROSSREF = "CrossRef"


def adres_importera_crossref(doi=None):
    """Adres importera publikacji otwartego na źródle CrossRef, z DOI
    wpisanym w pole identyfikatora, jeśli podano."""
    parametry = {"provider": IMPORTER_PROVIDER_CROSSREF}
    if doi:
        parametry["identifier"] = doi
    return reverse("importer_publikacji:index") + "?" + urlencode(parametry)


class StaryCrossrefNaImporterMixin:
    """Mixin ``ModelAdmin`` wydawnictw: stare wejścia do dodawania rekordu
    z CrossRef przekierowują na importer publikacji."""

    def get_urls(self):
        stare = [
            re_path(
                r"^pobierz-z-crossref(?:-pbn)?/$",
                self.admin_site.admin_view(self.przekieruj_do_importera_crossref),
            )
        ]
        return stare + super().get_urls()

    def przekieruj_do_importera_crossref(self, request):
        # Stary ekran wysyłał DOI formularzem (POST); zakładki mają je w GET.
        dane = request.POST if request.method == "POST" else request.GET
        doi = dane.get(const.CROSSREF_API_PARAM, "").strip()
        return HttpResponseRedirect(adres_importera_crossref(doi))

    def add_view(self, request, form_url="", extra_context=None):
        # Tylko GET: formularz otwarty przed aktualizacją wysyła POST na ten
        # sam adres (z ``?identyfikator_doi=``) — tego zapisu nie przerywamy.
        doi = request.GET.get(const.CROSSREF_API_PARAM, "").strip()
        if request.method == "GET" and doi:
            return HttpResponseRedirect(adres_importera_crossref(doi))
        return super().add_view(request, form_url, extra_context)
