"""Wyszukiwanie odpowiedników rekordów BPP w repozytorium DSpace 7+ przez
publiczne (anonimowe) REST API: ``/server/api/discover/search/objects``.

Nie wymaga logowania — widzimy to, co widzi anonimowy czytelnik
repozytorium. DSpace 6 i starsze (bez ``/server/api``) nie są obsługiwane.

Dopasowanie (FD#658):

- **pewne** — rekord w repozytorium ma ten sam DOI co rekord w BPP,
- **prawdopodobne** — ten sam tytuł (po normalizacji) i ten sam rok.

Wyszukiwarka DSpace służy tylko do zawężenia kandydatów; o dopasowaniu
decyduje porównanie po stronie BPP."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

import requests
from django.utils.html import strip_tags

from dspace_api.links import _frontend_base
from dspace_api.models import PEWNOSC
from import_common.normalization import normalize_doi

USER_AGENT = "BPP (https://github.com/iplweb/bpp)"

# Pola metadanych, w których repozytoria trzymają DOI (różnie bywa).
POLA_DOI = (
    "dc.identifier.doi",
    "dc.identifier.uri",
    "dc.identifier",
    "dc.identifier.other",
)

# Ile słów tytułu wysyłamy do wyszukiwarki (dłuższe zapytania nic nie dają,
# a potrafią przekroczyć limity klauzul Solr).
MAX_SLOW_TYTULU = 20


def normalizuj_tytul(s: str | None) -> str:
    """Tytuł do porównań: bez znaczników HTML, małe litery, bez interpunkcji
    i zbędnych spacji. Polskie litery zostają."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", strip_tags(s)).lower()
    s = re.sub(r"[^\w\s]", " ", s)
    s = s.replace("_", " ")
    return " ".join(s.split())


def _normalizuj_doi_z_wartosci(wartosc: str) -> str | None:
    """DOI z wartości metadanej (``10.x/y``, ``https://doi.org/10.x/y``,
    ``doi:10.x/y``). Wartości bez prefiksu ``10.`` (np. adresy handle)
    odrzucamy."""
    if not wartosc:
        return None
    w = wartosc.strip()
    if w.lower().startswith("doi:"):
        w = w[4:]
    doi = normalize_doi(w)
    if not doi or not doi.startswith("10."):
        return None
    return doi


@dataclass
class RekordDSpace:
    uuid: str
    handle: str
    url: str
    tytul: str
    rok: str
    doi: set = field(default_factory=set)


@dataclass
class Kandydat:
    rekord: RekordDSpace
    pewnosc: str


class PublicznyKlientDSpace:
    """Anonimowy klient wyszukiwarki DSpace 7+ jednej uczelni."""

    def __init__(self, api_endpoint: str, session=None, timeout=30):
        self.api = (api_endpoint or "").strip().rstrip("/")
        self.front = _frontend_base(self.api)
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self.session.headers.setdefault("Accept", "application/json")

    def szukaj(self, zapytanie: str, rozmiar: int = 10) -> list[RekordDSpace]:
        res = self.session.get(
            f"{self.api}/discover/search/objects",
            params={"query": zapytanie, "dsoType": "ITEM", "size": rozmiar},
            timeout=self.timeout,
        )
        res.raise_for_status()
        return self._parsuj(res.json())

    def _parsuj(self, dane: dict) -> list[RekordDSpace]:
        wynik = (dane.get("_embedded") or {}).get("searchResult") or {}
        obiekty = (wynik.get("_embedded") or {}).get("objects") or []
        rekordy = []
        for obiekt in obiekty:
            item = (obiekt.get("_embedded") or {}).get("indexableObject") or {}
            uuid = item.get("uuid")
            if not uuid:
                continue
            metadane = item.get("metadata") or {}

            def wartosci(pole, metadane=metadane):
                return [m.get("value") or "" for m in metadane.get(pole) or []]

            tytuly = wartosci("dc.title")
            daty = wartosci("dc.date.issued")
            doi = set()
            for pole in POLA_DOI:
                for w in wartosci(pole):
                    d = _normalizuj_doi_z_wartosci(w)
                    if d:
                        doi.add(d)
            rekordy.append(
                RekordDSpace(
                    uuid=str(uuid),
                    handle=item.get("handle") or "",
                    url=f"{self.front}/items/{uuid}",
                    tytul=tytuly[0] if tytuly else (item.get("name") or ""),
                    rok=(daty[0][:4] if daty else ""),
                    doi=doi,
                )
            )
        return rekordy

    def szukaj_po_doi(self, doi: str) -> list[RekordDSpace]:
        doi = (doi or "").replace('"', "")
        if not doi:
            return []
        return self.szukaj(f'"{doi}"')

    def szukaj_po_tytule(self, tytul: str) -> list[RekordDSpace]:
        slowa = normalizuj_tytul(tytul).split()[:MAX_SLOW_TYTULU]
        if not slowa:
            return []
        return self.szukaj(" ".join(slowa))


def znajdz_kandydatow(klient: PublicznyKlientDSpace, rec) -> list[Kandydat]:
    """Kandydaci na odpowiednik rekordu ``rec`` w repozytorium.

    Najpierw po DOI (pewne); gdy nic — po tytule i roku (prawdopodobne).
    Gdy po DOI pasuje więcej niż jeden rekord repozytorium, traktujemy je jako
    prawdopodobne — redaktor musi wybrać ręcznie."""
    doi = _normalizuj_doi_z_wartosci(getattr(rec, "doi", None) or "")
    if doi:
        zgodne = [r for r in klient.szukaj_po_doi(doi) if doi in r.doi]
        if zgodne:
            pewnosc = PEWNOSC.PEWNE if len(zgodne) == 1 else PEWNOSC.PRAWDOPODOBNE
            return [Kandydat(r, pewnosc) for r in zgodne]

    tytul = normalizuj_tytul(getattr(rec, "tytul_oryginalny", ""))
    rok = getattr(rec, "rok", None)
    if not tytul or not rok:
        return []
    return [
        Kandydat(r, PEWNOSC.PRAWDOPODOBNE)
        for r in klient.szukaj_po_tytule(tytul)
        if normalizuj_tytul(r.tytul) == tytul and r.rok == str(rok)
    ]
