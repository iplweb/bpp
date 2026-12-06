"""Uzupełnianie formularza zgłoszenia danymi z PDF (GROBID)."""

from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from import_common.grobid import GrobidError, parsuj_tei
from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL
from zglos_publikacje.pdf_metadane import KLUCZ_LICZNIKA, LIMIT_ODCZYTOW_NA_SESJE

URL = "zglos_publikacje:pdf-metadane"


@pytest.fixture
def grobid(settings):
    settings.GROBID_URL = "http://grobid:8070"
    settings.ZGLOS_CAPTCHA_ENABLED = False


@pytest.fixture(autouse=True)
def zalogowany(client, normal_django_user):
    """Odczyt PDF jest tylko dla zalogowanych — testy domyślnie logują."""
    client.force_login(normal_django_user)


@pytest.fixture(autouse=True)
def bez_sieci():
    """PBN bez konfiguracji, CrossRef nie zna DOI — żadnych zapytań do sieci."""
    with (
        patch(
            "importer_publikacji.providers.pbn._get_pbn_client",
            side_effect=ValueError("Brak konfiguracji PBN"),
        ),
        patch("importer_publikacji.zrodla._pobierz_z_crossref", return_value=None),
    ):
        yield


def _post(client, dane=PDF_BAJTY, nazwa="praca.pdf"):
    return client.post(
        reverse(URL), {"plik": SimpleUploadedFile(nazwa, dane, "application/pdf")}
    )


@pytest.mark.django_db
def test_zwraca_pola_formularza(grobid, client, uczelnia):
    with patch(
        "zglos_publikacje.pdf_metadane.metadane_z_pdf",
        return_value=parsuj_tei(TEI_ARTYKUL),
    ):
        res = _post(client)

    assert res.status_code == 200
    dane = res.json()
    assert dane["ok"]
    assert dane["pola"] == {
        "tytul_oryginalny": "Zastosowanie metod uczenia maszynowego w bibliometrii",
        "rok": 2023,
        "strona_www": "https://doi.org/10.1234/test.2023.001",
    }
    assert dane["autorzy"] == ["Jan Maria Kowalski", "Anna Nowak"]
    assert dane["autorzy_bpp"] == []
    assert dane["zrodla"] == []


@pytest.mark.django_db
def test_nic_nie_zapisuje(grobid, client, uczelnia, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    with patch("zglos_publikacje.pdf_metadane.metadane_z_pdf", return_value=None):
        res = _post(client)
    assert res.json() == {"ok": True, "pola": {}, "autorzy": []}
    assert not any(tmp_path.rglob("*"))


@pytest.mark.django_db
def test_nie_pdf(grobid, client, uczelnia):
    res = _post(client, dane=b"<html></html>", nazwa="strona.pdf")
    assert res.status_code == 400
    assert "nie jest plikiem PDF" in res.json()["blad"]


@pytest.mark.django_db
def test_blad_grobida(grobid, client, uczelnia):
    with patch(
        "zglos_publikacje.pdf_metadane.metadane_z_pdf",
        side_effect=GrobidError("GROBID zajęty"),
    ):
        res = _post(client)
    assert res.status_code == 502
    assert res.json() == {"ok": False, "blad": "GROBID zajęty"}


@pytest.mark.django_db
def test_bez_grobida_404(settings, client, uczelnia):
    settings.GROBID_URL = None
    assert _post(client).status_code == 404


@pytest.mark.django_db
def test_tylko_post(grobid, client, uczelnia):
    assert client.get(reverse(URL)).status_code == 405


@pytest.mark.django_db
def test_limit_na_sesje(grobid, client, uczelnia):
    sesja = client.session
    sesja[KLUCZ_LICZNIKA] = LIMIT_ODCZYTOW_NA_SESJE
    sesja.save()
    with patch("zglos_publikacje.pdf_metadane.metadane_z_pdf") as grobid_mock:
        res = _post(client)
    assert res.status_code == 429
    grobid_mock.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize("wymagaj_logowania", [True, False])
def test_anonim_nie_czyta_pdf(grobid, client, uczelnia, wymagaj_logowania):
    """Anonim nie dostaje odczytu PDF, także gdy uczelnia przyjmuje
    zgłoszenia bez logowania."""
    uczelnia.wymagaj_logowania_zglos_publikacje = wymagaj_logowania
    uczelnia.save()
    client.logout()
    with patch("zglos_publikacje.pdf_metadane.metadane_z_pdf") as grobid_mock:
        res = _post(client)
    assert res.status_code == 403
    assert "po zalogowaniu" in res.json()["blad"]
    grobid_mock.assert_not_called()


@pytest.mark.django_db
def test_krok_dane_ma_skrypt_tylko_z_grobidem(settings, uczelnia):
    from zglos_publikacje import views

    settings.GROBID_URL = None
    assert views.grobid_dostepny() is False
    settings.GROBID_URL = "http://grobid:8070"
    assert views.grobid_dostepny() is True


def _krok_dane(client):
    """Przejdź kreator do kroku „Dane o publikacji” i zwróć jego HTML."""
    url = reverse("zglos_publikacje:nowe_zgloszenie")
    pole = "zgloszenie__publikacji_wizard-current_step"
    client.get(url)
    client.post(url, {pole: "0", "0-rodzaj": "ARTYKUL"})
    res = client.post(url, {pole: "1", "1-forma_dostepu": "OTWARTY"})
    assert res.context["wizard"]["steps"].current == "2"
    return res.content.decode()


@pytest.mark.django_db
def test_krok_dane_bez_odczytu_pdf_dla_anonima(grobid, client, uczelnia):
    uczelnia.wymagaj_logowania_zglos_publikacje = False
    uczelnia.save()
    client.logout()
    assert reverse(URL) not in _krok_dane(client)


@pytest.mark.django_db
def test_krok_dane_z_odczytem_pdf_dla_zalogowanego(grobid, client, uczelnia):
    assert reverse(URL) in _krok_dane(client)
