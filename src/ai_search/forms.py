from django import forms
from django.utils.translation import gettext_lazy as _

from bpp.views.zapytanie import MODEL_AUTOR, MODEL_CHOICES, MODEL_REKORD

MAKS_PYTANIE = 500

#: Przykłady nad formularzem: (nagłówek, model danych, pytania). Pytania
#: zostają po polsku także w angielskim interfejsie — tak się tu pyta.
PRZYKLADY = [
    (
        _("Publikacje („Rekord”)"),
        MODEL_REKORD,
        [
            "prace Kowalskiego z 2023 roku",
            "artykuły po angielsku za co najmniej 100 punktów",
            "publikacje bez DOI z lat 2021–2022",
        ],
    ),
    (
        _("Osoby („Autor”)"),
        MODEL_AUTOR,
        ["autorzy bez ORCID", "autorzy, którzy opublikowali coś w 2024 roku"],
    ),
    (
        _("Ranking autorów (przy obu ustawieniach)"),
        MODEL_AUTOR,
        ["pokaż najlepszych autorów", "najczęściej cytowani autorzy od 2022 roku"],
    ),
]


class AISearchForm(forms.Form):
    model = forms.ChoiceField(
        choices=MODEL_CHOICES,
        widget=forms.RadioSelect,
        initial=MODEL_REKORD,
        label=_("Model do przeszukania"),
    )
    pytanie = forms.CharField(
        label=_("Zadaj pytanie po polsku"),
        # Wystarcza na każde sensowne pytanie, a wklejony artykuł odpada
        # przed płatnym wywołaniem modelu.
        min_length=3,
        max_length=MAKS_PYTANIE,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "np. publikacje z 2024 roku autora Kowalskiego",
                "autocomplete": "off",
            }
        ),
    )
