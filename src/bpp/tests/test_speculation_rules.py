"""Speculation Rules API (pobieranie z wyprzedzeniem) na publicznych stronach."""

import json
import re

import pytest
from django.test import RequestFactory
from django.urls import reverse

from bpp.speculation_rules import czy_prefetch, reguly, reguly_json

WZORZEC_BLOKU = re.compile(
    r'<script type="speculationrules">(.*?)</script>', re.DOTALL
)


def _reguly_ze_strony(html):
    bloki = WZORZEC_BLOKU.findall(html)
    assert len(bloki) == 1, f"Oczekiwano jednego bloku reguł, jest {len(bloki)}"
    return json.loads(bloki[0])


def _ustaw(uczelnia, wartosc):
    uczelnia.przyspieszaj_nawigacje = wartosc
    uczelnia.save()


@pytest.mark.django_db
def test_domyslnie_wlaczone(uczelnia):
    assert uczelnia.przyspieszaj_nawigacje is True


@pytest.mark.django_db
@pytest.mark.parametrize("zalogowany", [False, True])
def test_reguly_na_stronie_publicznej(uczelnia, client, admin_user, zalogowany):
    _ustaw(uczelnia, True)
    if zalogowany:
        client.force_login(admin_user)

    res = client.get(reverse("bpp:browse_autorzy"))

    assert res.status_code == 200
    dane = _reguly_ze_strony(res.content.decode())
    assert dane == reguly()


@pytest.mark.django_db
@pytest.mark.parametrize("zalogowany", [False, True])
def test_brak_regul_gdy_wylaczone(uczelnia, client, admin_user, zalogowany):
    _ustaw(uczelnia, False)
    if zalogowany:
        client.force_login(admin_user)

    res = client.get(reverse("bpp:browse_autorzy"))

    assert res.status_code == 200
    assert "speculationrules" not in res.content.decode()


@pytest.mark.django_db
def test_strona_glowna_jeden_blok_regul(uczelnia, client):
    """Kafle „Przeglądaj bazę” obejmują wspólne reguły — bez osobnego bloku."""
    _ustaw(uczelnia, True)

    res = client.get("/", follow=True)

    assert res.status_code == 200
    html = res.content.decode()
    assert 'class="browse-tile' in html or "browse-tile" in html
    assert _reguly_ze_strony(html) == reguly()


@pytest.mark.django_db
def test_strona_glowna_bez_regul_gdy_wylaczone(uczelnia, client):
    """Wyłączony przełącznik wyłącza też pobieranie stron kafli."""
    _ustaw(uczelnia, False)

    res = client.get("/", follow=True)

    assert res.status_code == 200
    assert "speculationrules" not in res.content.decode()


@pytest.mark.django_db
def test_brak_regul_w_adminie(uczelnia, admin_client):
    _ustaw(uczelnia, True)

    res = admin_client.get(reverse("admin:index"))

    assert res.status_code == 200
    assert "speculationrules" not in res.content.decode()


def test_tylko_prefetch_z_umiarkowana_gorliwoscia():
    dane = json.loads(reguly_json())

    assert set(dane) == {"prefetch"}, "Bez prerender — tylko prefetch"
    (regula,) = dane["prefetch"]
    assert regula["eagerness"] == "moderate"
    assert regula["source"] == "document"


def test_json_bez_znakow_zamykajacych_script():
    tekst = reguly_json()
    assert "<" not in tekst
    assert ">" not in tekst


def _warunki():
    (regula,) = reguly()["prefetch"]
    return regula["where"]["and"]


def test_tylko_publiczna_czesc():
    dozwolone = _warunki()[0]
    assert dozwolone == {"href_matches": ["/bpp/*"]}


@pytest.mark.parametrize(
    "wzorzec",
    [
        "/admin/*",
        "/accounts/*",
        "/logout/*",
        "/bpp/api/*",
        "/bpp/zapytanie/*",
        "/bpp/profil/*",
        "/bpp/konfigurator-wygladu/*",
        "/bpp/autor/*/eksport*",
        "/bpp/eksport-autora/*",
        "/bpp/raporty/*",
        "/bpp/oai/*",
        "/*.pdf",
        "/*.xlsx",
        "/*.csv",
        "/*.bib",
        "/*.ris",
    ],
)
def test_wykluczone_sciezki(wzorzec):
    wykluczone = _warunki()[1]["not"]["href_matches"]
    assert wzorzec in wykluczone


@pytest.mark.parametrize("fragment", ["format=", "export", "eksport", "pobierz"])
def test_wykluczone_parametry_zapytania(fragment):
    wykluczone = _warunki()[1]["not"]["href_matches"]
    assert {"pathname": "/*", "search": f"*{fragment}*"} in wykluczone


@pytest.mark.parametrize(
    "selektor", ["[target=_blank]", "[download]", ".no-prefetch", "[data-no-prefetch]"]
)
def test_wykluczone_selektory(selektor):
    selektory = _warunki()[2]["not"]["selector_matches"]
    assert selektor in [s.strip() for s in selektory.split(",")]


@pytest.mark.parametrize(
    "naglowki,oczekiwane",
    [
        ({}, False),
        ({"HTTP_SEC_PURPOSE": "prefetch"}, True),
        ({"HTTP_SEC_PURPOSE": "prefetch;prerender"}, True),
        ({"HTTP_PURPOSE": "prefetch"}, True),
        ({"HTTP_X_MOZ": "prefetch"}, True),
        ({"HTTP_SEC_PURPOSE": "inny"}, False),
    ],
)
def test_czy_prefetch(naglowki, oczekiwane):
    request = RequestFactory().get("/bpp/autorzy/", **naglowki)
    assert czy_prefetch(request) is oczekiwane


def test_domyslna_polityka_csp_dopuszcza_reguly_inline():
    """Domyślna CSP ma ``'unsafe-inline'`` w ``script-src`` — to wystarcza
    dla ``<script type="speculationrules">``. Gdyby kiedyś zniknęło, trzeba
    dopisać ``'inline-speculation-rules'`` (albo nonce)."""
    from django_bpp.csp import DOMYSLNA_POLITYKA

    script_src = next(
        d for d in DOMYSLNA_POLITYKA.split("; ") if d.startswith("script-src")
    )
    assert (
        "'unsafe-inline'" in script_src or "'inline-speculation-rules'" in script_src
    )
