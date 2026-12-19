"""Ramka „Źródła danych” pokazuje tytuł pracy w drugim źródle."""

import pytest
from django.template.loader import render_to_string
from model_bakery import baker

from pbn_api.models import Publication

from .test_fd512_laczenie_zrodel import PRACA_PBN, _praca_pbn, _sesja


def _ramka(importer_user, tytul_pracy, **wpis):
    sesja = _sesja(importer_user)
    sesja.matched_data = {"pbn_mongo_id": PRACA_PBN}
    sesja.normalized_data = {
        "title": tytul_pracy,
        "zrodla_dodatkowe": [
            {"stan": "znaleziono", "po": "DOI", "identyfikator": PRACA_PBN, **wpis}
        ],
    }
    sesja.save()
    return render_to_string(
        "importer_publikacji/partials/_zrodla_danych.html", {"session": sesja}
    )


@pytest.mark.django_db
@pytest.mark.parametrize("zrodlo", ["PBN", "CrossRef"])
def test_ten_sam_tytul_bez_ostrzezenia(importer_user, zrodlo):
    """Różnice w wielkości liter i interpunkcji się nie liczą."""
    html = _ramka(importer_user, "Praca: o BPP", zrodlo=zrodlo, tytul="Praca o BPP.")
    assert f"Tytuł w {zrodlo}:" in html and "Praca o BPP." in html
    assert "inny-tytul-w-zrodle" not in html


@pytest.mark.django_db
def test_inny_tytul_ostrzega(importer_user):
    html = _ramka(importer_user, "Praca o BPP", zrodlo="PBN", tytul="Kino <izraelskie>")
    assert "inny-tytul-w-zrodle" in html
    assert "Kino &lt;izraelskie&gt;" in html and "Praca o BPP" in html


@pytest.mark.django_db
@pytest.mark.parametrize("zrodlo,ostrzega", [("PBN", True), ("CrossRef", False)])
def test_inny_tytul_w_pbn_mowi_co_grozi(importer_user, zrodlo, ostrzega):
    """Recenzja bezpieczeństwa: strona WWW może podać DOI cudzej pracy —
    redaktor musi wiedzieć, że rekord zostanie powiązany z tamtą pracą
    w PBN i jak temu zapobiec."""
    html = _ramka(importer_user, "Moja praca", zrodlo=zrodlo, tytul="Cudza praca")
    assert ("ostrzezenie-inna-praca-pbn" in html) is ostrzega
    if ostrzega:
        assert "usuń ten odpowiednik" in html


@pytest.mark.django_db
def test_starsza_sesja_bierze_tytul_z_lokalnej_kopii_pbn(importer_user):
    dane = _praca_pbn()
    baker.make(
        Publication, mongoId=PRACA_PBN, status="ACTIVE", versions=dane["versions"]
    )
    html = _ramka(importer_user, "Zupełnie co innego", zrodlo="PBN")
    assert dane["versions"][0]["object"]["title"] in html
    assert "inny-tytul-w-zrodle" in html


@pytest.mark.django_db
def test_bez_tytulu_nic_nie_pokazuje(importer_user):
    html = _ramka(importer_user, "Praca", zrodlo="PBN")
    assert "tytul-w-zrodle" not in html


@pytest.mark.parametrize(
    "a,b",
    [
        ("<i>Ceratonia siliqua</i>", "Ceratonia siliqua: Phytochemistry"),
        ("TRAFFIC MANAGEMENT &amp; NAVIGATION", "Traffic Management & Navigation"),
        ("H<sub>2</sub>O", "H2O"),
    ],
)
def test_znaczniki_i_encje_nie_sa_roznica(a, b):
    from importer_publikacji.zrodla import _ten_sam_tytul

    assert _ten_sam_tytul(a, b)


def test_znak_mniejszosci_nie_jest_znacznikiem():
    from importer_publikacji.zrodla import _ten_sam_tytul

    assert not _ten_sam_tytul("Wynik p < 0,05 a wiek > 60", "Wynik p 60")
