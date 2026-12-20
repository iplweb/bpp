"""bin/ci/check-csp-inline.py: reguła pre-commit wykrywająca JavaScript,
który zablokuje ostra polityka CSP."""

import importlib.util
import sys
from collections import Counter
from pathlib import Path

import pytest

_SCIEZKA = Path(__file__).resolve().parents[3] / "bin" / "ci" / "check-csp-inline.py"
if not _SCIEZKA.exists():
    # Obraz test-runnera w CI ma tylko src/, bez bin/; sam skrypt biegnie
    # w jobie „Lint changed files”.
    pytest.skip("bin/ not available in this environment", allow_module_level=True)
_spec = importlib.util.spec_from_file_location("check_csp_inline", _SCIEZKA)
modul = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = modul
_spec.loader.exec_module(modul)


def reguly(plik, tekst):
    trafienia, _ = modul.sprawdz_tekst(plik, tekst)
    return [t.regula for t in trafienia]


@pytest.mark.parametrize(
    ("kod", "oczekiwane"),
    [
        # C1: wykonywalny <script> bez src
        ("<script>alert(1)</script>", ["C1"]),
        ('<script type="text/javascript">\nx()\n</script>', ["C1"]),
        ("<script\n    defer>x()</script>", ["C1"]),
        ("<script src=\"{% static 'a.js' %}\"></script>", []),
        ('<script\n  src="/a.js" defer></script>', []),
        ('<script type="application/json" id="d">{}</script>', []),
        ('{{ dane|json_script:"dane" }}', []),
        ('<script type="speculationrules">{}</script>', []),
        ("{# <script>x()</script> #}", []),
        ("<!-- <script>x()</script> -->", []),
        # Przeglądarka kończy komentarz także na „--!>”.
        ("<!-- x --!><script>x()</script>", ["C1"]),
        # C2: atrybuty zdarzeń
        ('<button onclick="go()">', ["C2"]),
        ("<form onsubmit='return confirm(\"?\")'>", ["C2"]),
        ('<form {% if x %}onsubmit="return confirm(1)"{% endif %}>', ["C2"]),
        ('<input oninput="{{ f }}">', ["C2"]),
        ('<button data-confirm="Na pewno?">', []),
        ('<div data-online="1">', []),
        # C3: adresy javascript:
        ('<a href="javascript:void(0)">', ["C3"]),
        ("<a href='javascript:x()'>", ["C3"]),
        ('<a href="#" data-action="x">', []),
        # C4: eval w skrypcie inline
        ("<script>\neval(kod);\n</script>", ["C1", "C4"]),
    ],
)
def test_szablon(kod, oczekiwane):
    assert reguly("src/app/templates/app/x.html", kod) == oczekiwane


@pytest.mark.parametrize(
    ("kod", "oczekiwane"),
    [
        ("eval(kod);", ["C4"]),
        ("var f = new Function('a', kod);", ["C4"]),
        ("setTimeout('odswiez()', 100);", ["C4"]),
        ("setTimeout(odswiez, 100);", []),
        ("setInterval(function () {}, 100);", []),
        ("obj.evaluate(x);", []),
        ("el.setAttribute('onclick', kod);", ["C2"]),
        ("el.onclick = function () {};", []),
        ("el.addEventListener('click', f);", []),
        ("var h = '<a onclick=\"x()\">';", ["C2"]),
        ("a.href = 'javascript:void(0)';", ["C3"]),
        ("if (url.indexOf('javascript:') === 0) {}", []),
        ("var s = '<script>alert(1)</script>';", ["C1"]),
        ("// dawniej onclick=\"x()\" w szablonie", []),
    ],
)
def test_js(kod, oczekiwane):
    assert reguly("src/app/static/app/js/x.js", kod) == oczekiwane


@pytest.mark.parametrize(
    ("kod", "oczekiwane"),
    [
        ("x = format_html('<script>alert({})</script>', a)", ["C1"]),
        ("x = format_html('<a href=\"{}\" onclick=\"go()\">', u)", ["C2"]),
        # Sklejane napisy — jak dawny link autoryzacji PBN.
        ("x = format_html(\n    '<a href=\"{}\" '\n    'onclick=\"go()\">', u)\n", ["C2"]),
        ("x = '<a href=\"javascript:x()\">'", ["C3"]),
        ("x = '<script type=\"application/json\">{}</script>'", []),
        ("x = '<script src=\"/a.js\"></script>'", []),
        ('def f():\n    """Usuwa ``<script>`` i onclick="x" z tytułu."""\n', []),
        ("# <script>alert(1)</script>", []),
        ("if 'javascript:' in wartosc:\n    pass\n", []),
        ("models.ForeignKey(X, on_delete=models.CASCADE)", []),
    ],
)
def test_python(kod, oczekiwane):
    assert reguly("src/app/views.py", kod) == oczekiwane


def test_wyjatek_z_powodem():
    kod = "{# csp-ok: biblioteka X wymaga konfiguracji w stronie #}\n<script>x()</script>"
    assert reguly("src/a/templates/a.html", kod) == []


def test_wyjatek_bez_powodu_to_blad():
    trafienia, bledy = modul.sprawdz_tekst("src/a/x.js", "eval(x); // csp-ok")
    assert [t.regula for t in trafienia] == ["C4"]
    assert [b.linia for b in bledy] == [1]


def test_baseline_przepuszcza_istniejace_i_lapie_nowe():
    stary = "<script>a()</script>"
    trafienia, _ = modul.sprawdz_tekst("src/a/templates/a.html", stary)
    baseline = Counter((t.plik, t.regula, t.odcisk) for t in trafienia)

    nowy = stary + "\n<button onclick=\"b()\">"
    trafienia, _ = modul.sprawdz_tekst("src/a/templates/a.html", nowy)
    nowe, nieuzyte = modul.nowe_trafienia(trafienia, baseline)
    assert [t.regula for t in nowe] == ["C2"]
    assert not nieuzyte


@pytest.mark.parametrize(
    "plik",
    [
        "node_modules/x/a.js",
        "src/bpp/static/grappelli/x.js",
        "src/app/tests/test_x.py",
        "src/app/migrations/0001_x.py",
        "src/bpp/static/bpp/js/dist/bundle.js",
    ],
)
def test_wykluczone_pliki(plik):
    assert not modul.czy_sprawdzac(plik)


def test_repo_zgodne_z_baseline():
    """Cały kod repozytorium: żadnego trafienia spoza baseline."""
    trafienia, bledy = modul.przejrzyj(modul.pliki_z_gita())
    nowe, _ = modul.nowe_trafienia(trafienia, modul.wczytaj_baseline())
    assert not bledy
    assert not nowe, "\n".join(f"{t.plik}:{t.linia} [{t.regula}]" for t in nowe)
