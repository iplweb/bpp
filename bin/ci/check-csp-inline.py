#!/usr/bin/env python
"""Wykrywa nowy JavaScript, który zablokuje ostra polityka CSP.

BPP dąży do polityki Content-Security-Policy bez ``'unsafe-inline'``
i ``'unsafe-eval'`` (``django_bpp/csp.py``, ``zaostrz_polityke``). Pod nią
przeglądarka NIE wykona:

* ``<script>`` bez ``src`` (kod wpisany w stronę) — reguła C1,
* atrybutów ``on*=`` (``onclick``, ``onchange``, ``onsubmit``…) — C2,
* adresów ``javascript:`` — C3,
* ``eval``, ``new Function``, ``setTimeout``/``setInterval`` z napisem — C4.

Skrypt przegląda szablony Django (``.html``), pliki JS i moduły Pythona
(HTML składany w ``format_html``/``mark_safe``/komunikatach). Istniejące
wystąpienia (głównie ``/admin/``) są w ``bin/ci/csp-inline-baseline.json``
i nie blokują commita; nowe trzeba przenieść do pliku ``.js`` (opis wzorca:
``docs/deweloper/csp.md``) albo — gdy naprawdę się nie da — świadomie dopuścić
komentarzem ``csp-ok: <powód>`` w tej samej linii albo bezpośrednio nad nią
(powód min. 10 znaków).

Użycie::

    bin/ci/check-csp-inline.py PLIK...          # pre-commit: tylko podane pliki
    bin/ci/check-csp-inline.py --wszystkie      # CI: wszystkie pliki z gita
    bin/ci/check-csp-inline.py --pokaz [PLIK..] # wszystkie trafienia, z baseline
    bin/ci/check-csp-inline.py --podsumowanie   # liczba trafień wg katalogu
    bin/ci/check-csp-inline.py --aktualizuj-baseline

Tylko biblioteka standardowa (pre-commit: ``language: python``).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tokenize
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KATALOG_REPO = Path(__file__).resolve().parents[2]
PLIK_BASELINE = KATALOG_REPO / "bin" / "ci" / "csp-inline-baseline.json"

MIN_DLUGOSC_POWODU = 10

# Pliki, których nie sprawdzamy: biblioteki obce, wyniki budowania, testy
# (celowo zawierają ładunki), migracje, wygenerowane strony.
WYKLUCZONE = re.compile(
    r"""(?x)
    (^|/)node_modules/
    | (^|/)staticroot/
    | (^|/)migrations/
    | (^|/)tests?/
    | (^|/)test_[^/]*\.py$
    | (^|/)conftest[^/]*\.py$
    | (^|/)integration_tests/
    | (^|/)fixtures/
    | \.min\.js$
    | (^|/)dist/
    | (^|/)vendor/
    | (^|/)i18n/
    | ^docs/
    | ^bin/
    | ^(Gruntfile|vitest\.config)\.js$
    | ^src/bpp/static/(admin|grappelli|autocomplete_light|adminsortable2)/
    | (^|/)500\.html$
    """
)

ROZSZERZENIA = (".js", ".html", ".py")

ZNACZNIK_WYJATKU = re.compile(r"csp-ok\s*:?(?P<powod>.*)")

OPISY = {
    "C1": "<script> bez src (kod inline) — przenieś do pliku .js, dane "
    "przez data-* albo json_script",
    "C2": "atrybut on*= (onclick, onsubmit…) — podepnij zdarzenie w pliku .js "
    "(addEventListener) albo użyj data-confirm / data-submit-on-change",
    "C3": 'adres javascript: — użyj <button type="button"> i obsługi w pliku .js',
    "C4": "eval / new Function / setTimeout|setInterval z napisem — wymaga "
    "'unsafe-eval'; przekaż funkcję",
}

# Typy <script>, które przeglądarka wykonuje jako JS. Inne (application/json,
# application/ld+json, text/template…) to dane — CSP ich nie dotyczy.
_TYPY_JS = {
    "",
    "text/javascript",
    "application/javascript",
    "module",
    "text/ecmascript",
}

_KOMENTARZ = re.compile(
    r"\{#.*?#\}|<!--.*?--!?>|\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}", re.S
)
_SCRIPT_OTWARCIE = re.compile(r"<script\b(?P<atr>[^>]*)>", re.I)
_TYP = re.compile(r"""\btype\s*=\s*["']?(?P<typ>[\w/+.-]*)""", re.I)
_SRC = re.compile(r"\bsrc\s*=", re.I)

