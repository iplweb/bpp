"""FD 745: migracja 0588 — angielska nazwa dyscypliny 2.11."""

import importlib

import pytest
from django.apps import apps
from model_bakery import baker

from bpp.models import Dyscyplina_Naukowa

migracja = importlib.import_module("bpp.migrations.0588_fd745_dyscyplina_2_11_en")


@pytest.mark.django_db
def test_wypelnia_pusta_nazwe_2_11():
    Dyscyplina_Naukowa.objects.filter(kod__in=["2.11", "02.11"]).delete()
    d = baker.make(
        Dyscyplina_Naukowa,
        kod="2.11",
        nazwa="ochrona dziedzictwa i konserwacja zabytków FD",
        nazwa_en="",
    )
    migracja.naprzod(apps, None)
    d.refresh_from_db()
    assert d.nazwa_en == "heritage protection and conservation of monuments"


@pytest.mark.django_db
def test_nie_nadpisuje_wpisanej_nazwy():
    Dyscyplina_Naukowa.objects.filter(kod__in=["2.11", "02.11"]).delete()
    d = baker.make(
        Dyscyplina_Naukowa, kod="2.11", nazwa="ochrona FD", nazwa_en="heritage"
    )
    migracja.naprzod(apps, None)
    d.refresh_from_db()
    assert d.nazwa_en == "heritage"
