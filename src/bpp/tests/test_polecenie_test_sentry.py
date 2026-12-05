"""Polecenie ``test_sentry``: zdarzenie z fałszywymi danymi osobowymi
przechodzi przez konfigurację BPP i nie wynosi żadnej z nich."""

import json

import pytest
import sentry_sdk
from django.core.management import CommandError, call_command

from bpp.management.commands.test_sentry import falszywe_dane
from bpp.sentry_config import opcje_sentry
from bpp.tests.test_zglaszanie_bledow import AtrapaTransportu


@pytest.fixture
def sentry_bpp():
    """Sentry z opcjami jak na serwerze (bez DSN-a z ustawień)."""
    opcje = opcje_sentry()
    opcje["dsn"] = "https://klucz@glitchtip.invalid/1"
    opcje["transport"] = transport = AtrapaTransportu()
    sentry_sdk.init(**opcje)
    yield transport
    sentry_sdk.get_global_scope().set_client(None)


def test_zadne_dane_osobowe_nie_wychodza(sentry_bpp):
    call_command("test_sentry")

    (zdarzenie,) = sentry_bpp.zdarzenia
    tekst = json.dumps(zdarzenie, ensure_ascii=False)
    for nazwa, wartosc in falszywe_dane().items():
        assert wartosc not in tekst, nazwa
    assert zdarzenie["environment"] == "test"
    assert "bpp_test_sentry" in zdarzenie["tags"]
    # czyszczenie zadziałało (a nie np. zdarzenie przyszło puste)
    assert "[Filtered]" in tekst
    assert "[email]" in tekst
    assert "[pesel]" in tekst


def test_srodowisko_z_opcji(sentry_bpp):
    call_command("test_sentry", srodowisko="staging")

    (zdarzenie,) = sentry_bpp.zdarzenia
    assert zdarzenie["environment"] == "staging"


def test_bez_sentry_blad():
    sentry_sdk.get_global_scope().set_client(None)
    with pytest.raises(CommandError):
        call_command("test_sentry")
