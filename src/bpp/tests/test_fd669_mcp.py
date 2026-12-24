"""FD 669: strona /mcp/ i ekran zgody OAuth po angielsku."""

import pytest
from django.conf import settings as dj_settings
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.utils import translation

from mcp_server import instrukcje


def _strona(client, settings, jezyk):
    settings.ALLOWED_HOSTS = ["bpp.example.test"]
    client.cookies[dj_settings.LANGUAGE_COOKIE_NAME] = jezyk
    odp = client.get("/mcp/", HTTP_HOST="bpp.example.test")
    assert odp.status_code == 200
    return odp.content.decode("utf-8")


@pytest.mark.django_db
def test_strona_mcp_po_angielsku(client, settings):
    tresc = _strona(client, settings, "en")
    assert "The bibliography in your AI assistant" in tresc
    assert "Prerequisite: a valid SSL certificate." in tresc
    assert "Server parameters" in tresc
    # Prompt dla asystenta też po angielsku.
    assert "Please add a remote MCP server" in tresc
    assert "Bibliografia w Twoim asystencie AI" not in tresc


@pytest.mark.django_db
def test_strona_mcp_po_polsku_bez_zmian(client, settings):
    tresc = _strona(client, settings, "pl")
    assert "Bibliografia w Twoim asystencie AI" in tresc
    assert "The bibliography in your AI assistant" not in tresc


@pytest.mark.django_db
def test_strona_mcp_zalogowany_po_angielsku(admin_client, settings):
    tresc = _strona(admin_client, settings, "en")
    assert "the instructions below connect access with sign-in" in tresc
    assert "Sign-in currently works in:" in tresc


def test_instrukcje_klientow_po_angielsku():
    with translation.override("en"):
        klienci = instrukcje.klienci(
            nazwa="bpp-x",
            adres_publiczny="https://x.test/mcp",
            adres_z_logowaniem="https://x.test/mcp/auth",
            z_logowaniem=True,
        )
    teksty = " ".join(
        " ".join([k.wstep or "", *k.kroki, *k.uwagi]) for k in klienci
    )
    assert "Add custom connector" in teksty
    assert "Kliknij" not in teksty


@pytest.mark.django_db
def test_ekran_zgody_oauth_po_angielsku(admin_user):
    request = RequestFactory().get("/authorize/")
    request.user = admin_user
    request.session = {}
    kontekst = {
        "scopes": ["read"],
        "scopes_descriptions": ["Odczyt danych BPP w Twoim imieniu"],
        "application": {"name": "Asystent"},
        "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
        "form": [],
    }
    with translation.override("en"):
        tresc = render_to_string("oauth2_provider/authorize.html", kontekst, request)
    assert "Application authorization" in tresc
    assert "Reading BPP data on your behalf" in tresc
    assert "READ-ONLY" in tresc
    assert "Allow read-only" in tresc
