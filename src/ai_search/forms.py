from django import forms
from django.utils.translation import gettext_lazy as _

from bpp.views.zapytanie import MODEL_AUTOR, MODEL_CHOICES, MODEL_REKORD

MAKS_PYTANIE = 500

#: Przykłady nad formularzem: (nagłówek, model danych, pytania). Każdy został
#: sprawdzony prawdziwym modelem — nowy też sprawdź, bo część pytań kończy się
#: odmową (np. o streszczenie czy PMID). Do modelu nie są wysyłane. Zostają po
#: polsku także w angielskim interfejsie — tak się tu pyta.
PRZYKLADY = [
    (
        _("Publikacje („Rekord”)"),
        MODEL_REKORD,
        [
            "prace Kowalskiego z 2023 roku",
            "wspólne prace Kowalskiego i Nowaka",
            "prace, w których Kowalski jest pierwszym autorem",
            "artykuły po angielsku za co najmniej 100 punktów",
            "artykuły z impact factorem powyżej 5",
            "książki i rozdziały wydane po 2022 roku",
            "prace z Wydziału Prawa za 2024 rok",
            "prace o cukrzycy po angielsku",
            "prace mające więcej niż 10 autorów",
            "publikacje bez DOI z lat 2021–2022",
            "prace bez odpowiednika w PBN z 2024 roku",
            "prace dodane do bazy w tym miesiącu",
        ],
    ),
    (
        _("Osoby („Autor”)"),
        MODEL_AUTOR,
        [
            "autorzy bez ORCID",
            "profesorowie bez ORCID",
            "autorzy z Wydziału Prawa",
            "autorzy, którzy opublikowali coś w 2024 roku",
            "autorzy prac o cukrzycy",
            "autorzy prac za 200 punktów z 2024 roku",
            "autorzy z więcej niż 20 publikacjami",
            "autorzy bez żadnej publikacji",
            "autorzy bez odpowiednika w PBN",
        ],
    ),
    (
        _("Ranking autorów (przy obu ustawieniach)"),
        MODEL_AUTOR,
        [
            "pokaż najlepszych autorów",
            "kto ma najwięcej punktów w tym roku",
            "najlepsi autorzy Wydziału Prawa w latach 2022–2024",
            "najczęściej cytowani autorzy od 2022 roku",
            "autorzy z najwyższym impact factorem w 2024 roku",
        ],
    ),
    (
        _("Ile czego (przy obu ustawieniach)"),
        MODEL_REKORD,
        [
            "ile prac miał każdy wydział w latach 2021–2024",
            "ile punktów zdobyła uczelnia w każdym roku od 2021",
            "ile artykułów rocznie w każdym kwartylu Scopusa",
            "ile prac po angielsku ma każda jednostka",
            "w jakich czasopismach publikuje Kowalski i ile razy",
            "najlepsi autorzy książek",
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
                "placeholder": "np. publikacje z 2024 roku autora Kowalskiego",
                "autocomplete": "off",
            }
        ),
    )
