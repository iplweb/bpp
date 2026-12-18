"""Zakładka „EN” (wersja angielska) w adminie słowników (FD 669)."""

#: Pola z angielską wersją danych, w kolejności w zakładce.
POLA_WERSJI_ANGIELSKIEJ = (
    "nazwa_en",
    "nazwa_dopelniacz_en",
    "skrot_en",
    "skrot_en_przed",
    "skrot_en_po",
    "tytul_strony_glownej_en",
    "komunikat_strony_glownej_en",
    "opis_en",
)

#: Tytuł fieldsetu z polami wersji angielskiej.
FIELDSET_WERSJI_ANGIELSKIEJ = "Wersja angielska"

#: Etykieta zakładki z tym fieldsetem.
ZAKLADKA_EN = "EN"

#: Etykieta pierwszej zakładki w adminach, które same zakładek nie mają.
ZAKLADKA_OGOLNE = "Ogólne"

OPIS_WERSJI_ANGIELSKIEJ = (
    "Pokazywane w angielskiej wersji strony publicznej (przełącznik języka "
    "z flagą). Puste pole = w wersji angielskiej pokazuje się wartość polska."
)


def _bez_pol(pola, usun):
    wynik = []
    for pole in pola:
        if isinstance(pole, (list, tuple)):
            wiersz = tuple(p for p in pole if p not in usun)
            if wiersz:
                wynik.append(wiersz)
        elif pole not in usun:
            wynik.append(pole)
    return wynik


class WersjaAngielskaAdminMixin:
    """Przenosi pola wersji angielskiej do osobnego fieldsetu w zakładce
    „EN”, drugiej z kolei — także w adminach bez jawnych ``fieldsets``
    i w adminach z jawną listą ``fields`` (pole dokładane, gdy model je ma).

    Admin z własnymi zakładkami (``grp_tabs``) dostaje „EN” zaraz po
    pierwszej; admin bez zakładek dostaje dwie: „Ogólne” (wszystkie
    dotychczasowe sekcje) i „EN”."""

    def _pola_en(self):
        nazwy_pol = {f.name for f in self.model._meta.get_fields()}
        pominiete = set(self.exclude or ())
        return [
            p for p in POLA_WERSJI_ANGIELSKIEJ if p in nazwy_pol and p not in pominiete
        ]

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        pola_en = self._pola_en()
        if not pola_en:
            return fieldsets
        wynik = [
            (nazwa, {**opcje, "fields": _bez_pol(opcje.get("fields", ()), pola_en)})
            for nazwa, opcje in fieldsets
        ]
        wynik.append(
            (
                FIELDSET_WERSJI_ANGIELSKIEJ,
                {"fields": pola_en, "description": OPIS_WERSJI_ANGIELSKIEJ},
            )
        )
        return wynik

    def get_grp_tabs(self, request, obj=None):
        zakladki = getattr(self, "grp_tabs", None)
        if not self._pola_en():
            return zakladki
        en = (ZAKLADKA_EN, (FIELDSET_WERSJI_ANGIELSKIEJ,))
        if zakladki:
            zakladki = list(zakladki)
            return [zakladki[0], en, *zakladki[1:]]
        pozostale = tuple(
            nazwa
            for nazwa, _opcje in self.get_fieldsets(request, obj)
            if nazwa != FIELDSET_WERSJI_ANGIELSKIEJ
        )
        return [(ZAKLADKA_OGOLNE, pozostale), en]
