"""BPP-3V: ORCID-y z PDF-a (GROBID) porównane z Crossrefem.

GROBID łączy ikonki ORCID z nazwiskami po położeniu i w pracy MDPI
10.3390/genes17111449 dał ORCID Radosława Dziedzica także Ewelinie
Preizner-Rzucidło, której Crossref ORCID-u nie podaje."""

from types import SimpleNamespace

from importer_publikacji.zrodla import porownaj_orcidy, uzupelnij_autorow

DZIEDZIC = "0000-0003-0321-3557"


def _praca(*osoby):
    return SimpleNamespace(
        authors=[{"family": f, "given": g, "orcid": o} for f, g, o in osoby]
    )


def _pdf():
    return _praca(
        ("Czepiel", "Marcin", "0000-0003-4402-1738"),
        ("Dziedzic", "Radosław", DZIEDZIC),
        ("Preizner-Rzucidło", "Ewelina", DZIEDZIC),
    )


def _crossref():
    return _praca(
        ("Czepiel", "Marcin", "0000-0003-4402-1738"),
        ("Dziedzic", "Radosław", DZIEDZIC),
        ("Preizner-Rzucidło", "Ewelina", None),
    )


def test_pdf_cudzy_orcid_poprawiony_wedlug_crossrefu():
    pdf = _pdf()

    (r,) = porownaj_orcidy(pdf, _crossref(), popraw=True)

    assert r["pozycja"] == 3
    assert r["osoba"] == "Preizner-Rzucidło Ewelina"
    assert r["orcid_zrodla"] == DZIEDZIC
    assert r["orcid_drugiego"] == ""
    assert r["w_drugim_przy"] == "Dziedzic Radosław"
    assert r["poprawiono"]
    assert pdf.authors[2]["orcid"] == ""
    assert pdf.authors[1]["orcid"] == DZIEDZIC

    # Uzupełnianie po poprawce nie wraca do złego ORCID-u.
    uzupelnij_autorow(pdf, _crossref(), "CrossRef")
    assert pdf.authors[2]["orcid"] == ""


def test_bez_poprawiania_tylko_raport():
    pdf = _pdf()

    (r,) = porownaj_orcidy(pdf, _crossref())

    assert not r["poprawiono"]
    assert pdf.authors[2]["orcid"] == DZIEDZIC


def test_rozne_orcidy_tej_samej_osoby_zostaja_do_sprawdzenia():
    pdf = _praca(("Kowalski", "Jan", "0000-0001-0000-0001"))
    crossref = _praca(("Kowalski", "Jan", "0000-0002-0000-0002"))

    (r,) = porownaj_orcidy(pdf, crossref, popraw=True)

    assert r["orcid_drugiego"] == "0000-0002-0000-0002"
    assert not r["poprawiono"]
    assert pdf.authors[0]["orcid"] == "0000-0001-0000-0001"


def test_brak_orcidu_w_crossrefie_to_nie_rozbieznosc():
    pdf = _praca(("Kowalski", "Jan", "0000-0001-0000-0001"))
    crossref = _praca(("Kowalski", "Jan", None))

    assert porownaj_orcidy(pdf, crossref, popraw=True) == []


def test_tabela_rozbieznosci_na_kroku_zrodel():
    from django.template.loader import render_to_string

    session = SimpleNamespace(
        provider_name="Plik PDF",
        matched_data={},
        normalized_data={
            "zrodla_dodatkowe": [
                {
                    "zrodlo": "CrossRef",
                    "stan": "brak",
                    "rozbieznosci_orcid": porownaj_orcidy(
                        _pdf(), _crossref(), popraw=True
                    ),
                }
            ]
        },
    )

    html = render_to_string(
        "importer_publikacji/partials/_zrodla_danych.html", {"session": session}
    )

    assert "rozbieznosci-orcid" in html
    assert "ORCID w pliku PDF" in html
    assert "Preizner-Rzucidło Ewelina" in html
    assert "usunął ORCID" in html
