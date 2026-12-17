"""Porównanie z CrossRef: praca nieznana w PBN to nie awaria."""

from unittest.mock import MagicMock, patch

import pytest
from django.contrib.messages import get_messages
from django.contrib.messages.storage.fallback import FallbackStorage

from crossref_bpp.views import _pobierz_dane_z_pbn
from pbn_api.exceptions import HttpException, PublicationNotFound


@pytest.mark.parametrize(
    "blad,oczekiwany",
    [
        (PublicationNotFound(422, "/u", "was not exists!"), "Nie znaleziono w PBN"),
        (HttpException(404, "/u", "Not Found"), "Nie udało się pobrać danych z PBN"),
    ],
)
def test_brak_pracy_a_blad(rf, blad, oczekiwany):
    request = rf.get("/")
    request.session = {}
    request._messages = FallbackStorage(request)
    request.user = MagicMock(**{"pbn_token_dla.return_value": "token"})
    uczelnia = MagicMock(pbn_integracja=True)
    uczelnia.pbn_client.return_value.get_publication_by_doi.side_effect = blad

    with patch("crossref_bpp.views.Uczelnia.objects") as manager:
        manager.get_for_request.return_value = uczelnia
        dane, komunikat = _pobierz_dane_z_pbn(request, "10.1/x")

    assert dane is None
    assert komunikat.startswith(oczekiwany)
    assert oczekiwany in " ".join(str(m) for m in get_messages(request))
