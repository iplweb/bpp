import logging

from django import forms
from django.utils.translation import gettext_lazy as _

from bpp.sentry_config import zamaz_w_tekscie

logger = logging.getLogger(__name__)

MAKS_PYTANIE = 500
#: W czacie ludzie wklejają całe listy życzeń (np. dziewięć liczb do
#: sprawozdania): 500 znaków ucinało je w połowie.
MAKS_WIADOMOSC = 1500

#: Przykłady nad formularzem: (nagłówek, pytania). Pierwszych pięć
#: widać od razu, resztę po rozwinięciu „więcej”. Każdy został sprawdzony
#: prawdziwym modelem — nowy też sprawdź, bo część pytań kończy się
#: odmową (np. o streszczenie czy PMID). Do modelu nie są wysyłane.
#: Tłumaczenie też trafia do formularza, więc sprawdź je tak samo (grupa
#: „pytania po angielsku” w test_porownanie_modeli.py).
PRZYKLADY = [
    (
        _("Publikacje"),
        [
            _("prace Kowalskiego z 2023 roku"),
            _("wspólne prace Kowalskiego i Nowaka"),
            _("prace o cukrzycy po angielsku"),
            _("artykuły po angielsku za co najmniej 100 punktów"),
            _("prace dodane do bazy w tym miesiącu"),
            _("prace, w których Kowalski jest pierwszym autorem"),
            _("prace wprowadzone do bazy przez Kowalską"),
            _("artykuły z impact factorem powyżej 5"),
            _("książki i rozdziały wydane po 2022 roku"),
            _("prace z Wydziału Prawa za 2024 rok"),
            _("prace mające więcej niż 10 autorów"),
            _("publikacje bez DOI z lat 2021–2022"),
            _("prace bez odpowiednika w PBN z 2024 roku"),
        ],
    ),
    (
        _("Osoby"),
        [
            _("autorzy bez ORCID"),
            _("profesorowie bez ORCID"),
            _("autorzy z Wydziału Prawa"),
            _("autorzy, którzy opublikowali coś w 2024 roku"),
            _("autorzy prac o cukrzycy"),
            _("autorzy prac za 200 punktów z 2024 roku"),
            _("autorzy z więcej niż 20 publikacjami"),
            _("autorzy bez żadnej publikacji"),
            _("autorzy bez odpowiednika w PBN"),
        ],
    ),
    (
        _("Ranking autorów"),
        [
            _("pokaż najlepszych autorów"),
            _("najlepsi autorzy książek"),
            _("najlepsi autorzy Wydziału Prawa w latach 2022–2024"),
            _("najczęściej cytowani autorzy od 2022 roku"),
            _("autorzy z najwyższym impact factorem w 2024 roku"),
        ],
    ),
    (
        _("Ile czego"),
        [
            _("ile prac miał każdy wydział w latach 2021–2024"),
            _("ile punktów zdobyła uczelnia w każdym roku od 2021"),
            _("ile artykułów rocznie w każdym kwartylu Scopusa"),
            _("ile prac po angielsku ma każda jednostka"),
            _("w jakich czasopismach publikuje Kowalski i ile razy"),
            _(
                "prace dodane do bazy w tym miesiącu według osoby, "
                "która utworzyła rekord"
            ),
        ],
    ),
]


class BezDanychOsobowychMixin:
    """Zasłania w pytaniu PESEL, e-maile, numery kont itp. (``[pesel]``).

    Tutaj, a nie przed samym wywołaniem modelu, żeby oryginał nie trafił też do
    rozmowy, dziennika ani zgłoszeń. Gdy filtr nie działa, nic nie wysyłamy."""

    def clean_pytanie(self):
        pytanie = self.cleaned_data["pytanie"]
        if not pytanie:
            return pytanie
        try:
            return zamaz_w_tekscie(pytanie)
        except Exception as exc:  # biblioteka w Ruście rzuca własne wyjątki
            # Bez tracebacku: zmienne lokalne ramek zawierają niezasłonięte pytanie.
            logger.error(
                "Nie usunięto danych osobowych z pytania do AI: %s",
                type(exc).__name__,
            )
            raise forms.ValidationError(
                _(
                    "Nie udało się sprawdzić, czy wiadomość zawiera dane osobowe, "
                    "więc jej nie wysłano. Powiadom administratora BPP."
                )
            ) from exc


class AISearchForm(BezDanychOsobowychMixin, forms.Form):
    pytanie = forms.CharField(
        label=_("Zadaj pytanie po polsku"),
        # Wystarcza na każde sensowne pytanie, a wklejony artykuł odpada
        # przed płatnym wywołaniem modelu.
        min_length=3,
        max_length=MAKS_PYTANIE,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": _("np. publikacje z 2024 roku autora Kowalskiego"),
                "autocomplete": "off",
            }
        ),
    )


#: Przykłady na pustej stronie czatu: (nagłówek, opis, pytanie). Kliknięcie
#: wstawia pytanie do pola, nie wysyła go.
PRZYKLADY_CZATU = [
    (
        _("Znajdź prace osoby"),
        _("Gdy kilka osób ma to samo nazwisko, zapytamy, o którą chodzi."),
        _("znajdź prace Kowalskiego"),
    ),
    (
        _("Szukaj według tematu"),
        _("Potem możesz zawęzić: „tylko z ostatnich 3 lat”."),
        _("prace o cukrzycy po angielsku"),
    ),
    (
        _("Znajdź braki do uzupełnienia"),
        _("Lista prac lub osób, którym czegoś brakuje."),
        _("publikacje z 2024 roku bez DOI"),
    ),
    (
        _("Znajdź osoby"),
        _("Wyniki to nie tylko prace, ale też autorzy."),
        _("autorzy bez ORCID, którzy opublikowali coś w 2024 roku"),
    ),
    (
        _("Zobacz ranking"),
        _("Otworzymy gotowy ranking autorów."),
        _("najczęściej cytowani autorzy od 2022 roku"),
    ),
    (
        _("Policz i porównaj"),
        _("Otworzymy tabelę z podziałem, o który prosisz."),
        _("ile prac miał każdy wydział w latach 2021–2024"),
    ),
]


class CzatForm(BezDanychOsobowychMixin, forms.Form):
    """Wiadomość albo kliknięta osoba z listy (``osoba``)."""

    pytanie = forms.CharField(
        label=_("Twoja wiadomość"),
        required=False,
        max_length=MAKS_WIADOMOSC,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "required": True,
                "placeholder": _("Napisz, czego szukasz…"),
                "autocomplete": "off",
                "aria-describedby": "ai-czat-podpowiedz",
            }
        ),
    )
    osoba = forms.CharField(required=False, max_length=20, widget=forms.HiddenInput)

    def clean(self):
        dane = super().clean()
        if not self.errors and not dane["pytanie"] and not dane["osoba"]:
            raise forms.ValidationError(_("Napisz wiadomość."))
        return dane
