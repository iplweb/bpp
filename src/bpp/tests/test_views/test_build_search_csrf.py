"""``BuildSearch`` nadpisuje zapytanie wyszukiwarki w sesji — wymaga tokenu
CSRF. Strony przeglądania są w ``cache_publiczny``, więc token przychodzi
z osobnego, niecache'owanego endpointu ``browse_build_search_token``."""

import pytest
from django.test import Client
from django.urls import reverse
from multiseek.views import MULTISEEK_SESSION_KEY

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _zezwol_na_hosty_testowe(settings):
    settings.ALLOWED_HOSTS = ["*"]


@pytest.fixture
def klient_csrf():
    # Domyślny klient testowy w ogóle nie sprawdza CSRF.
    return Client(enforce_csrf_checks=True)


def _dane(autor):
    return {"autor": str(autor.pk), "suggested-title": "Test"}


def test_build_search_post_bez_tokenu_odrzucony(
    klient_csrf, site1, uczelnia1, autor_uczelnia1
):
    odp = klient_csrf.post(
        reverse("bpp:browse_build_search"),
        data=_dane(autor_uczelnia1),
        HTTP_HOST=site1.domain,
    )

    assert odp.status_code == 403
    assert MULTISEEK_SESSION_KEY not in klient_csrf.session


def test_build_search_post_z_tokenem_z_endpointu_dziala(
    klient_csrf, site1, uczelnia1, autor_uczelnia1
):
    odp_tokenu = klient_csrf.get(
        reverse("bpp:browse_build_search_token"), HTTP_HOST=site1.domain
    )
    assert odp_tokenu.status_code == 200
    token = odp_tokenu.json()["token"]

    odp = klient_csrf.post(
        reverse("bpp:browse_build_search"),
        data={**_dane(autor_uczelnia1), "csrfmiddlewaretoken": token},
        HTTP_HOST=site1.domain,
    )

    assert odp.status_code == 302
    assert MULTISEEK_SESSION_KEY in klient_csrf.session


def test_build_search_post_z_naglowkiem_x_csrftoken_dziala(
    klient_csrf, site1, uczelnia1, autor_uczelnia1
):
    token = klient_csrf.get(
        reverse("bpp:browse_build_search_token"), HTTP_HOST=site1.domain
    ).json()["token"]

    odp = klient_csrf.post(
        reverse("bpp:browse_build_search"),
        data=_dane(autor_uczelnia1),
        HTTP_HOST=site1.domain,
        HTTP_X_CSRFTOKEN=token,
    )

    assert odp.status_code == 302


def test_build_search_zalogowany_bez_tokenu_odrzucony(
    klient_csrf, site1, uczelnia1, autor_uczelnia1, admin_user
):
    klient_csrf.force_login(admin_user)

    odp = klient_csrf.post(
        reverse("bpp:browse_build_search"),
        data=_dane(autor_uczelnia1),
        HTTP_HOST=site1.domain,
    )

    assert odp.status_code == 403


def test_token_build_search_nie_jest_cachowany(klient_csrf, site1, uczelnia1):
    odp = klient_csrf.get(
        reverse("bpp:browse_build_search_token"), HTTP_HOST=site1.domain
    )

    assert odp.status_code == 200
    cache_control = odp["Cache-Control"]
    assert "no-store" in cache_control
    assert "private" in cache_control
    assert "X-BPP-Cache" not in odp


def test_token_build_search_tylko_get(klient_csrf, site1, uczelnia1):
    odp = klient_csrf.post(
        reverse("bpp:browse_build_search_token"), HTTP_HOST=site1.domain
    )

    # POST bez tokenu odpada już na CSRF albo na require_GET — w żadnym
    # wypadku nie zwraca tokenu.
    assert odp.status_code in (403, 405)


def test_strona_autora_cachowana_mimo_formularza_build_search(
    client, settings, site1, uczelnia1, autor_uczelnia1
):
    """Strona autora nadal trafia do cache_publiczny i nie niesie tokenu —
    skrypt dosyłający token jest osobnym plikiem statycznym."""
    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-build-search-csrf",
        },
    }
    url = reverse("bpp:browse_autor", args=(autor_uczelnia1.pk,))

    pierwsza = client.get(url, HTTP_HOST=site1.domain)
    druga = client.get(url, HTTP_HOST=site1.domain)

    assert reverse("bpp:browse_build_search").encode() in pierwsza.content
    assert b"csrf" not in pierwsza.content.lower()
    assert pierwsza["X-BPP-Cache"] == "MISS"
    assert druga["X-BPP-Cache"] == "HIT"
