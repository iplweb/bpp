"""Wyszukiwarka (multiseek) wstawia etykiety z bazy jako tekst.

BPP ma własną kopię ``multiseek/js/multiseek.js`` — musi ona wygrywać z
plikiem z pakietu ``django-multiseek`` zarówno przy ``collectstatic``, jak
i przy serwowaniu przez findery.
"""

import json
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.urls import reverse

import bpp

PLIK = "multiseek/js/multiseek.js"


def test_multiseek_js_z_bpp_ma_pierwszenstwo():
    znaleziony = Path(finders.find(PLIK)).resolve()
    assert znaleziony == (Path(bpp.__file__).parent / "static" / PLIK).resolve()

    # collectstatic bierze pierwszy znaleziony plik: findery w kolejności
    # STATICFILES_FINDERS, aplikacje w kolejności INSTALLED_APPS.
    wszystkie = [Path(p).resolve() for p in finders.find(PLIK, find_all=True)]
    assert wszystkie[0] == znaleziony
    assert settings.STATICFILES_FINDERS[0] == (
        "django.contrib.staticfiles.finders.AppDirectoriesFinder"
    )
    assert settings.INSTALLED_APPS.index("bpp") < settings.INSTALLED_APPS.index(
        "multiseek"
    )


def test_multiseek_js_wstawia_etykiety_jako_tekst():
    zrodlo = Path(finders.find(PLIK)).read_text(encoding="utf-8")
    assert '.attr("data-html"' not in zrodlo
    assert ".html(v)" not in zrodlo
    assert ".html(value)" not in zrodlo


@pytest.mark.django_db
def test_formularz_multiseek_listy_wartosci_nie_zamykaja_skryptu(admin_client):
    from bpp.models import RodzajJednostki

    # Lista „Rodzaj jednostki” jest czytana z bazy przy każdym żądaniu.
    nazwa = "</script><b>xss</b> & co"
    RodzajJednostki.objects.create(nazwa=nazwa)

    res = admin_client.get(reverse("multiseek:index"))

    assert res.status_code == 200
    tresc = res.content.decode("utf-8")
    assert "</script><b>xss" not in tresc
    listy = json.loads(res.context["js_value_lists"])
    assert nazwa in listy["Rodzaj jednostki"]
