"""Dostawca „EPO (patenty)” — patent po numerze publikacji z EPO OPS.

Europejski Urząd Patentowy udostępnia dane bibliograficzne patentów
(EP, WO, PL i większość urzędów krajowych — baza DOCDB) przez Open Patent
Services (OPS) v3.2. Dostęp wymaga darmowej rejestracji i pary
klucz/sekret aplikacji (``DJANGO_BPP_EPO_OPS_KEY``/``DJANGO_BPP_EPO_OPS_SECRET``);
bez nich dostawca jest niewidoczny.

Przebieg:

1. token OAuth2 (client credentials) z ``/auth/accesstoken`` — ważny ok.
   20 minut, trzymany w cache Django,
2. ``/rest-services/published-data/publication/<format>/<numer>/biblio`` —
   XML w formacie „exchange” (tytuły w wielu językach, twórcy, zgłaszający,
   numery i daty publikacji oraz zgłoszenia, streszczenie).

Wynik idzie istniejącą ścieżką patentową importera
(``publication_type="patent"`` → ``bpp.Patent``), tą samą co BibTeX
``@patent``.
"""

import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.translation import gettext as _

from bpp.util import bezpieczny_http
from bpp.util.bezpieczny_http import json_odpowiedzi, odrzuc_dtd

from ..bledy_polaczenia import zglos_blad_polaczenia
from . import DataProvider, FetchedPublication, InputMode, register_provider

logger = logging.getLogger(__name__)

NAZWA = "EPO"
ZRODLO = "EPO OPS"

OPS_BASE = "https://ops.epo.org/3.2"
OPS_TOKEN_URL = f"{OPS_BASE}/auth/accesstoken"
OPS_BIBLIO_URL = (
    f"{OPS_BASE}/rest-services/published-data/publication/{{fmt}}/{{nr}}/biblio"
)

#: Margines (s) odjęty od czasu ważności tokenu, żeby nie użyć tokenu,
#: który wygaśnie w trakcie zapytania.
TOKEN_MARGINES = 60
TOKEN_DOMYSLNA_WAZNOSC = 1200

EX = "{http://www.epo.org/exchange}"

#: Rodzaje dokumentów (pierwsza litera kodu „kind”) oznaczające udzielone
#: prawo: B — patent, C — patent po sprzeciwie/korekcie, Y — prawo ochronne
#: na wzór użytkowy (PL).
RODZAJE_UDZIELONE = frozenset("BCY")

#: Kody krajów najczęstsze w bibliografiach polskich uczelni. Inne kody
#: zostają jako sam kod.
KRAJE = {
    "PL": "Polska",
    "EP": "Europejski Urząd Patentowy",
    "WO": "Światowa Organizacja Własności Intelektualnej (WIPO)",
    "US": "Stany Zjednoczone",
    "DE": "Niemcy",
    "GB": "Wielka Brytania",
    "FR": "Francja",
    "JP": "Japonia",
    "CN": "Chiny",
    "KR": "Korea Południowa",
    "CZ": "Czechy",
    "UA": "Ukraina",
}

# Kraj (2 litery), numer (cyfry), opcjonalny kod rodzaju (litera + cyfra).
_NUMER_RE = re.compile(r"^([A-Z]{2})(\d{4,12})([A-Z]\d?)?$")
# WO w zapisie „rok/numer kolejny”: WO 2020/123456 A1, WO2004/01234.
_WO_SLASH_RE = re.compile(r"^WO(\d{4})/(\d{1,6})([A-Z]\d?)?$")
_ZNAKI_DO_USUNIECIA = re.compile(r"[\s.,\-]")


class BladEpo(Exception):
    """Oczekiwany błąd OPS — komunikat nadaje się dla redaktora."""


@dataclass(frozen=True)
class NumerPatentu:
    kraj: str
    numer: str
    rodzaj: str | None = None

    def __str__(self):
        return f"{self.kraj}{self.numer}{self.rodzaj or ''}"


