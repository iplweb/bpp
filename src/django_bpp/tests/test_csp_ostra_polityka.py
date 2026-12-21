"""Druga, ostra polityka CSP (Report-Only) z raportami do GlitchTip."""

from unittest import mock

import pytest
from django.http import HttpResponse, JsonResponse
from django.test import RequestFactory

from django_bpp import csp
from django_bpp.csp import (
    NAGLOWEK_DODATKOW,
    NAGLOWEK_REPORT_ONLY,
    NAGLOWEK_WYMUSZAJACY,
    ContentSecurityPolicyMiddleware,
    adres_raportow_z_dsn,
    zaostrz_polityke,
)

# Klucz sklejany z kawałków — patrz CLAUDE.md (skaner sekretów).
KLUCZ = "abc" + "def0123456789"
DSN = f"https://{KLUCZ}@glitchtip.example.com/7"
ADRES_GT = f"https://glitchtip.example.com/api/7/security/?sentry_key={KLUCZ}"


@pytest.fixture
def ustawienia(settings):
    settings.BPP_CSP_ENABLED = True
    settings.BPP_CSP_REPORT_ONLY = True
    settings.BPP_CSP_POLICY = ""
    settings.BPP_CSP_REPORT_URI = ""
    settings.BPP_CSP_OSTRA_RAPORTUJ = True
    settings.BPP_CSP_RAPORT_PROCENT = 5
    settings.BPP_CSP_RAPORT_PROCENT_ADMIN = 1
    settings.BPP_CSP_OSTRA_POMIJAJ_PREFIKSY = list(csp.DOMYSLNE_PREFIKSY_BEZ_OSTREJ)
    settings.BPP_CSP_PREFIKSY_ADMINA = list(csp.DOMYSLNE_PREFIKSY_ADMINA)
    settings.SENTRY_CLIENT_DSN = DSN
    return settings


def _odpowiedz(sciezka="/bpp/autorzy/", response=None, los=0.0):
    mw = ContentSecurityPolicyMiddleware(
        lambda request: response if response is not None else HttpResponse("ok")
    )
    with mock.patch.object(csp.random, "random", return_value=los):
        return mw(RequestFactory().get(sciezka))


def _lagodna():
    """Łagodna polityka dla żądania z ``RequestFactory`` (host ``testserver``,
    HTTP — stąd ``ws://testserver`` w ``connect-src``)."""
    return csp.zbuduj_polityke(request=RequestFactory().get("/"))


def _polityki(naglowek):
    """Lista polityk z nagłówka (CSP3: rozdzielone przecinkami)."""
    return [p.strip() for p in naglowek.split(",")]


def _zrodla(polityka, dyrektywa):
    for wpis in polityka.split(";"):
        czesci = wpis.split()
        if czesci and czesci[0] == dyrektywa:
            return czesci[1:]
    return None


def test_strona_publiczna_dostaje_obie_polityki(ustawienia):
    res = _odpowiedz()
    assert NAGLOWEK_WYMUSZAJACY not in res
    lagodna, ostra = _polityki(res[NAGLOWEK_REPORT_ONLY])

    # Łagodna bez zmian względem dotychczasowego zachowania.
    assert lagodna == _lagodna()
    assert "'unsafe-inline'" in _zrodla(lagodna, "script-src")
    assert "report-uri" not in lagodna

    script_src = _zrodla(ostra, "script-src")
    assert "'unsafe-inline'" not in script_src
    assert "'unsafe-eval'" not in script_src
    # Strona bez reguł pobierania z wyprzedzeniem — słowo zbędne.
    assert "'inline-speculation-rules'" not in script_src
    # Style celowo zostają luźne.
    assert "'unsafe-inline'" in _zrodla(ostra, "style-src")
    assert _zrodla(ostra, "report-uri") == [ADRES_GT]


@pytest.mark.parametrize(
    "html",
    [
        '<script type="speculationrules">{}</script>',
        # Po minifikacji (produkcja: MinifyHtmlMiddleware działa wcześniej).
        "<script type=speculationrules>{}</script>",
    ],
)
def test_strona_z_regulami_spekulacji_dostaje_slowo(ustawienia, html):
    res = _odpowiedz(response=HttpResponse(f"<html><head>{html}</head></html>"))
    _lagodna_polityka, ostra = _polityki(res[NAGLOWEK_REPORT_ONLY])
    assert "'inline-speculation-rules'" in _zrodla(ostra, "script-src")


def test_admin_bez_slowa_regul_spekulacji(ustawienia):
    """Firefox i Safari nie znają ``'inline-speculation-rules'`` i ostrzegają
    w konsoli — panel /admin/ reguł nie ma, więc nie dostaje słowa."""
    res = _odpowiedz(
        sciezka="/admin/",
        response=HttpResponse('<script src="/static/admin.js"></script>'),
    )
    _lagodna_polityka, ostra = _polityki(res[NAGLOWEK_REPORT_ONLY])
    assert "'inline-speculation-rules'" not in ostra


