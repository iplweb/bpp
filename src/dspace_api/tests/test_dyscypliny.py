"""Dyscypliny rekordu w eksporcie DSpace (źródło ``dyscypliny``).

Wartości mają być dokładnie takie, jak zapisuje formularz DSpace ze
słownikiem kontrolowanym ``dyscypliny`` (dspace-iplweb) przy
``hierarchy.store``: „<dziedzina>::<dyscyplina>”.
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from model_bakery import baker

from import_common.normalization import normalize_kod_dyscypliny

DANE = Path(__file__).parent / "dane"
FIXTURE_PBN = (
    Path(__file__).parents[2]
    / "pbn_api"
    / "tests"
    / "fixture_test_get_disciplines.json"
)


def _slownik_z_xml():
    """Kopia ``dyscypliny.xml`` z dspace-iplweb → {kod POL-on: (dziedzina,
    dyscyplina)} oraz {id dziedziny: etykieta}."""
    korzen = ET.parse(DANE / "dyscypliny.xml").getroot()
    dziedziny = {}
    dyscypliny = {}
    for dziedzina in korzen.find("isComposedBy").findall("node"):
        dziedziny[dziedzina.get("id")] = dziedzina.get("label")
        for dyscyplina in dziedzina.find("isComposedBy").findall("node"):
            dyscypliny[dyscyplina.get("id")] = (
                dziedzina.get("id"),
                dyscyplina.get("label"),
            )
    return dziedziny, dyscypliny


def test_tabela_zgodna_ze_slownikiem_dspace():
    from dspace_api.dyscypliny import DYSCYPLINY_2022, DZIEDZINY_2022

    dziedziny, dyscypliny = _slownik_z_xml()
    assert len(dziedziny) == 10
    assert len(dyscypliny) == 55
    assert DZIEDZINY_2022 == dziedziny
    assert DYSCYPLINY_2022 == dyscypliny


def test_kody_bpp_zgodne_ze_slownikiem_pbn():
    """BPP trzyma kod dyscypliny PBN (``normalize_kod_dyscypliny``), a nie
    kod POL-on — tłumaczenie bierzemy ze słownika dyscyplin PBN ważnego od
    2022-11-11 (``code`` → ``polonCode``)."""
    from dspace_api.dyscypliny import DYSCYPLINY_2022, KOD_BPP_DO_POLON

    with open(FIXTURE_PBN, encoding="utf-8") as f:
        slowniki = json.load(f)
    (slownik_2022,) = [s for s in slowniki if s["validityDateFrom"] == "2022-11-11"]
    oczekiwane = {
        normalize_kod_dyscypliny(d["code"]): d["polonCode"]
        for d in slownik_2022["disciplines"]
        if d["polonCode"] in DYSCYPLINY_2022
    }
    # Słownik PBN ma jeszcze „ochronę dziedzictwa” (uchylona w 2023).
    assert len(oczekiwane) == 55
    for kod, polon in oczekiwane.items():
        assert KOD_BPP_DO_POLON[kod] == polon, kod
    # Każda dyscyplina klasyfikacji 2022 ma swój kod BPP.
    assert set(KOD_BPP_DO_POLON.values()) == set(DYSCYPLINY_2022)


@pytest.mark.parametrize(
    "kod,oczekiwana",
    [
        ("1.3", "Dziedzina nauk humanistycznych::historia"),
        ("2.10", "Dziedzina nauk inżynieryjno-technicznych::inżynieria bezpieczeństwa"),
        ("6.1", "Dziedzina nauk ścisłych i przyrodniczych::astronomia"),
        ("9.1", "Dziedzina nauk o rodzinie::nauki o rodzinie"),
        ("10.1", "Dziedzina nauk weterynaryjnych::weterynaria"),
        # Kody z 2022 r. dla dyscyplin o zmienionym zakresie (PBN 2021, 2061)
        (
            "2.21",
            "Dziedzina nauk inżynieryjno-technicznych::automatyka, elektronika, "
            "elektrotechnika i technologie kosmiczne",
        ),
        (
            "2.61",
            "Dziedzina nauk inżynieryjno-technicznych::inżynieria lądowa, "
            "geodezja i transport",
        ),
        # Dyscypliny z 2018 r., których kontynuacją jest dyscyplina z 2022 r.
        (
            "2.2",
            "Dziedzina nauk inżynieryjno-technicznych::automatyka, elektronika, "
            "elektrotechnika i technologie kosmiczne",
        ),
        (
            "2.6",
            "Dziedzina nauk inżynieryjno-technicznych::inżynieria lądowa, "
            "geodezja i transport",
        ),
        ("4.4", "Dziedzina nauk weterynaryjnych::weterynaria"),
        # Spoza klasyfikacji 2022
        ("2.11", None),
        ("7.99", None),
    ],
)
def test_wartosc_dspace_dla_kodu(kod, oczekiwana):
    from dspace_api.dyscypliny import wartosc_dspace

    assert wartosc_dspace(kod) == oczekiwana


def _dodaj_autora(rec, model, dyscyplina, kolejnosc, przypieta=True):
    autor = baker.make("bpp.Autor")
    if dyscyplina is not None:
        baker.make(
            "bpp.Autor_Dyscyplina",
            autor=autor,
            rok=rec.rok,
            dyscyplina_naukowa=dyscyplina,
        )
    baker.make(
        f"{model}_Autor",
        rekord=rec,
        autor=autor,
        kolejnosc=kolejnosc,
        dyscyplina_naukowa=dyscyplina,
        przypieta=przypieta,
    )


def _praca_z_autorami(model, kody):
    rec = baker.make(model, tytul_oryginalny="X", rok=2024)
    for n, kod in enumerate(kody):
        dyscyplina = baker.make(
            "bpp.Dyscyplina_Naukowa", kod=kod, nazwa=f"Nazwa w bazie {kod}"
        )
        _dodaj_autora(rec, model, dyscyplina, n)
    return rec


@pytest.mark.django_db
def test_ciagle_dwie_dyscypliny_pelna_sciezka_w_dc_subject():
    from dspace_api.adapters import adapter_for

    rec = _praca_z_autorami("bpp.Wydawnictwo_Ciagle", ["1.3", "2.10"])
    rec.slowa_kluczowe.add("słowo")

    d = adapter_for(rec).to_dspace_dict()

    assert [w["value"] for w in d["dc.subject"]] == [
        "słowo",
        "Dziedzina nauk humanistycznych::historia",
        "Dziedzina nauk inżynieryjno-technicznych::inżynieria bezpieczeństwa",
    ]
    wpis = d["dc.subject"][1]
    assert wpis["authority"] is None
    assert wpis["confidence"] == -1


@pytest.mark.django_db
def test_zwarte_duplikaty_usuniete_i_spoza_klasyfikacji_pominiete():
    from dspace_api.adapters import adapter_for

    model = "bpp.Wydawnictwo_Zwarte"
    rec = baker.make(model, tytul_oryginalny="X", rok=2024)
    historia = baker.make("bpp.Dyscyplina_Naukowa", kod="1.3", nazwa="historia")
    ochrona = baker.make(
        "bpp.Dyscyplina_Naukowa",
        kod="2.11",
        nazwa="ochrona dziedzictwa i konserwacja zabytków",
    )
    _dodaj_autora(rec, model, historia, 0)
    _dodaj_autora(rec, model, ochrona, 1)
    _dodaj_autora(rec, model, historia, 2)
    _dodaj_autora(rec, model, None, 3)

    assert adapter_for(rec).wartosci()["dyscypliny"] == [
        "Dziedzina nauk humanistycznych::historia"
    ]


@pytest.mark.django_db
def test_dyscyplina_odpieta_nie_jest_wysylana():
    from dspace_api.adapters import adapter_for

    model = "bpp.Wydawnictwo_Ciagle"
    rec = baker.make(model, tytul_oryginalny="X", rok=2024)
    historia = baker.make("bpp.Dyscyplina_Naukowa", kod="1.3", nazwa="historia")
    _dodaj_autora(rec, model, historia, 0, przypieta=False)

    assert adapter_for(rec).wartosci()["dyscypliny"] == []


@pytest.mark.django_db
def test_patent_dyscypliny():
    from dspace_api.adapters import adapter_for

    rec = _praca_z_autorami("bpp.Patent", ["2.10"])

    assert adapter_for(rec).wartosci()["dyscypliny"] == [
        "Dziedzina nauk inżynieryjno-technicznych::inżynieria bezpieczeństwa"
    ]


@pytest.mark.django_db
def test_dyscypliny_wylaczone_w_mapowaniu():
    from dspace_api.adapters import adapter_for
    from dspace_api.models import Mapowanie_Pola_DSpace
    from dspace_api.pola import mapowanie_pol_dla

    uczelnia = baker.make("bpp.Uczelnia")
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=uczelnia, zrodlo="dyscypliny", pole_dspace="", wlaczone=False
    )
    rec = _praca_z_autorami("bpp.Wydawnictwo_Ciagle", ["1.3"])

    d = adapter_for(rec).to_dspace_dict(mapowanie_pol_dla(uczelnia))

    assert "dc.subject" not in d


def test_dyscypliny_domyslnie_w_dc_subject():
    from dspace_api.pola import DOMYSLNE_POLA, DOMYSLNE_TYLKO_Z_REJESTRU

    assert DOMYSLNE_POLA["dyscypliny"] == "dc.subject"
    assert "dyscypliny" not in DOMYSLNE_TYLKO_Z_REJESTRU