def normalizuj_numer(tekst: str) -> NumerPatentu | None:
    """Rozpoznaj numer publikacji patentu w swobodnym zapisie.

    Przyjmuje m.in. ``EP1234567``, ``EP 1 234 567 B1``, ``ep1234567a1``,
    ``PL123456B1``, ``WO2020123456``, ``WO 2020/123456 A1``. Zwraca
    ``None``, gdy napis nie wygląda na numer publikacji.
    """
    if not tekst:
        return None
    s = _ZNAKI_DO_USUNIECIA.sub("", tekst.strip().upper())
    m = _WO_SLASH_RE.match(s)
    if m:
        rok, kolejny, rodzaj = m.groups()
        return NumerPatentu("WO", f"{rok}{int(kolejny):06d}", rodzaj)
    m = _NUMER_RE.match(s)
    if not m:
        return None
    kraj, numer, rodzaj = m.groups()
    return NumerPatentu(kraj, numer, rodzaj)


def _sciezki_biblio(nr: NumerPatentu) -> list[str]:
    """Adresy ``/biblio`` do sprawdzenia, w kolejności.

    Z kodem rodzaju: format ``docdb`` (``EP.1234567.B1``) — jednoznaczny.
    Bez kodu: najpierw ``epodoc`` (``EP1234567``), który zwraca wszystkie
    publikacje pod tym numerem (A1, B1…), a gdyby OPS go odrzucił — ``docdb``
    bez rodzaju.
    """
    if nr.rodzaj:
        return [
            OPS_BIBLIO_URL.format(
                fmt="docdb", nr=quote(f"{nr.kraj}.{nr.numer}.{nr.rodzaj}")
            )
        ]
    return [
        OPS_BIBLIO_URL.format(fmt="epodoc", nr=quote(f"{nr.kraj}{nr.numer}")),
        OPS_BIBLIO_URL.format(fmt="docdb", nr=quote(f"{nr.kraj}.{nr.numer}")),
    ]


# --- Konfiguracja i token ---------------------------------------------------


def epo_skonfigurowane() -> bool:
    return bool(
        getattr(settings, "EPO_OPS_KEY", None)
        and getattr(settings, "EPO_OPS_SECRET", None)
    )


def _timeout() -> int:
    return getattr(settings, "EPO_OPS_TIMEOUT", 30)


def _klucz_cache_tokenu() -> str:
    # Klucz cache zależy od klucza aplikacji — zmiana konfiguracji nie
    # użyje tokenu wydanego dla poprzedniego konta. Sam klucz nie trafia
    # do cache w jawnej postaci.
    skrot = hashlib.sha256(settings.EPO_OPS_KEY.encode()).hexdigest()[:16]
    return f"importer_publikacji:epo_ops_token:{skrot}"


def _pobierz_token(odswiez: bool = False) -> str:
    klucz_cache = _klucz_cache_tokenu()
    if not odswiez:
        token = cache.get(klucz_cache)
        if token:
            return token

    resp = bezpieczny_http.post(
        OPS_TOKEN_URL,
        auth=(settings.EPO_OPS_KEY, settings.EPO_OPS_SECRET),
        data={"grant_type": "client_credentials"},
        headers={"Accept": "application/json"},
        timeout=_timeout(),
    )
    if resp.status_code in (400, 401, 403):
        logger.warning(
            "EPO OPS odrzucił klucz aplikacji: HTTP %s %s",
            resp.status_code,
            resp.text[:500],
        )
        raise BladEpo(
            f"EPO OPS odrzucił klucz lub sekret aplikacji (HTTP {resp.status_code})."
            " Administrator: sprawdź DJANGO_BPP_EPO_OPS_KEY i _SECRET."
        )
    if resp.status_code != 200:
        raise BladEpo(
            f"Serwer EPO OPS zwrócił błąd przy logowaniu (HTTP {resp.status_code}). "
            "Spróbuj ponownie później."
        )
    try:
        dane = json_odpowiedzi(resp)
    except ValueError as e:
        raise BladEpo("EPO OPS zwrócił nieczytelną odpowiedź przy logowaniu.") from e
    if not isinstance(dane, dict):
        raise BladEpo("EPO OPS zwrócił nieczytelną odpowiedź przy logowaniu.")
    token = dane.get("access_token")
    if not token:
        raise BladEpo("EPO OPS nie wydał tokenu dostępu. Spróbuj ponownie później.")
    try:
        waznosc = int(dane.get("expires_in") or TOKEN_DOMYSLNA_WAZNOSC)
    except (TypeError, ValueError):
        waznosc = TOKEN_DOMYSLNA_WAZNOSC
    cache.set(klucz_cache, token, max(waznosc - TOKEN_MARGINES, 30))
    return token


