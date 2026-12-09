"""Uszkodzony formularz wyszukiwarki (zły JSON w POST albo w sesji) nie
kończy się błędem 500: formularz jest czyszczony, użytkownik dostaje
komunikat i wraca na stronę wyszukiwarki."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.views.mymultiseek import KOMUNIKAT_FORMULARZ_USZKODZONY

pytestmark = pytest.mark.django_db

ZEPSUTE = ["{nie-json", "[1, 2]", "42"]


@pytest.mark.parametrize("dane", ZEPSUTE)
def test_post_zepsutego_json_resetuje_formularz(client, uczelnia, dane):
    res = client.post(reverse("multiseek:results"), {"json": dane})

    assert res.status_code == 302
    assert res.url == reverse("multiseek:index")
    assert MULTISEEK_SESSION_KEY not in client.session
    komunikaty = [str(m) for m in get_messages(res.wsgi_request)]
    assert komunikaty == [KOMUNIKAT_FORMULARZ_USZKODZONY]

    # Wyszukiwarka działa dalej (nie ma trwałego 500).
    assert client.get(reverse("multiseek:index")).status_code == 200
    assert client.get(reverse("multiseek:results")).status_code == 200


@pytest.mark.parametrize("nazwa_url", ["multiseek:index", "multiseek:results"])
def test_zepsuty_json_w_sesji_czyszczony(client, uczelnia, nazwa_url):
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = "{nie-json"
    sesja.save()

    res = client.get(reverse(nazwa_url))

    assert res.status_code == 302
    assert res.url == reverse("multiseek:index")
    assert MULTISEEK_SESSION_KEY not in client.session
    assert client.get(res.url).status_code == 200
