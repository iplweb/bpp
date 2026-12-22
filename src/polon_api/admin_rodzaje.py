"""Listy rekordów z POL-on w adminie — osobna dla każdego rodzaju danych.

Podobnie jak dane pobrane z PBN: pobieranie idzie przez stronę „POL-on”,
a pobrane rekordy ogląda się tutaj, z kolumnami właściwymi dla rodzaju.
Szczegóły rekordu (pełne dane z POL-on i historia zmian) — jak w
„Rekordach z POL-on”.
"""

from django.contrib import admin

from .admin import PolonRekordAdmin
from .models import (
    PolonJednostka,
    PolonOsiagniecie,
    PolonPatent,
    PolonPracownik,
    PolonProjekt,
)


def _wartosc(slownik, *sciezka):
    """Wartość zagnieżdżona w danych z POL-on albo ``""``."""
    for klucz in sciezka:
        if isinstance(slownik, list):
            slownik = slownik[0] if slownik else None
        if not isinstance(slownik, dict):
            return ""
        slownik = slownik.get(klucz)
    return "" if slownik is None else slownik


def _lista(wartosc):
    if isinstance(wartosc, dict):
        # Odpowiedzi „aktualne/archiwalne” albo z kluczem z listą.
        for v in wartosc.values():
            if isinstance(v, list):
                return v
        return []
    return wartosc if isinstance(wartosc, list) else []


class _RodzajAdmin(PolonRekordAdmin):
    list_filter = ["ostatnie_pobranie", "instytucja_uuid"]
    list_display_links = ["identyfikator"]


@admin.register(PolonPracownik)
class PolonPracownikAdmin(_RodzajAdmin):
    list_display = [
        "nazwisko",
        "imie",
        "orcid",
        "zatrudnienie",
        "nieobecnosci",
        "identyfikator",
        "ostatnie_pobranie",
    ]
    list_display_links = ["nazwisko"]
    search_fields = ["identyfikator", "dane__surname", "dane__name"]
    ordering = ["dane__surname", "dane__name"]

    @admin.display(description="Nazwisko", ordering="dane__surname")
    def nazwisko(self, obj):
        return _wartosc(obj.dane, "surname")

    @admin.display(description="Imię")
    def imie(self, obj):
        return " ".join(
            str(v)
            for v in (_wartosc(obj.dane, "name"), _wartosc(obj.dane, "secondName"))
            if v
        )

    @admin.display(description="ORCID")
    def orcid(self, obj):
        return _wartosc(obj.szczegoly, "dane", "additionalData", "orcid")

    @admin.display(description="Zatrudnienie")
    def zatrudnienie(self, obj):
        zatrudnienia = _lista(_wartosc(obj.szczegoly, "zatrudnienia"))
        return "; ".join(
            f"od {z.get('fromDate') or '?'}"
            + (f" do {z['toDate']}" if z.get("toDate") else "")
            for z in zatrudnienia
            if isinstance(z, dict)
        )

    @admin.display(description="Nieobecności (lata)")
    def nieobecnosci(self, obj):
        wpisy = _lista(_wartosc(obj.szczegoly, "nieobecnosci", "myInstAbsence"))
        if not wpisy:
            wpisy = _lista(_wartosc(obj.szczegoly, "nieobecnosci"))
        return ", ".join(
            f"{w.get('year')}: {w.get('absence')} dni"
            for w in wpisy
            if isinstance(w, dict) and w.get("year")
        )


@admin.register(PolonProjekt)
class PolonProjektAdmin(_RodzajAdmin):
    list_display = ["tytul", "identyfikator", "ostatnie_pobranie"]
    list_display_links = ["tytul"]
    search_fields = [
        "identyfikator",
        "dane__basicInformation__projectTitlePl",
        "dane__title",
    ]

    @admin.display(description="Tytuł")
    def tytul(self, obj):
        return self.opis(obj)


@admin.register(PolonPatent)
class PolonPatentAdmin(_RodzajAdmin):
    list_display = ["tytul", "typ", "identyfikator", "ostatnie_pobranie"]
    list_display_links = ["tytul"]
    search_fields = ["identyfikator", "dane__title", "dane__productTitle"]

    @admin.display(description="Tytuł")
    def tytul(self, obj):
        return self.opis(obj)

    @admin.display(description="Rodzaj ochrony")
    def typ(self, obj):
        return _wartosc(obj.dane, "patentType")


@admin.register(PolonOsiagniecie)
class PolonOsiagniecieAdmin(_RodzajAdmin):
    list_display = ["tytul", "identyfikator", "ostatnie_pobranie"]
    list_display_links = ["tytul"]
    search_fields = ["identyfikator", "dane__title"]

    @admin.display(description="Tytuł")
    def tytul(self, obj):
        return self.opis(obj)


@admin.register(PolonJednostka)
class PolonJednostkaAdmin(_RodzajAdmin):
    list_display = [
        "nazwa",
        "rodzaj_jednostki",
        "nadrzedna",
        "status_jednostki",
        "miasto",
        "ostatnie_pobranie",
    ]
    list_display_links = ["nazwa"]
    search_fields = ["identyfikator", "dane__name"]
    ordering = ["dane__name"]

    def get_changelist_instance(self, request):
        # Nazwy jednostek nadrzędnych jednym zapytaniem na stronę listy.
        self._nazwy = dict(
            PolonJednostka.objects.values_list("identyfikator", "dane__name")
        )
        return super().get_changelist_instance(request)

    @admin.display(description="Nazwa", ordering="dane__name")
    def nazwa(self, obj):
        return _wartosc(obj.dane, "name")

    @admin.display(description="Rodzaj")
    def rodzaj_jednostki(self, obj):
        return _wartosc(obj.dane, "kind")

    @admin.display(description="Jednostka nadrzędna")
    def nadrzedna(self, obj):
        rodzic = _wartosc(obj.dane, "parentUuid")
        return getattr(self, "_nazwy", {}).get(rodzic, rodzic) if rodzic else ""

    @admin.display(description="Status")
    def status_jednostki(self, obj):
        return _wartosc(obj.dane, "status")

    @admin.display(description="Miasto")
    def miasto(self, obj):
        return _wartosc(obj.dane, "city")
