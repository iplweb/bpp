from unittest import mock

import pytest
from django.core.exceptions import ValidationError
from model_bakery import baker

WLASCICIELSKA = "66666666-6666-6666-6666-666666666666"
ANGIELSKIE = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
STARE = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
ITEM = "77777777-7777-7777-7777-777777777777"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def uczelnia_dspace(fernet_key):
    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    return u


@pytest.fixture
def jezyki(db):
    from bpp.models import Jezyk

    en = Jezyk.objects.filter(skrot="en").first() or baker.make(
        "bpp.Jezyk", skrot="en", nazwa="angielski-t"
    )
    pl = Jezyk.objects.filter(skrot="pl").first() or baker.make(
        "bpp.Jezyk", skrot="pl", nazwa="polski-t"
    )
    return en, pl


@pytest.fixture
def artykul(uczelnia_dspace, jezyki):
    from dspace_api.models import Mapowanie_DSpace

    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="Paper",
        rok=2024,
        charakter_formalny=charakter,
        jezyk=jezyki[0],
    )
    j = baker.make("bpp.Jednostka", uczelnia=uczelnia_dspace)
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace,
        charakter_formalny=charakter,
        collection_uuid=WLASCICIELSKA,
    )
    return rec


def _regula(uczelnia, zapytanie, kolekcja, **kw):
    from dspace_api.models import Regula_Kolekcji_DSpace

    return Regula_Kolekcji_DSpace.objects.create(
        uczelnia=uczelnia,
        nazwa=kw.pop("nazwa", "Prace po angielsku"),
        zapytanie=zapytanie,
        collection_uuid=kolekcja,
        **kw,
    )


def _eksportuj(rec, mapped=(), owning=WLASCICIELSKA):
    from dspace_api.eksport import eksportuj_rekord

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (ITEM, "11089/1")
        client.get_mapped_collections.return_value = set(mapped)
        client.get_owning_collection.return_value = owning
        wyniki = eksportuj_rekord(rec)
    return wyniki, client


def _sent(rec, uczelnia):
    from dspace_api.models import SentToDSpace

    return SentToDSpace.objects.get_for_rec(rec, uczelnia)


# --- Reguły i dopasowanie ----------------------------------------------------


@pytest.mark.django_db
def test_regula_po_jezyku_dopasowuje(artykul, uczelnia_dspace, jezyki):
    from dspace_api.reguly import kolekcje_z_regul

    _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    _regula(uczelnia_dspace, 'jezyk.skrot = "pl"', STARE, nazwa="Polskie")
    _regula(uczelnia_dspace, "rok > 1900", STARE, nazwa="Nieaktywna", aktywna=False)

    docelowe, nieustalone = kolekcje_z_regul(artykul, uczelnia_dspace)
    assert docelowe == {ANGIELSKIE}
    assert nieustalone == set()


@pytest.mark.django_db
def test_kolekcja_wlascicielska_nie_jest_mapowana(artykul, uczelnia_dspace):
    from dspace_api.reguly import kolekcje_z_regul

    _regula(uczelnia_dspace, "rok = 2024", WLASCICIELSKA)
    docelowe, _ = kolekcje_z_regul(artykul, uczelnia_dspace, WLASCICIELSKA)
    assert docelowe == set()


@pytest.mark.django_db
def test_regula_innej_uczelni_nie_dziala(artykul, uczelnia_dspace):
    from dspace_api.reguly import kolekcje_z_regul

    inna = baker.make("bpp.Uczelnia")
    _regula(inna, "rok = 2024", ANGIELSKIE)
    assert kolekcje_z_regul(artykul, uczelnia_dspace)[0] == set()


@pytest.mark.django_db
def test_walidacja_zapytania_przy_zapisie(uczelnia_dspace):
    from dspace_api.models import Regula_Kolekcji_DSpace

    r = Regula_Kolekcji_DSpace(
        uczelnia=uczelnia_dspace,
        nazwa="x",
        zapytanie="nie_ma_takiego_pola = 1",
        collection_uuid=ANGIELSKIE,
    )
    with pytest.raises(ValidationError) as e:
        r.full_clean()
    assert "zapytanie" in e.value.message_dict

    r.zapytanie = 'jezyk.skrot = "en" and rok >= 2020'
    r.full_clean()


