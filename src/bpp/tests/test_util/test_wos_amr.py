"""Klient WoS AMR: transport przez bezpieczny_http i odporność na złą odpowiedź."""

from unittest.mock import Mock

import pytest
import requests

from bpp.util import wos_amr

ODPOWIEDZ = b"""<?xml version="1.0" encoding="UTF-8" ?>
<response xmlns="http://www.isinet.com/xrpc41">
  <fn name="LinksAMR.retrieve" rc="OK">
    <map>
      <map name="0">
        <map name="WOS">
          <val name="timesCited">5</val>
          <val name="doi">10.1234/abc</val>
        </map>
      </map>
    </map>
  </fn>
</response>
"""


def _odpowiedz(tresc, status=200):
    resp = Mock()
    resp.content = tresc
    resp.status_code = status
    if status >= 400:
        resp.raise_for_status = Mock(side_effect=requests.HTTPError(str(status)))
    else:
        resp.raise_for_status = Mock()
    return resp


@pytest.fixture
def post(mocker):
    return mocker.patch.object(
        wos_amr.bezpieczny_http, "post", return_value=_odpowiedz(ODPOWIEDZ)
    )


def test_query_single_idzie_przez_bezpieczny_http(post):
    klient = wos_amr.BezpiecznyWoSClient("uzytkownik", "ha<s>&lo")

    wynik = klient.query_single(doi="10.1234/abc")

    assert wynik == {"timesCited": "5", "doi": "10.1234/abc"}
    (url,), kwargs = post.call_args
    assert url == "https://ws.isiknowledge.com/cps/xrpc"
    assert kwargs["timeout"] == wos_amr.TIMEOUT
    assert kwargs["deadline"] == wos_amr.DEADLINE
    assert kwargs["max_bajtow"] == wos_amr.MAX_BAJTOW
    # Hasło ze znakami specjalnymi nie psuje XML zapytania.
    assert b"ha&lt;s&gt;&amp;lo" in kwargs["data"]
    assert b"ha<s>&lo" not in kwargs["data"]


def test_query_multiple_zwraca_paczki(post):
    klient = wos_amr.BezpiecznyWoSClient("u", "p")

    wyniki = list(klient.query_multiple([{"id": 0, "doi": "10.1234/abc"}]))

    assert wyniki == [{"0": {"timesCited": "5", "doi": "10.1234/abc"}}]


def test_odpowiedz_z_dtd_odrzucona(post):
    post.return_value = _odpowiedz(
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "x">]><r>&a;</r>'
    )
    klient = wos_amr.BezpiecznyWoSClient("u", "p")

    with pytest.raises(ValueError):
        klient.query_single(doi="10.1/x")


def test_niepoprawny_xml_to_valueerror(post):
    post.return_value = _odpowiedz(b"<html>to nie jest XML")
    klient = wos_amr.BezpiecznyWoSClient("u", "p")

    with pytest.raises(ValueError):
        klient.query_single(doi="10.1/x")


def test_blad_http_to_wyjatek_requests(post):
    post.return_value = _odpowiedz(b"", status=503)
    klient = wos_amr.BezpiecznyWoSClient("u", "p")

    with pytest.raises(requests.RequestException):
        klient.query_single(doi="10.1/x")


def test_uczelnia_daje_bezpiecznego_klienta(uczelnia):
    uczelnia.clarivate_username = "foo"
    uczelnia.clarivate_password = "bar"

    assert isinstance(uczelnia.wosclient(), wos_amr.BezpiecznyWoSClient)
