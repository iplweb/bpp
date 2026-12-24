"""Czeka, aż baza danych i Redis będą gotowe, zanim wystartuje usługa BPP.

Wołany z entrypointów obrazów (appserver, workerserver, beatserver,
denorm-queue) **plikiem**, nie jako moduł::

    python src/django_bpp/czekaj_na_zaleznosci.py --baza --redis --migracje

Po co: demon Dockera po restarcie hosta (albo własnym) podnosi wszystkie
kontenery naraz, bez kolejności z ``depends_on`` — ta działa tylko przy
``docker compose up``. Usługa, która wstała przed bazą albo Redisem, kończyła
się tracebackiem i była restartowana w kółko, a każdy obrót zostawiał śmieci w
logach i w GlitchTipie. Teraz kolejność startu nie ma znaczenia: usługa czeka
po cichu i rusza, gdy może. Redisa i bazę sprawdza co sekundę, migracje co
5 sekund; do logu pisze jedną linię co ``BPP_CZEKAJ_LOG_CO`` sekund.

Założenia — skrypt ma działać, gdy „nic jeszcze nie ma”:

- **DNS może nie działać.** Nazwa ``dbserver``/``redis`` nie rozwiązuje się,
  dopóki tamten kontener nie wstanie (wbudowany DNS Dockera odpowiada
  NXDOMAIN), a resolver może też w ogóle milczeć. Każdy błąd rozwiązywania
  nazwy to „jeszcze nie gotowe”, nigdy powód do wyjścia.
- **Żadnych narzędzi z obrazu** (``pg_isready``, ``redis-cli``) i **żadnego
  importu Django** — tylko biblioteka standardowa plus ``psycopg``, którego
  i tak wymaga aplikacja. Skrypt startuje w ułamku sekundy także pod niskim
  limitem CPU.
- **Port otwarty to za mało.** PostgreSQL przyjmuje TCP, zanim skończy
  odtwarzanie („the database system is starting up”), a pgbouncer żyje także
  wtedy, gdy baza za nim leży. Dlatego baza = udane ``SELECT 1``, a Redis =
  odpowiedź ``+PONG`` (nie ``-LOADING``).

Zmienne środowiskowe:

- ``BPP_CZEKAJ_TIMEOUT`` — ile sekund czekać łącznie; ``0`` (domyślnie) =
  bez limitu. Po przekroczeniu limitu kod wyjścia 1 i kontener restartuje
  polityka ``restart:``.
- ``BPP_CZEKAJ_LOG_CO`` — co ile sekund powtarzać linię „wciąż czekam”
  (domyślnie 30).
- ``BPP_CZEKAJ_WYLACZ=1`` — nie czekaj wcale (zachowanie sprzed zmiany).
"""

import argparse
import os
import socket
import subprocess
import sys
import time

PROBA_TIMEOUT = 3  # sekundy na jedną próbę połączenia
# Redisa i bazę sprawdzamy co sekundę — usługa ma ruszyć najwyżej sekundę po
# tym, jak zależność zacznie odpowiadać. Rzadziej (BPP_CZEKAJ_LOG_CO) jest tylko
# linia w logu, nie samo sprawdzanie.
PRZERWA = 1.0  # sekundy między próbami
MIGRACJE_TIMEOUT = 300  # sekundy na jedno ``migrate --check``
# Migracje rzadziej: każde ``migrate --check`` to osobny proces z zimnym importem
# Django, a w tym czasie appserver właśnie migruje i potrzebuje CPU.
MIGRACJE_PRZERWA = 5.0


class NieGotowe(Exception):
    """Zależność jeszcze nie odpowiada; komunikat trafia do logu."""


def _env_int(nazwa, domyslnie):
    try:
        return int(os.environ.get(nazwa, "") or domyslnie)
    except ValueError:
        return domyslnie


def _log(tekst):
    print(f"[czekaj] {tekst}", flush=True)


def _krotko(exc):
    """Jedna linia z wyjątku — bez tracebacku i bez wielolinijkowych opisów."""
    tekst = " ".join(str(exc).split()) or exc.__class__.__name__
    return tekst[:200]


def sprawdz_redis():
    host = os.environ.get("DJANGO_BPP_REDIS_HOST", "localhost")
    port = _env_int("DJANGO_BPP_REDIS_PORT", 6379)
    try:
        with socket.create_connection((host, port), timeout=PROBA_TIMEOUT) as s:
            s.settimeout(PROBA_TIMEOUT)
            s.sendall(b"PING\r\n")
            odp = s.recv(64)
    except OSError as exc:  # w tym socket.gaierror (DNS) i timeout
        raise NieGotowe(f"redis {host}:{port}: {_krotko(exc)}") from None
    # +PONG = gotowy. -NOAUTH = żyje i wymaga hasła (klient je poda).
    # Wszystko inne (-LOADING, -MASTERDOWN, pusta odpowiedź) = jeszcze nie.
    if odp.startswith((b"+PONG", b"-NOAUTH")):
        return
    opis = odp.decode("ascii", "replace").strip() or "pusta odpowiedź"
    raise NieGotowe(f"redis {host}:{port}: {opis[:80]}")


