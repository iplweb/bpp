"""Pole „Grafika w tle stron” z podglądem na makiecie strony (FD#746).

Pod zwykłym wyborem pliku dwie makiety strony BPP (jasna i ciemna): pasek
menu z logo uczelni, nagłówek, kafle, wiersze treści i stopka, a pod nimi
grafika w tle. Położenie, wielkość i widoczność bierze z zastosowanego
motywu konfiguratora wyglądu (albo wartości domyślne konfiguratora).
Podgląd odświeża ``bpp/js/admin-grafika-w-tle.js`` od razu po wybraniu
pliku, przed zapisem.
"""

import json

from django import forms
from django.contrib.admin.widgets import AdminFileWidget

# Jak SCHEMAT w motyw-konfig.js (tlo_pozycja, tlo_rozmiar, tlo_widocznosc).
POZYCJE = (
    "lewy-gorny",
    "prawy-gorny",
    "lewy-dolny",
    "prawy-dolny",
    "gora",
    "dol",
    "srodek",
    "kafelki",
    "caly",
)
ROZMIARY = ("maly", "sredni", "duzy")
WIDOCZNOSCI = ("100", "60", "30", "12")
DOMYSLNE = {"pozycja": "prawy-dolny", "rozmiar": "sredni", "widocznosc": "30"}


def ustawienia_tla(konfig):
    """Konfig zastosowanego motywu → ustawienia tła dla makiety.

    Zwraca słownik ``pozycja``/``rozmiar``/``widocznosc`` (zawsze poprawne
    wartości) oraz ``z_motywu`` — czy wzięte z motywu z włączoną grafiką.
    """
    k = konfig if isinstance(konfig, dict) else {}
    wynik = dict(DOMYSLNE)
    for klucz, pole, dozwolone in (
        ("pozycja", "tlo_pozycja", POZYCJE),
        ("rozmiar", "tlo_rozmiar", ROZMIARY),
        ("widocznosc", "tlo_widocznosc", WIDOCZNOSCI),
    ):
        wartosc = str(k.get(pole, ""))
        if wartosc in dozwolone:
            wynik[klucz] = wartosc
    wynik["z_motywu"] = bool(k.get("tlo_obraz_pokaz") or k.get("tlo_obraz"))
    return wynik


class GrafikaWTleWidget(AdminFileWidget):
    template_name = "admin/widgets/grafika_w_tle.html"

    #: Ustawia formularz (UczelniaAdminForm) — logo i motyw tej uczelni.
    uczelnia = None

    class Media:
        css = {"all": ["bpp/css/admin-grafika-w-tle.css"]}
        js = [forms.Script("bpp/js/admin-grafika-w-tle.js", type="module")]

    def get_context(self, name, value, attrs):
        from django.urls import reverse

        from bpp.models import MotywWlasny

        context = super().get_context(name, value, attrs)
        u = self.uczelnia
        konfig = None
        logo = ""
        if u is not None and u.pk:
            motyw = MotywWlasny.objects.filter(uczelnia=u).first()
            konfig = motyw.konfig if motyw is not None else None
            logo = u.logo_na_pasku_url or ""
        ustawienia = ustawienia_tla(konfig)
        context["widget"].update(
            {
                "adres_pliku": value.url if value and hasattr(value, "url") else "",
                "adres_logo": logo,
                "ustawienia": json.dumps(ustawienia),
                "z_motywu": ustawienia["z_motywu"],
                "adres_konfiguratora": reverse("bpp:konfigurator_wygladu"),
                "makiety": [
                    ("jasna", "jasny motyw"),
                    ("ciemna", "tryb ciemny"),
                ],
            }
        )
        return context
