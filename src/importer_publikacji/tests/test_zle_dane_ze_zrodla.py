"""Spreparowane dane ze źródła (głównie dowolnej strony WWW).

Uwagi z recenzji bezpieczeństwa importera (Fable 5.0, Codex Daybreak):
strona z milionami znaczników, setki tysięcy autorów, wielomegabajtowe
pola, dane złego typu w JSON-LD, ORCID spoza wzorca, DOI trafiający w inny
zasób API CrossRef.
"""

import time
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup

from importer_publikacji.models import ImportSession
from importer_publikacji.porzadkowanie import (
    MAX_AUTOROW,
    ZbytDuzoDanych,
    oczysc_orcid,
    uporzadkuj_wynik,
)
from importer_publikacji.providers import FetchedPublication
from importer_publikacji.providers.www import body_abstracts, network
from importer_publikacji.providers.www.omega_psir import _parse_omega_jsonld
from importer_publikacji.providers.www.provider import WWWProvider
from importer_publikacji.providers.www.schema_jsonld import _extract_schema_jsonld
from importer_publikacji.tasks import fetch_session_task

# --- porządkowanie wyniku dostawcy --------------------------------------------


def _wynik(**pola):
    return FetchedPublication(raw_data={}, title=pola.pop("title", "Tytuł"), **pola)


def test_pola_zlego_typu_i_znaki_sterujace():
    wynik = _wynik(
        title={"x": 1},
        issn=["1", "2"],
        volume=12,
        publisher=True,
        abstract="Stresz\x00czenie\x07 z\ttabulacją",
        year="2024",
    )
    uporzadkuj_wynik(wynik)
    assert wynik.title == ""
    assert wynik.issn is None
    assert wynik.volume == "12"
    assert wynik.publisher is None
    assert wynik.abstract == "Streszczenie z\ttabulacją"
    assert wynik.year == 2024


def test_za_dlugie_pola():
    wynik = _wynik(
        title="T" * 10_000,
        doi="10.1234/" + "A" * 5000,
        volume="V" * 500,
        url="https://example.com/" + "a" * 2000,
        issn="1234-5678 (print), 2345-6789 (online), 3456-7890 (inne)",
    )
    uporzadkuj_wynik(wynik)
    assert len(wynik.title) == 2000
    # Przycięty DOI, adres czy ISSN byłby błędny — odrzucamy.
    assert wynik.doi is None
    assert wynik.url is None
    assert wynik.volume == "V" * 50
    # Z długiego napisu wyłuskujemy pierwszy ISSN.
    assert wynik.issn == "1234-5678"


def test_rok_spoza_zakresu():
    for rok in (12, 99999, True, {"r": 2020}, "dwa tysiące"):
        wynik = _wynik(year=rok)
        uporzadkuj_wynik(wynik)
        assert wynik.year is None


def test_autorzy_i_orcid():
    wynik = _wynik(
        authors=[
            {"family": {"a": 1}, "given": "Jan", "orcid": "https://orcid.org/xx"},
            "nie-słownik",
            {
                "family": "N" * 1000,
                "given": None,
                "orcid": "https://orcid.org/0000-0002-1825-009x",
            },
        ]
    )
    uporzadkuj_wynik(wynik)
    assert wynik.authors[0]["family"] == ""
    assert wynik.authors[0]["orcid"] == ""
    assert len(wynik.authors) == 2
    assert len(wynik.authors[1]["family"]) == 255
    assert wynik.authors[1]["given"] == ""
    assert wynik.authors[1]["orcid"] == "0000-0002-1825-009X"


def test_za_duzo_autorow():
    autorzy = [{"family": "A", "given": "B"}] * (MAX_AUTOROW + 1)
    with pytest.raises(ZbytDuzoDanych):
        uporzadkuj_wynik(_wynik(authors=list(autorzy)))
    # Drugie przejście (po dołączeniu innych źródeł) przycina.
    wynik = _wynik(authors=list(autorzy))
    uporzadkuj_wynik(wynik, sprawdz_limity=False)
    assert len(wynik.authors) == MAX_AUTOROW


def test_slowa_kluczowe():
    wynik = _wynik(keywords=["ok", {"x": 1}, "", "a" * 5000] + ["s"] * 1000)
    uporzadkuj_wynik(wynik)
    assert wynik.keywords[0] == "ok"
    assert "a" * 5000 not in wynik.keywords
    assert len(wynik.keywords) == 200


