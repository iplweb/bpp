"""``manage.py pomiar_jit`` — porównanie stron i raportów z JIT i bez."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection


@pytest.mark.django_db
def test_pomiar_jit_przechodzi_wszystkie_zadania(
    admin_user, uczelnia, autor_jan_kowalski
):
    wyjscie = StringIO()
    call_command("pomiar_jit", "--powtorzen", "1", "--prog-ms", "0", stdout=wyjscie)
    tekst = wyjscie.getvalue()

    for zadanie in (
        "publ: lista autorów",
        "admin: wyszukiwanie autora",
        "raport: ewaluacja",
        "raport: sloty uczelni (Celery)",
    ):
        assert zadanie in tekst
    # Komenda nie zostawia połączenia z wymuszonym trybem JIT.
    with connection.cursor() as kursor:
        kursor.execute("SELECT source FROM pg_settings WHERE name = 'jit'")
        assert kursor.fetchone()[0] != "session"


@pytest.mark.django_db
def test_pomiar_jit_bez_superuzytkownika(uczelnia):
    bledy = StringIO()
    call_command("pomiar_jit", "--powtorzen", "1", stderr=bledy)
    assert "superużytkownika" in bledy.getvalue()
