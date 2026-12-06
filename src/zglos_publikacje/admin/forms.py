from dal import autocomplete
from django import forms

from bpp.models import Autor, Jednostka
from zglos_publikacje.models import Zgloszenie_Publikacji


class ZwrocEmailForm(forms.ModelForm):
    przyczyna_zwrotu = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4, "cols": 80}),
        max_length=2000,
        help_text="Maksymalnie 2000 znaków",
    )

    class Meta:
        model = Zgloszenie_Publikacji
        fields = [
            "przyczyna_zwrotu",
        ]


class DopasujAutoraForm(forms.Form):
    """Dopasowanie autora spoza BPP ze zgłoszenia do autora w BPP.

    Redaktor wybiera kandydata z podpowiedzi albo wyszukuje (i w razie
    potrzeby zakłada) autora; jednostka — wybrana albo, gdy pusta,
    aktualna jednostka autora, a w ostateczności obca jednostka uczelni.
    Wiersz bez wyboru zostaje autorem spoza BPP.
    """

    wiersz = forms.IntegerField(widget=forms.HiddenInput)
    kandydat = forms.ChoiceField(
        label="Kandydaci w BPP",
        required=False,
        widget=forms.RadioSelect,
    )
    autor = forms.ModelChoiceField(
        label="albo wskaż istniejącego autora",
        queryset=Autor.objects.all(),
        required=False,
        widget=autocomplete.ModelSelect2(url="bpp:autor-autocomplete"),
    )
    jednostka = forms.ModelChoiceField(
        label="Jednostka",
        queryset=Jednostka.objects.all(),
        required=False,
        widget=autocomplete.ModelSelect2(url="bpp:jednostka-autocomplete"),
        help_text="Puste — aktualna jednostka autora (albo obca jednostka "
        "uczelni, gdy autor jej nie ma).",
    )

    def __init__(self, *args, kandydaci=(), uczelnia=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.uczelnia = uczelnia
        self.fields["kandydat"].choices = [("", "— nie wybieraj —")] + [
            (str(autor.pk), f"{autor} ({opis})") for autor, opis in kandydaci
        ]

    def clean(self):
        cleaned = super().clean()
        autor = cleaned.get("autor")
        if autor is None and cleaned.get("kandydat"):
            autor = Autor.objects.filter(pk=cleaned["kandydat"]).first()
        cleaned["wybrany_autor"] = autor
        if autor is None:
            return cleaned
        jednostka = cleaned.get("jednostka") or autor.aktualna_jednostka
        if jednostka is None and self.uczelnia is not None:
            jednostka = self.uczelnia.obca_jednostka
        if jednostka is None:
            self.add_error(
                "jednostka",
                f"Autor {autor} nie ma aktualnej jednostki, a uczelnia nie ma "
                "obcej jednostki — wybierz jednostkę.",
            )
        cleaned["wybrana_jednostka"] = jednostka
        return cleaned
