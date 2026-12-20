"""Cofnięcie przemapowania a wysyłka do PBN (FD#508): co wysłano po
przemapowaniu, po cofnięciu idzie jeszcze raz — ze źródłem po cofnięciu."""

from datetime import timedelta

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle, Zrodlo
from pbn_api.models import SentData
from pbn_export_queue.models import PBN_Export_Queue, klucz_blokady_rekordu
from przemapuj_zrodlo.models import PrzemapowaZrodla


@pytest.fixture
def praca(db, uczelnia, admin_client):
    """Praca przemapowana bez wysyłki do PBN (wysyłka na uczelni włączona)."""
    uczelnia.pbn_integracja = uczelnia.pbn_aktualizuj_na_biezaco = True
    uczelnia.save()
    zrodlo_z = baker.make(Zrodlo, nazwa="Stare", pbn_uid=None)
    zrodlo_do = baker.make(Zrodlo, nazwa="Nowe", pbn_uid=None)
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodlo_z)
    admin_client.post(
        reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo_z.slug]),
        {"zrodlo_docelowe": zrodlo_do.pk, "potwierdzenie": "on"},
    )
    praca.refresh_from_db()
    assert praca.zrodlo == zrodlo_do
    return praca


def _wpis(praca, admin_user, uczelnia, **kw):
    return PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=uczelnia, **kw
    )


def _cofnij(admin_client):
    przemapowanie = PrzemapowaZrodla.objects.get()
    return admin_client.post(
        reverse("przemapuj_zrodlo:cofnij", args=[przemapowanie.pk])
    )


def _oczekujace(praca):
    return PBN_Export_Queue.objects.filter_rekord_do_wysylki(praca)


def _zrodlo(praca):
    return Wydawnictwo_Ciagle.objects.get(pk=praca.pk).zrodlo.nazwa


def test_wyslana_po_przemapowaniu_idzie_ponownie(
    praca, admin_client, admin_user, uczelnia
):
    teraz = timezone.now()
    _wpis(
        praca,
        admin_user,
        uczelnia,
        wysylke_podjeto=teraz,
        wysylke_zakonczono=teraz,
        zakonczono_pomyslnie=True,
    )

    _cofnij(admin_client)

    nowy = _oczekujace(praca).get()
    assert nowy.uczelnia == uczelnia
    assert nowy.operacja == PBN_Export_Queue.Operacja.WYSYLKA
    # Wysyłka czyta rekord dopiero teraz — ma już przywrócone źródło.
    assert nowy.rekord_do_wysylki.zrodlo.nazwa == "Stare"


def test_wyslana_z_pominieciem_kolejki_idzie_ponownie(praca, admin_client, uczelnia):
    baker.make(SentData, object=praca, uczelnia=uczelnia, data_sent={})

    _cofnij(admin_client)

    assert _oczekujace(praca).count() == 1


def test_niewysylana_po_przemapowaniu_nie_idzie(praca, admin_client):
    _cofnij(admin_client)

    assert _zrodlo(praca) == "Stare"
    assert not _oczekujace(praca).exists()


def test_wyslana_tylko_przed_przemapowaniem_nie_idzie(
    praca, admin_client, admin_user, uczelnia
):
    przed = timezone.now() - timedelta(days=1)
    _wpis(
        praca,
        admin_user,
        uczelnia,
        wysylke_podjeto=przed,
        wysylke_zakonczono=przed,
        zakonczono_pomyslnie=True,
    )

    _cofnij(admin_client)

    assert not _oczekujace(praca).exists()


def test_oczekujacy_wpis_nie_jest_dublowany(praca, admin_client, admin_user, uczelnia):
    wpis = _wpis(praca, admin_user, uczelnia)

    _cofnij(admin_client)

    jedyny = _oczekujace(praca).get()
    assert jedyny == wpis
    assert jedyny.rekord_do_wysylki.zrodlo.nazwa == "Stare"


@pytest.mark.django_db(transaction=True)
def test_w_trakcie_wysylki_nie_cofa(praca, admin_client, admin_user, uczelnia):
    """Trwająca wysyłka mogła odczytać stare źródło — kolejność byłaby zła."""
    from django.db import connections

    wpis = _wpis(praca, admin_user, uczelnia, wysylke_podjeto=timezone.now())
    klucz = klucz_blokady_rekordu(wpis.content_type_id, praca.pk)
    worker = connections["default"].copy()
    try:
        with worker.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", [klucz])
        resp = _cofnij(admin_client)
    finally:
        worker.close()

    assert _zrodlo(praca) == "Nowe"
    assert not PrzemapowaZrodla.objects.get().jest_cofniete
    assert any("właśnie" in str(m) for m in get_messages(resp.wsgi_request))

    _cofnij(admin_client)  # wysyłka się skończyła
    assert _zrodlo(praca) == "Stare"


def test_wylaczona_wysylka_nie_kolejkuje(praca, admin_client, uczelnia):
    baker.make(SentData, object=praca, uczelnia=uczelnia, data_sent={})
    uczelnia.pbn_integracja = uczelnia.pbn_aktualizuj_na_biezaco = False
    uczelnia.save()

    _cofnij(admin_client)

    assert _zrodlo(praca) == "Stare"
    assert not _oczekujace(praca).exists()
