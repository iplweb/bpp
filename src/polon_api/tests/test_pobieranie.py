import uuid

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from polon2_client import PolonReloginRequired

from polon_api.models import (
    NiegotowePolaczenie,
    PolonPobranie,
    PolonRekord,
    RodzajDanych,
)
from polon_api.pobieranie import pobierz, pobierz_wszystko

from .atrapy import FakeResponse, FakeSession, odpowiedz_tokena, tok

PESEL = "4405140" + "1359"
INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


def _pracownicy(*osoby):
    return FakeResponse(
        200,
        {
            "content": [
                {
                    "employeeId": ident,
                    "name": imie,
                    "surname": "Testowy",
                    "pesel": PESEL,
                    "number": PESEL,
                    "documentType": "PESEL",
                }
                for ident, imie in osoby
            ],
            "page": {"size": 100, "number": 0, "totalPages": 1},
        },
    )


@pytest.mark.django_db
def test_pobierz_pracownikow_idempotentnie_bez_pesel(polaczenie):
    s1 = FakeSession(odpowiedz_tokena("1"), _pracownicy(("e1", "Jan"), ("e2", "Anna")))
    p1 = pobierz(
        polaczenie,
        RodzajDanych.PRACOWNIK,
        klient=polaczenie.klient(session=s1),
        szczegoly=False,
    )

    assert p1.status == PolonPobranie.Status.ZAKONCZONE
    assert (p1.liczba_rekordow, p1.liczba_nowych) == (2, 2)
    e1 = PolonRekord.objects.get(identyfikator="e1")
    pierwsze = e1.pierwsze_pobranie
    assert e1.dane == {
        "employeeId": "e1",
        "name": "Jan",
        "surname": "Testowy",
        "documentType": "PESEL",
    }
    assert s1.zapytania_api[0]["headers"]["institution"] == str(INSTYTUCJA)

    # Drugie pobranie: e1 zmienione, e3 nowe — bez duplikatów.
    polaczenie.refresh_from_db()
    s2 = FakeSession(
        odpowiedz_tokena("2"), _pracownicy(("e1", "Janusz"), ("e3", "Ewa"))
    )
    p2 = pobierz(
        polaczenie,
        RodzajDanych.PRACOWNIK,
        klient=polaczenie.klient(session=s2),
        szczegoly=False,
    )

    assert (p2.liczba_rekordow, p2.liczba_nowych) == (2, 1)
    assert PolonRekord.objects.count() == 3
    e1.refresh_from_db()
    assert e1.dane["name"] == "Janusz"
    assert e1.pierwsze_pobranie == pierwsze
    assert e1.ostatnie_pobranie > pierwsze
    assert e1.pobranie == p2

    # PESEL nie trafił do bazy w żadnej postaci.
    with connection.cursor() as c:
        c.execute("SELECT dane::text FROM polon_api_polonrekord")
        assert all(PESEL not in w[0] for w in c.fetchall())


@pytest.mark.django_db
def test_nowy_refresh_token_zapisany_zaszyfrowany(polaczenie, settings):
    from cryptography.fernet import Fernet

    settings.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode()
    s = FakeSession(odpowiedz_tokena("9"), _pracownicy())
    pobierz(
        polaczenie,
        RodzajDanych.PRACOWNIK,
        klient=polaczenie.klient(session=s),
        szczegoly=False,
    )

    polaczenie.refresh_from_db()
    assert polaczenie.refresh_token == tok("refresh-9")
    assert polaczenie.refresh_wygasa is not None
    with connection.cursor() as c:
        c.execute(
            "SELECT refresh_token FROM polon_api_polontoken WHERE id=%s",
            [polaczenie.pk],
        )
        (surowy,) = c.fetchone()
    assert tok("refresh-9") not in surowy


