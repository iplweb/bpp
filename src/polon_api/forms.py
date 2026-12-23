from django import forms
from django.core.validators import MaxValueValidator
from django.utils import timezone
from polon2_client import ENVIRONMENTS, PROD, PolonError, PolonLoginError, login

from bpp.models import Uczelnia

from .teksty import tekst_z_polon


class PolaczForm(forms.Form):
    """Logowanie do MCL OPI: login, hasło i kod OTP (gdy konto ma włączone
    logowanie dwuetapowe) → refresh token.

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
        required=False,
        help_text="6 cyfr z aplikacji uwierzytelniającej (ważny ok. 30 s). "
        "Zostaw puste, jeśli nie masz w MCL włączonego logowania "
        "dwuetapowego (w POL-on nie jest ono obowiązkowe).",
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
            if dane["kod_otp"]:
                podpowiedz = "sprawdź login, hasło i aktualny kod OTP"
            else:
                podpowiedz = (
                    "sprawdź login i hasło; jeśli masz w MCL włączone "
                    "logowanie dwuetapowe, podaj też kod OTP"
                )
            raise forms.ValidationError(
                f"MCL OPI odrzucił logowanie ({podpowiedz}): {tekst_z_polon(e.description)}"
            ) from e
        except PolonError as e:
            raise forms.ValidationError(
                f"Nie udało się zalogować do POL-on: {tekst_z_polon(e)}"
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


POMOC_UPROSZCZONE = (
    "Tak POL-on zapisuje m.in. inne osoby prowadzące zajęcia. Kto ma też "
    "zwykłe warunki zatrudnienia, nie jest pomijany."
)


class ImportDyscyplinForm(forms.Form):
    """Import dyscyplin autorów z danych POL-on (jak import POLON z pliku)."""

    rok = forms.IntegerField(
        label="Rok",
        min_value=2017,
        help_text="Dla tego roku powstaną/zmienią się wpisy dyscyplin autorów. "
        "Stan z POL-on na 31 grudnia, a dla roku bieżącego — na dziś. "
        "Przyszłych lat POL-on nie zna, więc nie można ich wybrać.",
    )
    ukryj_niezmatchowanych_autorow = forms.BooleanField(
        label="Ukryj niedopasowanych autorów", required=False, initial=True
    )
    pomin_uproszczone = forms.BooleanField(
        label="Pomiń osoby z uproszczonymi warunkami zatrudnienia",
        required=False,
        initial=True,
        help_text=POMOC_UPROSZCZONE
        + " Pomijana osoba, która ma dyscyplinę w POL-on albo w BPP, trafi "
        "do „Do sprawdzenia”.",
    )

    def __init__(self, *args, pierwszy_rok=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Dla przyszłego roku dzień stanu i tak byłby dzisiejszy — import
        # zapisałby dzisiejsze dane pod przyszły rok.
        biezacy = timezone.localdate().year
        pole = self.fields["rok"]
        pole.max_value = biezacy
        pole.widget.attrs["max"] = biezacy
        pole.validators.append(MaxValueValidator(biezacy))
        # Lata, za które POL-on nie ma oświadczeń — patrz pierwszy_rok_danych.
        self.pierwszy_rok = pierwszy_rok
        if pierwszy_rok is not None:
            pole.min_value = pierwszy_rok
            pole.widget.attrs["min"] = pierwszy_rok
            pole.help_text += (
                f" Pobrane dane POL-on mają oświadczenia od {pierwszy_rok} — "
                f"można wybrać lata {pierwszy_rok}–{biezacy}."
            )

    def clean_rok(self):
        rok = self.cleaned_data["rok"]
        if self.pierwszy_rok is None:
            raise forms.ValidationError(
                "W pobranych danych POL-on nie ma żadnych oświadczeń "
                "o dyscyplinach — najpierw pobierz dane z POL-on."
            )
        if rok < self.pierwszy_rok:
            raise forms.ValidationError(
                f"POL-on nie ma danych za {rok} — oświadczenia są od "
                f"{self.pierwszy_rok}. Import za ten rok nie utworzyłby "
                "wpisów, a usunąłby te, które są w BPP."
            )
        return rok


class ImportNieobecnosciForm(forms.Form):
    """Bez opcji — import obejmuje wszystkie lata z pobranych danych."""


class ImportAutorowForm(forms.Form):
    aktualizuj_tytuly = forms.BooleanField(
        label="Aktualizuj tytuły",
        required=False,
        initial=True,
        help_text="Zastąp tytuł autora w BPP tytułem z POL-on, gdy się różnią "
        "(bez zaznaczenia uzupełniamy tylko brakujące tytuły).",
    )
    pomin_uproszczone = forms.BooleanField(
        label="Pomiń osoby z uproszczonymi warunkami zatrudnienia",
        required=False,
        initial=True,
        help_text=POMOC_UPROSZCZONE,
    )
