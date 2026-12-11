import uuid
from unittest import mock

import pytest
from django.urls import reverse

from polon_api.client import Tokeny
from polon_api.models import PolonPolaczenie, PolonRekord, RodzajDanych

from .atrapy import tok

INSTYTUCJA = "00000000-0000-4000-0000-000000000003"


def _tokeny():
    from datetime import timedelta

    from django.utils import timezone

    teraz = timezone.now()
    return Tokeny(
        tok("access"),
        teraz + timedelta(minutes=15),
        tok("refresh-adm"),
        teraz + timedelta(days=30),
    )


@pytest.mark.django_db
def test_polacz_zapisuje_tylko_refresh_token(admin_client, uczelnia):
    with (
        mock.patch("polon_api.forms.zaloguj", return_value=_tokeny()) as zaloguj,
        mock.patch(
            "polon_api.client.PolonClient.instytucje",
            return_value=[{"id": INSTYTUCJA, "nazwa": "Instytucja testowa"}],
        ),
    ):
        haslo = "has" + "lo-testowe"
        res = admin_client.post(
            reverse("admin:polon_api_polonpolaczenie_polacz"),
            {
                "uczelnia": uczelnia.pk,
                "srodowisko": "demo",
                "login": "uzytkownik",
                "haslo": haslo,
                "kod_otp": "123456",
            },
        )
        assert res.status_code == 302
        zaloguj.assert_called_once_with("uzytkownik", haslo, "123456")

        polaczenie = PolonPolaczenie.objects.get()
        assert polaczenie.refresh_token == tok("refresh-adm")
        assert polaczenie.srodowisko == "demo"
        assert haslo not in str(PolonPolaczenie.objects.values().get())

        # Jedna instytucja → wybierana automatycznie.
        res = admin_client.get(res["Location"])
        assert res.status_code == 302

    polaczenie.refresh_from_db()
    assert str(polaczenie.instytucja_uuid) == INSTYTUCJA
    assert polaczenie.instytucja_nazwa == "Instytucja testowa"

    res = admin_client.get(
        reverse("admin:polon_api_polonpolaczenie_change", args=[polaczenie.pk])
    )
    assert "Pobierz teraz" in res.content.decode()
    assert tok("refresh-adm") not in res.content.decode()


@pytest.mark.django_db
def test_polacz_zly_kod_otp(admin_client, uczelnia):
    res = admin_client.post(
        reverse("admin:polon_api_polonpolaczenie_polacz"),
        {
            "uczelnia": uczelnia.pk,
            "srodowisko": "prod",
            "login": "u",
            "haslo": "h",
            "kod_otp": "12ab",
        },
    )
    assert res.status_code == 200
    assert "Kod OTP to 6 cyfr" in res.content.decode()
    assert not PolonPolaczenie.objects.exists()


@pytest.mark.django_db
def test_pobierz_teraz_zleca_zadanie(
    admin_client, uczelnia, django_capture_on_commit_callbacks
):
    polaczenie = PolonPolaczenie.objects.create(
        uczelnia=uczelnia,
        refresh_token=tok("r"),
        instytucja_uuid=uuid.UUID(INSTYTUCJA),
    )
    with mock.patch("polon_api.tasks.pobierz_dane_polon.delay") as delay:
        with django_capture_on_commit_callbacks(execute=True):
            res = admin_client.post(
                reverse("admin:polon_api_polonpolaczenie_pobierz", args=[polaczenie.pk])
            )
    assert res.status_code == 302
    delay.assert_called_once()
    assert delay.call_args.args[0] == polaczenie.pk


@pytest.mark.django_db
def test_rekordy_tylko_do_odczytu_z_podgladem_json(admin_client, uczelnia):
    rekord = PolonRekord.objects.create(
        uczelnia=uczelnia,
        instytucja_uuid=uuid.UUID(INSTYTUCJA),
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator="e1",
        dane={"employeeId": "e1", "surname": "Zażółć"},
        pierwsze_pobranie="2026-12-01T00:00Z",
        ostatnie_pobranie="2026-12-01T00:00Z",
    )
    lista = admin_client.get(
        reverse("admin:polon_api_polonrekord_changelist") + "?rodzaj=pracownik"
    )
    assert lista.status_code == 200
    assert "Zażółć" in lista.content.decode()

    res = admin_client.get(
        reverse("admin:polon_api_polonrekord_change", args=[rekord.pk])
    )
    assert res.status_code == 200
    assert "&quot;surname&quot;: &quot;Zażółć&quot;" in res.content.decode()

    res = admin_client.post(
        reverse("admin:polon_api_polonrekord_change", args=[rekord.pk]), {}
    )
    assert res.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa",
    [
        "admin:polon_api_polonrekord_changelist",
        "admin:polon_api_polonpolaczenie_changelist",
        "admin:polon_api_polonpolaczenie_polacz",
    ],
)
def test_zwykly_redaktor_nie_ma_dostepu(staff_client, nazwa):
    assert staff_client.get(reverse(nazwa)).status_code == 403
