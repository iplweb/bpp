#!/usr/bin/env python3
"""Podział plików testowych między shardy CI.

Wypisuje listę plików jednego sharda (po jednym w wierszu), do podania
pytestowi jako ``@plik``. pytest-split dzielił suitę dopiero PO zebraniu
wszystkich testów, więc każdy shard importował ok. 1900 plików, żeby odrzucić
11/12 z nich (33–52 s na shard, 12.2026). Lista plików omija ten koszt.

Podział: pliki od najcięższego, każdy do najlżejszej dotąd grupy. Waga pliku to
suma czasów z ``.test_durations``; plik nieobecny w czasach dostaje wagę
średnią. Wynik zależy tylko od drzewa plików i ``.test_durations``, więc
shardy z tym samym plikiem czasów liczą ten sam podział niezależnie od siebie.
W tests.yml jest to artefakt z czasami z ostatnich przebiegów na ``dev``,
w release-candidate.yml plik z repo.

Reguły odkrywania (``testpaths``, ``python_files``, ``--ignore``,
``norecursedirs``) czytamy z ``pytest.ini``. Czy zgadzają się z tym, co naprawdę
zbiera pytest, sprawdza w CI ``--sprawdz`` (job „Check baseline freshness”):
plik pominięty przez skrypt to testy, które po cichu przestały się uruchamiać.

Stdlib-only: działa gołym ``python3`` na runnerze, bez venv.
"""

import argparse
import configparser
import fnmatch
import json
import os
import shlex
import sys
from pathlib import Path

# Domyślne `norecursedirs` pytesta, które mogą tu wystąpić. Ustawienie w
# pytest.ini je ZASTĘPUJE, ale pomijanie śmieci nic nie kosztuje.
_ZAWSZE_POMIJANE = {"__pycache__", "node_modules", ".git"}


def wczytaj_reguly(korzen):
    # inline_comment_prefixes: brak — jak w pytest (iniconfig).
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(korzen / "pytest.ini", encoding="utf-8")
    sekcja = ini["pytest"]
    # shlex z comments=True wycina wiersze `# ...` wewnątrz addopts.
    addopts = shlex.split(sekcja.get("addopts", ""), comments=True)
    ignorowane = {
        opcja.split("=", 1)[1].rstrip("/")
        for opcja in addopts
        if opcja.startswith("--ignore=")
    }
    ignorowane |= {k.rstrip("/") for k in sekcja.get("norecursedirs", "").split()}
    return sekcja["testpaths"].split(), sekcja["python_files"].split(), ignorowane


def znajdz_pliki(korzen):
    """Ścieżki plików testowych względem korzenia repo, posortowane."""
    testpaths, wzorce, ignorowane = wczytaj_reguly(korzen)
    pliki = []
    for start in testpaths:
        for katalog, podkatalogi, nazwy in os.walk(korzen / start):
            wzgledny = Path(katalog).relative_to(korzen)
            podkatalogi[:] = [
                p
                for p in podkatalogi
                if p not in _ZAWSZE_POMIJANE
                and (wzgledny / p).as_posix() not in ignorowane
            ]
            pliki.extend(
                (wzgledny / n).as_posix()
                for n in nazwy
                if any(fnmatch.fnmatchcase(n, w) for w in wzorce)
            )
    return sorted(pliki)


def podziel(pliki, czasy_testow, ile_grup):
    """Lista ``ile_grup`` posortowanych list plików o zbliżonej sumie czasów."""
    wagi = {}
    for nodeid, czas in czasy_testow.items():
        plik = nodeid.split("::", 1)[0]
        wagi[plik] = wagi.get(plik, 0.0) + czas
    znane = [wagi[p] for p in pliki if p in wagi]
    srednia = sum(znane) / len(znane) if znane else 1.0

    grupy = [[] for _ in range(ile_grup)]
    sumy = [0.0] * ile_grup
    for plik in sorted(pliki, key=lambda p: (-wagi.get(p, srednia), p)):
        # Remis (np. wagi zerowe) rozstrzyga liczba plików, potem numer grupy.
        i = min(range(ile_grup), key=lambda k: (sumy[k], len(grupy[k]), k))
        grupy[i].append(plik)
        sumy[i] += wagi.get(plik, srednia)
    return [sorted(g) for g in grupy]


def sprawdz(pliki, wyjscie_pytesta):
    """Porównaj listę skryptu z ``pytest --collect-only -q``. Zwraca kod wyjścia."""
    zebrane = {
        wiersz.split("::", 1)[0]
        for wiersz in wyjscie_pytesta.splitlines()
        if "::" in wiersz and wiersz.split("::", 1)[0].endswith(".py")
    }
    if not zebrane:
        print("Brak testów w wyjściu pytesta — nie ma czego porównać.", file=sys.stderr)
        return 1
    pominiete = sorted(zebrane - set(pliki))
    if pominiete:
        print(
            "Pytest zbiera testy z plików, których nie ma w podziale na shardy "
            "(CI by ich NIE uruchomiło):",
            *pominiete,
            sep="\n  ",
            file=sys.stderr,
        )
        return 1
    # Odwrotna różnica jest nieszkodliwa: pasujący nazwą plik bez testów.
    print(f"OK: podział na shardy obejmuje wszystkie {len(zebrane)} plików z testami.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--korzen", type=Path, default=Path("."))
    parser.add_argument("--shardy", type=int, help="liczba shardów")
    parser.add_argument("--shard", type=int, help="numer sharda, od 0")
    parser.add_argument(
        "--sprawdz",
        type=Path,
        metavar="PLIK",
        help="porównaj z zapisanym wyjściem `pytest --collect-only -q`",
    )
    args = parser.parse_args(argv)

    pliki = znajdz_pliki(args.korzen)
    if args.sprawdz:
        return sprawdz(pliki, args.sprawdz.read_text(encoding="utf-8"))

    if args.shardy is None or args.shard is None:
        parser.error("podaj --shardy i --shard albo --sprawdz")
    if not 0 <= args.shard < args.shardy:
        parser.error("--shard musi być z zakresu 0..shardy-1")
    try:
        czasy = json.loads((args.korzen / ".test_durations").read_text())
    except FileNotFoundError:
        # Podział będzie nierówny, ale kompletny.
        print("Brak .test_durations — dzielę po równo.", file=sys.stderr)
        czasy = {}
    grupa = podziel(pliki, czasy, args.shardy)[args.shard]
    if not grupa:
        # Pusta lista = pytest zebrałby CAŁĄ suitę.
        print("Pusty shard: więcej shardów niż plików.", file=sys.stderr)
        return 1
    print("\n".join(grupa))
    return 0


if __name__ == "__main__":
    sys.exit(main())
