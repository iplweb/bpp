from django import forms
from polon2_client import ENVIRONMENTS, PROD, PolonError, PolonLoginError, login

from bpp.models import Uczelnia


class PolaczForm(forms.Form):
    """Logowanie do MCL OPI: login, hasło i kod OTP → refresh token.

    Hasło i kod OTP są używane wyłącznie do jednego zapytania o token
    i nigdzie nie są zapisywane.
    """

    uczelnia = forms.ModelChoiceField(queryset=Uczelnia.objects.all())
    srodowisko = forms.ChoiceField(
        label="Środowisko",
        choices=[(k, f"{k} — {e.api_url}") for k, e in ENVIRONMENTS.items()],
        initial=PROD,
        help_text="Role klienta są nadane na produkcji; demo służy do prób.",
    )
    login = forms.CharField(label="Login w MCL OPI (POL-on)", max_length=255)
    haslo = forms.CharField(
        label="Hasło", widget=forms.PasswordInput(render_value=False), strip=False
    )
    kod_otp = forms.RegexField(
        label="Kod OTP",
        regex=r"^\d{6}$",
        max_length=6,
        help_text="6 cyfr z aplikacji uwierzytelniającej (ważny ok. 30 s).",
        error_messages={"invalid": "Kod OTP to 6 cyfr."},
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.token = None
        if Uczelnia.objects.count() == 1:
            self.fields["uczelnia"].initial = Uczelnia.objects.get()
            self.fields["uczelnia"].widget = forms.HiddenInput()

    def clean(self):
        dane = super().clean()
        if self.errors:
            return dane
        try:
            self.token = login(
                dane["login"],
                dane["haslo"],
                dane["kod_otp"],
                dane["srodowisko"],
            )
        except PolonLoginError as e:
            raise forms.ValidationError(
                "MCL OPI odrzucił logowanie (sprawdź login, hasło i aktualny "
                f"kod OTP): {e.description}"
            ) from e
        except PolonError as e:
            raise forms.ValidationError(
                f"Nie udało się zalogować do POL-on: {e}"
            ) from e
        return dane


class WybierzInstytucjeForm(forms.Form):
    instytucja = forms.ChoiceField(label="Instytucja w POL-on")

    def __init__(self, *args, instytucje, **kwargs):
        super().__init__(*args, **kwargs)
        self.instytucje = {i.id: i.name for i in instytucje}
        self.fields["instytucja"].choices = [
            (i.id, f"{i.name} ({i.id})") for i in instytucje
        ]


class ImportDyscyplinForm(forms.Form):
    """Import dyscyplin autorów z danych POL-on (jak import POLON z pliku)."""

    rok = forms.IntegerField(
        label="Rok",
        min_value=2017,
        max_value=2100,
        help_text="Dla tego roku powstaną/zmienią się wpisy dyscyplin autorów. "
        "Stan z POL-on na 31 grudnia, a dla roku bieżącego — na dziś.",
    )
    ukryj_niezmatchowanych_autorow = forms.BooleanField(
        label="Ukryj niedopasowanych autorów", required=False, initial=True
    )


class ImportAutorowForm(forms.Form):
    aktualizuj_tytuly = forms.BooleanField(
        label="Aktualizuj tytuły",
        required=False,
        help_text="Zastąp tytuł autora w BPP tytułem z POL-on, gdy się różnią "
        "(bez zaznaczenia uzupełniamy tylko brakujące tytuły).",
    )
