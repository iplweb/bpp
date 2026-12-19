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

APLIKACJA = """
async def application(scope, receive, send):
    if scope["type"] != "http":
        raise RuntimeError("tylko http")
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})
"""

ATRAPA = """
import os
PRZYJMUJE_POLACZENIA = "przyjmuje"
WYLACZA_SIE = "wylacza"

def zglos(komunikat):
    with open(os.environ["PLIK_ZDARZEN"], "a") as f:
        f.write(komunikat + "\\n")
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


def _odpowiada(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return r.status == 200
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return False  # jeszcze nie wstał albo właśnie recykluje workera


@pytest.fixture
def serwer(tmp_path):
    (tmp_path / "aplikacja.py").write_text(APLIKACJA)
    pakiet = tmp_path / "bpp"
    pakiet.mkdir()
    (pakiet / "__init__.py").write_text("")
    (pakiet / "zdarzenia_serwera.py").write_text(ATRAPA)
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
                **env,
            },  # fmt: skip
        )
        procesy.append(proces)
        _czekaj(lambda: _odpowiada(port))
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
    for _ in range(8):
        _czekaj(lambda: _odpowiada(port))
    assert zdarzenia() == ["przyjmuje"]
    proces.send_signal(signal.SIGTERM)
    proces.wait(timeout=20)
    assert zdarzenia() == ["przyjmuje", "wylacza"]
