"""bin/ci/uaktualnij-czasy-testow.py: czasy testów z przebiegów CI."""

import importlib.util
import json
from pathlib import Path

import pytest

_KORZEN = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "uaktualnij_czasy_testow", _KORZEN / "bin" / "ci" / "uaktualnij-czasy-testow.py"
)
modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modul)


@pytest.fixture
def pliki(tmp_path):
    for nazwa, czasy in {
        "poprzednie": {"a.py::t": 1.0, "usuniety.py::t": 9.0},
        "shard0": {"a.py::t": 3.0},
        "shard1": {"nowy.py::t[ą]": 0.12345},
    }.items():
        (tmp_path / nazwa).write_text(json.dumps(czasy), encoding="utf-8")
    return tmp_path


def _uruchom(katalog, *zmierzone):
    return modul.main(
        ["--poprzednie", str(katalog / "poprzednie"), "--shardy", "2"]
        + ["--wynik", str(katalog / "wynik"), *(str(katalog / z) for z in zmierzone)]
    )


def test_usrednia_dodaje_nowe_i_usuwa_nieobecne(pliki):
    assert _uruchom(pliki, "shard0", "shard1") == 0
    assert json.loads((pliki / "wynik").read_text(encoding="utf-8")) == {
        "a.py::t": 2.0,
        "nowy.py::t[ą]": 0.123,
    }


def test_brak_czasow_z_jednego_sharda_jest_bledem(pliki, capsys):
    assert _uruchom(pliki, "shard0") == 1
    assert "shardów 2" in capsys.readouterr().err
    assert not (pliki / "wynik").exists()
