#!/usr/bin/env python3
"""Łączy czasy testów zmierzone przez shardy z dotychczasowymi.

Uruchamiane w CI po zielonym przebiegu na `dev` (job „Czasy testów”
w tests.yml). Wynik trafia do cache GitHuba, a następne przebiegi dzielą
według niego suitę na shardy (`podziel-testy.py`).

Nowy czas testu to średnia z dotychczasowego i zmierzonego: pojedynczy pomiar
na runnerze potrafi różnić się kilkukrotnie, a średnia po 2–3 przebiegach i tak
dochodzi do prawdziwej wartości. Nowe testy biorą sam pomiar, a nieobecne
w pomiarach (usunięte, przemianowane) wypadają.

Stdlib-only: działa gołym ``python3`` na runnerze, bez venv.
"""

import argparse
import json
import sys
from pathlib import Path


def polacz(poprzednie, zmierzone):
    return {
        test: round((poprzednie.get(test, czas) + czas) / 2, 3)
        for test, czas in sorted(zmierzone.items())
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--poprzednie", type=Path, required=True)
    parser.add_argument("--wynik", type=Path, required=True)
    parser.add_argument("--shardy", type=int, required=True, help="ile plików ma być")
    parser.add_argument("zmierzone", type=Path, nargs="+")
    args = parser.parse_args(argv)

    if len(args.zmierzone) != args.shardy:
        # Bez jednego sharda wypadłyby czasy 1/12 suity.
        print(
            f"Jest {len(args.zmierzone)} plików z czasami, a shardów {args.shardy}.",
            file=sys.stderr,
        )
        return 1

    zmierzone = {}
    for plik in args.zmierzone:
        zmierzone |= json.loads(plik.read_text(encoding="utf-8"))
    poprzednie = json.loads(args.poprzednie.read_text(encoding="utf-8"))
    wynik = polacz(poprzednie, zmierzone)
    args.wynik.write_text(
        json.dumps(wynik, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"Testów: {len(wynik)}, w tym nowych {len(wynik.keys() - poprzednie.keys())}; "
        f"wypadło {len(poprzednie.keys() - wynik.keys())}. "
        f"Suma czasów: {sum(poprzednie.values()):.0f} s -> {sum(wynik.values()):.0f} s."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
