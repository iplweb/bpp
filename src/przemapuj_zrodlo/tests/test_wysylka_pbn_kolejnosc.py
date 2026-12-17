"""Kolejność: przemapowanie/cofnięcie a wysyłka do PBN (po recenzji FD#508)."""

import threading

import pytest
from django.contrib.auth.models import Group
from django.contrib.messages import get_messages
from django.db import connection, connections
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Rodzaj_Zrodla, Uczelnia, Wydawnictwo_Ciagle, Zrodlo
from pbn_api.models import SentData
from pbn_export_queue import models as kolejka
from pbn_export_queue.models import PBN_Export_Queue, klucz_blokady_rekordu
from przemapuj_zrodlo.models import PrzemapowaZrodla
from przemapuj_zrodlo.pbn import wstrzymaj_wysylke


@pytest.fixture
def wysylka(uczelnia):
    uczelnia.pbn_integracja = uczelnia.pbn_aktualizuj_na_biezaco = True
    uczelnia.save()
    return uczelnia


@pytest.fixture
def druga(wysylka):
    return baker.make(
        Uczelnia,
        nazwa="Druga",
        skrot="U2",
        pbn_integracja=True,
        pbn_aktualizuj_na_biezaco=True,
    )


@pytest.fixture
def zrodla(db):
    return (
        baker.make(Zrodlo, nazwa="Stare", pbn_uid=None),
        baker.make(Zrodlo, nazwa="Nowe", pbn_uid=None),
    )


def _przemapuj(klient, zrodla, **dane):
    return klient.post(
        reverse("przemapuj_zrodlo:przemapuj", args=[zrodla[0].slug]),
        {"zrodlo_docelowe": zrodla[1].pk, "potwierdzenie": "on", **dane},
    )


def _cofnij(klient):
    pk = PrzemapowaZrodla.objects.get().pk
    return klient.post(reverse("przemapuj_zrodlo:cofnij", args=[pk]))


def _komunikaty(resp):
    return " | ".join(str(m) for m in get_messages(resp.wsgi_request))


def _nazwa_zrodla(praca):
    return Wydawnictwo_Ciagle.objects.get(pk=praca.pk).zrodlo.nazwa


@pytest.mark.django_db(transaction=True)
def test_wpis_dodany_tuz_przed_blokada_jest_widziany(
    admin_client, admin_user, wysylka, zrodla, monkeypatch
):
    """Inny redaktor kolejkuje drugą pracę, a worker zaczyna ją wysyłać, gdy
    cofnięcie blokuje pierwszą — cofnięcie ma odmówić."""
    prace = [baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0]) for _ in range(2)]
    _przemapuj(admin_client, zrodla)
    ct = kolejka.ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    worker = connections["default"].copy()
    oryginal = kolejka.PBN_Export_QueueManager.zablokuj_rekord
    zrobione = []

    def inny_redaktor():
        PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(
            admin_user, prace[1], uczelnia=wysylka
        )
        connections.close_all()

    def zablokuj(self, rekord):
        if rekord.pk == prace[0].pk and not zrobione:
            zrobione.append(True)
            watek = threading.Thread(target=inny_redaktor)
            watek.start()
            watek.join()
            with worker.cursor() as cur:
                cur.execute(
                    "SELECT pg_advisory_lock(%s)",
                    [klucz_blokady_rekordu(ct.pk, prace[1].pk)],
                )
        return oryginal(self, rekord)

    monkeypatch.setattr(kolejka.PBN_Export_QueueManager, "zablokuj_rekord", zablokuj)
    try:
        resp = _cofnij(admin_client)
    finally:
        worker.close()

    assert zrobione
    assert "właśnie" in _komunikaty(resp)
    assert not PrzemapowaZrodla.objects.get().jest_cofniete
    assert _nazwa_zrodla(prace[1]) == "Nowe"


@pytest.mark.django_db(transaction=True)
def test_blokada_wysylki_znika_z_transakcja(admin_client, admin_user, wysylka, zrodla):
    """Blokada sesyjna przeżyłaby transakcję i wpis nigdy by nie poszedł."""
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    wpis = PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=wysylka
    )
    _cofnij(admin_client)

    klucz = klucz_blokady_rekordu(wpis.content_type_id, praca.pk)
    worker = connections["default"].copy()
    try:
        with worker.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", [klucz])
            assert cur.fetchone()[0] is True
    finally:
        worker.close()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("wyslij", [True, False])
