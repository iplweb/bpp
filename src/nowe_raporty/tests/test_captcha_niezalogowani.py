"""Opcja „Weryfikacja (captcha) dla niezalogowanych” na raporcie.

Tło: robot pobierał publiczny „Raport autorów” razem z sortowaniami
i eksportami (``_export=xlsx/docx``) z tysięcy adresów IP. Z włączoną opcją
niezalogowany najpierw przechodzi ALTCHA; zalogowany — bez zmian.

Weryfikację PoW mockujemy jak w ``bpp/tests/test_profil/test_eksport_captcha``.
"""

import base64
import json
import uuid
from unittest import mock

import pytest
from django.test import RequestFactory, override_settings
from django.urls import reverse
from model_bakery import baker

from bpp.models.autor import Autor
from nowe_raporty import captcha
from nowe_raporty.admin import DefinicjaRaportuForm
from nowe_raporty.models import DefinicjaRaportu
from nowe_raporty.seeding import seed_default_reports

pytestmark = pytest.mark.django_db

VERIFY_TARGET = "django_altcha.altcha.verify_solution"
TRESC_RAPORTU = "Publikacje w czasopismach naukowych"
LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def _fake_payload(challenge=None):
    # Każde wyzwanie inne: django-altcha odrzuca użyte ponownie (gdy cache
    # to pamięta), a LocMemCache żyje między testami.
    raw = json.dumps({"challenge": challenge or uuid.uuid4().hex}).encode()
    return base64.b64encode(raw).decode()


@pytest.fixture
def definicja(typy_odpowiedzialnosci):
    seed_default_reports()  # raport-autorow -> WSZYSCY (anonim widzi)
    return DefinicjaRaportu.objects.get(slug="raport-autorow")


@pytest.fixture
def z_captcha(definicja):
    definicja.captcha_dla_niezalogowanych = True
    definicja.save()
    return definicja


@pytest.fixture
def url_raportu(definicja):
    autor = baker.make(Autor)
    return reverse(
        "nowe_raporty:raport_generuj", args=[definicja.slug, autor.pk, 2020, 2020]
    )


def _rozwiaz(client, url):
    with mock.patch(VERIFY_TARGET, return_value=(True, None)):
        return client.post(url, {"captcha": _fake_payload()})


def test_domyslnie_wylaczona(definicja, client, url_raportu):
    assert definicja.captcha_dla_niezalogowanych is False
    tresc = client.get(url_raportu).content.decode()
    assert TRESC_RAPORTU in tresc
    assert "<altcha-widget" not in tresc


def test_anonim_zamiast_raportu_widzi_weryfikacje(z_captcha, client, url_raportu):
    resp = client.get(url_raportu)
    tresc = resp.content.decode()
    assert resp.status_code == 200
    assert "<altcha-widget" in tresc
    assert "data-czeka-na-altcha" in tresc
    assert TRESC_RAPORTU not in tresc
    assert resp["Cache-Control"] == "no-store"


@pytest.mark.parametrize("format", ["xlsx", "docx"])
def test_anonim_nie_dostaje_eksportu_bez_weryfikacji(
    z_captcha, client, url_raportu, format
):
    resp = client.get(url_raportu, {"_export": format})
    assert "Content-Disposition" not in resp
    assert resp["Content-Type"].startswith("text/html")
    assert "<altcha-widget" in resp.content.decode()


@pytest.mark.parametrize("parametr", ["captcha", "altcha", "verified", "_captcha"])
def test_parametr_w_adresie_nie_omija_weryfikacji(
    z_captcha, client, url_raportu, parametr
):
    resp = client.get(url_raportu, {parametr: _fake_payload(), "_export": "xlsx"})
    assert "Content-Disposition" not in resp
    assert "<altcha-widget" in resp.content.decode()


def test_post_bez_rozwiazania_odrzucony(z_captcha, client, url_raportu):
    resp = client.post(url_raportu)
    assert resp.status_code == 200
    assert "<altcha-widget" in resp.content.decode()
    assert TRESC_RAPORTU not in client.get(url_raportu).content.decode()


def test_post_z_blednym_rozwiazaniem_odrzucony(z_captcha, client, url_raportu):
    with mock.patch(VERIFY_TARGET, return_value=(False, "zły PoW")):
        resp = client.post(url_raportu, {"captcha": _fake_payload()})
    assert resp.status_code == 200
    assert TRESC_RAPORTU not in client.get(url_raportu).content.decode()


def test_podrobione_rozwiazanie_odrzuca_prawdziwa_weryfikacja(
    z_captcha, client, url_raportu
):
    # Bez mocka: payload bez poprawnego podpisu HMAC nie przechodzi.
    resp = client.post(url_raportu, {"captcha": _fake_payload()})
    assert resp.status_code == 200
    assert TRESC_RAPORTU not in client.get(url_raportu).content.decode()


