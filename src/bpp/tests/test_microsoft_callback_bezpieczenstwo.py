"""Logowanie Microsoft: odpowiedzi callbacku, host startu, cache, metody."""

import logging
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.sites.models import Site
from django.urls import reverse

pytestmark = [pytest.mark.uruchom_tylko_z_microsoft_auth, pytest.mark.django_db]

KANONICZNY = "bpp.uczelnia-a.pl"
ALIAS = "www.uczelnia-a.pl"
WSTAWKA = "<script>alert(1)</script>"


@pytest.fixture
def dwa_hosty(settings):
    settings.ALLOWED_HOSTS = [KANONICZNY, ALIAS]
    site = Site.objects.get(pk=settings.SITE_ID)
    site.domain = KANONICZNY
    site.save()


def _start(client, nazwa, host, **parametry):
    return client.get(reverse(nazwa), parametry, HTTP_HOST=host, secure=True)


def _state_i_nonce(client, host=KANONICZNY):
    from bpp.auth.microsoft_views import NONCE_COOKIE

    res = _start(client, "microsoft:to-auth-redirect", host)
    state = parse_qs(urlsplit(res["Location"]).query)["state"][0]
    return state, res.cookies[NONCE_COOKIE].value


# --- odpowiedzi błędów callbacku -------------------------------------------


@pytest.mark.parametrize(
    "callback", ["microsoft:from-auth-redirect", "microsoft:auth-callback"]
)
def test_blad_z_microsoftu_nie_jest_odbijany(client, dwa_hosty, callback, caplog):
    state, _ = _state_i_nonce(client)

    with caplog.at_level(logging.WARNING, logger="bpp.auth.microsoft_views"):
        res = client.post(
            reverse(callback),
            {
                "state": state,
                "error": "access_denied" + WSTAWKA,
                "error_description": "AADSTS50020: konto jan@example.com " + WSTAWKA,
            },
            HTTP_HOST=KANONICZNY,
            secure=True,
        )

    tresc = res.content.decode()
    assert res.status_code == 400
    assert "<script>alert" not in tresc
    assert "jan@example.com" not in tresc
    assert res["X-Content-Type-Options"] == "nosniff"
    # Do logu trafia kod AADSTS, ale nie opis z adresem e-mail.
    assert "AADSTS50020" in caplog.text
    assert "jan@example.com" not in caplog.text
    assert "<script>" not in caplog.text


def test_blad_callbacku_z_przekierowaniem_to_zwykly_tekst(client, dwa_hosty):
    res = client.post(
        reverse("microsoft:from-auth-redirect"),
        {"state": "zly", "code": "kod"},
        HTTP_HOST=KANONICZNY,
        secure=True,
    )

    assert res.status_code == 400
    assert res["Content-Type"].startswith("text/plain")
    assert "Wróć do strony logowania" in res.content.decode()


@pytest.mark.parametrize(
    "callback", ["microsoft:from-auth-redirect", "microsoft:auth-callback"]
)
def test_callback_nie_jest_cache_owany(client, dwa_hosty, callback):
    res = client.post(
        reverse(callback), {"state": "zly"}, HTTP_HOST=KANONICZNY, secure=True
    )

    assert "no-store" in res["Cache-Control"]


# --- start logowania na hoście adresu zwrotnego ----------------------------


