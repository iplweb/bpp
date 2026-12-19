"""FD#742 — „Numer czasopisma” w sekcji Źródło w PBN zostawał pusty.

BPP wysyłał numer zeszytu tylko jako tekstowe pole ``issue`` rekordu.
PBN pokazuje w sekcji „Źródło” osobny obiekt „Numer czasopisma”
(``journal.issue``: numer, tom, rok) i tego BPP nie wysyłał nigdy,
więc redaktor musiał go uzupełniać w PBN ręcznie.

Decyzja: obiekt wysyłamy tylko wtedy, gdy rekord ma numer zeszytu.
Artykuł bez numeru (np. czasopismo publikujące w trybie ciągłym,
tylko tom i numer artykułu) zostaje bez zmian.

Przy okazji: numer artykułu z pola „Szczegóły” (np. „e01726178”, tak go
wpisuje importer z Crossrefu) szedł do PBN jako strony bez litery
— „01726178”. Teraz idzie w całości.

Oraz: Crossref oznacza tryb ciągły numerem zeszytu „0”; importer wpisywał go
do BPP, a BPP wysyłał do PBN. Teraz „0” jest traktowane jak brak numeru.
"""

import pytest
from model_bakery import baker

from bpp.models import wez_zakres_stron
from crossref_bpp.admin.helpers import convert_crossref_to_changeform_initial_data
from import_common.normalization import normalize_numer_zeszytu
from importer_publikacji.providers.crossref import publikacja_z_danych_crossref
from pbn_api.adapters.wydawnictwo import WydawnictwoPBNAdapter
from pbn_api.models import Journal


def _json(praca):
    return WydawnictwoPBNAdapter(praca).pbn_get_json()


@pytest.mark.django_db
def test_fd742_numer_czasopisma_z_numerem_i_tomem(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.nr_zeszytu = "3"
    praca.tom = "85"
    praca.save()

    res = _json(praca)

    assert res["journal"]["issue"] == {
        "number": "3",
        "volume": "85",
        "year": str(praca.rok),
    }
    # Dotychczasowe pola rekordu zostają.
    assert res["issue"] == "3"
    assert res["volume"] == "85"


@pytest.mark.django_db
def test_fd742_numer_czasopisma_bez_tomu(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.nr_zeszytu = "12"
    praca.tom = ""
    praca.informacje = ""
    praca.save()

    res = _json(praca)

    assert res["journal"]["issue"] == {"number": "12", "year": str(praca.rok)}


@pytest.mark.django_db
def test_fd742_numer_z_pola_informacje_nie_idzie_jako_numer_czasopisma(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    """Numer z „Informacji” idzie tylko jako ``issue`` rekordu, jak dotąd.

    Parser „Informacji” bywa niecelny, więc „Numer czasopisma” bierzemy
    wyłącznie z pola „Nr zeszytu” (FD#742, recenzja).
    """
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.nr_zeszytu = ""
    praca.tom = ""
    praca.informacje = "2020 vol. 7 nr 4"
    praca.save()

    res = _json(praca)

    assert "issue" not in res["journal"]
    assert res["issue"] == "4"


@pytest.mark.django_db
def test_fd742_czasopismo_z_pbn_tez_dostaje_numer(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    zrodlo = praca.zrodlo
    zrodlo.pbn_uid = baker.make(Journal)
    zrodlo.save()
    praca.nr_zeszytu = "2"
    praca.tom = "15"
    praca.save()

    res = _json(praca)

    assert res["journal"]["objectId"] == zrodlo.pbn_uid_id
    assert res["journal"]["issue"]["number"] == "2"


@pytest.mark.django_db
def test_fd742_bez_numeru_zeszytu_nic_nie_wysylamy(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    """Strażnik: artykuł z samym tomem (tryb ciągły) — bez zmian."""
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.nr_zeszytu = ""
    praca.tom = "85"
    praca.informacje = ""
    praca.save()

    res = _json(praca)

    assert "issue" not in res["journal"]
    assert "issue" not in res
    assert res["volume"] == "85"


@pytest.mark.parametrize(
    "szczegoly,expected",
    [
        ("e01726178", "e01726178"),
        ("  e01726178. ", "e01726178"),
        ("E123", "E123"),
        # Zakresy z literami to strony, ale idą w całości (wcześniej „123”):
        ("e123-e130", "e123-e130"),
        ("e79-e82", "e79-e82"),
        ("S12-S19", "S12-S19"),
        # Strażnicy — zachowanie bez zmian (recenzja: „s12” to strony):
        ("s12", "12"),
        ("p12", "12"),
        ("ss15", "15"),
        ("123", "123"),
        ("123-130", "123-130"),
        ("s. e27-e53", "e27-e53"),
        ("s. 132-153.", "132-153"),
        ("tia", None),
    ],
)
def test_fd742_numer_artykulu_w_szczegolach(szczegoly, expected):
    assert wez_zakres_stron(szczegoly) == expected


def test_fd742_numer_artykulu_dlugi_ciag_spacji_szybko():
    """Alert CodeQL: długi ciąg spacji po numerze nie może zawiesić wzorca."""
    import time

    start = time.monotonic()
    wez_zakres_stron("e1" + " " * 50_000 + "x")
    assert time.monotonic() - start < 1


@pytest.mark.django_db
def test_fd742_numer_artykulu_jako_strony_w_pbn(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    """Rekord jak 9490 na UAFM: puste „Strony”, numer artykułu w „Szczegółach”."""
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.strony = ""
    praca.szczegoly = "e01726178"
    praca.save()

    assert _json(praca)["pagesFromTo"] == "e01726178"


# --- „Nr zeszytu = 0” (Crossref: tryb ciągły) --------------------------------


@pytest.mark.parametrize(
    "wartosc,expected",
    [("0", None), (" 00 ", None), ("", None), (None, None), ("3", "3"), ("10", "10")],
)
def test_fd742_normalize_numer_zeszytu(wartosc, expected):
    assert normalize_numer_zeszytu(wartosc) == expected


@pytest.mark.django_db
def test_fd742_zeszyt_zero_nie_idzie_do_pbn(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    """Rekordy jak 9002/9013 na UAFM: „Nr zeszytu” = „0” z Crossrefu."""
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.nr_zeszytu = "0"
    praca.tom = "31"
    praca.informacje = ""
    praca.save()

    res = _json(praca)

    assert "issue" not in res
    assert "issue" not in res["journal"]
    assert res["volume"] == "31"


def test_fd742_crossref_issue_zero_pomijany_w_importerze():
    pub = publikacja_z_danych_crossref(
        {"title": ["T"], "issue": "0", "volume": "85", "DOI": "10.1/x"}
    )
    assert pub.issue is None
    assert pub.volume == "85"


@pytest.mark.django_db
def test_fd742_crossref_issue_zero_pomijany_w_porownaniu_admina():
    ret = convert_crossref_to_changeform_initial_data({"issue": "0"})
    assert ret["nr_zeszytu"] == ""
