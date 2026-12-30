"""Ustawienia wyszukiwania AI na stronie uczelni w adminie."""

from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import admin
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from ai_search import fx, ustawienia
from ai_search.backends import active_model
from ai_search.config import is_configured
from ai_search.models import UstawieniaAI
from ai_search.pricing import ile_pytan, is_local_url

#: Pola używane tylko przy zestawie „inny”.
POLA_INNEGO = [
    "rodzaj_api",
    "model",
    "adres_api",
    "cena_wejscia_usd",
    "cena_wyjscia_usd",
]


def _zaokraglij(liczba):
    """Do dwóch cyfr znaczących — to szacunek, nie obietnica."""
    rzad = 10 ** max(len(str(liczba)) - 2, 0)
    return f"{liczba // rzad * rzad:,}".replace(",", "\u00a0")


def _opis_limitu(limit, domyslny, kurs, wybrany):
    """Podpowiedź przy limicie: wartość domyślna i na ile pytań to starczy.

    Szacunek jest dla każdego modelu, ale widać tylko ten wybrany na liście —
    przełącza je ``admin-szacunek-pytan.js``."""
    kwota = domyslny if limit is None else limit
    szacunki = format_html_join(
        "",
        '<span data-ai-szacunek="{}"{}><br>{}: {} zł wystarcza na około {}–{} '
        "pytań (mniej, gdy ktoś pyta raz na jakiś czas; więcej, gdy jedno po "
        "drugim).</span>",
        (
            (
                model.value,
                "" if model.value == wybrany else mark_safe(" hidden"),
                _nazwa(model),
                f"{kwota.normalize():f}",
                *(_zaokraglij(n) for n in ile_pytan(model.value, kwota, kurs)),
            )
            for model in UstawieniaAI.ZESTAWY
        ),
    )
    return format_html(
        "Puste = {} zł (limit serwera).{}", f"{domyslny.normalize():f}", szacunki
    )


def _nazwa(zestaw):
    return str(zestaw.label).split(" — ")[0]


def _opis_trybu():
    """Co znaczy każda pozycja listy „Wyszukiwanie AI”."""
    with ustawienia.dla_uczelni(None):
        stan = (
            f"teraz model {active_model()}"
            if is_configured()
            else "teraz serwer nie ma skonfigurowanego AI, więc wyszukiwanie nie działa"
        )
    return format_html(
        "• <b>według konfiguracji serwera</b> — wspólny klucz i model ustawione "
        "przez administratora serwera ({}); pola „Model AI” i „Klucz API” są "
        "pomijane, a limit serwera jest wspólny dla wszystkich uczelni<br><br>"
        "• <b>własny klucz uczelni</b> — model wybrany niżej, na klucz i koszt "
        "tej uczelni<br><br>"
        "• <b>wyłączone</b> — nikt w tej uczelni nie korzysta z AI, a obie pozycje "
        "znikają z menu „szukaj”. Żeby wyłączyć tylko jedną, odznacz ją niżej",
        stan,
    )


class UstawieniaAIForm(forms.ModelForm):
    class Meta:
        model = UstawieniaAI
        fields = [
            "tryb",
            "wyszukiwanie",
            "czat",
            "zestaw",
            "klucz_api",
            "limit_dzienny_pln",
            "limit_miesieczny_pln",
            "limit_osoby_pln",
            *POLA_INNEGO,
        ]
        widgets = {
            "klucz_api": forms.PasswordInput(
                render_value=False, attrs={"autocomplete": "new-password"}
            ),
            "zestaw": forms.Select(attrs={"data-ai-model": ""}),
        }

    class Media:
        js = ("ai_search/js/admin-szacunek-pytan.js",)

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

        self.fields["tryb"].help_text = _opis_trybu()
        kurs = fx.ostatni_kurs()
        wybrany = str(self["zestaw"].value())
        for nazwa, domyslny in (
            ("limit_dzienny_pln", settings.BPP_AI_DAILY_BUDGET_PLN),
            ("limit_miesieczny_pln", settings.BPP_AI_MONTHLY_BUDGET_PLN),
            ("limit_osoby_pln", settings.BPP_AI_USER_DAILY_BUDGET_PLN),
        ):
            self.fields[nazwa].help_text = _opis_limitu(
                getattr(self.instance, nazwa), Decimal(str(domyslny)), kurs, wybrany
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

    def get_fieldsets(self, request, obj=None):
        """„Inny model” zwinięty, chyba że jest używany albo formularz wrócił
        z błędem (POST) — błąd nie może się schować."""
        podstawowe, (nazwa, opcje) = super().get_fieldsets(request, obj)
        uzywany = UstawieniaAI.objects.filter(
            uczelnia=obj, zestaw=UstawieniaAI.Zestaw.INNY
        ).exists()
        otwarty = request.method == "POST" or uzywany
        # Bez ostatniej klasy admin-otworz-wypelnione.js otwierałby sekcję zawsze
        # („Rodzaj API” ma wartość domyślną).
        klasy = (
            "grp-collapse",
            "grp-open" if otwarty else "grp-closed",
            "grp-never-open-automatically",
        )
        return [podstawowe, (nazwa, {**opcje, "classes": klasy})]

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
