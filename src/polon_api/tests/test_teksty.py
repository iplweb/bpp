from unittest import mock

import pytest
from django.urls import reverse
from polon2_client import PolonLoginError

from polon_api import pracownik
from polon_api.teksty import tekst_z_polon


def test_tekst_z_polon_przycina_i_czysci():
    assert tekst_z_polon(None) == ""
    assert tekst_z_polon("  Invalid\x00 user\n\tcredentials\u202e ") == (
        "Invalid user credentials"
    )
    dlugi = tekst_z_polon("x" * 10_000_000, limit=50)
    assert len(dlugi) == 50 and dlugi.endswith("…")


@pytest.mark.django_db
def test_opis_bledu_mcl_przyciety_na_stronie(admin_client, uczelnia):
    smieci = "<b>A</b>\x07" + "B" * 100_000
    login_mock = mock.Mock(side_effect=PolonLoginError("odmowa", smieci))
    with mock.patch("polon_api.forms.login", login_mock):
        res = admin_client.post(
            reverse("polon_api:zaloguj"),
            {
                "uczelnia": uczelnia.pk,
                "srodowisko": "prod",
                "login": "u",
                "haslo": "h" + "aslo",
                "kod_otp": "",
            },
        )
    tresc = res.content.decode()
    assert "B" * 400 not in tresc
    assert "B" * 200 in tresc
    assert "<b>A</b>" not in tresc  # escapowane przez Django
    assert "\x07" not in tresc


@pytest.mark.parametrize(
    "wartosc,oczekiwany",
    [
        ("https://orcid.org/0000-0002-1825-0097", "0000-0002-1825-0097"),
        ("0000-0002-1825-009x", "0000-0002-1825-009X"),
        ("<script>", None),
        ("0000-0002-1825-0097" + "9" * 1000, None),
    ],
)
def test_orcid_tylko_poprawny_format(wartosc, oczekiwany):
    szczegoly = {"dane": {"additionalData": {"orcid": wartosc}}}
    assert pracownik.orcid(szczegoly) == oczekiwany
