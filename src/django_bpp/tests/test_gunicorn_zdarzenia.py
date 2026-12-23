"""Komunikaty „przyjmuje połączenia” / „wyłącza się” z gunicorn_conf.py.

Uruchamia PRAWDZIWEGO gunicorna z naszym configiem i małą aplikacją ASGI;
``bpp.zdarzenia_serwera`` jest podmienione modułem, który pisze do pliku.
"""

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

CONF_PATH = (
    Path(__file__).resolve().parents[3] / "docker" / "appserver" / "gunicorn_conf.py"
)

# Odpowiedź to PID workera — po nim widać recykling.
APLIKACJA = """
import os

async def application(scope, receive, send):
    if scope["type"] != "http":
        raise RuntimeError("tylko http")
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": str(os.getpid()).encode()})
"""

ATRAPA = """
import os
PRZYJMUJE_POLACZENIA = "przyjmuje"
WYLACZA_SIE = "wylacza"

def zglos(komunikat):
    with open(os.environ["PLIK_ZDARZEN"], "a") as f:
        f.write(komunikat + "\\n")
"""

ATRAPA_POMIARU = """
import os

def _zapisz(co):
    with open(os.environ["PLIK_POMIARU"], "a") as f:
        f.write(f"{co}:{os.getpid()}\\n")

class Pomiar:
    def zatrzymaj(self):
        _zapisz("stop")

def uruchom():
    if os.environ.get("ZEPSUTY_POMIAR"):
        raise RuntimeError("zepsuty pomiar")
    _zapisz("start")
    return Pomiar()
"""


def _wolny_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _czekaj(warunek, limit=20):
    koniec = time.monotonic() + limit
    while time.monotonic() < koniec:
        if warunek():
            return
        time.sleep(0.1)
    raise AssertionError("warunek niespełniony w limicie czasu")


def _pid_workera(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return int(r.read())
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return None  # jeszcze nie wstał albo właśnie recykluje workera


@pytest.fixture
def serwer(tmp_path):
    (tmp_path / "aplikacja.py").write_text(APLIKACJA)
    pakiet = tmp_path / "bpp"
    pakiet.mkdir()
    (pakiet / "__init__.py").write_text("")
    (pakiet / "zdarzenia_serwera.py").write_text(ATRAPA)
    pakiet = tmp_path / "django_bpp"
    pakiet.mkdir()
    (pakiet / "__init__.py").write_text("")
    (pakiet / "pomiar_puli.py").write_text(ATRAPA_POMIARU)
    plik = tmp_path / "zdarzenia.txt"
    procesy = []

    def uruchom(**env):
        port = _wolny_port()
        proces = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "aplikacja:application",
                "--config",
                str(CONF_PATH),
                "--bind",
                f"127.0.0.1:{port}",
            ],  # fmt: skip
            cwd=tmp_path,
            env={
                **os.environ,
                "PYTHONPATH": str(tmp_path),
                "PLIK_ZDARZEN": str(plik),
                "PLIK_POMIARU": str(tmp_path / "pomiar.txt"),
                **env,
            },  # fmt: skip
        )
        procesy.append(proces)
        _czekaj(lambda: _pid_workera(port))
        return proces, port

    def zdarzenia():
        return plik.read_text().split() if plik.exists() else []

    yield uruchom, zdarzenia
    for proces in procesy:
        if proces.poll() is None:
            proces.kill()
            proces.wait()


@pytest.mark.parametrize("workerow", ["1", "3"])
def test_start_i_stop_zglaszane_po_razie(serwer, workerow):
    uruchom, zdarzenia = serwer
    proces, _ = uruchom(WEB_CONCURRENCY=workerow)
    _czekaj(lambda: zdarzenia() == ["przyjmuje"])
    proces.send_signal(signal.SIGTERM)
    proces.wait(timeout=20)
    assert zdarzenia() == ["przyjmuje", "wylacza"]


def test_recykling_workera_nic_nie_zglasza(serwer):
    uruchom, zdarzenia = serwer
    proces, port = uruchom(GUNICORN_MAX_REQUESTS="2", GUNICORN_MAX_REQUESTS_JITTER="0")
    # Limit żądań worker sprawdza co 0,1 s, więc stała liczba zapytań potrafi
    # przejść w całości przez pierwszego — czekamy na dwie prawdziwe wymiany.
    pidy = set()

    def dwa_recyklingi():
        if pid := _pid_workera(port):
            pidy.add(pid)
        return len(pidy) == 3

    _czekaj(dwa_recyklingi)
    # Zgłoszenie idzie z wątku, może trafić do pliku po pierwszej odpowiedzi.
    _czekaj(zdarzenia)
    assert zdarzenia() == ["przyjmuje"]
    proces.send_signal(signal.SIGTERM)
    proces.wait(timeout=20)
    assert zdarzenia() == ["przyjmuje", "wylacza"]


def test_pomiar_puli_w_kazdym_workerze(serwer, tmp_path):
    """Także w workerach po recyklingu; każdy dostaje sygnał końca."""
    uruchom, _ = serwer
    proces, port = uruchom(GUNICORN_MAX_REQUESTS="2", GUNICORN_MAX_REQUESTS_JITTER="0")
    pidy = set()

    def recykling():
        if pid := _pid_workera(port):
            pidy.add(pid)
        return len(pidy) == 2

    _czekaj(recykling)
    proces.send_signal(signal.SIGTERM)
    proces.wait(timeout=20)
    wpisy = (tmp_path / "pomiar.txt").read_text().split()
    assert {f"start:{pid}" for pid in pidy} <= set(wpisy)
    assert {f"stop:{pid}" for pid in pidy} <= set(wpisy)
    assert len(wpisy) == len(set(wpisy))


def test_zepsuty_pomiar_puli_nie_zatrzymuje_serwera(serwer):
    uruchom, zdarzenia = serwer
    proces, _ = uruchom(ZEPSUTY_POMIAR="1")
    _czekaj(lambda: zdarzenia() == ["przyjmuje"])
    proces.send_signal(signal.SIGTERM)
    assert proces.wait(timeout=20) == 0
