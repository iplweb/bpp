import pytest
from django.test import Client
from django.urls import reverse

from bpp.views import update_multiseek_title


def test_update_multiseek_title(rf):
    req = rf.post("/", data={"value": "test\r\nof\nfun"})
    req.session = {}
    res = update_multiseek_title(req)
    assert res.content == b'"test<br>of<br>fun"'


# --- ochrona zmiany tytułu raportu (CSRF, tylko POST) ---


@pytest.fixture
def klient_csrf():
    return Client(enforce_csrf_checks=True)


def _token(klient):
    """Token tak, jak dostaje go JS: ze strony wyszukiwarki."""
    res = klient.get(reverse("multiseek:index"))
    assert res.status_code == 200
    return klient.cookies["csrftoken"].value


@pytest.mark.django_db
@pytest.mark.parametrize("metoda", ["get", "head"])
def test_update_multiseek_title_tylko_post(klient_csrf, uczelnia, metoda):
    sesja = klient_csrf.session
    sesja["MULTISEEK_TITLE"] = "Stary"
    sesja.save()

    res = getattr(klient_csrf, metoda)(reverse("bpp:update_multiseek_title"))

    assert res.status_code == 405
    assert klient_csrf.session["MULTISEEK_TITLE"] == "Stary"


@pytest.mark.django_db
def test_update_multiseek_title_post_bez_tokenu_odrzucony(klient_csrf, uczelnia):
    sesja = klient_csrf.session
    sesja["MULTISEEK_TITLE"] = "Stary"
    sesja.save()

    res = klient_csrf.post(reverse("bpp:update_multiseek_title"), {"value": "Obcy"})

    assert res.status_code == 403
    assert klient_csrf.session["MULTISEEK_TITLE"] == "Stary"


@pytest.mark.django_db
def test_update_multiseek_title_post_z_tokenem_zmienia_tytul(klient_csrf, uczelnia):
    token = _token(klient_csrf)

    res = klient_csrf.post(
        reverse("bpp:update_multiseek_title"),
        {"value": "Nowy tytuł", "csrfmiddlewaretoken": token},
    )

    assert res.status_code == 200
    assert res.json() == "Nowy tytuł"
    assert klient_csrf.session["MULTISEEK_TITLE"] == "Nowy tytuł"
