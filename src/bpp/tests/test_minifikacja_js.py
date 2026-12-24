"""Minifikacja skryptów inline nie może zmieniać ich składni.

Regresja z bpp.umlub.pl: ``minify-html`` przepisywał ``if (a) { a = null; }``
na ``a&&=null``, czego nie rozumie Chrome < 85 — cały blok przepadał.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory

from django_bpp.minifikacja import minifikuj_html, minifikuj_js_inline
from django_bpp.settings.production import BppMinifyHtmlMiddleware

RE_PRZYPISANIE_LOGICZNE = re.compile(r"(?:&&|\|\||\?\?)=")
RE_SKRYPT = re.compile(r"<script[^>]*>.*?</script[^>]*>", re.DOTALL | re.IGNORECASE)


def _js(html):
    return "".join(RE_SKRYPT.findall(html))


@pytest.mark.parametrize(
    "kod",
    [
        "if (a) { a = null; }",
        "if (a) { a.cancel(); a = null; }",
        "if (a == null) { a = 1; }",
        "if (!a) { a = 1; }",
        "y = (a === null || a === undefined) ? void 0 : a.b;",
    ],
)
def test_skladnia_nie_jest_przepisywana(kod):
    wynik = minifikuj_html(f"<body><script>{kod}</script></body>")
    assert re.sub(r"\s", "", kod).rstrip(";}") in re.sub(r"\s", "", wynik)
    assert not RE_PRZYPISANIE_LOGICZNE.search(wynik)


@pytest.mark.parametrize("koniec", ["</script >", "</script\n>", "</SCRIPT x>"])
def test_nietypowe_zamkniecie_skryptu(koniec):
    html = f"<script>var  x = 1;{koniec}<p>a  // b</p><script>var  y = 2;</script>"
    wynik = minifikuj_js_inline(html)
    assert wynik == f"<script>var x=1;{koniec}<p>a  // b</p><script>var y=2;</script>"


def test_komentarze_i_biale_znaki_znikaja():
    wynik = minifikuj_html(
        "<body><script>\n  // tajne\n  /* blok */\n  var  a  =  1;\n</script></body>"
    )
    assert "tajne" not in wynik and "blok" not in wynik
    assert "var a=1" in wynik


@pytest.mark.parametrize(
    "fragment",
    [
        '<script type="application/json">{"a":  "// nie komentarz"}</script>',
        '<script type="text/x-template"><b>  // nie js </b></script>',
        '<script type="application/ld+json">{"u": "http://x/  y"}</script>',
        '<script src="/a.js">  // zostaje  </script>',
        "<textarea><script>  // tekst  </script></textarea>",
        "<!-- <script>  // w komentarzu -->",
        '<a title="<script>  // w atrybucie">x</a>',
        "<scripty>  // inny znacznik</scripty>",
    ],
)
def test_nie_javascript_zostaje_nietkniety(fragment):
    assert minifikuj_js_inline(fragment) == fragment


def test_komentarz_z_otwarciem_nie_polyka_reszty_strony():
    html = "<!-- <script> --><p>a  //  b</p><script>var  x = 1; // k\n</script>"
    wynik = minifikuj_js_inline(html)
    assert "<p>a  //  b</p>" in wynik
    assert "// k" not in wynik


@pytest.mark.parametrize("typ", ["", ' type="text/javascript"', " type=module"])
def test_typy_javascript_sa_minifikowane(typ):
    wynik = minifikuj_js_inline(f"<script{typ}>var  x = 1; // k\n</script>")
    assert wynik == f"<script{typ}>var x=1;</script>"


@pytest.mark.parametrize(
    "literal",
    [
        "`a  // b\n  ${ c }  d`",
        "'http://x/  y'",
        '"a  /* b */"',
        "/[/]  \\/\\/ x/g",
    ],
)
def test_literaly_zostaja_nietkniete(literal):
    assert literal in minifikuj_js_inline(f"<script>var x = {literal};</script>")


@pytest.mark.parametrize(
    "literal",
    [
        "`a ${ d ? `  x  // y` : '' }  z`",
        "`${ f({a: 1}) + `  // ${ b }` }`",
    ],
)
def test_zagniezdzone_szablony_zostaja_w_calosci(literal):
    """``rjsmin`` ucinał taki kod — skrypt przechodzi bez minifikacji."""
    html = f"<script>var  x = {literal};  // k\n</script>"
    assert minifikuj_js_inline(html) == html
    assert literal in minifikuj_html(f"<body>{html}</body>")


@pytest.mark.timeout(10)
@pytest.mark.parametrize(
    "wzor", ["<a \"<b x='", "<script>", "<!--", "<a b='", "<", "<script></script "]
)
def test_zlosliwy_html_nie_wiesza_serwera(wzor):
    html = wzor * 100_000
    assert minifikuj_js_inline(html) == html


def test_znak_mniejszosci_w_tekscie_nie_blokuje_skryptow():
    html = "<p>antygen <30 IU/dL</p><script>var  x = 1;</script>"
    assert minifikuj_js_inline(html).endswith("<script>var x=1;</script>")


def test_szablony_po_minifikacji_bez_przypisan_logicznych():
    """Wszystkie skrypty inline z szablonów repo, przez produkcyjny middleware.

    Szablon, który SAM używa ``&&=``, też tu padnie — celowo: to ta sama
    awaria w starszych przeglądarkach.
    """
    src = Path(settings.BASE_DIR)
    while src.name != "src":
        src = src.parent
    znalezione, zle = 0, []
    for plik in src.glob("*/templates/**/*.html"):
        skrypty = _js(plik.read_text(encoding="utf-8"))
        if not skrypty:
            continue
        znalezione += 1
        odpowiedz = HttpResponse(f"<html><body>{skrypty}</body></html>")
        BppMinifyHtmlMiddleware(HttpResponse).maybe_minify(
            RequestFactory().get("/"), odpowiedz
        )
        if RE_PRZYPISANIE_LOGICZNE.search(_js(odpowiedz.content.decode())):
            zle.append(str(plik))
    assert znalezione > 50
    assert not zle


def test_skrypty_nie_szukaja_przycisku_tylko_po_type_submit():
    """Minifikacja usuwa z ``<button>`` domyślne ``type="submit"``, więc sam
    selektor po tym atrybucie działa w dev, a na produkcji nic nie znajduje
    (tak nie działał klucz sprzętowy w 202612.1435rc1)."""
    import re
    from pathlib import Path

    import bpp

    html = minifikuj_html('<form><button type="submit">Zapisz</button></form>')
    assert "submit" not in html

    selektor = re.compile(
        r"""(querySelector(All)?|closest|matches|find|\$)\(.*submit"""
    )
    zle = []
    for plik in Path(bpp.__file__).parent.parent.glob("*/static/**/*.js"):
        if plik.name.endswith(".min.js") or "dist" in plik.parts:
            continue
        for nr, linia in enumerate(plik.read_text(errors="replace").splitlines(), 1):
            if (
                selektor.search(linia)
                and re.search(r"""type=\\?["']?submit""", linia)
                and "button:not([type])" not in linia
                and "input[type=submit]" not in linia
            ):
                zle.append(f"{plik}:{nr}: {linia.strip()[:120]}")
    assert not zle, "\n".join(zle)
