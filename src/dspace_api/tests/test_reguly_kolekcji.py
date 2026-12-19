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
    from dspace_api.models import SentToDSpace

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (ITEM, "11089/1")
        # w DSpace jest to, co BPP wysłało (nikt nie zmieniał itemu)
        wyslane = SentToDSpace.objects.filter(object_id=rec.pk).first()
        client.pobierz_item.return_value = {
            "metadata": wyslane.data_sent if wyslane else {}
        }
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
    assert wyniki[0]["kolekcje"] == [WLASCICIELSKA, ANGIELSKIE]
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


# --- „Zastosuj do wysłanych rekordów” -----------------------------------------


def _przelicz(przeliczenie, mapped=(), map_side_effect=None):
    from dspace_api.tasks import przelicz_kolekcje_wyslanych

    with mock.patch("dspace_api.client.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.get_mapped_collections.return_value = set(mapped)
        client.get_owning_collection.return_value = WLASCICIELSKA
        if map_side_effect is not None:
            client.map_collection.side_effect = map_side_effect
        przelicz_kolekcje_wyslanych(przeliczenie.pk)
    przeliczenie.refresh_from_db()
    return client


def _nowe_przeliczenie(uczelnia, reguly=()):
    from dspace_api.models import Przeliczenie_Kolekcji_DSpace

    return Przeliczenie_Kolekcji_DSpace.objects.create(
        uczelnia=uczelnia, reguly=[r.pk for r in reguly]
    )


@pytest.mark.django_db
def test_przeliczenie_dodaje_bez_wysylki_metadanych(artykul, uczelnia_dspace):
    _eksportuj(artykul)  # wysłany zanim powstała reguła
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)

    p = _nowe_przeliczenie(uczelnia_dspace, [regula])
    client = _przelicz(p)

    client.map_collection.assert_called_once_with(ITEM, ANGIELSKIE)
    client.patch_item.assert_not_called()
    client.create_item.assert_not_called()
    assert (p.status, p.do_przeliczenia, p.przeliczono) == ("zakonczone", 1, 1)
    assert (p.dodano, p.usunieto, p.bledy) == (1, 0, 0)
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {ANGIELSKIE: "bpp"}


@pytest.mark.django_db
def test_przeliczenie_wylaczonej_reguly_odmapowuje(artykul, uczelnia_dspace):
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    _eksportuj(artykul)
    regula.aktywna = False
    regula.save()

    # Rekord już nie pasuje do aktywnej reguły, ale jest przypięty do jej
    # kolekcji — więc wchodzi w zakres i przypięcie jest zdejmowane.
    p = _nowe_przeliczenie(uczelnia_dspace, [regula])
    client = _przelicz(p)

    client.unmap_collection.assert_called_once_with(ITEM, ANGIELSKIE)
    assert (p.dodano, p.usunieto) == (0, 1)
    assert _sent(artykul, uczelnia_dspace).mapped_collections == {}


@pytest.mark.django_db
def test_przeliczenie_wszystkich_odkreca_usunieta_regule(artykul, uczelnia_dspace):
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    _eksportuj(artykul)
    regula.delete()

    p = _nowe_przeliczenie(uczelnia_dspace)  # bez reguł = wszystkie wysłane
    client = _przelicz(p)

    client.unmap_collection.assert_called_once_with(ITEM, ANGIELSKIE)
    assert p.usunieto == 1


@pytest.mark.django_db
def test_przeliczenie_nie_rusza_recznych_i_innych_regul(artykul, uczelnia_dspace):
    a = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE, nazwa="a")
    _regula(uczelnia_dspace, "rok = 2024", STARE, nazwa="b")
    _eksportuj(artykul)
    sent = _sent(artykul, uczelnia_dspace)
    assert sent.mapped_collections == {ANGIELSKIE: "bpp", STARE: "bpp"}

    # Przeliczenie tylko reguły „a” liczy WSZYSTKIE reguły uczelni — kolekcja
    # reguły „b” zostaje.
    p = _nowe_przeliczenie(uczelnia_dspace, [a])
    client = _przelicz(p)
    client.unmap_collection.assert_not_called()
    client.map_collection.assert_not_called()
    assert (p.dodano, p.usunieto) == (0, 0)


@pytest.mark.django_db
def test_przeliczenie_blad_rekordu_liczony_i_nie_przerywa(
    artykul, uczelnia_dspace, jezyki
):
    from dspace_api.client import DSpaceApiError
    from dspace_api.models import SentToDSpace

    regula = _regula(uczelnia_dspace, "rok = 2024", ANGIELSKIE)
    drugi = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="Drugi",
        rok=2024,
        charakter_formalny=artykul.charakter_formalny,
        jezyk=jezyki[0],
    )
    for rec, uuid in ((artykul, ITEM), (drugi, STARE)):
        SentToDSpace.objects.create(
            object=rec,
            uczelnia=uczelnia_dspace,
            dspace_uuid=uuid,
            data_sent={},
            submitted_successfully=True,
        )

    p = _nowe_przeliczenie(uczelnia_dspace, [regula])
    _przelicz(p, map_side_effect=[DSpaceApiError("HTTP 403"), None])

    assert p.status == "zakonczone"
    assert (p.przeliczono, p.dodano, p.bledy) == (2, 1, 1)
    assert "HTTP 403" in p.blad


