"""Dostawca „Plik PDF” (GROBID) w importerze publikacji."""

from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from import_common.grobid import GrobidError, parsuj_tei
from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL
from importer_publikacji import pdf_storage
from importer_publikacji.models import ImportSession
from importer_publikacji.providers import (
    get_all_providers,
    get_available_providers,
    get_provider,
)
from importer_publikacji.providers.pdf import NAZWA

GROBID = "http://grobid:8070"


@pytest.fixture
def grobid_wlaczony(settings, tmp_path):
    settings.GROBID_URL = GROBID
    settings.MEDIA_ROOT = str(tmp_path)


def _pdf(nazwa="praca.pdf", dane=PDF_BAJTY):
    return SimpleUploadedFile(nazwa, dane, content_type="application/pdf")


def test_dostawca_ukryty_bez_grobida(settings):
    settings.GROBID_URL = None
    assert NAZWA not in get_available_providers()
    # Filtr listy sesji nadal go zna — sesje sprzed wyłączenia usługi.
    assert NAZWA in get_all_providers()


def test_dostawca_widoczny_z_grobidem(grobid_wlaczony):
    assert NAZWA in get_available_providers()


def test_klucz_pliku_nie_wskazuje_cudzej_sciezki(grobid_wlaczony):
    klucz = pdf_storage.zapisz_pdf(_pdf("../../etc/Moja praca.pdf"))
    assert pdf_storage.nazwa_z_klucza(klucz) == "Moja praca.pdf"
    assert pdf_storage.sciezka_pdf(klucz).startswith(pdf_storage.katalog_pdf())

    provider = get_provider(NAZWA)
    assert provider.validate_identifier(klucz) == klucz
    for zly in ("../../etc/passwd", "abc/praca.pdf", "0" * 32 + "/a/b.pdf", ""):
        assert provider.validate_identifier(zly) is None
        assert pdf_storage.sciezka_pdf(zly) is None


def test_fetch_mapuje_metadane(grobid_wlaczony):
    klucz = pdf_storage.zapisz_pdf(_pdf())
    with patch(
        "importer_publikacji.providers.pdf.metadane_z_pdf",
        return_value=parsuj_tei(TEI_ARTYKUL),
    ) as grobid:
        wynik = get_provider(NAZWA).fetch(klucz)

    assert grobid.call_args.args == (PDF_BAJTY, "praca.pdf")
    assert wynik.title == "Zastosowanie metod uczenia maszynowego w bibliometrii"
    assert wynik.doi == "10.1234/test.2023.001"
    assert wynik.year == 2023
    assert wynik.authors[0]["family"] == "Kowalski"
    assert wynik.authors[0]["orcid"] == "0000-0001-2345-6789"
    assert wynik.source_title == "Journal of Testing"
    assert wynik.publication_type == "journal-article"
    assert wynik.pages == "101-115"
    assert wynik.keywords == ["bibliometria", "uczenie maszynowe"]


def test_fetch_blad_grobida_to_komunikat(grobid_wlaczony):
    klucz = pdf_storage.zapisz_pdf(_pdf())
    provider = get_provider(NAZWA)
    with patch(
        "importer_publikacji.providers.pdf.metadane_z_pdf",
        side_effect=GrobidError("GROBID zajęty"),
    ):
        assert provider.fetch(klucz) is None
    assert provider.komunikat_braku == "GROBID zajęty"


def test_fetch_bez_tytulu(grobid_wlaczony):
    klucz = pdf_storage.zapisz_pdf(_pdf("skan.pdf"))
    provider = get_provider(NAZWA)
    with patch("importer_publikacji.providers.pdf.metadane_z_pdf", return_value=None):
        assert provider.fetch(klucz) is None
    assert "skan.pdf" in provider.komunikat_braku


def test_fetch_brak_pliku(grobid_wlaczony):
    provider = get_provider(NAZWA)
    assert provider.fetch("0" * 32 + "/praca.pdf") is None
    assert "ponownie" in provider.komunikat_braku


