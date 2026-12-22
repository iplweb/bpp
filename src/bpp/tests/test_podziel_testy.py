"""bin/ci/podziel-testy.py: podział plików testowych między shardy CI."""

import importlib.util
from pathlib import Path

import pytest

_KORZEN = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "podziel_testy", _KORZEN / "bin" / "ci" / "podziel-testy.py"
)
modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modul)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\n"
        "testpaths = src\n"
        "python_files = tests.py test_*.py *_tests.py\n"
        "addopts =\n"
        "    # komentarz z 'apostrofem\n"
        "    --ignore=dist --ignore=src/stare/tests/\n"
        "    --reuse-db\n"
        "norecursedirs = src/media\n"
    )
    for plik in (
        "src/a/tests.py",
        "src/a/test_x.py",
        "src/a/y_tests.py",
        "src/a/conftest.py",
        "src/a/pomocnik.py",
        "src/stare/tests/test_stary.py",
        "src/media/test_wgrany.py",
        "test_poza_testpaths.py",
    ):
        sciezka = tmp_path / plik
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        sciezka.touch()
    return tmp_path


def test_znajdz_pliki_stosuje_reguly_z_pytest_ini(repo):
    assert modul.znajdz_pliki(repo) == [
        "src/a/test_x.py",
        "src/a/tests.py",
        "src/a/y_tests.py",
    ]


def test_podzial_prawdziwej_suity_jest_kompletny_i_rozlaczny():
    pliki = modul.znajdz_pliki(_KORZEN)
    assert Path(__file__).relative_to(_KORZEN).as_posix() in pliki

    grupy = modul.podziel(pliki, {}, 12)

    assert all(grupy)
    assert sorted(p for g in grupy for p in g) == pliki


def test_podzial_wyrownuje_czasy():
    czasy = {
        "a.py::t1": 6,
        "a.py::t2[x::y]": 4,
        "b.py::t": 6,
        "c.py::t": 4,
        "usuniety.py::t": 100,
    }

    assert modul.podziel(["a.py", "b.py", "c.py"], czasy, 2) == [
        ["a.py"],
        ["b.py", "c.py"],
    ]


def test_plik_bez_czasow_dostaje_wage_srednia():
    czasy = {"a.py::t": 10, "b.py::t": 2}

    # nowy.py waży 6: trafia do lżejszej grupy przed b.py.
    assert modul.podziel(["a.py", "b.py", "nowy.py"], czasy, 2) == [
        ["a.py"],
        ["b.py", "nowy.py"],
    ]


def test_sprawdz_wykrywa_plik_pominiety_w_podziale(capsys):
    wyjscie = "src/a/test_x.py::test_1\nsrc/b/test_nowy.py::test_2\n\n2 tests collected"

    assert modul.sprawdz(["src/a/test_x.py"], wyjscie) == 1
    assert "src/b/test_nowy.py" in capsys.readouterr().err
    assert modul.sprawdz(["src/a/test_x.py", "src/b/test_nowy.py"], wyjscie) == 0


def test_sprawdz_nie_przepuszcza_pustego_zbierania():
    assert modul.sprawdz(["src/a/test_x.py"], "no tests collected") == 1


def test_pusty_shard_jest_bledem(repo, capsys):
    """Pusta lista plików = pytest zebrałby całą suitę."""
    argumenty = ["--korzen", str(repo), "--shardy", "4", "--shard", "3"]

    assert modul.main(argumenty) == 1
    assert capsys.readouterr().out == ""
