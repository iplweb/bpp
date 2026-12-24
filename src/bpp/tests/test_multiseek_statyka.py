"""Wyszukiwarka (multiseek) wstawia etykiety z bazy jako tekst.

Pilnuje, że skrypt ``multiseek/js/multiseek.js`` z pakietu
``django-multiseek`` (od 0.10.5) i strona formularza nie wstawiają danych
z bazy jako HTML.
"""

import json
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

PLIK = "multiseek/js/multiseek.js"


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