def test_nul_w_raw_data_i_extra():
    wynik = _wynik()
    wynik.raw_data = {"a\x00": ["x\x00y", {"b": "c\x00"}]}
    wynik.extra = {"abstracts": [{"text": "t\x00"}]}
    uporzadkuj_wynik(wynik)
    assert wynik.raw_data == {"a": ["xy", {"b": "c"}]}
    assert wynik.extra == {"abstracts": [{"text": "t"}]}


@pytest.mark.parametrize(
    "orcid,oczekiwany",
    [
        ("0000-0002-1825-0097", "0000-0002-1825-0097"),
        ("https://orcid.org/0000-0002-1825-009x", "0000-0002-1825-009X"),
        ("0000-0002-1825-0097\n", "0000-0002-1825-0097"),
        ("https://orcid.org/" + "1" * 40, ""),
        ("abc", ""),
        (["0000-0002-1825-0097"], ""),
        (None, ""),
    ],
)
def test_oczysc_orcid(orcid, oczekiwany):
    assert oczysc_orcid(orcid) == oczekiwany


# --- zadanie pobierania --------------------------------------------------------


def _pobierz(importer_user, wynik):
    sesja = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="Pozostałe strony WWW",
        identifier="https://zly.example/praca",
        raw_data={},
        normalized_data={},
        status=ImportSession.Status.FETCHING,
    )
    with (
        patch.object(WWWProvider, "fetch", return_value=wynik),
        patch("importer_publikacji.zrodla.polacz_zrodla", return_value=[]),
    ):
        fetch_session_task.apply(args=[sesja.pk, importer_user.pk])
    sesja.refresh_from_db()
    return sesja


@pytest.mark.django_db
def test_zadanie_odmawia_przy_zbyt_wielu_autorach(importer_user):
    autorzy = [{"family": f"A{i}", "given": "B"} for i in range(MAX_AUTOROW + 1)]
    sesja = _pobierz(importer_user, _wynik(authors=autorzy))
    assert sesja.status == ImportSession.Status.IMPORT_FAILED
    assert "importer przyjmuje najwyżej" in sesja.last_error_message
    assert not sesja.authors.exists()


@pytest.mark.django_db
def test_zadanie_zapisuje_uporzadkowane_dane(importer_user):
    wynik = _wynik(
        title="Tytuł\x00 pracy",
        doi="10.1/" + "A" * 3_000_000,
        issn="1234-5678 (print), 2345-6789 (online), 3456-7890 (inne)",
        year=2024,
        authors=[{"family": "Kowalski", "given": "Jan", "orcid": "x" * 60}],
    )
    sesja = _pobierz(importer_user, wynik)
    assert sesja.status != ImportSession.Status.IMPORT_FAILED, sesja.last_error_message
    assert sesja.normalized_data["title"] == "Tytuł pracy"
    assert sesja.normalized_data["doi"] is None
    assert sesja.normalized_data["issn"] == "1234-5678"
    autor = sesja.authors.get()
    assert autor.orcid == ""


# --- strona WWW: limity i odporne parsery -------------------------------------


def test_strona_z_za_duza_liczba_znacznikow(monkeypatch):
    class Odpowiedz:
        status_code = 200
        text = '<meta name="citation_title" content="x">' + "<b>" * (
            network.MAX_ZNACZNIKOW_HTML + 1
        )

    monkeypatch.setattr(network.bezpieczny_http, "get", lambda *a, **k: Odpowiedz)
    monkeypatch.setattr(network, "_validate_url", lambda url: url)
    import importer_publikacji.providers.www.provider as modul

    monkeypatch.setattr(modul, "_validate_url", lambda url: url)
    dostawca = WWWProvider()
    assert dostawca.fetch("https://zly.example/x") is None
    assert dostawca.komunikat_braku == network.ZA_DUZA_STRONA_MESSAGE


def test_strona_ponad_limit_bajtow(monkeypatch):
    from bpp.util.bezpieczny_http import ZbytDuzaOdpowiedz

    wywolania = []

    def get(url, **kwargs):
        wywolania.append(kwargs)
        raise ZbytDuzaOdpowiedz("za duże")

    monkeypatch.setattr(network.bezpieczny_http, "get", get)
    with pytest.raises(network.ZaDuzaStrona):
        network._fetch_page("https://zly.example/x")
    assert wywolania[0]["max_bajtow"] == network.MAX_HTML_BYTES


