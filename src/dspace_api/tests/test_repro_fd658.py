"""FD#658: link z pracy w BPP do repozytorium uczelnianego także dla prac,
które nie zostały wysłane z BPP (odpowiedniki znalezione w DSpace)."""

from unittest import mock

import pytest
import requests
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

API = "https://repo.example/server/api"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def uczelnia_dspace(fernet_key):
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = API
    u.save()
    return u


def _item(uuid, handle, tytul, rok, doi=None, uri=None):
    metadata = {
        "dc.title": [{"value": tytul}],
        "dc.date.issued": [{"value": rok}],
    }
    if doi:
        metadata["dc.identifier.doi"] = [{"value": doi}]
    if uri:
        metadata["dc.identifier.uri"] = [{"value": uri}]
    return {
        "_embedded": {
            "indexableObject": {
                "uuid": uuid,
                "handle": handle,
                "name": tytul,
                "metadata": metadata,
            }
        }
    }


def _odpowiedz(*items):
    return {
        "_embedded": {
            "searchResult": {
                "_embedded": {"objects": list(items)},
                "page": {"totalElements": len(items)},
            }
        }
    }


class FakeSession:
    """Atrapa ``requests.Session``: zwraca odpowiedzi z listy wg zapytania."""

    def __init__(self, odpowiedzi):
        self.odpowiedzi = odpowiedzi  # callable(query) -> dict
        self.headers = {}
        self.zapytania = []

    def get(self, url, params=None, timeout=None, **kwargs):
        assert url == f"{API}/discover/search/objects"
        self.zapytania.append(params["query"])
        res = mock.Mock()
        res.raise_for_status.return_value = None
        res.json.return_value = self.odpowiedzi(params["query"])
        return res


def _klient(odpowiedzi):
    from dspace_api.wyszukiwanie import PublicznyKlientDSpace

    return PublicznyKlientDSpace(API, session=FakeSession(odpowiedzi))


# --- Link na stronie pracy ----------------------------------------------------


@pytest.mark.django_db
def test_repro_fd658_strona_pracy_link_do_odpowiednika(
    client, wydawnictwo_ciagle, denorms, uczelnia_dspace
):
    """Praca niewysłana z BPP, ale z zatwierdzonym odpowiednikiem w DSpace,
    ma na publicznej stronie link „Repozytorium DSpace”."""
    from dspace_api.models import Odpowiednik_DSpace

    Odpowiednik_DSpace.objects.create(
        rekord=wydawnictwo_ciagle, uczelnia=uczelnia_dspace, handle="11315/31255"
    )

    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)
    res = client.get(
        reverse("bpp:browse_praca", args=(ct.pk, wydawnictwo_ciagle.pk)),
        follow=True,
    )
    assert res.status_code == 200
    assert b"https://repo.example/handle/11315/31255" in res.content
    assert b"Repozytorium DSpace" in res.content


@pytest.mark.django_db
def test_link_odpowiednika_przez_hdl_handle_net(uczelnia_dspace):
    from dspace_api.links import public_links_for_rec
    from dspace_api.models import Odpowiednik_DSpace

    uczelnia_dspace.dspace_link_przez_hdl = True
    uczelnia_dspace.save()
    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    Odpowiednik_DSpace.objects.create(
        rekord=rec, uczelnia=uczelnia_dspace, handle="11315/1"
    )
    assert public_links_for_rec(rec) == [
        (uczelnia_dspace, "https://hdl.handle.net/11315/1")
    ]


@pytest.mark.django_db
def test_link_odpowiednika_bez_handle_uzywa_url(uczelnia_dspace):
    from dspace_api.links import public_links_for_rec
    from dspace_api.models import Odpowiednik_DSpace

    rec = baker.make("bpp.Wydawnictwo_Zwarte")
    Odpowiednik_DSpace.objects.create(
        rekord=rec,
        uczelnia=uczelnia_dspace,
        url="https://repo.example/items/abc",
    )
    assert public_links_for_rec(rec) == [
        (uczelnia_dspace, "https://repo.example/items/abc")
    ]