# --- Zapytania o dane bibliograficzne ---------------------------------------


def _komunikat_limitu(resp) -> str:
    powod = resp.headers.get("X-Rejection-Reason", "")
    sterowanie = resp.headers.get("X-Throttling-Control", "")
    if "quota" in powod.lower():
        return (
            f"Wyczerpano limit zapytań konta EPO OPS ({powod}). Spróbuj "
            "później — limit godzinowy odnawia się co godzinę, tygodniowy "
            "co tydzień."
        )
    szczegol = f" ({sterowanie})" if sterowanie else ""
    return (
        f"EPO OPS chwilowo ogranicza liczbę zapytań{szczegol}. "
        "Odczekaj minutę i spróbuj ponownie."
    )


def _zapytaj(url: str, token: str):
    return bezpieczny_http.get(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/xml",
        },
        timeout=_timeout(),
    )


def _token_niewazny(resp) -> bool:
    if resp.status_code == 401:
        return True
    return resp.status_code == 400 and "access_token" in resp.text.lower()


def pobierz_xml_biblio(nr: NumerPatentu) -> str | None:
    """XML ``/biblio`` dla numeru albo ``None``, gdy EPO go nie zna.

    Rzuca ``BladEpo`` (limit, błąd serwera, zły klucz) i wyjątki
    ``requests`` (sieć).
    """
    token = _pobierz_token()
    for url in _sciezki_biblio(nr):
        resp = _zapytaj(url, token)
        if _token_niewazny(resp):
            # Token mógł wygasnąć przed czasem z cache — jedno odświeżenie.
            token = _pobierz_token(odswiez=True)
            resp = _zapytaj(url, token)
        if resp.status_code == 200:
            return resp.text
        if resp.status_code in (403, 429):
            raise BladEpo(_komunikat_limitu(resp))
        if resp.status_code in (400, 404):
            # 404 — brak publikacji; 400 — format numeru odrzucony przez
            # ten wariant zapytania. Próbujemy następnego wariantu.
            continue
        raise BladEpo(
            f"Serwer EPO OPS zwrócił błąd (HTTP {resp.status_code}). "
            "Spróbuj ponownie później."
        )
    return None


# --- Parsowanie XML ---------------------------------------------------------


def _parsuj_xml(tekst: str) -> ET.Element:
    # OPS nie używa DTD ani encji; ich obecność to nie jest odpowiedź OPS —
    # odrzucamy, zanim parser cokolwiek rozwinie.
    try:
        odrzuc_dtd(tekst)
    except ValueError as e:
        raise BladEpo("EPO OPS zwrócił nieoczekiwaną odpowiedź (DTD w XML).") from e
    try:
        return ET.fromstring(tekst)
    except ET.ParseError as e:
        raise BladEpo("EPO OPS zwrócił nieczytelną odpowiedź XML.") from e


def _tekst(el) -> str:
    if el is None:
        return ""
    return " ".join("".join(el.itertext()).split())


def _document_id(ref, typ: str) -> dict:
    """Pola ``document-id`` o danym ``document-id-type`` z referencji."""
    if ref is None:
        return {}
    for doc_id in ref.findall(f"{EX}document-id"):
        if doc_id.get("document-id-type") == typ:
            return {
                pole: _tekst(doc_id.find(f"{EX}{pole}"))
                for pole in ("country", "doc-number", "kind", "date")
            }
    return {}


def _data_iso(yyyymmdd: str) -> str | None:
    if len(yyyymmdd) == 8 and yyyymmdd.isdigit():
        return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"
    return None


