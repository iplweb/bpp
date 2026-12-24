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


def test_zarejestrowano_komplet_narzedzi(settings):
    """11 narzędzi do odczytu (bpp-mcp 0.4) + 7 narzędzi redakcji (0.5)
    i 1 prompt. ``analizuj_pdf`` (0.5) bez GROBID-a jest ukryte."""
    settings.GROBID_URL = None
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


def _nazwy_narzedzi():
    mcp_app, _ = build_application()

    async def scenariusz():
        return {n.name for n in await mcp_app.state.serwer_mcp.list_tools()}

    return uruchom(scenariusz)


def ma_analize_pdf():
    import bpp_mcp.tools

    return hasattr(bpp_mcp.tools, "analizuj_pdf")


def test_analizuj_pdf_tylko_z_grobidem(settings):
    """Bez GROBID-a narzędzie nie kusi modelu — znika z listy."""
    settings.GROBID_URL = None
    assert "analizuj_pdf" not in _nazwy_narzedzi()

    settings.GROBID_URL = "http://grobid:8070"
    assert ("analizuj_pdf" in _nazwy_narzedzi()) == ma_analize_pdf()
