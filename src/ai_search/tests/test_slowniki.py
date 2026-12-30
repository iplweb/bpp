"""Sprawdzanie nazw w słownikach BPP na prośbę modelu językowego."""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.db import OperationalError
from model_bakery import baker

from ai_search import backends, prompts, slowniki, translator
from ai_search.postep import Postep


def _odpowiedz(**pola):
    parsed = backends.DSLQuery(**pola)
    return backends.LLMResult(
        parsed=parsed, usage={"input_tokens": 1}, raw=parsed.model_dump_json()
    )


def _prosba(nazwa="Lancet", slownik="czasopismo"):
    return _odpowiedz(sprawdz=[{"slownik": slownik, "nazwa": nazwa}])


@pytest.fixture(autouse=True)
def _schema(monkeypatch):
    monkeypatch.setattr(translator.schema_export, "schema_for_llm", lambda: "SCHEMAT")


@pytest.fixture
def lancet(db):
    return baker.make("bpp.Zrodlo", nazwa="Lancet (London, England)", skrot="Lancet")


@pytest.fixture
def model(monkeypatch):
    """Podstawiony model: ``odpowiedzi`` po kolei; pamięta, co dostał."""

    def ustaw(*odpowiedzi):
        wywolanie = mock.Mock(side_effect=odpowiedzi)
        monkeypatch.setattr(translator, "_call_model", wywolanie)
        return lambda: [w.args[1][0]["content"] for w in wywolanie.call_args_list]

    return ustaw


@pytest.mark.parametrize("nazwa", ["Lancet", "lancet london", "Lancett", " Lancet  "])
def test_znajduje_podobne_nazwy(lancet, nazwa):
    baker.make("bpp.Zrodlo", nazwa="Roczniki Testowe", skrot="Rocz")
    assert slowniki.znajdz(slowniki.SLOWNIKI["czasopismo"], nazwa) == [lancet.nazwa]


@pytest.mark.parametrize("nazwa", ["", "x", "\0\0", "a" * 201])
def test_nazwa_zlej_dlugosci_nie_szuka(lancet, nazwa, django_assert_num_queries):
    with django_assert_num_queries(0):
        assert slowniki.znajdz(slowniki.SLOWNIKI["czasopismo"], nazwa) == []


def test_lista_wynikow_ma_limit(db):
    for nr in range(slowniki.MAKS_WYNIKOW + 5):
        baker.make("bpp.Wydawca", nazwa=f"Oficyna {nr}")
    wyniki = slowniki.znajdz(slowniki.SLOWNIKI["wydawca"], "Oficyna")
    assert len(wyniki) == slowniki.MAKS_WYNIKOW


def test_jednostki_tylko_widoczne_i_ze_swojej_uczelni(db):
    swoja, obca = baker.make("bpp.Uczelnia", _quantity=2)
    for nazwa, uczelnia, opcje in [
        ("Klinika Kardiologii", swoja, {}),
        ("Klinika Kardiologii obca", obca, {}),
        ("Klinika Kardiologii ukryta", swoja, {"widoczna": False}),
        ("Klinika Kardiologii bez API", swoja, {"nie_eksportuj_przez_api": True}),
    ]:
        baker.make("bpp.Jednostka", nazwa=nazwa, uczelnia=uczelnia, **opcje)
    jednostki = slowniki.SLOWNIKI["jednostka"]
    assert slowniki.znajdz(jednostki, "Kardiologii", swoja) == ["Klinika Kardiologii"]


@pytest.mark.parametrize("slownik", slowniki.SLOWNIKI.values(), ids=lambda s: s.opis)
def test_pole_slownika_jest_poprawnym_zapytaniem(db, slownik):
    """Podpowiadamy modelowi pole; musi istnieć w zapytaniach o prace."""
    assert translator.validate_query(f'{slownik.pole} = "X"', "rekord") == (None, None)
    assert slowniki.znajdz(slownik, "cokolwiek") == []