def _wybierz_tytul(biblio) -> tuple[str, str | None]:
    """Tytuł polski, potem angielski, potem pierwszy dostępny."""
    tytuly = {}
    for el in biblio.findall(f"{EX}invention-title"):
        tekst = _tekst(el)
        if tekst:
            tytuly.setdefault((el.get("lang") or "").lower(), tekst)
    for jezyk in ("pl", "en"):
        if jezyk in tytuly:
            return tytuly[jezyk], jezyk
    for jezyk, tekst in tytuly.items():
        return tekst, jezyk or None
    return "", None


def _popraw_wielkosc(czesc: str) -> str:
    """``NOWAK`` → ``Nowak``, ``KOWALSKA-NOWAK`` → ``Kowalska-Nowak``.

    Zapis mieszany (``McDonald``, ``van der Berg``) zostaje bez zmian.
    """
    if czesc.isupper():
        return czesc.title()
    return czesc


def rozdziel_osobe(nazwa: str) -> dict | None:
    """Imię/nazwisko z zapisu EPO.

    Zapis ``original`` ma przecinek: ``NOWAK, Jan`` → nazwisko „Nowak”,
    imiona „Jan”. Zapis ``epodoc`` go nie ma i ma kod kraju:
    ``NOWAK JAN [PL]`` — pierwszy wyraz to nazwisko, reszta to imiona
    (jak w BPP: ``Autor.nazwisko`` + ``Autor.imiona``).
    """
    nazwa = re.sub(r"\s*\[[A-Z]{2}\]\s*$", "", nazwa or "").strip(" ,;")
    if not nazwa:
        return None
    if "," in nazwa:
        nazwisko, _, imiona = nazwa.partition(",")
    else:
        nazwisko, _, imiona = nazwa.partition(" ")
    nazwisko = " ".join(nazwisko.split()).strip(" ,")
    imiona = " ".join(imiona.replace(",", " ").split())
    if not nazwisko:
        return None
    return {
        "family": " ".join(_popraw_wielkosc(c) for c in nazwisko.split(" ")),
        "given": " ".join(_popraw_wielkosc(c) for c in imiona.split(" ") if c),
    }


def _osoby(parties, grupa: str, element: str, nazwa_el: str) -> list[str]:
    """Nazwy osób z ``parties/<grupa>/<element>``, w kolejności ``sequence``.

    Dla każdej pozycji wolimy zapis ``original`` (z przecinkiem i małymi
    literami), a gdy go brak — ``epodoc``/``docdb``.
    """
    if parties is None:
        return []
    kontener = parties.find(f"{EX}{grupa}")
    if kontener is None:
        return []
    wg_numeru: dict[str, dict[str, str]] = {}
    kolejnosc = []
    for el in kontener.findall(f"{EX}{element}"):
        nr = el.get("sequence") or str(len(kolejnosc) + 1)
        if nr not in wg_numeru:
            wg_numeru[nr] = {}
            kolejnosc.append(nr)
        nazwa = _tekst(el.find(f"{EX}{nazwa_el}/{EX}name"))
        if nazwa:
            wg_numeru[nr].setdefault(el.get("data-format") or "", nazwa)

    def klucz(nr):
        return (0, int(nr)) if nr.isdigit() else (1, nr)

    wynik = []
    for nr in sorted(kolejnosc, key=klucz):
        warianty = wg_numeru[nr]
        nazwa = (
            warianty.get("original")
            or warianty.get("epodoc")
            or warianty.get("docdb")
            or next(iter(warianty.values()), "")
        )
        if nazwa:
            wynik.append(nazwa)
    return wynik


def _wybierz_dokument(dokumenty: list, nr: NumerPatentu):
    """Dokument odpowiadający zapytaniu.

    Z kodem rodzaju — dokładnie ten rodzaj. Bez kodu — udzielone prawo
    (B/C/Y), a gdy go brak, pierwsza publikacja (zgłoszenie).
    """
    if nr.rodzaj:
        for d in dokumenty:
            if (d.get("kind") or "").upper() == nr.rodzaj:
                return d
    for d in dokumenty:
        if (d.get("kind") or "")[:1].upper() in RODZAJE_UDZIELONE:
            return d
    return dokumenty[0] if dokumenty else None