def test_przemapowanie_w_trakcie_wysylki(
    admin_client, admin_user, wysylka, zrodla, wyslij
):
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    wpis = PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca,
        zamowil=admin_user,
        uczelnia=wysylka,
        wysylke_podjeto=timezone.now(),
    )
    worker = connections["default"].copy()
    try:
        with worker.cursor() as cur:
            cur.execute(
                "SELECT pg_advisory_lock(%s)",
                [klucz_blokady_rekordu(wpis.content_type_id, praca.pk)],
            )
        resp = _przemapuj(
            admin_client, zrodla, **({"wyslac_do_pbn": "on"} if wyslij else {})
        )
    finally:
        worker.close()

    # Bez wysyłki redaktor świadomie nie aktualizuje PBN — nie ma co pilnować.
    assert _nazwa_zrodla(praca) == ("Stare" if wyslij else "Nowe")
    assert PrzemapowaZrodla.objects.exists() is not wyslij
    if wyslij:
        assert "Nie przemapowano" in _komunikaty(resp)


@pytest.mark.django_db(transaction=True)
def test_przemapowanie_skasowanego_w_trakcie_wysylki(admin_client, admin_user, wysylka):
    skasowany = baker.make(
        "pbn_api.Journal",
        status="DELETED",
        title="Gazeta",
        issn="1111-2222",
        eissn="",
        websiteLink="",
    )
    stare = baker.make(
        Zrodlo, nazwa="Gazeta", pbn_uid=skasowany, issn="1111-2222", e_issn=""
    )
    # Migracje danych sieją „periodyk”; po transakcyjnym flushu może go nie być.
    Rodzaj_Zrodla.objects.get_or_create(nazwa="periodyk")
    cel = baker.make(
        "pbn_api.Journal",
        status="ACTIVE",
        title="Gazeta",
        issn="1111-2222",
        eissn="",
        mniswId=7,
        websiteLink="",
    )
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=stare)
    wpis = PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=wysylka
    )
    worker = connections["default"].copy()
    try:
        with worker.cursor() as cur:
            cur.execute(
                "SELECT pg_advisory_lock(%s)",
                [klucz_blokady_rekordu(wpis.content_type_id, praca.pk)],
            )
        resp = admin_client.post(
            reverse("przemapuj_zrodla_pbn:przemapuj_zrodlo", args=[stare.pk]),
            {"typ_wyboru": "journal", "journal_docelowy": cel.pk, "confirm": "1"},
        )
    finally:
        worker.close()

    assert "Nie przemapowano" in _komunikaty(resp)
    assert _nazwa_zrodla(praca) == "Gazeta"
    # Transakcja wycofana w całości — nie zostało puste źródło.
    assert not Zrodlo.objects.filter(pbn_uid=cel).exists()


@pytest.mark.django_db
def test_bez_uczelni_z_wysylka_nie_zajmuje_blokad(uczelnia, django_assert_num_queries):
    praca = baker.make(Wydawnictwo_Ciagle)
    with django_assert_num_queries(1):
        wstrzymaj_wysylke([praca])


@pytest.mark.django_db
def test_dwie_uczelnie_dwa_wpisy(admin_client, wysylka, druga, zrodla):
    """Praca wysłana przez dwie uczelnie wraca do PBN z obu — każda na
    swój profil instytucji."""
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    for uczelnia in (wysylka, druga):
        baker.make(SentData, object=praca, uczelnia=uczelnia, data_sent={})

    resp = _cofnij(admin_client)

    wpisy = PBN_Export_Queue.objects.filter(wysylke_zakonczono=None)
    assert {w.uczelnia for w in wpisy} == {wysylka, druga}
    assert "dodano 2," in _komunikaty(resp)
    assert "nie masz dostępu" not in _komunikaty(resp)


@pytest.mark.django_db
def test_uczelnia_bez_dostepu_tylko_ostrzezenie(
    client, admin_client, wysylka, druga, zrodla
):
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    for uczelnia in (wysylka, druga):
        baker.make(SentData, object=praca, uczelnia=uczelnia, data_sent={})
    redaktor = baker.make("bpp.BppUser", is_staff=True)
    redaktor.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    redaktor.accessible_uczelnie.add(wysylka)
    client.force_login(redaktor)

    resp = _cofnij(client)

    assert [w.uczelnia for w in PBN_Export_Queue.objects.all()] == [wysylka]
    assert f"{druga.skrot}: 1" in _komunikaty(resp)


