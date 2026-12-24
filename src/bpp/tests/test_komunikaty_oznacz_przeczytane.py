"""Oznaczanie powiadomień jako przeczytanych: tylko POST z tokenem CSRF,
powrót wyłącznie na własny host (bpp.views.komunikaty)."""

import pytest
from django.middleware.csrf import _get_new_csrf_string, _mask_cipher_secret
from django.test import Client
from django.urls import reverse
from messages_extends.models import Message
from model_bakery import baker

from bpp.models import BppUser

pytestmark = pytest.mark.django_db


@pytest.fixture
def uzytkownik():
    return baker.make(BppUser, username="czytelnik")


@pytest.fixture
def klient(uzytkownik):
    klient = Client(enforce_csrf_checks=True)
    klient.force_login(uzytkownik)
    return klient


def _wiadomosc(uzytkownik):
    return Message.objects.create(user=uzytkownik, message="Powiadomienie", level=20)


def _post_z_tokenem(klient, url, **extra):
    sekret = _get_new_csrf_string()
    klient.cookies["csrftoken"] = sekret
    return klient.post(url, HTTP_X_CSRFTOKEN=_mask_cipher_secret(sekret), **extra)


@pytest.mark.parametrize("metoda", ["get", "head"])
def test_get_i_head_nie_zmieniaja_stanu(klient, uzytkownik, metoda):
    wiadomosc = _wiadomosc(uzytkownik)
    for url in (
        reverse("messages_extends:message_mark_read", args=(wiadomosc.pk,)),
        reverse("messages_extends:message_mark_all_read"),
    ):
        assert getattr(klient, metoda)(url).status_code == 405
    wiadomosc.refresh_from_db()
    assert not wiadomosc.read


def test_post_bez_tokenu_odrzucony(klient, uzytkownik):
    wiadomosc = _wiadomosc(uzytkownik)
    url = reverse("messages_extends:message_mark_read", args=(wiadomosc.pk,))
    assert klient.post(url).status_code == 403
    wiadomosc.refresh_from_db()
    assert not wiadomosc.read


def test_post_z_tokenem_oznacza_przeczytane(klient, uzytkownik):
    wiadomosc = _wiadomosc(uzytkownik)
    url = reverse("messages_extends:message_mark_read", args=(wiadomosc.pk,))
    res = _post_z_tokenem(klient, url, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    assert res.status_code == 200
    wiadomosc.refresh_from_db()
    assert wiadomosc.read


def test_post_wszystkie_z_tokenem(klient, uzytkownik):
    _wiadomosc(uzytkownik)
    _wiadomosc(uzytkownik)
    res = _post_z_tokenem(
        klient,
        reverse("messages_extends:message_mark_all_read"),
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert res.status_code == 200
    assert not Message.objects.filter(user=uzytkownik, read=False).exists()


def test_cudza_wiadomosc_404(klient):
    cudza = _wiadomosc(baker.make(BppUser, username="ktos-inny"))
    url = reverse("messages_extends:message_mark_read", args=(cudza.pk,))
    assert _post_z_tokenem(klient, url).status_code == 404
    cudza.refresh_from_db()
    assert not cudza.read


@pytest.mark.parametrize(
    ("referer", "oczekiwany"),
    [
        ("http://testserver/bpp/autorzy/", "http://testserver/bpp/autorzy/"),
        ("https://zly.example.com/", "/"),
        ("", "/"),
    ],
)
def test_powrot_tylko_na_wlasny_host(klient, uzytkownik, referer, oczekiwany):
    wiadomosc = _wiadomosc(uzytkownik)
    url = reverse("messages_extends:message_mark_read", args=(wiadomosc.pk,))
    res = _post_z_tokenem(klient, url, HTTP_REFERER=referer)
    assert res.status_code == 302
    assert res["Location"] == oczekiwany


def test_anonim_403():
    klient = Client(enforce_csrf_checks=True)
    sekret = _get_new_csrf_string()
    klient.cookies["csrftoken"] = sekret
    res = klient.post(
        reverse("messages_extends:message_mark_all_read"),
        HTTP_X_CSRFTOKEN=_mask_cipher_secret(sekret),
    )
    assert res.status_code == 403


def test_strona_przekazuje_token_dla_zalogowanego(client, uzytkownik):
    client.force_login(uzytkownik)
    res = client.get("/")
    assert b'id="bpp-komunikaty-csrf"' in res.content
    client.logout()
    assert b'id="bpp-komunikaty-csrf"' not in client.get("/").content
