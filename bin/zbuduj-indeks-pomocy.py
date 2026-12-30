#!/usr/bin/env python3
"""Buduje indeks dokumentacji dla pytań o obsługę BPP zadawanych AI.

Tnie ``docs/uzytkownik`` i ``docs/redaktor`` na fragmenty według nagłówków
i zapisuje je do ``src/ai_search/data/pomoc.json.gz``. Plik jest w repozytorium,
bo ``docs/`` nie trafia do obrazu Dockera (``.dockerignore``).

    python bin/zbuduj-indeks-pomocy.py           # zapisz
    python bin/zbuduj-indeks-pomocy.py --check   # czy zapisany jest aktualny

Tylko biblioteka standardowa: skrypt biegnie też w workflow ``Docs``.
"""

import gzip
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
WYNIK = REPO / "src" / "ai_search" / "data" / "pomoc.json.gz"
KATALOGI = ("uzytkownik", "redaktor")
#: Strony o innym produkcie niż wbudowane wyszukiwanie i czat: ich instrukcje
#: (np. konfiguracja serwera MCP) nie dotyczą tego, o co pyta użytkownik czatu.
POMIJANE = {"uzytkownik/asystent-ai"}
#: Dłuższy fragment dzielimy na akapity: do modelu idzie kilka fragmentów naraz.
MAKS_ZNAKOW = 2500

NAGLOWEK = re.compile(r"^(#{1,3})\s+(.*?)\s*(?:\{#([\w-]+)\})?\s*$")
OBRAZEK = re.compile(r"!\[[^\]]*\]\([^)]*\)(\{[^}]*\})?")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
RAMKA = re.compile(r'^(?:!!!|\?\?\?\+?)\s+\w+(?:\s+"([^"]*)")?\s*$')


def _czysty(linia: str) -> str:
    """Markdown bez obrazków i adresów; pogrubienia zostają jako tekst."""
    linia = OBRAZEK.sub("", linia)
    linia = LINK.sub(r"\1", linia)
    return linia.replace("**", "").replace("`", "").rstrip()


def _podziel(tresc: str) -> list[str]:
    """Kawałki nie dłuższe niż ``MAKS_ZNAKOW``, cięte na granicy akapitu."""
    kawalki, biezacy = [], ""
    for akapit in re.split(r"\n\s*\n", tresc):
        akapit = akapit.strip()
        if not akapit:
            continue
        if biezacy and len(biezacy) + len(akapit) + 2 > MAKS_ZNAKOW:
            kawalki.append(biezacy)
            biezacy = ""
        biezacy = f"{biezacy}\n\n{akapit}" if biezacy else akapit
    if biezacy:
        kawalki.append(biezacy)
    return kawalki


def fragmenty_strony(strona: str, tekst: str) -> list[dict]:
    """Fragmenty jednej strony: nagłówki nadrzędne, kotwica i treść."""
    tytul, sciezka, kotwica, linie, wynik = "", [], "", [], []
    w_kodzie = False

    def zamknij():
        tresc = "\n".join(linie).strip()
        linie.clear()
        for kawalek in _podziel(tresc):
            wynik.append(
                {
                    "strona": strona,
                    "tytul": tytul,
                    "naglowek": " → ".join(sciezka),
                    "kotwica": kotwica,
                    "tresc": kawalek,
                }
            )

    for linia in tekst.splitlines():
        if linia.lstrip().startswith("```"):
            w_kodzie = not w_kodzie
            continue
        trafienie = None if w_kodzie else NAGLOWEK.match(linia)
        if trafienie is None:
            ramka = RAMKA.match(linia.strip())
            linie.append(
                _czysty(ramka.group(1) or "") if ramka else _czysty(linia.strip())
            )
            continue
        zamknij()
        poziom, nazwa, jawna = len(trafienie[1]), _czysty(trafienie[2]), trafienie[3]
        if poziom == 1:
            tytul, sciezka, kotwica = nazwa, [], ""
        else:
            # Link prowadzi tylko do nagłówka z jawnym ``{#id}``: automatycznych
            # kotwic MkDocs tu nie odtwarzamy.
            sciezka = [*sciezka[: poziom - 2], nazwa]
            kotwica = jawna or ""
    zamknij()
    return wynik


def zbuduj() -> list[dict]:
    wynik = []
    for katalog in KATALOGI:
        for plik in sorted((DOCS / katalog).glob("*.md")):
            strona = f"{katalog}/{plik.stem}"
            if strona not in POMIJANE:
                wynik += fragmenty_strony(strona, plik.read_text(encoding="utf-8"))
    return wynik


def zapisany() -> list[dict] | None:
    if not WYNIK.exists():
        return None
    return json.loads(gzip.decompress(WYNIK.read_bytes()))


def zapisz(fragmenty: list[dict]) -> None:
    dane = json.dumps(fragmenty, ensure_ascii=False, separators=(",", ":"))
    WYNIK.parent.mkdir(parents=True, exist_ok=True)
    # ``mtime=0``: ten sam tekst daje ten sam plik, więc git nie widzi zmiany.
    WYNIK.write_bytes(gzip.compress(dane.encode("utf-8"), mtime=0))


def main(argv: list[str]) -> int:
    fragmenty = zbuduj()
    if "--check" in argv:
        if zapisany() != fragmenty:
            print(
                "Indeks pomocy AI jest nieaktualny względem docs/. "
                "Uruchom: make pomoc-ai",
                file=sys.stderr,
            )
            return 1
        return 0
    zapisz(fragmenty)
    print(f"{WYNIK.relative_to(REPO)}: {len(fragmenty)} fragmentów")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
