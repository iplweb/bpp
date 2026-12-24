"""Klient PBN w BPP: limity dla widoków i brak przekierowań (pbn-client 0.2.7)."""

import pytest
import requests
from pbn_client.exceptions import RedirectNotAllowedException

from bpp import const


def _uczelnia_z_pbn(uczelnia):
    uczelnia.pbn_app_name = "app"
    uczelnia.pbn_app_token = "apptok"
    uczelnia.pbn_api_root = "https://pbn.example"
    return uczelnia


@pytest.mark.django_db
def test_pbn_client_przekazuje_limity_do_transportu(uczelnia):
    klient = _uczelnia_z_pbn(uczelnia).pbn_client(
        "tok",
        deadline=const.PBN_LIMIT_CZASU_W_WIDOKU,
        max_retries=const.PBN_PROBY_W_WIDOKU,
    )
    assert klient.transport.deadline == const.PBN_LIMIT_CZASU_W_WIDOKU
    assert klient.transport.max_retries == const.PBN_PROBY_W_WIDOKU


@pytest.mark.django_db
def test_pbn_client_bez_limitow_ma_domyslne_z_pbn_client(uczelnia):
    from pbn_client.conf import settings as pbn_defaults

    klient = _uczelnia_z_pbn(uczelnia).pbn_client("tok")
    assert klient.transport.deadline == pbn_defaults.PBN_CLIENT_REQUEST_DEADLINE
    assert klient.transport.max_retries == pbn_defaults.PBN_CLIENT_MAX_RETRIES


@pytest.mark.django_db
def test_jedna_proba_odpowiednika_nie_idzie_za_przekierowaniem(mocker, uczelnia):
    from bpp.views.api.pbn_odpowiednik import TIMEOUT_PBN, _bez_ponowien

    odpowiedz = requests.Response()
    odpowiedz.status_code = 302
    odpowiedz.headers["Location"] = "http://obcy.example/x"
    odpowiedz._content = b""
    get = mocker.patch("requests.get", return_value=odpowiedz)

    klient = _uczelnia_z_pbn(uczelnia).pbn_client("tok")
    _bez_ponowien(klient, TIMEOUT_PBN)

    with pytest.raises(RedirectNotAllowedException):
        klient.transport.get("/api/v1/x")
    assert get.call_count == 1
    assert get.call_args.kwargs["allow_redirects"] is False
