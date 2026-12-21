"""Sesja klienta DSpace: tylko serwer uczelni, limit czasu, koniec stronicowania.

Sesja ``dspace-rest-client`` niesie stały ``Authorization: Bearer`` i token
XSRF, a adresy kolejnych stron (``_links.next.href``) i przekierowań podaje
serwer — nie mogą wyprowadzić żądania z tokenem poza serwer uczelni.
"""

from unittest import mock

import pytest
import requests
from model_bakery import baker

from dspace_api.client import (
    BLEDY_DSPACE,
    DOMYSLNY_TIMEOUT,
    MAKS_STRON,
    DSpaceApiError,
    DSpaceClient,
    DSpaceObcyAdres,
)

API = "https://repo.x/server/api"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def klient(fernet_key):
    """Klient z prawdziwą ``requests.Session`` (bez sieci: ``send`` podmienione)."""
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = API
    u.save()
    sesja = requests.Session()
    sesja.headers["Authorization"] = "Bearer tajny"
    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        RawCls.return_value.session = sesja
        yield DSpaceClient(u), sesja


def _odpowiedz(url, status=200, location=None):
    resp = requests.Response()
    resp.status_code = status
    resp.url = url
    resp._content = b"{}"
    if location:
        resp.headers["location"] = location
    return resp


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/server/api/core/bundles?page=1",
        "http://repo.x/server/api/core/bundles",
        "https://repo.x:8443/server/api/core/bundles",
        "https://169.254.169.254/latest/meta-data",
        "https://repo.x.evil.example/server/api",
    ],
)
def test_zadanie_poza_serwer_dspace_odrzucone(klient, url):
    _, sesja = klient
    with mock.patch.object(requests.Session, "send") as send:
        with pytest.raises(DSpaceObcyAdres):
            sesja.get(url)
    send.assert_not_called()


@pytest.mark.django_db
def test_obcy_adres_lapany_jak_blad_dspace(klient):
    _, sesja = klient
    with pytest.raises(BLEDY_DSPACE):
        sesja.get("https://evil.example/")


@pytest.mark.django_db
def test_zadanie_do_serwera_dspace_z_domyslnym_timeoutem(klient):
    _, sesja = klient
    with mock.patch.object(
        requests.Session, "send", return_value=_odpowiedz(API + "/core/items")
    ) as send:
        sesja.get("https://REPO.x:443/server/api/core/items")
    assert send.call_args.kwargs["timeout"] == DOMYSLNY_TIMEOUT


@pytest.mark.django_db
def test_ustaw_timeout_zmienia_limit(klient):
    client, sesja = klient
    client._ustaw_timeout(4)
    with mock.patch.object(
        requests.Session, "send", return_value=_odpowiedz(API)
    ) as send:
        sesja.get(API)
    assert send.call_args.kwargs["timeout"] == 4


@pytest.mark.django_db
def test_przekierowanie_poza_serwer_odrzucone(klient):
    _, sesja = klient
    odp = _odpowiedz(
        API + "/core/items", status=302, location="https://evil.example/zbieraj"
    )
    with mock.patch.object(requests.adapters.HTTPAdapter, "send", return_value=odp):
        with pytest.raises(DSpaceObcyAdres):
            sesja.get(API + "/core/items")


@pytest.mark.django_db
def test_przekierowanie_w_obrebie_serwera_dozwolone(klient):
    _, sesja = klient
    odpowiedzi = [
        _odpowiedz(API + "/core/items", status=302, location="/server/api/core/x"),
        _odpowiedz(API + "/core/x"),
    ]
    kolejne = iter(odpowiedzi)

    def _wyslij(request, **kwargs):
        resp = next(kolejne)
        resp.request = request
        return resp

    with mock.patch.object(requests.adapters.HTTPAdapter, "send", side_effect=_wyslij):
        resp = sesja.get(API + "/core/items")
    assert resp.status_code == 200
    assert resp.url == API + "/core/x"


@pytest.mark.django_db
def test_stronicowanie_konczy_powtorzona_strone(klient):
    client, _ = klient
    strona = {
        "_embedded": {"bundles": [{"uuid": "a"}]},
        "_links": {"next": {"href": API + "/core/bundles?page=1"}},
    }
    with mock.patch.object(client, "_get_json", return_value=strona):
        with pytest.raises(DSpaceApiError):
            list(client._stronicuj(API + "/core/bundles?page=1", "bundles"))


@pytest.mark.django_db
def test_stronicowanie_ma_limit_stron(klient):
    client, _ = klient
    licznik = iter(range(10**6))

    def _strona(url, params):
        return {
            "_embedded": {"bundles": []},
            "_links": {"next": {"href": f"{API}/core/bundles?page={next(licznik)}"}},
        }

    with mock.patch.object(client, "_get_json", side_effect=_strona) as get_json:
        with pytest.raises(DSpaceApiError):
            list(client._stronicuj(API + "/core/bundles", "bundles"))
    assert get_json.call_count == MAKS_STRON
