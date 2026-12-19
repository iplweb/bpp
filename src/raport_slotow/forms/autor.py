from crispy_forms.helper import FormHelper
from crispy_forms_foundation.layout import (
    ButtonHolder,
    Column,
    Fieldset,
    Layout,
    Row,
    Submit,
)
from dal import autocomplete
from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy

from bpp.models import Autor, Uczelnia
from bpp.util import formdefaults_html_after, formdefaults_html_before, year_last_month
from bpp.util.autor_spoza_uczelni import sprawdz_autora_raportu

from .. import const
from . import OUTPUT_FORMATS_WITH_PDF


class AutorRaportSlotowForm(forms.Form):
    obiekt = forms.ModelChoiceField(
        label=gettext_lazy("Autor"),
        queryset=Autor.objects.all(),
        widget=autocomplete.ModelSelect2(url="bpp:public-autor-autocomplete"),
    )

    od_roku = forms.IntegerField(
        label=gettext_lazy("Od roku"), initial=year_last_month, min_value=2016
    )
    do_roku = forms.IntegerField(
        label=gettext_lazy("Do roku"), initial=Uczelnia.objects.do_roku_default
    )

    minimalny_pk = forms.IntegerField(
        label=gettext_lazy("Minimalna wartość PK pracy"), initial=0
    )

    dzialanie = forms.ChoiceField(
        label=gettext_lazy("Wygeneruj"),
        choices=(
            (
                const.DZIALANIE_WSZYSTKO,
                gettext_lazy("prace autora z punktacją dla dyscyplin za dany okres"),
            ),
            (
                const.DZIALANIE_SLOT,
                gettext_lazy("zbierz najlepsze prace do zadanej wielkości slotu"),
            ),
        ),
        initial="wszystko",
        widget=forms.RadioSelect,
    )

    slot = forms.DecimalField(
        label=gettext_lazy("Zadana wielkość slotu"),
        required=False,
        max_digits=8,
        decimal_places=4,
    )

    _export = forms.ChoiceField(
        label=gettext_lazy("Format wyjściowy"),
        choices=OUTPUT_FORMATS_WITH_PDF,
        required=True,
    )

    def clean_obiekt(self):
        # FD#640: sum slotów autora spoza uczelni nie liczymy.
        return sprawdz_autora_raportu(self.cleaned_data["obiekt"], self.uczelnia)

    def clean(self):
        if "od_roku" in self.cleaned_data and "do_roku" in self.cleaned_data:
            if self.cleaned_data["od_roku"] > self.cleaned_data["do_roku"]:
                raise ValidationError(
                    {
                        "od_roku": ValidationError(
                            gettext_lazy(
                                'Pole musi być większe lub równe jak pole "Do roku".'
                            ),
                            code="od_do_zle",
                        )
                    }
                )

        if (
            self.cleaned_data["dzialanie"] == const.DZIALANIE_WSZYSTKO
            and "slot" in self.cleaned_data
            and self.cleaned_data["slot"] is not None
        ):
            raise ValidationError(
                {
                    "slot": ValidationError(
                        gettext_lazy(
                            "Gdy chcesz wygenerować wszystkie prace tego autora, "
                            "pozostaw pole 'Slot' puste. "
                        ),
                        code="nie_podawaj_gdy_wszystko",
                    )
                }
            )

        if self.cleaned_data["dzialanie"] == const.DZIALANIE_SLOT and (
            "slot" not in self.cleaned_data
            or ("slot" in self.cleaned_data and self.cleaned_data["slot"] is None)
            or (
                "slot" in self.cleaned_data
                and self.cleaned_data["slot"] is not None
                and self.cleaned_data["slot"] <= 0
            )
        ):
            raise ValidationError(
                {
                    "slot": ValidationError(
                        gettext_lazy(
                            "Podaj wartość slota do którego chcesz zbierać prace. "
                            "Wartość musi być większa od zera. "
                        ),
                        code="podawaj_gdy_slot",
                    )
                }
            )

    def __init__(self, *args, uczelnia=None, **kwargs):
        # ``uczelnia`` — uczelnia oglądającego (z requestu); bez niej (np.
        # introspekcja formdefaults) nikt nie jest „spoza uczelni”.
        self.uczelnia = uczelnia
        super().__init__(*args, **kwargs)

        self.helper = FormHelper()
        self.helper.form_class = "custom"
        # Format inny niż „html” (pole ``_export``) pobiera skrypt
        # blokada-wysylania.js — strona zostaje także po błędzie.
        self.helper.attrs = {"data-pobieranie": "_export"}
        self.helper.form_action = "."
        self.helper.layout = Layout(
            Fieldset(
                gettext_lazy("Wybierz parametry"),
                formdefaults_html_before(self),
                Row(Column("obiekt", css_class="large-12 small-12")),
                Row(Column("dzialanie", css_class="large-12 small-12")),
                Row(Column("slot", css_class="large-12 small-12")),
                Row(
                    Column("od_roku", css_class="large-6 small-6"),
                    Column("do_roku", css_class="large-6 small-6"),
                ),
                Row(Column("minimalny_pk")),
                Row(Column("_export")),
                formdefaults_html_after(self),
            ),
            ButtonHolder(
                Submit(
                    "submit",
                    gettext_lazy("Pobierz raport"),
                    css_id="id_submit",
                    css_class="submit button",
                ),
            ),
        )
