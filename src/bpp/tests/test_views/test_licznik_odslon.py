"""Licznik odsłon Umami (``bpp.context_processors.umami``)."""

import pytest
from django.core.cache import cache
from django.urls import get_resolver, reverse

from bpp.context_processors.umami import LICZONE_WIDOKI, umami
from bpp.models import Uczelnia

ID_STRONY = "3f0c2a52-1111-4222-8333-444455556666"
# Bez rozszerzenia: po zbudowaniu assetów nazwa pliku ma w środku skrót treści.
SKRYPT = "bpp/js/licznik-odslon."


@pytest.fixture(autouse=True)
def _wlaczony_licznik(settings):
    settings.ALLOWED_HOSTS = ["*"]
    settings.UMAMI_ENABLED = True
    settings.UMAMI_WEBSITE_ID = ID_STRONY
    settings.UMAMI_SCRIPT_URL = "/_licznik/s.js"


def _html(client, url, **kwargs):
    res = client.get(url, **kwargs)
    assert res.status_code == 200
    return res.content.decode()


def _nazwy_widokow(resolver, przestrzen=""):
    for wzorzec in resolver.url_patterns:
        if hasattr(wzorzec, "url_patterns"):
            ns = wzorzec.namespace
            yield from _nazwy_widokow(
                wzorzec, f"{przestrzen}{ns}:" if ns else przestrzen
            )
        elif wzorzec.name:
            yield przestrzen + wzorzec.name


def test_licznik_domyslnie_wlaczony():
    assert Uczelnia._meta.get_field("licz_odslony").default is True


def test_liczone_widoki_istnieja():
    """Literówka albo zmiana nazwy trasy po cichu wyłączyłaby liczenie."""
    assert LICZONE_WIDOKI - set(_nazwy_widokow(get_resolver())) == set()


@pytest.mark.django_db
@pytest.mark.parametrize("zgoda", [None, "0", "1"])
def test_strona_publiczna_liczona_bez_wzgledu_na_ciasteczka(client, uczelnia, zgoda):
    if zgoda is not None:
        client.cookies["cookielaw_accepted"] = zgoda
    html = _html(client, reverse("bpp:browse_lata"))
    assert SKRYPT in html
    assert ID_STRONY in html
    assert "/_licznik/s.js" in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("ustawienie", "wartosc"),
    [("UMAMI_WEBSITE_ID", ""), ("UMAMI_ENABLED", False)],
)
def test_wylaczony_w_instalacji(client, uczelnia, settings, ustawienie, wartosc):
    setattr(settings, ustawienie, wartosc)
    assert SKRYPT not in _html(client, reverse("bpp:browse_lata"))


@pytest.mark.django_db
def test_zalogowany_nie_jest_liczony(admin_client, uczelnia):
    assert SKRYPT not in _html(admin_client, reverse("bpp:browse_lata"))


@pytest.mark.django_db
def test_strona_logowania_nie_jest_liczona(client, uczelnia):
    # Bez ``follow``: przy logowaniu przez Microsoft to przekierowanie na zewnątrz.
    res = client.get(reverse("login_form"))
    assert res.status_code in (200, 302)
    assert SKRYPT not in res.content.decode()


@pytest.mark.django_db
def test_nieznany_adres_nie_jest_liczony(client, uczelnia):
    res = client.get("/nie-ma-takiej-strony/")
    assert res.status_code == 404
    assert SKRYPT not in res.content.decode()


def test_zadanie_bez_dopasowanego_widoku(rf, uczelnia):
    """Tak renderuje ``generate_500_page`` — strona 500 jest bez licznika."""
    request = rf.get("/")
    request._uczelnia = uczelnia
    assert umami(request) == {}


def test_widoki_z_tokenami_i_danymi_poza_lista():
    zakazane = ("login", "password", "token", "zglos", "import", "admin", "przejscie")
    assert [w for w in LICZONE_WIDOKI if any(z in w for z in zakazane)] == []


@pytest.mark.django_db
def test_wylaczenie_dotyczy_jednej_uczelni_takze_przy_cache(
    client, settings, site1, site2, uczelnia1, uczelnia2
):
    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-licznik-odslon",
        },
    }
    cache.clear()
    uczelnia2.licz_odslony = False
    uczelnia2.save(update_fields=["licz_odslony"])
    url = reverse("bpp:browse_lata")

    # Dwa przebiegi: drugi idzie z cache'a stron publicznych.
    for _ in range(2):
        assert SKRYPT in _html(client, url, HTTP_HOST=site1.domain)
        assert SKRYPT not in _html(client, url, HTTP_HOST=site2.domain)
    cache.clear()
