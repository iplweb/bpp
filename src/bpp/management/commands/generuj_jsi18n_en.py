"""Generuje ``bpp/static/bpp/js/jsi18n-en.js`` — angielski katalog tekstów JS.

FD 669. Katalog polski (``jsi18n-pl.js``, teksty pakietu multiseek) jest
wbudowany w bundle na stałe. Teksty skryptów BPP mają polskie msgid
(``gettext("…")``), więc po polsku nie potrzebują katalogu, a po angielsku
biorą tłumaczenia z ``locale/en/LC_MESSAGES/djangojs.po``.

Wygenerowany plik też jest w bundlu (zaraz po ``jsi18n-pl.js``) i działa
tylko na stronie z ``<html lang="en">``: PODMIENIA wtedy katalog (zamiast
go uzupełniać — inaczej zostałyby polskie tłumaczenia multiseeka), liczbę
mnogą i formaty liczb/dat. Dzięki temu nie ma osobnego żądania ani skryptu
inline (CSP), a bundle pozostaje jeden dla obu języków.

Po zmianie tekstów w JS: ``manage.py makemessages -d djangojs -l en``,
uzupełnij ``djangojs.po``, ``compilemessages``, a potem ta komenda
i ``grunt build``.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import translation
from django.utils.translation.trans_real import DjangoTranslation
from django.views.i18n import JavaScriptCatalog, get_formats

DOMYSLNY_PLIK = (
    Path(__file__).resolve().parents[2] / "static" / "bpp" / "js" / "jsi18n-en.js"
)

SZABLON = """\
// Katalog tekstów JS w wersji angielskiej (FD 669).
// Wygenerowany przez: manage.py generuj_jsi18n_en — nie edytuj ręcznie.
// Działa tylko na stronie z <html lang="en">: podmienia katalog polski
// (jsi18n-pl.js), liczbę mnogą i formaty.

'use strict';
{
  const globals = window;
  const django = globals.django || (globals.django = {});
  if (globals.document && globals.document.documentElement.lang === 'en') {
    django.catalog = %(catalog)s;
    django.pluralidx = function(n) {
      const v = %(plural)s;
      if (typeof v === 'boolean') {
        return v ? 1 : 0;
      }
      return v;
    };
    globals.pluralidx = django.pluralidx;
    django.formats = %(formats)s;
  }
}
"""


def katalog_en():
    """Słownik ``(katalog, liczba_mnoga, formaty)`` dla języka angielskiego."""
    widok = JavaScriptCatalog()
    with translation.override("en"):
        widok.translation = DjangoTranslation("en", domain="djangojs")
        katalog = widok.get_catalog()
        plural = widok.get_plural() or "(n != 1)"
        formaty = get_formats()
    return katalog, plural, formaty


def tresc_pliku():
    katalog, plural, formaty = katalog_en()

    def js(obiekt):
        return json.dumps(obiekt, sort_keys=True, indent=2, ensure_ascii=True)

    def wciecie(tekst):
        return tekst.replace("\n", "\n    ")

    return SZABLON % {
        "catalog": wciecie(js(katalog)),
        "plural": plural,
        "formats": wciecie(js(formaty)),
    }


class Command(BaseCommand):
    help = "Generuje angielski katalog tekstów JS (bpp/js/jsi18n-en.js)."

    def add_arguments(self, parser):
        parser.add_argument("--plik", default=str(DOMYSLNY_PLIK))

    def handle(self, *args, **options):
        plik = Path(options["plik"])
        plik.write_text(tresc_pliku(), encoding="utf-8")
        self.stdout.write(f"Zapisano {plik}")
