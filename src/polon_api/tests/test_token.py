"""Rotacja refresh tokena MCL: odświeżanie serializowane blokadą wiersza,
ponowny odczyt tokena z bazy, natychmiastowy zapis; jedno pobieranie naraz."""

import threading
import time
import uuid
from datetime import timedelta
from urllib.parse import parse_qs

import pytest
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.utils import timezone
from polon2_client import PolonReloginRequired

from polon_api.models import PolonPolaczenie, RodzajDanych
from polon_api.pobieranie import PobieranieJuzTrwa, pobierz_wszystko

from .atrapy import FakeResponse, FakeSession, odpowiedz_tokena, tok

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")


@pytest.fixture
def polaczenie(uczelnia):
    return PolonPolaczenie.objects.create(
        uczelnia=uczelnia,
        refresh_token=tok("refresh-0"),
        instytucja_uuid=INSTYTUCJA,
        instytucja_nazwa="Instytucja testowa",
    )


def _wyslany_refresh_token(wywolanie):
    dane = wywolanie["data"]
    if isinstance(dane, str):
        dane = {k: v[0] for k, v in parse_qs(dane).items()}
    return dane["refresh_token"]


@pytest.mark.django_db
def test_odswiezenie_uzywa_tokena_z_bazy_gdy_inny_proces_go_wymienil(polaczenie):
    klient = polaczenie.klient(session=FakeSession(odpowiedz_tokena("2")))
    # Inny proces odświeżył w międzyczasie — w bazie jest już nowy token,
    # a ten klient ma w pamięci stary (unieważniony).
    PolonPolaczenie.objects.filter(pk=polaczenie.pk).update(
        refresh_token=tok("refresh-1")
    )
    klient.refresh()

    (zapytanie,) = klient.session.zapytania_tokena
    assert _wyslany_refresh_token(zapytanie) == tok("refresh-1")
    polaczenie.refresh_from_db()
    assert polaczenie.refresh_token == tok("refresh-2")
    assert klient.refresh_token == tok("refresh-2")


@pytest.mark.django_db
def test_odswiezenie_w_cudzej_transakcji_to_blad(polaczenie):
    klient = polaczenie.klient(session=FakeSession(odpowiedz_tokena("2")))
    with pytest.raises(RuntimeError), transaction.atomic():
        klient.refresh()
    assert klient.session.zapytania_tokena == []


@pytest.mark.django_db(transaction=True)
def test_nowy_token_zatwierdzony_zanim_pojdzie_kolejne_zapytanie(polaczenie):
    zapisane = []

    class Sesja(FakeSession):
        def get(self, url, **kw):
            # Stan bazy widziany z INNEGO połączenia w chwili zapytania do API.
            wynik = []

            def czytaj():
                wynik.append(
                    PolonPolaczenie.objects.get(pk=polaczenie.pk).refresh_token
                )
                connection.close()

            t = threading.Thread(target=czytaj)
            t.start()
            t.join()
            zapisane.extend(wynik)
            return super().get(url, **kw)

    s = Sesja(odpowiedz_tokena("5"), FakeResponse(200, {"content": []}))
    polaczenie.klient(session=s).get("employees-api/v2.0/employees/find")
    assert zapisane == [tok("refresh-5")]


@pytest.mark.django_db(transaction=True)
def test_rownolegle_odswiezenie_czeka_na_blokade_i_bierze_nowy_token(polaczenie):
    s = FakeSession(odpowiedz_tokena("B"))
    klient = polaczenie.klient(session=s)
    bledy = []

    def watek_b():
        try:
            klient.refresh()
        except Exception as e:  # noqa: BLE001 — przekazujemy do asercji testu
            bledy.append(e)
        finally:
            connection.close()

    with transaction.atomic():
        # Proces A trzyma blokadę wiersza i właśnie odświeża.
        PolonPolaczenie.objects.select_for_update().get(pk=polaczenie.pk)
        b = threading.Thread(target=watek_b)
        b.start()
        time.sleep(0.5)
        assert s.zapytania_tokena == [], "B nie może odświeżać, gdy A trzyma blokadę"
        PolonPolaczenie.objects.filter(pk=polaczenie.pk).update(
            refresh_token=tok("refresh-A")
        )
    b.join(10)

    assert not bledy
    (zapytanie,) = s.zapytania_tokena
    assert _wyslany_refresh_token(zapytanie) == tok("refresh-A")
    polaczenie.refresh_from_db()
    assert polaczenie.refresh_token == tok("refresh-B")


@pytest.mark.django_db(transaction=True)
def test_uniewazniony_token_oznaczenie_przetrwa(polaczenie):
    s = FakeSession(FakeResponse(400, {"error": "invalid_grant"}))
    with pytest.raises(PolonReloginRequired):
        polaczenie.klient(session=s).refresh()
    polaczenie.refresh_from_db()
    assert polaczenie.wymaga_ponownego_logowania


@pytest.mark.django_db
def test_oznaczone_polaczenie_nie_odswieza_starym_tokenem(polaczenie):
    PolonPolaczenie.objects.filter(pk=polaczenie.pk).update(
        wymaga_ponownego_logowania=True
    )
    s = FakeSession()
    with pytest.raises(PolonReloginRequired):
        polaczenie.klient(session=s).refresh()
    assert s.wywolania == []


@pytest.mark.django_db
def test_jedno_pobieranie_naraz(polaczenie):
    assert polaczenie.zajmij_pobieranie()
    drugie = PolonPolaczenie.objects.get(pk=polaczenie.pk)
    assert not drugie.zajmij_pobieranie()
    with pytest.raises(PobieranieJuzTrwa):
        pobierz_wszystko(drugie, klient=drugie.klient(session=FakeSession()))
    polaczenie.zwolnij_pobieranie()
    assert drugie.zajmij_pobieranie()


@pytest.mark.django_db
def test_porzucony_znacznik_pobierania_mozna_przejac(polaczenie):
    PolonPolaczenie.objects.filter(pk=polaczenie.pk).update(
        pobieranie_od=timezone.now() - timedelta(days=2)
    )
    assert polaczenie.zajmij_pobieranie()


@pytest.mark.django_db
def test_pobieranie_zwalnia_znacznik_takze_po_bledzie(polaczenie):
    s = FakeSession(FakeResponse(400, {"error": "invalid_grant"}))
    with pytest.raises(PolonReloginRequired):
        pobierz_wszystko(
            polaczenie,
            rodzaje=[RodzajDanych.PRACOWNIK],
            klient=polaczenie.klient(session=s),
        )
    polaczenie.refresh_from_db()
    assert polaczenie.pobieranie_od is None


@pytest.mark.django_db
def test_zadanie_pomija_gdy_pobieranie_trwa(polaczenie):
    from polon_api.tasks import pobierz_dane_polon

    polaczenie.zajmij_pobieranie()
    wynik = pobierz_dane_polon(polaczenie.pk)
    assert "już trwa" in wynik


@pytest.mark.django_db
def test_polecenie_gdy_pobieranie_trwa(polaczenie):
    polaczenie.zajmij_pobieranie()
    with pytest.raises(CommandError, match="z błędami"):
        call_command("polon_pobierz")


@pytest.mark.django_db
def test_panel_nie_zleca_drugiego_pobierania(admin_client, polaczenie, mocker):
    zadanie = mocker.patch("polon_api.tasks.pobierz_dane_polon.delay")
    polaczenie.zajmij_pobieranie()
    res = admin_client.post(
        f"/admin/polon_api/polonpolaczenie/{polaczenie.pk}/pobierz/", follow=True
    )
    assert "już trwa" in res.content.decode()
    zadanie.assert_not_called()
