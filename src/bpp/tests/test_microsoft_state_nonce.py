"""Callback logowania Microsoft przyjmuje tylko ``state`` z tej przeglądarki.

Podpisany ``state`` niesie losowy ``nonce``, który BPP zapisuje też w
ciasteczku przy starcie logowania. Odpowiedź Microsoftu bez pasującego
ciasteczka jest odrzucana i nikt nie zostaje zalogowany.
"""

from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth import SESSION_KEY
from django.core.signing import loads
from django.urls import reverse

pytestmark = [pytest.mark.uruchom_tylko_z_microsoft_auth, pytest.mark.django_db]


def _state_i_nonce(client, url):
    """Zacznij logowanie i zwróć (state z adresu Microsoftu, ciasteczko nonce)."""
    from bpp.auth.microsoft_views import NONCE_COOKIE

    res = client.get(url)
    assert res.status_code == 302
    state = parse_qs(urlsplit(res["Location"]).query)["state"][0]
    cookie = res.cookies[NONCE_COOKIE]
    assert cookie["samesite"] == "None"
    assert cookie["secure"]
    assert cookie["httponly"]
    return state, cookie.value


@pytest.fixture(autouse=True)
def host_adresu_zwrotnego(settings):
    """Logowanie startuje na hoście adresu zwrotnego (domena ``Site``)."""
    from django.contrib.sites.models import Site

    site = Site.objects.get(pk=settings.SITE_ID)
    site.domain = "testserver"
    site.save()


@pytest.fixture
def zalogowanie_microsoft(mocker, admin_user):
    from microsoft_auth import views

    admin_user.backend = "bpp.auth.microsoft.BppMicrosoftAuthenticationBackend"
    mocker.patch.object(views, "authenticate", return_value=admin_user)
    return admin_user


@pytest.mark.parametrize(
    "start", ["microsoft:to-auth-redirect", "bpp:microsoft_auth_redirect"]
)
def test_start_logowania_wiaze_state_z_ciasteczkiem(client, start):
    state, nonce = _state_i_nonce(client, reverse(start))

    assert loads(state, salt="microsoft_auth")["nonce"] == nonce


def test_callback_bez_ciasteczka_nonce_odrzucony(client, zalogowanie_microsoft):
    # State uzyskany w innej przeglądarce (innym kliencie).
    obcy = type(client)()
    state, _nonce = _state_i_nonce(obcy, reverse("microsoft:to-auth-redirect"))

    res = client.post(
        reverse("microsoft:from-auth-redirect"), {"state": state, "code": "kod"}
    )

    # Powrót na formularz logowania BPP (z komunikatem), bez zalogowania.
    assert res.status_code == 302
    assert res["Location"] == reverse("local_login_form")
    assert SESSION_KEY not in client.session


def test_callback_z_innym_nonce_odrzucony(client, zalogowanie_microsoft):
    from bpp.auth.microsoft_views import NONCE_COOKIE

    obcy = type(client)()
    state, _nonce = _state_i_nonce(obcy, reverse("microsoft:to-auth-redirect"))
    _state_i_nonce(client, reverse("microsoft:to-auth-redirect"))
    assert client.cookies[NONCE_COOKIE].value != _nonce

    res = client.post(
        reverse("microsoft:auth-callback"), {"state": state, "code": "kod"}
    )

    assert res.status_code == 400
    assert SESSION_KEY not in client.session


def test_callback_z_pasujacym_nonce_loguje(client, zalogowanie_microsoft):
    from bpp.auth.microsoft_views import NONCE_COOKIE

    state, _nonce = _state_i_nonce(client, reverse("microsoft:to-auth-redirect"))

    res = client.post(
        reverse("microsoft:from-auth-redirect"), {"state": state, "code": "kod"}
    )

    assert res.status_code == 302
    assert int(client.session[SESSION_KEY]) == zalogowanie_microsoft.pk
    # Nonce jest jednorazowy — callback kasuje ciasteczko.
    assert res.cookies[NONCE_COOKIE]["max-age"] == 0
