"""Pliki map strony: osobny komplet dla każdej uczelni serwera.

Jedna uczelnia — pliki jak w django-static-sitemaps: ``sitemap.xml`` (indeks)
i ``sitemap-<sekcja>-<strona>.xml[.gz]``, w domenie z ``SITE_ID``.

Kilka uczelni — każda uczelnia dostaje własny indeks ``sitemap-u<pk>.xml``
i pliki ``sitemap-u<pk>-<sekcja>-<strona>.xml[.gz]`` z adresami w jej domenie.
Nazwy zostają płaskie, bo nginx z bpp-deploy rozpoznaje mapy po wzorcu
``/static/sitemap-*``. Adres ``/sitemap.xml`` jest wspólny: ``IndeksMapyView``
wybiera indeks według hosta.
"""

import re

from django.conf import settings
from django.template import loader
from static_sitemaps import conf
from static_sitemaps.generator import SitemapGenerator
from static_sitemaps.views import SitemapView

from bpp.models import Uczelnia
from bpp.util.uczelnia_scope import tylko_jedna_uczelnia
from django_bpp.sitemaps import zbuduj_sekcje

PLIK_MAPY = re.compile(r"^sitemap(-.+)?\.xml(\.gz)?$")


def sekcja_indeksu(uczelnia):
    """Nazwa pliku indeksu uczelni, bez rozszerzenia."""
    return f"sitemap-u{uczelnia.pk}"


class GeneratorMap(SitemapGenerator):
    """Zapisuje mapy wszystkich uczelni i kasuje pliki nieaktualne."""

    def __init__(self, verbosity=0):
        super().__init__(verbosity)
        self.zapisane = set()

    def _write(self, path, output):
        super()._write(path, output)
        self.zapisane.add(path)

    def write_index(self):
        uczelnie = Uczelnia.objects.select_related("site").order_by("pk")
        if len(uczelnie) > 1:
            for uczelnia in uczelnie:
                self._mapa_uczelni(uczelnia)
        else:
            super().write_index()
        self._skasuj_nieaktualne()

    def _mapa_uczelni(self, uczelnia):
        indeks = sekcja_indeksu(uczelnia)
        statyczne = settings.STATIC_URL
        if statyczne.startswith("/"):
            statyczne = f"{conf.FORCE_PROTOCOL}://{uczelnia.site.domain}{statyczne}"

        czesci = []
        for sekcja, mapa in zbuduj_sekcje(uczelnia).items():
            for strona in range(1, mapa.paginator.num_pages + 1):
                plik = f"{indeks}-{sekcja}-{strona}.xml"
                lastmod = self.write_page(mapa, strona, plik)
                if conf.USE_GZIP:
                    plik += ".gz"
                czesci.append({"location": statyczne + plik, "lastmod": lastmod})

        self._write(
            f"{indeks}.xml",
            loader.render_to_string(conf.INDEX_TEMPLATE, {"sitemaps": czesci}),
        )

    def _skasuj_nieaktualne(self):
        """Pliki map spoza tego przebiegu: dawna mapa wspólna, usunięta
        uczelnia, strony, których już nie ma."""
        aktualne = self.zapisane | {f"{plik}.gz" for plik in self.zapisane}
        for plik in self.storage.listdir("")[1]:
            if PLIK_MAPY.match(plik) and plik not in aktualne:
                self.storage.delete(plik)


class IndeksMapyView(SitemapView):
    """``/sitemap.xml`` — indeks uczelni, do której należy host."""

    def get(self, request, *args, **kwargs):
        sekcja = "sitemap"
        uczelnia = Uczelnia.objects.get_for_request(request)
        if uczelnia is not None and not tylko_jedna_uczelnia():
            sekcja = sekcja_indeksu(uczelnia)
        return super().get(request, section=sekcja)
