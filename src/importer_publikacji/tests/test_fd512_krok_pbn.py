"""Krok 2 „Sprawdź w innych źródłach”: lista wyboru tylko wtedy, gdy nie ma
odpowiednika w PBN."""

from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from model_bakery import baker

from importer_publikacji.views.pbn_search import (
    _pogrupuj_wyniki,
    _search_pbn_server,
)
from importer_publikacji.views.steps import _tytul_z_pbn
from pbn_api.models import Publication

from .test_fd512_laczenie_zrodel import PRACA_PBN, _praca_pbn, _sesja

PUSTY_WYNIK = {
    "by_doi": [],
    "by_title": [],
    "by_isbn": [],
    "by_www": [],
    "total_unique": 0,
    "grupy": [],
    "error": None,
    "needs_auth": False,
}


@pytest.fixture
def sesja(importer_user, uczelnia):
    baker.make(
        Publication,
        mongoId=PRACA_PBN,
        status="ACTIVE",
        versions=_praca_pbn()["versions"],
    )
    sesja = _sesja(importer_user, uczelnia=uczelnia)
    sesja.normalized_data = {"title": "Praca", "year": 2024}
    sesja.matched_data = {}
    sesja.save()
    return sesja


def _otworz(klient, sesja, zalogowany=True):
    with (
        patch(
            "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
            return_value=zalogowany,
        ),
        patch(
            "importer_publikacji.views.pbn_search._search_pbn_equivalents",
            return_value=PUSTY_WYNIK,
        ) as szukaj,
    ):
        tresc = klient.get(
            reverse("importer_publikacji:zrodla", args=[sesja.pk])
        ).content.decode()
    return tresc, szukaj


@pytest.mark.django_db
@pytest.mark.parametrize("zalogowany", [True, False])
def test_wybrany_odpowiednik_bez_listy_i_bez_pytania_pbn(
    importer_client, sesja, zalogowany
):
    sesja.matched_data = {"pbn_mongo_id": PRACA_PBN}
    sesja.save()

    tresc, szukaj = _otworz(importer_client, sesja, zalogowany)

    szukaj.assert_not_called()
    assert f"Odpowiednik w PBN: PBN UID {PRACA_PBN}" in tresc
    assert "To nie ta praca" in tresc
    assert "Nie znaleziono tej pracy w PBN" not in tresc
    assert "Nie jesteś zalogowany do PBN" not in tresc


@pytest.mark.django_db
def test_bez_odpowiednika_jest_lista(importer_client, sesja):
    tresc, szukaj = _otworz(importer_client, sesja)

    szukaj.assert_called_once()
    assert "Nie znaleziono tej pracy w PBN" in tresc
    assert "To nie ta praca" not in tresc


def _wynik(mongo_id, title="Rola kontroli", year=2025, doi="", axis="tytuł"):
    return {
        "mongo_id": mongo_id,
        "title": title,
        "doi": doi,
        "year": year,
        "pbn_url": None,
        "axis": axis,
    }


def _uklad(wyniki, doi=None):
    return [
        (g["glowny"]["mongo_id"], [d["mongo_id"] for d in g["duplikaty"]])
        for g in _pogrupuj_wyniki(wyniki, doi)
    ]


@pytest.mark.parametrize(
    "wyniki,doi,uklad",
    [
        # Główny to rekord o DOI importowanej pracy, choć był drugi.
        (
            [_wynik("a"), _wynik("b", "ROLA KONTROLI", doi="10.1/x")],
            "10.1/X",
            [("b", ["a"])],
        ),
        # Ten sam DOI, inne tytuły.
        (
            [_wynik("a", "X", doi="10.1/x"), _wynik("b", "Y", doi="10.1/X")],
            None,
            [("a", ["b"])],
        ),
        # Rok jako tekst (wyszukiwanie) i liczba (lokalna kopia).
        ([_wynik("a", year="2025"), _wynik("b", year=2025)], None, [("a", ["b"])]),
        # Ten sam tytuł i rok, ale różne DOI: różne prace (np. „Od redakcji”).
        (
            [_wynik("a", doi="10.1/x"), _wynik("b", doi="10.1/y")],
            None,
            [("a", []), ("b", [])],
        ),
        # Rekord bez DOI nie skleja dwóch prac o różnych DOI.
        (
            [_wynik("c"), _wynik("a", doi="10.1/x"), _wynik("b", doi="10.1/y")],
            None,
            [("a", ["c"]), ("b", [])],
        ),
        ([_wynik("a"), _wynik("b", year=2024)], None, [("a", []), ("b", [])]),
        (
            [_wynik("a", year=None), _wynik("b", year=None)],
            None,
            [("a", []), ("b", [])],
        ),
        ([_wynik("a", title=""), _wynik("b", title="")], None, [("a", []), ("b", [])]),
        ([], None, []),
    ],
)
def test_grupowanie_duplikatow(wyniki, doi, uklad):
    assert _uklad(wyniki, doi) == uklad


