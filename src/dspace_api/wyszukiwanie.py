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
import time
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlparse

import requests
from django.core.exceptions import ValidationError
from django.utils.html import strip_tags

from bpp.util.bezpieczny_http import json_odpowiedzi, wczytaj_cialo
from dspace_api.links import _frontend_base
from dspace_api.models import PEWNOSC
from dspace_api.polaczenie import przypnij_adres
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

# Ile pozycji na stronę przy pobieraniu całego repozytorium (domyślny limit
# rozmiaru strony REST API DSpace to 100).
ROZMIAR_STRONY_REPOZYTORIUM = 100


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


def _json_z_limitem(res, timeout):
    """JSON odpowiedzi z limitem rozmiaru i czasu odczytu ciała (nie ufamy
    rozmiarowi odpowiedzi repozytorium) i odporny na złośliwe zagnieżdżenie."""
    if isinstance(res, requests.Response):
        wczytaj_cialo(res, termin=time.monotonic() + 2 * timeout)
    return json_odpowiedzi(res)


class PublicznyKlientDSpace:
    """Anonimowy klient wyszukiwarki DSpace 7+ jednej uczelni."""

    def __init__(self, api_endpoint: str, session=None, timeout=30, adres_ip=""):
        self.api = (api_endpoint or "").strip().rstrip("/")
        self.front = _frontend_base(self.api)
        self.timeout = timeout
        if session is None:
            session = requests.Session()
            # Bez HTTPS_PROXY/.netrc ze środowiska.
            session.trust_env = False
        self.session = session
        # Połączenie bezpośrednie po IP (``Uczelnia.dspace_adres_ip``).
        przypnij_adres(self.session, self.api, adres_ip)
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self.session.headers.setdefault("Accept", "application/json")

    def _discover(self, params: dict) -> dict:
        res = self.session.get(
            f"{self.api}/discover/search/objects",
            params={"dsoType": "ITEM", **params},
            timeout=self.timeout,
            # Wyniki wyszukiwania nie przekierowują; przekierowanie
            # ominęłoby walidację adresu repozytorium.
            allow_redirects=False,
            stream=True,
        )
        if res.is_redirect is True:
            res.close()
            raise requests.HTTPError(
                f"Repozytorium przekierowało wyszukiwanie (HTTP {res.status_code}).",
                response=res,
            )
        res.raise_for_status()
        return _json_z_limitem(res, self.timeout)

    def szukaj(self, zapytanie: str, rozmiar: int = 10) -> list[RekordDSpace]:
        return self._parsuj(self._discover({"query": zapytanie, "size": rozmiar}))

    @staticmethod
    def _strona(dane: dict) -> dict:
        wynik = (dane.get("_embedded") or {}).get("searchResult") or {}
        return wynik.get("page") or {}

    def liczba_rekordow(self) -> int:
        """Ile pozycji (ITEM) widzi w repozytorium anonimowy czytelnik."""
        dane = self._discover({"size": 1})
        return int(self._strona(dane).get("totalElements") or 0)

    def wszystkie_rekordy(self, rozmiar: int = ROZMIAR_STRONY_REPOZYTORIUM):
        """Wszystkie pozycje repozytorium (publiczne), strona po stronie."""
        strona = 0
        while True:
            dane = self._discover({"size": rozmiar, "page": strona})
            rekordy = self._parsuj(dane)
            yield from rekordy
            info = self._strona(dane)
            stron = int(info.get("totalPages") or 0)
            strona += 1
            if not rekordy or strona >= stron:
                return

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