@pytest.mark.django_db
def test_wysylka_z_bpp_ma_pierwszenstwo_przed_odpowiednikiem(uczelnia_dspace):
    """Jeden link na uczelnię: gdy rekord wysłano z BPP, link z wysyłki."""
    from dspace_api.links import public_links_for_rec
    from dspace_api.models import Odpowiednik_DSpace, SentToDSpace

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    SentToDSpace.objects.create_or_update_before_upload(rec, uczelnia_dspace, {})
    SentToDSpace.objects.mark_as_successful(
        rec, uczelnia_dspace, dspace_handle="11315/wyslane"
    )
    Odpowiednik_DSpace.objects.create(
        rekord=rec, uczelnia=uczelnia_dspace, handle="11315/inne"
    )
    assert public_links_for_rec(rec) == [
        (uczelnia_dspace, "https://repo.example/handle/11315/wyslane")
    ]


@pytest.mark.django_db
def test_brak_odpowiednika_brak_linku(uczelnia_dspace):
    from dspace_api.links import public_links_for_rec

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    assert public_links_for_rec(rec) == []


# --- Wyszukiwanie w DSpace (zamockowane API) ----------------------------------


@pytest.mark.django_db
def test_kandydat_pewny_po_doi():
    from dspace_api.models import PEWNOSC
    from dspace_api.wyszukiwanie import znajdz_kandydatow

    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        doi="10.48269/ABC-1",
        tytul_oryginalny="Inny tytuł",
        rok=2023,
    )
    klient = _klient(
        lambda q: _odpowiedz(
            _item(
                "0aab7273-49f6-4b7a-af31-4ddc86db147a",
                "11315/31255",
                "Introduction",
                "2023-05",
                doi="https://doi.org/10.48269/abc-1",
            )
        )
    )
    kandydaci = znajdz_kandydatow(klient, rec)
    assert len(kandydaci) == 1
    assert kandydaci[0].pewnosc == PEWNOSC.PEWNE
    assert kandydaci[0].rekord.handle == "11315/31255"
    assert kandydaci[0].rekord.url == (
        "https://repo.example/items/0aab7273-49f6-4b7a-af31-4ddc86db147a"
    )
    assert klient.session.zapytania == ['"10.48269/abc-1"']


@pytest.mark.django_db
def test_doi_niezgodny_szuka_po_tytule_i_roku():
    from dspace_api.models import PEWNOSC
    from dspace_api.wyszukiwanie import znajdz_kandydatow

    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        doi="10.1/xyz",
        tytul_oryginalny="Prawa <i>własności</i> intelektualnej.",
        rok=2024,
    )

    def odpowiedzi(q):
        if q.startswith('"'):
            # wyszukiwarka zwraca rekord z innym DOI — to nie jest dopasowanie
            return _odpowiedz(_item("u1", "11315/1", "Coś", "2024", doi="10.1/inny"))
        return _odpowiedz(
            _item("u2", "11315/2", "Prawa własności intelektualnej", "2024"),
            _item("u3", "11315/3", "Prawa własności intelektualnej", "2019"),
            _item("u4", "11315/4", "Prawa własności", "2024"),
        )

    kandydaci = znajdz_kandydatow(_klient(odpowiedzi), rec)
    assert [(k.rekord.handle, k.pewnosc) for k in kandydaci] == [
        ("11315/2", PEWNOSC.PRAWDOPODOBNE)
    ]


@pytest.mark.django_db
def test_kilka_rekordow_z_tym_samym_doi_to_prawdopodobne():
    from dspace_api.models import PEWNOSC
    from dspace_api.wyszukiwanie import znajdz_kandydatow

    rec = baker.make("bpp.Wydawnictwo_Ciagle", doi="10.1/dup", rok=2020)
    klient = _klient(
        lambda q: _odpowiedz(
            _item("u1", "11315/1", "A", "2020", doi="10.1/dup"),
            _item("u2", "11315/2", "A", "2020", uri="https://doi.org/10.1/dup"),
        )
    )
    kandydaci = znajdz_kandydatow(klient, rec)
    assert {k.pewnosc for k in kandydaci} == {PEWNOSC.PRAWDOPODOBNE}
    assert len(kandydaci) == 2


# --- Przebieg wyszukiwania i zatwierdzanie ------------------------------------