def _rodzaj_prawa(kraj: str, rodzaj: str) -> str:
    """Nazwa z ``Rodzaj_Prawa_Patentowego`` (baseline) dla kodu rodzaju.

    U/Y — wzór użytkowy (PL, DE); S — wzór przemysłowy (US design);
    pozostałe — wynalazek.
    """
    litera = rodzaj[:1]
    if litera in ("U", "Y"):
        return "wzór użytkowy"
    if litera == "S" and kraj == "US":
        return "wzór przemysłowy"
    return "wynalazek"


def jurysdykcja(kraj: str) -> str:
    nazwa = KRAJE.get(kraj)
    return f"{nazwa} ({kraj})" if nazwa else kraj


def publikacja_z_xml(tekst: str, nr: NumerPatentu) -> FetchedPublication | None:
    """Zamień XML ``/biblio`` z OPS na ``FetchedPublication`` patentu."""
    root = _parsuj_xml(tekst)
    dokumenty = root.findall(f".//{EX}exchange-document")
    dokument = _wybierz_dokument(dokumenty, nr)
    if dokument is None:
        return None

    biblio = dokument.find(f"{EX}bibliographic-data")
    if biblio is None:
        return None

    tytul, jezyk = _wybierz_tytul(biblio)
    if not tytul:
        return None

    kraj = (dokument.get("country") or nr.kraj).upper()
    numer = dokument.get("doc-number") or nr.numer
    rodzaj = (dokument.get("kind") or nr.rodzaj or "").upper()

    pub_ref = biblio.find(f"{EX}publication-reference")
    pub_docdb = _document_id(pub_ref, "docdb")
    data_publikacji = _data_iso(
        pub_docdb.get("date") or _document_id(pub_ref, "epodoc").get("date", "")
    )

    app_ref = biblio.find(f"{EX}application-reference")
    app_docdb = _document_id(app_ref, "docdb")
    app_epodoc = _document_id(app_ref, "epodoc")
    app_original = _document_id(app_ref, "original")
    numer_zgloszenia = None
    if app_original.get("doc-number"):
        numer_zgloszenia = app_original["doc-number"]
        if not re.match(r"^[A-Z]", numer_zgloszenia):
            numer_zgloszenia = f"{app_docdb.get('country') or kraj}{numer_zgloszenia}"
    elif app_epodoc.get("doc-number"):
        numer_zgloszenia = app_epodoc["doc-number"]
    elif app_docdb.get("doc-number"):
        numer_zgloszenia = (
            f"{app_docdb.get('country') or kraj}{app_docdb['doc-number']}"
        )
    data_zgloszenia = _data_iso(
        app_docdb.get("date")
        or app_epodoc.get("date", "")
        or app_original.get("date", "")
    )

    udzielony = rodzaj[:1] in RODZAJE_UDZIELONE
    numer_publikacji = f"{kraj}{numer}{rodzaj}"

    parties = biblio.find(f"{EX}parties")
    autorzy = [
        osoba
        for nazwa in _osoby(parties, "inventors", "inventor", "inventor-name")
        if (osoba := rozdziel_osobe(nazwa))
    ]
    zglaszajacy = [
        re.sub(r"\s*\[[A-Z]{2}\]\s*$", "", n).strip(" ,")
        for n in _osoby(parties, "applicants", "applicant", "applicant-name")
    ]

    streszczenie = None
    streszczenia = {
        (el.get("lang") or "").lower(): _tekst(el)
        for el in dokument.findall(f"{EX}abstract")
        if _tekst(el)
    }
    for j in ("pl", "en"):
        if j in streszczenia:
            streszczenie = streszczenia[j]
            break
    else:
        streszczenie = next(iter(streszczenia.values()), None)

    return FetchedPublication(
        raw_data={
            "epo_ops": True,
            "numer": str(nr),
            "numer_publikacji": numer_publikacji,
            "rodzaj": rodzaj,
            "xml": tekst,
        },
        title=tytul,
        year=int(data_publikacji[:4]) if data_publikacji else None,
        authors=autorzy,
        publication_type="patent",
        language=jezyk,
        abstract=streszczenie,
        url=(
            "https://worldwide.espacenet.com/patent/search?q=pn%3D"
            f"{quote(numer_publikacji)}"
        ),
        extra={
            "numer_publikacji": numer_publikacji,
            "data_publikacji": data_publikacji,
        },
        patent_number=numer_zgloszenia,
        patent_grant_number=f"{kraj}{numer}" if udzielony else None,
        filing_date=data_zgloszenia,
        grant_date=data_publikacji if udzielony else None,
        patent_type=_rodzaj_prawa(kraj, rodzaj),
        patent_holder="; ".join(z for z in zglaszajacy if z) or None,
        jurisdiction=jurysdykcja(kraj),
    )


