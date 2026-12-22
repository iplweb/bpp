"""Pobieranie profilu instytucji: chwilowe błędy PBN nie przerywają całości."""

import pytest
from pbn_client.pagination import PageableResource
from requests.exceptions import Timeout

from pbn_api.exceptions import HttpException
from pbn_uzgadnianie import zakres


class AtrapaTransportu:
    """Strony ``1..ile_stron-1`` po dwa wpisy; wybrane odpowiedzi to błędy."""

    def __init__(self, bledy):
        #: ``{numer strony: [status, …]}`` — kolejne odpowiedzi błędne.
        self.bledy = {k: list(v) for k, v in bledy.items()}
        self.zapytania = []

    def get(self, url, headers=None):
        strona = int(url.rsplit("page=", 1)[1])
        self.zapytania.append(strona)
        if self.bledy.get(strona):
            raise HttpException(self.bledy[strona].pop(0), url, "")
        return {"content": [f"s{strona}a", f"s{strona}b"]}


def _zasob(transport, ile_stron=3):
    pierwsza = {
        "content": ["s0a", "s0b"],
        "number": 0,
        "totalElements": ile_stron * 2,
        "totalPages": ile_stron,
    }
    return PageableResource(transport, pierwsza, "/profil?size=2", headers={})


@pytest.fixture(autouse=True)
def bez_czekania(monkeypatch):
    monkeypatch.setattr(zakres, "PRZERWA_PO_BLEDZIE_S", 0)


def test_chwilowy_blad_500_jest_ponawiany():
    transport = AtrapaTransportu({1: [500]})

    wpisy = list(zakres._ponawiaj_strony(_zasob(transport)))

    assert wpisy == ["s0a", "s0b", "s1a", "s1b", "s2a", "s2b"]
    assert transport.zapytania == [1, 1, 2]


def test_trwaly_blad_500_po_wyczerpaniu_prob_przerywa():
    transport = AtrapaTransportu({1: [500] * zakres.PROBY_STRONY})

    with pytest.raises(HttpException):
        list(zakres._ponawiaj_strony(_zasob(transport)))
    assert transport.zapytania == [1] * zakres.PROBY_STRONY


def test_blad_403_nie_jest_ponawiany():
    """Np. unieważniony token — ponawianie nic nie da, przerywamy od razu."""
    transport = AtrapaTransportu({1: [403]})

    with pytest.raises(HttpException):
        list(zakres._ponawiaj_strony(_zasob(transport)))
    assert transport.zapytania == [1]


def test_zwykla_lista_przechodzi_bez_zmian():
    assert zakres._ponawiaj_strony([1, 2]) == [1, 2]


class AtrapaTransportuZTimeoutem(AtrapaTransportu):
    def get(self, url, headers=None):
        strona = int(url.rsplit("page=", 1)[1])
        if strona == 1 and strona not in self.zapytania:
            self.zapytania.append(strona)
            raise Timeout("Read timed out.")
        return super().get(url, headers)


def test_timeout_strony_jest_ponawiany():
    transport = AtrapaTransportuZTimeoutem({})

    wpisy = list(zakres._ponawiaj_strony(_zasob(transport)))

    assert len(wpisy) == 6
    assert transport.zapytania == [1, 1, 2]


class CichyNadzorca:
    def sprawdz_anulowanie(self):
        pass

    def etap(self, opis, procent):
        pass


@pytest.mark.django_db
def test_timeout_jednej_pracy_nie_przerywa_profilu(klient, uczelnia_pbn, monkeypatch):
    klient.profil_v2 = [{"objectId": "praca-a"}, {"objectId": "praca-b"}]
    zapisane = []

    def zapisz(client, elem):
        if elem["objectId"] == "praca-a":
            raise Timeout("Read timed out.")
        zapisane.append(elem["objectId"])

    monkeypatch.setattr(zakres, "zapisz_publikacje_instytucji_v2", zapisz)
    bledy = []

    profil = zakres.pobierz_profil_instytucji(
        klient, uczelnia_pbn, CichyNadzorca(), bledy, 2026, 2026
    )

    assert set(profil) == {"praca-a", "praca-b"}
    assert zapisane == ["praca-b"]
    assert [b["pbn_uid"] for b in bledy] == ["praca-a"]


