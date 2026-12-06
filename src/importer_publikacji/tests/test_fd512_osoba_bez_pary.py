"""Podpowiedź: jedyny autor bez pary ↔ jedyna osoba bez pary w PBN.

Przypadek z 10.35808/ersj/4029: CrossRef ma „Elzbieta” w polu nazwiska
(bez imienia), w PBN jest Elżbieta Kacperska.
"""

from unittest.mock import patch

import pytest
from django.contrib.admin.models import LogEntry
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


def _dopasuj_recznie(wiersz, pbn_uid=None):
    wiersz.match_status = ImportedAuthor.MatchStatus.MANUAL
    wiersz.matched_autor = baker.make(Autor, pbn_uid=pbn_uid)
    wiersz.save()
    return wiersz.matched_autor


@pytest.mark.django_db
def test_reczny_autor_z_innym_odpowiednikiem_bez_podpowiedzi(sesja, elzbieta):
    _dopasuj_recznie(elzbieta, _osoba(OSOBA_3, "Inna", "Osoba"))
    assert pozostale_osoby_z_pbn(sesja) == {}


@pytest.mark.django_db
def test_reczny_autor_bez_odpowiednika_zostaje_po_uzyj(
    importer_client, sesja, elzbieta
):
    autor = _dopasuj_recznie(elzbieta)

    _uzyj(importer_client, elzbieta)

    elzbieta.refresh_from_db()
    assert elzbieta.matched_autor == autor
    assert elzbieta.match_status == ImportedAuthor.MatchStatus.MANUAL
    assert elzbieta.pbn_uid == OSOBA_2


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


# --- PBN UID autora w BPP ------------------------------------------------------


def _ustaw_uid(klient, wiersz):
    return klient.post(
        reverse(
            "importer_publikacji:author-set-pbn-uid",
            args=[wiersz.session_id, wiersz.pk],
        )
    )


@pytest.fixture
def pbn_zna_osoby():
    """Dociąganie osoby z PBN: zapisuje ją lokalnie, jak prawdziwe."""

    def pobierz(uczelnia, identyfikatory, **kw):
        for uid in identyfikatory:
            _osoba(uid, "Kacperska", "Elżbieta")
        return len(identyfikatory)

    with patch(
        "importer_publikacji.providers.pbn.pobierz_brakujace_osoby",
        side_effect=pobierz,
    ) as atrapa:
        yield atrapa


@pytest.fixture
def z_uid(sesja, elzbieta):
    """Wiersz z PBN UID i autorem BPP bez odpowiednika w PBN."""
    _dopasuj_recznie(elzbieta)
    elzbieta.pbn_uid = OSOBA_2
    elzbieta.pbn_uwagi = "Nie znaleziono tej osoby"
    elzbieta.save()
    return elzbieta


@pytest.mark.django_db
def test_utworz_nowego_po_uzyj_dostaje_odpowiednik(
    importer_client, uczelnia, obca_jednostka, sesja, elzbieta, pbn_zna_osoby
):
    """Zgłoszone przy testach: „Użyj” → „Utwórz nowego autora” dawało autora
    bez odpowiednika, bo osoby nie było w lokalnej kopii PBN."""
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    _uzyj(importer_client, elzbieta)

    importer_client.post(
        reverse("importer_publikacji:author-create-new", args=[sesja.pk, elzbieta.pk])
    )

    elzbieta.refresh_from_db()
    assert elzbieta.matched_autor.pbn_uid_id == OSOBA_2
    assert elzbieta.pbn_uwagi == ""


@pytest.mark.django_db
def test_utworz_niedopasowanych_dociaga_osoby(
    importer_client, uczelnia, obca_jednostka, sesja, elzbieta, pbn_zna_osoby
):
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    _uzyj(importer_client, elzbieta)

    importer_client.post(
        reverse("importer_publikacji:authors-create-unmatched", args=[sesja.pk])
    )

    elzbieta.refresh_from_db()
    assert elzbieta.matched_autor.pbn_uid_id == OSOBA_2


@pytest.mark.django_db
def test_przycisk_pbn_uid_ustawia_odpowiednik_z_historia(
    importer_client, z_uid, pbn_zna_osoby
):
    tresc = _ustaw_uid(importer_client, z_uid).content.decode()

    z_uid.refresh_from_db()
    assert z_uid.matched_autor.pbn_uid_id == OSOBA_2
    assert z_uid.pbn_uwagi == ""
    assert "author-set-pbn-uid" not in tresc and "set-pbn-uid" not in tresc
    assert LogEntry.objects.filter(
        object_id=str(z_uid.matched_autor_id),
        change_message__contains=f"odpowiednik w PBN {OSOBA_2}",
    ).exists()


@pytest.mark.django_db
def test_przycisk_pbn_uid_osoba_zajeta_przez_innego(
    importer_client, z_uid, pbn_zna_osoby
):
    baker.make(
        Autor, nazwisko="Zajęta", pbn_uid=_osoba(OSOBA_2, "Kacperska", "Elżbieta")
    )
    pbn_zna_osoby.side_effect = None

    tresc = _ustaw_uid(importer_client, z_uid).content.decode()

    z_uid.refresh_from_db()
    assert z_uid.matched_autor.pbn_uid_id is None
    assert "jest już przypisana do autora" in tresc


@pytest.mark.django_db
def test_przycisk_pbn_uid_pbn_niedostepny(importer_client, z_uid):
    with patch(
        "importer_publikacji.providers.pbn.pobierz_brakujace_osoby", return_value=0
    ):
        tresc = _ustaw_uid(importer_client, z_uid).content.decode()
    z_uid.refresh_from_db()
    assert z_uid.matched_autor.pbn_uid_id is None
    assert "Nie udało się pobrać z PBN osoby" in tresc


@pytest.mark.django_db
def test_przycisk_pbn_uid_tylko_dla_autora_bez_odpowiednika(importer_client, z_uid):
    z_uid.matched_autor.pbn_uid = _osoba(OSOBA_3, "Inna", "Osoba")
    z_uid.matched_autor.save()
    assert _ustaw_uid(importer_client, z_uid).status_code == 400
