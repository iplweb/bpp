"""FD 729: w instalacji z kilkoma uczelniami (federacja UAFM/Vizja/UZW) lista
„Ludzie spoza XLS” (odpięcia) proponowała zatrudnienia z jednostek INNYCH
uczelni niż uczelnia importu — np. import pracowników Vizji proponował
odpięcie 34 pracowników jednostki UAFM."""

import pytest
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Jednostka, Uczelnia
from import_pracownikow.models import ImportPracownikow
from import_pracownikow.pipeline.analyze import _materializuj_odpiecia


@pytest.fixture
def federacja(db):
    """Dwie uczelnie, w każdej jedna jednostka i jeden pracownik spoza pliku."""
    vizja = baker.make(Uczelnia, skrot="VIZJA")
    uafm = baker.make(Uczelnia, skrot="UAFM")
    j_vizja = baker.make(Jednostka, uczelnia=vizja, zarzadzaj_automatycznie=True)
    j_uafm = baker.make(Jednostka, uczelnia=uafm, zarzadzaj_automatycznie=True)
    aj_vizja = baker.make(
        Autor_Jednostka,
        autor=baker.make(Autor, aktualna_jednostka=j_vizja),
        jednostka=j_vizja,
    )
    aj_uafm = baker.make(
        Autor_Jednostka,
        autor=baker.make(Autor, aktualna_jednostka=j_uafm),
        jednostka=j_uafm,
    )
    return vizja, uafm, aj_vizja, aj_uafm


@pytest.mark.django_db
def test_odpiecia_tylko_z_jednostek_uczelni_importu(federacja, today):
    vizja, _uafm, aj_vizja, aj_uafm = federacja
    imp = baker.make(ImportPracownikow, uczelnia=vizja)

    zbior = set(imp.autorzy_spoza_pliku_set(uczelnia=vizja, today=today))

    assert aj_uafm not in zbior  # zatrudnienie na innej uczelni — nie ruszamy
    assert aj_vizja in zbior  # strażnik: pracownik uczelni importu spoza pliku


@pytest.mark.django_db
def test_materializacja_odpiec_bierze_uczelnie_importu(federacja):
    """Ścieżka produkcyjna: analiza tworzy wiersze odpięć dla uczelni importu."""
    vizja, _uafm, aj_vizja, aj_uafm = federacja
    imp = baker.make(ImportPracownikow, uczelnia=vizja)

    _materializuj_odpiecia(imp)

    assert set(imp.odpiecia.values_list("autor_jednostka", flat=True)) == {aj_vizja.pk}


@pytest.mark.django_db
def test_uczelnia_nieustalona_bez_zawezenia(federacja, today):
    """Strażnik: ``uczelnia=None`` (nieustalona) — zachowanie jak dotąd."""
    _vizja, _uafm, aj_vizja, aj_uafm = federacja
    imp = baker.make(ImportPracownikow)

    zbior = set(imp.autorzy_spoza_pliku_set(uczelnia=None, today=today))

    assert {aj_vizja, aj_uafm} <= zbior
