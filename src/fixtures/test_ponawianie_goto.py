"""``page.goto`` w testach: ponowienie tylko po ``ERR_NETWORK_CHANGED``."""

from types import SimpleNamespace

import pytest
from playwright.sync_api import Error as PlaywrightError

from fixtures.playwright_fixtures import (
    MAKS_PONOWIEN_GOTO,
    _ponawiaj_goto_po_zmianie_sieci,
)


class _Strona:
    """Atrapa ``Page``: każde ``goto`` zgłasza kolejny błąd z listy."""

    def __init__(self, bledy):
        self.bledy = list(bledy)
        self.wczytania = 0

    def on(self, zdarzenie, obsluga):
        assert zdarzenie == "requestfailed"
        self.obsluga = obsluga

    def goto(self, url):
        self.wczytania += 1
        blad = self.bledy.pop(0) if self.bledy else None
        if isinstance(blad, Exception):
            raise blad
        if blad:
            self.obsluga(SimpleNamespace(failure=blad, url="/skrypt.js"))
        return url


@pytest.mark.parametrize(
    "bledy,wczytania",
    [
        ([], 1),
        (["net::ERR_NETWORK_CHANGED"], 2),
        ([PlaywrightError("net::ERR_NETWORK_CHANGED at /")], 2),
        (["net::ERR_ABORTED"], 1),
        (["net::ERR_NETWORK_CHANGED"] * 50, MAKS_PONOWIEN_GOTO + 1),
    ],
)
def test_goto_wczytuje_ponownie_tylko_po_zmianie_sieci(bledy, wczytania):
    strona = _Strona(bledy)
    _ponawiaj_goto_po_zmianie_sieci(strona)

    assert strona.goto("/admin/") == "/admin/"
    assert strona.wczytania == wczytania


def test_goto_nie_ukrywa_innych_bledow():
    strona = _Strona([PlaywrightError("net::ERR_CONNECTION_REFUSED at /")])
    _ponawiaj_goto_po_zmianie_sieci(strona)

    with pytest.raises(PlaywrightError, match="CONNECTION_REFUSED"):
        strona.goto("/admin/")
