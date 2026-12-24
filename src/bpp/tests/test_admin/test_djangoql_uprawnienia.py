"""Widoki pomocnicze DjangoQL wymagają prawa podglądu modelu.

``explain/`` liczy rekordy pasujące do zapytania, ``suggestions/`` podpowiada
wartości pól, ``introspect/`` opisuje schemat — sam ``is_staff`` nie wystarcza.
"""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor

WIDOKI = ["explain", "suggestions", "introspect"]


def _url(widok):
    return reverse(f"admin:bpp_autor_djangoql_{widok}")


def _parametry(widok):
    if widok == "explain":
        return {"q": 'nazwisko = "Tajny"'}
    if widok == "suggestions":
        return {"field": "aktualna_jednostka__rel", "search": ""}
    return {}


@pytest.fixture
def pracownik(django_user_model):
    return django_user_model.objects.create_user(
        username="pracownik", password="has" + "lo-testowe-1", is_staff=True
    )


@pytest.mark.django_db
@pytest.mark.parametrize("widok", WIDOKI)
def test_djangoql_bez_prawa_podgladu_403(client, pracownik, widok):
    baker.make(Autor, nazwisko="Tajny")
    client.force_login(pracownik)

    res = client.get(_url(widok), _parametry(widok))

    assert res.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("widok", WIDOKI)
def test_djangoql_z_prawem_podgladu_dziala(client, pracownik, widok):
    baker.make(Autor, nazwisko="Tajny")
    pracownik.user_permissions.add(
        Permission.objects.get(codename="view_autor", content_type__app_label="bpp")
    )
    client.force_login(pracownik)

    res = client.get(_url(widok), _parametry(widok))

    assert res.status_code == 200