def test_zaostrz_bez_regul_spekulacji():
    wynik = zaostrz_polityke(
        "default-src 'self'; script-src 'self' 'unsafe-inline'",
        reguly_spekulacji=False,
    )
    assert wynik == "default-src 'self'; script-src 'self'"


def test_niewylosowana_odpowiedz_bez_ostrej(ustawienia):
    # random() * 100 = 50 >= 5 %
    res = _odpowiedz(los=0.5)
    assert res[NAGLOWEK_REPORT_ONLY] == _lagodna()


def test_procent_zero_nigdy(ustawienia):
    ustawienia.BPP_CSP_RAPORT_PROCENT = 0
    res = _odpowiedz(los=0.0)
    assert "," not in res[NAGLOWEK_REPORT_ONLY]


def test_api_bez_ostrej(ustawienia):
    res = _odpowiedz(sciezka="/api/v1/")
    assert res[NAGLOWEK_REPORT_ONLY] == _lagodna()


@pytest.mark.parametrize(
    "sciezka",
    ["/admin/", "/admin/bpp/autor/1/change/", "/grappelli/lookup/"],
)
@pytest.mark.parametrize(("los", "ostra"), [(0.009, True), (0.011, False)])
def test_panel_administracyjny_z_wlasnym_odsetkiem(ustawienia, sciezka, los, ostra):
    """Panel: 1% odpowiedzi (los 0,9% tak, 1,1% nie), a nie 5% jak reszta."""
    res = _odpowiedz(sciezka=sciezka, los=los)
    assert ("," in res[NAGLOWEK_REPORT_ONLY]) is ostra


def test_panel_administracyjny_odsetek_zero_wylacza(ustawienia):
    ustawienia.BPP_CSP_RAPORT_PROCENT_ADMIN = 0
    assert _odpowiedz(sciezka="/admin/")[NAGLOWEK_REPORT_ONLY] == _lagodna()
    assert "," in _odpowiedz(sciezka="/bpp/autorzy/")[NAGLOWEK_REPORT_ONLY]


def test_prefiksy_konfigurowalne(ustawienia):
    ustawienia.BPP_CSP_OSTRA_POMIJAJ_PREFIKSY = ["/bpp/"]
    assert "," not in _odpowiedz(sciezka="/bpp/autorzy/")[NAGLOWEK_REPORT_ONLY]
    assert "," in _odpowiedz(sciezka="/admin/")[NAGLOWEK_REPORT_ONLY]


def test_odpowiedz_nie_html_bez_ostrej(ustawienia):
    res = _odpowiedz(response=JsonResponse({"a": 1}))
    assert res[NAGLOWEK_REPORT_ONLY] == _lagodna()


def test_jawny_report_uri_wygrywa(ustawienia):
    ustawienia.BPP_CSP_REPORT_URI = "https://csp.example.com/r"
    lagodna, ostra = _polityki(_odpowiedz()[NAGLOWEK_REPORT_ONLY])
    assert _zrodla(lagodna, "report-uri") == ["https://csp.example.com/r"]
    assert _zrodla(ostra, "report-uri") == ["https://csp.example.com/r"]
    assert KLUCZ not in ostra


def test_bez_adresu_raportow_bez_ostrej(ustawienia):
    ustawienia.SENTRY_CLIENT_DSN = ""
    res = _odpowiedz()
    assert res[NAGLOWEK_REPORT_ONLY] == _lagodna()


def test_wylaczenie(ustawienia):
    ustawienia.BPP_CSP_OSTRA_RAPORTUJ = False
    res = _odpowiedz()
    assert res[NAGLOWEK_REPORT_ONLY] == _lagodna()


def test_csp_wylaczony_wylacza_tez_ostra(ustawienia):
    ustawienia.BPP_CSP_ENABLED = False
    res = _odpowiedz()
    assert NAGLOWEK_REPORT_ONLY not in res
    assert NAGLOWEK_WYMUSZAJACY not in res


def test_lagodna_wymuszajaca_ostra_w_osobnym_naglowku(ustawienia):
    ustawienia.BPP_CSP_REPORT_ONLY = False
    res = _odpowiedz()
    assert res[NAGLOWEK_WYMUSZAJACY] == _lagodna()
    ostra = res[NAGLOWEK_REPORT_ONLY]
    assert "," not in ostra
    assert "'unsafe-inline'" not in _zrodla(ostra, "script-src")


def test_altmetric_w_obu_politykach(ustawienia):
    odp = HttpResponse("ok")
    odp[NAGLOWEK_DODATKOW] = "altmetric"
    res = _odpowiedz(response=odp)
    assert NAGLOWEK_DODATKOW not in res
    for polityka in _polityki(res[NAGLOWEK_REPORT_ONLY]):
        assert {"https://api.altmetric.com"} <= set(_zrodla(polityka, "script-src"))
        assert {"https://embed.altmetric.com"} <= set(_zrodla(polityka, "style-src"))


