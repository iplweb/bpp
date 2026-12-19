#!/usr/bin/env python3
"""Analiza pól www / public_www na kopii zapasowej bazy BPP.

Odtwarza z kopii (katalog ``pg_dump -Fd`` albo ``db-backup-*.tar.gz``)
tylko kilka tabel publikacji w jednorazowym kontenerze PostgreSQL, uruchamia
zapytania z ``bin/analiza-pol-www.sql`` i drukuje wyniki jako tabele
Markdown (``--json`` zapisuje je też do pliku). Kontener jest usuwany na
końcu, także po błędzie.

Przykład::

    gpg -d ~/Backups/dropbox/ipis/db-backup-….tar.gz.gpg \\
        | tar xz -C ~/.cache/analiza-www/ipis
    bin/analiza-pol-www.py --nazwa ipis ~/.cache/analiza-www/ipis/db-backup-…

Opis i wyniki: docs/deweloper/analiza-pol-www-2026-12.md
"""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

OBRAZ = "postgres:18.6"
TABELE = [
    "bpp_wydawnictwo_ciagle",
    "bpp_wydawnictwo_zwarte",
    "bpp_praca_doktorska",
    "bpp_praca_habilitacyjna",
    "bpp_patent",
    "bpp_licencja_openaccess",
    "bpp_tryb_openaccess_wydawnictwo_ciagle",
    "bpp_tryb_openaccess_wydawnictwo_zwarte",
]
SQL = Path(__file__).with_name("analiza-pol-www.sql")
PROBKA = """
\\echo @@probka
SELECT rekord, oa, www, public_www FROM analiza_www
 WHERE kategoria = 'oba_rozne' ORDER BY random() LIMIT 40;
"""


def docker(*args, **kw):
    return subprocess.run(["docker", *args], check=True, text=True, **kw)


def katalog_dumpu(sciezka: Path, roboczy: Path) -> Path:
    """Zwraca katalog z ``toc.dat``; archiwum .tar.gz rozpakowuje."""
    if sciezka.is_dir():
        kandydaci = [sciezka, *sciezka.iterdir()]
    else:
        with tarfile.open(sciezka) as tar:
            tar.extractall(roboczy, filter="data")
        kandydaci = [roboczy, *roboczy.iterdir()]
    for k in kandydaci:
        if (k / "toc.dat").exists():
            return k
    raise SystemExit(f"Brak toc.dat w {sciezka}")


def czekaj_na_postgres(kontener: str) -> None:
    for _ in range(60):
        wynik = subprocess.run(
            ["docker", "exec", kontener, "pg_isready", "-U", "postgres", "-q"],
            check=False,
        )
        if wynik.returncode == 0:
            # pg_isready odpowiada już podczas skryptów init; chwila zapasu.
            time.sleep(2)
            return
        time.sleep(1)
    raise SystemExit("PostgreSQL w kontenerze nie wstał w 60 s")


def przetworz_wyjscie(tekst: str) -> dict:
    """Dzieli wyjście psql (CSV) według znaczników ``@@nazwa``."""
    wyniki, nazwa, bufor = {}, None, []

    def zamknij():
        if nazwa and nazwa != "widok":
            dane = "\n".join(bufor).strip()
            wyniki[nazwa] = list(csv.DictReader(io.StringIO(dane))) if dane else []

    for linia in tekst.splitlines():
        if linia.startswith("@@"):
            zamknij()
            nazwa, bufor = linia[2:].strip(), []
        else:
            bufor.append(linia)
    zamknij()
    return wyniki


def skrypt_psql() -> str:
    """Treść SQL z ``\\echo @@nazwa`` przed każdym zapytaniem."""
    czesci = []
    for linia in SQL.read_text().splitlines():
        if linia.startswith("-- name:"):
            czesci.append(f"\\echo @@{linia.split(':', 1)[1].strip()}")
        czesci.append(linia)
    return "\n".join(czesci) + "\n"


def tabela_md(wiersze: list[dict]) -> str:
    if not wiersze:
        return "_(brak)_\n"
    kolumny = list(wiersze[0])
    out = ["| " + " | ".join(kolumny) + " |", "|" + "---|" * len(kolumny)]
    out += ["| " + " | ".join(w[k] for k in kolumny) + " |" for w in wiersze]
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("dump", type=Path, help="katalog pg_dump -Fd lub .tar.gz")
    p.add_argument("--nazwa", required=True, help="nazwa instalacji (do wyników)")
    p.add_argument("--json", type=Path, help="zapisz wyniki do pliku JSON")
    p.add_argument(
        "--katalog-roboczy",
        type=Path,
        default=Path.home() / ".cache" / "analiza-www",
        help="gdzie rozpakować .tar.gz (domyślnie ~/.cache/analiza-www)",
    )
    p.add_argument(
        "--probka",
        type=Path,
        help="zapisz do pliku losowe pary adresów „oba różne” (do przejrzenia;"
        " nie do dokumentu — adresy bywają z tytułem pracy w ścieżce)",
    )
    args = p.parse_args()

    args.katalog_roboczy.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.katalog_roboczy) as tmp:
        katalog = katalog_dumpu(args.dump.resolve(), Path(tmp))
        kontener = f"analiza-www-{args.nazwa}-{os.getpid()}"
        docker(
            "run", "-d", "--rm", "--name", kontener, "--memory", "2g",
            # Bez hasła: kontener nie wystawia portu, łączymy się przez docker exec.
            "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", "POSTGRES_DB=bpp",
            "-v", f"{katalog}:/dump:ro", OBRAZ,
            stdout=subprocess.DEVNULL,
        )  # fmt: skip
        try:
            czekaj_na_postgres(kontener)
            # Kolumny tabel publikacji używają typu hstore.
            docker(
                "exec", kontener, "psql", "-U", "postgres", "-d", "bpp", "-q",
                "-c", "CREATE EXTENSION IF NOT EXISTS hstore",
            )  # fmt: skip
            tabele = [a for t in TABELE for a in ("-t", t)]
            docker(
                "exec", kontener, "pg_restore", "-U", "postgres", "-d", "bpp",
                "--no-owner", "--no-acl", *tabele, "/dump",
            )  # fmt: skip
            sql = skrypt_psql()
            if args.probka:
                sql += PROBKA
            wynik = docker(
                "exec", "-i", kontener, "psql", "-U", "postgres", "-d", "bpp",
                "-X", "-q", "--csv", "-v", "ON_ERROR_STOP=1",
                input=sql, capture_output=True,
            )  # fmt: skip
        finally:
            subprocess.run(
                ["docker", "rm", "-f", kontener],
                check=False,
                stdout=subprocess.DEVNULL,
            )

    wyniki = przetworz_wyjscie(wynik.stdout)
    if args.probka:
        args.probka.write_text(json.dumps(wyniki.pop("probka"), indent=1))
    if args.json:
        args.json.write_text(json.dumps({args.nazwa: wyniki}, indent=1))
    sys.stdout.write(f"# {args.nazwa}\n\n")
    for nazwa, wiersze in wyniki.items():
        sys.stdout.write(f"## {nazwa}\n\n{tabela_md(wiersze)}\n")


if __name__ == "__main__":
    main()
