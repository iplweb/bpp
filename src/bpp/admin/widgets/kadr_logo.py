"""Kadr i podgląd logo uczelni na pasku menu (FD#746).

Pole ``Uczelnia.logo_kadr`` z edytorem (``bpp/js/admin-kadr-logo.js``):
wybór fragmentu logo myszą albo suwakami i podgląd na jasnym i ciemnym pasku
z ustawieniami z sąsiednich pól (usuwanie białego tła, kształt, wersja na
ciemny pasek). Bez JS zostaje zwykłe pole tekstowe z kadrem
``x,y,szerokość,wysokość`` (ułamki 0–1). Przycina serwer
(``bpp/util/logo_pasek.py``).
"""

from django import forms


def _adres(plik):
    return plik.url if plik else ""


class KadrLogoWidget(forms.Widget):
    template_name = "admin/widgets/kadr_logo.html"

    #: Ustawia formularz (UczelniaAdminForm) — do adresów zapisanych plików.
    uczelnia = None

    class Media:
        css = {"all": ["bpp/css/admin-kadr-logo.css"]}
        js = [forms.Script("bpp/js/admin-kadr-logo.js", type="module")]

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        u = self.uczelnia
        context["widget"].update(
            {
                "adres_svg": _adres(u.logo_svg) if u is not None else "",
                "adres_www": _adres(u.logo_www) if u is not None else "",
                "adres_ciemne": _adres(u.logo_ciemne) if u is not None else "",
            }
        )
        return context
