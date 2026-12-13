"""Import z pliku PDF pyta CrossRef dokładnie raz — o DOI samej pracy.

Pilnuje, żeby żadna zmiana nie zaczęła „konsolidować” danych hurtowo:
ani GROBID (``consolidateHeader``/``consolidateCitations`` ≠ 0 — wtedy
GROBID sam odpytuje CrossRef, dla cytowań nawet setki razy na plik), ani
nasz kod (zapytanie o każdą pozycję bibliografii, ponowne pobieranie przy
każdym wyświetleniu kroku). Przechwytujemy wszystkie wyjścia HTTP na
poziomie adaptera ``requests``, więc test widzi też biblioteki zewnętrzne.
"""

import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL
from importer_publikacji.models import ImportSession
from importer_publikacji.providers.pdf import NAZWA
from importer_publikacji.zrodla import (
    _pobierz_z_crossref as _prawdziwe_pobierz_z_crossref,
)

GROBID = "http://grobid:8070"
DOI = "10.1234/test.2023.001"

# Odpowiedź CrossRef z długą bibliografią — gdyby ktoś pytał o każdą
# pozycję, liczba zapytań od razu by to pokazała.
CROSSREF_WORK = {
    "status": "ok",
    "message-type": "work",
    "message": {
        "DOI": DOI,
        "type": "journal-article",
        "title": ["Zastosowanie metod uczenia maszynowego w bibliometrii"],
        "container-title": ["Journal of Testing"],
        "ISSN": ["1234-5678"],
        "issued": {"date-parts": [[2023]]},
        "author": [{"family": "Kowalski", "given": "Jan", "sequence": "first"}],
        "reference-count": 40,
        "reference": [
            {"key": f"ref{i}", "DOI": f"10.9999/cytowanie.{i}"} for i in range(40)
        ],
    },
}


def _odpowiedz(request, status, tresc, typ):
    odp = requests.Response()
    odp.status_code = status
    odp._content = tresc.encode() if isinstance(tresc, str) else tresc
    odp.headers["Content-Type"] = typ
    odp.url = request.url
    odp.request = request
    odp.encoding = "utf-8"
    return odp


@pytest.fixture
def siec(monkeypatch, settings, tmp_path):
    """Atrapa sieci: GROBID i CrossRef odpowiadają, reszta świata — 404.
    Zwraca listę wszystkich wysłanych żądań."""
    settings.GROBID_URL = GROBID
    settings.MEDIA_ROOT = str(tmp_path)

    # conftest importera domyślnie odcina CrossRef jako drugie źródło —
    # tu chcemy prawdziwej ścieżki aż do HTTP.
    monkeypatch.setattr(
        "importer_publikacji.zrodla._pobierz_z_crossref",
        _prawdziwe_pobierz_z_crossref,
    )

    zadania = []

    def send(self, request, **kwargs):
        zadania.append(request)
        url = urlparse(request.url)
        if url.netloc == "grobid:8070":
            return _odpowiedz(request, 200, TEI_ARTYKUL, "application/xml")
        if url.netloc == "api.crossref.org" and url.path.startswith("/works/"):
            return _odpowiedz(
                request, 200, json.dumps(CROSSREF_WORK), "application/json"
            )
        return _odpowiedz(request, 404, "", "text/plain")

    with patch.object(requests.adapters.HTTPAdapter, "send", send):
        yield zadania


@pytest.mark.django_db
def test_import_pdf_pyta_crossref_tylko_o_sama_prace(siec, importer_client):
    importer_client.post(
        reverse("importer_publikacji:fetch"),
        {
            "provider": NAZWA,
            "plik": SimpleUploadedFile(
                "praca.pdf", PDF_BAJTY, content_type="application/pdf"
            ),
        },
        HTTP_HX_REQUEST="true",
    )
    session = ImportSession.objects.get(provider_name=NAZWA)
    assert session.status == ImportSession.Status.FETCHED, session.last_error_message

    # Przejście przez wszystkie kroki (także dwa razy) nie może pytać ponownie.
    for _ in range(2):
        for krok in (
            "zrodla",
            "verify",
            "klasyfikacja",
            "source",
            "authors",
            "punktacja",
            "review",
        ):
            importer_client.get(
                reverse(f"importer_publikacji:{krok}", args=[session.pk])
            )

    grobid = [z for z in siec if urlparse(z.url).netloc == "grobid:8070"]
    crossref = [z for z in siec if urlparse(z.url).netloc == "api.crossref.org"]

    # GROBID: jedno żądanie, tylko nagłówek, bez konsolidacji.
    assert [urlparse(z.url).path for z in grobid] == ["/api/processHeaderDocument"]
    tresc = grobid[0].body
    tresc = tresc.decode("latin-1") if isinstance(tresc, bytes) else tresc
    assert 'name="consolidateHeader"\r\n\r\n0' in tresc
    assert "consolidateCitations" not in tresc

    # CrossRef: dokładnie jedno zapytanie — o DOI pracy, żadnych wyszukiwań
    # ani zapytań o cytowania.
    assert [urlparse(z.url).path for z in crossref] == [f"/works/{DOI}"], [
        z.url for z in crossref
    ]
    assert not parse_qs(urlparse(crossref[0].url).query).get("query.bibliographic")
