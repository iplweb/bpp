"""Poziom dostępu „Wszyscy — niezalogowani po weryfikacji (captcha)”.

Tło: robot pobierał publiczny „Raport autorów” razem z sortowaniami
i eksportami (``_export=xlsx/docx``) z tysięcy adresów IP. Przy tym poziomie
niezalogowany przechodzi ALTCHA przed KAŻDYM raportem i eksportem (serwer
niczego nie pamięta w sesji, rozwiązanie jest jednorazowe); zalogowany —
bez zmian.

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
    """Raport autorów przestawiony na dostęp BEZ weryfikacji."""
    seed_default_reports()
    definicja = DefinicjaRaportu.objects.get(slug="raport-autorow")
    definicja.poziom_dostepu = DefinicjaRaportu.DOSTEP_WSZYSCY
    definicja.save()
    return definicja


@pytest.fixture
def z_captcha(definicja):
    definicja.poziom_dostepu = DefinicjaRaportu.DOSTEP_WSZYSCY_CAPTCHA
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


def test_raport_publiczny_zaklada_sie_za_weryfikacja(typy_odpowiedzialnosci):
    seed_default_reports()
    definicja = DefinicjaRaportu.objects.get(slug="raport-autorow")
    assert definicja.poziom_dostepu == DefinicjaRaportu.DOSTEP_WSZYSCY_CAPTCHA


def test_bez_weryfikacji_anonim_widzi_raport_od_razu(definicja, client, url_raportu):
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
    assert TRESC_RAPORTU not in resp.content.decode()


def test_post_z_blednym_rozwiazaniem_odrzucony(z_captcha, client, url_raportu):
    with mock.patch(VERIFY_TARGET, return_value=(False, "zły PoW")):
        resp = client.post(url_raportu, {"captcha": _fake_payload()})
    assert resp.status_code == 200
    assert TRESC_RAPORTU not in resp.content.decode()


def test_podrobione_rozwiazanie_odrzuca_prawdziwa_weryfikacja(
    z_captcha, client, url_raportu
):
    # Bez mocka: payload bez poprawnego podpisu HMAC nie przechodzi.
    resp = client.post(url_raportu + "?_export=xlsx", {"captcha": _fake_payload()})
    assert resp.status_code == 200
    assert "Content-Disposition" not in resp
    assert TRESC_RAPORTU not in resp.content.decode()


def test_poprawne_rozwiazanie_zwraca_raport(z_captcha, client, url_raportu):
    resp = _rozwiaz(client, url_raportu + "?sortowanie=tytul")
    # Raport jest odpowiedzią na ten POST — bez przekierowania.
    assert resp.status_code == 200
    assert TRESC_RAPORTU in resp.content.decode()
    assert resp["Cache-Control"] == "no-store"


@pytest.mark.parametrize("format", ["xlsx", "docx"])
def test_poprawne_rozwiazanie_zwraca_eksport(z_captcha, client, url_raportu, format):
    resp = _rozwiaz(client, f"{url_raportu}?_export={format}")
    assert resp.status_code == 200
    assert resp["Content-Disposition"].startswith("attachment")
    assert f".{format}" in resp["Content-Disposition"]


def test_kazde_zadanie_wymaga_nowej_weryfikacji(z_captcha, client, url_raportu):
    # Po poprawnej weryfikacji serwer niczego nie pamięta: kolejne wejście,
    # sortowanie i eksport — tą samą sesją — znów trafiają na weryfikację.
    assert TRESC_RAPORTU in _rozwiaz(client, url_raportu).content.decode()

    for parametry in ({}, {"sortowanie": "tytul"}, {"_export": "xlsx"}):
        resp = client.get(url_raportu, parametry)
        tresc = resp.content.decode()
        assert "<altcha-widget" in tresc
        assert TRESC_RAPORTU not in tresc
        assert "Content-Disposition" not in resp


def test_weryfikacja_nie_zostawia_sladu_w_sesji(z_captcha, client, url_raportu):
    _rozwiaz(client, url_raportu)
    assert [k for k in client.session.keys() if "captcha" in k.lower()] == []


@override_settings(CACHES=LOCMEM)
def test_rozwiazania_nie_da_sie_uzyc_dwa_razy(z_captcha, client, url_raportu):
    from django.test import Client

    with mock.patch(VERIFY_TARGET, return_value=(True, None)):
        pierwszy = client.post(url_raportu, {"captcha": _fake_payload("raz")})
        # Ta sama sesja i zupełnie inny klient (inny adres IP, to samo
        # rozwiązanie) — oba odrzucone.
        drugi = client.post(
            url_raportu + "?_export=xlsx", {"captcha": _fake_payload("raz")}
        )
        trzeci = Client().post(url_raportu, {"captcha": _fake_payload("raz")})
    assert TRESC_RAPORTU in pierwszy.content.decode()
    for resp in (drugi, trzeci):
        assert "Content-Disposition" not in resp
        tresc = resp.content.decode()
        assert "<altcha-widget" in tresc
        assert TRESC_RAPORTU not in tresc


@override_settings(CACHES=LOCMEM)
def test_rozwiazanie_z_raportu_nie_dziala_w_innym_formularzu(
    z_captcha, client, url_raportu
):
    # Wspólna pamięć użytych wyzwań z django-altcha (eksport autora, zgłoszenia).
    from django_altcha import is_challenge_used

    with mock.patch(VERIFY_TARGET, return_value=(True, None)):
        client.post(url_raportu, {"captcha": _fake_payload("wspolne")})
    assert is_challenge_used("wspolne")


@pytest.mark.parametrize("payload", ["to-nie-base64!", "e30=", "WzFd"])
def test_uszkodzone_rozwiazanie_odrzucone(z_captcha, client, url_raportu, payload):
    with mock.patch(VERIFY_TARGET, return_value=(True, None)):
        resp = client.post(url_raportu, {"captcha": payload})
    assert resp.status_code == 200
    assert TRESC_RAPORTU not in resp.content.decode()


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


Z_CAPTCHA = DefinicjaRaportu.DOSTEP_WSZYSCY_CAPTCHA


def test_admin_wlacza_weryfikacje(definicja):
    form = _formularz_admina(definicja, poziom_dostepu=Z_CAPTCHA)
    assert form.is_valid(), form.errors
    assert form.save().poziom_dostepu == Z_CAPTCHA


def test_admin_nie_wlacza_weryfikacji_bez_klucza(definicja, settings):
    settings.ALTCHA_HMAC_KEY = settings.ALTCHA_HMAC_KEY_UNSET
    form = _formularz_admina(definicja, poziom_dostepu=Z_CAPTCHA)
    assert not form.is_valid()
    assert "ALTCHA_HMAC_KEY" in str(form.errors["poziom_dostepu"])
    # Pozostałe poziomy da się zapisać także bez klucza.
    assert _formularz_admina(definicja).is_valid()


def test_admin_bez_klucza_zapisuje_raport_juz_za_weryfikacja(z_captcha, settings):
    # Po migracji raport ma ten poziom także tam, gdzie klucza nie ma —
    # zmiana innych pól nie może być przez to zablokowana.
    settings.ALTCHA_HMAC_KEY = settings.ALTCHA_HMAC_KEY_UNSET
    assert _formularz_admina(z_captcha, nazwa="Inna nazwa").is_valid()


def test_bez_klucza_weryfikacja_sie_nie_wyswietla(
    z_captcha, client, url_raportu, settings
):
    settings.ALTCHA_HMAC_KEY = settings.ALTCHA_HMAC_KEY_UNSET
    tresc = client.get(url_raportu).content.decode()
    assert TRESC_RAPORTU in tresc
    assert "<altcha-widget" not in tresc


def test_migracja_przestawia_raporty_publiczne_na_weryfikacje(definicja):
    from importlib import import_module

    from django.apps import apps

    migracja = import_module("nowe_raporty.migrations.0005_dostep_wszyscy_za_captcha")
    zalogowani = baker.make(
        DefinicjaRaportu, poziom_dostepu=DefinicjaRaportu.DOSTEP_ZALOGOWANI
    )

    migracja.wszyscy_za_captcha(apps, None)
    definicja.refresh_from_db()
    zalogowani.refresh_from_db()
    assert definicja.poziom_dostepu == Z_CAPTCHA
    assert zalogowani.poziom_dostepu == DefinicjaRaportu.DOSTEP_ZALOGOWANI

    migracja.captcha_na_wszyscy(apps, None)
    definicja.refresh_from_db()
    assert definicja.poziom_dostepu == DefinicjaRaportu.DOSTEP_WSZYSCY
