"""Edytor kolejności identyfikatorów na stronie autora (FD#708).

Lista kafelków — wszystkie typy ze słownika „Typy identyfikatorów autorów”,
także systemowe (ORCID, PBN, system kadrowy, BPP ID) — w kolejności
wyświetlania dla uczelni. Kafelek ma uchwyt do przeciągania (jquery-ui
``.sortable`` z Grappelli); JS zapisuje kolejność do ukrytego inputa jako
JSON z listą ``pk`` typów. ``kolejnosc_do_zapisu`` w ``clean`` sanityzuje to,
co przyjdzie POST-em, i zamienia kolejność równą słownikowi na ``None``.

To jest admin (Grappelli) → ikony EMOJI, nie Foundation Icons.
"""

import json

from django import forms
from django.template.loader import get_template
from django.urls import reverse

from bpp.models.identyfikator_autora import (
    Typ_Identyfikatora_Autora,
    uloz_typy,
)


def parsuj_kolejnosc(value):
    """Wartość widgetu (JSON-string / lista / puste) → lista ``pk``."""
    if isinstance(value, str):
        try:
            value = json.loads(value) if value else []
        except (ValueError, TypeError):
            return []
    if not isinstance(value, list):
        return []
    wynik = []
    for pk in value:
        try:
            wynik.append(int(pk))
        except (TypeError, ValueError):
            continue
    return wynik


def kolejnosc_do_zapisu(value):
    """Lista ``pk`` do zapisania w uczelni albo ``None`` (= jak w słowniku).

    Nieznane i powtórzone ``pk`` odpadają, brakujące typy idą na koniec."""
    przyslana = parsuj_kolejnosc(value)
    if not przyslana:
        return None
    slownik = [t.pk for t in Typ_Identyfikatora_Autora.objects.all()]
    znane = set(slownik)
    wynik = []
    for pk in przyslana:
        if pk in znane and pk not in wynik:
            wynik.append(pk)
    wynik += [pk for pk in slownik if pk not in wynik]
    return None if wynik == slownik else wynik


class KolejnoscIdentyfikatorowWidget(forms.Widget):
    template_name = "admin/widgets/kolejnosc_identyfikatorow.html"

    class Media:
        css = {"all": ("grappelli/jquery/ui/jquery-ui.min.css",)}
        js = (
            "grappelli/jquery/ui/jquery-ui.min.js",
            "bpp/js/kolejnosc_identyfikatorow_edytor.js",
        )

    def render(self, name, value, attrs=None, renderer=None):
        typy = uloz_typy(parsuj_kolejnosc(value))
        slownik = [t.pk for t in Typ_Identyfikatora_Autora.objects.all()]
        context = {
            "name": name,
            "value_json": json.dumps([t.pk for t in typy]),
            "kolejnosc_slownika_json": json.dumps(slownik),
            "typy": typy,
            "wlasna": [t.pk for t in typy] != slownik,
            "url_slownika": reverse("admin:bpp_typ_identyfikatora_autora_changelist"),
        }
        return get_template(self.template_name).render(context)

    def value_from_datadict(self, data, files, name):
        return data.get(name)
