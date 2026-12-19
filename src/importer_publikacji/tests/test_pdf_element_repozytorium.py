"""Import z pliku PDF: plik trafia do utworzonego rekordu jako niejawny
element repozytorium (``bpp.pliki_repozytorium`` — ten sam helper co przy
dodawaniu pracy ze zgłoszenia)."""

import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from bpp.const import TRYB_DOSTEPU
from bpp.pliki_repozytorium import RODZAJ_PELNY_TEKST
from import_common.tests.grobid_tei_przyklad import PDF_BAJTY
from importer_publikacji import pdf_storage
from importer_publikacji.providers.pdf import NAZWA
from importer_publikacji.views.publikacja import (
    KLUCZ_PLIKOW,
    _create_publication,
    _resolve_jezyk,
)

from .test_fd512_laczenie_zrodel import _sesja


@pytest.fixture
def utworz_z_pdf(
    settings,
    tmp_path,
    importer_user,
    uczelnia,
    charaktery_formalne,
    jezyki,
    statusy_korekt,
    typy_kbn,
    zrodlo,
):
    from bpp.models import Charakter_Formalny, Typ_KBN

    settings.GROBID_URL = "http://grobid:8070"
    settings.MEDIA_ROOT = str(tmp_path)

    def _utworz(usun_plik=False):
        klucz = pdf_storage.zapisz_pdf(
            SimpleUploadedFile("Moja praca.pdf", PDF_BAJTY, "application/pdf")
        )
        if usun_plik:
            os.remove(pdf_storage.sciezka_pdf(klucz))
        sesja = _sesja(
            importer_user, uczelnia=uczelnia, provider=NAZWA, identifier=klucz
        )
        sesja.normalized_data = {"title": "Praca z PDF", "year": 2026}
        sesja.jezyk = _resolve_jezyk("pl")
        sesja.charakter_formalny = Charakter_Formalny.objects.first()
        sesja.typ_kbn = Typ_KBN.objects.first()
        sesja.zrodlo = zrodlo
        sesja.save()
        rekord = _create_publication(sesja)
        sesja.refresh_from_db()
        return sesja, rekord, klucz

    return _utworz


@pytest.mark.django_db
def test_import_z_pdf_dolacza_plik_do_rekordu(utworz_z_pdf):
    sesja, rekord, klucz = utworz_z_pdf()

    (el,) = rekord.elementy_repozytorium.all()
    assert el.nazwa_pliku == "Moja praca.pdf"
    assert el.rodzaj == RODZAJ_PELNY_TEKST
    assert el.tryb_dostepu == TRYB_DOSTEPU.NIEJAWNY.value
    assert el.plik.read() == PDF_BAJTY
    # Kopia — plik importera zostaje.
    assert pdf_storage.sciezka_pdf(klucz) is not None
    assert "Moja praca.pdf" in sesja.matched_data[KLUCZ_PLIKOW]["dolaczone"]


@pytest.mark.django_db
def test_import_z_pdf_bez_pliku_tworzy_rekord_z_komunikatem(utworz_z_pdf):
    sesja, rekord, _ = utworz_z_pdf(usun_plik=True)

    assert rekord.pk
    assert not rekord.elementy_repozytorium.exists()
    assert "Moja praca.pdf" in sesja.matched_data[KLUCZ_PLIKOW]["brakujace"]
