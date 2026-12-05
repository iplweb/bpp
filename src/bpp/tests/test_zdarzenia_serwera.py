from unittest import mock

import pytest
from django.core.management import call_command

from bpp import zdarzenia_serwera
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
