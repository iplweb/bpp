"""``czekaj_na_zaleznosci.py`` — start usług niezależny od kolejności kontenerów.

Demon Dockera po restarcie hosta podnosi kontenery naraz (bez ``depends_on``),
więc entrypointy same czekają na bazę i Redisa. Testy pilnują założeń, dla
których ten skrypt istnieje: brak DNS i „port otwarty, ale usługa niegotowa”
to **czekanie**, nie wyjątek; a w logu ląduje jedna linia co jakiś czas, nie
traceback na każdą próbę.

Skrypt jest ładowany plikiem (jak w entrypoincie), bez importu Django.
"""

import importlib.util
import socket
import socketserver
import sys
import threading
import types
from pathlib import Path

import pytest

SKRYPT = Path(__file__).resolve().parents[1] / "czekaj_na_zaleznosci.py"
ENTRYPOINTY = Path(__file__).resolve().parents[3] / "docker"


@pytest.fixture
def czekaj(monkeypatch):
    spec = importlib.util.spec_from_file_location("czekaj_na_zaleznosci", SKRYPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    monkeypatch.setattr(modul, "PRZERWA", 0.01)
    monkeypatch.setattr(modul, "MIGRACJE_PRZERWA", 0.01)
    monkeypatch.setattr(modul, "PROBA_TIMEOUT", 1)
    for nazwa in ("BPP_CZEKAJ_TIMEOUT", "BPP_CZEKAJ_LOG_CO", "BPP_CZEKAJ_WYLACZ"):
        monkeypatch.delenv(nazwa, raising=False)
    return modul


@pytest.fixture
def falszywy_redis(monkeypatch):
    """Serwer TCP odpowiadający kolejnymi wpisami z listy (ostatni się powtarza)."""
    serwery = []

    def uruchom(odpowiedzi):
        kolejka = list(odpowiedzi)

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.recv(64)
                odp = kolejka.pop(0) if len(kolejka) > 1 else kolejka[0]
                self.request.sendall(odp)

        serwer = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=serwer.serve_forever, daemon=True).start()
        serwery.append(serwer)
        monkeypatch.setenv("DJANGO_BPP_REDIS_HOST", "127.0.0.1")
        monkeypatch.setenv("DJANGO_BPP_REDIS_PORT", str(serwer.server_address[1]))
        return serwer

    yield uruchom
    for serwer in serwery:
        serwer.shutdown()
        serwer.server_close()


def _wolny_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_redis_pong_przechodzi_bez_logu(czekaj, falszywy_redis, capsys):
    falszywy_redis([b"+PONG\r\n"])
    assert czekaj.main(["--redis"]) == 0
    # Gotowe od razu = cisza. Zdrowy start nie dokłada linii do logów.
    assert capsys.readouterr().out == ""


def test_redis_loading_to_czekanie_a_nie_gotowosc(czekaj, falszywy_redis, capsys):
    """Otwarty port nie wystarcza: Redis wczytujący dane odpowiada -LOADING."""
    falszywy_redis([b"-LOADING Redis is loading\r\n"] * 3 + [b"+PONG\r\n"])
    assert czekaj.main(["--redis"]) == 0
    out = capsys.readouterr().out
    assert "LOADING" in out
    assert "redis: gotowe po" in out


def test_brak_dns_to_czekanie_nie_wyjatek(czekaj, monkeypatch, capsys):
    """Nazwa kontenera nie rozwiązuje się, dopóki tamten kontener nie wstanie."""
    monkeypatch.setenv("DJANGO_BPP_REDIS_HOST", "redis")
    monkeypatch.setenv("BPP_CZEKAJ_TIMEOUT", "1")

    def brak_dns(*args, **kwargs):
        raise socket.gaierror(-3, "Temporary failure in name resolution")

    monkeypatch.setattr(czekaj.socket, "create_connection", brak_dns)
    assert czekaj.main(["--redis"]) == 1
    out = capsys.readouterr().out
    assert "name resolution" in out
    assert "Traceback" not in out


def test_dns_wraca_w_trakcie_czekania(czekaj, falszywy_redis, monkeypatch):
    falszywy_redis([b"+PONG\r\n"])
    prawdziwe = socket.create_connection
    proby = []

    def najpierw_brak_dns(adres, *args, **kwargs):
        proby.append(adres)
        if len(proby) < 4:
            raise socket.gaierror(-2, "Name or service not known")
        return prawdziwe(adres, *args, **kwargs)

    monkeypatch.setattr(czekaj.socket, "create_connection", najpierw_brak_dns)
    assert czekaj.main(["--redis"]) == 0
    assert len(proby) == 4


def test_zamkniety_port_i_limit_czasu(czekaj, monkeypatch, capsys):
    monkeypatch.setenv("DJANGO_BPP_REDIS_HOST", "127.0.0.1")
    monkeypatch.setenv("DJANGO_BPP_REDIS_PORT", str(_wolny_port()))
    monkeypatch.setenv("BPP_CZEKAJ_TIMEOUT", "1")
    assert czekaj.main(["--redis"]) == 1
    assert "limit 1 s minął" in capsys.readouterr().out


