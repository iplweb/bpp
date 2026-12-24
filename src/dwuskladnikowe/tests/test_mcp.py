"""Klient MCP (OAuth) i 2FA: zgoda dopiero po drugim kroku, potem sam token."""

import base64
import hashlib
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from django.urls import reverse
from oauth2_provider.models import get_application_model

from dwuskladnikowe.logowanie import ADRES_DRUGIEGO_KROKU

from .conftest import HASLO, LOGIN

POWROT = "http://127.0.0.1:9999/callback"


@pytest.mark.django_db
def test_podlaczenie_klienta_mcp_z_2fa(client, konto_2fa, kod):
    App = get_application_model()
    app = App.objects.create(
        name="Klient MCP",
        client_type=App.CLIENT_PUBLIC,
        authorization_grant_type=App.GRANT_AUTHORIZATION_CODE,
        redirect_uris=POWROT,
    )
    weryfikator = "w" * 64
    skrot = hashlib.sha256(weryfikator.encode()).digest()
    dane = {
        "client_id": app.client_id,
        "response_type": "code",
        "redirect_uri": POWROT,
        "scope": "read",
        "state": "s",
        "code_challenge": base64.urlsafe_b64encode(skrot).rstrip(b"=").decode(),
        "code_challenge_method": "S256",
    }
    adres = f"{reverse('oauth2_provider:authorize')}?{urlencode(dane)}"

    logowanie = client.get(adres)["Location"]
    dalej = parse_qs(urlsplit(logowanie).query)["next"][0]
    odp = client.post(
        logowanie,
        {"username": LOGIN, "password": HASLO, "next": dalej},  # ggignore
    )
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    # Samo hasło nie doprowadzi do zgody.
    assert "code=" not in client.post(adres, dane | {"allow": "1"})["Location"]

    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == dalej
    assert client.get(dalej).status_code == 200
    odp = client.post(adres, dane | {"allow": "1"})
    kod_oauth = parse_qs(urlsplit(odp["Location"]).query)["code"][0]
    client.logout()

    tokeny = client.post(
        reverse("oauth2_provider:token"),
        {
            "grant_type": "authorization_code",
            "code": kod_oauth,
            "client_id": app.client_id,
            "redirect_uri": POWROT,
            "code_verifier": weryfikator,
        },
    ).json()
    odp = client.get(
        "/api/v1/autor/", HTTP_AUTHORIZATION=f"Bearer {tokeny['access_token']}"
    )
    assert odp.status_code == 200
    assert tokeny["refresh_token"]
