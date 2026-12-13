"""Edytor kolejności i widoczności identyfikatorów na stronie autora
(FD#708).

Lista kafelków — wszystkie typy ze słownika „Typy identyfikatorów autorów”,
także systemowe (ORCID, PBN, system kadrowy, BPP ID) — w kolejności
wyświetlania dla uczelni. Kafelek ma uchwyt do przeciągania (jquery-ui
``.sortable`` z Grappelli) i checkbox „pokazuj” (jak edytor linków
z FD#707). JS zapisuje stan do ukrytego inputa jako JSON
``[{"pk": int, "widoczny": bool}, ...]``; ``kolejnosc_do_zapisu`` w ``clean``
sanityzuje to, co przyjdzie POST-em, i zamienia ustawienie równe słownikowi
(ta sama kolejność, wszystko widoczne) na ``None``.

To jest admin (Grappelli) → ikony EMOJI, nie Foundation Icons.
"""

import json

from django import forms
from django.template.loader import get_template
from django.urls import reverse

from bpp.models.identyfikator_autora import (
    Typ_Identyfikatora_Autora,
    parsuj_kolejnosc,
    uloz_typy,
)


def _z_formularza(value):
    """Wartość widgetu (JSON-string / lista / puste) → lista do parsowania."""
    if isinstance(value, str):
        try:
            return json.loads(value) if value else []
        except (ValueError, TypeError):
            return []
    return value


def kolejnosc_do_zapisu(value):
    """Konfiguracja do zapisania w uczelni albo ``None`` (= jak w słowniku).

    Nieznane i powtórzone ``pk`` odpadają, brakujące typy idą na koniec
    jako widoczne."""
    przyslana = parsuj_kolejnosc(_z_formularza(value))
    if not przyslana:
        return None
    slownik = [t.pk for t in Typ_Identyfikatora_Autora.objects.all()]
    znane = set(slownik)
    wynik = [(pk, widoczny) for pk, widoczny in przyslana if pk in znane]
    obecne = {pk for pk, _ in wynik}
    wynik += [(pk, True) for pk in slownik if pk not in obecne]
    if [pk for pk, _ in wynik] == slownik and all(w for _, w in wynik):
        return None
    return [{"pk": pk, "widoczny": widoczny} for pk, widoczny in wynik]


class KolejnoscIdentyfikatorowWidget(forms.Widget):
    template_name = "admin/widgets/kolejnosc_identyfikatorow.html"

    class Media:
        css = {"all": ("grappelli/jquery/ui/jquery-ui.min.css",)}
        js = (
            "grappelli/jquery/ui/jquery-ui.min.js",
            "bpp/js/kolejnosc_identyfikatorow_edytor.js",
        )

    def render(self, name, value, attrs=None, renderer=None):
        pozycje = uloz_typy(_z_formularza(value))
        slownik = [t.pk for t in Typ_Identyfikatora_Autora.objects.all()]
        wlasna = [t.pk for t, _ in pozycje] != slownik or not all(w for _, w in pozycje)
        context = {
            "name": name,
            "value_json": json.dumps([{"pk": t.pk, "widoczny": w} for t, w in pozycje]),
            "kolejnosc_slownika_json": json.dumps(slownik),
            "kafelki": [{"typ": t, "widoczny": w} for t, w in pozycje],
            "wlasna": wlasna,
            "url_slownika": reverse("admin:bpp_typ_identyfikatora_autora_changelist"),
        }
        return get_template(self.template_name).render(context)

    def value_from_datadict(self, data, files, name):
        return data.get(name)
