"""Konto zablokowane (``is_active=False``) w trakcie sesji traci dostęp.

Dotyczy każdego sposobu logowania: ORCID, OIDC, hasło, a także backendów,
których ``get_user`` nie sprawdza ``is_active`` (np. LDAP) — te łapie
``WylogujNieaktywnychMiddleware``.
"""

import pytest
from django.contrib.auth.backends import BaseBackend
from django.contrib.auth.models import Group
from django.test import override_settings
from django.urls import reverse

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models.profile import BppUser
from bpp.permissions import moze_wprowadzac_dane
from django_bpp.external_auth import OIDC_BACKEND, ORCID_BACKEND

pytestmark = pytest.mark.django_db

MODEL_BACKEND = "django.contrib.auth.backends.ModelBackend"
BACKEND_BEZ_SPRAWDZANIA = "bpp.tests.test_sesja_po_dezaktywacji.BackendBezSprawdzania"


# Minimalny komplet, bez którego konstruktor backendu mozilla-django-oidc
# rzuca ImproperlyConfigured.
OIDC_USTAWIENIA = {
    "OIDC_OP_TOKEN_ENDPOINT": "https://kc.example/token",
    "OIDC_OP_USER_ENDPOINT": "https://kc.example/userinfo",
    "OIDC_RP_CLIENT_ID": "bpp",
    "OIDC_RP_CLIENT_SECRET": "taj" + "ne",
}


class BackendBezSprawdzania(BaseBackend):
    """Jak LDAPBackend: ``get_user`` nie patrzy na ``is_active``."""

    def get_user(self, user_id):
        return BppUser.objects.filter(pk=user_id).first()


@pytest.mark.parametrize(
    "backend",
    [ORCID_BACKEND, OIDC_BACKEND, MODEL_BACKEND, BACKEND_BEZ_SPRAWDZANIA],
)
def test_dezaktywowane_konto_traci_sesje(client, normal_django_user, backend):
    backends = [MODEL_BACKEND, ORCID_BACKEND, OIDC_BACKEND, BACKEND_BEZ_SPRAWDZANIA]
    with override_settings(AUTHENTICATION_BACKENDS=backends, **OIDC_USTAWIENIA):
        client.force_login(normal_django_user, backend=backend)
        url = reverse("bpp:profil-uzytkownika")
        assert client.get(url).status_code == 200

        BppUser.objects.filter(pk=normal_django_user.pk).update(is_active=False)

        res = client.get(url)

    assert res.status_code == 302
    assert reverse("login_form") in res["Location"]


@pytest.mark.parametrize("backend", [ORCID_BACKEND, OIDC_BACKEND])
@override_settings(**OIDC_USTAWIENIA)
def test_get_user_backendu_pomija_nieaktywnych(normal_django_user, backend):
    from django.contrib.auth import load_backend

    normal_django_user.is_active = False
    normal_django_user.save()

    assert load_backend(backend).get_user(normal_django_user.pk) is None


def test_moze_wprowadzac_dane_wymaga_aktywnego_konta(normal_django_user):
    grupa, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    normal_django_user.groups.add(grupa)
    assert moze_wprowadzac_dane(normal_django_user)

    normal_django_user.is_active = False

    assert not moze_wprowadzac_dane(normal_django_user)
