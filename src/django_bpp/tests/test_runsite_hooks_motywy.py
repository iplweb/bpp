"""Hook run-site przebudowujący motywy z konfiguratora wyglądu."""

import subprocess
from unittest.mock import patch

import pytest
from django.core.management import CommandError
from model_bakery import baker

from bpp import checks
from bpp.models import MotywWlasny
from django_bpp import runsite_hooks
from django_bpp.version import VERSION


@pytest.fixture
def plik_bledu(tmp_path, monkeypatch, settings):
    settings.DEBUG = True
    plik = tmp_path / ".run-site" / "blad-motywow.txt"
    monkeypatch.setattr(runsite_hooks, "PLIK_BLEDU_MOTYWOW", plik)
    return plik


@pytest.mark.django_db
def test_hook_przebudowuje_takze_motyw_z_biezacej_wersji(plik_bledu, uczelnia):
    motyw = baker.make(
        MotywWlasny, uczelnia=uczelnia, konfig={}, css="stary", wersja_bpp=VERSION
    )
    with patch("bpp.management.commands.odswiez_motywy.kompiluj", return_value="nowy"):
        runsite_hooks.odswiez_motywy({})

    motyw.refresh_from_db()
    assert motyw.css == "nowy"
    assert checks.nieodswiezone_motywy_check(None) == []


@pytest.mark.django_db
def test_hook_bez_motywow_nie_wola_kompilatora(plik_bledu):
    with patch("bpp.management.commands.odswiez_motywy.kompiluj") as kompiluj:
        runsite_hooks.odswiez_motywy({})

    kompiluj.assert_not_called()
    assert not plik_bledu.exists()


@pytest.mark.parametrize(
    "awaria",
    [CommandError("brak Node'a"), subprocess.TimeoutExpired("node", 120)],
)
def test_awaria_nie_przerywa_startu_ale_jest_widoczna(plik_bledu, awaria):
    with patch("django.core.management.call_command", side_effect=awaria):
        runsite_hooks.odswiez_motywy({})

    (ostrzezenie,) = checks.nieodswiezone_motywy_check(None)
    assert ostrzezenie.id == "bpp.W501"
    assert str(awaria) in ostrzezenie.msg

    # Kolejny, udany start kasuje ostrzeżenie.
    with patch("django.core.management.call_command"):
        runsite_hooks.odswiez_motywy({})
    assert checks.nieodswiezone_motywy_check(None) == []


def test_na_produkcji_check_milczy(plik_bledu, settings):
    plik_bledu.parent.mkdir()
    plik_bledu.write_text("blad", encoding="utf-8")
    settings.DEBUG = False

    assert checks.nieodswiezone_motywy_check(None) == []