@pytest.mark.django_db
def test_przeszukaj_tworzy_propozycje_i_pomija_powiazane(uczelnia_dspace):
    from dspace_api.models import (
        PEWNOSC,
        Dopasowanie_DSpace,
        Odpowiednik_DSpace,
        Propozycja_Odpowiednika_DSpace,
    )
    from dspace_api.odpowiedniki import przeszukaj

    z_doi = baker.make(
        "bpp.Wydawnictwo_Ciagle", doi="10.1/a", tytul_oryginalny="A", rok=2020
    )
    bez = baker.make("bpp.Wydawnictwo_Zwarte", tytul_oryginalny="Brak", rok=2020)
    juz = baker.make(
        "bpp.Wydawnictwo_Ciagle", doi="10.1/juz", tytul_oryginalny="J", rok=2020
    )
    Odpowiednik_DSpace.objects.create(
        rekord=juz, uczelnia=uczelnia_dspace, handle="11315/9"
    )

    def odpowiedzi(q):
        if q == '"10.1/a"':
            return _odpowiedz(_item("u1", "11315/1", "A", "2020", doi="10.1/a"))
        return _odpowiedz()

    klient = _klient(odpowiedzi)
    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    przeszukaj(d, klient=klient, kierunek=Dopasowanie_DSpace.KIERUNEK.OD_BPP)

    d.refresh_from_db()
    assert d.status == Dopasowanie_DSpace.STATUS.ZAKONCZONE
    assert d.sprawdzono == d.do_sprawdzenia == 2
    assert d.bez_odpowiednika == 1
    propozycje = list(Propozycja_Odpowiednika_DSpace.objects.all())
    assert len(propozycje) == 1
    assert propozycje[0].object_id == z_doi.pk
    assert propozycje[0].pewnosc == PEWNOSC.PEWNE
    assert '"10.1/juz"' not in klient.session.zapytania
    assert bez.pk  # rekord bez DOI szukany po tytule, bez wyniku


@pytest.mark.django_db
def test_przeszukaj_przerywa_po_serii_bledow(uczelnia_dspace):
    from dspace_api.models import Dopasowanie_DSpace
    from dspace_api.odpowiedniki import MAX_BLEDOW_Z_RZEDU, przeszukaj

    baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2020,
        _quantity=MAX_BLEDOW_Z_RZEDU + 5,
    )

    def odpowiedzi(q):
        raise requests.ConnectionError("brak połączenia")

    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    przeszukaj(
        d, klient=_klient(odpowiedzi), kierunek=Dopasowanie_DSpace.KIERUNEK.OD_BPP
    )
    d.refresh_from_db()
    assert d.status == Dopasowanie_DSpace.STATUS.BLAD
    assert "brak połączenia" in d.blad


def _propozycja(dopasowanie, rec, handle, pewnosc):
    from dspace_api.models import Propozycja_Odpowiednika_DSpace

    return Propozycja_Odpowiednika_DSpace.objects.create(
        dopasowanie=dopasowanie,
        rekord=rec,
        tytul_bpp=rec.tytul_oryginalny,
        handle=handle,
        url=f"https://repo.example/items/{handle}",
        pewnosc=pewnosc,
    )


@pytest.mark.django_db
def test_zastosuj_pewne_zapisuje_odpowiedniki(uczelnia_dspace):
    from dspace_api.links import public_links_for_rec
    from dspace_api.models import (
        PEWNOSC,
        SPOSOB_DOPASOWANIA,
        Dopasowanie_DSpace,
        Odpowiednik_DSpace,
        Propozycja_Odpowiednika_DSpace,
    )
    from dspace_api.odpowiedniki import zastosuj_pewne

    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    r1 = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="R1")
    r2 = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="R2")
    _propozycja(d, r1, "11315/1", PEWNOSC.PEWNE)
    p2 = _propozycja(d, r2, "11315/2", PEWNOSC.PRAWDOPODOBNE)

    assert zastosuj_pewne(d) == 1

    odp = Odpowiednik_DSpace.objects.get()
    assert odp.rekord == r1
    assert odp.sposob == SPOSOB_DOPASOWANIA.DOI
    assert public_links_for_rec(r1) == [
        (uczelnia_dspace, "https://repo.example/handle/11315/1")
    ]
    # prawdopodobne czekają na decyzję redaktora
    p2.refresh_from_db()
    assert p2.decyzja == Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA
    assert public_links_for_rec(r2) == []