@pytest.mark.django_db
def test_policz_rekordy(artykul, jezyki):
    from dspace_api.reguly import policz_rekordy

    assert policz_rekordy('jezyk.skrot = "en" and tytul_oryginalny = "Paper"') == 1
    assert policz_rekordy('jezyk.skrot = "pl" and tytul_oryginalny = "Paper"') == 0


# --- Eksport: synchronizacja kolekcji zmapowanych ---------------------------


@pytest.mark.django_db
def test_eksport_nowego_mapuje_do_kolekcji_z_reguly(artykul, uczelnia_dspace):
    _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)

    wyniki, client = _eksportuj(artykul)

    assert wyniki[0]["status"] == "wyslano"
    client.create_item.assert_called_once()
    assert client.create_item.call_args.args[0] == mock.ANY  # właścicielska
    assert str(client.create_item.call_args.args[0]) == WLASCICIELSKA
    client.map_collection.assert_called_once_with(ITEM, ANGIELSKIE)
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {ANGIELSKIE: "bpp"}


@pytest.mark.django_db
def test_bez_regul_nie_dotyka_kolekcji(artykul, uczelnia_dspace):
    wyniki, client = _eksportuj(artykul)
    assert wyniki[0]["status"] == "wyslano"
    client.get_mapped_collections.assert_not_called()
    client.map_collection.assert_not_called()
    client.unmap_collection.assert_not_called()


@pytest.mark.django_db
def test_regula_przestala_pasowac_odmapowuje_tylko_dodane_przez_bpp(
    artykul, uczelnia_dspace
):
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    _eksportuj(artykul)
    sent = _sent(artykul, uczelnia_dspace)
    # Kolekcja zmapowana ręcznie, którą BPP tylko zapamiętał jako obcą.
    sent.mapped_collections = {ANGIELSKIE: "bpp", STARE: "obca"}
    sent.save()

    regula.zapytanie = 'jezyk.skrot = "pl"'
    regula.save()

    wyniki, client = _eksportuj(artykul)
    assert wyniki[0]["status"] == "zaktualizowano"
    client.unmap_collection.assert_called_once_with(ITEM, ANGIELSKIE)
    client.map_collection.assert_not_called()
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {}


@pytest.mark.django_db
def test_kolekcja_juz_zmapowana_recznie_nie_jest_przejmowana(artykul, uczelnia_dspace):
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    wyniki, client = _eksportuj(artykul, mapped={ANGIELSKIE})
    client.map_collection.assert_not_called()
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {ANGIELSKIE: "obca"}

    # Reguła przestaje pasować — ręcznego mapowania BPP nie usuwa.
    regula.aktywna = False
    regula.save()
    wyniki, client = _eksportuj(artykul)
    client.unmap_collection.assert_not_called()
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {}


@pytest.mark.django_db
def test_zmiana_regul_przy_tych_samych_metadanych_wymusza_synchronizacje(
    artykul, uczelnia_dspace
):
    wyniki, _ = _eksportuj(artykul)
    assert wyniki[0]["status"] == "wyslano"
    wyniki, _ = _eksportuj(artykul)
    assert wyniki[0]["status"] == "bez_zmian"

    _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    wyniki, client = _eksportuj(artykul)
    assert wyniki[0]["status"] == "zaktualizowano"
    client.map_collection.assert_called_once_with(ITEM, ANGIELSKIE)

    wyniki, _ = _eksportuj(artykul)
    assert wyniki[0]["status"] == "bez_zmian"


@pytest.mark.django_db
def test_zepsuta_regula_nie_odmapowuje(artykul, uczelnia_dspace):
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    _eksportuj(artykul)

    # Zapytanie, które przestało być poprawne (np. po zmianie schematu) —
    # zapisane z pominięciem walidacji.
    type(regula).objects.filter(pk=regula.pk).update(zapytanie="nie_ma_pola = 1")
    wyniki, client = _eksportuj(artykul)
    client.unmap_collection.assert_not_called()
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {ANGIELSKIE: "bpp"}


