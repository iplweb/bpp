"""Regresje przeglądu bezpieczeństwa importera (grudzień 2026).

Nie ufamy ani użytkownikowi, ani dostawcom: identyfikatory z formularza,
bazy i odpowiedzi źródeł są sprawdzane przed wstawieniem do adresu, a
treść z sieci nie może zająć workera na długo (wyrażenia regularne,
ekstrakcja streszczeń, zagnieżdżony JSON/LaTeX, bomby gzip, przerwy
dyktowane przez nagłówki).
"""

import gzip
import json
import time
from unittest.mock import MagicMock, patch

import pytest
import requests
from bs4 import BeautifulSoup

from bpp.util import bezpieczny_http
from import_common.normalization import NiepoprawnyDOI, doi_do_zapytania
from importer_publikacji.pbn_siec import (
    NiepoprawnyPbnUid,
    pbn_uid_do_zapytania,
    utwardz_klienta_pbn,
)

# --- DOI w adresach API -------------------------------------------------------


@pytest.mark.parametrize(
    "doi",
    [
        "10.1234/abc.2024.001",
        "10.1002/(SICI)1097-4636(199706)35:4<443::AID-JBM5>3.0.CO;2-I",
        "10.48550/arxiv.2101.00001",
    ],
)
def test_doi_do_zapytania_przepuszcza_poprawne(doi):
    assert doi_do_zapytania(doi) == doi


@pytest.mark.parametrize(
    "doi",
    [
        "10.1234/../../members/98",
        "10.1234/./x",
        "10.1234/abc?rows=1000",
        "10.1234/abc#frag",
        "10.1234/%2e%2e/x",
        '10.1234/abc"[title]',
        "10.1234/a\\b",
        "10.1234/a b",
        "10.1234/a\r\nX: y",
        "11.1234/abc",
        "10.12/abc",
        "",
        None,
    ],
)
def test_doi_do_zapytania_odrzuca(doi):
    with pytest.raises(NiepoprawnyDOI):
        doi_do_zapytania(doi)


def test_datacite_nie_wychodzi_poza_dois(monkeypatch):
    from importer_publikacji.providers import datacite

    wyslij = MagicMock()
    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    assert datacite._pobierz_z_datacite("10.1234/../../clients", 5) is None
    wyslij.assert_not_called()


def test_crossref_nie_wychodzi_poza_works(monkeypatch):
    from crossref_bpp.monkey_patches import PatchedWorks

    wyslij = MagicMock()
    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    assert PatchedWorks().doi("10.1234/../members/98") is None
    wyslij.assert_not_called()


def test_pubmed_doi_z_cudzyslowem_nie_zmienia_zapytania(monkeypatch):
    from importer_publikacji.providers import pubmed

    wyslij = MagicMock()
    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    assert pubmed.pmid_po_doi('10.1234/x" OR "a') == []
    wyslij.assert_not_called()


# --- CrossRef: odpowiedzi dostawcy ------------------------------------------


def _odpowiedz_crossref(tresc: bytes, naglowki=None):
    resp = requests.Response()
    resp.status_code = 200
    resp.headers.update(naglowki or {})
    resp._content = tresc
    resp._content_consumed = True
    return resp


def test_crossref_bomba_gzip_jest_ograniczona(monkeypatch):
    from crossref_bpp import monkey_patches

    monkeypatch.setattr(monkey_patches, "MAX_ROZPAKOWANE", 1000)
    bomba = gzip.compress(b"{" + b" " * 10_000 + b"}")
    works = monkey_patches.PatchedWorks()
    works.do_http_request = lambda *a, **k: _odpowiedz_crossref(
        bomba, {"content-encoding": "gzip"}
    )
    with pytest.raises(ValueError):
        works.doi("10.1234/abc")


