"""Po logowaniu Microsoft przekierowanie trafia wyłącznie na adres BPP.

Parametr ``next`` przechodzi przez podpisany ``state`` do callbacku biblioteki
django-microsoft-auth, która robi z niego ``redirect()``. Obcy adres ma zostać
odrzucony bez względu na to, którą drogą użytkownik wszedł do logowania.
"""

import pytest
from django.conf import settings
from django.core.signing import dumps
from django.middleware.csrf import CSRF_TOKEN_LENGTH

from django_bpp.views import _redirect_preserving_next

OBCY = "https://evil.example/"


def _callback(rf, mocker, next_url):
    from microsoft_auth import views

    from bpp.auth import microsoft_views

    mocker.patch.object(views, "authenticate", return_value=mocker.Mock())
    mocker.patch.object(views, "login")
    state = dumps(
        {"token": "a" * CSRF_TOKEN_LENGTH, "nonce": "n" * 20, "next": next_url},
        salt="microsoft_auth",
    )
    request = rf.post("/microsoft/from-auth-redirect/", {"state": state, "code": "kod"})
    request.COOKIES[microsoft_views.NONCE_COOKIE] = "n" * 20
    return microsoft_views.AuthenticateCallbackRedirect.as_view()(request)


def test_hook_callbacku_microsoft_ustawiony():
    assert (
        settings.MICROSOFT_AUTH_CALLBACK_HOOK
        == "bpp.auth.microsoft_hooks.bezpieczny_next"
    )


@pytest.mark.uruchom_tylko_z_microsoft_auth
@pytest.mark.django_db
@pytest.mark.parametrize("next_url", [OBCY, "//evil.example/", "javascript:alert(1)"])
def test_callback_microsoft_nie_przekierowuje_na_obcy_adres(rf, mocker, next_url):
    res = _callback(rf, mocker, next_url)

    assert res.status_code == 302
    assert res["Location"] == "/"


@pytest.mark.uruchom_tylko_z_microsoft_auth
@pytest.mark.django_db
def test_callback_microsoft_zachowuje_lokalny_next(rf, mocker):
    res = _callback(rf, mocker, "/bpp/raporty/?rok=2024")

    assert res.status_code == 302
    assert res["Location"] == "/bpp/raporty/?rok=2024"


def test_hook_usuwa_obcy_next(rf):
    from bpp.auth.microsoft_hooks import bezpieczny_next

    request = rf.post("/")
    assert "next" not in bezpieczny_next(request, {"next": OBCY, "message": {}})
    assert bezpieczny_next(request, {"next": "/a/", "message": {}})["next"] == "/a/"


@pytest.mark.parametrize("next_url", [OBCY, "//evil.example/"])
def test_redirect_preserving_next_pomija_obcy_adres(rf, next_url):
    request = rf.get("/accounts/login/", {"next": next_url})

    res = _redirect_preserving_next(request, "/microsoft/to-auth-redirect/")

    assert res["Location"] == "/microsoft/to-auth-redirect/"


def test_redirect_preserving_next_zachowuje_lokalny(rf):
    request = rf.get("/accounts/login/", {"next": "/o/authorize/?foo=bar"})

    res = _redirect_preserving_next(request, "/microsoft/to-auth-redirect/")

    assert res["Location"] == (
        "/microsoft/to-auth-redirect/?next=%2Fo%2Fauthorize%2F%3Ffoo%3Dbar"
    )


def test_login_form_microsoft_pomija_obcy_next(rf, mocker):
    from django_bpp import views

    mocker.patch.object(views, "reverse", return_value="/microsoft/to-auth-redirect/")
    request = rf.get("/accounts/login/", {"next": OBCY})

    res = views.MicrosoftLoginRedirectView.as_view()(request)

    assert res.status_code == 302
    assert res["Location"] == "/microsoft/to-auth-redirect/"