def test_prompt_wymienia_slowniki():
    tekst = prompts.build_system("SCHEMAT")[0]["text"]
    for nazwa in slowniki.SLOWNIKI:
        assert nazwa in tekst


def test_model_sprawdza_nazwe_i_odpowiada(lancet, model):
    tresci = model(
        _prosba(),
        _odpowiedz(model="rekord", query=f'zrodlo.nazwa = "{lancet.nazwa}"'),
    )
    postep = mock.Mock(wraps=Postep())
    wynik = translator.translate("prace z Lancetu", postep=postep)

    assert wynik.query == f'zrodlo.nazwa = "{lancet.nazwa}"'
    assert wynik.error is None
    assert (wynik.attempts, wynik.retried) == (2, False)
    assert wynik.usage == {"input_tokens": 2}
    pierwsza, druga = tresci()
    assert pierwsza == "prace z Lancetu"
    assert druga.startswith("prace z Lancetu")
    assert lancet.nazwa in druga
    # Dziennik mówi, co dostał model; użytkownik widzi, co jest sprawdzane.
    assert lancet.nazwa in wynik.odpowiedzi[0]["sprawdzono"][0]
    postep.etap.assert_any_call("slowniki", tekst="czasopisma: Lancet")


def test_model_moze_sprawdzac_dalej_i_pamieta_poprzednie(lancet, model):
    tresci = model(
        _prosba("Lancet"),
        _prosba("PWN", "wydawca"),
        _odpowiedz(query="rok = 2024"),
    )
    assert translator.translate("pytanie").query == "rok = 2024"
    ostatnia = tresci()[-1]
    assert lancet.nazwa in ostatnia
    assert 'wydawca "PWN" (wydawca.nazwa): nic podobnego' in ostatnia


def test_poprawka_skladni_pamieta_znalezione_nazwy(lancet, model, settings):
    settings.BPP_AI_MAX_RETRIES = 1
    tresci = model(
        _prosba(), _odpowiedz(query='rok = "x'), _odpowiedz(query="rok = 2024")
    )
    wynik = translator.translate("pytanie")
    assert (wynik.query, wynik.retried) == ("rok = 2024", True)
    assert lancet.nazwa in tresci()[-1]
    assert "zwróciło błąd" in tresci()[-1]


def test_liczba_sprawdzen_ma_limit(lancet, model):
    tresci = model(*[_prosba() for _ in range(slowniki.MAKS_RUND + 5)])
    wynik = translator.translate("pytanie")
    assert wynik.query is None
    assert wynik.error
    assert len(tresci()) == slowniki.MAKS_RUND + 1
    assert "odpowiedz teraz" in tresci()[-1]
    assert "odpowiedz teraz" not in tresci()[-2]


def test_limit_nazw_naraz(lancet, model):
    prosby = [{"slownik": "czasopismo", "nazwa": f"Lancet {n}"} for n in range(9)]
    model(_odpowiedz(sprawdz=prosby), _odpowiedz(query="rok = 2024"))
    wynik = translator.translate("pytanie")
    assert len(wynik.odpowiedzi[0]["sprawdzono"]) == slowniki.MAKS_NAZW


def test_budzet_sprawdzany_przed_kazda_runda(lancet, model):
    tresci = model(_prosba(), _prosba())
    stany = iter([True, False])

    def budzet(usage):
        return SimpleNamespace(ok=next(stany), reason="Limit wyczerpany")

    wynik = translator.translate("pytanie", budget_check=budzet)
    assert (wynik.budget_blocked, wynik.error) == (True, "Limit wyczerpany")
    assert len(tresci()) == 1


def test_za_wolne_szukanie_nie_przerywa_pytania(monkeypatch):
    monkeypatch.setattr(slowniki, "znajdz", mock.Mock(side_effect=OperationalError))
    linie = slowniki.sprawdz([slowniki.Sprawdzenie(slownik="wydawca", nazwa="PWN")])
    assert "nie udało się sprawdzić" in linie[0]
