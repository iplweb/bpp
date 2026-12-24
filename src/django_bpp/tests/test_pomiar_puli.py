"""Pomiar czekania na połączenie z puli (``django_bpp.pomiar_puli``)."""

import threading
import time
from types import SimpleNamespace

import pytest
from django.core.cache.backends.locmem import LocMemCache
from django.db import connections
from psycopg_pool import ConnectionPool, PoolTimeout

from django_bpp import pomiar_puli
from django_bpp.pomiar_puli import MINUT_Z_RZEDU, PROG_MINUTY_MS, PomiarPuli

MINUTA = 1000


@pytest.fixture(autouse=True)
def pamiec(mocker):
    """Domyślny cache w testach niczego nie pamięta — potrzebny prawdziwy."""
    pamiec = LocMemCache("test-pomiar-puli", {})
    pamiec.clear()
    mocker.patch.object(pomiar_puli, "cache", pamiec)
    return pamiec


@pytest.fixture
def sentry(mocker):
    return mocker.patch.object(pomiar_puli.sentry_sdk, "capture_message")


@pytest.fixture
def linie(caplog):
    """Wpisy loggera pomiaru (ma ``propagate=False``, więc ``caplog`` wprost)."""
    pomiar_puli.logger.addHandler(caplog.handler)
    yield lambda: [r.getMessage() for r in caplog.records if r.levelname == "INFO"]
    pomiar_puli.logger.removeHandler(caplog.handler)


@pytest.fixture
def podstaw_pule(monkeypatch):
    def podstaw(pula):
        monkeypatch.setattr(
            type(connections["default"]), "_connection_pools", {"default": pula}
        )
        return pula

    return podstaw


class SztucznaPula:
    """Liczniki jak w ``ConnectionPool.get_stats()``: rosną, nie zerują się."""

    def __init__(self):
        self.stan = {
            "pool_size": 10,
            "pool_max": 10,
            "pool_available": 0,
            "requests_waiting": 3,
        }

    def dolicz(self, ms, czekalo=20, wszystkich=50, bledow=0):
        for klucz, ile in [
            ("requests_num", wszystkich),
            ("requests_queued", czekalo),
            ("requests_wait_ms", ms),
            ("requests_errors", bledow),
        ]:
            self.stan[klucz] = self.stan.get(klucz, 0) + ile

    def get_stats(self):
        return dict(self.stan)


@pytest.fixture
def prawdziwa_pula(django_db_setup, podstaw_pule):
    """Pula z jednym połączeniem do bazy testowej."""
    parametry = connections["default"].get_connection_params()
    with ConnectionPool(
        kwargs=parametry, min_size=1, max_size=1, timeout=10, open=True
    ) as pula:
        pula.wait()
        yield podstaw_pule(pula)


def test_prawdziwa_pula_bez_kolejki_milczy(prawdziwa_pula, linie, sentry):
    for _ in range(5):
        with prawdziwa_pula.connection():
            pass
    PomiarPuli().zmierz(MINUTA)
    assert linie() == []


def test_prawdziwa_pula_zajete_polaczenie(prawdziwa_pula, linie, sentry):
    """Jedyne połączenie jest zajęte: jedno żądanie czeka i dostaje je, drugie
    się nie doczekuje. Pomiar w trakcie nie staje w tej kolejce."""
    pomiar = PomiarPuli()

    def zadanie():
        with prawdziwa_pula.connection():
            pass

    with prawdziwa_pula.connection():
        watek = threading.Thread(target=zadanie)
        watek.start()
        with pytest.raises(PoolTimeout):
            prawdziwa_pula.getconn(timeout=0.3)
        przed = prawdziwa_pula.get_stats()["requests_num"]
        start = time.monotonic()
        pomiar.zmierz(MINUTA)
        assert time.monotonic() - start < 5
        assert prawdziwa_pula.get_stats()["requests_num"] == przed
    watek.join(10)

    assert len(linie()) == 1
    assert "2 z 3 pobrań czekało, łącznie 0,3 s, nie doczekało się 1" in linie()[0]
    assert "pula 1/1, wolnych 0" in linie()[0]

    # Czekanie pierwszego żądania skończyło się po pomiarze: wchodzi do
    # następnej linii, a policzone wcześniej już nie.
    pomiar.zmierz(MINUTA + 1)
    assert len(linie()) == 2
    assert "0 z 0 pobrań" in linie()[1]
    pomiar.zmierz(MINUTA + 2)
    assert len(linie()) == 2


def test_otwarcie_polaczenia_to_nie_kolejka(podstaw_pule, linie):
    podstaw_pule(SztucznaPula()).dolicz(ms=30, czekalo=2)
    PomiarPuli().zmierz(MINUTA)
    assert linie() == []


def test_puli_jeszcze_nie_ma(monkeypatch, linie):
    pule = {}
    monkeypatch.setattr(type(connections["default"]), "_connection_pools", pule)
    PomiarPuli().zmierz(MINUTA)
    assert linie() == []
    assert pule == {}


def _minuty(pomiar, pula, czasy, od=MINUTA):
    for i, ms in enumerate(czasy):
        pula.dolicz(ms=ms)
        pomiar.zmierz(od + i)