@pytest.mark.django_db
def test_zastosuj_prawdopodobna_odrzuca_pozostale_dla_rekordu(uczelnia_dspace):
    from dspace_api.models import (
        PEWNOSC,
        Dopasowanie_DSpace,
        Odpowiednik_DSpace,
        Propozycja_Odpowiednika_DSpace,
    )
    from dspace_api.odpowiedniki import KonfliktPropozycji, zastosuj_propozycje

    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    rec = baker.make("bpp.Wydawnictwo_Zwarte", tytul_oryginalny="R")
    a = _propozycja(d, rec, "11315/a", PEWNOSC.PRAWDOPODOBNE)
    b = _propozycja(d, rec, "11315/b", PEWNOSC.PRAWDOPODOBNE)

    with pytest.raises(KonfliktPropozycji):
        zastosuj_propozycje([a, b])
    assert not Odpowiednik_DSpace.objects.exists()

    assert zastosuj_propozycje([b]) == 1
    assert Odpowiednik_DSpace.objects.get().handle == "11315/b"
    a.refresh_from_db()
    assert a.decyzja == Propozycja_Odpowiednika_DSpace.DECYZJA.ODRZUCONO


# --- Admin ---------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_admin_uruchomienie_wyszukiwania_kolejkuje_zadanie(
    admin_client, uczelnia_dspace
):
    from dspace_api.models import Dopasowanie_DSpace

    with mock.patch("dspace_api.admin.wyszukaj_odpowiedniki_w_dspace.delay") as delay:
        res = admin_client.post(
            reverse("admin:dspace_api_dopasowanie_dspace_add"),
            {"uczelnia": uczelnia_dspace.pk},
        )
    assert res.status_code == 302, res.content.decode()[:2000]
    d = Dopasowanie_DSpace.objects.get()
    delay.assert_called_once_with(d.pk)


@pytest.mark.django_db
def test_admin_wyszukiwanie_wymaga_adresu_api(admin_client, fernet_key):
    from dspace_api.models import Dopasowanie_DSpace

    u = baker.make("bpp.Uczelnia")
    res = admin_client.post(
        reverse("admin:dspace_api_dopasowanie_dspace_add"), {"uczelnia": u.pk}
    )
    assert res.status_code == 200
    assert "Wpisz adres repozytorium DSpace uczelni w tym polu" in (
        res.content.decode()
    )
    assert not Dopasowanie_DSpace.objects.exists()


@pytest.mark.django_db
def test_admin_propozycje_lista_i_akcja_zastosuj(admin_client, uczelnia_dspace):
    from dspace_api.models import PEWNOSC, Dopasowanie_DSpace, Odpowiednik_DSpace

    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    rec = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Tytuł pracy")
    p = _propozycja(d, rec, "11315/7", PEWNOSC.PRAWDOPODOBNE)

    url = reverse("admin:dspace_api_propozycja_odpowiednika_dspace_changelist")
    res = admin_client.get(url)
    assert res.status_code == 200
    assert "Tytuł pracy" in res.content.decode()
    assert "https://repo.example/handle/11315/7" in res.content.decode()

    res = admin_client.post(
        url, {"action": "zastosuj_action", "_selected_action": [p.pk]}
    )
    assert res.status_code == 302
    assert Odpowiednik_DSpace.objects.get().handle == "11315/7"

    res = admin_client.get(reverse("admin:dspace_api_dopasowanie_dspace_changelist"))
    assert res.status_code == 200
    res = admin_client.get(reverse("admin:dspace_api_odpowiednik_dspace_changelist"))
    assert res.status_code == 200
    assert "11315/7" in res.content.decode()


@pytest.mark.django_db
def test_admin_formularze_tylko_do_odczytu_renderuja_sie(admin_client, uczelnia_dspace):
    from dspace_api.models import PEWNOSC, Dopasowanie_DSpace, Odpowiednik_DSpace

    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    rec = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Tytuł X")
    p = _propozycja(d, rec, "11315/8", PEWNOSC.PEWNE)
    odp = Odpowiednik_DSpace.objects.create(
        rekord=rec, uczelnia=uczelnia_dspace, handle="11315/8"
    )

    for url in (
        reverse("admin:dspace_api_dopasowanie_dspace_change", args=[d.pk]),
        reverse("admin:dspace_api_dopasowanie_dspace_add"),
        reverse("admin:dspace_api_propozycja_odpowiednika_dspace_change", args=[p.pk]),
        reverse("admin:dspace_api_odpowiednik_dspace_change", args=[odp.pk]),
    ):
        res = admin_client.get(url)
        assert res.status_code == 200, url
