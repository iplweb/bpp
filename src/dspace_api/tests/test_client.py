from unittest import mock

import pytest
from model_bakery import baker


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.mark.django_db
def test_client_authenticate_uzywa_pol_uczelni(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.dspace_api_username = "api@x"
    u.dspace_api_password = "haslo"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.authenticate.return_value = True

        client = DSpaceClient(u)
        assert client.authenticate() is True

        RawCls.assert_called_once_with(
            api_endpoint="https://repo.x/server/api",
            username="api@x",
            password="haslo",
        )


@pytest.mark.django_db
def test_client_create_item_zwraca_uuid_i_handle(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with (
        mock.patch("dspace_api.client.RawDSpaceClient") as RawCls,
        mock.patch("dspace_api.client.Item") as ItemCls,
    ):
        raw = RawCls.return_value
        created = mock.Mock()
        created.uuid = "44444444-4444-4444-4444-444444444444"
        created.handle = "11089/123"
        raw.create_item.return_value = created

        client = DSpaceClient(u)
        uuid, handle = client.create_item(
            "55555555-5555-5555-5555-555555555555",
            {"dc.title": [{"value": "T"}]},
        )
        assert uuid == "44444444-4444-4444-4444-444444444444"
        assert handle == "11089/123"
        ItemCls.assert_called_once()
        raw.create_item.assert_called_once()


@pytest.mark.django_db
def test_client_create_item_bez_handle_zwraca_pusty(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with (
        mock.patch("dspace_api.client.RawDSpaceClient") as RawCls,
        mock.patch("dspace_api.client.Item"),
    ):
        raw = RawCls.return_value
        created = mock.Mock(spec=["uuid"])  # brak atrybutu .handle
        created.uuid = "44444444-4444-4444-4444-444444444444"
        raw.create_item.return_value = created

        client = DSpaceClient(u)
        uuid, handle = client.create_item("col", {})
        assert uuid == "44444444-4444-4444-4444-444444444444"
        assert handle == ""


@pytest.mark.django_db
def test_client_create_item_blad_dspace_rzuca_wyjatek(fernet_key):
    """Biblioteka połyka HTTP 500 z DSpace i zwraca pusty Item — nie wolno
    wtedy iść dalej z UUID ``None`` (żądania pod /items/None/…)."""
    from dspace_api.client import DSpaceApiError, DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with (
        mock.patch("dspace_api.client.RawDSpaceClient") as RawCls,
        mock.patch("dspace_api.client.Item"),
    ):
        created = mock.Mock()
        created.uuid = None
        RawCls.return_value.create_item.return_value = created

        with pytest.raises(DSpaceApiError, match="nie utworzył rekordu"):
            DSpaceClient(u).create_item("col", {})


@pytest.mark.django_db
def test_client_fetch_handle(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        item = mock.Mock()
        item.handle = "11089/999"
        raw.get_item.return_value = item

        client = DSpaceClient(u)
        assert client.fetch_handle("uuid-1") == "11089/999"
        raw.get_item.assert_called_once_with("uuid-1")


@pytest.mark.django_db
def test_client_fetch_collections(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.session = mock.Mock()
        raw.authenticate.return_value = True
        c1 = mock.Mock()
        c1.uuid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        c1.name = "Artykuły"
        c2 = mock.Mock()
        c2.uuid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        c2.name = "Monografie"
        raw.get_collections_iter.return_value = [c1, c2]

        client = DSpaceClient(u)
        kolekcje = client.fetch_collections(timeout=2)

        assert kolekcje == [
            {"uuid": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "name": "Artykuły"},
            {"uuid": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb", "name": "Monografie"},
        ]
        raw.authenticate.assert_called_once()


@pytest.mark.django_db
@pytest.mark.parametrize("status", [204, 404])
def test_client_delete_bitstream_wysyla_delete_na_adres_bitstreamu(fernet_key, status):
    """DELETE na /core/bitstreams/{uuid}; 404 (już go nie ma) to też sukces.
    Wcześniej wołane było ``delete_dso(uuid)``, które dla napisu nic nie
    usuwa — plik zostawał publiczny w DSpace."""
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api/"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.api_delete.return_value = mock.Mock(status_code=status, text="")
        DSpaceClient(u).delete_bitstream("bs-uuid-1")

    raw.api_delete.assert_called_once_with(
        "https://repo.x/server/api/core/bitstreams/bs-uuid-1", None
    )
    raw.delete_dso.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status,wyjatek", [(500, "DSpaceApiError"), (403, "DSpaceBrakDostepu")]
)
def test_client_delete_bitstream_blad_http_rzuca(fernet_key, status, wyjatek):
    from dspace_api import client as modul
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.api_delete.return_value = mock.Mock(status_code=status, text="błąd")
        with pytest.raises(getattr(modul, wyjatek)):
            DSpaceClient(u).delete_bitstream("bs-uuid-1")


def _odpowiedz_bundli(*bundle):
    return mock.Mock(
        status_code=200,
        json=lambda: {"_embedded": {"bundles": list(bundle)}, "_links": {}},
    )


@pytest.mark.django_db
def test_client_ensure_bundle_uzywa_istniejacego(fernet_key):
    """Istniejący bundle ORIGINAL jest używany ponownie — bez tworzenia
    kolejnego przy każdej aktualizacji."""
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.api_get.return_value = _odpowiedz_bundli(
            {"uuid": "b-licencja", "name": "LICENSE", "type": "bundle"},
            {"uuid": "b-original", "name": "ORIGINAL", "type": "bundle"},
        )
        bundle = DSpaceClient(u).ensure_bundle("item-1")

    assert raw.api_get.call_args.args[0] == (
        "https://repo.x/server/api/core/items/item-1/bundles"
    )
    assert (bundle.uuid, bundle.name) == ("b-original", "ORIGINAL")
    raw.create_bundle.assert_not_called()


@pytest.mark.django_db
def test_client_ensure_bundle_tworzy_brakujacy_z_obiektem_z_uuid(fernet_key):
    """Biblioteka w ``create_bundle`` czyta ``parent.uuid`` — przekazanie
    napisu kończyło się AttributeError przy każdym pliku."""
    from dspace_api.client import DSpaceApiError, DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.api_get.return_value = _odpowiedz_bundli()
        raw.create_bundle.return_value = mock.Mock(uuid="b-nowy", name="ORIGINAL")
        bundle = DSpaceClient(u).ensure_bundle("item-1")

        assert bundle.uuid == "b-nowy"
        parent = raw.create_bundle.call_args.kwargs["parent"]
        assert parent.uuid == "item-1"
        assert raw.create_bundle.call_args.kwargs["name"] == "ORIGINAL"

        raw.create_bundle.return_value = mock.Mock(uuid=None)
        with pytest.raises(DSpaceApiError):
            DSpaceClient(u).ensure_bundle("item-1")


@pytest.mark.django_db
def test_client_create_bitstream_bez_odpowiedzi_rzuca(fernet_key, tmp_path):
    """Biblioteka przy HTTP innym niż 200/201 zwraca None — to ma być błąd,
    nie „wgrany plik” z UUID None."""
    from dspace_api.client import DSpaceApiError, DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()
    plik = tmp_path / "a.pdf"
    plik.write_bytes(b"%PDF a")
    element = mock.Mock(nazwa_pliku="a.pdf")
    element.plik.path = str(plik)

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.create_bitstream.return_value = None
        with pytest.raises(DSpaceApiError):
            DSpaceClient(u).create_bitstream("bundle-1", element)

        raw.create_bitstream.return_value = mock.Mock(uuid="bs-uuid-1")
        assert DSpaceClient(u).create_bitstream("bundle-1", element) == "bs-uuid-1"


@pytest.mark.django_db
@pytest.mark.parametrize("status", [200, 500])
def test_client_patch_item_wysyla_put_i_sprawdza_status(fernet_key, status):
    """Aktualizacja itemu: GET, podmiana metadanych, PUT; błąd HTTP nie może
    przejść po cichu (wcześniej biblioteka tylko logowała i nic nie wysyłała,
    a eksport raportował „zaktualizowano”)."""
    from dspace_api.client import DSpaceApiError, DSpaceClient

    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.x/server/api"
    u.save()

    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        raw = RawCls.return_value
        raw.API_ENDPOINT = "https://repo.x/server/api"
        raw.api_get.return_value = mock.Mock(
            status_code=200,
            json=lambda: {
                "uuid": "u1",
                "lastModified": "x",
                "_links": {},
                "metadata": {
                    "dc.title": [{"value": "Stary"}],
                    "dc.description.abstract": [{"value": "Skasowane w BPP"}],
                    "dc.description": [{"value": "Ręcznie w DSpace"}],
                    "dc.identifier.uri": [{"value": "https://repo.x/handle/1/2"}],
                },
            },
        )
        raw.api_put.return_value = mock.Mock(status_code=status, text="blad")
        client = DSpaceClient(u)
        nowe = {"dc.title": [{"value": "Nowy"}]}
        zarzadzane = {"dc.title", "dc.description.abstract"}
        if status == 500:
            with pytest.raises(DSpaceApiError):
                client.patch_item("u1", nowe, zarzadzane=zarzadzane)
            return
        client.patch_item("u1", nowe, zarzadzane=zarzadzane)

    (url,) = raw.api_put.call_args.args
    assert url == "https://repo.x/server/api/core/items/u1"
    wyslane = raw.api_put.call_args.kwargs["json"]
    assert wyslane["metadata"]["dc.title"] == [{"value": "Nowy"}]
    assert wyslane["metadata"]["dc.identifier.uri"]
    # pole zarządzane przez BPP, którego rekord już nie ma — czyszczone;
    # pole spoza mapowania BPP — zostaje
    assert "dc.description.abstract" not in wyslane["metadata"]
    assert wyslane["metadata"]["dc.description"] == [{"value": "Ręcznie w DSpace"}]
    assert "lastModified" not in wyslane and "_links" not in wyslane
