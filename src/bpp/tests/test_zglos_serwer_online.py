import urllib.error
from unittest import mock

import pytest
from django.core.management import call_command

from bpp.management.commands import zglos_serwer_online as modul
from django_bpp.version import VERSION


@pytest.fixture
def zgloszenie():
    with mock.patch.object(modul, "capture_message") as m:
        yield m


def test_odpowiada_zglasza_online(zgloszenie):
    odpowiedz = mock.MagicMock()
    odpowiedz.__enter__.return_value.status = 200
    with mock.patch("urllib.request.urlopen", return_value=odpowiedz):
        call_command("zglos_serwer_online", start=1.0)

    zgloszenie.assert_called_once()
    assert zgloszenie.call_args.args == ("Serwer online",)
    assert zgloszenie.call_args.kwargs["level"] == "info"
    assert zgloszenie.call_args.kwargs["tags"] == {"wersja_bpp": VERSION}
    assert zgloszenie.call_args.kwargs["extra"]["sekund_od_startu_kontenera"] > 0


def test_czeka_az_wstanie(zgloszenie):
    odpowiedz = mock.MagicMock()
    odpowiedz.__enter__.return_value.status = 200
    proby = [urllib.error.URLError("odmowa"), TimeoutError(), odpowiedz]
    with (
        mock.patch("urllib.request.urlopen", side_effect=proby) as urlopen,
        mock.patch.object(modul.time, "sleep"),
    ):
        call_command("zglos_serwer_online")
    assert urlopen.call_count == 3
    assert zgloszenie.call_args.args == ("Serwer online",)


def test_nie_odpowiada_zglasza_blad(zgloszenie):
    with mock.patch(
        "urllib.request.urlopen", side_effect=urllib.error.URLError("odmowa")
    ):
        call_command("zglos_serwer_online", limit=0)
    assert zgloszenie.call_args.args == ("Serwer nie odpowiada po starcie",)
    assert zgloszenie.call_args.kwargs["level"] == "error"


def test_bez_monitoringu_nic_nie_wysyla():
    """Bez SENTRY_DSN i tokenu Rollbara komenda kończy się bez błędu."""
    odpowiedz = mock.MagicMock()
    odpowiedz.__enter__.return_value.status = 200
    with (
        mock.patch("urllib.request.urlopen", return_value=odpowiedz),
        mock.patch("bpp.zglaszanie_bledow.rollbar.report_message") as raport,
        mock.patch("bpp.zglaszanie_bledow.rollbar_skonfigurowany", return_value=False),
    ):
        call_command("zglos_serwer_online")
    raport.assert_not_called()
