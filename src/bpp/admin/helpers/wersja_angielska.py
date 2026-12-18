"""Fieldset „Wersja angielska” w adminie słowników (FD 669)."""

#: Pola z angielską wersją nazwy/skrótu (``NazwaAngielska``, ``SkrotAngielski``).
POLA_WERSJI_ANGIELSKIEJ = ("nazwa_en", "skrot_en")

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
    """Przenosi pola wersji angielskiej do osobnego fieldsetu na końcu
    formularza — także w adminach bez jawnych ``fieldsets`` i w adminach
    z jawną listą ``fields`` (pole dokładane, gdy model je ma)."""

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        nazwy_pol = {f.name for f in self.model._meta.get_fields()}
        pola_en = [p for p in POLA_WERSJI_ANGIELSKIEJ if p in nazwy_pol]
        if not pola_en:
            return fieldsets
        wynik = [
            (nazwa, {**opcje, "fields": _bez_pol(opcje.get("fields", ()), pola_en)})
            for nazwa, opcje in fieldsets
        ]
        wynik.append(
            (
                "Wersja angielska",
                {
                    "fields": pola_en,
                    "classes": ("grp-collapse grp-open",),
                    "description": OPIS_WERSJI_ANGIELSKIEJ,
                },
            )
        )
        return wynik