@pytest.mark.django_db
def test_wygasly_token_oznacza_polaczenie(polaczenie):
    s = FakeSession(FakeResponse(400, {"error": "invalid_grant"}))
    with pytest.raises(PolonReloginRequired):
        pobierz_wszystko(polaczenie, klient=polaczenie.klient(session=s))

    polaczenie.refresh_from_db()
    assert polaczenie.wymaga_ponownego_logowania
    assert "zaloguj się ponownie" in polaczenie.status()
    assert polaczenie.ostatni_blad.startswith("Token POL-on wygasł")
    assert not polaczenie.gotowe
    pobranie = PolonPobranie.objects.get()
    assert pobranie.status == PolonPobranie.Status.BLAD


@pytest.mark.django_db
def test_blad_jednego_rodzaju_nie_przerywa_pozostalych(polaczenie):
    s = FakeSession(
        odpowiedz_tokena(),
        _pracownicy(("e1", "Jan")),
        FakeResponse(403, {"error": "forbidden"}),
    )
    wyniki = dict(
        pobierz_wszystko(
            polaczenie,
            rodzaje=[RodzajDanych.PRACOWNIK, RodzajDanych.PATENT],
            klient=polaczenie.klient(session=s),
            szczegoly=False,
        )
    )
    assert wyniki[RodzajDanych.PRACOWNIK].liczba_rekordow == 1
    assert isinstance(wyniki[RodzajDanych.PATENT], Exception)
    assert PolonPobranie.objects.get(rodzaj="patent").status == "blad"


@pytest.mark.django_db
def test_rekord_bez_identyfikatora_pominiety(polaczenie):
    s = FakeSession(
        odpowiedz_tokena(),
        FakeResponse(
            200,
            {
                "_embedded": {"patentListItems": [{"id": "p1"}, {"tytul": "x"}]},
                "page": {"totalPages": 1},
            },
        ),
    )
    p = pobierz(polaczenie, RodzajDanych.PATENT, klient=polaczenie.klient(session=s))
    assert (p.liczba_rekordow, p.pominieto) == (1, 1)
    assert s.zapytania_api[0]["url"].endswith("/patents-api/patents")


@pytest.mark.django_db
def test_polecenie_uzytkownik_bez_polaczenia(admin_user):
    with pytest.raises(CommandError, match="nie jest połączony"):
        call_command("polon_pobierz", "--uzytkownik", admin_user.username)


@pytest.mark.django_db
def test_polecenie_niegotowe_polaczenie(polaczenie):
    polaczenie.wymaga_ponownego_logowania = True
    polaczenie.save()
    with pytest.raises(CommandError, match="zaloguj się ponownie"):
        call_command("polon_pobierz", "--uzytkownik", polaczenie.uzytkownik.username)


@pytest.mark.django_db
def test_pobranie_tokenem_uzytkownika(polaczenie, admin_user):
    s = FakeSession(odpowiedz_tokena(), _pracownicy(("e1", "Jan")))
    p = pobierz(
        polaczenie,
        RodzajDanych.PRACOWNIK,
        klient=polaczenie.klient(session=s),
        szczegoly=False,
    )
    assert p.uzytkownik == admin_user
    assert p.uczelnia == polaczenie.uczelnia
    assert PolonRekord.objects.get().uczelnia == polaczenie.uczelnia


@pytest.mark.django_db
def test_niezgodna_instytucja_blokuje_pobieranie(polaczenie, polon_instytucja):
    polon_instytucja.instytucja_uuid = uuid.UUID("00000000-0000-4000-0000-000000000099")
    polon_instytucja.save()
    s = FakeSession()
    with pytest.raises(NiegotowePolaczenie, match="pobieranie zablokowane"):
        pobierz_wszystko(polaczenie, klient=polaczenie.klient(session=s))
    with pytest.raises(NiegotowePolaczenie):
        pobierz(polaczenie, RodzajDanych.PRACOWNIK, klient=polaczenie.klient(session=s))
    assert s.wywolania == []
    assert not PolonPobranie.objects.exists()
    assert not polaczenie.gotowe
