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


def _typ(typ_ogolny, nazwa):
    return baker.make(
        "bpp.Typ_Odpowiedzialnosci",
        nazwa=nazwa,
        skrot=nazwa[:5],
        typ_ogolny=typ_ogolny,
    )


@pytest.mark.parametrize("authority", [False, True])
def test_redaktorzy_w_dc_contributor_editor(authority):
    from bpp import const

    autor = baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan")
    redaktor = baker.make("bpp.Autor", nazwisko="Nowak", imiona="Anna", orcid=ORCID)
    red_tl = baker.make("bpp.Autor", nazwisko="Lis", imiona="Ewa")
    rec = baker.make("bpp.Wydawnictwo_Zwarte", tytul_oryginalny="X", rok=2024)
    for nr, (kto, typ) in enumerate(
        [
            (redaktor, _typ(const.TO_REDAKTOR, "redaktor testowy")),
            (autor, _typ(const.TO_AUTOR, "autor testowy")),
            (red_tl, _typ(const.TO_REDAKTOR_TLUMACZENIA, "red. tłum. testowy")),
        ]
    ):
        baker.make(
            "bpp.Wydawnictwo_Zwarte_Autor",
            rekord=rec,
            autor=kto,
            typ_odpowiedzialnosci=typ,
            kolejnosc=nr,
        )
    from dspace_api.adapters.wydawnictwo_zwarte import (
        WydawnictwoZwarteDSpaceAdapter,
    )

    d = WydawnictwoZwarteDSpaceAdapter(
        rec, uczelnia=_uczelnia(authority)
    ).to_dspace_dict()
    assert [w["value"] for w in d["dc.contributor.author"]] == ["Kowalski, Jan"]
    assert [w["value"] for w in d["dc.contributor.editor"]] == [
        "Nowak, Anna",
        "Lis, Ewa",
    ]
    oczekiwane = f"bpp:{redaktor.pk}|orcid:{ORCID}" if authority else None
    assert d["dc.contributor.editor"][0]["authority"] == oczekiwane


def test_migracja_redaktorzy_jak_wylaczeni_autorzy():
    import importlib

    from django.apps import apps

    from dspace_api.models import Mapowanie_Pola_DSpace

    migracja = importlib.import_module(
        "dspace_api.migrations.0014_mapowanie_pola_dspace_redaktorzy"
    )
    wylaczona = _uczelnia(False)
    zmapowana = _uczelnia(False)
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=wylaczona, zrodlo="autorzy", pole_dspace="", wlaczone=False
    )
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=zmapowana, zrodlo="autorzy", pole_dspace="dc.creator"
    )
    migracja.redaktorzy_jak_wylaczeni_autorzy(apps, None)

    assert (
        Mapowanie_Pola_DSpace.objects.get(
            uczelnia=wylaczona, zrodlo="redaktorzy"
        ).wlaczone
        is False
    )
    # Uczelnia z własnym polem autorów — redaktorzy domyślnie (bez wiersza).
    assert not Mapowanie_Pola_DSpace.objects.filter(
        uczelnia=zmapowana, zrodlo="redaktorzy"
    ).exists()
