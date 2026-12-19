"""POST do wyników wyszukiwarki (``results``, ``live-results``, eksport)
zapisuje formularz w sesji — podlega ochronie CSRF jak każdy inny POST."""

import json

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse
from django.utils import translation
from multiseek.views import MULTISEEK_SESSION_KEY

pytestmark = pytest.mark.django_db


def _formularz():
    from bpp.multiseek_registry import registry

    # Operator po polsku — tak, jak wysyła go strona (LocaleMiddleware).
    with translation.override(settings.LANGUAGE_CODE):
        operator = str(registry.get_field_by_name("Tytuł pracy").ops[0])
    return json.dumps(
        {
            "form_data": [
                None,
                {
                    "field": "Tytuł pracy",
                    "operator": operator,
                    "value": "x",
                    "prev_op": None,
                },
            ]
        }
    )


ADRESY = [
    lambda: reverse("multiseek:results"),
    lambda: reverse("live-results"),
    lambda: reverse("multiseek-export", args=("csv",)),
]


@pytest.fixture
def klient_csrf():
    return Client(enforce_csrf_checks=True)


def _token(klient):
    """Token CSRF tak, jak dostaje go przeglądarka: ze strony wyszukiwarki."""
    res = klient.get(reverse("multiseek:index"))
    assert res.status_code == 200
    return klient.cookies["csrftoken"].value


@pytest.mark.parametrize("adres", ADRESY)
def test_post_bez_tokenu_odrzucony(klient_csrf, uczelnia, adres):
    res = klient_csrf.post(adres(), {"json": _formularz()})

    assert res.status_code == 403
    assert MULTISEEK_SESSION_KEY not in klient_csrf.session


@pytest.mark.parametrize("adres", ADRESY)
def test_post_bez_tokenu_odrzucony_dla_zalogowanego(
    klient_csrf, uczelnia, admin_user, adres
):
    klient_csrf.force_login(admin_user)

    res = klient_csrf.post(adres(), {"json": _formularz()})

    assert res.status_code == 403
    assert MULTISEEK_SESSION_KEY not in klient_csrf.session


@pytest.mark.parametrize("nazwa_url", ["multiseek:results", "live-results"])
def test_post_z_tokenem_dziala(klient_csrf, uczelnia, nazwa_url):
    token = _token(klient_csrf)

    res = klient_csrf.post(
        reverse(nazwa_url), {"json": _formularz(), "csrfmiddlewaretoken": token}
    )

    assert res.status_code == 200
    assert klient_csrf.session[MULTISEEK_SESSION_KEY] == _formularz()


def test_post_z_naglowkiem_x_csrftoken_dziala(klient_csrf, uczelnia):
    token = _token(klient_csrf)

    res = klient_csrf.post(
        reverse("live-results"), {"json": _formularz()}, HTTP_X_CSRFTOKEN=token
    )

    assert res.status_code == 200


@pytest.mark.parametrize("nazwa_url", ["multiseek:results", "live-results"])
def test_get_wynikow_bez_tokenu_dziala(klient_csrf, uczelnia, nazwa_url):
    """GET (ramka podglądu, odnośniki do wyników) nie wymaga tokenu."""
    assert klient_csrf.get(reverse(nazwa_url)).status_code == 200


def test_strona_wyszukiwarki_daje_token_anonimowemu(klient_csrf, uczelnia):
    """Strona formularza ustawia ciasteczko csrftoken i podaje token dla JS
    (data-csrf) — bez tego przeglądarka nie wyśle zapytania."""
    res = klient_csrf.get(reverse("multiseek:index"))

    assert res.status_code == 200
    token = klient_csrf.cookies["csrftoken"].value
    assert token
    assert 'data-csrf="' in res.content.decode()