class IndeksRepozytorium:
    """Całe repozytorium w pamięci, z tym samym interfejsem wyszukiwania co
    :class:`PublicznyKlientDSpace` (``szukaj_po_doi``, ``szukaj_po_tytule``).

    Używany, gdy taniej jest pobrać całe repozytorium (kilka zapytań po
    ``ROZMIAR_STRONY_REPOZYTORIUM`` pozycji) niż pytać wyszukiwarkę
    o każdy rekord BPP osobno. :func:`znajdz_kandydatow` działa na nim bez
    zmian, więc reguły pewności są te same; po tytule indeks znajduje
    nawet więcej, bo nie zależy od kolejności wyników wyszukiwarki."""

    def __init__(self, rekordy):
        self.po_doi: dict[str, list[RekordDSpace]] = {}
        self.po_tytule: dict[str, list[RekordDSpace]] = {}
        self.liczba = 0
        for r in rekordy:
            self.liczba += 1
            for doi in r.doi:
                self.po_doi.setdefault(doi, []).append(r)
            tytul = normalizuj_tytul(r.tytul)
            if tytul:
                self.po_tytule.setdefault(tytul, []).append(r)

    def szukaj_po_doi(self, doi: str) -> list[RekordDSpace]:
        return list(self.po_doi.get(_normalizuj_doi_z_wartosci(doi) or "", []))

    def szukaj_po_tytule(self, tytul: str) -> list[RekordDSpace]:
        return list(self.po_tytule.get(normalizuj_tytul(tytul), []))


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


# --- Adres repozytorium wpisany przez redaktora -----------------------------

# Ścieżki frontu DSpace 7+ (Angular) — gdy ktoś wklei adres podstrony
# repozytorium, obcinamy ją i zostawiamy adres bazowy instalacji.
SCIEZKI_FRONTU = (
    "home",
    "items",
    "entities",
    "handle",
    "search",
    "browse",
    "communities",
    "collections",
    "community-list",
    "statistics",
    "login",
)


def normalizuj_adres_api_dspace(adres: str) -> str:
    """Adres API DSpace 7+ (``…/server/api``) z adresu wpisanego przez
    redaktora: strony repozytorium (``https://repo.uczelnia.pl``), dowolnej
    jej podstrony, adresu ``…/server`` albo już adresu API.

    Nie łączy się z siecią. Pusty adres → pusty napis."""
    adres = (adres or "").strip()
    if not adres:
        return ""
    if "://" not in adres:
        adres = f"https://{adres}"
    parsed = urlparse(adres)
    sciezka = parsed.path or ""

    if "/server/api" in sciezka:
        sciezka = sciezka[: sciezka.index("/server/api")]
    else:
        segmenty = [s for s in sciezka.split("/") if s]
        if segmenty and segmenty[-1] == "server":
            segmenty = segmenty[:-1]
        for i, segment in enumerate(segmenty):
            if segment in SCIEZKI_FRONTU:
                segmenty = segmenty[:i]
                break
        sciezka = "/" + "/".join(segmenty) if segmenty else ""

    sciezka = sciezka.rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc}{sciezka}/server/api"


def sprawdz_api_dspace(api: str, session=None, timeout=15, adres_ip="") -> dict:
    """Sprawdź, czy pod ``api`` odpowiada REST API DSpace 7+ (główny
    dokument API zawiera klucz ``dspaceServer``). Zwraca ten dokument.

    Adres musi być wcześniej zwalidowany (``waliduj_url_integracji``).
    Przekierowań nie śledzimy — omijałyby walidację adresu. Rzuca
    ``ValidationError`` z komunikatem dla redaktora."""
    if session is None:
        session = requests.Session()
        session.trust_env = False
    session = przypnij_adres(session, api, adres_ip)
    try:
        res = session.get(
            api,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=timeout,
            allow_redirects=False,
            stream=True,
        )
        res.raise_for_status()
        dane = _json_z_limitem(res, timeout)
    except (requests.RequestException, ValueError):
        raise ValidationError(
            f"Pod adresem {api} nie odpowiada API repozytorium DSpace. "
            "Sprawdź adres — wpisz adres strony głównej repozytorium, np. "
            "https://repozytorium.uczelnia.pl. Obsługiwany jest DSpace 7 "
            "lub nowszy."
        ) from None
    if not isinstance(dane, dict) or "dspaceServer" not in dane:
        raise ValidationError(
            f"Adres {api} odpowiada, ale to nie jest API repozytorium DSpace 7 "
            "lub nowszego. Starsze wersje DSpace (6 i wcześniejsze) nie są "
            "obsługiwane."
        )
    return dane
