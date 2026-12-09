"""„Przedstawiaj w PBN jako” nie daje nie-superużytkownikowi tokenu
superużytkownika — ``get_pbn_user()`` taką delegację pomija, a komenda
``delegacje_pbn_na_superuzytkownika`` ją raportuje i (z ``--napraw``) czyści.
"""

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from pbn_export_queue.operacje import NAZWA_KONTA_TECHNICZNEGO


@pytest.fixture
def superuzytkownik(db):
    return get_user_model().objects.create(
        username="szef", is_superuser=True, is_staff=True
    )


@pytest.fixture
def redaktor(db, superuzytkownik):
    u = get_user_model().objects.create(username="redaktor", is_staff=True)
    u.przedstawiaj_w_pbn_jako = superuzytkownik
    u.save()
    return u


def test_get_pbn_user_pomija_delegacje_na_superuzytkownika(redaktor):
    assert redaktor.get_pbn_user() == redaktor


def test_get_pbn_user_delegacja_na_zwyklego_dziala(db):
    User = get_user_model()
    wlasciciel = User.objects.create(username="wlasciciel-pbn")
    u = User.objects.create(username="pomocnik", przedstawiaj_w_pbn_jako=wlasciciel)
    assert u.get_pbn_user() == wlasciciel


def test_get_pbn_user_superuzytkownik_moze_delegowac(db, superuzytkownik):
    User = get_user_model()
    drugi = User.objects.create(
        username="drugi-szef", is_superuser=True, przedstawiaj_w_pbn_jako=None
    )
    drugi.przedstawiaj_w_pbn_jako = superuzytkownik
    drugi.save()
    assert drugi.get_pbn_user() == superuzytkownik


def test_get_pbn_user_konto_techniczne_moze_wskazywac_superuzytkownika(
    db, superuzytkownik
):
    techniczne = get_user_model().objects.create(
        username=NAZWA_KONTA_TECHNICZNEGO,
        is_active=False,
        przedstawiaj_w_pbn_jako=superuzytkownik,
    )
    assert techniczne.get_pbn_user() == superuzytkownik


def test_komenda_raportuje_bez_zmian(redaktor):
    out = StringIO()
    call_command("delegacje_pbn_na_superuzytkownika", stdout=out)

    assert "redaktor" in out.getvalue()
    assert "--napraw" in out.getvalue()
    redaktor.refresh_from_db()
    assert redaktor.przedstawiaj_w_pbn_jako_id is not None


def test_komenda_napraw_czysci_delegacje(redaktor, superuzytkownik):
    User = get_user_model()
    wlasciciel = User.objects.create(username="wlasciciel-pbn")
    pomocnik = User.objects.create(
        username="pomocnik", przedstawiaj_w_pbn_jako=wlasciciel
    )
    techniczne = User.objects.create(
        username=NAZWA_KONTA_TECHNICZNEGO,
        is_active=False,
        przedstawiaj_w_pbn_jako=superuzytkownik,
    )

    out = StringIO()
    call_command("delegacje_pbn_na_superuzytkownika", "--napraw", stdout=out)

    assert "Wyczyszczono 1" in out.getvalue()
    redaktor.refresh_from_db()
    assert redaktor.przedstawiaj_w_pbn_jako_id is None
    pomocnik.refresh_from_db()
    assert pomocnik.przedstawiaj_w_pbn_jako == wlasciciel
    techniczne.refresh_from_db()
    assert techniczne.przedstawiaj_w_pbn_jako == superuzytkownik


def test_komenda_brak_delegacji(db):
    out = StringIO()
    call_command("delegacje_pbn_na_superuzytkownika", stdout=out)
    assert "Brak delegacji" in out.getvalue()
