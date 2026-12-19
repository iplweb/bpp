"""Komenda ``dopasuj_autorow_do_uzytkownikow`` nie dopasowuje kont OIDC.

Konta logujące się przez OpenID Connect dopasowuje do autora wyłącznie
backend przy logowaniu (z oceną, czy claimom można ufać). Komenda wołała
``sprobuj_dopasowac_autora()`` z domyślnymi flagami i wiązała takie konto
z autorem po samym imieniu i nazwisku.
"""

from io import StringIO

import pytest
from django.core.management import call_command
from model_bakery import baker

from bpp.models import Autor
from bpp.models.profile import BppUser
from oidc_integration.models import OIDCIdentity

pytestmark = pytest.mark.django_db


@pytest.fixture
def autor():
    return baker.make(Autor, imiona="Jan", nazwisko="Dopasowywany")


def _konto(username):
    return BppUser.objects.create_user(
        username=username, first_name="Jan", last_name="Dopasowywany"
    )


def test_komenda_pomija_konto_oidc(autor):
    user = _konto("oidc-jan")
    OIDCIdentity.objects.create(user=user, issuer="https://idp.example", sub="s1")

    call_command("dopasuj_autorow_do_uzytkownikow", stdout=StringIO())

    user.refresh_from_db()
    assert user.autor_id is None


def test_komenda_dopasowuje_konto_lokalne(autor):
    user = _konto("lokalny-jan")

    call_command("dopasuj_autorow_do_uzytkownikow", stdout=StringIO())

    user.refresh_from_db()
    assert user.autor == autor
    assert user.autor_potwierdzony is False
