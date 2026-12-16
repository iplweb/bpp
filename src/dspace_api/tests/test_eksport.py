from unittest import mock

import pytest
from model_bakery import baker


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.mark.django_db
def test_wachlarz_jedna_skonfigurowana_druga_nie(fernet_key):
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace

    u1 = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u1.dspace_api_endpoint = "https://repo1/server/api"
    u1.save()
    u2 = baker.make("bpp.Uczelnia", dspace_aktywny=False)  # nieaktywna

    j1 = baker.make("bpp.Jednostka", uczelnia=u1)
    j2 = baker.make("bpp.Jednostka", uczelnia=u2)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j1, kolejnosc=0)
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j2, kolejnosc=1)

    Mapowanie_DSpace.objects.create(
        uczelnia=u1,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "77777777-7777-7777-7777-777777777777",
            "11089/77",
        )

        wyniki = eksportuj_rekord(rec)

    by_uczelnia = {w["uczelnia"]: w for w in wyniki}
    assert by_uczelnia[u1]["status"] == "wyslano"
    assert by_uczelnia[u2]["status"] == "pominieto"


@pytest.mark.django_db
def test_brak_mapowania_pomija_z_powodem(fernet_key):
    from dspace_api.eksport import eksportuj_rekord

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    rec = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="T", rok=2024)
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)

    wyniki = eksportuj_rekord(rec)
    assert wyniki[0]["status"] == "pominieto"
    assert "mapowani" in wyniki[0]["powod"].lower()


@pytest.mark.django_db
def test_reconcile_usuwa_bitstream_skasowanego_pliku(fernet_key):
    """Plik był wysłany; po soft-delete i re-wysyłce bitstream kasowany w DSpace."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.const import TRYB_DOSTEPU
    from bpp.models import Element_Repozytorium
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace, SentToDSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )
    el = Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="a.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("a.pdf", b"%PDF a"),
    )

    # 1. pierwsza wysyłka — plik wgrany
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "11111111-1111-1111-1111-111111111111",
            "11089/11",
        )
        client.ensure_bundle.return_value = "bundle-1"
        client.create_bitstream.return_value = "bs-uuid-1"
        eksportuj_rekord(rec)

    sent = SentToDSpace.objects.get_for_rec(rec, u)
    assert sent.bitstreams == {str(el.id): "bs-uuid-1"}

    # 2. soft-delete pliku + re-wysyłka — bitstream kasowany w DSpace
    el.delete()
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        # w DSpace jest to, co BPP wysłało (nikt nie zmieniał itemu)
        client.pobierz_item.return_value = {"metadata": sent.data_sent}
        client.create_item.return_value = (
            "11111111-1111-1111-1111-111111111111",
            "11089/11",
        )
        wyniki = eksportuj_rekord(rec)  # noqa: F841
        client.delete_bitstream.assert_called_once_with("bs-uuid-1")

    sent.refresh_from_db()
    assert sent.bitstreams == {}


@pytest.mark.django_db
def test_reconcile_wgrywa_nowy_plik(fernet_key):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.const import TRYB_DOSTEPU
    from bpp.models import Element_Repozytorium
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace, SentToDSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "11111111-1111-1111-1111-111111111111",
            "11089/11",
        )
        client.ensure_bundle.return_value = "bundle-1"
        client.create_bitstream.return_value = "bs-uuid-9"
        eksportuj_rekord(rec)  # bez plików → brak bitstreamów
    assert SentToDSpace.objects.get_for_rec(rec, u).bitstreams == {}

    el = Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="b.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("b.pdf", b"%PDF b"),
    )
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.pobierz_item.return_value = {
            "metadata": SentToDSpace.objects.get_for_rec(rec, u).data_sent
        }
        client.ensure_bundle.return_value = "bundle-1"
        client.create_bitstream.return_value = "bs-uuid-9"
        eksportuj_rekord(rec)  # re-wysyłka — nowy plik wgrany
        client.create_bitstream.assert_called_once()

    assert SentToDSpace.objects.get_for_rec(rec, u).bitstreams == {
        str(el.id): "bs-uuid-9"
    }


@pytest.mark.django_db
def test_reconcile_utrwala_mape_przy_czesciowej_awarii(fernet_key):
    """Gdy 2. upload padnie, 1. wgrany bitstream zostaje zapisany w mapie
    (nie zgubiony) — żeby następny sync go nie zdublował."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.const import TRYB_DOSTEPU
    from bpp.models import Element_Repozytorium
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace, SentToDSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )
    el1 = Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="a.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("a.pdf", b"%PDF a"),
    )
    Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="b.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("b.pdf", b"%PDF b"),
    )

    # create_bitstream: 1. plik OK, 2. rzuca
    def fake_create_bitstream(bundle, element):
        if element.pk == el1.pk:
            return "bs-uuid-1"
        raise RuntimeError("DSpace padło na drugim pliku")

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "11111111-1111-1111-1111-111111111111",
            "11089/11",
        )
        client.ensure_bundle.return_value = "bundle-1"
        client.create_bitstream.side_effect = fake_create_bitstream
        wyniki = eksportuj_rekord(rec)

    assert wyniki[0]["status"] == "blad"
    sent = SentToDSpace.objects.get_for_rec(rec, u)
    # KLUCZOWE: 1. wgrany bitstream JEST w mapie (nie zgubiony)
    assert sent.bitstreams == {str(el1.pk): "bs-uuid-1"}


