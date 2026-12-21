"""Strona autora: przycisk dzielony „Edycja danych autora”."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp import const
from bpp.models import Autor

pytestmark = pytest.mark.django_db


@pytest.fixture
def autor(uczelnia):
    return baker.make(Autor, imiona="Jan", nazwisko="Przyciskowy")


def test_strona_autora_superuzytkownik_ma_przycisk_dzielony(superuser_client, autor):
    tresc = superuser_client.get(autor.get_absolute_url()).content.decode()
    assert "Edycja danych autora" in tresc
    assert reverse("admin:bpp_autor_change", args=(autor.pk,)) in tresc
    assert "data-edycja-autora" in tresc
    assert "Edycja profilu autora (jako administrator)" in tresc
    assert reverse("admin:bpp_profilautora_change", args=(autor.pk,)) in tresc
    # Dawne dwa osobne przyciski zniknęły.
    assert "Otwórz do edycji" not in tresc
    assert "Edytuj profil autora (biogram etc.)" not in tresc


def test_strona_autora_redaktor_ma_zwykly_przycisk(client, django_user_model, autor):
    user = django_user_model.objects.create_user(username="redaktor", password="x")
    user.groups.add(Group.objects.get_or_create(name=const.GR_WPROWADZANIE_DANYCH)[0])
    client.force_login(user)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Edycja danych autora" in tresc
    # Menu z edycją profilu w adminie jest tylko dla superużytkownika.
    assert "data-edycja-autora" not in tresc
    assert reverse("admin:bpp_profilautora_change", args=(autor.pk,)) not in tresc
