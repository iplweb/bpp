"""Gniazdo ``/asgi/notifications/`` na prawdziwej aplikacji ASGI BPP.

Otwiera je każda strona, więc na zwykłej ma się łączyć bez zapytań do bazy.
Strona czekająca na operację pyta bazę nadal: wynik operacji zakończonej,
zanim przeglądarka się podłączyła, musi dojść.
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from channels.testing import WebsocketCommunicator
from channels_broadcast.core import convert_obj_to_channel_name
from channels_broadcast.models import Notification
from channels_broadcast.security import issue_subscription_token
from django.conf import settings as ustawienia
from django.contrib.auth.models import Group
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.utils import CursorWrapper
from django.test import Client
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import BppUser
from import_dyscyplin.models import Import_Dyscyplin
from import_list_if.models import ImportListIf
from importer_autorow_pbn.models import MatchCacheRebuildOperation

PATH = "/asgi/notifications/"


@pytest.fixture(autouse=True)
def _bez_uslug(settings):
    settings.CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }
    # Jak na produkcji: sesja poza bazą. Podpisane ciasteczko zamiast Redisa,
    # bo testy mają DummyCache.
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"


@contextmanager
def _podgladaj_baze():
    """Zbieraj otwarcia połączeń i zapytania ze WSZYSTKICH wątków.

    ``CaptureQueriesContext`` widzi tylko połączenie własnego wątku, a consumer
    pracuje w wątku pętli ASGI — zawsze dawałby tu zero.
    """
    uzycia = []
    connect, execute = BaseDatabaseWrapper.connect, CursorWrapper.execute

    def _connect(self):
        uzycia.append("CONNECT")
        return connect(self)

    def _execute(self, sql, params=None):
        uzycia.append(sql)
        return execute(self, sql, params)

    with (
        patch.object(BaseDatabaseWrapper, "connect", _connect),
        patch.object(CursorWrapper, "execute", _execute),
    ):
        yield uzycia


def _polacz(client=None, kanaly=None, token=None):
    """Zwróć (użycia bazy przy łączeniu, pierwszy komunikat albo None)."""
    from django_bpp.asgi import application

    host = ustawienia.ALLOWED_HOSTS[0].replace("*", "localhost").lstrip(".")
    naglowki = [(b"host", host.encode()), (b"origin", f"http://{host}".encode())]
    if client is not None:
        ciasteczka = "; ".join(f"{k}={v.value}" for k, v in client.cookies.items())
        naglowki.append((b"cookie", ciasteczka.encode()))
    parametry = {}
    if kanaly:
        parametry["extraChannels"] = json.dumps(kanaly)
    if token:
        parametry["subscription_token"] = token
    adres = f"{PATH}?{urlencode(parametry)}" if parametry else PATH

    async def _run():
        gniazdo = WebsocketCommunicator(application, adres, headers=naglowki)
        with _podgladaj_baze() as uzycia:
            polaczono, _ = await gniazdo.connect(timeout=10)
            assert polaczono
            komunikat = None
            if not await gniazdo.receive_nothing(timeout=0.3):
                komunikat = await gniazdo.receive_json_from()
            # Do rozłączenia włącznie: zaległych powiadomień serwer szuka już
            # PO przyjęciu gniazda, a disconnect() czeka na koniec consumera.
            await gniazdo.disconnect()
        return uzycia, komunikat

    # Osobny wątek ze świeżą pętlą — patrz test_asgi_notifications.py.
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(_run())).result(timeout=60)


@pytest.fixture
def operacja(transactional_db):
    return baker.make(MatchCacheRebuildOperation, owner=baker.make(BppUser))


def _zaloguj(user):
    client = Client()
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    return client


@pytest.mark.django_db(transaction=True)
def test_gosc_na_zwyklej_stronie_bez_zapytan():
    assert _polacz() == ([], None)


@pytest.mark.django_db(transaction=True)
def test_zalogowany_na_zwyklej_stronie_bez_zapytan():
    assert _polacz(_zaloguj(baker.make(BppUser))) == ([], None)


def test_wynik_gotowy_przed_podlaczeniem_dochodzi(operacja):
    Notification.objects.create(channel_name=str(operacja.pk), values={"url": ".."})

    zapytania, komunikat = _polacz(_zaloguj(operacja.owner), [str(operacja.pk)])

    assert komunikat["url"] == ".."
    # Dowód, że licznik zapytań w testach wyżej naprawdę liczy.
    assert zapytania


def test_cudza_operacja_nie_dochodzi(operacja):
    Notification.objects.create(channel_name=str(operacja.pk), values={"url": ".."})

    _, komunikat = _polacz(_zaloguj(baker.make(BppUser)), [str(operacja.pk)])

    assert komunikat is None


@pytest.mark.django_db(transaction=True)
def test_import_dyscyplin_wynik_dochodzi_tylko_do_wlasciciela():
    """Zwykły redaktor (nie superużytkownik): grupa musi być sprawdzona na
    prawdziwym koncie, nie na samym identyfikatorze z sesji."""
    wlasciciel, inny = baker.make(BppUser, _quantity=2)
    grupa = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0]
    grupa.user_set.add(wlasciciel, inny)
    kanal = convert_obj_to_channel_name(baker.make(Import_Dyscyplin, owner=wlasciciel))
    Notification.objects.create(channel_name=kanal, values={"url": ".."})

    _, komunikat = _polacz(_zaloguj(inny), [kanal])
    assert komunikat is None

    _, komunikat = _polacz(_zaloguj(wlasciciel), [kanal])
    assert komunikat["url"] == ".."


@pytest.mark.django_db(transaction=True)
def test_liveops_dostaje_stan_operacji_po_podlaczeniu():
    """Paski postępu: token strony → prawdziwe konto z bazy i stan operacji."""
    operacja = baker.make(ImportListIf, owner=baker.make(BppUser))
    token = issue_subscription_token(operacja.owner, [operacja.get_channel_name()])

    zapytania, komunikat = _polacz(_zaloguj(operacja.owner), token=token)

    assert zapytania
    assert komunikat["liveop_html"]
