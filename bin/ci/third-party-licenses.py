#!/usr/bin/env python
"""Generuje THIRD_PARTY_LICENSES.txt — licencje wszystkiego, co BPP dostarcza.

Plik trafia do każdego obrazu Dockera BPP jako ``/app/THIRD_PARTY_LICENSES.txt``
(obok ``/app/LICENSE``); czyta go m.in. obraz maszyny wirtualnej (bpp-vm).
Licencje MIT, BSD, Apache-2.0 itd. wymagają, żeby nota o prawach autorskich
i tekst licencji towarzyszyły każdej rozpowszechnianej kopii.

Obejmuje trzy grupy składników:

1. Pakiety Pythona z produkcyjnego venv-a: lista z ``uv export`` (te same
   extras co ``uv sync`` w docker/bpp_base/Dockerfile), teksty licencji
   z zainstalowanych dystrybucji (dist-info oraz pliki LICENSE/NOTICE
   zawarte w samym pakiecie, np. biblioteki JS dołączone do Django).
2. Pakiety npm, których pliki trafiają do plików statycznych (collectstatic,
   bundle esbuild, CSS z SCSS Foundation): ``dependencies`` z package.json
   + wymienione niżej devDependencies + ich zależności, z ``node_modules``.
3. Składniki dołączone wprost do repozytorium BPP (fonty, ikony, obrazki,
   skopiowane biblioteki JS/CSS) i binaria kopiowane do obrazu (pandoc):
   opis w ``licenses/vendored.toml``.

Teksty identyczne (po normalizacji białych znaków) są drukowane raz.
Gdy pakiet nie zawiera tekstu licencji, generator szuka go w
``licenses/overrides/{python,npm}/<nazwa>.txt``; gdy i tam go nie ma,
składnik trafia na listę braków (w pliku i na stderr).

Uruchomienie z korzenia repo (``make third-party-licenses``):

    uv run python bin/ci/third-party-licenses.py

W obrazie Dockera generator biegnie w etapie ``builder`` — patrz
docker/bpp_base/Dockerfile — więc plik w obrazie zawsze odpowiada temu,
co obraz zawiera. Tylko stdlib + ``packaging`` (zależność BPP).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import re
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import tomllib

KORZEN = Path(__file__).resolve().parents[2]

# Extras instalowane w obrazie produkcyjnym. MUSI być zgodne z `uv sync`
# w etapie `builder` w docker/bpp_base/Dockerfile.
EXTRAS_PRODUKCYJNE = ("ldap", "office365")

# Pakiety odinstalowywane w obrazie po `uv sync` (krok R6 w
# docker/bpp_base/Dockerfile). Trzymaj w zgodzie z tamtą listą.
PYTHON_NIE_W_OBRAZIE = frozenset({"matplotlib", "contourpy", "kiwisolver", "cycler"})

# devDependencies z package.json, których pliki mimo to trafiają do
# plików statycznych: rollbar (Gruntfile: copyRollbar), sass (Dart Sass
# zbundlowany do konfiguratora wyglądu, sass-przegladarka-entry.js)
# i @sentry/browser (bledy-przegladarki-entry.js).
NPM_DEV_DOSTARCZANE = ("@sentry/browser", "rollbar", "sass")

# Nazwy plików z licencją / notą o prawach autorskich.
_PLIK_LICENCJI = re.compile(
    r"^(licen[cs]e|copying|notice|copyright|authors|unlicense)([._-].*)?$",
    re.IGNORECASE,
)
# Rozszerzenia, które oznaczają kod, a nie tekst licencji (np. `license.py`).
_ROZSZERZENIA_KODU = frozenset(
    {
        ".py",
        ".pyc",
        ".pyi",
        ".so",
        ".js",
        ".mjs",
        ".cjs",
        ".ts",
        ".css",
        ".json",
        ".html",
        ".c",
        ".h",
        ".map",
        ".png",
        ".svg",
        ".gz",
    }
)


@dataclass
class Tekst:
    zrodlo: str  # skąd tekst pochodzi (ścieżka pliku albo opis)
    tresc: str


@dataclass
class Skladnik:
    kategoria: str  # "python", "npm", "bundled"
    nazwa: str
    wersja: str
    licencja: str
    teksty: list[Tekst] = field(default_factory=list)
    uwagi: str = ""
    url: str = ""

    @property
    def etykieta(self) -> str:
        return f"{self.nazwa} {self.wersja}".strip()


def normalizuj_nazwe(nazwa: str) -> str:
    return re.sub(r"[-_.]+", "-", nazwa).lower()


def _czytaj_tekst(sciezka: Path) -> str:
    dane = sciezka.read_bytes()
    try:
        tekst = dane.decode("utf-8")
    except UnicodeDecodeError:
        tekst = dane.decode("latin-1")
    tekst = tekst.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    linie = [linia.rstrip() for linia in tekst.split("\n")]
    return "\n".join(linie).strip("\n")


def _jest_plikiem_licencji(nazwa: str) -> bool:
    if not _PLIK_LICENCJI.match(nazwa):
        return False
    return PurePosixPath(nazwa).suffix.lower() not in _ROZSZERZENIA_KODU


def _override(rodzaj: str, nazwa: str) -> Tekst | None:
    plik = KORZEN / "licenses" / "overrides" / rodzaj / f"{nazwa}.txt"
    if plik.exists():
        return Tekst(f"licenses/overrides/{rodzaj}/{plik.name}", _czytaj_tekst(plik))
    return None


# --------------------------------------------------------------------------
# Python
# --------------------------------------------------------------------------

_LINIA_EXPORTU = re.compile(
    r"^(?P<nazwa>[A-Za-z0-9][A-Za-z0-9._-]*)\s*"
    r"(?:==\s*(?P<wersja>[^\s;]+)|@\s*[^\s;]+)?\s*(?:;\s*(?P<marker>.+))?$"
)


def wymagania_produkcyjne() -> list[tuple[str, str | None, str | None]]:
    """(nazwa, wersja, marker) z ``uv export`` dla zestawu produkcyjnego."""
    polecenie = [
        "uv",
        "export",
        "--frozen",
        "--no-dev",
        "--no-emit-project",
        "--no-hashes",
        "--no-header",
        "--no-annotate",
        "--quiet",
    ]
    for extra in EXTRAS_PRODUKCYJNE:
        polecenie += ["--extra", extra]
    wynik = subprocess.run(
        polecenie, cwd=KORZEN, check=True, capture_output=True, text=True
    )
    wymagania = []
    for linia in wynik.stdout.splitlines():
        linia = linia.strip()
        if not linia or linia.startswith(("#", "-")):
            continue
        dopasowanie = _LINIA_EXPORTU.match(linia)
        if dopasowanie is None:
            raise ValueError(f"Nieznany format linii uv export: {linia!r}")
        wymagania.append(
            (
                dopasowanie["nazwa"],
                dopasowanie["wersja"],
                dopasowanie["marker"],
            )
        )
    return wymagania


def _marker_spelniony(marker: str | None) -> bool:
    if not marker:
        return True
    from packaging.markers import Marker

    return Marker(marker).evaluate()


def _licencja_pythona(meta) -> str:
    wyrazenie = meta.get("License-Expression")
    if wyrazenie:
        return wyrazenie.strip()
    licencja = (meta.get("License") or "").strip()
    if licencja and len(licencja) <= 80 and "\n" not in licencja:
        return licencja
    klasyfikatory = [
        k.split("::")[-1].strip()
        for k in meta.get_all("Classifier") or []
        if k.startswith("License ::")
    ]
    if klasyfikatory:
        return ", ".join(klasyfikatory)
    return licencja.split("\n", 1)[0][:80] if licencja else "UNKNOWN"


def _teksty_pythona(dist, site_packages: Path) -> list[Tekst]:
    teksty = []
    for plik in sorted(dist.files or [], key=str):
        czesci = PurePosixPath(str(plik)).parts
        if not _jest_plikiem_licencji(czesci[-1]) and not (
            len(czesci) >= 3
            and czesci[0].endswith(".dist-info")
            and czesci[1] == "licenses"
        ):
            continue
        if "tests" in czesci or ".." in czesci:
            continue
        sciezka = site_packages / str(plik)
        if not sciezka.is_file():
            continue
        tresc = _czytaj_tekst(sciezka)
        if tresc.strip():
            teksty.append(Tekst(str(plik), tresc))
    return teksty


def skladniki_pythona(
    site_packages: Path,
    wymagania: list[tuple[str, str | None, str | None]],
    braki: list[str],
) -> list[Skladnik]:
    zainstalowane = {}
    for dist in importlib.metadata.distributions(path=[str(site_packages)]):
        zainstalowane.setdefault(normalizuj_nazwe(dist.metadata["Name"]), dist)

    wynik = []
    for nazwa, wersja, marker in wymagania:
        klucz = normalizuj_nazwe(nazwa)
        if klucz in PYTHON_NIE_W_OBRAZIE or not _marker_spelniony(marker):
            continue
        dist = zainstalowane.get(klucz)
        if dist is None:
            raise SystemExit(
                f"Pakiet {nazwa} jest w uv.lock, ale nie ma go w {site_packages} "
                "— zsynchronizuj venv (uv sync) przed generowaniem."
            )
        meta = dist.metadata
        teksty = _teksty_pythona(dist, site_packages)
        if not teksty:
            licencja_pelna = (meta.get("License") or "").strip()
            if len(licencja_pelna) > 200:
                teksty = [Tekst("METADATA: License", licencja_pelna)]
        if not teksty:
            nadpisanie = _override("python", klucz)
            if nadpisanie:
                teksty = [nadpisanie]
        skladnik = Skladnik(
            kategoria="python",
            nazwa=meta["Name"],
            wersja=dist.version if wersja is None else wersja,
            licencja=_licencja_pythona(meta),
            teksty=teksty,
            url=meta.get("Home-page") or "",
        )
        if not teksty:
            braki.append(f"python: {skladnik.etykieta} ({skladnik.licencja})")
        wynik.append(skladnik)
    return wynik


# --------------------------------------------------------------------------
# npm
# --------------------------------------------------------------------------


def _znajdz_pakiet(nazwa: str, od: Path, node_modules: Path) -> Path | None:
    """Rozwiązywanie jak w Node: node_modules od katalogu pakietu w górę."""
    katalog = od
    while True:
        kandydat = katalog / "node_modules" / nazwa
        if (kandydat / "package.json").is_file():
            return kandydat
        if katalog == node_modules.parent or katalog.parent == katalog:
            return None
        katalog = katalog.parent


def _licencja_npm(pkg: dict) -> str:
    licencja = pkg.get("license")
    if isinstance(licencja, dict):
        licencja = licencja.get("type")
    if not licencja and isinstance(pkg.get("licenses"), list):
        licencja = " OR ".join(
            str(x.get("type", x)) if isinstance(x, dict) else str(x)
            for x in pkg["licenses"]
        )
    return str(licencja or "UNKNOWN")


def _teksty_npm(katalog: Path, node_modules: Path) -> list[Tekst]:
    teksty = []
    for plik in sorted(katalog.iterdir()):
        if plik.is_file() and _jest_plikiem_licencji(plik.name):
            tresc = _czytaj_tekst(plik)
            if tresc.strip():
                zrodlo = plik.relative_to(node_modules.resolve()).as_posix()
                teksty.append(Tekst(zrodlo, tresc))
    return teksty


def skladniki_npm(
    package_json: Path, node_modules: Path, braki: list[str]
) -> list[Skladnik]:
    glowny = json.loads(package_json.read_text(encoding="utf-8"))
    do_odwiedzenia = [
        (nazwa, package_json.parent)
        for nazwa in list(glowny.get("dependencies", {})) + list(NPM_DEV_DOSTARCZANE)
    ]
    odwiedzone: dict[Path, Skladnik] = {}
    while do_odwiedzenia:
        nazwa, od = do_odwiedzenia.pop()
        katalog = _znajdz_pakiet(nazwa, od, node_modules)
        if katalog is None:
            raise SystemExit(
                f"Pakiet npm {nazwa} (wymagany przez {od}) nie jest "
                f"zainstalowany w {node_modules} — uruchom yarn install."
            )
        katalog = katalog.resolve()
        if katalog in odwiedzone:
            continue
        pkg = json.loads((katalog / "package.json").read_text(encoding="utf-8"))
        teksty = _teksty_npm(katalog, node_modules)
        nazwa_pkg = pkg.get("name", nazwa)
        if not teksty:
            nadpisanie = _override("npm", nazwa_pkg.replace("/", "__"))
            if nadpisanie:
                teksty = [nadpisanie]
        repo = pkg.get("repository")
        if isinstance(repo, dict):
            repo = repo.get("url")
        skladnik = Skladnik(
            kategoria="npm",
            nazwa=nazwa_pkg,
            wersja=str(pkg.get("version", "")),
            licencja=_licencja_npm(pkg),
            teksty=teksty,
            url=pkg.get("homepage") or (repo if isinstance(repo, str) else "") or "",
        )
        if not teksty:
            braki.append(f"npm: {skladnik.etykieta} ({skladnik.licencja})")
        odwiedzone[katalog] = skladnik
        # optionalDependencies pomijamy: obraz instaluje paczki z
        # `--ignore-optional`, a to zwykle natywne helpery narzędzi
        # buildowych (np. @parcel/watcher dla sass), nie kod dla przeglądarki.
        for zaleznosc in pkg.get("dependencies", {}):
            do_odwiedzenia.append((zaleznosc, katalog))
    return list(odwiedzone.values())


# --------------------------------------------------------------------------
# Składniki dołączone do repozytorium (licenses/vendored.toml)
# --------------------------------------------------------------------------


def skladniki_dolaczone(
    plik_toml: Path,
    python: list[Skladnik],
    npm: list[Skladnik],
    braki: list[str],
) -> list[Skladnik]:
    dane = tomllib.loads(plik_toml.read_text(encoding="utf-8"))
    pakiety = {
        "python": {normalizuj_nazwe(s.nazwa): s for s in python},
        "npm": {s.nazwa: s for s in npm},
    }
    wynik = []
    for wpis in dane.get("component", []):
        teksty = []
        for sciezka in wpis.get("texts", []):
            plik = plik_toml.parent / sciezka
            teksty.append(Tekst(f"licenses/{sciezka}", _czytaj_tekst(plik)))
        for rodzaj in ("python", "npm"):
            jak = wpis.get(f"same_license_as_{rodzaj}")
            if not jak:
                continue
            klucz = normalizuj_nazwe(jak) if rodzaj == "python" else jak
            zrodlo = pakiety[rodzaj].get(klucz)
            if zrodlo is None:
                raise SystemExit(
                    f"vendored.toml: {wpis['name']} odwołuje się do pakietu "
                    f"{rodzaj} {jak}, którego nie ma w zestawie produkcyjnym."
                )
            teksty += zrodlo.teksty
        pliki = wpis.get("files", [])
        uwagi = wpis.get("note", "").strip()
        if pliki:
            uwagi = "Files: " + ", ".join(pliki) + ("\n" + uwagi if uwagi else "")
        skladnik = Skladnik(
            kategoria="bundled",
            nazwa=wpis["name"],
            wersja=str(wpis.get("version", "")),
            licencja=wpis["license"],
            teksty=teksty,
            uwagi=uwagi,
            url=wpis.get("url", ""),
        )
        if not teksty:
            braki.append(f"bundled: {skladnik.etykieta} ({skladnik.licencja})")
        wynik.append(skladnik)
    return wynik


# --------------------------------------------------------------------------
# Wynik
# --------------------------------------------------------------------------

KATEGORIE = {
    "python": "Python packages (/app/.venv)",
    "npm": "JavaScript/CSS packages from npm (in /app/staticroot.baked)",
    "bundled": "Components bundled in the BPP repository or copied into the image",
}

NAGLOWEK = """\
THIRD-PARTY SOFTWARE LICENSES
BPP (Bibliografia Publikacji Pracownikow)
=========================================

