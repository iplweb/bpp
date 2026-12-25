"""``bpp.seo`` — wspólny moduł metadanych stron publicznych."""

import pytest

from bpp.seo import MAKS_DLUGOSC_OPISU, StronaSeo, bez_pustych, tekst_seo


@pytest.mark.parametrize(
    "html, tekst",
    [
        ("<p>Pierwszy</p><p>drugi</p>", "Pierwszy drugi"),
        ("raz<br>dwa", "raz dwa"),
        ("H<sub>2</sub>O, <i>E. coli</i>, x", "H2O, E. coli, x"),
        ("A &amp; B\n  C", "A & B C"),
        (None, ""),
    ],
)
def test_tekst_seo(html, tekst):
    assert tekst_seo(html) == tekst


def test_bez_pustych_zostawia_zero():
    assert bez_pustych({"a": "", "b": None, "c": [], "d": 0}) == {"d": 0}


@pytest.mark.django_db
def test_strona_seo(rf, uczelnia):
    seo = StronaSeo(
        rf.get("/x/?smiec=1"),
        tytul="Tytuł",
        opis="słowo " * 100,
        sciezka="/x/",
        okruszki=[("Tytuł", "/x/")],
    )
    assert seo.url == "http://testserver/x/"
    assert len(seo.opis) <= MAKS_DLUGOSC_OPISU
    (okruszki,) = seo.jsonld["@graph"]
    assert [e["name"] for e in okruszki["itemListElement"]] == [
        uczelnia.skrot,
        "Tytuł",
    ]


def test_strona_seo_bez_wezlow_nie_ma_jsonld(rf):
    seo = StronaSeo(rf.get("/"), tytul="T", opis="O", sciezka="/")
    assert seo.jsonld is None
