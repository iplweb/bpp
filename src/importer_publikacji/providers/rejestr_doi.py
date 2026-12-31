"""Rejestr DOI (doi.org): czy numer istnieje i która agencja go nadała.

CrossRef odpowiada „nie znam” zarówno na literówkę, jak i na numer, który
wydawca podaje na stronie artykułu, ale którego nigdy nie zarejestrował,
oraz na DOI nadany przez inną agencję (DataCite, mEDRA…). Rejestr doi.org
te przypadki rozróżnia — dzięki temu redaktor nie szuka literówki tam, gdzie
jej nie ma.
"""

import logging
from urllib.parse import quote

import requests

from bpp.util import bezpieczny_http
from bpp.util.bezpieczny_http import json_odpowiedzi
from import_common.normalization import NiepoprawnyDOI, doi_do_zapytania

logger = logging.getLogger(__name__)

URL = "https://doi.org/doiRA/"
#: (połączenie, odczyt) — to tylko doprecyzowanie komunikatu, nie może
#: wstrzymać importu.
TIMEOUT = (5, 10)

#: Wynik :func:`agencja_doi` dla numeru, którego w rejestrze nie ma.
NIE_ISTNIEJE = "nie-istnieje"


def agencja_doi(doi: str) -> str | None:
    """Nazwa agencji, która zarejestrowała DOI (np. ``Crossref``,
    ``DataCite``), :data:`NIE_ISTNIEJE` dla numeru spoza rejestru albo
    ``None``, gdy nie udało się tego ustalić (rejestr nie odpowiada,
    nietypowa odpowiedź)."""
    try:
        doi = doi_do_zapytania(doi)
    except NiepoprawnyDOI:
        return None
    try:
        resp = bezpieczny_http.get(
            URL + quote(doi, safe="/"),
            headers={"Accept": "application/json", "User-Agent": "BPP-Importer/1.0"},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        dane = json_odpowiedzi(resp)
    except (requests.RequestException, ValueError) as e:
        # Komunikat zostanie ogólny („CrossRef nie zna…”) — import i tak się
        # nie udał, a rejestr to tylko dodatkowa wskazówka.
        logger.warning("Rejestr DOI nie odpowiedział dla %s: %s", doi[:120], e)
        return None

    wpis = dane[0] if isinstance(dane, list) and dane else None
    if not isinstance(wpis, dict):
        return None
    agencja = wpis.get("RA")
    if isinstance(agencja, str) and agencja.strip():
        return agencja.strip()[:60]
    if wpis.get("status") == "DOI does not exist":
        return NIE_ISTNIEJE
    return None
