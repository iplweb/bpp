from unittest import mock

import pytest
import sentry_sdk
import sentry_sdk.traces
from django.core.management import call_command

from bpp import zdarzenia_serwera
from bpp.tests.test_zglaszanie_bledow import AtrapaTransportu
from django_bpp.version import VERSION


def test_komenda_startu_zglasza_info():
    with mock.patch.object(zdarzenia_serwera, "capture_message") as m:
        call_command("zglos_start_serwera")
    m.assert_called_once_with(
        "Serwer startuje", level="info", tags={"wersja_bpp": VERSION}
    )


@pytest.mark.parametrize(
    "skonfigurowany, wywolan", [(True, 1), (False, 0)], ids=["z-tokenem", "bez-tokenu"]
)
def test_czeka_na_rollbara_tylko_gdy_skonfigurowany(skonfigurowany, wywolan):
    with (
        mock.patch.object(zdarzenia_serwera, "capture_message"),
        mock.patch.object(
            zdarzenia_serwera, "rollbar_skonfigurowany", return_value=skonfigurowany
        ),
        mock.patch.object(zdarzenia_serwera.rollbar, "wait") as wait,
    ):
        zdarzenia_serwera.zglos(zdarzenia_serwera.WYLACZA_SIE)
    assert wait.call_count == wywolan


@pytest.fixture
def atrapa_sentry():
    transport = AtrapaTransportu()
    sentry_sdk.init(
        dsn="https://klucz@glitchtip.invalid/1",
        transport=transport,
        default_integrations=False,
        auto_enabling_integrations=False,
    )
    yield transport
    sentry_sdk.get_global_scope().set_client(None)


def test_stala_grupa_mimo_spanu_sql(atrapa_sentry):
    """sentry-sdk 3: span zapytania SQL ustawia nazwę transakcji zakresu,
    a GlitchTip grupuje po niej (culprit) — zdarzenie życia serwera ma mieć
    stałą nazwę i fingerprint, inaczej każdy start z innym ostatnim zapytaniem
    tworzył nowy wpis i alert „nowy błąd” na produkcji."""
    with sentry_sdk.traces.start_span(name='SELECT "x" FROM "y"'):
        zdarzenia_serwera.zglos(zdarzenia_serwera.PRZYJMUJE_POLACZENIA)

    (zdarzenie,) = atrapa_sentry.zdarzenia
    assert zdarzenie["transaction"] == zdarzenia_serwera.TRANSAKCJA
    assert zdarzenie["fingerprint"] == [
        zdarzenia_serwera.TRANSAKCJA,
        zdarzenia_serwera.PRZYJMUJE_POLACZENIA,
    ]
    assert zdarzenie["level"] == "info"
