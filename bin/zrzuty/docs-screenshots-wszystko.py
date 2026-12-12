#!/usr/bin/env python
"""Wszystkie zrzuty dokumentacji od zera jednym poleceniem.

    uv run python bin/zrzuty/docs-screenshots-wszystko.py
    uv run python bin/zrzuty/docs-screenshots-wszystko.py nowy-rok oswiadczenia

Co robi (opis: docs/deweloper/zrzuty-ekranu.md):

1. uruchamia własny ``run-site`` (losowe porty, bez przeglądarki, bez poczty;
   ruch HTTP na zewnątrz odcięty przez proxy na zamkniętym porcie),
2. buduje dane demo motywu „trylogia” i skrypty ``bin/zrzuty/dane/*.py``, a stany
   bazy zachowuje jako bazy-szablony PostgreSQL w kontenerze run-site,
3. buduje dokumentację (``site/``, potrzebuje jej ``widget-publikacji``),
4. każdy scenariusz ``bin/zrzuty/docs-screenshots.py`` uruchamia na świeżej kopii
   właściwego szablonu,
5. zatrzymuje to, co sam uruchomił (po PID-zie procesu potomnego).

Wynik: pliki w docs/images pod niezmienionymi nazwami i podsumowanie. Gdy coś
się nie udało, kod wyjścia to 1, a pozostałe scenariusze i tak powstają.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import psycopg2

REPO = Path(__file__).resolve().parents[2]
BAZA = "bpp"
DB_USER, DB_PASSWORD = "bpp", "password"  # run-site: runsite.toml

# Stan bazy, na którym robimy scenariusz. Reszta: "glowny".
STAN_SCENARIUSZA = {
    "import-polon-liczba-n": "polon",
    "optymalizacja-ewaluacji": "optymalizacja",
    "tabela-krzyzowa": "tabela",
}
# Skrypty bin/zrzuty/dane/, których kolejność ma znaczenie (patrz ich nagłówki).
PIERWSZE = ["sloty", "liczba-n-faq", "wyszukiwanie-precyzyjne"]
# Skrypty stanów osobnych.
OSOBNE = ["import-polon-liczba-n", "tabela-krzyzowa"]
# Scenariusz, który potrzebuje serwera z (nieosiągalnym) logowaniem OIDC.
Z_OIDC = {"logowanie-metody"}
OIDC = {
    "DJANGO_BPP_OIDC_CLIENT_ID": "bpp-demo",
    "DJANGO_BPP_OIDC_CLIENT_SECRET": "demo-token-0000",
    "DJANGO_BPP_OIDC_ISSUER": "http://127.0.0.1:9/realms/uczelnia",
}
# Przeglądarka pobiera tu wybraną czcionkę z Bunny Fonts (pokazujemy wygląd
# strony z tą czcionką); w pozostałych scenariuszach też nie ma sieci.
Z_SIECIA = {"konfigurator-wygladu"}
# Nic nie wychodzi na zewnątrz: klient HTTP trafia na zamknięty port.
BEZ_SIECI = {
    **{k: "http://127.0.0.1:9" for k in ("HTTP_PROXY", "HTTPS_PROXY")},
    **{k: "http://127.0.0.1:9" for k in ("http_proxy", "https_proxy")},
    **{k: "localhost,127.0.0.1" for k in ("NO_PROXY", "no_proxy")},
    "EMAIL_URL": "dummymail://",
    # django-dev-helpers otwiera przeglądarkę samo, mimo run-site --no-browser.
    "DEV_HELPERS_BROWSER_OPENED": "1",
    # Login systemowy trafia do nazwy konta „system-user-<login>”.
    "LOGNAME": "bpp",
}

KONTA = """
from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory
from bpp.models import Autor, BppUser

def konto(login, grupy=(), **pola):
    u, _ = BppUser.objects.get_or_create(
        username=login, defaults=dict(email=login + "@example.com", **pola))
    u.set_password(login)  # demo DB only: password == login
    u.save()
    for g in grupy:
        u.groups.add(Group.objects.get(name=g))
    PasswordHistory.objects.create(user=u, password=u.password)
    return u

u = konto("olenka", first_name="Aleksandra", last_name="Billewicz")
u.autor = Autor.objects.filter(imiona="Aleksandra", nazwisko="Billewicz").first()
u.save()
konto("rzedzian")
konto("krystyna", ["generowanie raportów"])
"""
# Konto redaktora do optymalizacji ("raporty": lista snapshotów).
KONTO_OPTYMALIZACJI = (
    KONTA.split("u = konto(")[0]
    + """
