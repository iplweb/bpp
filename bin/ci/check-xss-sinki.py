#!/usr/bin/env python
"""Wykrywa nowe miejsca, w których dane mogą trafić do strony jako HTML.

Skrypt przegląda pliki JS, szablony Django i moduły Pythona i szuka
wzorców, przez które tekst z bazy łatwo wstawić do strony jako HTML zamiast
jako tekst (``innerHTML``, jQuery ``.html()``, ``|safe``, ``mark_safe`` itd.).
Reguły i ich kody opisuje ``docs/deweloper/ochrona-przed-xss.md``.

Istniejące wystąpienia są zapisane w ``bin/ci/xss-sinki-baseline.json`` (odcisk
znormalizowanej linii, bez numeru linii, z licznikiem) i nie blokują commita.
Nowe wystąpienie trzeba poprawić albo świadomie dopuścić komentarzem
``xss-ok: <powód>`` (lub ``bezpieczne-html: <powód>``) w tej samej linii albo
w linii bezpośrednio nad nią; powód musi mieć co najmniej 10 znaków.

Użycie::

    bin/ci/check-xss-sinki.py PLIK...          # pre-commit: tylko podane pliki
    bin/ci/check-xss-sinki.py --wszystkie      # CI: wszystkie pliki z gita
    bin/ci/check-xss-sinki.py --pokaz [PLIK..] # wszystkie trafienia, z baseline
    bin/ci/check-xss-sinki.py --aktualizuj-baseline

Tylko biblioteka standardowa (pre-commit: ``language: python``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KATALOG_REPO = Path(__file__).resolve().parents[2]
PLIK_BASELINE = KATALOG_REPO / "bin" / "ci" / "xss-sinki-baseline.json"

MIN_DLUGOSC_POWODU = 10

# Pliki, których nie sprawdzamy: biblioteki obce (vendorowane), wyniki
# budowania, testy (celowo zawierają ładunki), migracje, wygenerowane strony.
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

ZNACZNIK_WYJATKU = re.compile(r"(?:xss-ok|bezpieczne-html)\s*:?(?P<powod>.*)")

OPISY = {
    "J1": "innerHTML/outerHTML przypisane z wartości, która nie jest stałym "
    "tekstem — użyj textContent albo budowania węzłów",
    "J2": "insertAdjacentHTML z wartością, która nie jest stałym tekstem — "
    "użyj insertAdjacentText albo węzłów",
    "J3": "jQuery .html(x) z wartością, która nie jest stałym tekstem — użyj .text(x)",
    "J4": "jQuery .append/.prepend/.after/... ze sklejanym HTML-em — "
    "zbuduj element i ustaw .text()",
    "J5": "$('<...' + dane) — tworzenie HTML-a ze sklejanego tekstu",
    "J6": "select2: escapeMarkup zwraca wejście bez zmian",
    "J7": "document.write",
    "J8": "DataTables render zwraca HTML sklejony z danymi — escapuj dane "
    "(np. $.fn.dataTable.render.text())",
    "J10": "data-html na widżecie select2/DAL — etykiety będą wstawiane jako HTML",
    "T1": "|safe / autoescape off — sprawdź, czy wartość na pewno jest "
    "oczyszczona (safe_tytul / safe_opis)",
    "T2": "{{ }} w <script> bez |escapejs — użyj |escapejs albo json_script",
    "T3": "{{ }} w atrybucie zdarzenia, javascript: albo hx-vals",
    "T4": "{{ adres }} w href/src — adres z danych może mieć schemat javascript:",
    "P1": "mark_safe/SafeString z wartością, która nie jest stałym tekstem — "
    "użyj format_html albo escape()",
    "P2": "format_html z szablonem, który nie jest stałym tekstem (f-string, "
    "zmienna) — dane przekaż jako argumenty",
    "P3": "HttpResponse ze sklejanym HTML-em",
}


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


# ---------------------------------------------------------------------------
# Pomocnicze: literały i argumenty
# ---------------------------------------------------------------------------

_LITERAL_JS = re.compile(
    r"""^(?:
        '(?:[^'\\]|\\.)*'
      | "(?:[^"\\]|\\.)*"
      | `(?:[^`\\$]|\\.|\$(?!\{))*`
    )$""",
    re.X,
)

_LITERAL_PY = re.compile(
    r"""^(?:[rRbB]?)(?:
        '(?:[^'\\]|\\.)*'
      | "(?:[^"\\]|\\.)*"
    )$""",
    re.X,
)


def _jest_literalem_js(wyrazenie: str) -> bool:
    w = wyrazenie.strip().rstrip(";").strip()
    m = re.match(r"^(?:gettext|interpolate|ngettext|pgettext)\((.*)\)$", w, re.S)
    if m and re.match(r"^gettext\(", w):
        w = m.group(1).strip()
    return bool(_LITERAL_JS.match(w))


def _jest_literalem_py(wyrazenie: str) -> bool:
    w = wyrazenie.strip().rstrip(",").strip()
    if _LITERAL_PY.match(w):
        return True
    # Sąsiadujące literały ("a" "b") i tłumaczenia stałych tekstów.
    m = re.match(r"^(?:_|gettext|gettext_lazy|pgettext)\((.*)\)$", w, re.S)
    if m:
        return _jest_literalem_py(m.group(1))
    czesci = re.findall(r"""[rRbB]?(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")""", w)
    return bool(czesci) and re.sub(r"\s+", "", w) == "".join(
        re.sub(r"\s+", "", c) for c in czesci
    )


def _argument(tekst: str, start: int) -> str:
    """Zwraca tekst od ``start`` (po nawiasie otwierającym) do nawiasu
    zamykającego. Bez domknięcia — resztę tekstu."""
    glebokosc = 0
    cudzyslow = None
    i = start
    while i < len(tekst):
        z = tekst[i]
        if cudzyslow:
            if z == "\\":
                i += 2
                continue
            if z == cudzyslow:
                cudzyslow = None
        elif z in "'\"`":
            cudzyslow = z
        elif z in "([{":
            glebokosc += 1
        elif z in ")]}":
            if glebokosc == 0:
                return tekst[start:i]
            glebokosc -= 1
        i += 1
    return tekst[start:]


