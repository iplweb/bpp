"""Admin: zarządzanie plikami PDF przesłanymi do importera."""

import os
import time

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from model_bakery import baker

from import_common.tests.grobid_tei_przyklad import PDF_BAJTY
from importer_publikacji import pdf_storage
from importer_publikacji.models import ImportSession

URL = "admin:importer_publikacji_pliki_pdf"


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


def _plik(nazwa="praca.pdf", status=ImportSession.Status.FETCHED, dni_temu=0):
    klucz = pdf_storage.zapisz_pdf(
        SimpleUploadedFile(nazwa, PDF_BAJTY, "application/pdf")
    )
    if dni_temu:
        stary = time.time() - dni_temu * 86400
        os.utime(pdf_storage.sciezka_pdf(klucz), (stary, stary))
    if status is not None:
        baker.make(
            ImportSession,
            provider_name=pdf_storage.NAZWA_DOSTAWCY,
            identifier=klucz,
            status=status,
        )
    return klucz[:32]


def _istnieje(hex_):
    return pdf_storage.sciezka_pdf(f"{hex_}/x.pdf") is not None


@pytest.mark.django_db
def test_lista_i_przycisk_na_liscie_sesji(media, admin_client):
    _plik("Artykuł.pdf")
    _plik(status=None)

    lista = admin_client.get(
        reverse("admin:importer_publikacji_importsession_changelist")
    )
    assert reverse(URL) in lista.content.decode()

    tresc = admin_client.get(reverse(URL)).content.decode()
    assert "Artykuł.pdf" in tresc
    assert "Plików: 2" in tresc
    assert "brak sesji" in tresc


@pytest.mark.django_db
def test_pobieranie(media, admin_client):
    hex_ = _plik("Artykuł.pdf")
    res = admin_client.get(reverse(URL), {"pobierz": hex_})
    assert b"".join(res.streaming_content) == PDF_BAJTY
    assert "Artyku" in res["Content-Disposition"]

    assert admin_client.get(reverse(URL), {"pobierz": "../etc"}).status_code == 404


@pytest.mark.django_db
def test_kasuj_zaznaczone(media, admin_client):
    a, b = _plik(), _plik()
    admin_client.post(reverse(URL), {"akcja": "zaznaczone", "plik": [a, "zly/../x"]})
    assert not _istnieje(a)
    assert _istnieje(b)


@pytest.mark.django_db
def test_kasuj_starsze(media, admin_client):
    stary, nowy = _plik(dni_temu=40), _plik(dni_temu=5)
    admin_client.post(reverse(URL), {"akcja": "starsze", "dni": "30"})
    assert not _istnieje(stary)
    assert _istnieje(nowy)


@pytest.mark.django_db
def test_kasuj_zakonczone(media, admin_client):
    zakonczony = _plik(status=ImportSession.Status.COMPLETED)
    sierota = _plik(status=None)
    w_toku = _plik(status=ImportSession.Status.AUTHORS_MATCHED)
    admin_client.post(reverse(URL), {"akcja": "zakonczone"})
    assert not _istnieje(zakonczony)
    assert not _istnieje(sierota)
    assert _istnieje(w_toku)


@pytest.mark.django_db
def test_zla_liczba_dni_nic_nie_kasuje(media, admin_client):
    hex_ = _plik(dni_temu=40)
    admin_client.post(reverse(URL), {"akcja": "starsze", "dni": "abc"})
    assert _istnieje(hex_)


@pytest.mark.django_db
def test_bez_uprawnien(media, client, django_user_model):
    hex_ = _plik()
    user = baker.make(django_user_model, is_staff=True)
    client.force_login(user)
    assert client.get(reverse(URL)).status_code == 403
    assert client.post(reverse(URL), {"akcja": "zakonczone"}).status_code == 403
    assert _istnieje(hex_)


def test_brak_katalogu_to_pusta_lista(media):
    assert pdf_storage.lista_plikow() == []
