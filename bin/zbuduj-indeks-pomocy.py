#!/usr/bin/env python3
"""Zapisuje indeks dokumentacji dla pytań o obsługę BPP zadawanych AI.

Uruchamiany przy budowie obrazu Dockera (``docker/bpp_base/Dockerfile``), bo
obraz produkcyjny nie zawiera ``docs/``. Brak dokumentacji przerywa budowę:
bez indeksu AI odpowiadałoby na pytania o obsługę odmową i nikt by tego nie
zauważył. Opis: ``src/ai_search/indeks_pomocy.py``.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ai_search import indeks_pomocy  # noqa: E402


def main() -> int:
    fragmenty = indeks_pomocy.zbuduj()
    if not fragmenty:
        print(f"Brak dokumentacji w {indeks_pomocy.DOCS}.", file=sys.stderr)
        return 1
    indeks_pomocy.zapisz(fragmenty)
    print(f"{indeks_pomocy.PLIK}: {len(fragmenty)} fragmentów")
    return 0


if __name__ == "__main__":
    sys.exit(main())