@pytest.mark.django_db
def test_handle_zapisany_przy_create(fernet_key):
    """Przy pierwszej wysyłce handle z odpowiedzi create_item ląduje w bazie."""
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace, SentToDSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "11111111-1111-1111-1111-111111111111",
            "11089/555",
        )
        eksportuj_rekord(rec)
        client.fetch_handle.assert_not_called()  # handle przyszedł z create

    assert SentToDSpace.objects.get_for_rec(rec, u).dspace_handle == "11089/555"


@pytest.mark.django_db
def test_handle_backfill_przy_aktualizacji_starego_rekordu(fernet_key):
    """Rekord wysłany zanim zapisywaliśmy handle (puste) — przy aktualizacji
    handle jest doczytywany przez fetch_handle."""
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace, SentToDSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )
    # symuluj "stary" rekord: wysłany, ma uuid, ale puste handle
    SentToDSpace.objects.create_or_update_before_upload(rec, u, {"dc.title": []})
    SentToDSpace.objects.mark_as_successful(
        rec, u, dspace_uuid="11111111-1111-1111-1111-111111111111", dspace_handle=""
    )

    # zmiana danych → kolejna wysyłka pójdzie ścieżką update (patch_item)
    rec.tytul_oryginalny = "T2"
    rec.save()

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.fetch_handle.return_value = "11089/backfilled"
        eksportuj_rekord(rec)
        client.create_item.assert_not_called()  # to aktualizacja, nie create
        client.fetch_handle.assert_called_once()
        # dspace_uuid to pole UUIDField → arg jest obiektem UUID, nie stringiem
        assert (
            str(client.fetch_handle.call_args[0][0])
            == "11111111-1111-1111-1111-111111111111"
        )

    assert SentToDSpace.objects.get_for_rec(rec, u).dspace_handle == "11089/backfilled"


@pytest.mark.django_db
def test_eksport_patentu_do_kolekcji_z_mapowania(fernet_key):
    from bpp.models import Charakter_Formalny, Jezyk
    from bpp.models.patent import _Patent_PropertyCache
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace

    # Patent bierze charakter/język przez cache na poziomie modułu — wyczyść
    # go, żeby nie trzymał obiektów z innego testu.
    _Patent_PropertyCache.__dict__.pop("charakter_formalny", None)
    _Patent_PropertyCache.__dict__.pop("jezyk", None)
    charakter = Charakter_Formalny.objects.filter(skrot="PAT").first()
    if charakter is None:
        charakter = baker.make("bpp.Charakter_Formalny", skrot="PAT")
    if not Jezyk.objects.filter(nazwa__icontains="polski").exists():
        baker.make("bpp.Jezyk", nazwa="polski")

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    rec = baker.make(
        "bpp.Patent",
        tytul_oryginalny="Wynalazek",
        rok=2023,
        numer_prawa_wylacznego="PL999",
    )
    baker.make("bpp.Patent_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="88888888-8888-8888-8888-888888888888",
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "99999999-9999-9999-9999-999999999999",
            "11089/99",
        )
        wyniki = eksportuj_rekord(rec)

    _Patent_PropertyCache.__dict__.pop("charakter_formalny", None)
    _Patent_PropertyCache.__dict__.pop("jezyk", None)

    assert [w["status"] for w in wyniki] == ["wyslano"]
    args = client.create_item.call_args.args
    assert "88888888-8888-8888-8888-888888888888" in [str(a) for a in args]
    dc = next(a for a in args if isinstance(a, dict))
    assert dc["dc.type"][0]["value"] == "patent"
    assert dc["dc.identifier"][0]["value"] == "PL999"


