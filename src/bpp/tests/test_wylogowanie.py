"""Komunikat po wylogowaniu i wylogowanie z modułu redagowania."""

import sys
from types import ModuleType

import pytest
from django.contrib.auth.views import LogoutView
from django.contrib.messages import get_messages
from django.core.cache import cache
from django.test import Client
from django.urls import include, path, reverse

from bpp.wylogowanie import KOMUNIKAT

MODEL_BACKEND = "django.contrib.auth.backends.ModelBackend"


@pytest.fixture
def ustaw_widok_logout(settings):
    """Podstaw wybrany widok pod ``/logout/`` — niezależnie od konfiguracji."""
    nazwa = "bpp_test_urls_logout"

    def ustaw(widok):
        modul = ModuleType(nazwa)
        modul.urlpatterns = [
            path("logout/", widok.as_view(), name="logout"),
            path("", include("django_bpp.urls")),
        ]
        sys.modules[nazwa] = modul
        settings.ROOT_URLCONF = nazwa

    yield ustaw
    sys.modules.pop(nazwa, None)


@pytest.fixture
def cache_locmem(settings):
    poprzednie = settings.CACHES
    settings.CACHES = {
        **poprzednie,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-wylogowanie",
        },
    }
    cache.clear()
    yield
    cache.clear()
    settings.CACHES = poprzednie



def _na_stronie(client):
    return client.get("/", follow=True).content.decode()


def _komunikat_w_js():
    from django.utils.html import escapejs

    return str(escapejs(KOMUNIKAT))


@pytest.mark.django_db
def test_zwykle_wylogowanie_pokazuje_komunikat_raz(
    uczelnia, admin_client, ustaw_widok_logout
):
    ustaw_widok_logout(LogoutView)
    odpowiedz = admin_client.post("/logout/")
    assert odpowiedz.status_code == 302
    assert _komunikat_w_js() in _na_stronie(admin_client)
    assert _komunikat_w_js() not in _na_stronie(admin_client)


@pytest.mark.django_db
def test_admin_logout_pokazuje_komunikat(uczelnia, admin_client):
    admin_client.post(reverse("admin:logout"))
    assert _komunikat_w_js() in _na_stronie(admin_client)


@pytest.mark.django_db
@pytest.mark.parametrize("ktory", ["oidc", "microsoft", "microsoft-sesja-oidc"])
def test_wylogowanie_przez_sso_komunikat_czeka_na_powrot(
    uczelnia, admin_user, settings, monkeypatch, ustaw_widok_logout, ktory
):
    """Komunikat przeżywa wyjście do dostawcy SSO i powrót na ``/``."""
    from django_bpp.views import MicrosoftLogoutView
    from oidc_integration.views import BppOIDCAwareLogoutView

    settings.OIDC_OP_LOGOUT_ENDPOINT = "https://kc.example/logout"
    if ktory != "microsoft":
        # Udaj sesję OIDC bez pełnej konfiguracji backendu.
        monkeypatch.setattr("oidc_integration.views.OIDC_BACKEND_PATH", MODEL_BACKEND)
    ustaw_widok_logout(
        BppOIDCAwareLogoutView if ktory == "oidc" else MicrosoftLogoutView
    )

    client = Client()
    client.force_login(admin_user, backend=MODEL_BACKEND)
    odpowiedz = client.post("/logout/")

    dostawca = (
        "https://login.microsoftonline.com/"
        if ktory == "microsoft"
        else "https://kc.example/logout"
    )
    assert odpowiedz.url.startswith(dostawca)
    # Powrót z domeny dostawcy to nawigacja GET — SameSite=Lax ją przepuszcza.
    assert odpowiedz.cookies["messages"]["samesite"] == "Lax"
    assert _komunikat_w_js() in _na_stronie(client)


@pytest.mark.django_db
def test_wylogowanie_spoza_logout_nie_daje_komunikatu(rf, admin_user):
    """Np. wygaśnięcie sesji: ``logout()`` przed dopasowaniem URL-a."""
    from django.contrib.auth.signals import user_logged_out
    from django.contrib.messages.storage.cookie import CookieStorage

    request = rf.get("/admin/")
    request._messages = CookieStorage(request)
    user_logged_out.send(sender=type(admin_user), request=request, user=admin_user)
    assert len(get_messages(request)) == 0


@pytest.mark.django_db
def test_komunikat_omija_cache_publiczny(
    uczelnia, admin_client, ustaw_widok_logout, cache_locmem
):
    """Ciepły cache nie gubi komunikatu, a komunikat nie trafia do cache'a."""
    ustaw_widok_logout(LogoutView)
    url = reverse("bpp:browse_lata")
    obcy = Client()

    # Ciepły cache: komunikat i tak jest widoczny.
    obcy.get(url)
    assert obcy.get(url)["X-BPP-Cache"] == "HIT"
    admin_client.post("/logout/")
    assert _komunikat_w_js() in admin_client.get(url).content.decode()

    # Zimny cache: strona z komunikatem nie zostaje zapamiętana.
    admin_client.force_login(_admin(), backend=MODEL_BACKEND)
    admin_client.post("/logout/")
    cache.clear()
    assert _komunikat_w_js() in admin_client.get(url).content.decode()
    kolejna = obcy.get(url)
    assert kolejna["X-BPP-Cache"] == "MISS"
    assert _komunikat_w_js() not in kolejna.content.decode()


def _admin():
    from bpp.models import BppUser

    return BppUser.objects.get(username="admin")


@pytest.mark.django_db
def test_admin_ma_formularz_wylogowania(uczelnia, admin_client):
    html = admin_client.get(reverse("admin:index")).content.decode()
    assert f'id="logout-form" action="{reverse("logout")}" method="post"' in html
    assert 'href="#wyloguj"' in html
    assert f'href="{reverse("admin:logout")}"' not in html