def test_crossref_przerwa_z_naglowkow_jest_ograniczona(monkeypatch):
    from crossref_bpp import monkey_patches

    monkeypatch.setattr(
        bezpieczny_http,
        "_wyslij_get",
        lambda url, **k: _odpowiedz_crossref(
            json.dumps({"message": {"DOI": "10.1234/abc"}}).encode(),
            {"x-rate-limit-limit": "1", "x-rate-limit-interval": "99999h"},
        ),
    )
    monkeypatch.setattr(bezpieczny_http, "rozwiaz_ipv4", lambda h: ["93.184.216.34"])
    spanie = []
    monkeypatch.setattr(monkey_patches.time, "sleep", spanie.append)
    assert monkey_patches.PatchedWorks().doi("10.1234/abc") == {"DOI": "10.1234/abc"}
    assert spanie and max(spanie) <= monkey_patches.MAX_PRZERWA


# --- PBN ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "wartosc", ["../x", "5e7099a246e3b2194410ee0", "5e7099a246e3b2194410ee03&a=b", 5]
)
def test_pbn_uid_odrzuca(wartosc):
    with pytest.raises(NiepoprawnyPbnUid):
        pbn_uid_do_zapytania(wartosc)


def test_select_pbn_equivalent_odrzuca_zly_uid_bez_klienta():
    from importer_publikacji.views.pbn_search import _select_pbn_equivalent

    session = MagicMock()
    assert _select_pbn_equivalent(session, MagicMock(), "../../api") is False
    session.uczelnia.pbn_client.assert_not_called()


def test_transport_pbn_idzie_przez_bezpieczny_klient(monkeypatch):
    transport = MagicMock(base_url="https://pbn.example.org", timeout=(5, 15))
    client = utwardz_klienta_pbn(MagicMock(transport=transport))
    wyslane = []

    def wyslij(url, **kwargs):
        wyslane.append((kwargs["metoda"], url, kwargs["timeout"]))
        resp = requests.Response()
        resp.status_code = 200
        resp._content = b"{}"
        return resp

    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    monkeypatch.setattr(bezpieczny_http, "_wyslij_post", wyslij)
    client.transport._make_get_request_with_retry("/api/v1/x", {})
    client.transport._get_request_method(False)(
        "https://pbn.example.org/api/v1/y", headers={}, json={}, timeout=(5, 15)
    )
    assert wyslane == [
        ("GET", "https://pbn.example.org/api/v1/x", (5, 15)),
        ("POST", "https://pbn.example.org/api/v1/y", (5, 15)),
    ]


# --- Czas przetwarzania treści z sieci ---------------------------------------


def _szybko(funkcja, *args, limit=2.0):
    start = time.monotonic()
    wynik = funkcja(*args)
    assert time.monotonic() - start < limit
    return wynik


def test_streszczenia_z_zagniezdzonej_strony_sa_szybkie():
    from importer_publikacji.providers.www.body_abstracts import (
        MAX_STRESZCZEN,
        _extract_body_abstracts,
    )

    glebokosc = 400
    html = (
        "<div><b>abstract</b><div>" * glebokosc
        + "x" * 50
        + "</div></div>" * (glebokosc)
    )
    soup = BeautifulSoup(html, "html.parser")
    wynik = _szybko(_extract_body_abstracts, soup)
    assert len(wynik) <= MAX_STRESZCZEN


def test_streszczenie_nadal_wykrywane():
    from importer_publikacji.providers.www.body_abstracts import (
        _extract_body_abstracts,
    )

    soup = BeautifulSoup(
        "<h2>Abstract</h2><p>To jest wystarczająco długie streszczenie.</p>",
        "html.parser",
    )
    assert _extract_body_abstracts(soup) == [
        {"text": "To jest wystarczająco długie streszczenie.", "language": "en"}
    ]


def test_uproszczony_tytul_liniowy():
    from importer_publikacji.zrodla import _uproszczony_tytul

    _szybko(_uproszczony_tytul, "<a" * 200_000)
    assert _uproszczony_tytul("<i>Ala</i> ma <b>kota</b>") == "alamakota"


def test_bibtex_autorzy_dlugie_spacje_liniowo():
    from importer_publikacji.providers.bibtex import _parse_authors

    _szybko(_parse_authors, "Kowalski, Jan" + " " * 200_000 + "x")