def _rekord_z_mapowaniem():
    from dspace_api.models import Mapowanie_DSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )
    return rec, u


@pytest.mark.django_db
def test_blad_po_create_item_zapisuje_uuid_i_nie_dubluje_itemu(fernet_key):
    """create_item się udał, wgrywanie pliku padło: UUID i handle itemu muszą
    zostać zapisane, a następny eksport ma zaktualizować TEN SAM item
    (i dograć brakujący plik), nie tworzyć drugiego."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.const import TRYB_DOSTEPU
    from bpp.models import Element_Repozytorium
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec, u = _rekord_z_mapowaniem()
    el = Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="a.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("a.pdf", b"%PDF a"),
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "11111111-1111-1111-1111-111111111111",
            "11089/11",
        )
        client.ensure_bundle.return_value = "bundle-1"
        client.create_bitstream.side_effect = FileNotFoundError("brak pliku")
        wyniki = eksportuj_rekord(rec)

    assert wyniki[0]["status"] == "blad"
    sent = SentToDSpace.objects.get_for_rec(rec, u)
    assert not sent.submitted_successfully
    assert str(sent.dspace_uuid) == "11111111-1111-1111-1111-111111111111"
    assert sent.dspace_handle == "11089/11"
    assert sent.bitstreams == {}

    # Druga próba: aktualizacja istniejącego itemu, dograny plik.
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.pobierz_item.return_value = {"metadata": sent.data_sent}
        client.ensure_bundle.return_value = "bundle-1"
        client.create_bitstream.return_value = "bs-uuid-1"
        wyniki = eksportuj_rekord(rec)

        client.create_item.assert_not_called()
        client.patch_item.assert_called_once()
        assert str(client.patch_item.call_args.args[0]) == (
            "11111111-1111-1111-1111-111111111111"
        )
        client.create_bitstream.assert_called_once()

    assert wyniki[0]["status"] == "zaktualizowano"
    sent.refresh_from_db()
    assert sent.submitted_successfully
    assert str(sent.dspace_uuid) == "11111111-1111-1111-1111-111111111111"
    assert sent.bitstreams == {str(el.pk): "bs-uuid-1"}


@pytest.mark.django_db
def test_blad_kolekcji_po_create_item_zapisuje_uuid(fernet_key):
    """Błąd przy mapowaniu kolekcji z reguł (np. HTTP 422 — kolekcja nie
    istnieje) po utworzeniu itemu też nie może zgubić jego UUID."""
    from dspace_api.client import DSpaceApiError
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec, u = _rekord_z_mapowaniem()

    with (
        mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls,
        mock.patch(
            "dspace_api.eksport.synchronizuj_kolekcje",
            side_effect=DSpaceApiError("422 Unprocessable Entity"),
        ),
    ):
        client = ClientCls.return_value
        client.create_item.return_value = (
            "22222222-2222-2222-2222-222222222222",
            "11089/22",
        )
        wyniki = eksportuj_rekord(rec)

    assert wyniki[0]["status"] == "blad"
    sent = SentToDSpace.objects.get_for_rec(rec, u)
    assert str(sent.dspace_uuid) == "22222222-2222-2222-2222-222222222222"
    assert sent.dspace_handle == "11089/22"

    # Następny eksport — mimo niezmienionych danych nie „bez zmian”, tylko
    # aktualizacja tego samego itemu.
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.pobierz_item.return_value = {"metadata": sent.data_sent}
        wyniki = eksportuj_rekord(rec)
        client.create_item.assert_not_called()

    assert wyniki[0]["status"] == "zaktualizowano"


@pytest.mark.django_db
def test_blad_create_item_nie_zapisuje_uuid(fernet_key):
    """Gdy padł sam create_item, itemu w DSpace nie ma — UUID pusty,
    następna próba znów tworzy item."""
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec, u = _rekord_z_mapowaniem()

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.side_effect = RuntimeError("500 z DSpace")
        wyniki = eksportuj_rekord(rec)

    assert wyniki[0]["status"] == "blad"
    sent = SentToDSpace.objects.get_for_rec(rec, u)
    assert sent.dspace_uuid is None
    assert sent.dspace_handle == ""

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "33333333-3333-3333-3333-333333333333",
            "11089/33",
        )
        wyniki = eksportuj_rekord(rec)
        client.create_item.assert_called_once()

    assert wyniki[0]["status"] == "wyslano"


@pytest.mark.django_db
def test_odrzucony_plik_nie_trafia_do_mapy_i_jest_dograny(fernet_key):
    """DSpace odrzucił plik (biblioteka zwraca None): eksport kończy się
    błędem, plik nie trafia do mapy bitstreamów, następna próba go dogrywa."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.const import TRYB_DOSTEPU
    from bpp.models import Element_Repozytorium
    from dspace_api.client import DSpaceClient
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec, u = _rekord_z_mapowaniem()
    el = Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="a.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("a.pdf", b"%PDF a"),
    )
    # Prawdziwy DSpaceClient.create_bitstream, reszta rozmowy z DSpace
    # zamockowana.
    with (
        mock.patch("dspace_api.client.RawDSpaceClient") as RawCls,
        mock.patch.multiple(
            DSpaceClient,
            authenticate=mock.DEFAULT,
            create_item=mock.DEFAULT,
            ensure_bundle=mock.DEFAULT,
            pobierz_item=mock.DEFAULT,
            patch_item=mock.DEFAULT,
        ) as metody,
    ):
        raw = RawCls.return_value
        metody["create_item"].return_value = (
            "44444444-4444-4444-4444-444444444444",
            "11089/44",
        )
        metody["ensure_bundle"].return_value = "bundle-1"
        raw.create_bitstream.return_value = None
        wyniki = eksportuj_rekord(rec)

        assert wyniki[0]["status"] == "blad"
        sent = SentToDSpace.objects.get_for_rec(rec, u)
        assert sent.bitstreams == {}
        assert str(sent.dspace_uuid) == "44444444-4444-4444-4444-444444444444"

        metody["pobierz_item"].return_value = {"metadata": sent.data_sent}
        raw.create_bitstream.return_value = mock.Mock(uuid="bs-uuid-4")
        wyniki = eksportuj_rekord(rec)

        assert metody["create_item"].call_count == 1
    assert wyniki[0]["status"] == "zaktualizowano"
    sent.refresh_from_db()
    assert sent.bitstreams == {str(el.pk): "bs-uuid-4"}


