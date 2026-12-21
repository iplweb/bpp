import uuid
from unittest import mock

import pytest
from django.db import connection

from polon_api.models import PolonRekord, RodzajDanych
from polon_api.pobieranie import SZCZEGOLY_PRACOWNIKA, pobierz

from .atrapy import FakeResponse, TrasySession, odpowiedz_tokena

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")
PESEL = "4405140" + "1359"


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


def _lista(*idents):
    return FakeResponse(
        200,
        {
            "content": [
                {"employeeId": i, "name": "Jan", "surname": "Nowak"} for i in idents
            ],
            "page": {"totalPages": 1},
        },
    )


def _trasy(lista, warunki=None):
    return {
        "/employees/find": lista,
        "/details": FakeResponse(
            200,
            {
                "identificationData": {"pesel": PESEL, "documentType": "PESEL"},
                "personalData": {"name": "Jan", "surname": "Nowak"},
                "additionalData": {"orcid": "0000-0002-1825-0097"},
            },
        ),
        "/employments/forInstitution": FakeResponse(200, [{"fromDate": "2020-01-01"}]),
        "/archiveEmployments": FakeResponse(200, {"instArchiveEmployments": []}),
        "/actualConditions": warunki
        or FakeResponse(200, {"myInstEmploymentConditions": []}),
        "/archiveConditions": FakeResponse(200, {"myInstEmploymentConditions": []}),
        "/actualDisciplineStatements": FakeResponse(200, {"_links": {}}),
        "/archiveDisciplineStatements": FakeResponse(200, {"_links": {}}),
        "/actualNStatements": FakeResponse(200, {"myInstNStatement": None}),
        "/archiveNStatements": FakeResponse(200, {"myInstNStatement": None}),
        "/allDegreesAndTitles": FakeResponse(200, {}),
        "/managerialFunction/actual": FakeResponse(200, {"managerialFunctions": []}),
        "/absence": FakeResponse(
            200,
            {"myInstAbsence": {"absenceResponses": [{"year": 2023, "absence": 90}]}},
        ),
    }


@pytest.mark.django_db
def test_szczegoly_pracownika_pobrane_bez_pesel(polaczenie):
    s = TrasySession(_trasy(_lista("e1")), odpowiedz_tokena())
    p = pobierz(polaczenie, RodzajDanych.PRACOWNIK, klient=polaczenie.klient(session=s))

    assert p.liczba_szczegolow == 1
    rekord = PolonRekord.objects.get(identyfikator="e1")
    assert set(rekord.szczegoly) == set(SZCZEGOLY_PRACOWNIKA)
    assert rekord.szczegoly_pobrano is not None
    assert rekord.szczegoly["dane"]["additionalData"]["orcid"] == (
        "0000-0002-1825-0097"
    )
    with connection.cursor() as c:
        c.execute("SELECT szczegoly::text FROM polon_api_polonrekord")
        assert all(PESEL not in w[0] for w in c.fetchall())
    # Zapytania o szczegóły z nagłówkiem instytucji, z identyfikatorem w ścieżce.
    adresy = [w["url"] for w in s.zapytania_api]
    assert any(a.endswith("/v1.0/employee/e1/actualConditions") for a in adresy)
    assert any(a.endswith("/v1.1/employee/e1/actualNStatements") for a in adresy)


@pytest.mark.django_db
def test_brak_uprawnien_do_szczegolow_pomija_je_dla_reszty(polaczenie):
    s = TrasySession(
        _trasy(_lista("e1", "e2"), warunki=FakeResponse(403, {"error": "x"})),
        odpowiedz_tokena(),
    )
    p = pobierz(polaczenie, RodzajDanych.PRACOWNIK, klient=polaczenie.klient(session=s))

    adresy = [w["url"] for w in s.zapytania_api]
    assert sum(a.endswith("/actualConditions") for a in adresy) == 1
    assert "warunki_zatrudnienia" in p.ostrzezenia
    e1 = PolonRekord.objects.get(identyfikator="e1")
    assert "warunki_zatrudnienia" in e1.szczegoly["_bledy"]
    assert "dane" in PolonRekord.objects.get(identyfikator="e2").szczegoly


@pytest.mark.django_db
def test_blad_404_jednego_szczegolu_nie_przerywa(polaczenie):
    trasy = _trasy(_lista("e1"))
    del trasy["/allDegreesAndTitles"]  # atrapa odpowie 404
    s = TrasySession(trasy, odpowiedz_tokena())
    p = pobierz(polaczenie, RodzajDanych.PRACOWNIK, klient=polaczenie.klient(session=s))
    assert p.status == "zakonczone"
    rekord = PolonRekord.objects.get(identyfikator="e1")
    assert "stopnie_tytuly" in rekord.szczegoly["_bledy"]
    assert "funkcje" in rekord.szczegoly


@pytest.mark.django_db
def test_postep_zapisywany_przy_kazdym_zapytaniu(polaczenie):
    from polon_api.models import PolonPobranie

    etapy = []
    oryginal = PolonPobranie.objects.filter

    def podgladaj(*a, **kw):
        qs = oryginal(*a, **kw)
        update = qs.update

        def zapisz(**pola):
            if "postep" in pola:
                etapy.append(pola["postep"])
            return update(**pola)

        qs.update = zapisz
        return qs

    s = TrasySession(_trasy(_lista("e1", "e2")), odpowiedz_tokena())
    with mock.patch.object(PolonPobranie.objects, "filter", podgladaj):
        p = pobierz(
            polaczenie, RodzajDanych.PRACOWNIK, klient=polaczenie.klient(session=s)
        )

    assert etapy[0] == {"etap": "lista", "strona": 1}
    szczegoly = [e for e in etapy if e["etap"] == "szczegoly"]
    assert [e["gotowe"] for e in szczegoly] == [0, 1, 2]
    assert szczegoly[-1]["zapytania"] == 2 * len(SZCZEGOLY_PRACOWNIKA)
    assert szczegoly[-1]["z"] == 2
    assert etapy[-1] == {"etap": "wersje"}
    p.refresh_from_db()
    assert p.postep == {"etap": "wersje"}


@pytest.mark.django_db
def test_szczegoly_rownolegle(polaczenie, settings):
    settings.POLON_API_ROWNOLEGLE_ZAPYTANIA = 4
    ids = [f"e{i}" for i in range(10)]
    s = TrasySession(_trasy(_lista(*ids)), odpowiedz_tokena())
    klient = polaczenie.klient(session=s)
    p = pobierz(polaczenie, RodzajDanych.PRACOWNIK, klient=klient)

    assert p.liczba_szczegolow == 10
    assert klient.dlawik is not None and klient.dlawik.maks == 4
    for ident in ids:
        rekord = PolonRekord.objects.get(identyfikator=ident)
        assert set(rekord.szczegoly) == set(SZCZEGOLY_PRACOWNIKA)


@pytest.mark.django_db
def test_nieobecnosci_pobierane_i_widoczne_w_adminie(polaczenie, admin_client):
    from django.urls import reverse

    s = TrasySession(_trasy(_lista("e1")), odpowiedz_tokena())
    pobierz(polaczenie, RodzajDanych.PRACOWNIK, klient=polaczenie.klient(session=s))
    rekord = PolonRekord.objects.get(identyfikator="e1")
    assert "nieobecnosci" in rekord.szczegoly
    tresc = admin_client.get(
        reverse("admin:polon_api_polonpracownik_changelist")
    ).content.decode()
    assert "2023: 90 dni" in tresc