BPP itself is distributed under the MIT License, see the LICENSE file
(in BPP Docker images: /app/LICENSE).

BPP bundles the third-party components listed below. Each is distributed
under its own licence; the copyright notices and licence texts follow.
Identical licence texts are printed once and referenced by number.

This file is generated by bin/ci/third-party-licenses.py from uv.lock,
package.json/node_modules and licenses/vendored.toml. Do not edit it by hand.

Not listed here, but also present in BPP Docker images:
  - Debian packages of the base image: /usr/share/doc/*/copyright
  - the Python interpreter and pip of the base image (python:*-slim):
    /usr/local/lib/python3.*/LICENSE.txt and the *.dist-info directories
    in /usr/local/lib/python3.*/site-packages
"""


def _klucz(tresc: str) -> str:
    return " ".join(tresc.split())


def _numeruj_teksty(skladniki: list[Skladnik]):
    """Numeruje unikalne teksty; zwraca (teksty, użycia, numery składników)."""
    numery: dict[str, int] = {}
    tresci: list[str] = []
    uzycia: dict[int, list[str]] = {}
    numery_skladnika: list[list[int]] = []
    for s in skladniki:
        moje = []
        for t in s.teksty:
            klucz = _klucz(t.tresc)
            if klucz not in numery:
                numery[klucz] = len(tresci) + 1
                tresci.append(t.tresc)
            nr = numery[klucz]
            if nr not in moje:
                moje.append(nr)
            uzycia.setdefault(nr, []).append(
                f"{s.etykieta} [{s.kategoria}] ({t.zrodlo})"
            )
        numery_skladnika.append(moje)
    return tresci, uzycia, numery_skladnika


def renderuj(skladniki: list[Skladnik], braki: list[str]) -> str:
    kolejnosc = {k: i for i, k in enumerate(KATEGORIE)}
    skladniki = sorted(
        skladniki, key=lambda s: (kolejnosc[s.kategoria], s.nazwa.lower(), s.wersja)
    )
    tresci, uzycia, numery_skladnika = _numeruj_teksty(skladniki)

    out = [NAGLOWEK]
    out.append("Summary")
    out.append("-------")
    for kat, opis in KATEGORIE.items():
        liczba = sum(1 for s in skladniki if s.kategoria == kat)
        out.append(f"  {opis}: {liczba}")
    out.append(f"  Distinct licence texts: {len(tresci)}")
    out.append(f"  Components without a licence text: {len(braki)}")
    out.append("")

    for kat, opis in KATEGORIE.items():
        out.append("")
        out.append(f"{opis}")
        out.append("=" * len(opis))
        for s, nr in zip(skladniki, numery_skladnika, strict=True):
            if s.kategoria != kat:
                continue
            teksty = ", ".join(f"#{n}" for n in nr) if nr else "NONE FOUND"
            out.append(f"* {s.etykieta} -- {s.licencja} -- texts: {teksty}")
            if s.url:
                out.append(f"    {s.url}")
            for linia in s.uwagi.splitlines():
                out.append(f"    {linia}")

    if braki:
        out.append("")
        out.append("Components without a licence text in their distribution")
        out.append("========================================================")
        out.extend(f"* {b}" for b in braki)

    out.append("")
    out.append("")
    out.append("LICENCE TEXTS")
    out.append("=============")
    for nr, tresc in enumerate(tresci, start=1):
        out.append("")
        out.append("-" * 78)
        out.append(f"#{nr}")
        out.append("Applies to:")
        out.extend(f"  - {u}" for u in uzycia[nr])
        out.append("-" * 78)
        out.append("")
        out.append(tresc)
    out.append("")
    return "\n".join(out)


URL_PLIKU = "https://github.com/iplweb/bpp/blob/dev/THIRD_PARTY_LICENSES.txt"

STRONA_DOCS = f"""\
# Licencje oprogramowania zewnętrznego

