from django import forms
from django.utils.translation import gettext_lazy as _

from bpp.views.zapytanie import MODEL_AUTOR, MODEL_CHOICES, MODEL_REKORD

MAKS_PYTANIE = 500

#: Przykłady nad formularzem: (nagłówek, model danych, pytania). Pierwszych
#: pięć widać od razu, resztę po rozwinięciu „więcej”. Każdy został
#: sprawdzony prawdziwym modelem — nowy też sprawdź, bo część pytań kończy się
#: odmową (np. o streszczenie czy PMID). Do modelu nie są wysyłane.
#: Tłumaczenie też trafia do formularza, więc sprawdź je tak samo (grupa
#: „pytania po angielsku” w test_porownanie_modeli.py).
PRZYKLADY = [
    (
        _("Publikacje („Rekord”)"),
        MODEL_REKORD,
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
        _("Osoby („Autor”)"),
        MODEL_AUTOR,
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
        MODEL_AUTOR,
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
        MODEL_REKORD,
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
        max_length=MAKS_PYTANIE,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": _("np. publikacje z 2024 roku autora Kowalskiego"),
                "autocomplete": "off",
            }
        ),
    )