@pytest.mark.django_db
def test_widok_fetch_zapisuje_plik_i_startuje_sesje(grobid_wlaczony, importer_client):
    with patch(
        "importer_publikacji.views.wizard.pobieranie.fetch_session_task"
    ) as task:
        res = importer_client.post(
            reverse("importer_publikacji:fetch"),
            {"provider": NAZWA, "plik": _pdf("Artykuł.pdf")},
            HTTP_HX_REQUEST="true",
        )

    session = ImportSession.objects.get(provider_name=NAZWA)
    assert res["HX-Redirect"].endswith(
        reverse("importer_publikacji:task-status", kwargs={"session_id": session.pk})
    )
    assert session.identifier.endswith("/Artykuł.pdf")
    with open(pdf_storage.sciezka_pdf(session.identifier), "rb") as f:
        assert f.read() == PDF_BAJTY
    task.apply_async.assert_called_once()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dane,komunikat",
    [(None, "Wybierz plik PDF"), (b"<html>nie pdf</html>", "nie jest plikiem PDF")],
)
def test_widok_fetch_odrzuca_zly_plik(
    grobid_wlaczony, importer_client, dane, komunikat
):
    post = {"provider": NAZWA}
    if dane is not None:
        post["plik"] = _pdf("strona.pdf", dane)
    res = importer_client.post(reverse("importer_publikacji:fetch"), post)

    assert res.status_code == 200
    assert komunikat in res.content.decode()
    assert not ImportSession.objects.exists()


@pytest.mark.django_db
def test_widok_fetch_bez_grobida_odrzuca_dostawce(settings, importer_client):
    settings.GROBID_URL = None
    res = importer_client.post(
        reverse("importer_publikacji:fetch"), {"provider": NAZWA, "plik": _pdf()}
    )
    assert res.status_code == 200
    assert not ImportSession.objects.exists()


@pytest.mark.django_db
def test_strona_glowna_upuszczanie_pdf(settings, importer_client):
    url = reverse("importer_publikacji:index")

    settings.GROBID_URL = None
    tresc = importer_client.get(url).content.decode()
    assert "importer-pdf-drop-form" not in tresc
    assert f'data-provider="{NAZWA}"' not in tresc
    assert "importer-podpowiedz-pdf" not in tresc

    settings.GROBID_URL = GROBID
    tresc = importer_client.get(url).content.decode()
    assert "importer-pdf-drop-form" in tresc
    assert "pdf_drop_importer" in tresc
    assert f'data-provider="{NAZWA}"' in tresc
    # O przeciąganiu mówi nagłówek strony, kafelek ma krótką nazwę i opis.
    assert "importer-podpowiedz-pdf" in tresc
    assert "Przeciągnij go na to okno" in tresc
    assert get_provider(NAZWA).choice_label == "Plik PDF"
    assert "upuścić" not in get_provider(NAZWA).landing_caption


@pytest.mark.django_db
def test_formularz_kroku_1_dla_pdf(grobid_wlaczony, importer_client):
    res = importer_client.get(reverse("importer_publikacji:index"), {"provider": NAZWA})
    tresc = res.content.decode()
    assert 'hx-encoding="multipart/form-data"' in tresc
    assert 'type="file" name="plik"' in tresc


@pytest.mark.django_db
def test_zadanie_fetch_end_to_end(grobid_wlaczony, importer_client):
    """Celery w testach działa synchronicznie: upload → GROBID → sesja FETCHED."""
    with patch(
        "importer_publikacji.providers.pdf.metadane_z_pdf",
        return_value=parsuj_tei(TEI_ARTYKUL),
    ):
        importer_client.post(
            reverse("importer_publikacji:fetch"),
            {"provider": NAZWA, "plik": _pdf()},
            HTTP_HX_REQUEST="true",
        )

    session = ImportSession.objects.get(provider_name=NAZWA)
    assert session.status == ImportSession.Status.FETCHED, session.last_error_message
    assert session.normalized_data["title"].startswith("Zastosowanie metod")
    assert session.normalized_data["doi"] == "10.1234/test.2023.001"