<!-- Plik generowany przez bin/ci/third-party-licenses.py — nie edytuj ręcznie. -->

BPP jest udostępniany na licencji MIT (plik `LICENSE` w repozytorium,
w obrazach Dockera `/app/LICENSE`). Razem z BPP rozpowszechniane są
składniki innych autorów, każdy na własnej licencji. Poniżej ich lista.

**Pełne noty o prawach autorskich i teksty licencji** zawiera plik
[`THIRD_PARTY_LICENSES.txt`]({URL_PLIKU}) — w repozytorium oraz w każdym
obrazie Dockera BPP jako `/app/THIRD_PARTY_LICENSES.txt`. Pakiety systemowe
Debiana z obrazu bazowego mają swoje noty w `/usr/share/doc/*/copyright`
wewnątrz obrazów.

Listę i plik odświeża co tydzień workflow „Third-party licenses” (pull
request z gałęzi `bot/third-party-licenses`); lokalnie: `make third-party-licenses`.

"""


def renderuj_docs(skladniki: list[Skladnik], braki: list[str]) -> str:
    out = [STRONA_DOCS]
    naglowki = {
        "python": "Pakiety Pythona",
        "npm": "Pakiety JavaScript/CSS (npm)",
        "bundled": "Składniki dołączone do repozytorium i obrazu",
    }
    for kat, tytul in naglowki.items():
        wybrane = sorted(
            (s for s in skladniki if s.kategoria == kat),
            key=lambda s: (s.nazwa.lower(), s.wersja),
        )
        out.append(f"## {tytul} ({len(wybrane)})\n")
        out.append("| Nazwa | Wersja | Licencja |")
        out.append("|---|---|---|")
        for s in wybrane:
            nazwa = s.nazwa.replace("|", "\\|")
            licencja = s.licencja.replace("|", "\\|")
            out.append(f"| {nazwa} | {s.wersja} | {licencja} |")
        out.append("")
    if braki:
        out.append("## Składniki bez tekstu licencji w dystrybucji\n")
        out.append(
            "Te pakiety nie zawierają pliku z tekstem licencji, a nie udało się "
            "go jeszcze uzupełnić w `licenses/overrides/`:\n"
        )
        out.extend(f"- {b}" for b in braki)
        out.append("")
    return "\n".join(out)


def generuj(
    site_packages: Path,
    package_json: Path,
    node_modules: Path,
    vendored: Path,
    wymagania=None,
) -> tuple[list[Skladnik], list[str]]:
    braki: list[str] = []
    if wymagania is None:
        wymagania = wymagania_produkcyjne()
    python = skladniki_pythona(site_packages, wymagania, braki)
    npm = skladniki_npm(package_json, node_modules, braki)
    dolaczone = skladniki_dolaczone(vendored, python, npm, braki)
    return python + npm + dolaczone, braki


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--site-packages",
        type=Path,
        default=Path(sysconfig.get_paths()["purelib"]),
        help="site-packages venv-a (domyślnie: bieżącego interpretera)",
    )
    parser.add_argument("--node-modules", type=Path, default=KORZEN / "node_modules")
    parser.add_argument("--package-json", type=Path, default=KORZEN / "package.json")
    parser.add_argument(
        "--vendored", type=Path, default=KORZEN / "licenses" / "vendored.toml"
    )
    parser.add_argument(
        "--output", type=Path, default=KORZEN / "THIRD_PARTY_LICENSES.txt"
    )
    parser.add_argument(
        "--docs",
        type=Path,
        default=None,
        help="opcjonalnie: strona Markdown do dokumentacji (docs/)",
    )
    args = parser.parse_args(argv)

    if not (args.node_modules / ".yarn-integrity").exists() and not any(
        args.node_modules.glob("*/package.json")
    ):
        parser.error(f"brak node_modules w {args.node_modules} — uruchom yarn install")

    skladniki, braki = generuj(
        args.site_packages, args.package_json, args.node_modules, args.vendored
    )
    args.output.write_text(renderuj(skladniki, braki), encoding="utf-8")
    if args.docs is not None:
        args.docs.write_text(renderuj_docs(skladniki, braki), encoding="utf-8")

    liczby = {k: sum(1 for s in skladniki if s.kategoria == k) for k in KATEGORIE}
    print(f"{args.output}: {liczby}", file=sys.stderr)
    for brak in braki:
        print(f"UWAGA: brak tekstu licencji: {brak}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
