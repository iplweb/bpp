"""Logowanie przez LDAP nie włącza konta wyłączonego w BPP."""

from types import SimpleNamespace

import pytest
from django.contrib.auth.backends import BaseBackend
from django.test import override_settings
from django.urls import reverse

from bpp.models.profile import BppUser, uzupelnij_konto_z_ldap

pytestmark = pytest.mark.django_db

HASLO = "Ldap" + "Haslo-123!"
BACKEND_JAK_LDAP = "bpp.tests.test_ldap_konto_wylaczone.BackendJakLdap"


def _ldap_user(**attrs):
    domyslne = {"givenName": ["Jan"], "sn": ["Kowalski"], "mail": ["jan@example.pl"]}
    domyslne.update(attrs)
    return SimpleNamespace(attrs=domyslne)


class BackendJakLdap(BaseBackend):
    """Jak ``django_auth_ldap.backend.LDAPBackend``: po poprawnym haśle
    z katalogu uzupełnia konto (sygnał ``populate_user``), zapisuje je
    i zwraca — bez sprawdzania ``is_active``."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if password != HASLO:
            return None
        user = BppUser.objects.filter(username=username).first()
        if user is None:
            user = BppUser(username=username)
            user.set_unusable_password()
        uzupelnij_konto_z_ldap(user, _ldap_user())
        user.save()
        return user

    def get_user(self, user_id):
        return BppUser.objects.filter(pk=user_id).first()


def test_uzupelnij_konto_z_ldap_nie_wlacza_wylaczonego_konta():
    user = BppUser.objects.create(username="wylaczony", is_active=False)

    uzupelnij_konto_z_ldap(user, _ldap_user())

    assert user.is_active is False
    assert user.first_name == "Jan"


def test_uzupelnij_konto_z_ldap_nowe_konto_aktywne():
    user = BppUser(username="nowy", is_active=False)

    uzupelnij_konto_z_ldap(user, _ldap_user())

    assert user.is_active is True
    assert user.is_staff is False
    assert user.is_superuser is False


@override_settings(AUTHENTICATION_BACKENDS=[BACKEND_JAK_LDAP])
def test_logowanie_ldap_na_konto_wylaczone_sie_nie_udaje(client):
    BppUser.objects.create(username="wylaczony", is_active=False)

    res = client.post(
        reverse("login_form"), {"username": "wylaczony", "password": HASLO}
    )

    assert "_auth_user_id" not in client.session
    assert res.status_code == 200
    assert BppUser.objects.get(username="wylaczony").is_active is False


@override_settings(AUTHENTICATION_BACKENDS=[BACKEND_JAK_LDAP])
def test_logowanie_ldap_na_konto_aktywne_dziala(client):
    BppUser.objects.create(username="aktywny", is_active=True)

    client.post(reverse("login_form"), {"username": "aktywny", "password": HASLO})

    assert "_auth_user_id" in client.session
