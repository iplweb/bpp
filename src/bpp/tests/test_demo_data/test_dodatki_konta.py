"""Konta demo przy istniejących kontach i bez ``--konta-demo``.

Osobny moduł: testy budują własne dane demo, a w ``test_dodatki.py`` dane
demo są wspólne dla modułu (widziałyby je)."""

import pytest
from django.contrib.auth import get_user_model

from bpp.tests.test_demo_data.test_dodatki import _create, _zapewnij_slowniki


@pytest.mark.django_db
def test_konta_demo_nie_zmieniaja_istniejacego(tmp_path):
    _zapewnij_slowniki()
    User = get_user_model()
    # Konto bez hasła (nieużywalne) — generator nie może ustawić mu „admin”.
    # Bez hasła w kodzie: skaner sekretów (GitGuardian) traktuje parę
    # login + hasło w teście jak wyciek.
    User.objects.create_user(username="admin")
    _create(
        tmp_path / "m.json",
        "--konta-demo",
        "--dwudyscyplinowcow=0",
        "--bez-rzadkich-typow",
        "--bez-brudow",
        "--bez-pbn",
        "--zgloszen=0",
    )
    admin = User.objects.get(username="admin")
    assert not admin.has_usable_password()
    assert not admin.is_superuser
    assert User.objects.filter(username="redaktor").exists()


@pytest.mark.django_db
def test_bez_kont_domyslnie(tmp_path):
    _zapewnij_slowniki()
    _create(tmp_path / "m.json", "--bez-pbn", "--bez-brudow")
    assert (
        not get_user_model()
        .objects.filter(username__in=["admin", "redaktor", "raporty", "user"])
        .exists()
    )
