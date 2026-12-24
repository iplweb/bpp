"""Każde miejsce ładujące widżet podpowiedzi DjangoQL ładuje też skrypt,
który każe mu traktować podpowiadany tekst jako dane, a nie HTML."""

import re
from pathlib import Path

import pytest
from django.contrib import admin

from bpp.admin.helpers.djangoql import (
    SKRYPT_ESCAPOWANIA_PODPOWIEDZI,
    SKRYPT_ODSWIEZANIA_PODPOWIEDZI,
    BppDjangoQLSearchMixin,
)

SRC = Path(__file__).resolve().parents[2]
WIDZET = "djangoql/js/completion.js"


def _szablony_z_widzetem():
    return sorted(
        p
        for p in SRC.rglob("templates/**/*.html")
        if WIDZET in p.read_text(encoding="utf-8")
    )


def test_sa_szablony_ladujace_widzet():
    # Bez tego test niżej przechodziłby „na pusto” po zmianie nazwy pliku.
    assert _szablony_z_widzetem()


@pytest.mark.parametrize(
    "szablon", _szablony_z_widzetem(), ids=lambda p: str(p.relative_to(SRC))
)
def test_szablon_laduje_skrypt_zaraz_po_widzecie(szablon):
    skrypty = re.findall(
        r"<script[^>]*\bsrc=\"\{% static '([^']+)' %\}\"",
        szablon.read_text(encoding="utf-8"),
    )
    assert WIDZET in skrypty
    pozycja = skrypty.index(WIDZET)
    assert skrypty[pozycja + 1 : pozycja + 2] == [SKRYPT_ESCAPOWANIA_PODPOWIEDZI]


def _sciezki_js(model_admin):
    """Ścieżki skryptów: Django 6.1 owija je w ``Script``, którego ``str()``
    daje cały znacznik z haszem w nazwie pliku."""
    return [getattr(js, "_path", str(js)) for js in model_admin.media._js]


def _adminy_z_wyszukiwarka_djangoql():
    return [
        model_admin
        for model_admin in admin.site._registry.values()
        if isinstance(model_admin, BppDjangoQLSearchMixin)
    ]


@pytest.mark.django_db
def test_adminy_laduja_skrypt_po_widzecie():
    adminy = _adminy_z_wyszukiwarka_djangoql()
    assert adminy
    for model_admin in adminy:
        skrypty = _sciezki_js(model_admin)
        widzet = next(i for i, js in enumerate(skrypty) if WIDZET in js)
        skrypt = next(
            i for i, js in enumerate(skrypty) if SKRYPT_ESCAPOWANIA_PODPOWIEDZI in js
        )
        assert widzet < skrypt, type(model_admin).__name__


def test_admin_zrodel_danych_laduje_skrypt_po_widzecie():
    # Edytor zapytania źródła danych raportu (FD#521) korzysta z tego samego
    # widżetu podpowiedzi co wyszukiwarki w adminie.
    from flexible_reports.models import Datasource

    skrypty = _sciezki_js(admin.site._registry[Datasource])
    widzet = next(i for i, js in enumerate(skrypty) if WIDZET in js)
    skrypt = next(
        i for i, js in enumerate(skrypty) if SKRYPT_ESCAPOWANIA_PODPOWIEDZI in js
    )
    assert widzet < skrypt


@pytest.mark.django_db
def test_skrypt_odswiezania_po_widzecie():
    # Skrypt podmienia metodę widżetu — załadowany przed nim nic nie zrobi,
    # a w „Szukaj zapytaniem” musi też zdążyć przed utworzeniem widżetu.
    from flexible_reports.models import Datasource

    for model_admin in [
        *_adminy_z_wyszukiwarka_djangoql(),
        admin.site._registry[Datasource],
    ]:
        skrypty = _sciezki_js(model_admin)
        assert skrypty.index(WIDZET) < skrypty.index(SKRYPT_ODSWIEZANIA_PODPOWIEDZI), (
            type(model_admin).__name__
        )

    html = (SRC / "bpp/templates/bpp/zapytanie.html").read_text(encoding="utf-8")
    assert (
        html.index(WIDZET)
        < html.index(SKRYPT_ODSWIEZANIA_PODPOWIEDZI)
        < html.index("'bpp/js/zapytanie.js'")
    )