@pytest.mark.django_db
def test_wylaczona_uczelnia_nie_zaslania_wlaczonej(
    admin_client, wysylka, druga, zrodla
):
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    for uczelnia in (druga, wysylka):
        baker.make(SentData, object=praca, uczelnia=uczelnia, data_sent={})
    wysylka.pbn_integracja = wysylka.pbn_aktualizuj_na_biezaco = False
    wysylka.save()

    resp = _cofnij(admin_client)

    assert PBN_Export_Queue.objects.get().uczelnia == druga
    assert "innych uczelni" not in _komunikaty(resp)


@pytest.mark.django_db
def test_idzie_do_uczelni_ktora_wysylala(
    admin_client, admin_user, wysylka, druga, zrodla
):
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    teraz = timezone.now()
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca,
        zamowil=admin_user,
        uczelnia=druga,
        wysylke_podjeto=teraz,
        wysylke_zakonczono=teraz,
    )

    _cofnij(admin_client)

    nowy = PBN_Export_Queue.objects.get(wysylke_zakonczono=None)
    assert nowy.uczelnia == druga


@pytest.mark.django_db
def test_czekajacy_wpis_innej_uczelni_nie_zalatwia_sprawy(
    admin_client, admin_user, wysylka, druga, zrodla
):
    """Wpis uczelni B w kolejce nie zastępuje wysyłki uczelni A."""
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    baker.make(SentData, object=praca, uczelnia=wysylka, data_sent={})
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=druga
    )

    komunikaty = _komunikaty(_cofnij(admin_client))

    assert "dodano 1," in komunikaty
    assert PBN_Export_Queue.objects.filter(
        uczelnia=wysylka, wysylke_zakonczono=None
    ).exists()


@pytest.mark.django_db
def test_samo_wycofanie_w_kolejce_to_nie_wysylka(
    admin_client, admin_user, wysylka, zrodla
):
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    teraz = timezone.now()
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca,
        zamowil=admin_user,
        uczelnia=wysylka,
        operacja=PBN_Export_Queue.Operacja.WYCOFANIE,
        wysylke_podjeto=teraz,
        wysylke_zakonczono=teraz,
    )

    _cofnij(admin_client)

    assert not PBN_Export_Queue.objects.filter(wysylke_zakonczono=None).exists()


@pytest.mark.django_db
def test_wstrzymane_automaty_nie_kolejkuja(admin_client, wysylka, zrodla, settings):
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    baker.make(SentData, object=praca, uczelnia=wysylka, data_sent={})
    settings.PBN_WSTRZYMAJ_AUTOMATY = True

    resp = _cofnij(admin_client)

    assert _nazwa_zrodla(praca) == "Stare"
    assert not PBN_Export_Queue.objects.exists()
    assert "wstrzymana" in _komunikaty(resp)


@pytest.mark.django_db
def test_powtorne_cofniecie_nie_nadpisuje_autora(
    admin_client, client, django_user_model, zrodla
):
    baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    _cofnij(admin_client)
    przed = PrzemapowaZrodla.objects.get()
    drugi = baker.make(django_user_model, is_superuser=True, is_staff=True)
    client.force_login(drugi)

    resp = _cofnij(client)

    po = PrzemapowaZrodla.objects.get()
    assert "wcześniej cofnięte" in _komunikaty(resp)
    assert (po.cofnieto, po.cofnieto_przez) == (przed.cofnieto, przed.cofnieto_przez)


@pytest.mark.django_db
def test_cofniecie_blokuje_wiersz_logu(
    admin_client, zrodla, django_assert_max_num_queries
):
    baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    with django_assert_max_num_queries(500) as zapytania:
        _cofnij(admin_client)
    assert connection.vendor == "postgresql"
    assert any(
        "przemapuj_zrodlo_przemapowazrodla" in z["sql"] and "FOR UPDATE" in z["sql"]
        for z in zapytania.captured_queries
    )


@pytest.mark.django_db
def test_wysylka_bez_uczelni_przy_kilku_uczelniach_nie_jest_zgadywana(
    admin_client, admin_user, wysylka, druga, zrodla
):
    """Wpis sprzed wielu uczelni (bez uczelni) nie mówi, na czyj profil
    poszła praca — nie przypisujemy go uczelni z domeny."""
    praca = baker.make(Wydawnictwo_Ciagle, zrodlo=zrodla[0])
    _przemapuj(admin_client, zrodla)
    teraz = timezone.now()
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca,
        zamowil=admin_user,
        wysylke_podjeto=teraz,
        wysylke_zakonczono=teraz,
    )
    baker.make(SentData, object=praca, uczelnia=druga, data_sent={})

    _cofnij(admin_client)

    aktywne = PBN_Export_Queue.objects.filter(wysylke_zakonczono=None)
    assert [w.uczelnia for w in aktywne] == [druga]