# Atrybut zdarzenia w HTML: spacja/cudzysłów przed, ``on`` + nazwa, ``=``
# i wartość. ``on_delete=``, ``onboarding=`` (bez cudzysłowu) itp. nie łapiemy.
_ATRYBUT_ON = re.compile(
    r"""(?:^|[\s"'/}])on[a-z]{3,}\s*=\s*(?:\\?["']|\{\{|\{%)""", re.I
)
# W JS: setAttribute('onclick', ...) albo HTML z on*= w napisie.
_SET_ATTRIBUTE_ON = re.compile(r"""setAttribute\(\s*["']on[a-z]{3,}["']""", re.I)
# ``javascript:`` jako ADRES (href/src/action, location, url(...)) — nie
# kod, który takie adresy wykrywa (``"javascript:" in wartosc``).
_JAVASCRIPT_URL = re.compile(
    r"""(?xi)
    \b(?:href|src|action|formaction|location)\s*[=:]\s*\\?["']?\s*javascript:
    | \.(?:href|src|action)\s*=\s*["'`]\s*javascript:
    | \burl\(\s*["']?\s*javascript:
    """
)
_EVAL = re.compile(
    r"""(?x)
    (?<![\w.$])eval\s*\(
    | \bnew\s+Function\s*\(
    | \bset(?:Timeout|Interval)\s*\(\s*["'`]
    """
)
# JS: HTML ze <script> bez src w napisie.
_SCRIPT_W_NAPISIE = re.compile(r"<script(?![^>]*\bsrc\s*=)[^>]*>", re.I)
_KOMENTARZ_JS_LINIA = re.compile(r"^\s*(//|\*|/\*)")


@dataclass(frozen=True)
class Trafienie:
    plik: str
    linia: int
    regula: str
    tekst: str

    @property
    def odcisk(self) -> str:
        znormalizowana = " ".join(self.tekst.split())
        return hashlib.sha1(znormalizowana.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class BladWyjatku:
    plik: str
    linia: int


def _bez_komentarzy(tekst: str) -> str:
    """Komentarze szablonu i HTML zastąpione spacjami — numery linii
    i pozycje znaków zostają bez zmian."""
    return _KOMENTARZ.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), tekst)


def _nr_linii(tekst: str, pozycja: int) -> int:
    return tekst.count("\n", 0, pozycja)


def _skrypty_inline(kod: str) -> list[tuple[int, int, int]]:
    """(indeks linii otwarcia, początek treści, koniec treści) wykonywalnych
    ``<script>`` bez ``src``."""
    wynik = []
    for m in _SCRIPT_OTWARCIE.finditer(kod):
        atr = m.group("atr")
        if _SRC.search(atr):
            continue
        typ = _TYP.search(atr)
        if typ and typ.group("typ").lower() not in _TYPY_JS:
            continue
        koniec = kod.lower().find("</script", m.end())
        wynik.append(
            (_nr_linii(kod, m.start()), m.end(), koniec if koniec >= 0 else len(kod))
        )
    return wynik


def _trafienia_html(tekst: str) -> list[tuple[str, int]]:
    kod = _bez_komentarzy(tekst)
    surowe: list[tuple[str, int]] = []
    skrypty = _skrypty_inline(kod)
    for nr, poczatek, koniec in skrypty:
        surowe.append(("C1", nr))
        # eval w kodzie inline też zgłaszamy (C4), żeby po przeniesieniu
        # do pliku nie przeszło niezauważone.
        for m in _EVAL.finditer(kod, poczatek, koniec):
            surowe.append(("C4", _nr_linii(kod, m.start())))
    for nr, linia in enumerate(kod.split("\n")):
        if _ATRYBUT_ON.search(linia):
            surowe.append(("C2", nr))
        if _JAVASCRIPT_URL.search(linia):
            surowe.append(("C3", nr))
    return surowe