@pytest.mark.django_db
def test_blad_mapowania_zapamietuje_stan_czesciowy(artykul, uczelnia_dspace):
    from dspace_api.client import DSpaceApiError
    from dspace_api.eksport import eksportuj_rekord

    _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE, nazwa="a")
    _regula(uczelnia_dspace, "rok = 2024", STARE, nazwa="b")

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (ITEM, "11089/1")
        client.get_mapped_collections.return_value = set()
        client.get_owning_collection.return_value = WLASCICIELSKA
        # sorted(): najpierw ANGIELSKIE (aaaa…), potem STARE (bbbb…)
        client.map_collection.side_effect = [None, DSpaceApiError("422")]
        wyniki = eksportuj_rekord(artykul)

    assert wyniki[0]["status"] == "blad"
    sent = _sent(artykul, uczelnia_dspace)
    assert not sent.submitted_successfully
    assert sent.mapped_collections == {ANGIELSKIE: "bpp"}


# --- Klient ------------------------------------------------------------------


class _Odp:
    def __init__(self, dane=None, status=200):
        self._dane = dane or {}
        self.status_code = status
        self.text = ""

    def json(self):
        return self._dane


@pytest.mark.django_db
def test_klient_mapped_collections(uczelnia_dspace):
    from dspace_api.client import DSpaceApiError, DSpaceClient

    klient = DSpaceClient(uczelnia_dspace)
    api = "https://repo/server/api"
    with (
        mock.patch.object(
            klient._raw, "api_post_uri", return_value=_Odp(status=204)
        ) as post,
        mock.patch.object(
            klient._raw, "api_delete", return_value=_Odp(status=204)
        ) as d,
    ):
        klient.map_collection(ITEM, ANGIELSKIE)
        klient.unmap_collection(ITEM, ANGIELSKIE)
    assert post.call_args.args == (
        f"{api}/core/items/{ITEM}/mappedCollections",
        None,
        f"{api}/core/collections/{ANGIELSKIE}",
    )
    assert d.call_args.args[0] == (
        f"{api}/core/items/{ITEM}/mappedCollections/{ANGIELSKIE}"
    )

    with mock.patch.object(klient._raw, "api_post_uri", return_value=_Odp(status=422)):
        with pytest.raises(DSpaceApiError):
            klient.map_collection(ITEM, WLASCICIELSKA)

    strony = [
        _Odp(
            {
                "_embedded": {"mappedCollections": [{"uuid": ANGIELSKIE}]},
                "_links": {"next": {"href": "https://repo/n"}},
            }
        ),
        _Odp({"_embedded": {"mappedCollections": [{"uuid": STARE}]}}),
    ]
    with mock.patch.object(klient._raw, "api_get", side_effect=strony):
        assert klient.get_mapped_collections(ITEM) == {ANGIELSKIE, STARE}

    with mock.patch.object(
        klient._raw, "api_get", return_value=_Odp({"uuid": WLASCICIELSKA})
    ):
        assert klient.get_owning_collection(ITEM) == WLASCICIELSKA


# --- Admin ---------------------------------------------------------------------


@pytest.mark.django_db
def test_admin_regula_podglad_liczby_rekordow(artykul, uczelnia_dspace, admin_client):
    from django.urls import reverse

    r = _regula(
        uczelnia_dspace, 'jezyk.skrot = "en" and tytul_oryginalny = "Paper"', ANGIELSKIE
    )
    resp = admin_client.get(
        reverse("admin:dspace_api_regula_kolekcji_dspace_change", args=[r.pk])
    )
    tresc = resp.content.decode()
    assert resp.status_code == 200
    assert "Pasujące rekordy" in tresc
    assert "1 — " in tresc
    assert "dspace-collection-picker" in tresc

    lista = admin_client.get(
        reverse("admin:dspace_api_regula_kolekcji_dspace_changelist")
    )
    assert lista.status_code == 200


@pytest.mark.django_db
def test_admin_regula_zle_zapytanie_blad_formularza(uczelnia_dspace, admin_client):
    from django.urls import reverse

    from dspace_api.models import Regula_Kolekcji_DSpace

    resp = admin_client.post(
        reverse("admin:dspace_api_regula_kolekcji_dspace_add"),
        {
            "uczelnia": uczelnia_dspace.pk,
            "nazwa": "zła",
            "zapytanie": "nie_ma_pola = 1",
            "collection_uuid": ANGIELSKIE,
            "kolejnosc": 0,
            "aktywna": "on",
        },
    )
    assert resp.status_code == 200
    assert "Niepoprawne zapytanie" in resp.content.decode()
    assert not Regula_Kolekcji_DSpace.objects.exists()