# --- szczegóły tylko dla wybranych lat, od najnowszych, na wątkach -----------


def _profil_z_latami(klient, uczelnia, lata):
    for pbn_uid, rok in lata.items():
        klient.profil_v1.append(
            {
                "institutionId": uczelnia.pbn_uid_id,
                "publicationId": pbn_uid,
                "publicationYear": rok,
            }
        )
        klient.profil_v2.append({"objectId": pbn_uid})


@pytest.mark.django_db
def test_szczegoly_tylko_dla_wybranych_lat_od_najnowszych(
    klient, uczelnia_pbn, monkeypatch
):
    """Lista profilu jest cała (wiadomo, co jest na profilu), ale publikację
    i osobę — osobne zapytania do PBN — pobieramy tylko dla prac z zakresu
    lat; dla 12 tys. prac profilu to różnica godzin."""
    _profil_z_latami(
        klient,
        uczelnia_pbn,
        {"stara": 2019, "z-2025": 2025, "z-2026": 2026, "bez-roku": None},
    )
    v1, v2 = [], []
    monkeypatch.setattr(
        zakres,
        "zapisz_publikacje_instytucji",
        lambda elem, klass, client: v1.append(elem["publicationId"]),
    )
    monkeypatch.setattr(
        zakres,
        "zapisz_publikacje_instytucji_v2",
        lambda client, elem: v2.append(elem["objectId"]),
    )

    profil = zakres.pobierz_profil_instytucji(
        klient, uczelnia_pbn, CichyNadzorca(), [], 2025, 2026
    )

    assert set(profil) == {"stara", "z-2025", "z-2026", "bez-roku"}
    # Bez roku: rok ustali dopiero publikacja, więc szczegóły są potrzebne.
    assert v1 == ["z-2026", "z-2025", "bez-roku"]
    assert v2 == ["z-2026", "z-2025", "bez-roku"]


def test_rownolegle_wykonuje_wszystko_na_watkach(settings):
    import threading

    settings.PBN_UZGADNIANIE_WATKI = 4
    watki, zrobione = set(), []
    bariera = threading.Barrier(4, timeout=10)

    def zadanie(element):
        if element < 4:
            bariera.wait()  # pierwsze cztery naraz — inaczej to nie wątki
        watki.add(threading.get_ident())
        zrobione.append(element)

    zakres._rownolegle(zadanie, list(range(20)), CichyNadzorca(), "test", 0, 100)

    assert sorted(zrobione) == list(range(20))
    assert len(watki) == 4


def test_rownolegle_anulowanie_przerywa(settings):
    settings.PBN_UZGADNIANIE_WATKI = 2

    class Anulujacy(CichyNadzorca):
        def sprawdz_anulowanie(self):
            raise zakres.Anulowano

    with pytest.raises(zakres.Anulowano):
        zakres._rownolegle(
            lambda e: None, list(range(100)), Anulujacy(), "test", 0, 100
        )


def test_wszystkie_strony_rownolegle_w_kolejnosci_z_ponowieniem(settings):
    settings.PBN_UZGADNIANIE_WATKI = 4
    transport = AtrapaTransportu({3: [500]})

    wpisy = zakres._wszystkie_strony(
        _zasob(transport, ile_stron=8), CichyNadzorca(), "test", 0, 100
    )

    assert wpisy == [f"s{n}{x}" for n in range(8) for x in "ab"]
    assert sorted(transport.zapytania) == [1, 2, 3, 3, 4, 5, 6, 7]
