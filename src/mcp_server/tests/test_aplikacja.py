"""Aplikacja mcp_server jest zarejestrowana, a pakiet bpp-mcp dostępny."""

from django.apps import apps

from mcp_server.aplikacja import build_application
from mcp_server.tests.utils import uruchom


def test_aplikacja_zarejestrowana():
    assert apps.is_installed("mcp_server")


def test_pakiet_bpp_mcp_dostepny():
    from bpp_mcp import register_tools

    assert callable(register_tools)


#: Narzędzia redakcji prac (zapis) — w bpp-mcp od 0.5.0.
NARZEDZIA_REDAKCJI = {
    "redakcja_pola",
    "redakcja_dopasuj",
    "utworz_prace",
    "zmien_prace",
    "dolacz_plik",
    "historia_pracy",
    "przywroc_wersje_pracy",
}


def ma_redakcje():
    import bpp_mcp.tools

    return hasattr(bpp_mcp.tools, "utworz_prace")


def test_zarejestrowano_komplet_narzedzi():
    """11 narzędzi do odczytu (bpp-mcp 0.4) + 7 narzędzi redakcji (0.5)
    i 1 prompt."""
    mcp_app, _ = build_application()

    async def scenariusz():
        serwer = mcp_app.state.serwer_mcp
        nazwy = {n.name for n in await serwer.list_tools()}
        return nazwy, len(await serwer.list_prompts())

    nazwy, prompty = uruchom(scenariusz)
    assert len(nazwy) == (18 if ma_redakcje() else 11)
    if ma_redakcje():
        assert NARZEDZIA_REDAKCJI <= nazwy
    assert prompty == 1


def test_fabryka_daje_nowa_instancje_za_kazdym_razem():
    """Aplikacja MUSI powstawać fabryką: allowlista hostów liczona przy
    imporcie nie zobaczyłaby settings nadpisanych w teście (spec §11)."""
    a, _ = build_application()
    b, _ = build_application()
    assert a is not b
