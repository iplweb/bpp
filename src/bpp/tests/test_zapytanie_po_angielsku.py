"""Angielska wersja menu i strony „Szukaj zapytaniem” bez polskich resztek."""

import re
from html import unescape

import pytest
from django.conf import settings
from django.urls import reverse

from bpp.models import Uczelnia

STRONA = 'class="grid-x grid-margin-x zapytanie-strona"'
POLSKIE = re.compile("[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")


def _teksty(html):
    """Widoczne teksty i dymki, bez kodu przykładów (to dane, nie interfejs)."""
    html = re.sub(r"(?s)<(script|style|code|pre)\b.*?</\1>|<!--.*?-->", " ", html)
    atrybuty = re.findall(r'(?:title|aria-label|placeholder)="([^"]*)"', html)
    return [
        unescape(t).strip() for t in re.split(r"<[^>]*>", html) + atrybuty if t.strip()
    ]


def _polskie(teksty):
    return [t for t in teksty if POLSKIE.search(t)]


@pytest.fixture
def angielski(admin_client, uczelnia):
    admin_client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    return admin_client


@pytest.mark.django_db
@pytest.mark.parametrize(
    "parametry",
    [
        {},
        {"model": "rekord", "query": "rok = 2024"},
        {"model": "autor", "query": 'nazwisko = "Nikt"'},
    ],
)
def test_strona_zapytan_po_angielsku(angielski, parametry):
    html = angielski.get(reverse("bpp:zapytanie"), parametry).content.decode()
    strona = html[html.index(STRONA) : html.index("zapytanie-config")]
    assert _polskie(_teksty(strona)) == []
    assert "High-scoring works from the last three years" in strona


@pytest.mark.django_db
def test_menu_po_angielsku(angielski, uczelnia):
    Uczelnia.objects.filter(pk=uczelnia.pk).update(
        **{"nazwa": "Test University", "skrot": "TU"}
    )
    html = angielski.get(reverse("bpp:zapytanie")).content.decode()
    menu = html[: html.index(STRONA)]
    teksty = _teksty(menu)
    for napis in ("by query", "import authors", "downloaded records"):
        assert napis in teksty
    assert _polskie(teksty) == []
