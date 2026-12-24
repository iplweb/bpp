"""Kadr i podgląd logo uczelni na pasku menu (FD#746).

Pola ``Uczelnia.logo_kadr`` i ``Uczelnia.logo_ciemne_kadr`` z edytorem
(``bpp/js/admin-kadr-logo.js``): wybór fragmentu logo myszą albo suwakami
i podgląd na pasku z ustawieniami z sąsiednich pól (usuwanie białego tła,
kształt, a dla głównego logo także wygląd na ciemnym pasku). Bez JS zostaje
zwykłe pole tekstowe z kadrem ``x,y,szerokość,wysokość`` (ułamki 0–1).
Przycina serwer (``bpp/util/logo_pasek.py``).
"""

import json

from django import forms

from bpp.util.logo_pasek import WARIANTY

# Pola formularza, z których edytor bierze ustawienia podglądu.
POLA_WYGLADU = {
    "jasne": {
        "ramka": "logo_ramka",
        "na_ciemnym": "logo_na_ciemnym_pasku",
        "ciemne": "logo_ciemne",
    },
    "ciemne": {"ramka": "logo_ciemne_ramka"},
}


def _adres(plik):
    return plik.url if plik else ""


class KadrLogoWidget(forms.Widget):
    template_name = "admin/widgets/kadr_logo.html"

    #: Ustawia formularz (UczelniaAdminForm) — do adresów zapisanych plików.
    uczelnia = None

    class Media:
        css = {"all": ["bpp/css/admin-kadr-logo.css"]}
        js = [forms.Script("bpp/js/admin-kadr-logo.js", type="module")]

    def __init__(self, wariant="jasne", attrs=None):
        super().__init__(attrs)
        self.wariant = wariant

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        u = self.uczelnia
        w = WARIANTY[self.wariant]
        pola = POLA_WYGLADU[self.wariant]
        zrodla = [
            [pole, _adres(getattr(u, pole)) if u is not None else ""]
            for pole in w.zrodla
        ]
        context["widget"].update(
            {
                "wariant": self.wariant,
                "zrodla": json.dumps(zrodla),
                "pole_biale_tlo": w.biale_tlo,
                "pole_ramka": pola["ramka"],
                "pole_na_ciemnym": pola.get("na_ciemnym", ""),
                "pole_ciemne": pola.get("ciemne", ""),
                "adres_ciemne": (
                    _adres(u.logo_ciemne) if u is not None and "ciemne" in pola else ""
                ),
            }
        )
        return context
