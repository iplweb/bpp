"""Pomiar jakości tłumaczenia pytań po polsku na DjangoQL prawdziwym modelem.

Pytania zadajemy modelowi, a otrzymane zapytanie WYKONUJEMY na kilku zmyślonych
publikacjach i porównujemy znalezione rekordy z zapytaniem wzorcowym — liczy
się więc wynik, a nie to, jak model zapisał zapytanie.

Wywołania są płatne, dlatego pomiar rusza tylko na wyraźne życzenie
(``BPP_AI_ACCURACY=1``), a model wybierają te same zmienne, co w aplikacji::

    BPP_AI_ACCURACY=1 BPP_AI_API_KEY=... \\
        uv run pytest src/ai_search/tests/test_accuracy.py -s

Inny dostawca: ``BPP_AI_BACKEND``, ``BPP_AI_MODEL``, ``BPP_AI_BASE_URL``.
Opis i koszt: ``docs/deweloper/ai-search.md``.
"""

import os

import pytest
from django.utils import timezone
from djangoql.queryset import apply_search
from model_bakery import baker

from ai_search import backends, pricing, translator
from bpp.djangoql_schema import BppQLSchemaOgraniczony
from bpp.models import Autor, Charakter_Formalny, Jezyk, Typ_KBN, Wydawnictwo_Ciagle
from bpp.tests.util import any_ciagle
from bpp.views.zapytanie import MODELS

# (model danych, pytanie, zapytanie wzorcowe; None = ma odmówić)
CASES = [
    ("rekord", "publikacje z 2024 roku", "rok = 2024"),
    ("rekord", "prace z lat 2021-2023", "rok >= 2021 and rok <= 2023"),
    ("rekord", "prace Kowalskiego", 'autorzy.autor.nazwisko = "Kowalski"'),
    (
        "rekord",
        "co napisała Anna Nowak po 2022 roku?",
        'autorzy.autor.nazwisko = "Nowak" and autorzy.autor.imiona = "Anna" '
        "and rok > 2022",
    ),
    ("rekord", "prace o nowotworach", 'tytul_oryginalny ~ "nowotw"'),
    ("rekord", "artykuły w języku angielskim", 'jezyk.skrot = "ang."'),
    ("rekord", "prace bez DOI", 'doi = None or doi = ""'),
    ("rekord", "publikacje za co najmniej 100 punktów", "punkty_kbn >= 100"),
    (
        "rekord",
        "prace z impact factorem powyżej 5 opublikowane w 2024",
        "impact_factor > 5 and rok = 2024",
    ),
    (
        "rekord",
        "artykuły z czasopisma Przegląd Zmyślony",
        'zrodlo.nazwa = "Przegląd Zmyślony"',
    ),
    ("rekord", "prace typu PO", 'typ_kbn.skrot = "PO"'),
    (
        "rekord",
        "prace Kowalskiego lub Nowak bez punktów",
        '(autorzy.autor.nazwisko = "Kowalski" or autorzy.autor.nazwisko = "Nowak") '
        "and punkty_kbn = 0",
    ),
    ("rekord", "najciekawsze prace na uczelni", None),
    ("autor", "autorzy o nazwisku na Kow", 'nazwisko startswith "Kow"'),
    ("autor", "autorzy z ORCID", "orcid != None"),
    ("autor", "Anny, które nie mają ORCID", 'imiona = "Anna" and orcid = None'),
]


@pytest.fixture
def publikacje(standard_data, jednostka, denorms):
    """Kilka zmyślonych prac dobranych tak, by każde pytanie coś odsiewało."""
    # Jak w prawdziwym BPP — modele chętnie filtrują po charakterze ogólnym.
    ogolne = {str(v): k for k, v in Charakter_Formalny.charakter_ogolny.field.choices}
    Charakter_Formalny.objects.filter(skrot="AC").update(
        charakter_ogolny=ogolne["Artykuł"]
    )
    kowalski = baker.make(
        Autor, imiona="Jan", nazwisko="Kowalski", orcid="0000-0000-0000-0001"
    )
    nowak = baker.make(Autor, imiona="Anna", nazwisko="Nowak", orcid=None)
    kowalczyk = baker.make(
        Autor, imiona="Anna", nazwisko="Kowalczyk", orcid="0000-0000-0000-0002"
    )
    zmyslony = baker.make("bpp.Zrodlo", nazwa="Przegląd Zmyślony")
    inny = baker.make("bpp.Zrodlo", nazwa="Roczniki Testowe")
    for autor, tytul, rok, jezyk, typ, zrodlo, doi, punkty, impact in [
        (kowalski, "Leczenie nowotworów", 2024, "ang.", "PO", zmyslony, 1, 140, 6),
        (kowalski, "Uprawa buraka", 2021, "pol.", "PP", inny, None, 0, 0),
        (nowak, "Nowotwory płuc u psów", 2023, "pol.", "PO", inny, None, 20, 0),
        (nowak, "Historia druku", 2020, "pol.", "PP", zmyslony, 2, 0, 0),
        (kowalczyk, "Teoria grafów", 2024, "ang.", "PO", inny, 3, 100, 2),
        (kowalczyk, "Barwy gleby", 2022, "pol.", "PP", zmyslony, None, 0, 0),
    ]:
        praca = any_ciagle(
            tytul_oryginalny=tytul,
            rok=rok,
            jezyk=Jezyk.objects.get(skrot=jezyk),
            typ_kbn=Typ_KBN.objects.get(skrot=typ),
            charakter_formalny=Charakter_Formalny.objects.get(skrot="AC"),
            zrodlo=zrodlo,
            doi=f"10.5555/zmyslony.{doi}" if doi else None,
            punkty_kbn=punkty,
            impact_factor=impact,
        )
        praca.dodaj_autora(autor, jednostka)
    denorms.flush()


def _znalezione(model_key, query):
    qs = apply_search(
        MODELS[model_key].objects.all(), query, schema=BppQLSchemaOgraniczony
    )
    return {str(pk) for pk in qs.values_list("pk", flat=True)}


@pytest.mark.django_db
def test_wzorce_rozrozniaja_dane(publikacje):
    """Bez modelu: każdy wzorzec coś znajduje i coś odsiewa — inaczej pomiar
    zaliczałby dowolną odpowiedź."""
    assert Wydawnictwo_Ciagle.objects.count() == 6
    for model_key, pytanie, wzorzec in CASES:
        if wzorzec is None:
            continue
        znalezione = _znalezione(model_key, wzorzec)
        assert 0 < len(znalezione) < MODELS[model_key].objects.count(), pytanie


@pytest.mark.skipif(
    os.environ.get("BPP_AI_ACCURACY") != "1",
    reason="płatny pomiar na prawdziwym modelu — włącz przez BPP_AI_ACCURACY=1",
)
@pytest.mark.django_db
@pytest.mark.parametrize("model_key,pytanie,wzorzec", CASES)
def test_jakosc_tlumaczenia(publikacje, model_key, pytanie, wzorzec):
    wynik = translator.translate(pytanie)
    koszt = pricing.cost_usd_from_usage(
        wynik.usage, pricing.active_prices(), timezone.localdate()
    )
    print(
        f"\n[{backends.active_model()}] {pytanie}\n  -> {wynik.query or wynik.error}"
        f"\n  próby: {wynik.attempts}, tokeny: {wynik.usage}, koszt: {koszt} USD"
    )
    if wzorzec is None:
        assert wynik.query is None
        return
    assert wynik.query is not None, wynik.error
    assert wynik.model == model_key
    assert _znalezione(model_key, wynik.query) == _znalezione(model_key, wzorzec)