def test_ostrzezenie_po_kilku_minutach_z_rzedu_i_tylko_jedno(podstaw_pule, sentry):
    pula = podstaw_pule(SztucznaPula())
    pomiar = PomiarPuli()
    _minuty(pomiar, pula, [6000] * (MINUT_Z_RZEDU - 1))
    assert sentry.call_count == 0

    _minuty(pomiar, pula, [6000], od=MINUTA + MINUT_Z_RZEDU - 1)
    assert sentry.call_count == 1
    assert sentry.call_args.kwargs["level"] == "warning"
    tresc = sentry.call_args.args[0]
    assert "od 5 minut" in tresc
    assert "100 z 250 pobrań połączenia czekało łącznie 30,0 s" in tresc
    assert "DJANGO_BPP_DB_POOL_MAX_SIZE (teraz 10 na proces)" in tresc

    _minuty(pomiar, pula, [6000] * 3, od=MINUTA + MINUT_Z_RZEDU)
    assert sentry.call_count == 1


@pytest.mark.parametrize(
    "czasy",
    [
        [60_000, 60_000] + [0] * MINUT_Z_RZEDU,  # zator po restarcie
        [6000] * (MINUT_Z_RZEDU - 1) + [0] + [6000] * (MINUT_Z_RZEDU - 1),
        [PROG_MINUTY_MS - 1] * 2 * MINUT_Z_RZEDU,  # stale, ale poniżej progu
    ],
)
def test_bez_ostrzezenia(podstaw_pule, sentry, czasy):
    _minuty(PomiarPuli(), podstaw_pule(SztucznaPula()), czasy)
    assert sentry.call_count == 0


def test_minuty_sumuja_sie_miedzy_workerami(podstaw_pule, sentry):
    """Każdą minutę obsługuje inny worker (recykling), i to po dwa naraz,
    każdy z połową progu."""
    for i in range(MINUT_Z_RZEDU):
        assert sentry.call_count == 0
        for _ in range(2):
            pula = podstaw_pule(SztucznaPula())
            pula.dolicz(ms=PROG_MINUTY_MS // 2)
            PomiarPuli().zmierz(MINUTA + i)
    assert sentry.call_count == 1


def test_ostrzezenia_trafiaja_do_jednego_wpisu(podstaw_pule, mocker):
    """Treść ma zmienne liczby, więc grupowanie musi iść po stałym fingerprincie."""
    scope = mocker.MagicMock()
    mocker.patch.object(
        pomiar_puli, "sentry_sdk"
    ).new_scope.return_value.__enter__.return_value = scope
    _minuty(PomiarPuli(), podstaw_pule(SztucznaPula()), [6000] * MINUT_Z_RZEDU)
    assert scope.fingerprint == ["django_bpp.pomiar_puli"]


def test_watek_przezywa_blad_i_konczy_sie_na_sygnal(mocker):
    """Co „minutę” błąd; wątek mierzy dalej, a sygnał kończy go od razu."""
    # Zegar 0,05 s przed pełną minutą: pętla mierzy co 0,05 s.
    mocker.patch.object(
        pomiar_puli, "time", SimpleNamespace(time=lambda: 60 * MINUTA + 59.95)
    )
    pomiar = PomiarPuli()
    dwa_pomiary = threading.Event()
    minuty = []

    def zepsuty(minuta):
        minuty.append(minuta)
        if len(minuty) >= 2:
            dwa_pomiary.set()
        raise ConnectionError("cache nie odpowiada")

    pomiar.zmierz = zepsuty
    wyjatek = mocker.patch.object(pomiar_puli.logger, "exception")
    pomiar.start()
    assert dwa_pomiary.wait(10)
    pomiar.zatrzymaj()
    pomiar._watek.join(10)
    assert not pomiar._watek.is_alive()
    assert set(minuty) == {MINUTA}
    assert wyjatek.call_count == len(minuty)


def test_zatrzymanie_nie_czeka_na_watek_i_robi_ostatni_pomiar(mocker):
    pomiar = PomiarPuli()
    zaczal, pusc = threading.Event(), threading.Event()

    def wolny(minuta):
        zaczal.set()
        pusc.wait(10)

    pomiar.zmierz = wolny
    pomiar.start()
    start = time.monotonic()
    pomiar.zatrzymaj()
    assert time.monotonic() - start < 1
    assert zaczal.wait(10)
    assert pomiar._watek.is_alive()
    assert pomiar._watek.daemon
    pusc.set()
    pomiar._watek.join(10)
    assert not pomiar._watek.is_alive()


@pytest.mark.parametrize("pula", [None, {"max_size": 10}])
def test_uruchom_tylko_przy_wlaczonej_puli(settings, mocker, pula):
    mocker.patch.dict(settings.DATABASES["default"], {"OPTIONS": {"pool": pula}})
    start = mocker.patch.object(PomiarPuli, "start")
    pomiar = pomiar_puli.uruchom()
    assert (pomiar is not None) == (pula is not None)
    assert start.call_count == (1 if pula else 0)