def _trafienia_js(tekst: str) -> list[tuple[str, int]]:
    surowe: list[tuple[str, int]] = []
    for nr, linia in enumerate(tekst.split("\n")):
        if _KOMENTARZ_JS_LINIA.match(linia):
            continue
        if _SET_ATTRIBUTE_ON.search(linia) or (
            "<" in linia and _ATRYBUT_ON.search(linia)
        ):
            surowe.append(("C2", nr))
        if _JAVASCRIPT_URL.search(linia):
            surowe.append(("C3", nr))
        if _EVAL.search(linia):
            surowe.append(("C4", nr))
        if _SCRIPT_W_NAPISIE.search(linia) and re.search(r"""["'`]<script""", linia):
            surowe.append(("C1", nr))
    return surowe


def _napisy_py(tekst: str):
    """(indeks linii, treść) napisów z kodu Pythona, bez docstringów
    i komentarzy (``tokenize``). Napis, który jest osobną instrukcją
    (docstring), pomijamy — to dokumentacja, nie HTML wysyłany do strony."""
    poprzedni = tokenize.NEWLINE
    try:
        tokeny = list(tokenize.generate_tokens(io.StringIO(tekst).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return  # plik się nie parsuje — tym zajmie się ruff
    # Sąsiednie napisy ("<a " "onclick=...") Python skleja w jeden —
    # sprawdzamy je razem, zgłaszając pod linią pierwszego kawałka.
    i = 0
    while i < len(tokeny):
        tok = tokeny[i]
        if tok.type != tokenize.STRING:
            if tok.type not in (tokenize.NL, tokenize.COMMENT):
                poprzedni = tok.type
            i += 1
            continue
        kawalki = [tok.string]
        j = i + 1
        while j < len(tokeny) and tokeny[j].type in (
            tokenize.STRING,
            tokenize.NL,
            tokenize.COMMENT,
        ):
            if tokeny[j].type == tokenize.STRING:
                kawalki.append(tokeny[j].string)
            j += 1
        nastepny = tokeny[j].type if j < len(tokeny) else None
        docstring = poprzedni in (
            tokenize.NEWLINE,
            tokenize.INDENT,
            tokenize.DEDENT,
            tokenize.ENCODING,
        ) and nastepny in (tokenize.NEWLINE, tokenize.ENDMARKER)
        if not docstring:
            yield tok.start[0] - 1, "".join(kawalki)
        poprzedni = tokenize.STRING
        i = j


def _trafienia_py(tekst: str) -> list[tuple[str, int]]:
    surowe: list[tuple[str, int]] = []
    for nr, napis in _napisy_py(tekst):
        for m in _SCRIPT_OTWARCIE.finditer(napis):
            atr = m.group("atr")
            typ = _TYP.search(atr)
            if not _SRC.search(atr) and not (
                typ and typ.group("typ").lower() not in _TYPY_JS
            ):
                surowe.append(("C1", nr))
        if "<" in napis and _ATRYBUT_ON.search(napis):
            surowe.append(("C2", nr))
        if _JAVASCRIPT_URL.search(napis):
            surowe.append(("C3", nr))
    return surowe


def _ma_wyjatek(linie: list[str], nr: int) -> tuple[bool, bool]:
    """Zwraca (jest_wyjatek, pusty_powod) dla linii ``nr``."""
    for indeks in (nr, nr - 1):
        if indeks < 0:
            continue
        m = ZNACZNIK_WYJATKU.search(linie[indeks])
        if m:
            powod = re.sub(r"(#\}|\*/|--!?>|%\})\s*$", "", m.group("powod")).strip()
            if len(powod) >= MIN_DLUGOSC_POWODU:
                return True, False
            return False, True
    return False, False


def sprawdz_tekst(plik: str, tekst: str) -> tuple[list[Trafienie], list[BladWyjatku]]:
    """Zwraca trafienia (bez dopuszczonych wyjątkami) i błędne wyjątki."""
    linie = tekst.split("\n")
    if plik.endswith(".html"):
        surowe = _trafienia_html(tekst)
    elif plik.endswith(".js"):
        surowe = _trafienia_js(tekst)
    elif plik.endswith(".py"):
        surowe = _trafienia_py(tekst)
    else:
        surowe = []
    trafienia: list[Trafienie] = []
    bledy: set[BladWyjatku] = set()
    for regula, nr in dict.fromkeys(surowe):
        wyjatek, pusty = _ma_wyjatek(linie, nr)
        if wyjatek:
            continue
        if pusty:
            bledy.add(BladWyjatku(plik, nr + 1))
        trafienia.append(Trafienie(plik, nr + 1, regula, linie[nr]))
    trafienia.sort(key=lambda t: (t.linia, t.regula))
    return trafienia, sorted(bledy, key=lambda b: b.linia)


# ---------------------------------------------------------------------------
# Baseline
# ---------------------------------------------------------------------------


def wczytaj_baseline(sciezka: Path = PLIK_BASELINE) -> Counter:
    if not sciezka.exists():
        return Counter()
    dane = json.loads(sciezka.read_text(encoding="utf-8"))
    licznik: Counter = Counter()
    for wpis in dane["wpisy"]:
        licznik[(wpis["plik"], wpis["regula"], wpis["odcisk"])] += wpis["liczba"]
    return licznik


def zapisz_baseline(trafienia: list[Trafienie], sciezka: Path = PLIK_BASELINE):
    licznik = Counter((t.plik, t.regula, t.odcisk) for t in trafienia)
    wpisy = [
        {"plik": p, "regula": r, "odcisk": o, "liczba": n}
        for (p, r, o), n in sorted(licznik.items())
    ]
    opis = json.dumps(
        "Istniejące miejsca z JavaScriptem, który zablokuje ostra CSP "
        "(bin/ci/check-csp-inline.py). Plik tylko maleje: poprawione miejsca "
        "usuwa --aktualizuj-baseline.",
        ensure_ascii=False,
    )
    linie = ",\n".join("  " + json.dumps(w, ensure_ascii=False) for w in wpisy)
    sciezka.write_text(
        f'{{\n "opis": {opis},\n "wpisy": [\n{linie}\n ]\n}}\n', encoding="utf-8"
    )


def nowe_trafienia(
    trafienia: list[Trafienie], baseline: Counter
) -> tuple[list[Trafienie], Counter]:
    """Zwraca trafienia spoza baseline oraz licznik nieużytych wpisów."""
    pozostale = Counter(baseline)
    nowe = []
    for t in trafienia:
        klucz = (t.plik, t.regula, t.odcisk)
        if pozostale[klucz] > 0:
            pozostale[klucz] -= 1
        else:
            nowe.append(t)
    return nowe, +pozostale


# ---------------------------------------------------------------------------
# Wybór plików i CLI
# ---------------------------------------------------------------------------


def _wzgledna(sciezka: str) -> str:
    p = Path(sciezka)
    if p.is_absolute():
        try:
            p = p.relative_to(KATALOG_REPO)
        except ValueError:
            return p.as_posix()
    return p.as_posix()


def czy_sprawdzac(plik: str) -> bool:
    return plik.endswith(ROZSZERZENIA) and not WYKLUCZONE.search(plik)


def pliki_z_gita() -> list[str]:
    wynik = subprocess.run(
        ["git", "ls-files", "--", "*.js", "*.html", "*.py"],
        cwd=KATALOG_REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    return [p for p in wynik.stdout.splitlines() if czy_sprawdzac(p)]


def przejrzyj(pliki: list[str]) -> tuple[list[Trafienie], list[BladWyjatku]]:
    trafienia: list[Trafienie] = []
    bledy: list[BladWyjatku] = []
    for plik in pliki:
        try:
            tekst = (KATALOG_REPO / plik).read_text(encoding="utf-8")
        except FileNotFoundError:
            continue  # plik usunięty w tym commicie
        except UnicodeDecodeError as exc:
            print(f"{plik}: pomijam, nie UTF-8 ({exc})", file=sys.stderr)
            continue
        t, b = sprawdz_tekst(plik, tekst)
        trafienia.extend(t)
        bledy.extend(b)
    return trafienia, bledy


def _obszar(plik: str) -> str:
    """Do podsumowania: panel admina czy reszta (strony publiczne
    i dla zalogowanych)."""
    if "/templates/admin/" in plik or "/admin/" in plik or plik.endswith("admin.py"):
        return "admin"
    return "poza adminem"


def _wypisz_podsumowanie(trafienia: list[Trafienie]):
    licznik = Counter((_obszar(t.plik), t.regula) for t in trafienia)
    print("Miejsca, które zablokuje ostra CSP (z baseline):")
    for obszar in ("poza adminem", "admin"):
        czesci = ", ".join(
            f"{r}: {licznik[(obszar, r)]}"
            for r in sorted(OPISY)
            if licznik[(obszar, r)]
        )
        suma = sum(n for (o, _), n in licznik.items() if o == obszar)
        print(f"  {obszar:13} {suma:4}  {czesci}")


def _zglos(nowe: list[Trafienie], bledy: list[BladWyjatku], nieuzyte: Counter) -> int:
    kod = 0
    if bledy:
        print(
            f"Komentarz csp-ok bez powodu (min. {MIN_DLUGOSC_POWODU} znaków):",
            file=sys.stderr,
        )
        for b in bledy:
            print(f"  {b.plik}:{b.linia}", file=sys.stderr)
        kod = 1
    if nowe:
        print(
            "Nowy JavaScript, który zablokuje ostra polityka CSP (bez "
            "'unsafe-inline'/'unsafe-eval').\nPrzenieś kod do pliku .js "
            "(dane przez data-* / json_script, zdarzenia przez addEventListener)."
            "\nWyjątek tylko świadomie: komentarz `csp-ok: <powód>` w linii lub "
            "nad nią.\nOpis: docs/deweloper/csp.md",
            file=sys.stderr,
        )
        for t in nowe:
            print(
                f"  {t.plik}:{t.linia}: [{t.regula}] {OPISY[t.regula]}\n"
                f"      {t.tekst.strip()[:120]}",
                file=sys.stderr,
            )
        kod = 1
    if nieuzyte:
        print(
            f"Uwaga: {sum(nieuzyte.values())} wpisów w baseline nie ma już "
            "pokrycia w kodzie — uruchom `python bin/ci/check-csp-inline.py "
            "--aktualizuj-baseline` i dołącz zmianę do commita.",
            file=sys.stderr,
        )
    return kod


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pliki", nargs="*")
    parser.add_argument("--wszystkie", action="store_true")
    parser.add_argument("--pokaz", action="store_true")
    parser.add_argument("--podsumowanie", action="store_true")
    parser.add_argument("--aktualizuj-baseline", action="store_true")
    args = parser.parse_args(argv)

    if args.aktualizuj_baseline:
        trafienia, _ = przejrzyj(pliki_z_gita())
        zapisz_baseline(trafienia)
        print(
            f"Zapisano {len(trafienia)} wystąpień do "
            f"{PLIK_BASELINE.relative_to(KATALOG_REPO)}."
        )
        return 0

    if args.wszystkie or args.podsumowanie or (args.pokaz and not args.pliki):
        pliki = pliki_z_gita()
    else:
        pliki = [p for p in map(_wzgledna, args.pliki) if czy_sprawdzac(p)]

    trafienia, bledy = przejrzyj(pliki)

    if args.pokaz:
        for t in trafienia:
            print(f"{t.plik}:{t.linia}: [{t.regula}] {t.tekst.strip()[:120]}")
        return 0

    if args.podsumowanie:
        _wypisz_podsumowanie(trafienia)
        return 0

    baseline = wczytaj_baseline()
    nowe, nieuzyte = nowe_trafienia(trafienia, baseline)
    sprawdzane = set(pliki)
    nieuzyte = Counter(
        {k: n for k, n in nieuzyte.items() if args.wszystkie or k[0] in sprawdzane}
    )

    return _zglos(nowe, bledy, nieuzyte)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