@pytest.mark.parametrize(
    "start", ["microsoft:to-auth-redirect", "bpp:microsoft_auth_redirect"]
)
def test_start_na_aliasie_przechodzi_na_host_adresu_zwrotnego(client, dwa_hosty, start):
    from bpp.auth.microsoft_views import NONCE_COOKIE

    res = _start(client, start, ALIAS, next=f"https://{ALIAS}/bpp/panel/?a=1")

    assert res.status_code == 302
    adres = urlsplit(res["Location"])
    assert adres.netloc == KANONICZNY
    assert adres.path == reverse(start)
    assert parse_qs(adres.query)["next"] == ["/bpp/panel/?a=1"]
    # Na aliasie nie powstaje ani state, ani ciasteczko.
    assert NONCE_COOKIE not in res.cookies

    # Na hoście kanonicznym — normalny start z ciasteczkiem i ``next``.
    res = client.get(res["Location"], HTTP_HOST=KANONICZNY, secure=True)
    assert res.status_code == 302
    assert NONCE_COOKIE in res.cookies
    state = parse_qs(urlsplit(res["Location"]).query)["state"][0]
    from django.core.signing import loads

    assert loads(state, salt="microsoft_auth")["next"] == "/bpp/panel/?a=1"


def test_start_na_aliasie_odrzuca_obcy_next(client, dwa_hosty):
    res = _start(
        client, "microsoft:to-auth-redirect", ALIAS, next="https://evil.example/"
    )

    adres = urlsplit(res["Location"])
    assert adres.netloc == KANONICZNY
    assert "next" not in parse_qs(adres.query)


def test_start_na_aliasie_nie_robi_adresu_wzglednego_protokolu(client, dwa_hosty):
    # ``https://alias//evil.example/x`` jest na tym samym hoście, ale sama
    # ścieżka ``//evil.example/x`` byłaby obcym hostem.
    res = _start(
        client,
        "microsoft:to-auth-redirect",
        ALIAS,
        next=f"https://{ALIAS}//evil.example/x",
    )

    nxt = parse_qs(urlsplit(res["Location"]).query)["next"][0]
    assert nxt == "/evil.example/x"


def test_start_json_na_aliasie_zwraca_adres_na_hoscie_zwrotnym(client, dwa_hosty):
    from bpp.auth.microsoft_views import NONCE_COOKIE

    res = _start(client, "bpp:microsoft_auth_redirect", ALIAS, format="json")

    assert urlsplit(res.json()["auth_url"]).netloc == KANONICZNY
    assert NONCE_COOKIE not in res.cookies


def test_logowanie_z_aliasu_konczy_sie_zalogowaniem(
    client, dwa_hosty, mocker, admin_user
):
    from django.contrib.auth import SESSION_KEY
    from microsoft_auth import views

    admin_user.backend = "bpp.auth.microsoft.BppMicrosoftAuthenticationBackend"
    mocker.patch.object(views, "authenticate", return_value=admin_user)

    res = _start(client, "microsoft:to-auth-redirect", ALIAS, next="/bpp/")
    res = client.get(res["Location"], HTTP_HOST=KANONICZNY, secure=True)
    state = parse_qs(urlsplit(res["Location"]).query)["state"][0]

    res = client.post(
        reverse("microsoft:from-auth-redirect"),
        {"state": state, "code": "kod"},
        HTTP_HOST=KANONICZNY,
        secure=True,
    )

    assert res.status_code == 302
    assert res["Location"] == "/bpp/"
    assert int(client.session[SESSION_KEY]) == admin_user.pk


@pytest.mark.parametrize(
    "start", ["microsoft:to-auth-redirect", "bpp:microsoft_auth_redirect"]
)
def test_start_logowania_nie_jest_cache_owany(client, dwa_hosty, start):
    res = _start(client, start, KANONICZNY)

    assert "no-store" in res["Cache-Control"]


def test_ciasteczko_nonce_tylko_dla_sciezek_callbacku(client, dwa_hosty):
    from bpp.auth.microsoft_views import NONCE_COOKIE

    res = _start(client, "microsoft:to-auth-redirect", KANONICZNY)
    cookie = res.cookies[NONCE_COOKIE]

    assert cookie["path"] == "/microsoft/"
    assert reverse("microsoft:from-auth-redirect").startswith(cookie["path"])
    assert reverse("microsoft:auth-callback").startswith(cookie["path"])
    assert cookie["secure"] and cookie["httponly"]
    assert cookie["samesite"] == "None"


