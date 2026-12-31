"""Indeks dokumentacji dla pytań o obsługę BPP zadawanych AI.

Tnie ``docs/uzytkownik`` i ``docs/redaktor`` na fragmenty według nagłówków.
Tam, gdzie ``docs/`` jest na dysku (checkout dewelopera, obraz testowy), indeks
powstaje w pamięci przy pierwszym pytaniu i zawsze odpowiada dokumentacji.
Obraz produkcyjny nie ma ``docs/``: przy jego budowie
``bin/zbuduj-indeks-pomocy.py`` zapisuje fragmenty do
``src/ai_search/data/pomoc.json.gz``. Pliku nie ma w repozytorium: dwa pull
requesty zmieniające dokumentację nie mają się o co pokłócić.

Tylko biblioteka standardowa i żadnego Django: moduł ładuje też skrypt
uruchamiany przy budowie obrazu.
"""

import gzip
import json
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"
PLIK = Path(__file__).parent / "data" / "pomoc.json.gz"
KATALOGI = ("uzytkownik", "redaktor")
#: Strony o innym produkcie niż wbudowane wyszukiwanie i czat: ich instrukcje
#: (np. konfiguracja serwera MCP) nie dotyczą tego, o co pyta użytkownik czatu.
POMIJANE = {"uzytkownik/asystent-ai"}
#: Dłuższy fragment dzielimy: do modelu idzie kilka fragmentów naraz, a każdy
#: w całości (``dokumentacja.fragmenty_dla_modelu`` tnie dopiero powyżej tego).
MAKS_ZNAKOW = 2000

NAGLOWEK = re.compile(r"^(#{1,3})\s+(.*?)\s*(?:\{#([\w-]+)\})?\s*$")
OBRAZEK = re.compile(r"!\[[^\]]*\]\([^)]*\)(\{[^}]*\})?")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
RAMKA = re.compile(r'^(?:!!!|\?\?\?\+?)\s+\w+(?:\s+"([^"]*)")?\s*$')


def _czysty(linia: str) -> str:
    """Markdown bez obrazków i adresów; pogrubienia zostają jako tekst."""
    linia = OBRAZEK.sub("", linia)
    linia = LINK.sub(r"\1", linia)
    return linia.replace("**", "").replace("`", "").rstrip()


def _wiersze(akapit: str) -> list[str]:
    """Za długi akapit pocięty na granicy linii. Tabela zachowuje w każdej
    części wiersz nagłówka: bez niego kolumny nic nie znaczą."""
    linie = akapit.split("\n")
    tabela = len(linie) > 2 and all(linia.startswith("|") for linia in linie[:2])
    naglowek = "\n".join(linie[:2]) if tabela else ""
    czesci, biezaca = [], naglowek
    for linia in linie[2:] if tabela else linie:
        linia = linia[:MAKS_ZNAKOW]
        if biezaca != naglowek and len(biezaca) + len(linia) + 1 > MAKS_ZNAKOW:
            czesci.append(biezaca)
            biezaca = naglowek
        biezaca = f"{biezaca}\n{linia}" if biezaca else linia
    if biezaca != naglowek:
        czesci.append(biezaca)
    return czesci


def _podziel(tresc: str) -> list[str]:
    """Kawałki nie dłuższe niż ``MAKS_ZNAKOW``, cięte na granicy akapitu,
    a gdy sam akapit jest za długi (tabela), na granicy wiersza."""
    kawalki, biezacy = [], ""
    for akapit in re.split(r"\n\s*\n", tresc):
        akapit = akapit.strip()
        if not akapit:
            continue
        for czesc in _wiersze(akapit) if len(akapit) > MAKS_ZNAKOW else [akapit]:
            if biezacy and len(biezacy) + len(czesc) + 2 > MAKS_ZNAKOW:
                kawalki.append(biezacy)
                biezacy = ""
            biezacy = f"{biezacy}\n\n{czesc}" if biezacy else czesc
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
    """Fragmenty z ``docs/``; pusta lista, gdy dokumentacji nie ma na dysku."""
    wynik = []
    for katalog in KATALOGI:
        for plik in sorted((DOCS / katalog).glob("*.md")):
            strona = f"{katalog}/{plik.stem}"
            if strona not in POMIJANE:
                wynik += fragmenty_strony(strona, plik.read_text(encoding="utf-8"))
    return wynik


def zapisz(fragmenty: list[dict]) -> None:
    dane = json.dumps(fragmenty, ensure_ascii=False, separators=(",", ":"))
    PLIK.parent.mkdir(parents=True, exist_ok=True)
    PLIK.write_bytes(gzip.compress(dane.encode("utf-8"), mtime=0))


def wczytaj() -> list[dict]:
    """Fragmenty z ``docs/``, a gdy ich nie ma, z pliku z budowy obrazu.
    Pusta lista: ani jednego, ani drugiego, pomoc z dokumentacji nie działa."""
    if fragmenty := zbuduj():
        return fragmenty
    try:
        return json.loads(gzip.decompress(PLIK.read_bytes()))
    except FileNotFoundError:
        return []
