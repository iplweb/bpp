"""Odczyt plików licencji dla publicznej strony ``/licencje/``.

``THIRD_PARTY_LICENSES.txt`` generuje ``bin/ci/third-party-licenses.py``.
Rozpoznajemy w nim:

- sekcje: wiersz tytułu podkreślony wierszem samych ``=``,
- składniki: wiersze ``* nazwa wersja -- licencja -- texts: #1, #2``
  z wciętymi wierszami dodatkowymi (adres strony, ``Files: …``),
- sekcję ``LICENCE TEXTS``: bloki zaczynające się od linii kresek,
  ``#N``, ``Applies to:``, listy składników i drugiej linii kresek.

Parser jest celowo pobłażliwy: wiersz, którego nie rozumie, zostaje
pokazany jako zwykły tekst sekcji, a gdy w pliku nie ma ani jednego
rozpoznanego składnika, szablon pokazuje cały plik jako tekst
preformatowany. Nieznany format nie może wywrócić strony.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache

from django.conf import settings

logger = logging.getLogger(__name__)

RE_PODKRESLENIE = re.compile(r"^=+\s*$")
RE_SKLADNIK = re.compile(
    r"^(?P<nazwa>.+?) -- (?P<licencja>.+?) -- texts?: (?P<teksty>.*)$"
)
RE_NUMER_TEKSTU = re.compile(r"#(\d+)")
RE_NAGLOWEK_TEKSTOW = re.compile(
    r"^licen[cs]e texts[ \t]*\n=+[ \t]*$", re.IGNORECASE | re.MULTILINE
)
RE_BLOK_TEKSTU = re.compile(
    r"^-{20,}\n#(?P<numer>\d+)\n(?:Applies to:\n)?(?P<dotyczy>.*?)^-{20,}\n",
    re.MULTILINE | re.DOTALL,
)


@dataclass
class Skladnik:
    nazwa: str
    licencja: str = ""
    teksty: list[int] = field(default_factory=list)
    adresy: list[str] = field(default_factory=list)
    uwagi: list[str] = field(default_factory=list)


@dataclass
class Sekcja:
    tytul: str
    skladniki: list[Skladnik] = field(default_factory=list)
    wiersze: list[str] = field(default_factory=list)

    @property
    def kotwica(self):
        return f"sekcja-{slug(self.tytul)}"

    @property
    def tekst(self):
        return "\n".join(self.wiersze).strip("\n")


@dataclass
class TekstLicencji:
    numer: int
    dotyczy: list[str]
    tresc: str


@dataclass
class SpisLicencji:
    surowy: str
    sekcje: list[Sekcja]
    teksty: list[TekstLicencji]
    # Fragment po nagłówku ``LICENCE TEXTS``, którego nie udało się podzielić
    # na bloki — pokazujemy go w całości, żeby żaden tekst nie zginął.
    teksty_surowe: str = ""

    @property
    def rozpoznany(self):
        return any(sekcja.skladniki for sekcja in self.sekcje)

    @property
    def liczba_skladnikow(self):
        return sum(len(sekcja.skladniki) for sekcja in self.sekcje)


def slug(tekst):
    return re.sub(r"[^a-z0-9]+", "-", tekst.lower()).strip("-") or "sekcja"


def _dodaj_wiersz_skladnika(sekcja, wiersz):
    tresc = wiersz[2:].strip()
    m = RE_SKLADNIK.match(tresc)
    if m is None:
        sekcja.skladniki.append(Skladnik(nazwa=tresc))
        return
    sekcja.skladniki.append(
        Skladnik(
            nazwa=m["nazwa"].strip(),
            licencja=m["licencja"].strip(),
            teksty=[int(n) for n in RE_NUMER_TEKSTU.findall(m["teksty"])],
        )
    )


def _parsuj_sekcje(tekst):
    wiersze = tekst.splitlines()
    sekcje = [Sekcja(tytul="")]
    i = 0
    while i < len(wiersze):
        wiersz = wiersze[i]
        nastepny = wiersze[i + 1] if i + 1 < len(wiersze) else ""
        if wiersz.strip() and RE_PODKRESLENIE.match(nastepny):
            sekcje.append(Sekcja(tytul=wiersz.strip()))
            i += 2
            continue

        sekcja = sekcje[-1]
        if wiersz.startswith("* "):
            _dodaj_wiersz_skladnika(sekcja, wiersz)
        elif wiersz.startswith((" ", "\t")) and wiersz.strip() and sekcja.skladniki:
            dodatkowy = wiersz.strip()
            if dodatkowy.startswith(("http://", "https://")):
                sekcja.skladniki[-1].adresy.append(dodatkowy)
            else:
                sekcja.skladniki[-1].uwagi.append(dodatkowy)
        elif not sekcja.skladniki:
            sekcja.wiersze.append(wiersz)
        i += 1

    # Pierwszy wiersz pliku (tytuł nad tytułem podkreślonym) trafia do
    # pustej sekcji początkowej — doklejamy go do wstępu zamiast gubić.
    poczatek = sekcje.pop(0)
    if sekcje and poczatek.tekst:
        sekcje[0].wiersze[:0] = [poczatek.tekst, ""]
    elif poczatek.tekst or poczatek.skladniki:
        sekcje.insert(0, poczatek)
    return sekcje


def _parsuj_teksty(tekst):
    bloki = list(RE_BLOK_TEKSTU.finditer(tekst))
    if not bloki:
        return [], tekst.strip("\n")

    teksty = []
    for nr, blok in enumerate(bloki):
        koniec = bloki[nr + 1].start() if nr + 1 < len(bloki) else len(tekst)
        dotyczy = [
            w.strip().removeprefix("- ").strip()
            for w in blok["dotyczy"].splitlines()
            if w.strip()
        ]
        teksty.append(
            TekstLicencji(
                numer=int(blok["numer"]),
                dotyczy=dotyczy,
                tresc=tekst[blok.end() : koniec].strip("\n"),
            )
        )
    return teksty, tekst[: bloki[0].start()].strip("\n")


def parsuj_spis(tekst):
    """Dzieli treść ``THIRD_PARTY_LICENSES.txt`` na sekcje i teksty licencji."""
    tekst = tekst.replace("\r\n", "\n")
    m = RE_NAGLOWEK_TEKSTOW.search(tekst)
    if m is None:
        return SpisLicencji(surowy=tekst, sekcje=_parsuj_sekcje(tekst), teksty=[])

    teksty, reszta = _parsuj_teksty(tekst[m.end() + 1 :])
    return SpisLicencji(
        surowy=tekst,
        sekcje=_parsuj_sekcje(tekst[: m.start()]),
        teksty=teksty,
        teksty_surowe=reszta,
    )


def _czytaj(sciezka):
    """Zwraca treść pliku albo ``None``, gdy pliku nie ma lub nie da się go
    przeczytać (np. brak uprawnień) — strona ma się wtedy nadal wyświetlić."""
    try:
        with open(sciezka, encoding="utf-8", errors="replace") as f:
            return f.read()
    except FileNotFoundError:
        return None  # np. checkout deweloperski bez wygenerowanego pliku
    except (IsADirectoryError, PermissionError) as e:
        logger.warning("Nie można odczytać pliku licencji %s: %s", sciezka, e)
        return None


@lru_cache(maxsize=4)
def _spis_z_cache(sciezka, mtime_ns, rozmiar):
    tekst = _czytaj(sciezka)
    if tekst is None:
        return None
    return parsuj_spis(tekst)


def _klucz_pliku(sciezka):
    try:
        st = os.stat(sciezka)
    except FileNotFoundError:
        return None
    return (st.st_mtime_ns, st.st_size)


def spis_licencji():
    """Sparsowany spis składników zewnętrznych albo ``None``, gdy pliku brak.

    Plik ma kilkadziesiąt tysięcy wierszy — wynik trzymamy w pamięci
    procesu, dopóki plik się nie zmieni (czas modyfikacji i rozmiar)."""
    sciezka = settings.BPP_THIRD_PARTY_LICENSES_PATH
    klucz = _klucz_pliku(sciezka)
    if klucz is None:
        return None
    return _spis_z_cache(sciezka, *klucz)


def licencja_bpp():
    """Treść pliku ``LICENSE`` BPP albo ``None``, gdy pliku brak."""
    return _czytaj(settings.BPP_LICENSE_PATH)