@pytest.mark.parametrize(
    "dsn,oczekiwany",
    [
        (DSN, ADRES_GT),
        (
            f"https://{KLUCZ}@gt.example.com:8443/sentry/12",
            f"https://gt.example.com:8443/sentry/api/12/security/?sentry_key={KLUCZ}",
        ),
        (f"https://{KLUCZ}:sekret@gt.example.com/3/", None),
        ("https://gt.example.com/3", ""),  # brak klucza
        (f"https://{KLUCZ}@gt.example.com/", ""),  # brak projektu
        (f"https://{KLUCZ}@gt.example.com/abc", ""),
        ("", ""),
        (None, ""),
        (f"ftp://{KLUCZ}@gt.example.com/3", ""),
    ],
)
def test_adres_raportow_z_dsn(dsn, oczekiwany):
    if oczekiwany is None:
        # Stary format DSN z sekretem: bierzemy tylko klucz publiczny.
        oczekiwany = f"https://gt.example.com/api/3/security/?sentry_key={KLUCZ}"
    assert adres_raportow_z_dsn(dsn) == oczekiwany


def test_zaostrz_bez_script_src_bierze_default_src():
    wynik = zaostrz_polityke("default-src 'self' 'unsafe-inline'; img-src *")
    assert wynik == (
        "default-src 'self' 'unsafe-inline'; img-src *; "
        "script-src 'self' 'inline-speculation-rules'"
    )


def test_zaostrz_scisla_polityka_bez_zmian_poza_regulami():
    wynik = zaostrz_polityke("default-src 'self'; script-src 'self'")
    assert wynik == "default-src 'self'; script-src 'self' 'inline-speculation-rules'"


def test_connect_src_z_websocketem_wlasnego_hosta(ustawienia):
    """Starsze Safari nie zaliczają ``wss://`` własnego hosta do ``'self'``."""
    lagodna, ostra = _polityki(_odpowiedz()[NAGLOWEK_REPORT_ONLY])
    assert "ws://testserver" in _zrodla(lagodna, "connect-src")
    assert "ws://testserver" in _zrodla(ostra, "connect-src")


def test_websocket_https_to_wss(ustawienia):
    request = RequestFactory().get("/", secure=True)
    polityka = csp.zbuduj_polityke(request=request)
    assert "wss://testserver" in _zrodla(polityka, "connect-src")


def test_websocket_bez_connect_src_nie_tworzy_dyrektywy(ustawienia):
    ustawienia.BPP_CSP_POLICY = "default-src 'self'"
    polityka = csp.zbuduj_polityke(request=RequestFactory().get("/"))
    assert polityka == "default-src 'self'"


def test_websocket_niedozwolony_host_bez_zmian(ustawienia):
    ustawienia.ALLOWED_HOSTS = ["bpp.example.com"]
    request = RequestFactory().get("/", HTTP_HOST="zly.example.com")
    assert csp.zbuduj_polityke(request=request) == csp.zbuduj_polityke()


def test_ostra_ma_form_action_self(ustawienia):
    lagodna, ostra = _polityki(_odpowiedz()[NAGLOWEK_REPORT_ONLY])
    assert _zrodla(ostra, "form-action") == ["'self'"]
    assert "form-action" not in lagodna


def test_form_action_wyjatek_tylko_na_stronie_ktora_go_dodala(ustawienia):
    odpowiedz = csp.dopusc_wysylke_formularza(
        HttpResponse("ok"), "https://pbn-a.example.com/api/v1"
    )
    res = _odpowiedz(response=odpowiedz)
    _, ostra = _polityki(res[NAGLOWEK_REPORT_ONLY])
    assert _zrodla(ostra, "form-action") == ["'self'", "https://pbn-a.example.com"]
    assert csp.NAGLOWEK_FORM_ACTION not in res
    _, zwykla = _polityki(_odpowiedz()[NAGLOWEK_REPORT_ONLY])
    assert _zrodla(zwykla, "form-action") == ["'self'"]


@pytest.mark.parametrize(
    "adres",
    [
        "",
        "javascript:alert(1)",
        "ftp://x.example",
        "https://a.example;b",
        "https://u@x.example",
    ],
)
def test_form_action_odrzuca_zle_adresy(adres):
    assert csp.origin_adresu(adres) == ""


def test_jawna_form_action_w_polityce_zostaje(ustawienia):
    ustawienia.BPP_CSP_POLICY = (
        "default-src 'self'; form-action 'self' https://x.example"
    )
    _, ostra = _polityki(_odpowiedz()[NAGLOWEK_REPORT_ONLY])
    assert _zrodla(ostra, "form-action") == ["'self'", "https://x.example"]
