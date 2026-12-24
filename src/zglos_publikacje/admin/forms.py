import copy

from dal import autocomplete
from django import forms
from django.core.exceptions import ValidationError

from bpp.models import Autor, Autor_Dyscyplina, Dyscyplina_Naukowa, Jednostka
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

    Dyscyplina: autor uczelni z jedną dyscypliną na rok zgłoszenia dostaje
    ją automatycznie; przy dwóch (dyscyplina i subdyscyplina) redaktor
    wybiera jedną. Wiersz sprawdza walidacja modelu wiersza zgłoszenia —
    jej błędy wracają jako błędy formularza, nie jako błąd serwera.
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
    dyscyplina_naukowa = forms.ModelChoiceField(
        label="Dyscyplina",
        queryset=Dyscyplina_Naukowa.objects.none(),
        required=False,
        empty_label="— automatycznie —",
        help_text="Puste — jedyna dyscyplina autora w roku zgłoszenia (albo "
        "bez dyscypliny, gdy autor jej nie ma). Gdy autor ma w tym roku dwie "
        "dyscypliny, wybierz jedną. Autorom spoza uczelni nie podaje się "
        "dyscypliny.",
    )

    def __init__(
        self, *args, kandydaci=(), uczelnia=None, wiersze=None, rok=None, **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.uczelnia = uczelnia
        self.wiersze = wiersze or {}
        # Dyscypliny przypisane komukolwiek na rok zgłoszenia; po wskazaniu
        # autora z dwiema dyscyplinami lista zawęża się do nich (``clean``).
        self.fields["dyscyplina_naukowa"].queryset = self._dyscypliny_na_rok(
            Autor_Dyscyplina.objects.filter(rok=rok)
        )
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
        if jednostka is not None and not self.errors:
            self._clean_dyscyplina(cleaned, autor, jednostka)
        return cleaned

    @staticmethod
    def _dyscypliny_na_rok(przypisania):
        return Dyscyplina_Naukowa.objects.filter(
            pk__in=[
                pk
                for para in przypisania.values_list(
                    "dyscyplina_naukowa_id", "subdyscyplina_naukowa_id"
                )
                for pk in para
                if pk is not None
            ]
        )

    def _clean_dyscyplina(self, cleaned, autor, jednostka):
        zpa = self.wiersze.get(cleaned.get("wiersz"))
        if zpa is None:
            # Wiersz spoza tej strony — widok go pominie.
            cleaned["wybrana_dyscyplina"] = None
            return

        # Kopia wiersza z dopasowaniem — walidacja modelu bez zapisu.
        wiersz = copy.copy(zpa)
        wiersz.autor = autor
        wiersz.jednostka = jednostka
        wiersz.afiliuje = jednostka.przyjmuje_afiliacje()
        if self.uczelnia is not None:
            wiersz._uczelnia = self.uczelnia

        dyscyplina = cleaned.get("dyscyplina_naukowa")
        if dyscyplina is None and wiersz.autor_jest_autorem_uczelni():
            dyscypliny = list(
                self._dyscypliny_na_rok(
                    Autor_Dyscyplina.objects.filter(autor=autor, rok=wiersz.rok)
                )
            )
            if len(dyscypliny) == 1:
                dyscyplina = dyscypliny[0]
            elif len(dyscypliny) > 1:
                pole = self.fields["dyscyplina_naukowa"]
                pole.queryset = Dyscyplina_Naukowa.objects.filter(
                    pk__in=[d.pk for d in dyscypliny]
                )
                self.add_error(
                    "dyscyplina_naukowa",
                    f"Autor {autor} ma na rok {wiersz.rok} dwie dyscypliny "
                    f"({', '.join(str(d) for d in dyscypliny)}) — wybierz "
                    "jedną.",
                )
                return
        wiersz.dyscyplina_naukowa = dyscyplina

        try:
            wiersz.clean()
        except ValidationError as e:
            bledy = e.message_dict if hasattr(e, "error_dict") else {None: e.messages}
            for pole, komunikaty in bledy.items():
                for komunikat in komunikaty:
                    self.add_error(pole if pole in self.fields else None, komunikat)
            return
        cleaned["wybrana_dyscyplina"] = dyscyplina
