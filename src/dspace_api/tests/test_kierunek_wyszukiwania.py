"""Wyszukiwanie odpowiedników „od strony repozytorium”: gdy repozytorium jest
małe w porównaniu z BPP, pobieramy je w całości i porównujemy z rekordami BPP
w pamięci zamiast pytać wyszukiwarkę o każdy rekord."""

from unittest import mock

import pytest
import requests
from model_bakery import baker

from dspace_api.models import (
    PEWNOSC,
    Dopasowanie_DSpace,
    Propozycja_Odpowiednika_DSpace,
)
from dspace_api.odpowiedniki import przeszukaj, wybierz_kierunek
from dspace_api.wyszukiwanie import (
    IndeksRepozytorium,
    PublicznyKlientDSpace,
    RekordDSpace,
)

API = "https://repo.example/server/api"
KIERUNEK = Dopasowanie_DSpace.KIERUNEK


@pytest.fixture
def uczelnia_dspace():
    return baker.make("bpp.Uczelnia", dspace_api_endpoint=API)


def _rek(uuid, tytul, rok, doi=()):
    return RekordDSpace(
        uuid=uuid,
        handle="",
        url=f"https://repo.example/items/{uuid}",
        tytul=tytul,
        rok=rok,
        doi=set(doi),
    )


REPOZYTORIUM = [
    _rek("00000000-0000-0000-0000-000000000001", "Praca A", "2020", ["10.1/a"]),
    _rek("00000000-0000-0000-0000-000000000002", "Praca B", "2021", ["10.1/dup"]),
    _rek("00000000-0000-0000-0000-000000000003", "Praca B bis", "2021", ["10.1/dup"]),
    _rek("00000000-0000-0000-0000-000000000004", "Tytuł: bez DOI!", "2019"),
    _rek("00000000-0000-0000-0000-000000000005", "Inny rok", "2018"),
]


class KlientRepozytorium:
    """Atrapa klienta publicznego API nad listą ``REPOZYTORIUM``. Wyszukiwarka
    po tytule działa jak Solr: zwraca pozycje zawierające słowa zapytania."""

    def __init__(self, rekordy):
        self.rekordy = rekordy
        self.zapytania = 0

    def liczba_rekordow(self):
        self.zapytania += 1
        return len(self.rekordy)

    def wszystkie_rekordy(self):
        self.zapytania += 1
        yield from self.rekordy

    def szukaj_po_doi(self, doi):
        self.zapytania += 1
        return [r for r in self.rekordy if doi in r.doi]

    def szukaj_po_tytule(self, tytul):
        from dspace_api.wyszukiwanie import normalizuj_tytul

        self.zapytania += 1
        slowa = set(tytul.split())
        return [
            r for r in self.rekordy if slowa <= set(normalizuj_tytul(r.tytul).split())
        ]


def _rekordy_bpp():
    baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Praca A", rok=2020, doi="10.1/a"
    )
    baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Coś", rok=2021, doi="10.1/dup"
    )
    baker.make("bpp.Wydawnictwo_Zwarte", tytul_oryginalny="Tytuł — bez DOI", rok=2019)
    baker.make("bpp.Wydawnictwo_Zwarte", tytul_oryginalny="Inny rok", rok=2017)
    baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Nie ma", rok=2020, _quantity=3
    )


def _wynik(d):
    return {
        (p.object_id, str(p.dspace_uuid), p.pewnosc)
        for p in Propozycja_Odpowiednika_DSpace.objects.filter(dopasowanie=d)
    }


@pytest.mark.parametrize(
    "bpp,repo,oczekiwany",
    [
        (3000, 100, KIERUNEK.OD_REPOZYTORIUM),  # 1 strona zamiast 3000 zapytań
        (3000, 250_000, KIERUNEK.OD_REPOZYTORIUM),  # 2500 stron < 3000 rekordów
        (100, 50_000, KIERUNEK.OD_BPP),  # 500 stron > 100 rekordów
        (1, 1, KIERUNEK.OD_BPP),
        (2, 1, KIERUNEK.OD_REPOZYTORIUM),
        (5, 0, KIERUNEK.OD_REPOZYTORIUM),
    ],
)
def test_wybierz_kierunek(bpp, repo, oczekiwany):
    assert wybierz_kierunek(bpp, repo) == oczekiwany


