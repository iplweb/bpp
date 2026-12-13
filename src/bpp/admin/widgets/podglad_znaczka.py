"""Lista rozwijana z podglądem wybranego wyglądu znaczka metryk.

Pod listą „Wygląd znaczka Altmetric” / „Wygląd znaczka PlumX” stoi obrazek
wybranej opcji; ``bpp/js/admin-podglad-znaczka.js`` podmienia go po zmianie
wyboru. Obrazki to statyczne zrzuty prawdziwych widżetów
(``bpp/images/znaczki-metryk/<serwis>-<wartość>.png``) — w module redagowania
nie ładujemy skryptów serwisów zewnętrznych.
"""

import json

from django import forms
from django.templatetags.static import static

KATALOG_OBRAZKOW = "bpp/images/znaczki-metryk"


def sciezka_obrazka(serwis, wartosc):
    """Ścieżka (względem static) zrzutu wariantu ``wartosc`` znaczka ``serwis``."""
    return f"{KATALOG_OBRAZKOW}/{serwis}-{wartosc}.png"


class SelectZPodglademZnaczka(forms.Select):
    template_name = "admin/widgets/podglad_znaczka.html"

    class Media:
        css = {"all": ["bpp/css/admin-podglad-znaczka.css"]}
        js = ["bpp/js/admin-podglad-znaczka.js"]

    def __init__(self, serwis, attrs=None, choices=()):
        self.serwis = serwis
        super().__init__(attrs, choices)

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        obrazki = {
            str(wartosc): static(sciezka_obrazka(self.serwis, wartosc))
            for wartosc, _etykieta in self.choices
            if wartosc != ""
        }
        wybrana = str(value[0]) if isinstance(value, list | tuple) else str(value)
        if wybrana not in obrazki and obrazki:
            wybrana = next(iter(obrazki))
        context["podglad"] = {
            "obrazki_json": json.dumps(obrazki),
            "src": obrazki.get(wybrana, ""),
        }
        return context
