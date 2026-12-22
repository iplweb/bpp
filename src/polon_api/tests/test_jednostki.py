import pytest
from django.urls import reverse
from polon2_client import PolonPermissionError

from polon_api.models import PolonJednostka, PolonPobranie, RodzajDanych
from polon_api.pobieranie import KOMUNIKAT_BRAK_ROLI_INSTYTUCJE, pobierz

from .atrapy import FakeResponse, TrasySession, odpowiedz_tokena

DRZEWO = [
    {
        "uuid": "u1",
        "name": "Wydział Inżynierii Bezpieczeństwa",
        "kind": "FACULTY",
        "status": "OPERATING",
        "city": "Warszawa",
        "childUnits": [
            {
                "uuid": "u2",
                "name": "Katedra Ratownictwa",
                "kind": "DEPARTMENT",
                "childUnits": [],
            }
        ],
    }
]


def _sesja(jednostki):
    return TrasySession(
        {
            "/kind": FakeResponse(200, text="PUBLIC_UNIVERSITY"),
            "/public-university/" + "{}/units": jednostki,
        },
        odpowiedz_tokena(),
    )


def _klient(token, jednostki):
    s = _sesja(jednostki)
    s.trasy = {
        "/kind": FakeResponse(200, text="PUBLIC_UNIVERSITY"),
        f"/public-university/{token.instytucja_uuid}/units": jednostki,
    }
    return token.klient(session=s)


@pytest.mark.django_db
def test_struktura_uczelni_splaszczona_z_rodzicem(polon_token):
    klient = _klient(polon_token, FakeResponse(200, DRZEWO))
    p = pobierz(polon_token, RodzajDanych.JEDNOSTKA, klient=klient)
    assert p.liczba_rekordow == 2
    katedra = PolonJednostka.objects.get(identyfikator="u2")
    assert katedra.dane["parentUuid"] == "u1"
    assert "childUnits" not in katedra.dane


@pytest.mark.django_db
def test_struktura_bez_roli_czytelny_blad(polon_token):
    klient = _klient(polon_token, FakeResponse(403, text="Dostęp zabroniony"))
    with pytest.raises(PolonPermissionError):
        pobierz(polon_token, RodzajDanych.JEDNOSTKA, klient=klient)
    p = PolonPobranie.objects.get(rodzaj=RodzajDanych.JEDNOSTKA)
    assert p.status == PolonPobranie.Status.BLAD
    assert KOMUNIKAT_BRAK_ROLI_INSTYTUCJE in p.blad


@pytest.mark.django_db
def test_listy_rodzajow_w_adminie(admin_client, polon_token):
    klient = _klient(polon_token, FakeResponse(200, DRZEWO))
    pobierz(polon_token, RodzajDanych.JEDNOSTKA, klient=klient)
    tresc = admin_client.get(
        reverse("admin:polon_api_polonjednostka_changelist")
    ).content.decode()
    assert "Katedra Ratownictwa" in tresc
    assert "Wydział Inżynierii Bezpieczeństwa" in tresc  # także jako nadrzędna
    for model in ("polonpracownik", "polonprojekt", "polonpatent", "polonosiagniecie"):
        res = admin_client.get(reverse(f"admin:polon_api_{model}_changelist"))
        assert res.status_code == 200
        assert "Katedra" not in res.content.decode()
