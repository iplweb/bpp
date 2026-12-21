"""Historia zmian rekordów POL-on (django-reversion): wersja tylko wtedy,
gdy treść rekordu (dane albo szczegóły) faktycznie się zmieniła."""

import pytest
from django.contrib.admin.utils import quote
from django.urls import reverse
from reversion.models import Version

from polon_api.models import PolonRekord, RodzajDanych
from polon_api.pobieranie import pobierz

from .atrapy import FakeResponse, FakeSession, TrasySession, odpowiedz_tokena


def _lista(*osoby):
    return FakeResponse(
        200,
        {
            "content": [
                {"employeeId": ident, "name": imie, "surname": "Testowy"}
                for ident, imie in osoby
            ],
            "page": {"totalPages": 1},
        },
    )


def _pobierz_liste(token, *osoby):
    s = FakeSession(odpowiedz_tokena(), _lista(*osoby))
    return pobierz(
        token,
        RodzajDanych.PRACOWNIK,
        klient=token.klient(session=s),
        szczegoly=False,
    )


def _wersje(rekord):
    return list(
        Version.objects.get_for_object(rekord)
        .select_related("revision__user")
        .order_by("pk")
    )


@pytest.mark.django_db
def test_pierwsze_pobranie_tworzy_wersje(polon_token, admin_user):
    p = _pobierz_liste(polon_token, ("e1", "Jan"), ("e2", "Anna"))
    e1 = PolonRekord.objects.get(identyfikator="e1")
    (wersja,) = _wersje(e1)
    assert wersja.field_dict["dane"]["name"] == "Jan"
    assert wersja.revision.user == admin_user
    assert f"Pobranie z POL-on nr {p.pk}" in wersja.revision.comment
    assert admin_user.username in wersja.revision.comment
    # Każdy rekord ma własną rewizję (cofnięcie jednego nie cofa innych).
    (w2,) = _wersje(PolonRekord.objects.get(identyfikator="e2"))
    assert w2.revision_id != wersja.revision_id
    assert (p.liczba_nowych, p.liczba_zmienionych) == (2, 0)


@pytest.mark.django_db
def test_ponowne_pobranie_bez_zmian_nie_tworzy_wersji(polon_token):
    _pobierz_liste(polon_token, ("e1", "Jan"))
    e1 = PolonRekord.objects.get(identyfikator="e1")
    pierwsze = e1.ostatnie_pobranie

    p2 = _pobierz_liste(polon_token, ("e1", "Jan"))

    e1.refresh_from_db()
    assert len(_wersje(e1)) == 1
    assert e1.ostatnie_pobranie > pierwsze
    assert e1.pobranie == p2
    assert (p2.liczba_nowych, p2.liczba_zmienionych) == (0, 0)


@pytest.mark.django_db
def test_zmiana_danych_tworzy_wersje_z_poprzednia_trescia(polon_token):
    _pobierz_liste(polon_token, ("e1", "Jan"), ("e2", "Anna"))
    p2 = _pobierz_liste(polon_token, ("e1", "Janusz"), ("e2", "Anna"))

    e1 = PolonRekord.objects.get(identyfikator="e1")
    assert e1.dane["name"] == "Janusz"
    stara, nowa = _wersje(e1)
    assert stara.field_dict["dane"]["name"] == "Jan"
    assert nowa.field_dict["dane"]["name"] == "Janusz"
    assert f"Pobranie z POL-on nr {p2.pk}" in nowa.revision.comment
    assert p2.liczba_zmienionych == 1
    # Niezmieniony e2 — dalej jedna wersja.
    assert len(_wersje(PolonRekord.objects.get(identyfikator="e2"))) == 1

    # Poprzednią treść da się odtworzyć z wersji.
    stara.revision.revert()
    e1.refresh_from_db()
    assert e1.dane["name"] == "Jan"


@pytest.mark.django_db
def test_rekord_bez_wersji_dostaje_wersje_poprzedniej_tresci(polon_token):
    """Rekord sprzed włączenia historii: przed nadpisaniem zapisujemy jego
    dotychczasową treść, żeby dało się ją odtworzyć."""
    _pobierz_liste(polon_token, ("e1", "Jan"))
    e1 = PolonRekord.objects.get(identyfikator="e1")
    Version.objects.get_for_object(e1).delete()

    _pobierz_liste(polon_token, ("e1", "Janusz"))

    stara, nowa = _wersje(e1)
    assert stara.field_dict["dane"]["name"] == "Jan"
    assert nowa.field_dict["dane"]["name"] == "Janusz"


def _trasy_szczegolow(lista, orcid):
    return {
        "/employees/find": lista,
        "/details": FakeResponse(
            200, {"personalData": {"name": "Jan"}, "additionalData": {"orcid": orcid}}
        ),
    }


@pytest.mark.django_db
def test_szczegoly_jedna_wersja_na_pobranie_i_wersja_przy_zmianie(polon_token):
    def pobierz_ze_szczegolami(orcid):
        s = TrasySession(
            _trasy_szczegolow(_lista(("e1", "Jan")), orcid), odpowiedz_tokena()
        )
        return pobierz(
            polon_token, RodzajDanych.PRACOWNIK, klient=polon_token.klient(session=s)
        )

    pobierz_ze_szczegolami("0000-0002-1825-0097")
    e1 = PolonRekord.objects.get(identyfikator="e1")
    # Nowy rekord: lista + szczegóły = JEDNA wersja (stan po całym pobraniu).
    (pierwsza,) = _wersje(e1)
    assert pierwsza.field_dict["szczegoly"]["dane"]["additionalData"]["orcid"] == (
        "0000-0002-1825-0097"
    )

    pobierz_ze_szczegolami("0000-0002-1825-0097")
    assert len(_wersje(e1)) == 1

    p3 = pobierz_ze_szczegolami("0000-0001-5109-3700")
    wersje = _wersje(e1)
    assert len(wersje) == 2
    assert wersje[0].field_dict["szczegoly"]["dane"]["additionalData"]["orcid"] == (
        "0000-0002-1825-0097"
    )
    assert p3.liczba_zmienionych == 1


@pytest.mark.django_db
def test_historia_i_porownanie_w_adminie(admin_client, polon_token):
    _pobierz_liste(polon_token, ("e1", "Jan"))
    _pobierz_liste(polon_token, ("e1", "Janusz"))
    e1 = PolonRekord.objects.get(identyfikator="e1")
    stara, nowa = _wersje(e1)

    historia = admin_client.get(
        reverse("admin:polon_api_polonrekord_history", args=(quote(e1.pk),))
    )
    assert historia.status_code == 200
    assert "Pobranie z POL-on nr" in historia.content.decode()

    porownanie = admin_client.get(
        reverse("admin:polon_api_polonrekord_compare", args=(quote(e1.pk),)),
        {"version_id1": stara.pk, "version_id2": nowa.pk},
    )
    assert porownanie.status_code == 200
    tresc = porownanie.content.decode()
    assert "Janusz" in tresc
