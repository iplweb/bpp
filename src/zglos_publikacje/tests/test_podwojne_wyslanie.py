"""Podwójne kliknięcie „Zakończ i wyślij” w kreatorze zgłoszeń."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.core import mail
from django.db import connection
from django.test import Client
from django.urls import reverse

from zglos_publikacje.models import Zgloszenie_Publikacji
from zglos_publikacje.tests.test_kreator_bez_stanu import (
    _przejdz,
    _wyslij,
    dane_krokow,  # noqa: F401
)

LOCMEM = {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}


@pytest.fixture
def cache_dziala(settings):
    """W testach domyślny cache to DummyCache; produkcja ma Redisa."""
    settings.CACHES = {**settings.CACHES, "default": LOCMEM}
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def _rownolegle(client, url, dane, mocker):
    """Dwa ostatnie kroki z tym samym ciasteczkiem; drugie zaczyna, gdy
    pierwsze jest w trakcie zapisu, i obu sesja jest sprzed wysłania."""
    from zglos_publikacje.views import Zgloszenie_PublikacjiWizard as W

    bariera = threading.Barrier(2, timeout=30)
    oryginalny = W.render_done

    def razem(self, *args, **kwargs):
        bariera.wait()
        return oryginalny(self, *args, **kwargs)

    mocker.patch.object(W, "render_done", razem)

    def zadanie(_):
        c = Client(raise_request_exception=False)
        c.cookies.update(client.cookies)
        try:
            return _wyslij(c, url, "3", dane)
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pula:
        return list(pula.map(zadanie, range(2)))


@pytest.mark.django_db(transaction=True)
def test_dwa_rownolegle_wyslania_jedno_zgloszenie(
    client,
    uczelnia,
    dane_krokow,  # noqa: F811
    cache_dziala,
    mocker,
):
    url = reverse("zglos_publikacje:nowe_zgloszenie")
    uczelnia.wymagaj_oplatach_artykul = False
    uczelnia.save()
    _przejdz(client, url, dane_krokow, "012")

    odp = _rownolegle(client, url, dane_krokow["3"], mocker)

    assert [o.status_code for o in odp] == [200, 200]
    for o in odp:
        assert "Zgłoszenie zostało przesłane pomyślnie" in o.content.decode()
    assert Zgloszenie_Publikacji.objects.count() == 1
    potwierdzenia = [m for m in mail.outbox if m.to == ["test@test.pl"]]
    assert len(potwierdzenia) == 1


@pytest.mark.django_db(transaction=True)
def test_dwa_rownolegle_wyslania_nie_zuzywaja_limitu_dwa_razy(
    client,
    uczelnia,
    dane_krokow,  # noqa: F811
    cache_dziala,
    mocker,
    settings,
):
    settings.ZGLOS_LIMIT_NA_GODZINE = 1
    url = reverse("zglos_publikacje:nowe_zgloszenie")
    uczelnia.wymagaj_oplatach_artykul = False
    uczelnia.save()
    _przejdz(client, url, dane_krokow, "012")

    odp = _rownolegle(client, url, dane_krokow["3"], mocker)

    assert [o.status_code for o in odp] == [200, 200]
    assert Zgloszenie_Publikacji.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_drugie_zgloszenie_w_tej_samej_sesji_to_nowe_zgloszenie(
    client,
    uczelnia,
    dane_krokow,  # noqa: F811
    cache_dziala,
):
    """Celowe zgłoszenie tej samej pracy jeszcze raz (nowy przebieg) działa."""
    url = reverse("zglos_publikacje:nowe_zgloszenie")
    uczelnia.wymagaj_oplatach_artykul = False
    uczelnia.save()
    for ile in (1, 2):
        _przejdz(client, url, dane_krokow, "0123")
        assert Zgloszenie_Publikacji.objects.count() == ile
