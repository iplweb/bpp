"""Identyfikatory autorów BPP/ORCID w polu ``authority`` eksportu do DSpace
(przełącznik ``Uczelnia.dspace_authority_autorow``, domyślnie wyłączony)."""

import pytest
from model_bakery import baker

from dspace_api.adapters.prace import PracaDoktorskaDSpaceAdapter
from dspace_api.adapters.wydawnictwo_ciagle import WydawnictwoCiagleDSpaceAdapter
from dspace_api.pola import authority_autora

pytestmark = pytest.mark.django_db

ORCID = "0000-0002-1825-009X"

#: Schowana strona autora wymaga też ukrycia w wyszukiwaniu i indeksie.
SCHOWANY = {
    "pokazuj_strone_autora": False,
    "pokazuj_w_wyszukiwaniu": False,
    "pokazuj_w_indeksie": False,
}


def _praca_z_autorami(*autorzy):
    rec = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="X", rok=2024)
    for nr, autor in enumerate(autorzy):
        baker.make(
            "bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, autor=autor, kolejnosc=nr
        )
    return rec


def _uczelnia(wlaczone):
    return baker.make("bpp.Uczelnia", dspace_authority_autorow=wlaczone)


def test_domyslnie_bez_authority():
    autor = baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan", orcid=ORCID)
    rec = _praca_z_autorami(autor)
    assert baker.prepare("bpp.Uczelnia").dspace_authority_autorow is False

    wpis = WydawnictwoCiagleDSpaceAdapter(rec, uczelnia=_uczelnia(False))
    wpis = wpis.to_dspace_dict()["dc.contributor.author"][0]
    assert wpis == {
        "value": "Kowalski, Jan",
        "language": None,
        "authority": None,
        "confidence": -1,
    }


def test_authority_z_id_i_orcid():
    z_orcid = baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan", orcid=ORCID)
    bez_orcid = baker.make("bpp.Autor", nazwisko="Nowak", imiona="Anna", orcid=None)
    rec = _praca_z_autorami(z_orcid, bez_orcid)

    d = WydawnictwoCiagleDSpaceAdapter(rec, uczelnia=_uczelnia(True)).to_dspace_dict()
    assert d["dc.contributor.author"] == [
        {
            "value": "Kowalski, Jan",
            "language": None,
            "authority": f"bpp:{z_orcid.pk}|orcid:{ORCID}",
            "confidence": 600,
        },
        {
            "value": "Nowak, Anna",
            "language": None,
            "authority": f"bpp:{bez_orcid.pk}",
            "confidence": 600,
        },
    ]
    # Inne pola bez zmian.
    assert d["dc.title"][0]["authority"] is None


def test_autor_ze_schowana_strona_bez_authority():
    autor = baker.make("bpp.Autor", nazwisko="Ukryty", imiona="Jan", **SCHOWANY)
    assert authority_autora(autor) is None
    rec = _praca_z_autorami(autor)
    wpis = WydawnictwoCiagleDSpaceAdapter(rec, uczelnia=_uczelnia(True))
    wpis = wpis.to_dspace_dict()["dc.contributor.author"][0]
    assert (wpis["authority"], wpis["confidence"]) == (None, -1)


def test_praca_doktorska_authority_autora():
    autor = baker.make("bpp.Autor", nazwisko="Nowak", imiona="Anna", orcid=ORCID)
    rec = baker.make(
        "bpp.Praca_Doktorska", tytul_oryginalny="Rozprawa", rok=2021, autor=autor
    )
    d = PracaDoktorskaDSpaceAdapter(rec, uczelnia=_uczelnia(True)).to_dspace_dict()
    assert d["dc.contributor.author"][0]["authority"] == (
        f"bpp:{autor.pk}|orcid:{ORCID}"
    )