# --- Dostawca ---------------------------------------------------------------


@register_provider
class EpoProvider(DataProvider):
    @classmethod
    def dostepny(cls) -> bool:
        return epo_skonfigurowane()

    @property
    def name(self) -> str:
        return NAZWA

    @property
    def choice_label(self) -> str:
        return _("EPO — patent po numerze publikacji")

    @property
    def identifier_label(self) -> str:
        return _("Numer publikacji patentu")

    @property
    def input_mode(self) -> str:
        return InputMode.IDENTIFIER

    @property
    def input_placeholder(self) -> str:
        return _("np. EP1234567B1, PL123456B1, WO2020123456")

    @property
    def input_help_text(self) -> str:
        return _(
            "Numer publikacji patentu lub zgłoszenia: kod kraju, numer "
            "i opcjonalnie kod rodzaju (A1, B1…), np. EP 1 234 567 B1, "
            "PL123456B1, WO 2020/123456. Dane pobiera Europejski Urząd "
            "Patentowy (Espacenet)."
        )

    @property
    def icon(self) -> str:
        return "fi-lightbulb"

    @property
    def landing_caption(self) -> str:
        return _("Patent po numerze publikacji (EP, WO, PL…) z bazy EPO.")

    def validate_identifier(self, identifier: str) -> str | None:
        nr = normalizuj_numer(identifier)
        return str(nr) if nr else None

    def identifier_error(self, identifier: str) -> str | None:
        return _(
            "To nie wygląda na numer publikacji patentu. Podaj dwuliterowy kod "
            "kraju i numer, opcjonalnie z kodem rodzaju, np. EP1234567B1, "
            "PL123456B1 albo WO2020123456."
        )

    def fetch(self, identifier: str) -> FetchedPublication | None:
        nr = normalizuj_numer(identifier)
        if nr is None:
            self.komunikat_braku = self.identifier_error(identifier)
            return None
        if not epo_skonfigurowane():
            self.komunikat_braku = (
                "Import z EPO jest wyłączony — brak klucza EPO OPS w konfiguracji "
                "serwera. Zgłoś to administratorowi."
            )
            return None

        try:
            xml = pobierz_xml_biblio(nr)
            if xml is None:
                self.nieznany_identyfikator = True
                self.komunikat_braku = (
                    f"Europejski Urząd Patentowy nie zna publikacji {nr}. "
                    "Sprawdź kod kraju, numer i kod rodzaju (np. B1 zamiast A1) "
                    "— albo podaj sam numer bez kodu rodzaju."
                )
                return None
            wynik = publikacja_z_xml(xml, nr)
        except BladEpo as e:
            self.komunikat_braku = str(e)
            return None
        except requests.RequestException as e:
            self.komunikat_braku = zglos_blad_polaczenia(ZRODLO, e, numer=str(nr))
            return None

        if wynik is None:
            self.komunikat_braku = (
                f"Odpowiedź EPO dla publikacji {nr} nie zawiera tytułu "
                "wynalazku — nie da się z niej utworzyć rekordu."
            )
        return wynik
