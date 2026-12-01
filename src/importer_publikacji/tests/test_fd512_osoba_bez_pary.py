"""Podpowiedź: jedyny autor bez pary ↔ jedyna osoba bez pary w PBN.

Przypadek z 10.35808/ersj/4029: CrossRef ma „Elzbieta” w polu nazwiska
(bez imienia), w PBN jest Elżbieta Kacperska.
"""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from model_bakery import baker

from bpp import const
from bpp.models import Autor
from importer_publikacji.models import ImportedAuthor
from importer_publikacji.zrodla import (
    po_zmianie_odpowiednika,
    pozostale_osoby_z_pbn,
)
from pbn_api.models import Publication

from .test_fd512_laczenie_zrodel import (
    ORCID_1,
    OSOBA_1,
    OSOBA_2,
    PRACA_PBN,
    _osoba,
    _praca_pbn,
    _sesja,
)

OSOBA_3 = "5e709189878c28a04737dc63"
OSOBY = {
    OSOBA_1: {"lastName": "Nowicka", "name": "Julia"},
    OSOBA_2: {"lastName": "Kacperska", "name": "Elżbieta"},
}


def _wiersz(sesja, order, family, given="", **kw):
    kw.setdefault("zapisany_jako", f"{family} {given}".strip())
    return ImportedAuthor.objects.create(
        session=sesja, order=order, family_name=family, given_name=given, **kw
    )


def _praca(osoby=OSOBY, **kw):
    return baker.make(
        Publication,
        mongoId=PRACA_PBN,
        status="ACTIVE",
        versions=_praca_pbn(authors=osoby, **kw)["versions"],
    )


@pytest.fixture
def sesja(importer_user, uczelnia):
    sesja = _sesja(importer_user, uczelnia=uczelnia)
    sesja.matched_data = {"pbn_mongo_id": PRACA_PBN}
    sesja.normalized_data = {"year": 2024, "title": "Praca"}
    sesja.save()
    return sesja


@pytest.fixture
def elzbieta(sesja):
    _praca()
    _wiersz(sesja, 0, "Nowicka", "Julia", pbn_uid=OSOBA_1)
    return _wiersz(sesja, 1, "Elzbieta")


def _uzyj(klient, wiersz, pbn_uid=OSOBA_2):
    return klient.post(
        reverse(
            "importer_publikacji:author-use-pbn-person",
            args=[wiersz.session_id, wiersz.pk],
        ),
        {"pbn_uid": pbn_uid},
    )


@pytest.mark.django_db
def test_jedyny_bez_pary_dostaje_podpowiedz(sesja, elzbieta):
    (pk, osoba), *reszta = pozostale_osoby_z_pbn(sesja).items()
    assert not reszta
    assert pk == elzbieta.pk
    assert (osoba["family"], osoba["given"]) == ("Kacperska", "Elżbieta")
    # Sama podpowiedź niczego nie zmienia.
    elzbieta.refresh_from_db()
    assert (elzbieta.family_name, elzbieta.pbn_uid) == ("Elzbieta", "")


@pytest.mark.django_db
def test_podpowiedz_na_liscie_autorow(sesja, elzbieta):
    html = render_to_string(
        "importer_publikacji/partials/author_row.html",
        {"session": sesja, "author": elzbieta},
    )
    assert "Kacperska Elżbieta" in html
    assert OSOBA_2 in html and "Użyj" in html


