"""Admin encji projektu badawczego, jego finansowania i grantodawców.

Wprowadzanie danych o projektach odbywa się z poziomu projektu: zespół
i źródła finansowania są inline'ami, bo w oderwaniu od projektu nie mają
sensu. Słownik instytucji finansujących jest osobnym adminem — jest
współdzielony między projektami i uzupełniany rzadko.
"""

from django import forms
from django.contrib import admin
from django.contrib.admin.widgets import AdminTextInputWidget

from bpp.models import (
    Finansowanie,
    Instytucja_Finansujaca,
    Projekt,
    Projekt_Autor,
)

from ..util.constrainty_inline import (
    ConstraintyInlineFormMixin,
    ConstraintyInlineFormSetMixin,
)
from .core import BaseBppAdminMixin
from .helpers.fieldsets import ADNOTACJE_FIELDSET
from .helpers.mixins import ZapiszZAdnotacjaMixin


class Projekt_AutorForm(ConstraintyInlineFormMixin, forms.ModelForm):
    """Podmiana kierownika w jednym zapisie jest poprawna, choć stary wiersz
    jeszcze siedzi w bazie — liczy ``Projekt_AutorFormSet``."""


class Projekt_AutorFormSet(ConstraintyInlineFormSetMixin, forms.BaseInlineFormSet):
    """Duplikuje bazowy ``UniqueConstraint`` na „jeden kierownik na projekt”.

    Baza i tak nie przepuści dwóch kierowników, ale rzucony przez nią
    ``IntegrityError`` kończy się dla redaktora pięćsetką i utratą całego
    wypełnionego formularza. Tutaj ten sam warunek daje czytelny komunikat
    walidacji. Wiersze spoza formularza sprawdza
    ``ConstraintyInlineFormSetMixin``, a constraint w bazie zostaje jako
    ostatnia linia obrony — dane wchodzą też importem i przez ORM.
    """

    def clean(self):
        super().clean()
        kierownicy = 0
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            if form.cleaned_data.get("rola") == Projekt_Autor.ROLA_KIEROWNIK:
                kierownicy += 1
        if kierownicy > 1:
            raise forms.ValidationError("Projekt może mieć tylko jednego kierownika.")


class Projekt_AutorInline(admin.StackedInline):
    model = Projekt_Autor
    form = Projekt_AutorForm
    formset = Projekt_AutorFormSet
    extra = 1
    autocomplete_fields = ["autor"]


class FinansowanieForm(forms.ModelForm):
    class Meta:
        # Waluta to trzyliterowy kod — bez pola na szerokość całego formularza.
        widgets = {"waluta": AdminTextInputWidget(attrs={"style": "width: 50px"})}


class FinansowanieInline(admin.StackedInline):
    model = Finansowanie
    form = FinansowanieForm
    extra = 1
    autocomplete_fields = ["instytucja"]
    fields = [
        "typ",
        "instytucja",
        "nazwa_programu",
        "numer_umowy",
        "kwota",
        "waluta",
        "grant_doi",
    ]


@admin.register(Projekt)
class ProjektAdmin(ZapiszZAdnotacjaMixin, BaseBppAdminMixin, admin.ModelAdmin):
    list_display = [
        "tytul",
        "akronim",
        "status",
        "data_rozpoczecia",
        "data_zakonczenia",
        "jednostka",
    ]
    list_filter = ["status", "jednostka", "dyscypliny"]
    # ``search_fields`` jest tu wymagane nie tylko dla wygody: bez niego
    # ``autocomplete_fields = ["projekt"]`` w adminie grantu wywala się
    # na admin.E040.
    search_fields = ["tytul", "tytul_en", "akronim", "abstrakt"]
    autocomplete_fields = ["jednostka"]
    filter_horizontal = ["dyscypliny"]
    inlines = [Projekt_AutorInline, FinansowanieInline]

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "tytul",
                    "tytul_en",
                    "akronim",
                    "status",
                    "jednostka",
                    "data_rozpoczecia",
                    "data_zakonczenia",
                    "strona_www",
                )
            },
        ),
        (
            "Opis",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "abstrakt",
                    "abstrakt_en",
                    "dyscypliny",
                    "slowa_kluczowe",
                    "slowa_kluczowe_eng",
                ),
            },
        ),
        ADNOTACJE_FIELDSET,
    )


@admin.register(Instytucja_Finansujaca)
class Instytucja_FinansujacaAdmin(
    ZapiszZAdnotacjaMixin, BaseBppAdminMixin, admin.ModelAdmin
):
    list_display = ["nazwa", "akronim", "kraj", "ror_id", "fundref_id"]
    list_filter = ["kraj"]
    search_fields = ["nazwa", "nazwa_en", "akronim", "ror_id", "fundref_id"]

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "nazwa",
                    "nazwa_en",
                    "akronim",
                    "kraj",
                    "strona_www",
                )
            },
        ),
        (
            "Identyfikatory zewnętrzne 🌐",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "ror_id",
                    "fundref_id",
                ),
            },
        ),
        ADNOTACJE_FIELDSET,
    )