@pytest.mark.parametrize(
    "html",
    [
        "<b>" * 150_000,
        "<b>abstract</b>" + "<i>" * 150_000,
        ("<b>abstract</b><p>" + "<i></i>" * 1000 + "</p>") * 150,
        "<div><h2>abstract</h2><p>" + "<i></i>" * 150_000 + "</p></div>",
    ],
)
def test_streszczenia_z_body_w_ograniczonym_czasie(html):
    zupa = BeautifulSoup(html, "html.parser")
    start = time.monotonic()
    body_abstracts._extract_body_abstracts(zupa)
    # Przed poprawką pierwszy przypadek trwał kilkanaście sekund.
    assert time.monotonic() - start < 3


def test_streszczenia_z_body_dalej_dzialaja():
    zupa = BeautifulSoup(
        "<div><h2>Abstract</h2><p>To jest <i>bardzo</i> długie streszczenie"
        " pracy.<!-- komentarz --></p></div>"
        "<dl><dt>Streszczenie</dt><dd>Polskie streszczenie <b>pracy</b>"
        " naukowej.</dd></dl>",
        "html.parser",
    )
    assert body_abstracts._extract_body_abstracts(zupa) == [
        {"text": "To jestbardzodługie streszczenie pracy.", "language": "en"},
        {"text": "Polskie streszczeniepracynaukowej.", "language": "pl"},
    ]


def _jsonld(dane):
    import json

    return BeautifulSoup(
        f'<script type="application/ld+json">{json.dumps(dane)}</script>',
        "html.parser",
    )


def test_jsonld_zlego_typu_nie_wywraca_ekstrakcji():
    assert _extract_schema_jsonld(_jsonld({"@type": ["Article", 1], "name": "T"}))
    wynik = _extract_schema_jsonld(
        _jsonld(
            {
                "@type": "Article",
                "headline": {"x": 1},
                "author": [{"name": {"a": 1}}, {"familyName": {"a": 1}}],
                "isPartOf": {"issn": ["1", "2"]},
            }
        )
    )
    # Ekstraktor może oddać wartości złego typu — porządkuje je
    # ``uporzadkuj_wynik``, a scalanie źródeł je pomija.
    assert isinstance(wynik, dict)


def test_scalanie_pomija_wartosci_zlego_typu():
    from importer_publikacji.providers.www.merge import _merge_sources

    scalone = _merge_sources([{"title": {"x": 1}, "year": True}, {"title": "OG"}])
    assert scalone == {"title": "OG"}


def test_omega_psir_identyfikator_zlego_typu():
    dane = [
        {"@id": [], "@type": "Thing"},
        {
            "@id": "a",
            "@type": ["ScholarlyArticle", 5],
            "name": "Praca",
            "author": [{"@id": ["x"]}, {"@id": {"y": 1}, "familyName": "Nowak"}],
            "isPartOf": {"@id": ["z"]},
        },
    ]
    wynik = _parse_omega_jsonld(dane)
    assert wynik["title"] == "Praca"
    assert wynik["authors"] == [{"family": "Nowak", "given": ""}]


# --- CrossRef: odpowiedź innego zasobu API ------------------------------------


@pytest.mark.parametrize(
    "odpowiedz,doi,oczekiwany",
    [
        (
            {"message": {"DOI": "10.1234/abc", "type": "journal-article"}},
            "10.1234/abc",
            True,
        ),
        ({"message": {"DOI": "10.1234/ABC"}}, "10.1234/abc", True),
        # Alias DOI: CrossRef zwraca rekord pracy pod głównym DOI.
        (
            {"message": {"DOI": "10.1234/inny", "type": "journal-article"}},
            "10.1234/abc",
            True,
        ),
        # /works/10.1234/abc/agency
        (
            {"message": {"DOI": "10.1234/abc", "agency": {}}},
            "10.1234/abc/agency",
            False,
        ),
        ({"message": "nie-słownik"}, "10.1234/abc", False),
        ({"status": "ok"}, "10.1234/abc", False),
        (["lista"], "10.1234/abc", False),
    ],
)
def test_crossref_rekord_pracy(odpowiedz, doi, oczekiwany):
    from crossref_bpp.monkey_patches import _rekord_pracy

    assert _rekord_pracy(odpowiedz, doi) is oczekiwany
