"""Nazwy kolekcji DSpace: zapisywane w regułach i mapowaniach, pokazywane
w tabelkach admina i w komunikacie po wysyłce."""

from unittest import mock

import pytest
import requests
from django.contrib import messages
from django.urls import reverse
from django.utils.html import strip_tags
from model_bakery import baker

WLASCICIELSKA = "66666666-6666-6666-6666-666666666666"
ANGIELSKIE = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
INNA = "cccccccc-cccc-cccc-cccc-cccccccccccc"


@pytest.fixture
def uczelnia_dspace(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()
    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    return u


def _regula(uczelnia, kolekcja=ANGIELSKIE, **kw):
    from dspace_api.models import Regula_Kolekcji_DSpace

    return Regula_Kolekcji_DSpace.objects.create(
        uczelnia=uczelnia,
        nazwa=kw.pop("nazwa", "Prace po angielsku"),
        zapytanie='jezyk.skrot = "en"',
        collection_uuid=kolekcja,
        **kw,
    )


def _fetch(*kolekcje):
    return mock.patch(
        "dspace_api.client.DSpaceClient.fetch_collections",
        return_value=[{"uuid": u, "name": n} for u, n in kolekcje],
    )


@pytest.mark.parametrize(
    "n,tekst",
    [
        (1, "1 praca"),
        (2, "2 prace"),
        (4, "4 prace"),
        (5, "5 prac"),
        (11, "11 prac"),
        (12, "12 prac"),
        (14, "14 prac"),
        (22, "22 prace"),
        (25, "25 prac"),
        (102, "102 prace"),
        (112, "112 prac"),
    ],
)
def test_liczba_prac(n, tekst):
    from dspace_api.kolekcje import liczba_prac

    assert liczba_prac(n) == tekst


@pytest.mark.django_db
def test_nazwy_kolekcji_zapisane_bez_sieci(uczelnia_dspace):
    from dspace_api.kolekcje import nazwy_kolekcji

    _regula(uczelnia_dspace, nazwa_kolekcji="Test: English publications")
    baker.make(
        "dspace_api.Mapowanie_DSpace",
        uczelnia=uczelnia_dspace,
        collection_uuid=WLASCICIELSKA,
        nazwa_kolekcji="Test: kolekcja główna",
    )
    with mock.patch("dspace_api.client.DSpaceClient.fetch_collections") as fetch:
        nazwy = nazwy_kolekcji(uczelnia_dspace, [WLASCICIELSKA, ANGIELSKIE])

    fetch.assert_not_called()
    assert nazwy == {
        WLASCICIELSKA: "Test: kolekcja główna",
        ANGIELSKIE: "Test: English publications",
    }


@pytest.mark.django_db
def test_nazwy_kolekcji_brakujace_jednym_zapytaniem(uczelnia_dspace):
    from dspace_api.kolekcje import nazwy_kolekcji

    _regula(uczelnia_dspace, nazwa_kolekcji="Test: English publications")
    with _fetch((WLASCICIELSKA, "Główna z DSpace"), (INNA, "Inna")) as fetch:
        nazwy = nazwy_kolekcji(uczelnia_dspace, [WLASCICIELSKA, ANGIELSKIE, INNA])

    fetch.assert_called_once()
    assert nazwy == {
        WLASCICIELSKA: "Główna z DSpace",
        ANGIELSKIE: "Test: English publications",
        INNA: "Inna",
    }


@pytest.mark.django_db
def test_nazwy_kolekcji_dspace_niedostepny_daje_uuid(uczelnia_dspace):
    from dspace_api.kolekcje import nazwy_kolekcji

    with mock.patch(
        "dspace_api.client.DSpaceClient.fetch_collections",
        side_effect=requests.ConnectionError("brak sieci"),
    ):
        nazwy = nazwy_kolekcji(uczelnia_dspace, [ANGIELSKIE])

    assert nazwy == {ANGIELSKIE: ANGIELSKIE}


# --- Komunikat po wysyłce ------------------------------------------------------


def _wynik(uczelnia, status, kolekcje=(), powod="", url=""):
    return {
        "uczelnia": uczelnia,
        "status": status,
        "powod": powod,
        "kolekcje": list(kolekcje),
        "url": url,
    }


@pytest.mark.django_db
def test_akcja_podsumowuje_kolekcje(uczelnia_dspace):
    from dspace_api.actions import wyslij_do_dspace

    baker.make(
        "dspace_api.Mapowanie_DSpace",
        uczelnia=uczelnia_dspace,
        collection_uuid=WLASCICIELSKA,
        nazwa_kolekcji="Test: kolekcja główna",
    )
    recs = baker.make("bpp.Wydawnictwo_Ciagle", _quantity=4)
    wyniki = iter(
        [
            [_wynik(uczelnia_dspace, "wyslano", [WLASCICIELSKA, ANGIELSKIE])],
            [_wynik(uczelnia_dspace, "zaktualizowano", [WLASCICIELSKA])],
            [_wynik(uczelnia_dspace, "bez_zmian", powod="dane bez zmian")],
            [_wynik(uczelnia_dspace, "blad", powod="HTTP 500")],
        ]
    )
    modeladmin = mock.Mock()
    qs = type(recs[0]).objects.filter(pk__in=[r.pk for r in recs]).order_by("pk")

    with (
        mock.patch(
            "dspace_api.actions.eksportuj_rekord", side_effect=lambda rec: next(wyniki)
        ),
        _fetch((ANGIELSKIE, "Test: English publications")) as fetch,
    ):
        wyslij_do_dspace(modeladmin, mock.Mock(), qs)

    fetch.assert_called_once()
    (_, tekst, poziom), _ = modeladmin.message_user.call_args_list[0]
    tekst = strip_tags(tekst)
    assert poziom == messages.SUCCESS
    assert "wysłano: 1" in tekst
    assert "zaktualizowano: 1" in tekst
    assert "bez zmian: 1" in tekst
    assert "błąd: 1" in tekst
    assert (
        "Kolekcje: Test: kolekcja główna — 2 prace; "
        "Test: English publications — 1 praca" in tekst
    )
    (_, ostrzezenie, poziom), _ = modeladmin.message_user.call_args_list[1]
    assert poziom == messages.WARNING
    assert "HTTP 500" in ostrzezenie


@pytest.mark.django_db
def test_akcja_bez_wyslanych_nie_pyta_dspace(uczelnia_dspace):
    from dspace_api.actions import wyslij_do_dspace

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    modeladmin = mock.Mock()
    with (
        mock.patch(
            "dspace_api.actions.eksportuj_rekord",
            return_value=[_wynik(uczelnia_dspace, "pominieto", powod="brak")],
        ),
        mock.patch("dspace_api.client.DSpaceClient.fetch_collections") as fetch,
    ):
        wyslij_do_dspace(modeladmin, mock.Mock(), type(rec).objects.all())

    fetch.assert_not_called()
    tekst = modeladmin.message_user.call_args_list[0].args[1]
    assert tekst == "DSpace — pominięto: 1"


# --- Admin: zapis i wyświetlanie nazwy ------------------------------------------


def _dane_reguly(uczelnia, **kw):
    return {
        "uczelnia": uczelnia.pk,
        "nazwa": "Angielskie",
        "zapytanie": 'jezyk.skrot = "en"',
        "collection_uuid": ANGIELSKIE,
        "kolejnosc": 0,
        "aktywna": "on",
        **kw,
    }


@pytest.mark.django_db
def test_admin_regula_zapisuje_nazwe_z_formularza(uczelnia_dspace, admin_client):
    from dspace_api.models import Regula_Kolekcji_DSpace

    with mock.patch("dspace_api.client.DSpaceClient.fetch_collections") as fetch:
        resp = admin_client.post(
            reverse("admin:dspace_api_regula_kolekcji_dspace_add"),
            _dane_reguly(uczelnia_dspace, nazwa_kolekcji="Test: English publications"),
        )
    assert resp.status_code == 302, resp.content.decode()[:2000]
    fetch.assert_not_called()
    r = Regula_Kolekcji_DSpace.objects.get()
    assert r.nazwa_kolekcji == "Test: English publications"


@pytest.mark.django_db
def test_admin_regula_bez_nazwy_pobiera_ja_z_dspace(uczelnia_dspace, admin_client):
    from dspace_api.models import Regula_Kolekcji_DSpace

    with _fetch((ANGIELSKIE, "Test: English publications")):
        resp = admin_client.post(
            reverse("admin:dspace_api_regula_kolekcji_dspace_add"),
            _dane_reguly(uczelnia_dspace, nazwa_kolekcji=""),
        )
    assert resp.status_code == 302
    assert (
        Regula_Kolekcji_DSpace.objects.get().nazwa_kolekcji
        == "Test: English publications"
    )


@pytest.mark.django_db
def test_admin_zmiana_kolekcji_czysci_stara_nazwe(uczelnia_dspace, admin_client):
    r = _regula(uczelnia_dspace, nazwa_kolekcji="Stara kolekcja")

    with _fetch((INNA, "Nowa kolekcja")):
        resp = admin_client.post(
            reverse("admin:dspace_api_regula_kolekcji_dspace_change", args=[r.pk]),
            _dane_reguly(
                uczelnia_dspace,
                nazwa="Prace po angielsku",
                collection_uuid=INNA,
                nazwa_kolekcji="Stara kolekcja",
            ),
        )
    assert resp.status_code == 302
    r.refresh_from_db()
    assert r.nazwa_kolekcji == "Nowa kolekcja"


@pytest.mark.django_db
def test_admin_dspace_niedostepny_nie_blokuje_zapisu(uczelnia_dspace, admin_client):
    from dspace_api.models import Regula_Kolekcji_DSpace

    with mock.patch(
        "dspace_api.client.DSpaceClient.fetch_collections",
        side_effect=requests.ConnectionError("brak sieci"),
    ):
        resp = admin_client.post(
            reverse("admin:dspace_api_regula_kolekcji_dspace_add"),
            _dane_reguly(uczelnia_dspace, nazwa_kolekcji=""),
        )
    assert resp.status_code == 302
    assert Regula_Kolekcji_DSpace.objects.get().nazwa_kolekcji == ""


@pytest.mark.django_db
def test_nazwy_kolekcji_na_zakladce_uczelni_i_liscie(uczelnia_dspace, admin_client):
    _regula(uczelnia_dspace, nazwa="Z nazwą", nazwa_kolekcji="Test: English")
    _regula(uczelnia_dspace, kolekcja=INNA, nazwa="Bez nazwy")

    with mock.patch("dspace_api.client.DSpaceClient.fetch_collections") as fetch:
        zakladka = admin_client.get(
            reverse("admin:bpp_uczelnia_change", args=[uczelnia_dspace.pk])
        ).content.decode()
        lista = admin_client.get(
            reverse("admin:dspace_api_regula_kolekcji_dspace_changelist")
        ).content.decode()
    fetch.assert_not_called()

    for tresc in (zakladka, lista):
        assert "Test: English" in tresc
        assert INNA in tresc
        assert "nazwa nieznana" in tresc
    assert "Kolekcja docelowa" in zakladka


@pytest.mark.django_db
def test_mapowania_pokazuja_nazwe_kolekcji(uczelnia_dspace, admin_client):
    baker.make(
        "dspace_api.Mapowanie_DSpace",
        uczelnia=uczelnia_dspace,
        collection_uuid=WLASCICIELSKA,
        nazwa_kolekcji="Test: kolekcja główna",
    )
    tresc = admin_client.get(
        reverse("admin:dspace_api_mapowanie_dspace_changelist")
    ).content.decode()
    assert "Test: kolekcja główna" in tresc


def _wyslij(uczelnia, ile):
    """Wysyłka ``ile`` prac (każda do kolekcji właścicielskiej, z handle)
    — zwraca treść komunikatu sukcesu."""
    from dspace_api.actions import wyslij_do_dspace

    baker.make(
        "dspace_api.Mapowanie_DSpace",
        uczelnia=uczelnia,
        collection_uuid=WLASCICIELSKA,
        nazwa_kolekcji="Test: kolekcja główna",
    )
    recs = baker.make("bpp.Wydawnictwo_Ciagle", _quantity=ile)
    numery = iter(range(1, ile + 1))
    modeladmin = mock.Mock()
    qs = type(recs[0]).objects.filter(pk__in=[r.pk for r in recs])
    with mock.patch(
        "dspace_api.actions.eksportuj_rekord",
        side_effect=lambda rec: [
            _wynik(
                uczelnia,
                "wyslano",
                [WLASCICIELSKA],
                url=f"https://repo/handle/1/{next(numery)}",
            )
        ],
    ):
        wyslij_do_dspace(modeladmin, mock.Mock(), qs)
    (_, tekst, _), _ = modeladmin.message_user.call_args_list[0]
    return str(tekst)


@pytest.mark.django_db
def test_komunikat_linkuje_kolekcje_i_do_trzech_prac(uczelnia_dspace):
    tekst = _wyslij(uczelnia_dspace, 3)
    assert f'href="https://repo/collections/{WLASCICIELSKA}"' in tekst
    assert "Zobacz zmienione pozycje" in tekst
    for n in (1, 2, 3):
        assert f'href="https://repo/handle/1/{n}"' in tekst


@pytest.mark.django_db
def test_komunikat_powyzej_trzech_prac_tylko_kolekcje(uczelnia_dspace):
    tekst = _wyslij(uczelnia_dspace, 4)
    assert f'href="https://repo/collections/{WLASCICIELSKA}"' in tekst
    assert "Zobacz zmienione pozycje" not in tekst
    assert "/handle/" not in tekst
