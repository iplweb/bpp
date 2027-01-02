"""Logowanie z przeglądarki API i uzyskanie tokenu OAuth po drugim składniku."""

import base64
import hashlib
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from django.test import Client
from django.urls import reverse
from oauth2_provider.models import get_access_token_model, get_grant_model

from dwuskladnikowe.logowanie import (
    ADRES_DRUGIEGO_KROKU,
    ADRES_USTAWIEN,
    SESJA_OCZEKUJE,
    SESJA_POTWIERDZONO,
    SESJA_WYMOG,
)

from .conftest import HASLO, LOGIN

pytestmark = pytest.mark.django_db


@pytest.fixture
def przegladarka():
    return Client(enforce_csrf_checks=True)


def _post(przegladarka, adres, dane):
    return przegladarka.post(
        adres,
        {**dane, "csrfmiddlewaretoken": przegladarka.cookies["csrftoken"].value},
        secure=True,
        HTTP_ORIGIN="https://testserver",
    )


def _haslo(przegladarka, dalej):
    adres = reverse("rest_framework:login")
    assert przegladarka.get(adres, secure=True).status_code == 200
    return _post(
        przegladarka,
        adres,
        {"username": LOGIN, "password": HASLO, "next": dalej},  # ggignore
    )


def test_formularz_api_nie_wpuszcza_admina_przed_2fa(przegladarka, konto_2fa, kod):
    konto_2fa.is_staff = True
    konto_2fa.is_superuser = True
    konto_2fa.save()
    dalej = "/admin/bpp/bppuser/"

    odp = _haslo(przegladarka, dalej)
    assert odp.status_code == 302
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    assert "_auth_user_id" not in przegladarka.session
    assert SESJA_OCZEKUJE in przegladarka.session
    assert przegladarka.get(dalej, secure=True).status_code == 302

    odp = _post(przegladarka, ADRES_DRUGIEGO_KROKU, {"kod": "bledny-kod"})
    assert odp.status_code == 200
    assert "_auth_user_id" not in przegladarka.session

    odp = _post(przegladarka, ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == dalej
    assert przegladarka.session["_auth_user_id"] == str(konto_2fa.pk)
    assert SESJA_OCZEKUJE not in przegladarka.session
    assert SESJA_POTWIERDZONO in przegladarka.session
    assert przegladarka.get(dalej, secure=True).status_code == 200


@pytest.mark.parametrize(
    "dalej, cel",
    [
        ("/api/v1/autor/?limit=5&offset=10", "/api/v1/autor/?limit=5&offset=10"),
        ("https://obcy.example/", "/"),
    ],
)
def test_formularz_api_powrot_po_2fa(przegladarka, konto_2fa, kod, dalej, cel):
    _haslo(przegladarka, dalej)
    odp = _post(przegladarka, ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == cel
    assert przegladarka.session["_auth_user_id"] == str(konto_2fa.pk)


def test_formularz_api_bez_2fa_i_wylogowanie(przegladarka, konto):
    odp = _haslo(przegladarka, "/api/v1/")
    assert odp["Location"] == "/api/v1/"
    assert przegladarka.session["_auth_user_id"] == str(konto.pk)
    assert SESJA_OCZEKUJE not in przegladarka.session

    odp = _post(przegladarka, reverse("rest_framework:logout"), {})
    assert odp.status_code == 302
    assert "_auth_user_id" not in przegladarka.session


def test_formularz_api_wymaga_csrf(przegladarka, konto_2fa):
    odp = przegladarka.post(
        reverse("rest_framework:login"),
        {"username": LOGIN, "password": HASLO},  # ggignore
        secure=True,
    )
    assert odp.status_code == 403
    assert SESJA_OCZEKUJE not in przegladarka.session
    assert "_auth_user_id" not in przegladarka.session


def test_formularz_api_respektuje_wymog_ustawienia_2fa(przegladarka, konto):
    konto.wymagaj_2fa = True
    konto.save()
    _haslo(przegladarka, "/api/v1/")
    assert SESJA_WYMOG in przegladarka.session
    for adres in ("/api/v1/", "/o/authorize/"):
        odp = przegladarka.get(adres, secure=True)
        assert odp["Location"] == ADRES_USTAWIEN


@pytest.mark.parametrize("formularz_api", [False, True])
def test_oauth_api_od_hasla_i_2fa_do_odswiezenia_i_odwolania(
    przegladarka, konto_2fa, kod, formularz_api
):
    """Prawdziwe logowanie i PKCE; klient REST nie dziedziczy sesji WWW."""
    klient = Client(enforce_csrf_checks=True)
    callback = "http://127.0.0.1:8765/callback"
    rejestracja = klient.post(
        "/o/register/",
        {"client_name": "Klient REST", "redirect_uris": [callback]},
        content_type="application/json",
        secure=True,
    )
    assert rejestracja.status_code == 201
    client_id = rejestracja.json()["client_id"]
    verifier = "v" * 64
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    parametry = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": callback,
        "scope": "read",
        "state": "powrot-do-klienta-rest",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "resource": "https://testserver/api/v1/",
    }
    autoryzacja = "/o/authorize/?" + urlencode(parametry)
    odp = przegladarka.get(autoryzacja, secure=True)
    assert odp.status_code == 302
    login_url = odp["Location"]
    dalej = parse_qs(urlsplit(login_url).query)["next"][0]
    assert dalej == autoryzacja
    if formularz_api:
        odp = _haslo(przegladarka, dalej)
    else:
        assert przegladarka.get(login_url, secure=True).status_code == 200
        odp = _post(
            przegladarka,
            urlsplit(login_url).path,
            {"username": LOGIN, "password": HASLO, "next": dalej},  # ggignore
        )
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    assert "_auth_user_id" not in przegladarka.session

    # Samo hasło nie daje też prawa zatwierdzenia aplikacji OAuth.
    assert przegladarka.get(autoryzacja, secure=True).status_code == 302
    odp = _post(przegladarka, "/o/authorize/", parametry | {"allow": "Authorize"})
    assert odp.status_code == 302
    assert not get_grant_model().objects.filter(user=konto_2fa).exists()
    assert not get_access_token_model().objects.filter(user=konto_2fa).exists()

    odp = _post(przegladarka, ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == autoryzacja
    assert przegladarka.get(autoryzacja, secure=True).status_code == 200
    odp = _post(przegladarka, "/o/authorize/", parametry | {"allow": "Authorize"})
    assert odp.status_code == 302
    powrot = parse_qs(urlsplit(odp["Location"]).query)
    assert powrot["state"] == [parametry["state"]]
    odpowiedz = klient.post(
        "/o/token/",
        {
            "grant_type": "authorization_code",
            "code": powrot["code"][0],
            "redirect_uri": callback,
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": parametry["resource"],
        },
        secure=True,
    )
    assert odpowiedz.status_code == 200
    tokeny = odpowiedz.json()
    assert tokeny["scope"] == "read"
    assert "_auth_user_id" not in klient.session
    whoami = klient.get(
        "/api/v1/whoami/",
        HTTP_AUTHORIZATION=f"Bearer {tokeny['access_token']}",
        secure=True,
    )
    assert whoami.status_code == 200
    assert whoami.json()["id"] == konto_2fa.pk

    odpowiedz = klient.post(
        "/o/token/",
        {
            "grant_type": "refresh_token",
            "refresh_token": tokeny["refresh_token"],
            "client_id": client_id,
            "resource": parametry["resource"],
        },
        secure=True,
    )
    assert odpowiedz.status_code == 200
    nowe = odpowiedz.json()
    assert nowe["refresh_token"] != tokeny["refresh_token"]
    assert nowe["scope"] == "read"
    naglowki = {"HTTP_AUTHORIZATION": f"Bearer {nowe['access_token']}"}
    assert klient.get("/api/v1/whoami/", secure=True, **naglowki).status_code == 200
    odpowiedz = klient.post(
        "/o/revoke_token/",
        {
            "token": nowe["refresh_token"],
            "token_type_hint": "refresh_token",
            "client_id": client_id,
        },
        secure=True,
    )
    assert odpowiedz.status_code == 200
    assert klient.get("/api/v1/whoami/", secure=True, **naglowki).status_code == 401
