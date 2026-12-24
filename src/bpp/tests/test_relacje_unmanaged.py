"""Modele ``managed = False`` muszą mieć w bazie tabelę albo widok.

Ten test na bazie z baseline łapie tylko przypadek, gdy relacja zniknęła
i baseline odświeżono po tym. Ścieżki aktualizacji (inna kolejność
migracji niż na świeżej bazie — GlitchTip BPP-3N) testy nie widzą; na nią
jest check ``bpp.W401`` i zgłoszenie po ``migrate`` na serwerze.
"""

from unittest import mock

import pytest
from django.apps import apps
from django.db import connection

from bpp.checks import W401_ID, relacje_modeli_unmanaged_check
from bpp.relacje_unmanaged import (
    _ostatnia_aplikacja_z_modelami,
    brakujace_relacje,
    zglos_braki_po_migracji,
)

WIDOK = "rozbieznosci_dyscyplin_rozbieznosciview"


def skasuj_widok():
    with connection.cursor() as cur:
        cur.execute(f"DROP VIEW {WIDOK}")


@pytest.mark.django_db
def test_kazdy_model_unmanaged_ma_relacje_w_bazie():
    assert brakujace_relacje() == []


@pytest.mark.django_db
def test_check_W401_bez_brakow():
    assert relacje_modeli_unmanaged_check(None, databases=["default"]) == []


def test_check_W401_bez_bazy_nic_nie_robi():
    assert relacje_modeli_unmanaged_check(None) == []


@pytest.mark.django_db
def test_check_W401_zglasza_brakujacy_widok():
    skasuj_widok()

    wynik = relacje_modeli_unmanaged_check(None, databases=["default"])

    assert [w.id for w in wynik] == [W401_ID]
    assert WIDOK in wynik[0].msg
    assert "rozbieznosci_dyscyplin.RozbieznosciView" in wynik[0].msg


@pytest.mark.django_db
def test_zgloszenie_po_migracji_przy_ostatniej_aplikacji():
    skasuj_widok()

    with mock.patch("bpp.zglaszanie_bledow.capture_message") as capture:
        zglos_braki_po_migracji(sender=_ostatnia_aplikacja_z_modelami())

    capture.assert_called_once()
    assert WIDOK in capture.call_args.args[0]
    assert capture.call_args.kwargs["level"] == "error"


@pytest.mark.django_db
def test_zgloszenie_po_migracji_czeka_na_ostatnia_aplikacje():
    skasuj_widok()

    with mock.patch("bpp.zglaszanie_bledow.capture_message") as capture:
        zglos_braki_po_migracji(sender=apps.get_app_config("bpp"))

    capture.assert_not_called()


@pytest.mark.django_db
def test_zgloszenie_po_migracji_cisza_gdy_wszystko_jest():
    with mock.patch("bpp.zglaszanie_bledow.capture_message") as capture:
        zglos_braki_po_migracji(sender=_ostatnia_aplikacja_z_modelami())

    capture.assert_not_called()
