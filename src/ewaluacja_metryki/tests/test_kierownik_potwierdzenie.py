"""Wgląd kierownika w metryki jednostki wymaga potwierdzonego powiązania.

Konto, które samo dopasowało się do autora (po e-mailu albo imieniu
i nazwisku), nie dostaje wglądu w jednostki, którymi ten autor kieruje —
dane, po których się dopasowuje, edytuje także rola „indeks autorów”.
Potwierdza administrator kont, wybierając autora w formularzu konta.
"""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_INDEKS_AUTOROW
from bpp.models import Autor, Autor_Jednostka, Funkcja_Autora, Jednostka
from bpp.models.profile import BppUser
from ewaluacja_metryki.dostep_jednostek import (
    jednostki_do_wgladu,
    jednostki_kierowane,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def kierownik():
    jednostka = baker.make(Jednostka)
    funkcja, _ = Funkcja_Autora.objects.get_or_create(
        nazwa="kierownik", defaults={"skrot": "kier."}
    )
    autor = baker.make(
        Autor, imiona="Anna", nazwisko="Kierownicza", email="indeks@example.org"
    )
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka, funkcja=funkcja)
    return autor, jednostka


def test_indeks_autorow_nie_dostaje_wgladu_przez_auto_dopasowanie(client, kierownik):
    autor, _jednostka = kierownik
    user = BppUser.objects.create_user(
        username="indeks", email="indeks@example.org", is_staff=True
    )
    user.groups.add(Group.objects.get_or_create(name=GR_INDEKS_AUTOROW)[0])
    client.force_login(user)

    client.get(reverse("bpp:profil-uzytkownika"))

    user.refresh_from_db()
    # Powiązanie zostaje (widok własnego profilu), ale niepotwierdzone.
    assert user.autor_id == autor.pk
    assert not user.autor_potwierdzony
    assert not jednostki_kierowane(user).exists()
    assert not jednostki_do_wgladu(user).exists()


def test_potwierdzone_powiazanie_daje_wglad(kierownik):
    autor, jednostka = kierownik
    user = baker.make(BppUser, autor=autor, autor_potwierdzony=True)

    assert list(jednostki_kierowane(user)) == [jednostka]


def test_auto_dopasowanie_zdejmuje_potwierdzenie(kierownik):
    autor, _jednostka = kierownik
    user = BppUser.objects.create_user(username="x", email="indeks@example.org")
    user.autor_potwierdzony = True
    user.save()

    user.sprobuj_dopasowac_autora()

    user.refresh_from_db()
    assert user.autor_id == autor.pk
    assert not user.autor_potwierdzony


def test_admin_wybierajacy_autora_potwierdza(admin_client, kierownik):
    autor, _jednostka = kierownik
    user = BppUser.objects.create_user(username="kier", email="kier@example.org")
    url = reverse("admin:bpp_bppuser_change", args=[user.pk])
    form = admin_client.get(url).context["adminform"].form
    dane = {
        k: v
        for k, v in form.initial.items()
        if v is not None and not isinstance(v, list | tuple)
    }
    dane.update(
        {
            "username": "kier",
            "email": "kier@example.org",
            "autor": autor.pk,
            "date_joined_0": "2026-01-01",
            "date_joined_1": "10:00:00",
        }
    )
    dane.pop("password", None)
    dane.pop("last_login", None)

    res = admin_client.post(url, dane)

    assert res.status_code == 302, res.context["adminform"].form.errors
    user.refresh_from_db()
    assert user.autor_id == autor.pk
    assert user.autor_potwierdzony
