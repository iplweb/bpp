from unittest.mock import MagicMock, patch

import pytest
import requests

from import_common.grobid import (
    GrobidError,
    grobid_dostepny,
    metadane_z_pdf,
    parsuj_tei,
    wyglada_na_pdf,
)
from import_common.tests.grobid_tei_przyklad import (
    PDF_BAJTY,
    TEI_ARTYKUL,
    TEI_PUSTY,
)

GROBID = "http://grobid:8070"


def test_parsuj_tei_artykul():
    meta = parsuj_tei(TEI_ARTYKUL)

    assert meta.title == "Zastosowanie metod uczenia maszynowego w bibliometrii"
    assert [(o.family, o.given) for o in meta.authors] == [
        ("Kowalski", "Jan Maria"),
        ("Nowak", "Anna"),
    ]
    assert meta.authors[0].orcid == "0000-0001-2345-6789"
    assert meta.authors[0].afiliacje == ["Katedra Informatyki, Uniwersytet Testowy"]
    assert meta.doi == "10.1234/TEST.2023.001"
    assert meta.year == 2023
    assert meta.source_title == "Journal of Testing"
    assert meta.source_abbreviation == "J. Test."
    assert meta.issn == "1234-5678"
    assert meta.e_issn == "8765-4321"
    assert (meta.volume, meta.issue, meta.pages) == ("12", "3", "101-115")
    assert meta.publisher == "Wydawnictwo Testowe"
    assert meta.abstract == "Pierwszy akapit streszczenia.\n\nDrugi akapit."
    assert meta.keywords == ["bibliometria", "uczenie maszynowe"]
    assert meta.language == "en"


def test_parsuj_tei_pusty():
    meta = parsuj_tei(TEI_PUSTY)
    assert meta.pusty
    assert meta.year is None


def test_parsuj_tei_zly_xml():
    with pytest.raises(GrobidError):
        parsuj_tei("to nie jest xml")


def test_wyglada_na_pdf():
    assert wyglada_na_pdf(PDF_BAJTY)
    assert not wyglada_na_pdf(b"<html>")


def test_grobid_dostepny(settings):
    settings.GROBID_URL = None
    assert not grobid_dostepny()
    settings.GROBID_URL = GROBID
    assert grobid_dostepny()


def _odpowiedz(status, content=b""):
    res = MagicMock()
    res.status_code = status
    res.content = content
    res.text = content.decode() if isinstance(content, bytes) else content
    return res


def test_metadane_z_pdf_wysyla_plik_bez_konsolidacji(settings):
    settings.GROBID_URL = GROBID + "/"
    with patch(
        "bpp.util.bezpieczny_http._wyslij_post",
        return_value=_odpowiedz(200, TEI_ARTYKUL.encode()),
    ) as post:
        meta = metadane_z_pdf(PDF_BAJTY, "praca.pdf")

    assert meta.doi == "10.1234/TEST.2023.001"
    args, kwargs = post.call_args
    assert args[0] == GROBID + "/api/processHeaderDocument"
    assert kwargs["files"]["input"][0] == "praca.pdf"
    assert kwargs["data"] == {"consolidateHeader": "0"}


def test_metadane_z_pdf_204_brak_naglowka(settings):
    settings.GROBID_URL = GROBID
    with patch("bpp.util.bezpieczny_http._wyslij_post", return_value=_odpowiedz(204)):
        assert metadane_z_pdf(PDF_BAJTY) is None


def test_metadane_z_pdf_pusty_naglowek_to_none(settings):
    settings.GROBID_URL = GROBID
    with patch(
        "bpp.util.bezpieczny_http._wyslij_post",
        return_value=_odpowiedz(200, TEI_PUSTY.encode()),
    ):
        assert metadane_z_pdf(PDF_BAJTY) is None


@pytest.mark.parametrize("status,fragment", [(503, "zajęta"), (500, "HTTP 500")])
def test_metadane_z_pdf_bledy_http(settings, status, fragment):
    settings.GROBID_URL = GROBID
    with patch(
        "bpp.util.bezpieczny_http._wyslij_post", return_value=_odpowiedz(status, b"x")
    ):
        with pytest.raises(GrobidError, match=fragment):
            metadane_z_pdf(PDF_BAJTY)


@pytest.mark.parametrize(
    "wyjatek,fragment",
    [
        (requests.ConnectionError, "niedostępna"),
        (requests.Timeout, "na czas"),
    ],
)
def test_metadane_z_pdf_bledy_polaczenia(settings, wyjatek, fragment):
    settings.GROBID_URL = GROBID
    with patch("bpp.util.bezpieczny_http._wyslij_post", side_effect=wyjatek()):
        with pytest.raises(GrobidError, match=fragment):
            metadane_z_pdf(PDF_BAJTY)


def test_metadane_z_pdf_bez_konfiguracji(settings):
    settings.GROBID_URL = None
    with pytest.raises(GrobidError, match="nie jest włączony"):
        metadane_z_pdf(PDF_BAJTY)


def test_metadane_z_pdf_loguje_czas(settings):
    settings.GROBID_URL = GROBID
    with (
        patch(
            "bpp.util.bezpieczny_http._wyslij_post",
            return_value=_odpowiedz(200, TEI_ARTYKUL.encode()),
        ),
        patch("import_common.grobid.logger_czasow") as log,
    ):
        metadane_z_pdf(PDF_BAJTY, "praca.pdf")

    szablon, nazwa, _kb, status, czas = log.info.call_args.args
    assert "GROBID" in szablon
    assert (nazwa, status) == ("praca.pdf", 200)
    assert czas >= 0


def test_metadane_z_pdf_loguje_brak_odpowiedzi(settings):
    settings.GROBID_URL = GROBID
    with (
        patch("bpp.util.bezpieczny_http._wyslij_post", side_effect=requests.Timeout()),
        patch("import_common.grobid.logger_czasow") as log,
        pytest.raises(GrobidError),
    ):
        metadane_z_pdf(PDF_BAJTY, "praca.pdf")

    assert "brak odpowiedzi" in log.warning.call_args.args[0]


def test_parsuj_tei_zdublowany_orcid_zostaje_tylko_przy_pierwszej_osobie():
    """BPP-3V, grobidOrg/grobid#1695: GROBID dał ORCID Dziedzica także
    następnej osobie na liście (MDPI, 10.3390/genes17111449)."""
    tei = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc>
    <sourceDesc><biblStruct><analytic>
      <author><persName><forename>Radosław</forename><surname>Dziedzic</surname>
        </persName><idno type="ORCID">0000-0003-0321-355X</idno></author>
      <author><persName><forename>Ewelina</forename>
        <surname>Preizner-Rzucidło</surname></persName>
        <idno type="ORCID">0000-0003-0321-355x</idno></author>
      <author><persName><forename>Joanna</forename><surname>Kosałka</surname>
        </persName><idno type="ORCID">0000-0003-1013-2253</idno></author>
    </analytic></biblStruct></sourceDesc></fileDesc></teiHeader></TEI>"""

    autorzy = parsuj_tei(tei).authors

    assert [a.orcid for a in autorzy] == [
        "0000-0003-0321-355X",
        "",
        "0000-0003-1013-2253",
    ]
