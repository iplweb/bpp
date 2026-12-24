"""Wspólne zachowanie singletonów statusu (``models/status.py``)."""

import pytest
from django.utils import timezone
from model_bakery import baker

from bpp.models import Uczelnia
from ewaluacja_common.models import OkresEwaluacji
from ewaluacja_optymalizacja.models import (
    StatusDisciplineSwapAnalysis,
    StatusOptymalizacjiBulk,
    StatusOptymalizacjiZOdpinaniem,
    StatusPrzegladarkaRecalc,
    StatusUnpinningAnalyzy,
)
from ewaluacja_optymalizacja.models.status import StatusOdpinaniaWszystkich

pytestmark = pytest.mark.django_db

# model → (dodatkowe argumenty ``rozpocznij``, komunikat po rozpoczęciu)
Z_ROZPOCZNIJ = [
    (StatusOptymalizacjiZOdpinaniem, (), "Rozpoczęto optymalizację z odpinaniem"),
    (
        StatusOptymalizacjiBulk,
        ("uczelnia", "okres"),
        "Rozpoczęto optymalizację całej ewaluacji",
    ),
    (StatusUnpinningAnalyzy, ("okres",), "Rozpoczęto analizę możliwości odpinania"),
    (
        StatusDisciplineSwapAnalysis,
        ("okres",),
        "Rozpoczęto analizę możliwości zamiany dyscyplin",
    ),
    (
        StatusPrzegladarkaRecalc,
        ("uczelnia", "okres", "punkty_przed"),
        "Rozpoczęto przeliczanie ewaluacji",
    ),
]
WSZYSTKIE = [wiersz[0] for wiersz in Z_ROZPOCZNIJ] + [StatusOdpinaniaWszystkich]


@pytest.fixture
def wartosci():
    okres, _ = OkresEwaluacji.objects.get_or_create(
        rok_od=2022, defaults={"rok_do": 2025}
    )
    return {
        "uczelnia": baker.make(Uczelnia),
        "okres": okres,
        "punkty_przed": {"1": 10.5},
    }


@pytest.mark.parametrize("model", WSZYSTKIE)
def test_singleton(model):
    assert model.get_or_create().pk == 1
    nowy = model(task_id="x")
    nowy.save()
    assert model.objects.get().task_id == "x"


@pytest.mark.parametrize("model", WSZYSTKIE)
def test_str(model):
    status = model()
    assert str(status) == "Brak uruchomionych zadań"
    status.data_zakonczenia = timezone.datetime(2025, 3, 4, 5, 6, 7)
    assert str(status) == "Zakończono: 2025-03-04 05:06:07"
    status.w_trakcie = True
    status.task_id = "abc"
    assert str(status) == "W trakcie (task_id: abc)"


@pytest.mark.parametrize("model,pola,komunikat", Z_ROZPOCZNIJ)
def test_rozpocznij_i_zakoncz(model, pola, komunikat, wartosci):
    status = model.get_or_create()
    model.objects.filter(pk=1).update(data_zakonczenia=timezone.now())

    status.rozpocznij("T1", **{pole: wartosci[pole] for pole in pola})

    for obj in (status, model.objects.get(pk=1)):
        assert obj.w_trakcie is True
        assert obj.task_id == "T1"
        assert obj.data_rozpoczecia is not None
        assert obj.data_zakonczenia is None
        assert obj.ostatni_komunikat == komunikat
        for pole in pola:
            assert getattr(obj, pole) == wartosci[pole]

    # Współbieżna zmiana pól spoza ``zakoncz`` musi przetrwać.
    rozpoczecie = timezone.now()
    model.objects.filter(pk=1).update(task_id="T2", data_rozpoczecia=rozpoczecie)
    status.zakoncz()

    fresh = model.objects.get(pk=1)
    assert fresh.w_trakcie is status.w_trakcie is False
    assert fresh.data_zakonczenia == status.data_zakonczenia
    assert fresh.data_zakonczenia is not None
    assert fresh.ostatni_komunikat == status.ostatni_komunikat == "Zakończono"
    assert fresh.task_id == "T2"
    assert fresh.data_rozpoczecia == rozpoczecie
    for pole in pola:
        assert getattr(fresh, pole) == wartosci[pole]

    status.zakoncz("Błąd")
    assert model.objects.get(pk=1).ostatni_komunikat == "Błąd"


def test_bulk_rozpocznij_kasuje_stary_zip(wartosci, settings, tmp_path):
    from django.core.files.base import ContentFile

    settings.MEDIA_ROOT = str(tmp_path)
    status = StatusOptymalizacjiBulk.get_or_create()
    status.plik_zip_wszystkie_xls.save("x.zip", ContentFile(b"zip"))
    assert [p for p in tmp_path.rglob("*") if p.is_file()]

    status.rozpocznij("T1", wartosci["uczelnia"])

    assert not [p for p in tmp_path.rglob("*") if p.is_file()]
    assert not status.plik_zip_wszystkie_xls
    assert not StatusOptymalizacjiBulk.objects.get(pk=1).plik_zip_wszystkie_xls
    assert status.okres is None


def test_odpinanie_wszystkich_nie_ma_rozpocznij_ani_zakoncz():
    """Ten status prowadzi wyłącznie bariera (``sprobuj_zajac_slot`` /
    ``zwolnij_slot``), która sprawdza właściciela slotu."""
    assert not hasattr(StatusOdpinaniaWszystkich, "rozpocznij")
    assert not hasattr(StatusOdpinaniaWszystkich, "zakoncz")
