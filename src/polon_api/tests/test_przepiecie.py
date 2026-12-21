import pytest
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from polon_api.models import (
    PolonInstytucja,
    PolonPobranie,
    PolonRekord,
    RodzajDanych,
)

from .conftest import INSTYTUCJA


def _dane(token):
    teraz = timezone.now()
    pobranie = baker.make(
        PolonPobranie,
        uczelnia=token.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
    )
    PolonRekord.objects.create(
        uczelnia=token.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator="e1",
        dane={},
        pierwsze_pobranie=teraz,
        ostatnie_pobranie=teraz,
        pobranie=pobranie,
    )


@pytest.mark.django_db
def test_przepiecie_z_prod_na_demo_usuwa_pobrane_dane(admin_client, polon_token):
    _dane(polon_token)
    polon_token.srodowisko = "demo"
    polon_token.save()
    url = reverse("polon_api:przepnij_instytucje")

    # Strona POL-on proponuje przepięcie zamiast blokady.
    assert url in admin_client.get(reverse("polon_api:glowna")).content.decode()

    tresc = admin_client.get(url).content.decode()
    assert "Pobrane dotąd dane POL-on zostaną usunięte" in tresc
    assert PolonRekord.objects.count() == 1

    res = admin_client.post(url)
    assert res.status_code == 302
    powiazanie = PolonInstytucja.objects.get()
    assert powiazanie.srodowisko == "demo"
    assert powiazanie.zgodna(polon_token)
    assert not PolonRekord.objects.exists()
    assert not PolonPobranie.objects.exists()

    # Po przepięciu nie ma czego przepinać.
    assert admin_client.get(url).status_code == 302


@pytest.mark.django_db
def test_przepiecie_wymaga_uprawnienia(client, polon_token, django_user_model):
    from django.contrib.auth.models import Permission

    zwykly = baker.make(django_user_model, is_superuser=False, is_staff=True)
    zwykly.user_permissions.add(Permission.objects.get(codename="add_polontoken"))
    polon_token.uzytkownik = zwykly
    polon_token.srodowisko = "demo"
    polon_token.save()
    client.force_login(zwykly)
    assert client.get(reverse("polon_api:przepnij_instytucje")).status_code == 403
    assert PolonInstytucja.objects.get().srodowisko != "demo"


@pytest.mark.django_db
def test_bez_niezgodnosci_brak_przepiecia(admin_client, polon_token):
    res = admin_client.get(reverse("polon_api:przepnij_instytucje"))
    assert res.status_code == 302