def _pierwszy_argument(arg: str) -> str:
    """Pierwszy argument z listy oddzielonej przecinkami (poziom zero)."""
    glebokosc = 0
    cudzyslow = None
    i = 0
    while i < len(arg):
        z = arg[i]
        if cudzyslow:
            if z == "\\":
                i += 2
                continue
            if z == cudzyslow:
                cudzyslow = None
        elif z in "'\"`":
            cudzyslow = z
        elif z in "([{":
            glebokosc += 1
        elif z in ")]}":
            glebokosc -= 1
        elif z == "," and glebokosc == 0:
            return arg[:i]
        i += 1
    return arg


def _drugi_argument(arg: str) -> str:
    pierwszy = _pierwszy_argument(arg)
    return arg[len(pierwszy) + 1 :] if len(pierwszy) < len(arg) else ""


# ---------------------------------------------------------------------------
# Reguły JS
# ---------------------------------------------------------------------------

_INNER = re.compile(r"\.(?:inner|outer)HTML\s*\+?=(?!=)\s*(?P<rhs>.*)$")
_ADJACENT = re.compile(r"\.insertAdjacentHTML\s*\(")
_HTML = re.compile(r"\.html\s*\(")
_WSTAWIANIE = re.compile(
    r"\.(?:append|prepend|after|before|replaceWith|replaceAll|wrap|wrapAll|"
    r"wrapInner|appendTo|prependTo|insertAfter|insertBefore)\s*\("
)
_JQ = re.compile(r"(?:\$|jQuery)\s*\(")
_ESCAPE_MARKUP = re.compile(
    r"escapeMarkup\s*:\s*(?:function\s*\(\s*(?P<a>\w+)\s*\)\s*\{\s*return\s+"
    r"(?P=a)\s*;?\s*\}|\(?\s*(?P<b>\w+)\s*\)?\s*=>\s*(?P=b)\b(?!\s*[.(\[]))"
)
_DOCUMENT_WRITE = re.compile(r"\bdocument\.write(?:ln)?\s*\(")
_RENDER = re.compile(r"\brender\s*:\s*(?:function\b|\(|\w+\s*=>)")
_DATA_HTML = re.compile(r"""data-html\b|["']data-html["']|dataset\.html\b""")
# Prosty element bez danych, np. $('<td>') lub $("<span/>") — nie liczy się
# jako sklejanie HTML-a.
_PROSTY_ELEMENT = re.compile(
    r"""(?:\$|jQuery)\s*\(\s*(['"])<\w+(?:\s+[\w-]+=\\?["'][^"']*\\?["'])*\s*/?>"""
    r"""(?:</\w+>)?\1\s*\)"""
)


