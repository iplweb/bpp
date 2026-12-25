"""Nazwy i skrótu ukrytego wydziału (``widoczna=False``) nie widzi anonim."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Jednostka

NAZWA = "Wydział Zakonspirowany"
SKROT = "WZAKONSP"


@pytest.fixture
def jednostka_w_wydziale(uczelnia, settings):
    settings.DJANGO_BPP_SKROT_WYDZIALU_W_NAZWIE_JEDNOSTKI = True
    uczelnia.uzywaj_wydzialow = True
    uczelnia.pokazuj_tylko_jednostki_nadrzedne = False
    uczelnia.save()

    def zrob(widoczny):
        wydzial = baker.make(
            Jednostka,
            uczelnia=uczelnia,
            parent=None,
            nazwa=NAZWA,
            skrot=SKROT,
            widoczna=widoczny,
        )
        jednostka = baker.make(
            Jednostka,
            uczelnia=uczelnia,
            parent=wydzial,
            nazwa="Katedra Jawna",
            widoczna=True,
        )
        jednostka.refresh_from_db()
        assert jednostka.wydzial == wydzial
        return jednostka

    return zrob


def _adresy(jednostka):
    return [
        reverse("bpp:browse_jednostka", args=(jednostka.slug,)),
        reverse("bpp:browse_jednostki"),
        "/",
    ]


@pytest.mark.django_db
def test_ukryty_wydzial_niewidoczny_dla_anonima(client, jednostka_w_wydziale):
    for url in _adresy(jednostka_w_wydziale(widoczny=False)):
        tresc = client.get(url).content.decode()
        assert NAZWA not in tresc, url
        assert SKROT not in tresc, url


@pytest.mark.django_db
def test_widoczny_wydzial_zostaje(client, jednostka_w_wydziale):
    jednostka = jednostka_w_wydziale(widoczny=True)
    strona, lista, _ = _adresy(jednostka)

    tresc = client.get(strona).content.decode()
    assert NAZWA in tresc
    assert f"Katedra Jawna ({SKROT})" in tresc
    assert NAZWA in client.get(lista).content.decode()


@pytest.mark.django_db
def test_ukryty_wydzial_widzi_redaktor(
    client, normal_django_user, jednostka_w_wydziale
):
    grupa, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    normal_django_user.groups.add(grupa)
    client.force_login(normal_django_user)

    strona = _adresy(jednostka_w_wydziale(widoczny=False))[0]
    tresc = client.get(strona).content.decode()
    assert NAZWA in tresc
    assert f"Katedra Jawna ({SKROT})" in tresc


@pytest.mark.django_db
@pytest.mark.parametrize("widoczny", [True, False])
def test_nazwa_publiczna(jednostka_w_wydziale, widoczny):
    jednostka = jednostka_w_wydziale(widoczny=widoczny)
    assert str(jednostka) == f"Katedra Jawna ({SKROT})"
    oczekiwana = f"Katedra Jawna ({SKROT})" if widoczny else "Katedra Jawna"
    assert jednostka.nazwa_publiczna == oczekiwana
