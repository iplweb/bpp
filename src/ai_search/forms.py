from django import forms
from django.utils.translation import gettext_lazy as _

from bpp.views.zapytanie import MODEL_CHOICES, MODEL_REKORD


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
        max_length=500,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "np. publikacje z 2024 roku autora Kowalskiego",
                "autocomplete": "off",
            }
        ),
    )
