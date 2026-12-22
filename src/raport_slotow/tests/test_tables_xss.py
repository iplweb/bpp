"""Tytuł i nazwisko w tabelach raportu slotów nie wnoszą surowego HTML.

Tytuł bywa z importu (WWW, PBN, CrossRef, zgłoszenia anonimowe), a raport
autora może być publiczny i trafia też do PDF (WeasyPrint pobiera zasoby
z ``<img>``/``<link>``) — dlatego tytuł przez nh3, nazwisko escapowane.
"""

from types import SimpleNamespace

from raport_slotow.tables import (
    RaportCommonMixin,
    RaportSlotowUczelniaBezJednostekIWydzialowTable,
)

ZLY_TYTUL = (
    '<i>Ważny</i> tytuł<img src="file:///etc/passwd"><script>alert(1)</script>'
    '<link rel="stylesheet" href="http://169.254.169.254/">'
)


def test_tytul_przez_nh3():
    rekord = SimpleNamespace(pk=(1, 2), tytul_oryginalny=ZLY_TYTUL)

    html = RaportCommonMixin().render_tytul_oryginalny(rekord)

    assert html.startswith('<a href="/bpp/rekord/')
    assert "<i>Ważny</i> tytuł" in html
    for zakazane in ("<img", "<script", "<link", "alert(1)", "file://"):
        assert zakazane not in html


def test_tytul_bez_html_bez_zmian():
    rekord = SimpleNamespace(pk=(1, 2), tytul_oryginalny="A & B")

    html = RaportCommonMixin().render_tytul_oryginalny(rekord)

    # Jak |safe_tytul w szablonach: tytuł bez "<" przechodzi bez zmian.
    assert html.endswith(">A & B</a>")


def test_nazwisko_autora_escapowane():
    tabela = SimpleNamespace(od_roku=2022, do_roku=2025, slot=1)

    class Autor:
        pk = 5

        def __str__(self):
            return 'Kowalski<img src="file:///etc/passwd">'

    html = RaportSlotowUczelniaBezJednostekIWydzialowTable.render_autor(tabela, Autor())

    assert "<img" not in html
    assert "Kowalski&lt;img" in html
    assert '<span class="fi-results"/>' in html
