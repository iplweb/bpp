import pytest
from django.test import RequestFactory, override_settings

from bpp.context_processors.sentry import sentry_client
from django_bpp.csp import DOMYSLNA_POLITYKA, origin_z_dsn, zbuduj_polityke
from django_bpp.version import VERSION

DSN = "https://klucz@glitchtip.example.com/2"


def test_sentry_client_bez_dsn_jest_pusty():
    with override_settings(SENTRY_CLIENT_DSN=""):
        assert sentry_client(RequestFactory().get("/")) == {}


def test_sentry_client_nie_bierze_dsn_serwerowego():
    with override_settings(SENTRY_CLIENT_DSN="", SENTRY_DSN=DSN):
        assert sentry_client(RequestFactory().get("/")) == {}


def test_sentry_client_z_dsn():
    with override_settings(
        SENTRY_CLIENT_DSN=DSN,
        SENTRY_ENVIRONMENT="staging",
        DJANGO_BPP_HOSTNAME="bpp.example.com",
    ):
        assert sentry_client(RequestFactory().get("/")) == {
            "SENTRY_CLIENT": {
                "dsn": DSN,
                "environment": "staging",
                "release": VERSION,
                "hostname": "bpp.example.com",
            }
        }


@pytest.mark.django_db
def test_strona_bez_dsn_nic_nie_laduje(client):
    with override_settings(SENTRY_CLIENT_DSN="", SENTRY_DSN=DSN):
        res = client.get("/")
    assert b"bledy-przegladarki" not in res.content
    assert b"glitchtip.example.com" not in res.content


@pytest.mark.django_db
def test_strona_z_dsn_laduje_skrypt_wczesnie(client):
    with override_settings(
        SENTRY_CLIENT_DSN=DSN, SENTRY_DSN="https://tajny@serwer.example.com/1"
    ):
        tresc = client.get("/").content.decode()
    konfig = tresc.index('id="bpp-bledy-przegladarki"')
    skrypt = tresc.index("bpp/js/dist/bledy-przegladarki")
    # konfiguracja przed skryptem, skrypt synchroniczny i w <head>
    assert konfig < skrypt < tresc.index("</head>")
    znacznik = tresc[tresc.rindex("<script", 0, skrypt) : tresc.index(">", skrypt)]
    assert "defer" not in znacznik and "async" not in znacznik
    assert DSN in tresc
    assert "tajny@serwer.example.com" not in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "/admin/",
        "/admin/bpp/autor/",
        "/admin/bpp/autor/add/",
        "/admin/bpp/autor/add/?_popup=1",
    ],
)
def test_admin_laduje_skrypt_przed_innymi(admin_client, url):
    with override_settings(
        SENTRY_CLIENT_DSN=DSN, SENTRY_DSN="https://tajny@serwer.example.com/1"
    ):
        tresc = admin_client.get(url).content.decode()
    konfig = tresc.index('id="bpp-bledy-przegladarki"')
    skrypt = tresc.index("bpp/js/dist/bledy-przegladarki")
    globalne = tresc.index('id="grp-globals"')
    assert konfig < skrypt < globalne < tresc.index("</head>")
    assert tresc.count("bpp/js/dist/bledy-przegladarki") == 1
    assert "tajny@serwer.example.com" not in tresc


@pytest.mark.django_db
def test_admin_bez_dsn_nic_nie_laduje(admin_client):
    with override_settings(SENTRY_CLIENT_DSN="", SENTRY_DSN=DSN):
        res = admin_client.get("/admin/bpp/autor/")
    assert res.status_code == 200
    assert b"bledy-przegladarki" not in res.content


@pytest.mark.django_db
def test_rollbar_i_sentry_dzialaja_obok_siebie(client):
    with override_settings(
        SENTRY_CLIENT_DSN=DSN, ROLLBAR_CLIENT_ACCESS_TOKEN="post_client_abc"
    ):
        tresc = client.get("/").content
    assert b"bpp/js/rollbar-start" in tresc
    assert b"bpp/js/dist/bledy-przegladarki" in tresc


@pytest.mark.parametrize(
    "dsn,oczekiwany",
    [
        (DSN, "https://glitchtip.example.com"),
        ("http://k@localhost:8000/1", "http://localhost:8000"),
        ("", ""),
        ("smieci", ""),
        ("https://k@[::1/2", ""),
        ("https://k@host;script-src */1", ""),
        ("javascript://k@host/1", ""),
        (None, ""),
    ],
)
def test_origin_z_dsn(dsn, oczekiwany):
    assert origin_z_dsn(dsn) == oczekiwany


def _dyrektywa(polityka, nazwa):
    return next(d for d in polityka.split("; ") if d.startswith(f"{nazwa} "))


def test_csp_dopuszcza_host_glitchtip_tylko_w_connect_src():
    with override_settings(
        SENTRY_CLIENT_DSN=DSN, BPP_CSP_POLICY="", BPP_CSP_REPORT_URI=""
    ):
        polityka = zbuduj_polityke()
    # split(): porównanie całego źródła, nie fragmentu napisu
    zrodla = _dyrektywa(polityka, "connect-src").split()
    assert zrodla.count("https://glitchtip.example.com") == 1
    assert polityka.count("glitchtip.example.com") == 1
    assert "klucz" not in polityka


def test_csp_bez_dsn_bez_zmian():
    with override_settings(
        SENTRY_CLIENT_DSN="", BPP_CSP_POLICY="", BPP_CSP_REPORT_URI=""
    ):
        assert zbuduj_polityke() == DOMYSLNA_POLITYKA


def test_csp_wlasnej_polityki_nie_rusza():
    with override_settings(
        SENTRY_CLIENT_DSN=DSN,
        BPP_CSP_POLICY="default-src 'none'",
        BPP_CSP_REPORT_URI="",
    ):
        assert zbuduj_polityke() == "default-src 'none'"
