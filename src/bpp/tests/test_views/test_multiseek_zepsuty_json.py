"""Uszkodzony formularz wyszukiwarki (zły JSON w POST albo w sesji) nie
kończy się błędem 500: formularz jest czyszczony, użytkownik dostaje
komunikat i wraca na stronę wyszukiwarki."""

import json

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from multiseek.logic import MultiseekRegistry
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.views.mymultiseek import KOMUNIKAT_FORMULARZ_USZKODZONY, formularz_czytelny

pytestmark = pytest.mark.django_db

GLEBOKI = '{"form_data": ' + "[null, " * 100 + "]" * 100 + "}"

ZEPSUTE = [
    "{nie-json",
    "[1, 2]",
    "42",
    # Poprawny składniowo JSON o strukturze, której parser multiseek nie
    # obsługuje — wcześniej TypeError/KeyError poza obsługą, trwałe 500.
    '{"form_data": 5}',
    '{"form_data": [null, 5]}',
    '{"form_data": [5]}',
    '{"form_data": [null, {"field": "Tytuł oryginalny"}]}',
    '{"form_data": [null, {"field": 1, "operator": "x", "value": ""}]}',
    '{"ordering": 5}',
    GLEBOKI,
    "[" * 100000 + "]" * 100000,
]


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


@pytest.mark.parametrize("dane", ZEPSUTE)
@pytest.mark.parametrize("nazwa_url", ["multiseek:index", "multiseek:results"])
def test_zepsuty_json_w_sesji_czyszczony(client, uczelnia, nazwa_url, dane):
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = dane
    sesja.save()

    res = client.get(reverse(nazwa_url))

    assert res.status_code == 302
    assert res.url == reverse("multiseek:index")
    assert MULTISEEK_SESSION_KEY not in client.session
    assert client.get(res.url).status_code == 200
    assert client.get(reverse("multiseek:results")).status_code == 200


def test_zmiana_rodzaju_raportu_przy_zepsutym_formularzu(client, uczelnia):
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = '{"form_data": 5}'
    sesja.save()

    res = client.post(reverse("multiseek-rodzaj-raportu"), {"raport": "table"})

    assert res.status_code == 302
    res = client.get(res["Location"])
    assert res.status_code == 302
    assert res.url == reverse("multiseek:index")
    assert MULTISEEK_SESSION_KEY not in client.session


@pytest.mark.parametrize(
    "wyjatek", [TypeError, AttributeError, IndexError, KeyError, RecursionError]
)
def test_blad_odtwarzania_formularza_czysci_formularz(
    client, uczelnia, monkeypatch, wyjatek
):
    """Struktura, której nie wyłapie walidacja, a parser na niej padnie —
    też reset z komunikatem zamiast trwałego 500."""

    def wywroc(*args, **kwargs):
        raise wyjatek("test")

    monkeypatch.setattr(MultiseekRegistry, "recreate_form_steps", wywroc)
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = json.dumps({"form_data": [None]})
    sesja.save()

    res = client.get(reverse("multiseek:index"))

    assert res.status_code == 302
    assert MULTISEEK_SESSION_KEY not in client.session


def test_poprawny_formularz_przechodzi_walidacje():
    dane = {
        "form_data": [
            None,
            {"field": "Tytuł oryginalny", "operator": "zawiera", "value": "x"},
            [
                "and",
                {"field": "Rok", "operator": "równy", "value": "2020"},
                {
                    "field": "Rok",
                    "operator": "równy",
                    "value": "2021",
                    "prev_op": "or",
                },
            ],
        ],
        "ordering": {"sort_0": "1"},
        "report_type": "0",
    }
    assert formularz_czytelny(json.dumps(dane))
