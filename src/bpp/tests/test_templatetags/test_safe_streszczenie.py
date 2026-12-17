"""Regresja layoutu rekordu rozbijanego przez treść streszczenia.

Streszczenia importowane z zewnątrz zawierają operatory porównania wpisane
wprost w tekst (np. ``<30 IU/dL``). Renderowane przez ``|safe`` i przepuszczone
przez produkcyjny minifikator HTML (``django-minify-html``) ``<`` bez
zamykającego ``>`` był traktowany jak otwarcie znacznika, który połykał dalszy
markup (w tym zamykające ``</p></div>``) — prawa kolumna rekordu lądowała
wewnątrz lewej i strona zlewała się do jednej kolumny.

Filtr ``|safe_streszczenie`` escape'uje te operatory, więc minifikator widzi
poprawny, zbalansowany HTML.
"""

import lxml.html
from django.template import Context, Template

from django_bpp.minifikacja import minifikuj_html

# Fragment realnego streszczenia (rekord 586 z bpp.ihit.waw.pl), który rozbijał
# layout: '<' jako operator "mniejsze niż", bez zamykającego '>'.
BROKEN_ABSTRACT = (
    "VWD1 with a VWF antigen level (VWF:Ag) of <30IU/dL or <40IU/dL, "
    "in which about 80% of patients exhibited VWF gene mutations."
)

PAGE_TEMPLATE = (
    "{% load prace %}"
    "<div class='columns'>"
    "<div class='left-column'><p class='abstract'>"
    "{{ abstract|FILTER }}"
    "</p></div>"
    "<div class='right-column'>RIGHT_COLUMN_MARKER</div>"
    "</div>"
)


def _render_and_minify(filter_expr, abstract):
    template_str = PAGE_TEMPLATE.replace("FILTER", filter_expr)
    rendered = Template(template_str).render(Context({"abstract": abstract}))
    return minifikuj_html(
        "<!DOCTYPE html><html><body>" + rendered + "</body></html>"
    )


def _columns(html):
    tree = lxml.html.fromstring(html)
    left = tree.xpath("//div[contains(@class,'left-column')]")[0]
    right = tree.xpath("//div[contains(@class,'right-column')]")[0]
    return left, right


def test_safe_streszczenie_keeps_columns_separate_after_minify():
    html = _render_and_minify("safe_streszczenie", BROKEN_ABSTRACT)
    left, right = _columns(html)

    # prawa kolumna MUSI być rodzeństwem lewej, a nie jej dzieckiem
    assert right not in left.iter(), (
        "right-column wessana do left-column -- streszczenie zjadło "
        "zamykające znaczniki (regresja layoutu jednokolumnowego)"
    )
    # operatory porównania przetrwały jako czytelny tekst, bez utraty treści
    assert "&lt;30IU/dL" in html
    assert "<30IU/dL" in left.text_content()
    assert "80% of patients exhibited" in left.text_content()


def test_raw_safe_breaks_columns_after_minify():
    """Dokumentuje pierwotny błąd i potwierdza, że powyższy test ma "zęby".

    Surowe ``|safe`` + minifikator wsysa zamykające znaczniki, więc prawa
    kolumna staje się potomkiem lewej.
    """
    html = _render_and_minify("safe", BROKEN_ABSTRACT)
    left, right = _columns(html)
    assert right in left.iter()


# Streszczenie z PBN (rekord 9768 z bpp.apoz.edu.pl): HTML z Worda zakodowany
# jako tekst i owinięty w ``<ns3:p>``. Bez rozkodowania strona pokazywała
# dosłowne „<p style=...><span ...>”.
ZAKODOWANY_Z_PBN = (
    '<ns3:p>&lt;p style="margin-bottom:8px; text-align:justify"&gt;'
    '&lt;span lang="EN-GB" style="font-family:&amp;quot;Times New Roman'
    '&amp;quot;,serif"&gt;Oil lubrication reduces friction at &lt;90C.'
    "&lt;/span&gt;&lt;/p&gt;</ns3:p>"
)


def test_safe_streszczenie_rozkodowuje_html_zakodowany_jako_tekst():
    from bpp.util import safe_streszczenie_html

    wynik = safe_streszczenie_html(ZAKODOWANY_Z_PBN)

    assert "&lt;p" not in wynik
    assert "&lt;span" not in wynik
    assert "ns3" not in wynik
    assert wynik.startswith("<p>")
    assert "Oil lubrication reduces friction at &lt;90C." in wynik


def test_safe_streszczenie_rozkodowany_html_jest_sanityzowany():
    from bpp.util import safe_streszczenie_html

    wynik = safe_streszczenie_html(
        "&lt;p&gt;Tekst&lt;script&gt;alert(1)&lt;/script&gt;"
        '&lt;a href="javascript:alert(1)" onclick="x()"&gt;link&lt;/a&gt;&lt;/p&gt;'
    )

    assert "<script" not in wynik
    assert "javascript:" not in wynik
    assert "onclick" not in wynik


def test_safe_streszczenie_zwykle_encje_bez_znacznikow_bez_zmian():
    from bpp.util import safe_streszczenie_html

    assert safe_streszczenie_html("VWF &lt;30 IU/dL &amp; więcej") == (
        "VWF &lt;30 IU/dL &amp; więcej"
    )


def test_rozkoduj_zakodowany_html_nie_rusza_tekstu_bez_znacznikow():
    from bpp.util.text import rozkoduj_zakodowany_html

    assert rozkoduj_zakodowany_html("a &lt;30 b") == "a &lt;30 b"
    assert rozkoduj_zakodowany_html("") == ""
    assert rozkoduj_zakodowany_html(None) is None


def test_metadane_cytowan_streszczenie_z_zakodowanego_html_to_czysty_tekst():
    from types import SimpleNamespace

    from bpp.metadane_cytowan import _pierwsze_streszczenie

    praca = SimpleNamespace(
        streszczenia=SimpleNamespace(
            all=lambda: [SimpleNamespace(streszczenie=ZAKODOWANY_Z_PBN)]
        )
    )

    assert _pierwsze_streszczenie(praca) == (
        "Oil lubrication reduces friction at <90C."
    )