def _parametry_bazy():
    host = os.environ.get("DJANGO_BPP_DB_HOST", "localhost")
    parametry = {
        "host": host,
        "port": _env_int("DJANGO_BPP_DB_PORT", 5432),
        "dbname": os.environ.get("DJANGO_BPP_DB_NAME", "bpp"),
        "user": os.environ.get("DJANGO_BPP_DB_USER", "bpp"),
        "password": os.environ.get("DJANGO_BPP_DB_PASSWORD", "password"),
        "connect_timeout": PROBA_TIMEOUT,
        "application_name": "bpp-czekaj",
    }
    # Ten sam warunek co w settings/base.py.
    bez_ssl = os.environ.get("DJANGO_BPP_DB_DISABLE_SSL", "").lower()
    if host in ("localhost", "127.0.0.1") or bez_ssl in ("1", "true", "yes", "on"):
        parametry["sslmode"] = "disable"
    return parametry


def sprawdz_baze():
    import psycopg  # leniwie: --redis ma działać także bez psycopg

    parametry = _parametry_bazy()
    cel = f"baza {parametry['host']}:{parametry['port']}"
    try:
        with psycopg.connect(**parametry) as conn:
            conn.execute("SELECT 1")
    except Exception as exc:  # psycopg.Error, OSError (DNS), cokolwiek
        raise NieGotowe(f"{cel}: {_krotko(exc)}") from None


def sprawdz_migracje():
    """``migrate --check`` kończy się zerem, gdy nie ma niezastosowanych migracji.

    Zastępuje ``depends_on: appserver: service_healthy``: migracje wykonuje
    appserver, a worker czy denorm-queue na schemacie sprzed migracji sypałyby
    błędami. Po zwykłym restarcie hosta przechodzi za pierwszym razem.
    """
    try:
        wynik = subprocess.run(
            [sys.executable, "src/manage.py", "migrate", "--check"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=MIGRACJE_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise NieGotowe("migracje: migrate --check nie odpowiada") from None
    if wynik.returncode == 0:
        return
    linie = wynik.stderr.decode("utf-8", "replace").strip().splitlines()
    powod = _krotko(linie[-1]) if linie else "są niezastosowane migracje"
    raise NieGotowe(f"migracje: {powod} (czekam na appserver)")


def czekaj(nazwa, sprawdz, start, timeout, log_co, przerwa=PRZERWA):
    """Powtarza ``sprawdz`` do skutku. Zwraca False po przekroczeniu limitu."""
    ostatni_log = None
    while True:
        try:
            sprawdz()
        except NieGotowe as exc:
            teraz = time.monotonic()
            if ostatni_log is None or teraz - ostatni_log >= log_co:
                _log(f"czekam ({int(teraz - start)} s): {exc}")
                ostatni_log = teraz
            if timeout and teraz - start >= timeout:
                _log(f"limit {timeout} s minął, nie doczekałem się: {nazwa} — kończę.")
                return False
            time.sleep(przerwa)
        else:
            if ostatni_log is not None:
                _log(f"{nazwa}: gotowe po {int(time.monotonic() - start)} s.")
            return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baza", action="store_true", help="czekaj na PostgreSQL")
    parser.add_argument("--redis", action="store_true", help="czekaj na Redisa")
    parser.add_argument(
        "--migracje",
        action="store_true",
        help="czekaj, aż appserver zastosuje migracje",
    )
    args = parser.parse_args(argv)

    if os.environ.get("BPP_CZEKAJ_WYLACZ", "").lower() in ("1", "true", "yes", "on"):
        return 0

    timeout = max(_env_int("BPP_CZEKAJ_TIMEOUT", 0), 0)
    log_co = max(_env_int("BPP_CZEKAJ_LOG_CO", 30), 1)
    start = time.monotonic()

    kroki = []
    if args.redis:
        kroki.append(("redis", sprawdz_redis, PRZERWA))
    if args.baza:
        kroki.append(("baza", sprawdz_baze, PRZERWA))
    if args.migracje:
        kroki.append(("migracje", sprawdz_migracje, MIGRACJE_PRZERWA))

    for nazwa, sprawdz, przerwa in kroki:
        if not czekaj(nazwa, sprawdz, start, timeout, log_co, przerwa):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
