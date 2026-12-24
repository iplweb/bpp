"""Rotacja refresh tokena MCL: odświeżanie serializowane blokadą wiersza
tokena użytkownika, ponowny odczyt tokena z bazy, natychmiastowy zapis;
jedno pobieranie naraz dla uczelni (także dla dwóch różnych użytkowników)."""

import threading
import time
from datetime import timedelta
from urllib.parse import parse_qs

import pytest
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from polon2_client import PolonReloginRequired

from polon_api.models import PolonInstytucja, PolonToken, RodzajDanych
from polon_api.pobieranie import PobieranieJuzTrwa, pobierz_wszystko

from .atrapy import FakeResponse, FakeSession, odpowiedz_tokena, tok
from .conftest import INSTYTUCJA, NAZWA_UCZELNI


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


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
    PolonToken.objects.filter(pk=polaczenie.pk).update(refresh_token=tok("refresh-1"))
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
                wynik.append(PolonToken.objects.get(pk=polaczenie.pk).refresh_token)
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
        PolonToken.objects.select_for_update().get(pk=polaczenie.pk)
        b = threading.Thread(target=watek_b)
        b.start()
        time.sleep(0.5)
        assert s.zapytania_tokena == [], "B nie może odświeżać, gdy A trzyma blokadę"
        PolonToken.objects.filter(pk=polaczenie.pk).update(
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
    PolonToken.objects.filter(pk=polaczenie.pk).update(wymaga_ponownego_logowania=True)
    s = FakeSession()
    with pytest.raises(PolonReloginRequired):
        polaczenie.klient(session=s).refresh()
    assert s.wywolania == []


@pytest.mark.django_db
def test_jedno_pobieranie_naraz_dla_uczelni(polaczenie, polon_instytucja):
    assert polon_instytucja.zajmij_pobieranie()
    drugie = PolonInstytucja.objects.get(pk=polon_instytucja.pk)
    assert not drugie.zajmij_pobieranie()
    with pytest.raises(PobieranieJuzTrwa):
        pobierz_wszystko(polaczenie, klient=polaczenie.klient(session=FakeSession()))
    polon_instytucja.zwolnij_pobieranie()
    assert drugie.zajmij_pobieranie()


@pytest.mark.django_db
def test_drugi_uzytkownik_nie_pobiera_rownolegle_tej_samej_uczelni(
    polaczenie, polon_instytucja, uczelnia
):
    inny = baker.make("bpp.BppUser")
    token_innego = PolonToken.objects.create(
        uzytkownik=inny,
        uczelnia=uczelnia,
        refresh_token=tok("refresh-inny"),
        instytucja_uuid=INSTYTUCJA,
        instytucja_nazwa=NAZWA_UCZELNI,
    )
    assert polon_instytucja.zajmij_pobieranie()  # pobiera pierwszy użytkownik
    s = FakeSession()
    with pytest.raises(PobieranieJuzTrwa):
        pobierz_wszystko(token_innego, klient=token_innego.klient(session=s))
    assert s.wywolania == []


@pytest.mark.django_db
def test_osobne_tokeny_uzytkownikow_rotuja_niezaleznie(polaczenie, uczelnia):
    inny = baker.make("bpp.BppUser")
    token_innego = PolonToken.objects.create(
        uzytkownik=inny,
        uczelnia=uczelnia,
        refresh_token=tok("refresh-inny"),
        instytucja_uuid=INSTYTUCJA,
    )
    s = FakeSession(odpowiedz_tokena("inny-2"))
    token_innego.klient(session=s).refresh()
    (zapytanie,) = s.zapytania_tokena
    assert _wyslany_refresh_token(zapytanie) == tok("refresh-inny")
    polaczenie.refresh_from_db()
    token_innego.refresh_from_db()
    assert polaczenie.refresh_token == tok("refresh-0")
    assert token_innego.refresh_token == tok("refresh-inny-2")


@pytest.mark.django_db
def test_porzucony_znacznik_pobierania_mozna_przejac(polon_instytucja):
    PolonInstytucja.objects.filter(pk=polon_instytucja.pk).update(
        pobieranie_od=timezone.now() - timedelta(days=2)
    )
    assert polon_instytucja.zajmij_pobieranie()


@pytest.mark.django_db
def test_pobieranie_zwalnia_znacznik_takze_po_bledzie(polaczenie, polon_instytucja):
    s = FakeSession(FakeResponse(400, {"error": "invalid_grant"}))
    with pytest.raises(PolonReloginRequired):
        pobierz_wszystko(
            polaczenie,
            rodzaje=[RodzajDanych.PRACOWNIK],
            klient=polaczenie.klient(session=s),
        )
    polon_instytucja.refresh_from_db()
    assert polon_instytucja.pobieranie_od is None


@pytest.mark.django_db
def test_zadanie_pomija_gdy_pobieranie_trwa(polaczenie, polon_instytucja):
    from polon_api.tasks import pobierz_dane_polon

    polon_instytucja.zajmij_pobieranie()
    wynik = pobierz_dane_polon(polaczenie.uzytkownik_id)
    assert "już trwa" in wynik


@pytest.mark.django_db
def test_polecenie_gdy_pobieranie_trwa(polaczenie, polon_instytucja):
    polon_instytucja.zajmij_pobieranie()
    with pytest.raises(CommandError, match="już trwa"):
        call_command("polon_pobierz", "--uzytkownik", polaczenie.uzytkownik.username)


@pytest.mark.django_db
def test_panel_nie_zleca_drugiego_pobierania(
    admin_client, polaczenie, polon_instytucja, mocker
):
    zadanie = mocker.patch("polon_api.tasks.pobierz_dane_polon.delay")
    polon_instytucja.zajmij_pobieranie()
    res = admin_client.post(reverse("polon_api:pobierz"), follow=True)
    assert "już trwa" in res.content.decode()
    zadanie.assert_not_called()


@pytest.mark.django_db
def test_klient_ponawia_po_bledzie_polaczenia(polaczenie, mocker):
    from polon2_client import PolonClient, PolonConnectionError

    mocker.patch("polon_api.models.time.sleep")
    get = mocker.patch.object(
        PolonClient,
        "get",
        side_effect=[PolonConnectionError("Read timed out"), {"ok": 1}],
    )
    assert polaczenie.klient().get("employees-api/x") == {"ok": 1}
    assert get.call_count == 2


@pytest.mark.django_db
def test_klient_poddaje_sie_po_ponowieniach(polaczenie, mocker):
    from polon2_client import PolonClient, PolonConnectionError

    mocker.patch("polon_api.models.time.sleep")
    get = mocker.patch.object(
        PolonClient, "get", side_effect=PolonConnectionError("Read timed out")
    )
    with pytest.raises(PolonConnectionError):
        polaczenie.klient().get("employees-api/x")
    assert get.call_count == 3
