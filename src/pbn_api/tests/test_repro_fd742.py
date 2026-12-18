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
"""

import pytest
from model_bakery import baker

from bpp.models import wez_zakres_stron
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
def test_fd742_numer_czasopisma_z_pola_informacje(
    pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina,
):
    """Starsze rekordy mają tom i numer tylko w polu „Informacje”."""
    praca = pbn_wydawnictwo_ciagle_z_autorem_z_dyscyplina
    praca.nr_zeszytu = ""
    praca.tom = ""
    praca.informacje = "2020 vol. 7 nr 4"
    praca.save()

    res = _json(praca)

    assert res["journal"]["issue"] == {
        "number": "4",
        "volume": "7",
        "year": str(praca.rok),
    }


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
        ("e123-e130", "e123-e130"),
        # Strażnicy — zachowanie bez zmian:
        ("123", "123"),
        ("123-130", "123-130"),
        ("s. e27-e53", "e27-e53"),
        ("s. 132-153.", "132-153"),
        ("tia", None),
    ],
)
def test_fd742_numer_artykulu_w_szczegolach(szczegoly, expected):
    assert wez_zakres_stron(szczegoly) == expected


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