def test_domyslnie_bez_limitu(czekaj, monkeypatch):
    """Bez BPP_CZEKAJ_TIMEOUT skrypt nie kończy się sam — usługa ma w końcu ruszyć."""
    proby = []

    def sprawdz():
        proby.append(1)
        if len(proby) < 50:
            raise czekaj.NieGotowe("nie ma")

    monkeypatch.setattr(czekaj, "sprawdz_redis", sprawdz)
    assert czekaj.main(["--redis"]) == 0
    assert len(proby) == 50


def test_log_jest_dlawiony(czekaj, monkeypatch, capsys):
    """Setki nieudanych prób = jedna linia na BPP_CZEKAJ_LOG_CO, nie setki linii."""
    proby = []

    def sprawdz():
        proby.append(1)
        if len(proby) < 200:
            raise czekaj.NieGotowe("nie ma")

    monkeypatch.setattr(czekaj, "sprawdz_redis", sprawdz)
    assert czekaj.main(["--redis"]) == 0
    linie = capsys.readouterr().out.strip().splitlines()
    assert len(linie) == 2  # pierwsze „czekam” + „gotowe”


def test_baza_bledy_psycopg_to_czekanie(czekaj, monkeypatch, capsys):
    """„the database system is starting up” i brak DNS wyglądają tak samo: czekaj."""
    bledy = [
        "failed to resolve host 'dbserver': [Errno -2] Name or service not known",
        "connection failed: FATAL:  the database system is starting up\nDETAIL: x",
    ]
    polaczenia = []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql):
            polaczenia.append(sql)

    def connect(**parametry):
        polaczenia.append(parametry)
        if bledy:
            raise RuntimeError(bledy.pop(0))
        return Conn()

    monkeypatch.setitem(sys.modules, "psycopg", types.SimpleNamespace(connect=connect))
    monkeypatch.setenv("DJANGO_BPP_DB_HOST", "dbserver")
    monkeypatch.setenv("DJANGO_BPP_DB_NAME", "bpp_x")
    # CI ustawia DJANGO_BPP_DB_DISABLE_SSL; tu sprawdzamy domyślne połączenie.
    monkeypatch.delenv("DJANGO_BPP_DB_DISABLE_SSL", raising=False)
    monkeypatch.setenv("BPP_CZEKAJ_LOG_CO", "1")
    assert czekaj.main(["--baza"]) == 0
    assert polaczenia[-1] == "SELECT 1"
    assert polaczenia[0]["dbname"] == "bpp_x"
    assert polaczenia[0]["connect_timeout"] == 1
    assert "sslmode" not in polaczenia[0]
    out = capsys.readouterr().out
    assert "\nDETAIL" not in out  # wielolinijkowy błąd spłaszczony do jednej linii


@pytest.mark.parametrize(
    "host,disable_ssl,oczekiwany",
    [
        ("localhost", "", "disable"),
        ("dbserver", "true", "disable"),
        ("dbserver", "", None),
    ],
)
def test_baza_sslmode_jak_w_settings(
    czekaj, monkeypatch, host, disable_ssl, oczekiwany
):
    monkeypatch.setenv("DJANGO_BPP_DB_HOST", host)
    monkeypatch.setenv("DJANGO_BPP_DB_DISABLE_SSL", disable_ssl)
    assert czekaj._parametry_bazy().get("sslmode") == oczekiwany


def test_migracje_czeka_az_check_przejdzie(czekaj, monkeypatch, capsys):
    wyniki = [1, 1, 0]
    wywolania = []

    def run(cmd, **kwargs):
        wywolania.append(cmd)
        return types.SimpleNamespace(returncode=wyniki.pop(0), stderr=b"")

    monkeypatch.setattr(czekaj.subprocess, "run", run)
    assert czekaj.main(["--migracje"]) == 0
    assert len(wywolania) == 3
    assert wywolania[0][1:] == ["src/manage.py", "migrate", "--check"]
    assert "czekam na appserver" in capsys.readouterr().out


def test_wylacznik(czekaj, monkeypatch):
    monkeypatch.setenv("BPP_CZEKAJ_WYLACZ", "1")
    monkeypatch.setattr(czekaj, "sprawdz_redis", lambda: 1 / 0)
    assert czekaj.main(["--redis"]) == 0


@pytest.mark.parametrize(
    "plik,flagi",
    [
        ("appserver/entrypoint-appserver.sh", "--redis --baza"),
        ("workerserver/entrypoint-workerserver.sh", "--redis --baza --migracje"),
        ("denorm-queue/entrypoint-denorm-queue.sh", "--redis --baza --migracje"),
        ("beatserver/entrypoint-beatserver.sh", "--redis"),
    ],
)
def test_entrypointy_czekaja_przed_startem(plik, flagi):
    """Czekanie stoi PRZED pierwszym poleceniem dotykającym bazy/Redisa."""
    tresc = (ENTRYPOINTY / plik).read_text()
    wywolanie = (
        f"python src/django_bpp/czekaj_na_zaleznosci.py {flagi} &\nwait $! || exit 1\n"
    )
    assert wywolanie in tresc
    pozycja = tresc.index(wywolanie)
    for polecenie in ("manage.py", "exec celery", "exec gunicorn"):
        if polecenie in tresc:
            assert pozycja < tresc.index(polecenie), polecenie
    # SIGTERM w trakcie czekania ma kończyć kontener od razu (docker stop).
    assert "trap 'exit 143' TERM INT\n" in tresc[:pozycja]
