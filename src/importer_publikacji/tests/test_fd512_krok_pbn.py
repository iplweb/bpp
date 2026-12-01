"""Krok „Sprawdź w PBN”: lista wyboru tylko wtedy, gdy nie ma odpowiednika."""

from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from model_bakery import baker

from importer_publikacji.views.pbn_search import _oznacz_duplikaty, _search_pbn_server
from importer_publikacji.views.steps import _tytul_z_pbn
from pbn_api.models import Publication

from .test_fd512_laczenie_zrodel import PRACA_PBN, _praca_pbn, _sesja

PUSTY_WYNIK = {
    "by_doi": [],
    "by_title": [],
    "by_isbn": [],
    "by_www": [],
    "total_unique": 0,
    "duplikaty": 0,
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
            reverse("importer_publikacji:pbn", args=[sesja.pk])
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
    assert "Wybrany odpowiednik PBN" in tresc
    assert "Wyczyść wybór" in tresc
    assert "Po DOI" not in tresc
    assert "Nie jesteś zalogowany do PBN" not in tresc


@pytest.mark.django_db
def test_bez_odpowiednika_jest_lista(importer_client, sesja):
    tresc, szukaj = _otworz(importer_client, sesja)

    szukaj.assert_called_once()
    assert "Po DOI" in tresc
    assert "Wyczyść wybór" not in tresc


def _wynik(mongo_id, title="Rola kontroli", year=2025, doi=""):
    return {
        "mongo_id": mongo_id,
        "title": title,
        "doi": doi,
        "year": year,
        "pbn_url": None,
        "axis": "x",
    }


@pytest.mark.parametrize(
    "wyniki,ile",
    [
        # Ten sam tytuł i rok (różna wielkość liter), jeden bez DOI.
        ([_wynik("a"), _wynik("b", "ROLA KONTROLI", doi="10.1/x")], 2),
        # Ten sam DOI, inny tytuł.
        ([_wynik("a", "X", doi="10.1/x"), _wynik("b", "Y", doi="10.1/X")], 2),
        # Ten sam rekord znaleziony dwiema drogami to nie duplikat.
        ([_wynik("a"), _wynik("a")], 0),
        ([_wynik("a"), _wynik("b", year=2024)], 0),
        ([_wynik("a", year=None), _wynik("b", year=None)], 0),
        ([], 0),
    ],
)
def test_duplikaty_w_pbn(wyniki, ile):
    assert _oznacz_duplikaty(wyniki) == ile
    assert all(w["duplikat"] is bool(ile) for w in wyniki)


@pytest.mark.django_db
def test_lista_pokazuje_pbn_uid_i_ostrzega_o_duplikacie(importer_client, sesja):
    wyniki = [_wynik("a" * 24), _wynik("b" * 24, doi="10.1/x")]
    ile = _oznacz_duplikaty(wyniki)
    with (
        patch(
            "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
            return_value=True,
        ),
        patch(
            "importer_publikacji.views.pbn_search._search_pbn_equivalents",
            return_value={
                **PUSTY_WYNIK,
                "by_www": wyniki,
                "total_unique": 2,
                "duplikaty": ile,
            },
        ),
    ):
        tresc = importer_client.get(
            reverse("importer_publikacji:pbn", args=[sesja.pk])
        ).content.decode()

    assert f"PBN UID: {'a' * 24}" in tresc and f"PBN UID: {'b' * 24}" in tresc
    assert "duplikat w PBN</strong>" in tresc
    assert tresc.count("prawdopodobny duplikat w PBN") == 2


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
