"""Krok „Sprawdź w PBN”: lista wyboru tylko wtedy, gdy nie ma odpowiednika."""

from unittest.mock import patch

import pytest
from django.urls import reverse
from model_bakery import baker

from pbn_api.models import Publication

from .test_fd512_laczenie_zrodel import PRACA_PBN, _praca_pbn, _sesja

PUSTY_WYNIK = {
    "by_doi": [],
    "by_title": [],
    "by_isbn": [],
    "by_www": [],
    "total_unique": 0,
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