@pytest.mark.django_db
def test_przeliczenie_blad_logowania_konczy_przebieg_bledem(artykul, uczelnia_dspace):
    from dspace_api.client import DSpaceAuthError
    from dspace_api.tasks import przelicz_kolekcje_wyslanych

    _eksportuj(artykul)
    p = _nowe_przeliczenie(uczelnia_dspace)
    with mock.patch("dspace_api.client.DSpaceClient") as ClientCls:
        ClientCls.return_value.authenticate.side_effect = DSpaceAuthError("x")
        with pytest.raises(DSpaceAuthError):
            przelicz_kolekcje_wyslanych(p.pk)
    p.refresh_from_db()
    assert p.status == "blad"


@pytest.mark.django_db
def test_admin_przelicz_potwierdzenie_i_uruchomienie(
    artykul, uczelnia_dspace, admin_client, django_capture_on_commit_callbacks
):
    from django.urls import reverse

    from dspace_api.models import Przeliczenie_Kolekcji_DSpace

    _eksportuj(artykul)
    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    url = reverse("admin:dspace_api_regula_kolekcji_dspace_przelicz")

    # przycisk na stronie reguły
    strona = admin_client.get(
        reverse("admin:dspace_api_regula_kolekcji_dspace_change", args=[regula.pk])
    )
    assert f"{url}?regula={regula.pk}" in strona.content.decode()

    # GET = tylko strona pośrednia z liczbą rekordów, nic nie uruchamia
    r = admin_client.get(url, {"regula": regula.pk})
    tresc = r.content.decode()
    assert r.status_code == 200
    assert "<strong>1</strong> do przeliczenia" in tresc
    assert not Przeliczenie_Kolekcji_DSpace.objects.exists()

    with (
        mock.patch("dspace_api.admin.przelicz_kolekcje_wyslanych") as task,
        django_capture_on_commit_callbacks(execute=True),
    ):
        r = admin_client.post(url, {"regula": regula.pk, "potwierdz": "1"})
    assert r.status_code == 302
    p = Przeliczenie_Kolekcji_DSpace.objects.get()
    assert p.reguly == [regula.pk]
    task.delay.assert_called_once_with(p.pk)

    assert admin_client.get(r["Location"]).status_code == 200


@pytest.mark.django_db
def test_admin_przelicz_wszystkie_wybor_uczelni_i_akcja(
    artykul, uczelnia_dspace, admin_client
):
    from django.urls import reverse

    url = reverse("admin:dspace_api_regula_kolekcji_dspace_przelicz")
    r = admin_client.get(url)
    assert 'name="uczelnia"' in r.content.decode()
    r = admin_client.get(url, {"uczelnia": uczelnia_dspace.pk})
    assert "wszystkie rekordy wysłane do DSpace" in r.content.decode()

    regula = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    r = admin_client.post(
        reverse("admin:dspace_api_regula_kolekcji_dspace_changelist"),
        {"action": "przelicz_action", "_selected_action": [regula.pk]},
    )
    assert r.status_code == 302
    assert r["Location"] == f"{url}?regula={regula.pk}"


@pytest.mark.django_db
def test_admin_przelicz_bez_uprawnien(uczelnia_dspace, client, django_user_model):
    from django.urls import reverse

    user = django_user_model.objects.create_user(
        username="redaktor2", password="x" + "y", is_staff=True
    )
    client.force_login(user)
    r = client.get(reverse("admin:dspace_api_regula_kolekcji_dspace_przelicz"))
    assert r.status_code == 403


@pytest.mark.django_db
def test_reguly_na_zakladce_dspace_uczelni(uczelnia_dspace, admin_client):
    """Zakładka „DSpace” formularza uczelni pokazuje reguły kolekcji z
    przyciskami „Przejdź” do reguły i do listy reguł tej uczelni."""
    from django.urls import reverse

    r = _regula(uczelnia_dspace, 'jezyk.skrot = "en"', ANGIELSKIE)
    tresc = admin_client.get(
        reverse("admin:bpp_uczelnia_change", args=[uczelnia_dspace.pk])
    ).content.decode()
    assert "Reguły kolekcji DSpace" in tresc
    assert r.nazwa in tresc
    zmien = reverse("admin:dspace_api_regula_kolekcji_dspace_change", args=[r.pk])
    assert f'href="{zmien}">Przejdź</a>' in tresc
    lista = reverse("admin:dspace_api_regula_kolekcji_dspace_changelist")
    assert f"{lista}?uczelnia__id__exact={uczelnia_dspace.pk}" in tresc