# --- domyślne logowanie: POST ----------------------------------------------


def test_post_na_strone_logowania_przekierowuje_jak_get(client, settings):
    from django.conf import settings as dj

    if getattr(dj, "OIDC_LOGIN_ENABLED", False):
        pytest.skip("login_form obsługuje dyspozytor OIDC")

    res = client.post(reverse("login_form") + "?next=/bpp/", {"cokolwiek": "x"})

    assert res.status_code == 303
    assert res["Location"].startswith(reverse("microsoft:to-auth-redirect"))
    assert "next=%2Fbpp%2F" in res["Location"]


# --- CSRF: callback przyjmuje POST od Microsoftu ----------------------------
#
# Domyślny klient testowy Django pomija kontrolę CSRF, więc testy wyżej nie
# zauważyłyby, że callback odrzuca formularz z Microsoftu (403). Tu klient
# sprawdza CSRF jak prawdziwa przeglądarka, a POST przychodzi z domeny
# Microsoftu, bez tokenu CSRF.

MICROSOFT_ORIGIN = "https://login.microsoftonline.com"


@pytest.fixture
def klient_csrf():
    from django.test import Client

    return Client(enforce_csrf_checks=True)


def _post_od_microsoftu(klient, callback, dane):
    return klient.post(
        reverse(callback),
        dane,
        HTTP_HOST=KANONICZNY,
        HTTP_ORIGIN=MICROSOFT_ORIGIN,
        HTTP_REFERER=MICROSOFT_ORIGIN + "/",
        secure=True,
    )


@pytest.mark.parametrize(
    "callback,status",
    [("microsoft:from-auth-redirect", 302), ("microsoft:auth-callback", 200)],
)
def test_logowanie_z_kontrola_csrf_konczy_sie_zalogowaniem(
    klient_csrf, dwa_hosty, mocker, admin_user, callback, status
):
    from django.contrib.auth import SESSION_KEY
    from microsoft_auth import views

    admin_user.backend = "bpp.auth.microsoft.BppMicrosoftAuthenticationBackend"
    mocker.patch.object(views, "authenticate", return_value=admin_user)

    state, _ = _state_i_nonce(klient_csrf)
    res = _post_od_microsoftu(klient_csrf, callback, {"state": state, "code": "kod"})

    assert res.status_code == status
    assert int(klient_csrf.session[SESSION_KEY]) == admin_user.pk


@pytest.mark.parametrize(
    "callback", ["microsoft:from-auth-redirect", "microsoft:auth-callback"]
)
def test_kontrola_csrf_obcy_nonce_odrzucony(
    klient_csrf, dwa_hosty, mocker, admin_user, callback
):
    from django.contrib.auth import SESSION_KEY
    from django.test import Client
    from microsoft_auth import views

    mocker.patch.object(views, "authenticate", return_value=admin_user)

    # ``state`` z logowania rozpoczętego w innej przeglądarce.
    state, _ = _state_i_nonce(Client())
    _state_i_nonce(klient_csrf)
    res = _post_od_microsoftu(klient_csrf, callback, {"state": state, "code": "kod"})

    assert res.status_code == 400
    assert SESSION_KEY not in klient_csrf.session
    views.authenticate.assert_not_called()


@pytest.mark.parametrize(
    "error,oczekiwany",
    [
        ("access_denied", "access_denied"),
        ("access_denied\n", "<nieprawidłowy>"),
        ("access_denied\nfalszywy wpis", "<nieprawidłowy>"),
        ("x" * 65, "<nieprawidłowy>"),
        (None, "<nieprawidłowy>"),
    ],
)
def test_kod_bledu_do_logu_tylko_caly_kod(error, oczekiwany):
    from bpp.auth.microsoft_views import _kod_bledu_do_logu

    assert _kod_bledu_do_logu(error) == oczekiwany
