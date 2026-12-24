"""Ustawienia wyszukiwania AI na stronie uczelni w adminie."""

from django import forms
from django.conf import settings
from django.contrib import admin

from ai_search.models import UstawieniaAI
from ai_search.pricing import is_local_url

#: Pola używane tylko przy zestawie „inny”.
POLA_INNEGO = [
    "rodzaj_api",
    "model",
    "adres_api",
    "cena_wejscia_usd",
    "cena_wyjscia_usd",
]


class UstawieniaAIForm(forms.ModelForm):
    class Meta:
        model = UstawieniaAI
        fields = [
            "tryb",
            "zestaw",
            "klucz_api",
            "limit_dzienny_pln",
            "limit_miesieczny_pln",
            *POLA_INNEGO,
        ]
        widgets = {
            "klucz_api": forms.PasswordInput(
                render_value=False, attrs={"autocomplete": "new-password"}
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Zapamiętane przed walidacją: ta nadpisuje `self.instance`.
        self._zapisany_klucz = self.instance.klucz_api if self.instance.pk else ""
        self._zapisany_odbiorca = self._odbiorca(self.instance)
        pole = self.fields["klucz_api"]
        # Puste pole = „bez zmian”.
        pole.has_changed = lambda initial, data: bool(data)
        pole.help_text = "Klucz API wybranego modelu. Zapisywany zaszyfrowany."
        if self._zapisany_klucz:
            pole.help_text = (
                "Klucz jest zapisany i nie jest wyświetlany. Pozostaw puste, "
                "aby go nie zmieniać. Zmiana dostawcy wymaga nowego klucza."
            )

    @staticmethod
    def _odbiorca(ustawienia_ai):
        """Do kogo trafia klucz: dostawca i adres."""
        polaczenie = ustawienia_ai.polaczenie()
        return polaczenie["backend"], polaczenie["base_url"]

    def clean(self):
        dane = super().clean()
        if self.errors:
            return dane
        nowe = UstawieniaAI(**{**dane, "klucz_api": ""})
        # Zapisanego klucza nie wolno wysłać innemu dostawcy ani pod inny adres.
        if not dane.get("klucz_api") and self._odbiorca(nowe) == (
            self._zapisany_odbiorca
        ):
            dane["klucz_api"] = self._zapisany_klucz
        if dane["tryb"] == UstawieniaAI.Tryb.WLASNY:
            self._sprawdz_wlasne(dane)
        return dane

    def _sprawdz_wlasne(self, dane):
        inny = dane["zestaw"] == UstawieniaAI.Zestaw.INNY
        openai = inny and dane["rodzaj_api"] == UstawieniaAI.RodzajApi.OPENAI
        if not dane["klucz_api"] and not openai:  # własny serwer bywa bez klucza
            self.add_error("klucz_api", "Podaj klucz API wybranego dostawcy.")
        if not inny:
            return
        # Najpierw odczyt: add_error usuwa pole z cleaned_data.
        model, adres = dane["model"], dane["adres_api"]
        ceny = [dane["cena_wejscia_usd"], dane["cena_wyjscia_usd"]]
        if not model:
            self.add_error("model", "Podaj nazwę modelu.")
        if openai and not adres:
            self.add_error("adres_api", "Podaj adres serwera.")
        znana = model in settings.BPP_AI_PRICING or (openai and is_local_url(adres))
        if ceny.count(None) == 1 or (ceny.count(None) == 2 and not znana):
            self.add_error(
                "cena_wejscia_usd",
                "BPP nie zna ceny tego modelu — podaj obie ceny (0 = darmowy).",
            )


class UstawieniaAIInline(admin.StackedInline):
    model = UstawieniaAI
    form = UstawieniaAIForm
    fieldsets = (
        (
            None,
            {
                "fields": [
                    p for p in UstawieniaAIForm.Meta.fields if p not in POLA_INNEGO
                ]
            },
        ),
        (
            "Inny model",
            {
                "description": "Używane tylko wtedy, gdy wyżej wybrano „inny”.",
                "fields": POLA_INNEGO,
            },
        ),
    )
    inline_classes = ("grp-collapse grp-open",)
    can_delete = False
    verbose_name = "Wyszukiwanie AI"
    verbose_name_plural = "Wyszukiwanie AI"

    # Klucz i koszty: tylko superużytkownik, jak pozostałe integracje.
    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_change_permission = has_view_permission

    def has_add_permission(self, request, obj=None):
        return request.user.is_superuser
