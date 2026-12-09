"""Wejście na profil lub do ewaluacji nie wiąże konta OIDC z autorem.

Konta OIDC dopasowuje backend przy logowaniu, z uwzględnieniem zaufania do
claimów (tylko zweryfikowany e-mail, nigdy imię i nazwisko). Wejście na stronę
nie może tej reguły obejść. Pozostałe konta dopasowujemy jak dotąd.
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from model_bakery import baker

from bpp.models.profile import BppUser
from ewaluacja_metryki.views import MetrykiListView
from oidc_integration.backends import BppOIDCBackend
from oidc_integration.models import OIDCIdentity

pytestmark = pytest.mark.django_db


@pytest.fixture
def autor():
    return baker.make(
        "bpp.Autor", imiona="Jan", nazwisko="Kierownik", email="jan@example.org"
    )


@pytest.fixture
def konto_oidc(autor):
    user = BppUser.objects.create_user(
        username="student",
        email="jan@example.org",
        first_name="Jan",
        last_name="Kierownik",
    )
    OIDCIdentity.objects.create(user=user, issuer="https://kc.example", sub="1")
    return user


def test_profil_nie_wiaze_konta_oidc(client, konto_oidc):
    client.force_login(konto_oidc)

    assert client.get(reverse("bpp:profil-uzytkownika")).status_code == 200

    konto_oidc.refresh_from_db()
    assert konto_oidc.autor_id is None


def test_ewaluacja_nie_wiaze_konta_oidc(rf, konto_oidc):
    request = rf.get("/")
    request.user = konto_oidc
    widok = MetrykiListView()
    widok.setup(request)

    assert not widok.test_func()
    konto_oidc.refresh_from_db()
    assert konto_oidc.autor_id is None


def test_profil_wiaze_konto_lokalne(client, autor):
    user = BppUser.objects.create_user(username="jan", email="jan@example.org")
    client.force_login(user)

    client.get(reverse("bpp:profil-uzytkownika"))

    user.refresh_from_db()
    assert user.autor_id == autor.pk


def _backend():
    backend = object.__new__(BppOIDCBackend)
    backend.UserModel = get_user_model()
    return backend


@override_settings(OIDC_LOGIN_SKROT="")
def test_create_user_oidc_nie_dopasowuje_po_imieniu_i_nazwisku(autor):
    user = _backend().create_user(
        {
            "preferred_username": "student",
            "email": "student@example.org",
            "email_verified": True,
            "_bpp_email_trusted": True,
            "given_name": "Jan",
            "family_name": "Kierownik",
            "sub": "abc",
        }
    )

    user.refresh_from_db()
    assert user.autor_id is None


@override_settings(OIDC_LOGIN_SKROT="", OIDC_REQUIRE_EMAIL_VERIFIED=False)
def test_create_user_oidc_niezweryfikowany_email_nie_dopasowuje(autor):
    user = _backend().create_user(
        {
            "preferred_username": "student",
            "email": "jan@example.org",
            "email_verified": False,
            "given_name": "Ktos",
            "family_name": "Inny",
            "sub": "abc",
        }
    )

    user.refresh_from_db()
    assert user.autor_id is None


def test_update_user_oidc_nie_dopasowuje_po_imieniu_i_nazwisku(autor):
    user = BppUser.objects.create_user(
        username="student",
        email="student@example.org",
        first_name="Jan",
        last_name="Kierownik",
    )

    _backend().update_user(
        user, {"email": "student@example.org", "_bpp_email_trusted": True}
    )

    user.refresh_from_db()
    assert user.autor_id is None