def test_ten_sam_rekord_z_kilku_osi_jest_raz():
    (grupa,) = _pogrupuj_wyniki(
        [
            _wynik("a", title="", year=None, axis="DOI"),
            _wynik("a", axis="tytuł"),
            _wynik("a", axis="strona WWW"),
        ]
    )
    assert grupa["duplikaty"] == []
    assert grupa["glowny"]["osie"] == ["DOI", "tytuł", "strona WWW"]
    assert grupa["glowny"]["title"] == "Rola kontroli"


@pytest.mark.django_db
def test_lista_grupuje_duplikaty_pod_rekordem_glownym(importer_client, sesja):
    glowny, duplikat, inny = "a" * 24, "b" * 24, "c" * 24
    wyniki = [
        _wynik(duplikat),
        _wynik(glowny, doi="10.1/x", axis="DOI"),
        _wynik(inny, "Zupełnie inna praca"),
    ]
    with (
        patch(
            "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
            return_value=True,
        ),
        patch(
            "importer_publikacji.views.pbn_search._search_pbn_equivalents",
            return_value={
                **PUSTY_WYNIK,
                "total_unique": 3,
                "grupy": _pogrupuj_wyniki(wyniki, "10.1/x"),
            },
        ),
    ):
        tresc = importer_client.get(
            reverse("importer_publikacji:zrodla", args=[sesja.pk])
        ).content.decode()

    naglowek = "Potencjalne duplikaty tego rekordu w PBN"
    assert tresc.count(naglowek) == 1
    kolejnosc = [
        f"PBN UID: {glowny}",
        naglowek,
        f"PBN UID: {duplikat}",
        f"PBN UID: {inny}",
    ]
    miejsca = [tresc.index(x) for x in kolejnosc]
    assert miejsca == sorted(miejsca)
    # Każdy rekord, także duplikat, da się wybrać.
    assert (
        tresc.count("Wybierz jako odpowiednik</button>".replace("</button>", "")) >= 3
    )
    assert "Znaleziono po: DOI" in tresc


@pytest.mark.django_db
@pytest.mark.parametrize("wybrany", [True, False])
def test_przeglad_koncowy_pokazuje_pbn_uid(importer_client, sesja, wybrany):
    if wybrany:
        sesja.matched_data = {"pbn_mongo_id": PRACA_PBN}
        sesja.save()

    tresc = importer_client.get(
        reverse("importer_publikacji:review", args=[sesja.pk])
    ).content.decode()

    assert (f"PBN UID: {PRACA_PBN}" in tresc) is wybrany
    assert ("Łączenie źródeł w praktyce" in tresc) is wybrany


def _element(mongo_id, title, current=True, **pola):
    """Kształt wyniku ``search_publications`` z prawdziwego PBN (12.2026)."""
    return {
        "id": f"{mongo_id}-wersja",
        "mongoId": mongo_id,
        "current": current,
        "type": "PublicationContainer",
        "text": f"2025 ARTICLE {title}",
        "objectJson": {"title": title, "year": "2025", "mongoId": mongo_id, **pola},
    }


def _szukaj(*elementy):
    client = MagicMock()
    client.search_publications.return_value = iter(elementy)
    return _search_pbn_server(client, "title", "title", "x", None)


def test_wynik_wyszukiwania_ma_tytul_rok_i_doi():
    (wynik,) = _szukaj(_element("a", "Rola kontroli", doi="10.1/x"))
    assert (wynik["title"], wynik["year"], wynik["doi"]) == (
        "Rola kontroli",
        "2025",
        "10.1/x",
    )


def test_z_kilku_wersji_bierzemy_biezaca():
    wyniki = _szukaj(
        _element("a", "Stary tytuł", current=False),
        _element("a", "Bieżący tytuł"),
        _element("b", "Inna praca"),
    )
    assert [w["title"] for w in wyniki] == ["Bieżący tytuł", "Inna praca"]


@pytest.mark.django_db
def test_tytul_odpowiednika_z_biezacej_wersji():
    pub = baker.make(
        Publication,
        title="",
        versions=[
            {"current": False, "object": {"title": "Stary"}},
            {"current": True, "object": {"title": "Bieżący"}},
        ],
    )
    assert _tytul_z_pbn(pub) == "Bieżący"
    assert _tytul_z_pbn(baker.make(Publication, title="", versions=[])) == (
        "(bez tytułu)"
    )
