from django import forms
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from bpp.models import Zrodlo


class PrzeMapowanieZrodlaForm(forms.Form):
    """Formularz do przemapowania źródła."""

    TYP_ZRODLO = "zrodlo"
    TYP_JOURNAL = "journal"

    TYP_CHOICES = [
        (TYP_ZRODLO, gettext_lazy("Źródło z BPP")),
        (TYP_JOURNAL, gettext_lazy("Nowe źródło z PBN")),
    ]

    typ_wyboru = forms.ChoiceField(
        choices=TYP_CHOICES,
        widget=forms.HiddenInput(),
        required=False,
        initial=TYP_ZRODLO,
    )

    zrodlo_docelowe = forms.ModelChoiceField(
        queryset=Zrodlo.objects.none(),  # Będzie ustawione w __init__
        label=gettext_lazy("Źródło docelowe (z BPP)"),
        help_text=gettext_lazy("Wybierz źródło które już istnieje w BPP"),
        required=False,
        widget=forms.RadioSelect,
        empty_label=None,
    )

    journal_docelowy = forms.CharField(
        widget=forms.HiddenInput(),
        required=False,
        help_text=gettext_lazy(
            "ID journala z PBN który zostanie utworzony jako nowe źródło"
        ),
    )

    def __init__(
        self,
        *args,
        zrodlo_skasowane=None,
        sugerowane_zrodla=None,
        sugerowane_journale=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)

        if sugerowane_zrodla is not None:
            # Ustaw queryset na sugerowane źródła
            self.fields["zrodlo_docelowe"].queryset = sugerowane_zrodla
        elif zrodlo_skasowane is not None:
            # Fallback: wszystkie źródła oprócz skasowanego
            self.fields["zrodlo_docelowe"].queryset = Zrodlo.objects.exclude(
                pk=zrodlo_skasowane.pk
            )
        else:
            # Domyślnie: wszystkie źródła
            self.fields["zrodlo_docelowe"].queryset = Zrodlo.objects.all()

        self.zrodlo_skasowane = zrodlo_skasowane
        self.sugerowane_journale = sugerowane_journale or []

    def clean(self):
        cleaned_data = super().clean()
        typ_wyboru = cleaned_data.get("typ_wyboru")
        zrodlo_docelowe = cleaned_data.get("zrodlo_docelowe")
        journal_docelowy = cleaned_data.get("journal_docelowy")

        if typ_wyboru == self.TYP_ZRODLO:
            if not zrodlo_docelowe:
                raise forms.ValidationError(_("Wybierz źródło docelowe z BPP"))
        elif typ_wyboru == self.TYP_JOURNAL:
            if not journal_docelowy:
                raise forms.ValidationError(_("Wybierz źródło docelowe z PBN"))
            # Tylko podpowiedziane czasopisma: aktywne w PBN i jeszcze bez
            # źródła w BPP. Zatrzymuje też powtórzone „Potwierdź”.
            dozwolone = {str(krotka[0].pk) for krotka in self.sugerowane_journale}
            if journal_docelowy not in dozwolone:
                raise forms.ValidationError(
                    _(
                        "Wybranego czasopisma z PBN nie ma wśród podpowiedzi — mogło "
                        "już zostać dodane do BPP. Wybierz źródło jeszcze raz."
                    )
                )
        else:
            raise forms.ValidationError(_("Nieprawidłowy typ wyboru"))

        return cleaned_data
