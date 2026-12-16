"""FD 729: w instalacji z kilkoma uczelniami (federacja UAFM/Vizja/UZW) lista
„Ludzie spoza XLS” (odpięcia) proponowała zatrudnienia z jednostek INNYCH
uczelni niż uczelnia importu — np. import pracowników Vizji proponował
odpięcie 34 pracowników jednostki UAFM."""

import importlib

import pytest
from django.apps import apps
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Jednostka, Uczelnia
from import_pracownikow.models import ImportPracownikow, ImportPracownikowOdpiecie
from import_pracownikow.pipeline.analyze import _materializuj_odpiecia
from import_pracownikow.pipeline.integrate import _wykonaj_odpiecia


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


@pytest.mark.django_db
def test_kryterium_to_uczelnia_jednostki_powiazania_nie_autora(federacja, today):
    """Autor zatrudniony na obu uczelniach, z aktualną jednostką na INNEJ
    uczelni: jego powiązanie z jednostką uczelni importu jest na liście,
    a powiązanie z jednostką drugiej uczelni — nie."""
    vizja, uafm, aj_vizja, aj_uafm = federacja
    autor = aj_uafm.autor
    aj_autora_w_vizji = baker.make(
        Autor_Jednostka, autor=autor, jednostka=aj_vizja.jednostka
    )
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=aj_uafm.jednostka)
    imp = baker.make(ImportPracownikow, uczelnia=vizja)

    zbior = set(imp.autorzy_spoza_pliku_set(uczelnia=vizja, today=today))

    assert aj_autora_w_vizji in zbior
    assert aj_uafm not in zbior


@pytest.mark.django_db
def test_integracja_nie_wykonuje_starego_odpiecia_z_innej_uczelni(federacja):
    """Odpięcie zmaterializowane przed poprawką (albo zanim jednostka zmieniła
    uczelnię) i zaznaczone przez operatora NIE kończy zatrudnienia na innej
    uczelni przy zapisie osób."""
    vizja, _uafm, aj_vizja, aj_uafm = federacja
    imp = baker.make(
        ImportPracownikow, uczelnia=vizja, stan=ImportPracownikow.STAN_ZATWIERDZONY
    )
    for aj in (aj_vizja, aj_uafm):
        ImportPracownikowOdpiecie.objects.create(
            parent=imp, autor_jednostka=aj, zaznaczone=True
        )

    odpieto = _wykonaj_odpiecia(imp)

    aj_vizja.refresh_from_db()
    aj_uafm.refresh_from_db()
    assert aj_uafm.zakonczyl_prace is None
    assert aj_vizja.zakonczyl_prace is not None  # strażnik: swoje odpinamy
    assert odpieto == 1
    assert list(imp.odpiecia.values_list("autor_jednostka", flat=True)) == [aj_vizja.pk]


@pytest.mark.django_db
def test_migracja_usuwa_niewykonane_odpiecia_innych_uczelni(federacja):
    vizja, uafm, aj_vizja, aj_uafm = federacja
    imp = baker.make(ImportPracownikow, uczelnia=vizja)
    imp_bez_uczelni = baker.make(ImportPracownikow, uczelnia=None)
    zostaje = [
        ImportPracownikowOdpiecie.objects.create(parent=imp, autor_jednostka=aj_vizja),
        # wykonane — historia w audycie, nie ruszamy
        ImportPracownikowOdpiecie.objects.create(
            parent=imp, autor_jednostka=aj_uafm, zaznaczone=True, wykonane=True
        ),
        # import bez ustalonej uczelni — bez zmian
        ImportPracownikowOdpiecie.objects.create(
            parent=imp_bez_uczelni, autor_jednostka=aj_uafm
        ),
    ]
    usuwane = ImportPracownikowOdpiecie.objects.create(
        parent=imp, autor_jednostka=aj_uafm, zaznaczone=True
    )

    migracja = importlib.import_module(
        "import_pracownikow.migrations.0029_fd729_usun_odpiecia_innych_uczelni"
    )
    migracja.usun_odpiecia_innych_uczelni(apps, None)

    pozostale = set(ImportPracownikowOdpiecie.objects.values_list("pk", flat=True))
    assert pozostale == {o.pk for o in zostaje}
    assert usuwane.pk not in pozostale