konto("skrzetuski", ["wprowadzanie danych", "raporty"], is_staff=True,
      first_name="Jan", last_name="Skrzetuski")
from bpp.demo_data.zrzuty import ustaw_okres_zrzutow
print(ustaw_okres_zrzutow())
"""
)
# Listy w module redagowania: konfigurację kolumn zakłada pierwsze wejście na
# listę w danym procesie serwera, a my podmieniamy bazę pod działającym
# serwerem — bez tego lista na świeżej kopii miałaby jedną kolumnę.
KOLUMNY = """
from django.contrib import admin
for a in admin.site._registry.values():
    if hasattr(type(a), "_modeladmin_enabled"):
        a._modeladmin_enabled
"""


def wolny_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def czekaj_na_http(url: str, proces: subprocess.Popen, sekund: int = 240) -> None:
    koniec = time.monotonic() + sekund
    while time.monotonic() < koniec:
        if proces.poll() is not None:
            raise SystemExit(f"Serwer zakończył się z kodem {proces.returncode}: {url}")
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            opener.open(url, timeout=10).close()
            return
        except urllib.error.HTTPError:
            return  # odpowiada
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    raise SystemExit(f"Serwer nie odpowiada: {url}")


def zatrzymaj(proces: subprocess.Popen, sekund: int = 90) -> None:
    """Zatrzymaj WŁASNY proces potomny (po PID-zie), nigdy po nazwie."""
    if proces.poll() is not None:
        return
    proces.send_signal(signal.SIGINT)
    try:
        proces.wait(sekund)
    except subprocess.TimeoutExpired:
        proces.terminate()
        proces.wait(30)


class Srodowisko:
    """Własny run-site: baza, redis, celery i serwer."""

    def __init__(self, robocze: Path):
        self.robocze = robocze
        self.log = robocze / "run-site.log"

    def __enter__(self):
        if (REPO / ".dev_helpers_pg_port").exists():
            raise SystemExit(
                "W tym katalogu działa już run-site (jest plik .dev_helpers_pg_port) "
                "— zatrzymaj go albo usuń pozostałość po nim."
            )
        self.port = wolny_port()
        self.base = f"http://localhost:{self.port}"
        run_site = Path(sys.executable).with_name("run-site")
        self.proces = subprocess.Popen(
            [run_site, "run", "--no-browser", "--no-superuser"]
            + ["--port", str(self.port)],
            cwd=REPO,
            env={**os.environ, **BEZ_SIECI, "PYTHONUNBUFFERED": "1"},
            stdout=self.log.open("w"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        print(f"run-site: PID {self.proces.pid}, {self.base}, log: {self.log}")
        try:
            czekaj_na_http(f"{self.base}/admin/login/", self.proces, 600)
            self.pg_port = (REPO / ".dev_helpers_pg_port").read_text().strip()
            self.redis_port = (REPO / ".dev_helpers_redis_port").read_text().strip()
        except BaseException:
            zatrzymaj(self.proces)
            raise
        return self

    def __exit__(self, *exc):
        zatrzymaj(self.proces)

    def env(self, **dodatkowe) -> dict:
        return {
            **os.environ,
            **BEZ_SIECI,
            "DJANGO_BPP_SKIP_DOTENV": "1",
            "DJANGO_BPP_DB_HOST": "localhost",
            "DJANGO_BPP_DB_PORT": self.pg_port,
            "DJANGO_BPP_DB_NAME": BAZA,
            "DJANGO_BPP_DB_USER": DB_USER,
            "DJANGO_BPP_DB_PASSWORD": DB_PASSWORD,
            "DJANGO_BPP_REDIS_HOST": "localhost",
            "DJANGO_BPP_REDIS_PORT": self.redis_port,
            **dodatkowe,
        }

    def manage(self, *args, wejscie: str | None = None) -> None:
        print("  manage.py", " ".join(args), flush=True)
        wynik = subprocess.run(
            [sys.executable, "src/manage.py", *args],
            cwd=REPO,
            env=self.env(),
            input=wejscie,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        with (self.robocze / "dane.log").open("a") as f:
            f.write(f"== {args}\n{wynik.stdout}\n")
        if wynik.returncode:
            raise SystemExit(f"manage.py {' '.join(args)}:\n{wynik.stdout[-3000:]}")

    def shell(self, kod: str, opis: str) -> None:
        print(f"  {opis}", flush=True)
        self.manage("shell", wejscie=kod)

    def docs_demo(self, nazwa: str) -> None:
        kod = (REPO / "bin" / "zrzuty" / "dane" / f"{nazwa}.py").read_text()
        self.shell(kod, f"docs-demo-{nazwa}")

    def _sql(self, *polecenia: str) -> None:
        with contextlib.closing(
            psycopg2.connect(
                host="localhost",
                port=self.pg_port,
                user=DB_USER,
                password=DB_PASSWORD,
                dbname="postgres",
            )
        ) as conn:
            conn.autocommit = True
            for polecenie in polecenia:
                conn.cursor().execute(polecenie)

    def _kopiuj(self, zrodlo: str, cel: str) -> None:
        """CREATE DATABASE … TEMPLATE: obie bazy bez połączeń, więc z ponowieniem
        (serwer i celery łączą się same)."""
        for proba in range(10):
            try:
                self._sql(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname IN ('{zrodlo}', '{cel}')",
                    f'DROP DATABASE IF EXISTS "{cel}"',
                    f'CREATE DATABASE "{cel}" TEMPLATE "{zrodlo}"',
                )
                return
            except psycopg2.Error:
                if proba == 9:
                    raise
                time.sleep(1)

    def zapamietaj(self, stan: str) -> None:
        self.shell(KOLUMNY, "kolumny list w module redagowania")
        self._kopiuj(BAZA, f"stan_{stan}")

    def przywroc(self, stan: str) -> None:
        self._kopiuj(f"stan_{stan}", BAZA)


def przygotuj_dane(s: Srodowisko, stany: set[str], robocze: Path) -> None:
    """Szablony baz dla potrzebnych stanów (opis stanów: zrzuty-ekranu.md)."""
    s.manage("seed_default_dyscypliny")
    s.manage(
        "create_demo_data",
        *"--motyw trylogia --bez-prefiksu --wydzialow 4".split(),
        *"--jednostek-na-wydzial 3 --autorow 120 --ile-ciaglych 600".split(),
        *"--ile-zwartych 300 --zrodel 20 --wydawcow 8 --seed 42".split(),
        *f"--bez-dodatkow --yes-i-am-sure --confirm-db {BAZA}".split(),
        "--manifest-out",
        str(robocze / "manifest.json"),
    )
    s.manage("denorm_flush")
    s.shell(KONTA, "konta demo")
    s.zapamietaj("czysty")

    if "polon" in stany:
        s.docs_demo("import-polon-liczba-n")
        (robocze / "polon").mkdir()
        s.manage("generuj_plik_polon_demo", "--out", str(robocze / "polon"))
        s.zapamietaj("polon")
        s.przywroc("czysty")

    if "optymalizacja" in stany:
        s.shell(KONTO_OPTYMALIZACJI, "konto redaktora")
        s.docs_demo("sloty")
        s.manage("denorm_flush")  # metryki liczą się z przeliczonych slotów
        s.manage("oblicz_metryki", "--okres", "2022", "--nadpisz")
        s.zapamietaj("optymalizacja")
        s.przywroc("czysty")

    if stany & {"glowny", "tabela"}:
        wszystkie = sorted(
            p.stem for p in (REPO / "bin" / "zrzuty" / "dane").glob("*.py")
        )
        pozostale = [n for n in wszystkie if n not in (*PIERWSZE, *OSOBNE)]
        for nazwa in PIERWSZE + pozostale:
            s.docs_demo(nazwa)
        s.manage("denorm_flush")
        s.zapamietaj("glowny")
    if "tabela" in stany:
        s.docs_demo("tabela-krzyzowa")
        s.manage("denorm_flush")
        s.zapamietaj("tabela")


@contextlib.contextmanager
def serwer_oidc(s: Srodowisko):
    """Drugi serwer na tej samej bazie, z włączonym logowaniem OIDC."""
    port = wolny_port()
    with (s.robocze / "serwer-oidc.log").open("w") as log:
        proces = subprocess.Popen(
            [sys.executable, "src/manage.py", "runserver", "--noreload"]
            + [f"127.0.0.1:{port}"],
            cwd=REPO,
            env=s.env(**OIDC),
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            czekaj_na_http(f"http://localhost:{port}/admin/login/", proces)
            yield f"http://localhost:{port}"
        finally:
            zatrzymaj(proces)


@contextlib.contextmanager
def denorm_w_tle(s: Srodowisko):
    """Odpinanie slotów czeka na przeliczenie punktów, a run-site nie ma beata."""
    proces = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import subprocess, sys, time\n"
            "while True:\n"
            "    time.sleep(10)\n"
            "    subprocess.run([sys.executable, 'src/manage.py', 'denorm_flush'])",
        ],
        cwd=REPO,
        env=s.env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        yield
    finally:
        zatrzymaj(proces)


def zrob(s: Srodowisko, nazwa: str, robocze: Path) -> bool:
    """Jeden scenariusz na świeżej kopii swojego stanu bazy."""
    s.przywroc(STAN_SCENARIUSZA.get(nazwa, "glowny"))
    env = s.env()
    # 3D (WebGL) działa w headless Chromium tylko bez serwera X.
    for k in ("DISPLAY", "WAYLAND_DISPLAY"):
        env.pop(k, None)
    if nazwa in Z_SIECIA:
        for k in BEZ_SIECI:
            if k.lower().endswith("_proxy"):
                env.pop(k)
    for plik in (robocze / "polon").glob("*.xlsx"):
        env["BPP_DOCS_PLIK_POLON"] = str(plik)
    oidc = serwer_oidc(s) if nazwa in Z_OIDC else contextlib.nullcontext(s.base)
    denorm = (
        denorm_w_tle(s)
        if nazwa == "optymalizacja-ewaluacji"
        else contextlib.nullcontext()
    )
    poczatek = time.monotonic()
    with oidc as base, denorm, (robocze / f"{nazwa}.log").open("w") as log:
        kod = subprocess.run(
            [sys.executable, "bin/zrzuty/docs-screenshots.py", "--base", base, nazwa],
            cwd=REPO,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        ).returncode
    stan = "ok" if kod == 0 else f"BŁĄD (log: {log.name})"
    print(f"{nazwa}: {stan}, {time.monotonic() - poczatek:.0f} s", flush=True)
    return kod == 0


def scenariusze() -> list[str]:
    spec = importlib.util.spec_from_file_location(
        "docs_screenshots", REPO / "bin" / "zrzuty" / "docs-screenshots.py"
    )
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return list(modul.SCENARIOS)


def zbuduj_dokumentacje() -> None:
    if not shutil.which("uv"):
        raise SystemExit("Brak polecenia uv (potrzebne do mkdocs build).")
    wynik = subprocess.run(
        ["uv", "run", "--no-sync", "--with-requirements", "docs/requirements.txt"]
        + ["mkdocs", "build", "--quiet"],
        cwd=REPO,
        check=False,
    )
    if wynik.returncode:
        raise SystemExit("mkdocs build nie powiódł się.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("scenariusz", nargs="*", help="domyślnie: wszystkie")
    ap.add_argument(
        "--zostaw",
        action="store_true",
        help="na końcu zostaw serwer i bazy (stan_*) do Ctrl-C",
    )
    args = ap.parse_args()
    znane = scenariusze()
    nieznane = set(args.scenariusz) - set(znane)
    if nieznane:
        ap.error(f"nieznane scenariusze: {', '.join(sorted(nieznane))}")
    lista = args.scenariusz or znane
    robocze = Path(tempfile.mkdtemp(prefix="bpp-zrzuty-"))
    if "widget-publikacji" in lista:
        zbuduj_dokumentacje()  # zanim serwer ruszy: kopię site/ serwuje scenariusz
    with Srodowisko(robocze) as s:
        stany = {STAN_SCENARIUSZA.get(n, "glowny") for n in lista}
        przygotuj_dane(s, stany, robocze)
        nieudane = [n for n in lista if not zrob(s, n, robocze)]
        if args.zostaw:
            print(
                f"Serwer: {s.base}, baza: localhost:{s.pg_port}. Pojedynczy scenariusz: "
                f"bin/zrzuty/docs-screenshots.py --base {s.base} NAZWA. Koniec: Ctrl-C."
            )
            with contextlib.suppress(KeyboardInterrupt):
                s.proces.wait()
    print(f"Gotowe: {len(lista) - len(nieudane)} z {len(lista)} scenariuszy.")
    if nieudane:
        print("Nieudane:", ", ".join(nieudane), f"(logi: {robocze})")
    else:
        shutil.rmtree(robocze)
    return 1 if nieudane else 0


if __name__ == "__main__":
    sys.exit(main())