_KOMENTARZ_JS = re.compile(r"^\s*(?://|/\*|\*)")
_KOMENTARZ_SZABLONU = re.compile(
    r"\{#.*?#\}|<!--.*?-->|\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}"
)


def _sklejany(arg: str) -> bool:
    bez_napisow = re.sub(
        r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`(?:[^`\\]|\\.)*`""", "''", arg
    )
    return "+" in bez_napisow or "${" in arg


def _j1(linie: list[str], nr: int, dalej: str) -> bool:
    m = _INNER.search(linie[nr])
    if not m:
        return False
    rhs = m.group("rhs").strip()
    if not rhs and nr + 1 < len(linie):
        rhs = linie[nr + 1].strip()
    return bool(rhs) and not _jest_literalem_js(rhs)


def _j2(linie: list[str], nr: int, dalej: str) -> bool:
    return any(
        not _jest_literalem_js(_drugi_argument(_argument(dalej, m.end())))
        for m in _ADJACENT.finditer(linie[nr])
    )


def _j3(linie: list[str], nr: int, dalej: str) -> bool:
    for m in _HTML.finditer(linie[nr]):
        arg = _argument(dalej, m.end()).strip()
        if arg and not _jest_literalem_js(arg):
            return True
    return False


def _j4(linie: list[str], nr: int, dalej: str) -> bool:
    for m in _WSTAWIANIE.finditer(linie[nr]):
        arg = _PROSTY_ELEMENT.sub("$()", _argument(dalej, m.end()))
        if "<" in arg and _sklejany(arg):
            return True
    return False


def _j5(linie: list[str], nr: int, dalej: str) -> bool:
    for m in _JQ.finditer(linie[nr]):
        arg = _argument(dalej, m.end()).strip()
        if re.match(r"""^['"`]\s*<""", arg) and _sklejany(_pierwszy_argument(arg)):
            return True
    return False


def _j6(linie: list[str], nr: int, dalej: str) -> bool:
    return "escapeMarkup" in linie[nr] and bool(_ESCAPE_MARKUP.search(dalej))


def _j7(linie: list[str], nr: int, dalej: str) -> bool:
    return bool(_DOCUMENT_WRITE.search(linie[nr]))


def _j10(linie: list[str], nr: int, dalej: str) -> bool:
    return bool(_DATA_HTML.search(linie[nr]))


_REGULY_JS_LINII = (
    ("J1", _j1),
    ("J2", _j2),
    ("J3", _j3),
    ("J4", _j4),
    ("J5", _j5),
    ("J6", _j6),
    ("J7", _j7),
    ("J10", _j10),
)


def _j8(linie: list[str], nr: int) -> list[int]:
    """DataTables ``render``: linie ``return`` ze sklejanym HTML-em."""
    if not _RENDER.search(linie[nr]):
        return []
    wynik = []
    for j in range(nr, min(nr + 20, len(linie))):
        if j > nr and _RENDER.search(linie[j]):
            break
        kod = linie[j]
        if re.search(r"\breturn\b", kod) and "<" in kod and _sklejany(kod):
            wynik.append(j)
    return wynik


def _reguly_js(linie: list[str], nr: int) -> list[tuple[str, int]]:
    """Reguły JS dla linii o indeksie ``nr``. Zwraca (reguła, indeks linii)."""
    if _KOMENTARZ_JS.match(linie[nr]):
        return []
    dalej = "\n".join(linie[nr : nr + 4])
    wyniki = [(kod, nr) for kod, regula in _REGULY_JS_LINII if regula(linie, nr, dalej)]
    wyniki.extend(("J8", j) for j in _j8(linie, nr))
    return wyniki


# ---------------------------------------------------------------------------
# Reguły szablonów
# ---------------------------------------------------------------------------

_SAFE = re.compile(r"\|\s*safe(?:seq)?\b(?!_)|\{%\s*autoescape\s+off\s*%\}")
_ZMIENNA = re.compile(r"\{\{(?P<w>.*?)\}\}")
_ATRYBUT_ZDARZENIA = re.compile(
    r"""(?:\s|^)(?:on[a-z]+|hx-on[\w:.-]*|x-on:[\w.-]+|@[\w.:-]+|hx-vals|"""
    r"""hx-headers)\s*=\s*(?P<q>["'])(?P<w>(?:(?!(?P=q)).)*\{\{(?:(?!(?P=q)).)*)"""
    r"""(?P=q)"""
)
_JAVASCRIPT_URL = re.compile(
    r"""=\s*(?P<q>["'])\s*javascript:(?:(?!(?P=q)).)*\{\{""", re.I
)
# Adres strony WWW wpisany przez użytkownika (pola ``www``, ``public_www``,
# ``adres_www``...) na początku href/src bez filtra ``|bezpieczny_url``.
_ADRES_Z_DANYCH = re.compile(
    r"""\b(?:href|src|action|formaction)\s*=\s*["']?\s*\{\{\s*"""
    r"""[\w.]*\b\w*www\s*(?:\|(?!\s*bezpieczny_url)[^}|]*)*\}\}"""
)
# Wartości w <script> uznawane za bezpieczne bez |escapejs.
_BEZPIECZNE_W_SKRYPCIE = re.compile(
    r"""\|\s*(?:escapejs|json_script|jsonify|length|floatformat|unlocalize|yesno|"""
    r"""date|time|add|stringformat|default_if_none:\s*["']?null|"""
    r"""default:\s*["']?(?:null|0|false|true)["']?\s*$)|"""
    r"""(?:^|\.)(?:pk|id|\w+_id|\w+_pk|count|rok|year)\s*(?:\|[^|]*)?$|"""
    r"""^\s*(?:csrf_token|STATIC_URL|MEDIA_URL|LANGUAGE_CODE|forloop\.\w+)\s*$"""
)


_BEZPIECZNE_W_ATRYBUCIE = re.compile(
    r"""^\s*(?:csrf_token|[\w.]*\.(?:pk|id)|\w+_(?:pk|id))\s*$"""
)


def _reguly_szablonu(linia: str, w_skrypcie: bool) -> list[str]:
    wyniki = []
    if _SAFE.search(linia):
        wyniki.append("T1")
    if w_skrypcie and not re.search(r"\{%\s*filter\s+escapejs", linia):
        for m in _ZMIENNA.finditer(linia):
            wyr = m.group("w").strip()
            # ``|safe`` w skrypcie zgłasza już T1.
            if not _BEZPIECZNE_W_SKRYPCIE.search(wyr) and not _SAFE.search(wyr):
                wyniki.append("T2")
                break
    for m in _ATRYBUT_ZDARZENIA.finditer(linia):
        if any(
            not _BEZPIECZNE_W_ATRYBUCIE.match(z.group("w"))
            for z in _ZMIENNA.finditer(m.group("w"))
        ):
            wyniki.append("T3")
            break
    else:
        if _JAVASCRIPT_URL.search(linia):
            wyniki.append("T3")
    if _ADRES_Z_DANYCH.search(linia):
        wyniki.append("T4")
    return wyniki


# ---------------------------------------------------------------------------
# Reguły Pythona
# ---------------------------------------------------------------------------

_MARK_SAFE = re.compile(r"\b(?:mark_safe|SafeString|SafeText)\s*\(")
_FORMAT_HTML = re.compile(r"\bformat_html\s*\(")
_HTTP_RESPONSE = re.compile(r"\bHttpResponse\s*\(")


def _wywolania_z_nieliteralem(linia: str, dalej: str, wzorzec: re.Pattern) -> bool:
    """Czy któreś wywołanie ``wzorzec(`` w linii ma pierwszy argument
    inny niż stały tekst."""
    for m in wzorzec.finditer(linia):
        if linia[: m.start()].rstrip().endswith("def"):
            continue
        arg = _pierwszy_argument(_argument(dalej, m.end())).strip()
        if arg and not _jest_literalem_py(arg):
            return True
    return False


def _p3(linia: str, dalej: str) -> bool:
    for m in _HTTP_RESPONSE.finditer(linia):
        arg = _pierwszy_argument(_argument(dalej, m.end()))
        if "<" in arg and re.search(r"""\bf["']|\+|%\s*[\w(]|\.format\(""", arg):
            return True
    return False


def _reguly_py(linie: list[str], nr: int) -> list[str]:
    linia = linie[nr]
    if linia.lstrip().startswith(("#", "import ", "from ")):
        return []
    dalej = "\n".join(linie[nr : nr + 12])
    wyniki = []
    if _wywolania_z_nieliteralem(linia, dalej, _MARK_SAFE):
        wyniki.append("P1")
    if _wywolania_z_nieliteralem(linia, dalej, _FORMAT_HTML):
        wyniki.append("P2")
    if _p3(linia, dalej):
        wyniki.append("P3")
    if _DATA_HTML.search(linia):
        wyniki.append("J10")
    return wyniki


# ---------------------------------------------------------------------------
# Przegląd pliku
# ---------------------------------------------------------------------------

_SCRIPT_OTWARCIE = re.compile(r"<script\b(?P<atr>[^>]*)>", re.I)
_SCRIPT_ZAMKNIECIE = re.compile(r"</script\s*>", re.I)
_TYP_SKRYPTU = re.compile(r"""\btype\s*=\s*["']?(?P<typ>[\w/+.-]+)""", re.I)
_TYPY_JS = {"text/javascript", "application/javascript", "module", "text/ecmascript"}


def _skrypt_z_danymi(atrybuty: str) -> bool:
    """``<script type="application/json">``, szablony itp. — nie JS."""
    m = _TYP_SKRYPTU.search(atrybuty)
    return bool(m) and m.group("typ").lower() not in _TYPY_JS


def _linie_skryptow(linie: list[str]) -> list[bool]:
    """Dla każdej linii szablonu: czy należy do bloku ``<script>`` z JS."""
    wynik = []
    stan = None  # None | "js" | "dane"
    for linia in linie:
        js_w_linii = stan == "js"
        pozycja = 0
        while True:
            if stan:
                m = _SCRIPT_ZAMKNIECIE.search(linia, pozycja)
                if not m:
                    break
                stan = None
                pozycja = m.end()
            else:
                m = _SCRIPT_OTWARCIE.search(linia, pozycja)
                if not m:
                    break
                atr = m.group("atr")
                if re.search(r"\bsrc\s*=", atr):
                    stan = "zewn"
                elif _skrypt_z_danymi(atr):
                    stan = "dane"
                else:
                    stan = "js"
                    js_w_linii = True
                pozycja = m.end()
        wynik.append(js_w_linii)
    return wynik


def _ma_wyjatek(linie: list[str], nr: int) -> tuple[bool, bool]:
    """Zwraca (jest_wyjatek, pusty_powod) dla linii ``nr``."""
    for indeks in (nr, nr - 1):
        if indeks < 0:
            continue
        m = ZNACZNIK_WYJATKU.search(linie[indeks])
        if m:
            powod = re.sub(r"(#\}|\*/|-->|%\})\s*$", "", m.group("powod")).strip()
            if len(powod) >= MIN_DLUGOSC_POWODU:
                return True, False
            return False, True
    return False, False


def _surowe_trafienia(plik: str, linie: list[str]) -> list[tuple[str, int]]:
    """Wszystkie (reguła, indeks linii), przed uwzględnieniem wyjątków."""
    surowe: list[tuple[str, int]] = []
    if plik.endswith(".js"):
        for nr in range(len(linie)):
            surowe.extend(_reguly_js(linie, nr))
    elif plik.endswith(".html"):
        # Komentarze szablonu nie są kodem; znaczniki wyjątków czytamy jednak
        # z oryginalnych linii (``{# xss-ok: ... #}``).
        kod = [_KOMENTARZ_SZABLONU.sub("", linia) for linia in linie]
        skrypt = _linie_skryptow(kod)
        for nr, linia in enumerate(kod):
            if skrypt[nr]:
                surowe.extend(_reguly_js(kod, nr))
            elif _DATA_HTML.search(linia):
                surowe.append(("J10", nr))
            surowe.extend((r, nr) for r in _reguly_szablonu(linia, skrypt[nr]))
    elif plik.endswith(".py"):
        for nr in range(len(linie)):
            surowe.extend((r, nr) for r in _reguly_py(linie, nr))
    return list(dict.fromkeys(surowe))


def sprawdz_tekst(plik: str, tekst: str) -> tuple[list[Trafienie], list[BladWyjatku]]:
    """Zwraca trafienia (bez dopuszczonych wyjątkami) i błędne wyjątki."""
    # Nie splitlines(): dzieli też na U+2028/U+2029 i inne znaki, które
    # bywają w literałach — numery linii rozjechałyby się z edytorem.
    linie = tekst.split("\n")
    trafienia: list[Trafienie] = []
    bledy: set[BladWyjatku] = set()
    for regula, nr in _surowe_trafienia(plik, linie):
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
    dane = {
        "opis": "Istniejące wystąpienia wzorców sprawdzanych przez "
        "bin/ci/check-xss-sinki.py. Plik tylko maleje: poprawione miejsca "
        "usuwa --aktualizuj-baseline.",
        "wpisy": wpisy,
    }
    # Jeden wpis w linii: czytelny diff przy zmianach baseline.
    linie = ",\n".join("  " + json.dumps(w, ensure_ascii=False) for w in dane["wpisy"])
    opis = json.dumps(dane["opis"], ensure_ascii=False)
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
        sciezka = KATALOG_REPO / plik
        try:
            tekst = sciezka.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue  # plik usunięty w tym commicie
        except UnicodeDecodeError as exc:
            print(f"{plik}: pomijam, nie UTF-8 ({exc})", file=sys.stderr)
            continue
        t, b = sprawdz_tekst(plik, tekst)
        trafienia.extend(t)
        bledy.extend(b)
    return trafienia, bledy


def _wypisz(trafienia: list[Trafienie], naglowek: str):
    print(naglowek, file=sys.stderr)
    for t in trafienia:
        print(
            f"  {t.plik}:{t.linia}: [{t.regula}] {OPISY[t.regula]}\n"
            f"      {t.tekst.strip()[:120]}",
            file=sys.stderr,
        )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pliki", nargs="*")
    parser.add_argument("--wszystkie", action="store_true")
    parser.add_argument("--pokaz", action="store_true")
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

    if args.wszystkie or (args.pokaz and not args.pliki):
        pliki = pliki_z_gita()
    else:
        pliki = [p for p in map(_wzgledna, args.pliki) if czy_sprawdzac(p)]

    trafienia, bledy = przejrzyj(pliki)

    if args.pokaz:
        for t in trafienia:
            print(f"{t.plik}:{t.linia}: [{t.regula}] {t.tekst.strip()[:120]}")
        return 0

    baseline = wczytaj_baseline()
    nowe, nieuzyte = nowe_trafienia(trafienia, baseline)
    sprawdzane = set(pliki)
    nieuzyte = Counter(
        {k: n for k, n in nieuzyte.items() if args.wszystkie or k[0] in sprawdzane}
    )

    kod = 0
    if bledy:
        print(
            f"Komentarz xss-ok bez powodu (min. {MIN_DLUGOSC_POWODU} znaków):",
            file=sys.stderr,
        )
        for b in bledy:
            print(f"  {b.plik}:{b.linia}", file=sys.stderr)
        kod = 1
    if nowe:
        _wypisz(
            nowe,
            "Nowe miejsca, w których dane mogą trafić do strony jako HTML.\n"
            "Popraw (tekst zamiast HTML-a) albo, jeśli wartość jest na pewno "
            "bezpieczna, dopisz w linii lub nad nią komentarz\n"
            "`xss-ok: <powód>`. Opis reguł: docs/deweloper/ochrona-przed-xss.md",
        )
        kod = 1
    if nieuzyte:
        print(
            f"Uwaga: {sum(nieuzyte.values())} wpisów w baseline nie ma już "
            "pokrycia w kodzie — uruchom `python bin/ci/check-xss-sinki.py "
            "--aktualizuj-baseline` i dołącz zmianę do commita.",
            file=sys.stderr,
        )
    return kod


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