@pytest.mark.django_db
def test_wpis_pliku_bez_uuid_jest_dogrywany(fernet_key):
    """Mapa ``{element_id: None}`` po starym, odrzuconym uploadzie: eksport
    nie może uznać rekordu za „bez zmian”, tylko dograć plik."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.const import TRYB_DOSTEPU
    from bpp.models import Element_Repozytorium
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec, u = _rekord_z_mapowaniem()
    el = Element_Repozytorium.objects.create(
        rekord=rec,
        rodzaj="pdf",
        nazwa_pliku="a.pdf",
        tryb_dostepu=TRYB_DOSTEPU.JAWNY.value,
        plik=SimpleUploadedFile("a.pdf", b"%PDF a"),
    )
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (
            "55555555-5555-5555-5555-555555555555",
            "11089/55",
        )
        client.create_bitstream.return_value = "bs-uuid-5"
        eksportuj_rekord(rec)

    sent = SentToDSpace.objects.get_for_rec(rec, u)
    assert sent.submitted_successfully
    sent.bitstreams = {str(el.pk): None}
    sent.save()

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.pobierz_item.return_value = {"metadata": sent.data_sent}
        client.create_bitstream.return_value = "bs-uuid-6"
        wyniki = eksportuj_rekord(rec)
        client.create_bitstream.assert_called_once()
        client.delete_bitstream.assert_not_called()

    assert wyniki[0]["status"] == "zaktualizowano"
    sent.refresh_from_db()
    assert sent.bitstreams == {str(el.pk): "bs-uuid-6"}
