"""Wolne testy na początek porcji workerów xdist (``fixtures/kolejnosc_xdist``)."""

import json
from types import SimpleNamespace

import pytest

from fixtures import kolejnosc_xdist as kx


class _Test:
    """Atrapa ``pytest.Item`` — tyle, ile czyta hook."""

    def __init__(self, nodeid, transakcyjny=False):
        self.nodeid = nodeid
        self.fixturenames = ("transactional_db",) if transakcyjny else ("db",)
        self.cls = None

    def get_closest_marker(self, name):
        return None


def _config(tmp_path, czasy, worker=True):
    (tmp_path / ".test_durations").write_text(json.dumps(czasy))
    config = SimpleNamespace(rootpath=tmp_path)
    if worker:
        config.workerinput = {}
    return config


def _porcje(items, liczba_workerow):
    wynik, poz = [], 0
    for n in kx.porcje_worksteal(len(items), liczba_workerow):
        wynik.append([it.nodeid for it in items[poz : poz + n]])
        poz += n
    return wynik


def test_porcje_worksteal_jak_scheduler_xdist():
    # WorkStealingScheduling: len(pending) // pozostałe_workery, po kolei.
    assert kx.porcje_worksteal(10, 3) == [3, 3, 4]
    assert sum(kx.porcje_worksteal(17366, 24)) == 17366


def test_wolne_testy_trafiaja_na_poczatek_porcji(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTEST_XDIST_WORKER_COUNT", "3")
    items = [_Test(f"t{i}") for i in range(12)]
    czasy = {"t9": 20.0, "t10": 15.0, "t11": 10.0}

    kx.wolne_testy_najpierw(_config(tmp_path, czasy), items)

    porcje = _porcje(items, 3)
    assert [p[0] for p in porcje] == ["t9", "t10", "t11"]
    # Nic nie zginęło ani się nie zdublowało, reszta w kolejności zbierania.
    assert sorted(it.nodeid for it in items) == sorted(f"t{i}" for i in range(12))
    reszta = [n for p in porcje for n in p[1:]]
    assert reszta == [f"t{i}" for i in range(9)]


def test_najdluzszy_do_porcji_o_najmniejszej_sumie(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTEST_XDIST_WORKER_COUNT", "2")
    items = [_Test(f"t{i}") for i in range(8)]
    czasy = {"t0": 10.0, "t1": 6.0, "t2": 5.0}

    kx.wolne_testy_najpierw(_config(tmp_path, czasy), items)

    porcje = _porcje(items, 2)
    assert porcje[0][:1] == ["t0"]
    assert porcje[1][:2] == ["t1", "t2"]


def test_testow_transakcyjnych_nie_przesuwa(tmp_path, monkeypatch):
    # Sprzątanie testu transakcyjnego (TRUNCATE) zmiata słowniki seedowane
    # w bazie; pytest-django trzyma takie testy na końcu i tak ma zostać.
    monkeypatch.setenv("PYTEST_XDIST_WORKER_COUNT", "2")
    items = [_Test(f"t{i}") for i in range(5)] + [_Test("tx", transakcyjny=True)]
    przed = [it.nodeid for it in items]

    kx.wolne_testy_najpierw(_config(tmp_path, {"tx": 30.0}), items)

    assert [it.nodeid for it in items] == przed


@pytest.mark.parametrize("worker", [False, True])
def test_bez_zmian_poza_workerem_i_bez_pliku(tmp_path, monkeypatch, worker):
    monkeypatch.setenv("PYTEST_XDIST_WORKER_COUNT", "2")
    items = [_Test(f"t{i}") for i in range(6)]
    przed = [it.nodeid for it in items]
    config = _config(tmp_path, {"t5": 30.0}, worker=worker)
    if worker:
        (tmp_path / ".test_durations").unlink()

    kx.wolne_testy_najpierw(config, items)

    assert [it.nodeid for it in items] == przed
