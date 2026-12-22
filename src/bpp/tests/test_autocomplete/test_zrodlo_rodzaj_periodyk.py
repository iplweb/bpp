"""Rodzaj źródła „periodyk” pod nazwą zmienioną przez uczelnię (BPP-66)."""

import pytest
from django.urls import reverse

from bpp.models.zrodlo import Rodzaj_Zrodla, Zrodlo

NAZWA = "Polish Journal of Animal Welfare"


@pytest.fixture
def rodzaje_przemianowane(db):
    """Słownik jak w UP w Lublinie: te same identyfikatory, inne nazwy."""
    Rodzaj_Zrodla.objects.filter(
        nazwa__in=["periodyk", "źródło nieindeksowane"]
    ).exclude(pk__in=[0, 1]).delete()
    for pk, nazwa in [(0, "zr. nieindeksowane"), (1, "czasopismo")]:
        Rodzaj_Zrodla.objects.update_or_create(pk=pk, defaults={"nazwa": nazwa})


def _utworz(admin_client):
    return admin_client.post(
        reverse("bpp:admin-zrodlo-autocomplete"), {"text": NAZWA}
    )


def test_utworz_zrodlo_gdy_periodyk_przemianowany(admin_client, rodzaje_przemianowane):
    odp = _utworz(admin_client)

    assert odp.status_code == 200
    zrodlo = Zrodlo.objects.get(nazwa=NAZWA)
    assert odp.json()["id"] == str(zrodlo.pk)
    assert zrodlo.rodzaj.nazwa == "czasopismo"


def test_utworz_zrodlo_bez_rodzaju_periodyk_komunikat(
    admin_client, rodzaje_przemianowane
):
    Rodzaj_Zrodla.objects.filter(pk=Rodzaj_Zrodla.PK_PERIODYK).delete()

    odp = _utworz(admin_client)

    assert odp.status_code == 200
    assert "periodyk" in odp.json()["error"]
    assert not Zrodlo.objects.filter(nazwa=NAZWA).exists()


def test_nazwa_ma_pierwszenstwo_przed_identyfikatorem(rodzaje_przemianowane):
    po_nazwie = Rodzaj_Zrodla.objects.create(pk=1000, nazwa="periodyk")

    assert Rodzaj_Zrodla.periodyk() == po_nazwie


def test_import_pbn_zrodlo_zastepcze_gdy_rodzaj_przemianowany(rodzaje_przemianowane):
    """Artykuł z PBN bez czasopisma dostaje źródło zastępcze."""
    from pbn_integrator.importer.helpers import pobierz_lub_utworz_zrodlo

    zrodlo = pobierz_lub_utworz_zrodlo(None, client=None)

    assert zrodlo.rodzaj.nazwa == "zr. nieindeksowane"
