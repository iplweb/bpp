"""``POST /api/v1/redakcja/pdf/`` — metadane z PDF-a (GROBID) + dopasowanie."""

import base64
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from import_common.grobid import GrobidError, parsuj_tei
from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL

URL = "/api/v1/redakcja/pdf/"
GROBID = "http://grobid:8070"
METADANE = "api_v1.redakcja.pdf.metadane_z_pdf"


@pytest.fixture
def redakcja_wlaczona(uczelnia):
    uczelnia.api_v1_redakcja = True
    uczelnia.save()
    return uczelnia


@pytest.fixture
def grobid(settings):
    settings.GROBID_URL = GROBID


def _base64(client, dane=PDF_BAJTY, **reszta):
    return client.post(
        URL,
        {"plik_base64": base64.b64encode(dane).decode(), "nazwa_pliku": "a.pdf"}
        | reszta,
        content_type="application/json",
    )


@pytest.mark.django_db
def test_metadane_i_dopasowanie(
    admin_client, redakcja_wlaczona, grobid, autor_jan_kowalski
):
    with patch(METADANE, return_value=parsuj_tei(TEI_ARTYKUL)) as grobid_mock:
        res = _base64(admin_client)
    assert res.status_code == 200, res.content
    wynik = res.json()
    grobid_mock.assert_called_once_with(PDF_BAJTY, "a.pdf")

    assert wynik["rozpoznano"] is True
    dane = wynik["dane"]
    assert dane["tytul_oryginalny"].startswith("Zastosowanie metod uczenia")
    assert dane["rok"] == 2023
    assert dane["doi"] == "10.1234/TEST.2023.001"
    assert wynik["zrodlo"]["issn"] == "1234-5678"
    assert wynik["zrodlo"]["e_issn"] == "8765-4321"
    assert wynik["jezyk"] == "en"
    kowalski = wynik["autorzy"][0]
    assert kowalski["nazwisko"] == "Kowalski"
    assert kowalski["orcid"] == "0000-0001-2345-6789"
    assert "Uniwersytet Testowy" in kowalski["afiliacje"][0]

    dopasowanie = wynik["dopasowanie"]
    assert [a["nazwisko"] for a in dopasowanie["autorzy"]] == ["Kowalski", "Nowak"]
    assert "zrodlo" in dopasowanie
    assert dopasowanie["mozliwe_duplikaty"] == []


@pytest.mark.django_db
def test_multipart_bez_dopasowania(admin_client, redakcja_wlaczona, grobid):
    plik = SimpleUploadedFile("praca.pdf", PDF_BAJTY, content_type="application/pdf")
    with patch(METADANE, return_value=parsuj_tei(TEI_ARTYKUL)):
        res = admin_client.post(URL, {"plik": plik, "dopasuj": "false"})
    assert res.status_code == 200, res.content
    assert "dopasowanie" not in res.json()
    assert res.json()["dane"]["rok"] == 2023


@pytest.mark.django_db
def test_nierozpoznany_naglowek(admin_client, redakcja_wlaczona, grobid):
    with patch(METADANE, return_value=None):
        res = _base64(admin_client)
    assert res.status_code == 200
    assert res.json()["rozpoznano"] is False
    assert res.json()["ostrzezenia"]


@pytest.mark.django_db
def test_bez_grobida_czytelny_blad(admin_client, redakcja_wlaczona, settings):
    settings.GROBID_URL = None
    with patch(METADANE) as grobid_mock:
        res = _base64(admin_client)
    assert res.status_code == 400
    assert "GROBID" in res.json()["bledy"][0]
    grobid_mock.assert_not_called()


@pytest.mark.django_db
def test_blad_grobida_wraca_do_modelu(admin_client, redakcja_wlaczona, grobid):
    with patch(METADANE, side_effect=GrobidError("GROBID jest zajęty.")):
        res = _base64(admin_client)
    assert res.status_code == 400
    assert res.json()["bledy"] == ["GROBID jest zajęty."]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dane,komunikat", [(b"<html>nie pdf</html>", "nie jest plik PDF"), (b"", "")]
)
def test_odrzuca_nie_pdf(admin_client, redakcja_wlaczona, grobid, dane, komunikat):
    with patch(METADANE) as grobid_mock:
        res = _base64(admin_client, dane=dane)
    assert res.status_code == 400
    assert komunikat in res.json()["bledy"][0]
    grobid_mock.assert_not_called()


@pytest.mark.django_db
def test_anonim_nie_analizuje(client, redakcja_wlaczona, grobid):
    """GROBID jest kosztowny — tylko dla redaktorów, jak reszta redakcji."""
    with patch(METADANE) as grobid_mock:
        res = _base64(client)
    assert res.status_code in (401, 403)
    grobid_mock.assert_not_called()


@pytest.mark.django_db
def test_wylaczona_redakcja_ukrywa_endpoint(admin_client, uczelnia, grobid):
    uczelnia.api_v1_redakcja = False
    uczelnia.save()
    with patch(METADANE) as grobid_mock:
        res = _base64(admin_client)
    assert res.status_code == 404
    grobid_mock.assert_not_called()
