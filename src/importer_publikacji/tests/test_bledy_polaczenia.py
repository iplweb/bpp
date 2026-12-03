"""Czytelny komunikat, gdy PBN albo CrossRef nie odpowiada.

Wcześniej redaktor widział w ramce „Źródła danych” surowy tekst wyjątku,
np. „HTTPSConnectionPool(host='pbn…'): Max retries exceeded … ProxyError …”.
"""

from unittest.mock import patch

import pytest
import requests

from importer_publikacji.bledy_polaczenia import (
    komunikat_bledu_polaczenia,
    zglos_blad_polaczenia,
)

SUROWY = (
    "HTTPSConnectionPool(host='api.crossref.org', port=443): Max retries "
    "exceeded (Caused by ProxyError('Unable to connect to proxy'))"
)


@pytest.mark.parametrize(
    "wyjatek,poczatek",
    [
        (requests.exceptions.ProxyError(SUROWY), "Nie udało się połączyć z CrossRef"),
        (requests.ConnectionError(SUROWY), "Nie udało się połączyć z CrossRef"),
        (requests.ConnectTimeout(SUROWY), "CrossRef nie odpowiedział"),
        (ValueError(SUROWY), "Błąd podczas sprawdzania w CrossRef"),
    ],
)
def test_komunikat_bez_surowego_tekstu(wyjatek, poczatek):
    komunikat = komunikat_bledu_polaczenia("CrossRef", wyjatek)

    assert komunikat.startswith(poczatek)
    assert f"({type(wyjatek).__name__})" in komunikat
    assert "HTTPSConnectionPool" not in komunikat


def test_zgloszenie_jako_ostrzezenie():
    with patch("importer_publikacji.bledy_polaczenia.capture_exception") as zgloszenie:
        try:
            raise requests.exceptions.ProxyError(SUROWY)
        except requests.RequestException as e:
            komunikat = zglos_blad_polaczenia("PBN", e, doi="10.1/x")

    assert "(ProxyError)" in komunikat
    zgloszenie.assert_called_once_with(
        level="warning", tags={"zrodlo": "PBN"}, extra={"doi": "10.1/x"}
    )


@pytest.mark.django_db
def test_crossref_nie_odpowiada_w_zrodlach_danych():
    from importer_publikacji.zrodla import _dolacz_crossref

    class Wynik:
        doi = "10.99999/as.2025.0312"

    with (
        patch(
            "importer_publikacji.zrodla._pobierz_z_crossref",
            side_effect=requests.exceptions.ProxyError(SUROWY),
        ),
        patch("importer_publikacji.bledy_polaczenia.capture_exception"),
    ):
        wpis = _dolacz_crossref(Wynik())

    assert wpis["komunikat"].startswith("Nie udało się połączyć z CrossRef")
    assert "HTTPSConnectionPool" not in wpis["komunikat"]
