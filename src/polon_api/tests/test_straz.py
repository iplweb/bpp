from datetime import timedelta
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from polon_api.models import PolonInstytucja, PolonPobranie, RodzajDanych
from polon_api.pobieranie import zglos_postep
from polon_api.straz import (
    PobieranieAnulowane,
    przerwij_pobieranie,
    straz_pobierania,
)

from .conftest import INSTYTUCJA


def _trwajace(polon_instytucja, minut_temu, sygnal_minut_temu=None):
    teraz = timezone.now()
    PolonInstytucja.objects.filter(pk=polon_instytucja.pk).update(
        pobieranie_od=teraz - timedelta(minutes=minut_temu)
    )
    polon_instytucja.refresh_from_db()
    p = PolonPobranie.objects.create(
        uczelnia=polon_instytucja.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
    )
    PolonPobranie.objects.filter(pk=p.pk).update(
        rozpoczeto=teraz - timedelta(minutes=minut_temu),
        sygnal=(
            teraz - timedelta(minutes=sygnal_minut_temu)
            if sygnal_minut_temu is not None
            else None
        ),
    )
    return p


@pytest.mark.django_db
def test_straz_przerywa_pobieranie_bez_postepu(polon_instytucja):
    p = _trwajace(polon_instytucja, minut_temu=20, sygnal_minut_temu=6)
    assert straz_pobierania() == [polon_instytucja.uczelnia]
    p.refresh_from_db()
    polon_instytucja.refresh_from_db()
    assert p.status == PolonPobranie.Status.BLAD
    assert p.przerwij
    assert "brak postępu" in p.blad
    assert polon_instytucja.pobieranie_od is None


@pytest.mark.django_db
def test_straz_nie_rusza_pobierania_z_postepem(polon_instytucja):
    p = _trwajace(polon_instytucja, minut_temu=20, sygnal_minut_temu=1)
    assert straz_pobierania() == []
    p.refresh_from_db()
    assert p.status == PolonPobranie.Status.W_TOKU


@pytest.mark.django_db
def test_straz_zwalnia_uczelnie_bez_zadnego_pobrania(polon_instytucja):
    # Worker padł zaraz po zajęciu uczelni, zanim cokolwiek zapisał.
    PolonInstytucja.objects.filter(pk=polon_instytucja.pk).update(
        pobieranie_od=timezone.now() - timedelta(minutes=10)
    )
    assert straz_pobierania() == [polon_instytucja.uczelnia]
    polon_instytucja.refresh_from_db()
    assert polon_instytucja.pobieranie_od is None


@pytest.mark.django_db
def test_zadanie_konczy_sie_po_przerwaniu(polon_instytucja):
    p = _trwajace(polon_instytucja, minut_temu=1)
    zglos_postep(p, etap="lista", strona=2)  # jeszcze idzie
    przerwij_pobieranie(polon_instytucja.uczelnia, "Anulowane przez test.")
    with pytest.raises(PobieranieAnulowane, match="Anulowane przez test"):
        zglos_postep(p, etap="lista", strona=3)


@pytest.mark.django_db
def test_zawieszone_zadanie_nie_zwalnia_nowego_pobierania(polon_instytucja):
    stare = PolonInstytucja.objects.get(pk=polon_instytucja.pk)
    assert stare.zajmij_pobieranie()
    przerwij_pobieranie(polon_instytucja.uczelnia, "przerwane")
    nowe = PolonInstytucja.objects.get(pk=polon_instytucja.pk)
    assert nowe.zajmij_pobieranie()
    stare.zwolnij_pobieranie()  # zawieszone zadanie kończy się później
    nowe.refresh_from_db()
    assert nowe.pobieranie_trwa


@pytest.mark.django_db
def test_przycisk_anuluj(admin_client, polon_token, polon_instytucja):
    p = _trwajace(polon_instytucja, minut_temu=2, sygnal_minut_temu=0)
    tresc = admin_client.get(reverse("polon_api:postep")).content.decode()
    assert "Anuluj pobieranie" in tresc
    res = admin_client.post(reverse("polon_api:anuluj"))
    assert res.status_code == 302
    p.refresh_from_db()
    assert p.status == PolonPobranie.Status.BLAD
    assert "anulowane przez użytkownika" in p.blad


@pytest.mark.django_db
def test_strona_ostrzega_o_braku_postepu(admin_client, polon_token, polon_instytucja):
    _trwajace(polon_instytucja, minut_temu=10, sygnal_minut_temu=3)
    tresc = admin_client.get(reverse("polon_api:postep")).content.decode()
    assert "Od 3 min brak postępu" in tresc


@pytest.mark.django_db
def test_strona_uruchamia_straznika(admin_client, polon_token, polon_instytucja):
    p = _trwajace(polon_instytucja, minut_temu=30, sygnal_minut_temu=10)
    admin_client.get(reverse("polon_api:glowna"))
    p.refresh_from_db()
    assert p.status == PolonPobranie.Status.BLAD


def test_zadanie_beat_wola_straznika():
    from polon_api.tasks import straz_pobierania_polon

    with mock.patch("polon_api.straz.straz_pobierania", return_value=[]) as m:
        assert straz_pobierania_polon() == []
    m.assert_called_once()
