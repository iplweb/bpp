"""Formularz wyszukiwarki czyta ustawienia widoczności pól RAZ na żądanie.

Wcześniej każde z ~60 pól pytało bazę kilka razy (ponad 300 zapytań przy
każdym wyświetleniu formularza, na produkcji tyle samo odczytów z Redisa
przez cacheops).
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from bpp.models import BppMultiseekVisibility
from bpp.multiseek_registry import registry


def _zapytania_o_widocznosc(ctx):
    return [
        q["sql"]
        for q in ctx.captured_queries
        if "bpp_bppmultiseekvisibility" in q["sql"]
    ]


@pytest.mark.django_db
def test_formularz_wyszukiwarki_jedno_zapytanie_o_widocznosc(client, uczelnia):
    # Pierwsze wyświetlenie zakłada brakujące wiersze (raz w życiu bazy).
    assert client.get("/multiseek/").status_code == 200
    assert BppMultiseekVisibility.objects.count() > 0

    with CaptureQueriesContext(connection) as ctx:
        assert client.get("/multiseek/").status_code == 200

    zapytania = _zapytania_o_widocznosc(ctx)
    assert len(zapytania) == 1, zapytania
    assert not [q for q in zapytania if q.startswith(("INSERT", "UPDATE"))]


@pytest.mark.django_db
def test_zmiana_widocznosci_widoczna_od_nastepnego_zadania(rf, uczelnia):
    from django.contrib.auth.models import AnonymousUser

    def pola():
        request = rf.get("/multiseek/")
        request.user = AnonymousUser()
        return [p._nazwa_widocznosci() for p in registry.get_fields(request)]

    przed = pola()
    pierwsze = przed[0]
    BppMultiseekVisibility.objects.filter(field_name=pierwsze).update(public=False)

    assert pierwsze not in pola()


@pytest.mark.django_db
def test_kolejnosc_pol_z_bazy(rf, uczelnia):
    from django.contrib.auth.models import AnonymousUser

    def pola():
        request = rf.get("/multiseek/")
        request.user = AnonymousUser()
        return [p._nazwa_widocznosci() for p in registry.get_fields(request)]

    przed = pola()
    ostatnie = przed[-1]
    BppMultiseekVisibility.objects.filter(field_name=ostatnie).update(sort_order=0)
    BppMultiseekVisibility.objects.exclude(field_name=ostatnie).update(sort_order=5)

    assert pola()[0] == ostatnie