def test_po_weryfikacji_raport_sortowanie_i_eksporty(z_captcha, client, url_raportu):
    adres = url_raportu + "?sortowanie=tytul"
    resp = _rozwiaz(client, adres)
    # Powrót pod ten sam adres, razem z parametrami.
    assert resp.status_code == 302
    assert resp["Location"] == adres

    assert TRESC_RAPORTU in client.get(adres).content.decode()
    # Kolejne żądania (eksporty) — bez ponownej weryfikacji.
    for format in ("xlsx", "docx"):
        resp = client.get(url_raportu, {"_export": format})
        assert resp["Content-Disposition"].startswith("attachment")


def test_przepustka_nie_przenosi_sie_na_inna_sesje(z_captcha, client, url_raportu):
    from django.test import Client

    _rozwiaz(client, url_raportu)
    assert TRESC_RAPORTU in client.get(url_raportu).content.decode()
    assert "<altcha-widget" in Client().get(url_raportu).content.decode()


def test_przepustka_wygasa_po_czasie(z_captcha, client, url_raportu):
    _rozwiaz(client, url_raportu)
    assert TRESC_RAPORTU in client.get(url_raportu).content.decode()

    pozniej = captcha.time.time() + captcha.waznosc_s() + 1
    with mock.patch.object(captcha.time, "time", return_value=pozniej):
        tresc = client.get(url_raportu).content.decode()
    assert "<altcha-widget" in tresc
    assert TRESC_RAPORTU not in tresc


@pytest.mark.parametrize("cache_z_licznikami", [True, False])
def test_przepustka_wygasa_po_limicie_pobran(
    z_captcha, client, url_raportu, settings, cache_z_licznikami
):
    # Z cache'em z licznikami (produkcja: Redis) i bez (DummyCache w dev).
    if cache_z_licznikami:
        settings.CACHES = LOCMEM
    settings.NOWE_RAPORTY_CAPTCHA_LIMIT_POBRAN = 3
    _rozwiaz(client, url_raportu)
    for _nr in range(3):
        assert TRESC_RAPORTU in client.get(url_raportu).content.decode()
    tresc = client.get(url_raportu, {"_export": "xlsx"}).content.decode()
    assert "<altcha-widget" in tresc

    # Nowa weryfikacja = nowa przepustka z pełnym limitem.
    _rozwiaz(client, url_raportu)
    assert TRESC_RAPORTU in client.get(url_raportu).content.decode()


@override_settings(CACHES=LOCMEM)
def test_rozwiazania_nie_da_sie_uzyc_dwa_razy(z_captcha, url_raportu):
    from django.test import Client

    with mock.patch(VERIFY_TARGET, return_value=(True, None)):
        pierwszy = Client().post(url_raportu, {"captcha": _fake_payload("raz")})
        drugi = Client().post(url_raportu, {"captcha": _fake_payload("raz")})
    assert pierwszy.status_code == 302
    assert drugi.status_code == 200
    assert "<altcha-widget" in drugi.content.decode()


def test_zalogowany_bez_weryfikacji(z_captcha, client, url_raportu, normal_django_user):
    client.force_login(normal_django_user)
    tresc = client.get(url_raportu).content.decode()
    assert TRESC_RAPORTU in tresc
    assert "<altcha-widget" not in tresc
    resp = client.get(url_raportu, {"_export": "xlsx"})
    assert resp["Content-Disposition"].startswith("attachment")


def test_formularz_raportu_bez_weryfikacji(z_captcha, client):
    resp = client.get(reverse("nowe_raporty:raport_form", args=[z_captcha.slug]))
    assert resp.status_code == 200
    assert "<altcha-widget" not in resp.content.decode()


def test_wyzwanie_altcha_dostepne(client):
    resp = client.get(reverse("nowe_raporty:captcha_wyzwanie"))
    assert resp.status_code == 200
    assert {"challenge", "salt", "signature"} <= set(resp.json())


def _dane_formularza(definicja, **zmiany):
    return {
        "nazwa": definicja.nazwa,
        "slug": definicja.slug,
        "poziom": definicja.poziom,
        "report": definicja.report_id,
        "kolejnosc": definicja.kolejnosc,
        "aktywny": "on",
        "poziom_dostepu": definicja.poziom_dostepu,
        "ikona": "",
        **zmiany,
    }


def _formularz_admina(definicja, **zmiany):
    from django.contrib.admin.sites import site

    request = RequestFactory().get("/")
    request.user = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    klasa = site._registry[DefinicjaRaportu].get_form(request)
    assert issubclass(klasa, DefinicjaRaportuForm)
    return klasa(_dane_formularza(definicja, **zmiany), instance=definicja)


def test_admin_wlacza_opcje(definicja):
    form = _formularz_admina(definicja, captcha_dla_niezalogowanych="on")
    assert form.is_valid(), form.errors
    assert form.save().captcha_dla_niezalogowanych is True


def test_admin_nie_wlacza_opcji_bez_klucza(definicja, settings):
    settings.ALTCHA_HMAC_KEY = settings.ALTCHA_HMAC_KEY_UNSET
    form = _formularz_admina(definicja, captcha_dla_niezalogowanych="on")
    assert not form.is_valid()
    assert "ALTCHA_HMAC_KEY" in str(form.errors["captcha_dla_niezalogowanych"])
    # Wyłączoną opcję da się zapisać także bez klucza.
    assert _formularz_admina(definicja).is_valid()
