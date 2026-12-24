"""Edytor kolejności linków zewnętrznych na stronie pracy (FD#707).

Lista kafelków (rodzajów linków) w kolejności wyświetlania; kafelek ma
uchwyt do przeciągania (jquery-ui ``.sortable`` z Grappelli) i checkbox
„pokazuj”. JS serializuje stan do ukrytego inputa jako JSON
``[{"klucz": str, "widoczny": bool}, ...]``; ``waliduj_kolejnosc`` w
``clean`` sanityzuje to, co przyjdzie POST-em.

To jest admin (Grappelli) → ikony EMOJI, nie Foundation Icons.
"""

import json

from django import forms
from django.template.loader import get_template

from bpp.linki_zewnetrzne import (
    KATALOG_WG_KLUCZA,
    uzupelnij_brakujace,
    waliduj_kolejnosc,
)


def _parsuj_wartosc(value):
    """Zamień wartość widgetu (JSON-string / lista / puste) na listę."""
    if not value:
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return []
    return value if isinstance(value, list) else []


class KolejnoscLinkowWidget(forms.Widget):
    template_name = "admin/widgets/kolejnosc_linkow.html"

    class Media:
        css = {"all": ("grappelli/jquery/ui/jquery-ui.min.css",)}
        js = (
            "grappelli/jquery/ui/jquery-ui.min.js",
            "bpp/js/kolejnosc_linkow_edytor.js",
        )

    def render(self, name, value, attrs=None, renderer=None):
        pozycje = uzupelnij_brakujace(waliduj_kolejnosc(_parsuj_wartosc(value)))
        kafelki = [
            {"rodzaj": KATALOG_WG_KLUCZA[p["klucz"]], "widoczny": p["widoczny"]}
            for p in pozycje
        ]
        context = {
            "name": name,
            "value_json": json.dumps(pozycje),
            "kafelki": kafelki,
        }
        return get_template(self.template_name).render(context)

    def value_from_datadict(self, data, files, name):
        return data.get(name)