@pytest.mark.django_db
def test_oba_kierunki_daja_te_same_propozycje(uczelnia_dspace):
    _rekordy_bpp()

    od_bpp = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    klient_bpp = KlientRepozytorium(REPOZYTORIUM)
    przeszukaj(od_bpp, klient=klient_bpp, kierunek=KIERUNEK.OD_BPP)

    od_repo = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    klient_repo = KlientRepozytorium(REPOZYTORIUM)
    przeszukaj(od_repo, klient=klient_repo)

    od_bpp.refresh_from_db()
    od_repo.refresh_from_db()
    assert od_repo.kierunek == KIERUNEK.OD_REPOZYTORIUM
    assert od_repo.pozycji_repozytorium == len(REPOZYTORIUM)
    assert od_repo.status == Dopasowanie_DSpace.STATUS.ZAKONCZONE

    wynik = _wynik(od_repo)
    assert wynik == _wynik(od_bpp)
    pewnosci = sorted(p for _o, _u, p in wynik)
    # A (DOI) pewne, dwie pozycje z tym samym DOI prawdopodobne, tytuł+rok
    # prawdopodobne; „Inny rok” bez dopasowania.
    assert pewnosci.count(PEWNOSC.PEWNE) == 1
    assert pewnosci.count(PEWNOSC.PRAWDOPODOBNE) == 3
    assert od_repo.sprawdzono == od_repo.do_sprawdzenia == 7
    assert od_repo.bez_odpowiednika == od_bpp.bez_odpowiednika == 4

    # Liczenie + pobranie całości zamiast zapytań na każdy rekord BPP.
    assert klient_repo.zapytania == 2
    assert klient_bpp.zapytania >= 7  # co najmniej jedno na rekord BPP


@pytest.mark.django_db
def test_duze_repozytorium_szuka_od_bpp(uczelnia_dspace):
    baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="X", rok=2020)
    klient = mock.Mock()
    klient.liczba_rekordow.return_value = 10_000
    klient.szukaj_po_tytule.return_value = []
    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    przeszukaj(d, klient=klient)
    d.refresh_from_db()
    assert d.kierunek == KIERUNEK.OD_BPP
    assert d.pozycji_repozytorium == 10_000
    klient.wszystkie_rekordy.assert_not_called()
    klient.szukaj_po_tytule.assert_called_once()


@pytest.mark.django_db
@pytest.mark.parametrize("metoda", ["liczba_rekordow", "wszystkie_rekordy"])
def test_blad_pobierania_repozytorium_konczy_przebieg(metoda, uczelnia_dspace):
    baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="X", rok=2020, _quantity=3)
    klient = KlientRepozytorium(REPOZYTORIUM)

    def blad(*a, **k):
        raise requests.ConnectionError("brak połączenia")

    setattr(klient, metoda, blad)
    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    przeszukaj(d, klient=klient)
    d.refresh_from_db()
    assert d.status == Dopasowanie_DSpace.STATUS.BLAD
    assert "brak połączenia" in d.blad
    assert d.zakonczono is not None


def test_indeks_po_doi_i_tytule():
    indeks = IndeksRepozytorium(REPOZYTORIUM)
    assert indeks.liczba == 5
    assert len(indeks.szukaj_po_doi("10.1/DUP")) == 2
    assert indeks.szukaj_po_doi("10.9/brak") == []
    assert [r.tytul for r in indeks.szukaj_po_tytule("tytuł bez doi")] == [
        "Tytuł: bez DOI!"
    ]


# --- Klient: liczba pozycji i stronicowanie ---------------------------------


def _strona(n_od, n_do, stron):
    return {
        "_embedded": {
            "searchResult": {
                "_embedded": {
                    "objects": [
                        {
                            "_embedded": {
                                "indexableObject": {
                                    "uuid": f"u{i}",
                                    "metadata": {"dc.title": [{"value": f"T{i}"}]},
                                }
                            }
                        }
                        for i in range(n_od, n_do)
                    ]
                },
                "page": {"totalElements": 250, "totalPages": stron},
            }
        }
    }


def test_klient_liczy_i_pobiera_wszystkie_strony():
    session = mock.Mock()
    session.headers = {}
    zapytania = []

    def get(url, params=None, timeout=None, **kwargs):
        zapytania.append(params)
        res = mock.Mock()
        res.raise_for_status.return_value = None
        if params["size"] == 1:
            res.json.return_value = _strona(0, 1, 250)
        else:
            strona = params["page"]
            res.json.return_value = _strona(
                strona * 100, min(250, strona * 100 + 100), 3
            )
        return res

    session.get.side_effect = get
    klient = PublicznyKlientDSpace(API, session=session)

    assert klient.liczba_rekordow() == 250
    rekordy = list(klient.wszystkie_rekordy())
    assert [r.uuid for r in rekordy] == [f"u{i}" for i in range(250)]
    assert [z.get("page") for z in zapytania[1:]] == [0, 1, 2]
    assert all(z["dsoType"] == "ITEM" for z in zapytania)
    assert "query" not in zapytania[1]