@pytest.mark.parametrize(
    "tekst,oczekiwane",
    [
        ("Kowalski, Jan and Nowak, Anna", ["Kowalski", "Nowak"]),
        ("Kowalski, Jan\n   and\tNowak, Anna", ["Kowalski", "Nowak"]),
        ("Anderson, Jan and Sand, Ewa", ["Anderson", "Sand"]),
    ],
)
def test_bibtex_autorzy_podzial(tekst, oczekiwane):
    from importer_publikacji.providers.bibtex import _parse_authors

    assert [a["family"] for a in _parse_authors(tekst)] == oczekiwane


def test_bibtex_gleboko_zagniezdzone_klamry_bez_bledu():
    from importer_publikacji.providers.bibtex import _clean_latex

    wynik = _clean_latex("{" * 5000 + "Tytuł" + "}" * 5000)
    assert "Tytuł" in wynik


def test_jsonld_gleboko_zagniezdzony_jest_pomijany():
    from importer_publikacji.providers.www.schema_jsonld import _extract_schema_jsonld

    gleboki = "[" * 100_000 + "]" * 100_000
    soup = BeautifulSoup(
        f'<script type="application/ld+json">{gleboki}</script>', "html.parser"
    )
    assert _extract_schema_jsonld(soup) == {}


def test_formularz_ogranicza_dlugosc_tekstu():
    from importer_publikacji.forms import MAX_DLUGOSC_TEKSTU, FetchForm

    pole = FetchForm.base_fields["text_input"]
    assert pole.max_length == MAX_DLUGOSC_TEKSTU


# --- Omega-PSIR: adres bazowy z postaci kanonicznej ------------------------


def test_omega_psir_adres_bazowy_bez_danych_logowania():
    from importer_publikacji.providers.www.omega_psir import _detect_omega_psir

    ident = "PPM" + "a" * 32
    assert _detect_omega_psir(f"https://ppm.edu.pl/info/article/{ident}") == (
        "https://ppm.edu.pl",
        ident,
    )
    assert _detect_omega_psir(f"https://u:p@ppm.edu.pl/info/article/{ident}") is None
    assert (
        _detect_omega_psir(f"https://internal.corp\\@ppm.edu.pl/info/article/{ident}")
        is None
    )


# --- GROBID -----------------------------------------------------------------


def test_grobid_odrzuca_dtd():
    from import_common.grobid import GrobidError, parsuj_tei

    with pytest.raises(GrobidError):
        parsuj_tei(
            '<?xml version="1.0"?><!DOCTYPE TEI [<!ENTITY a "aaaa">]>'
            '<TEI xmlns="http://www.tei-c.org/ns/1.0">&a;</TEI>'
        )


@pytest.mark.parametrize(
    "nazwa,oczekiwana",
    [
        ("praca.pdf", "praca.pdf"),
        ('zła"nazwa\r\n.pdf', "zanazwa.pdf"),
        ("..\\..\\etc\\passwd.pdf", "passwd.pdf"),
        ("", "plik.pdf"),
    ],
)
def test_grobid_bezpieczna_nazwa_pliku(nazwa, oczekiwana):
    from import_common.grobid import _bezpieczna_nazwa_pliku

    assert _bezpieczna_nazwa_pliku(nazwa) == oczekiwana


def test_grobid_bez_proxy_i_z_limitem(settings, monkeypatch):
    from import_common import grobid

    settings.GROBID_URL = "http://grobid:8070"
    wyslane = {}

    def wyslij(url, **kwargs):
        wyslane["url"] = url
        wyslane["sesja"] = kwargs["sesja"]
        resp = requests.Response()
        resp.status_code = 204
        resp._content = b""
        return resp

    monkeypatch.setattr(bezpieczny_http, "_wyslij_post", wyslij)
    with patch.object(grobid, "grobid_url", return_value="http://grobid:8070"):
        assert grobid.metadane_z_pdf(b"%PDF-1.4", 'a"b.pdf') is None
    assert wyslane["url"] == "http://grobid:8070/api/processHeaderDocument"
    assert wyslane["sesja"].trust_env is False