@pytest.mark.django_db
def test_autor_polaczony_tylko_nazwiskiem_tez_jest_para(sesja):
    _praca()
    _wiersz(sesja, 0, "Nowicka", "Julia")
    elzbieta = _wiersz(sesja, 1, "Elzbieta")
    assert list(pozostale_osoby_z_pbn(sesja)) == [elzbieta.pk]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dodatkowi_crossref,dodatkowi_pbn",
    [
        (["Obcy"], {}),
        ([], {OSOBA_3: {"lastName": "Trzecia", "name": "Osoba"}}),
        (["Obcy"], {OSOBA_3: {"lastName": "Trzecia", "name": "Osoba"}}),
    ],
)
def test_wiecej_niz_jedna_osoba_bez_pary_bez_podpowiedzi(
    sesja, dodatkowi_crossref, dodatkowi_pbn
):
    _praca({**OSOBY, **dodatkowi_pbn})
    _wiersz(sesja, 0, "Nowicka", "Julia", pbn_uid=OSOBA_1)
    _wiersz(sesja, 1, "Elzbieta")
    for i, nazwisko in enumerate(dodatkowi_crossref, start=2):
        _wiersz(sesja, i, nazwisko)
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_jedyny_autor_pracy_bez_podpowiedzi(sesja):
    """Bez żadnej zgodnej pary to mogą być dwie różne prace."""
    _praca({OSOBA_2: OSOBY[OSOBA_2]})
    _wiersz(sesja, 0, "Elzbieta")
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_sprzeczny_orcid_bez_podpowiedzi(sesja):
    _praca(
        {
            OSOBA_1: OSOBY[OSOBA_1],
            OSOBA_2: {**OSOBY[OSOBA_2], "orcid": "0000-0001-5109-3700"},
        }
    )
    _wiersz(sesja, 0, "Nowicka", "Julia", pbn_uid=OSOBA_1)
    _wiersz(sesja, 1, "Elzbieta", orcid=ORCID_1)
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_reczne_dopasowanie_bez_podpowiedzi(sesja, elzbieta):
    elzbieta.match_status = ImportedAuthor.MatchStatus.MANUAL
    elzbieta.matched_autor = baker.make(Autor, pbn_uid=None)
    elzbieta.save()
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_redaktor_nie_jest_para_autora(sesja):
    _praca()
    _wiersz(sesja, 0, "Nowicka", "Julia", pbn_uid=OSOBA_1)
    _wiersz(sesja, 1, "Elzbieta", typ_ogolny=const.TO_REDAKTOR)
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_bez_odpowiednika_bez_podpowiedzi(sesja, elzbieta):
    sesja.matched_data = {}
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_uzyj_wpisuje_dane_i_dopasowuje_autora(importer_client, sesja, elzbieta):
    autor = baker.make(
        Autor,
        nazwisko="Kacperska",
        imiona="Elżbieta",
        pbn_uid=_osoba(OSOBA_2, "Kacperska", "Elżbieta"),
    )

    resp = _uzyj(importer_client, elzbieta)

    elzbieta.refresh_from_db()
    assert (elzbieta.family_name, elzbieta.given_name) == ("Kacperska", "Elżbieta")
    assert elzbieta.zapisany_jako == "Kacperska Elżbieta"
    assert elzbieta.pbn_uid == OSOBA_2
    assert elzbieta.matched_autor == autor
    assert "Użyj" not in resp.content.decode()


@pytest.mark.django_db
def test_uzyj_zachowuje_reczny_zapis_autora(importer_client, sesja, elzbieta):
    elzbieta.zapisany_jako = "E. Kacperska"
    elzbieta.save()
    _uzyj(importer_client, elzbieta)
    elzbieta.refresh_from_db()
    assert elzbieta.zapisany_jako == "E. Kacperska"


@pytest.mark.django_db
@pytest.mark.parametrize("pbn_uid", [OSOBA_1, OSOBA_3, ""])
def test_nieaktualna_podpowiedz_niczego_nie_zmienia(
    importer_client, sesja, elzbieta, pbn_uid
):
    resp = _uzyj(importer_client, elzbieta, pbn_uid)
    elzbieta.refresh_from_db()
    assert (elzbieta.family_name, elzbieta.pbn_uid) == ("Elzbieta", "")
    assert "nieaktualna" in resp.content.decode()


@pytest.mark.django_db
def test_usuniecie_odpowiednika_przywraca_pierwotny_zapis(
    importer_client, importer_user, sesja, elzbieta
):
    _uzyj(importer_client, elzbieta)
    sesja.refresh_from_db()
    sesja.matched_data = {}
    sesja.save()

    po_zmianie_odpowiednika(sesja, importer_user, PRACA_PBN)

    elzbieta.refresh_from_db()
    assert (elzbieta.family_name, elzbieta.given_name) == ("Elzbieta", "")
    assert elzbieta.zapisany_jako == "Elzbieta"
    assert elzbieta.pbn_uid == ""
    assert elzbieta.pochodzenie == {}


@pytest.mark.django_db
def test_uzyj_wymaga_uprawnien(client, sesja, elzbieta):
    assert _uzyj(client, elzbieta).status_code in (302, 403)
    elzbieta.refresh_from_db()
    assert elzbieta.pbn_uid == ""


@pytest.mark.django_db
def test_ramka_nie_twierdzi_ze_sprawdzono_gdy_nie_sprawdzono(sesja):
    sesja.normalized_data["zrodla_dodatkowe"] = [
        {"zrodlo": "PBN", "stan": "nie_sprawdzono", "komunikat": "Brak dostępu."}
    ]
    html = render_to_string(
        "importer_publikacji/partials/_zrodla_danych.html", {"session": sesja}
    )
    assert "nie sprawdzono" in html
    assert "sprawdził" not in html
