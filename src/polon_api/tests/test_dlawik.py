import threading
import time
from unittest import mock

import pytest
from polon2_client import PolonHTTPError

from polon_api import dlawik as modul
from polon_api.dlawik import Dlawik
from polon_api.models import KlientPolonBPP


def test_dlawik_ogranicza_liczbe_rownoleglych():
    d = Dlawik(3)
    naraz, maks = [0], [0]
    blokada = threading.Lock()

    def praca():
        with d.miejsce():
            with blokada:
                naraz[0] += 1
                maks[0] = max(maks[0], naraz[0])
            time.sleep(0.02)
            with blokada:
                naraz[0] -= 1

    watki = [threading.Thread(target=praca) for _ in range(12)]
    for w in watki:
        w.start()
    for w in watki:
        w.join()
    assert maks[0] == 3


def test_dlawik_zwalnia_przy_przeciazeniu_i_wraca():
    d = Dlawik(8)
    d.przeciazenie()
    assert d.limit == 4
    d.przeciazenie()
    d.przeciazenie()
    d.przeciazenie()
    assert d.limit == 1
    for _ in range(modul.ZWIEKSZ_PO_UDANYCH):
        d.udane_zapytanie()
    assert d.limit == 2


@pytest.mark.parametrize("kod", [429, 503])
def test_klient_zwalnia_i_ponawia_przy_przeciazeniu(kod):
    klient = KlientPolonBPP.__new__(KlientPolonBPP)
    klient.dlawik = Dlawik(8)
    odpowiedzi = [PolonHTTPError(kod, "u"), PolonHTTPError(kod, "u"), {"ok": 1}]

    def get(self, *a, **kw):
        w = odpowiedzi.pop(0)
        if isinstance(w, Exception):
            raise w
        return w

    with (
        mock.patch("polon2_client.PolonClient.get", get),
        mock.patch("polon_api.models.time.sleep") as spanie,
    ):
        assert klient.get("x") == {"ok": 1}
    assert klient.dlawik.limit == 2
    assert spanie.call_count == 2


def test_klient_nie_ponawia_innych_bledow_http():
    klient = KlientPolonBPP.__new__(KlientPolonBPP)
    klient.dlawik = None

    def get(self, *a, **kw):
        raise PolonHTTPError(404, "u")

    with mock.patch("polon2_client.PolonClient.get", get):
        with pytest.raises(PolonHTTPError):
            klient.get("x")
