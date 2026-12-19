"""Łączenie źródeł danych w imporcie publikacji (FD#512).

Import zaczyna się od jednego źródła (dostawcy), ale żadne nie ma kompletu
danych: CrossRef nie zna identyfikatorów PBN ani oświadczeń, PBN często nie
ma streszczenia, licencji czy numerów ORCID. Dlatego zaraz po pobraniu
danych importer sam sprawdza pozostałe źródła:

* import zaczęty POZA PBN (CrossRef, DSpace, strona WWW, BibTeX) — szuka
  pracy w PBN po DOI, a dla książek także po ISBN,
* import zaczęty POZA CrossRef (PBN, DSpace, strona WWW, BibTeX) — pobiera
  dane z CrossRef po DOI,
* każdy import z DOI — szuka pracy w repozytorium DSpace uczelni (gdy
  uczelnia ma ustawiony adres API DSpace). Z repozytorium nie bierzemy
  danych, tylko odpowiednik: link do pracy w repozytorium, zapisywany
  przy tworzeniu rekordu w BPP (``Odpowiednik_DSpace``).

Z drugiego źródła bierzemy WYŁĄCZNIE to, czego brakuje w pierwszym — dane
źródła wybranego przez redaktora nigdy nie są nadpisywane. Co skąd przyszło,
zapisujemy w ``normalized_data[KLUCZ_ZRODEL]`` i pokazujemy w kreatorze.

Gdy praca jest w PBN, dochodzi trzecie źródło: profil instytucji w PBN,
z którego pochodzą dyscypliny z oświadczeń autorów.

Błąd drugiego źródła nigdy nie przerywa importu — wpis dostaje stan
„nie sprawdzono” z powodem, a import idzie dalej na danych pierwszego.
"""

import html
import itertools
import logging
import re
import time
from types import SimpleNamespace

import requests
from django.conf import settings
from django.utils.translation import gettext_noop
from pbn_client.const import DELETED

from bpp import const
from bpp.util.isbn import warianty_isbn
from bpp.zglaszanie_bledow import capture_exception
from import_common.normalization import (
    normalize_doi,
    normalize_nazwisko_do_porownania,
)
from import_common.zgodnosc_osob import zapisy_zgodne

from .models import ImportedAuthor, ImportSession
from .pbn_siec import NiepoprawnyPbnUid
from .providers import TYPY_Z_WLASNYMI_REDAKTORAMI

logger = logging.getLogger(__name__)

#: Klucz w ``ImportSession.normalized_data`` z listą sprawdzonych źródeł.
KLUCZ_ZRODEL = "zrodla_dodatkowe"

# Nazwy źródeł, nazwy pól i komunikaty poniżej trafiają do danych sesji
# (``normalized_data[KLUCZ_ZRODEL]``) i służą do porównań — zapisujemy je
# po polsku, a kreator tłumaczy je przy wyświetlaniu (``gettext_noop``
# tylko oznacza je do katalogu tłumaczeń).
ZRODLO_PBN = "PBN"
ZRODLO_CROSSREF = "CrossRef"
ZRODLO_PROFIL = gettext_noop("profil instytucji w PBN")
ZRODLO_DSPACE = gettext_noop("repozytorium DSpace")
#: Dostawca „Plik PDF” (metadane odczytane przez GROBID).
ZRODLO_PDF = gettext_noop("Plik PDF")

#: Klucz w ``ImportSession.matched_data`` z pewnym odpowiednikiem pracy
#: w repozytorium DSpace uczelni (``handle``, ``uuid``, ``url``).
KLUCZ_DSPACE = "dspace_odpowiednik"

STAN_ZNALEZIONO = "znaleziono"
STAN_BRAK = "brak"
STAN_NIEJEDNOZNACZNE = "niejednoznaczne"
STAN_NIE_SPRAWDZONO = "nie_sprawdzono"

#: Pola ``FetchedPublication`` uzupełniane z drugiego źródła → nazwa
#: pokazywana redaktorowi. Tytułu nie ma tu celowo: to po nim (i po DOI)
#: redaktor rozpoznaje pracę, więc zawsze pochodzi ze źródła, które wybrał.
POLA_DO_UZUPELNIENIA = (
    ("doi", "DOI"),
    ("year", gettext_noop("rok")),
    ("publication_type", gettext_noop("typ publikacji")),
    ("source_title", gettext_noop("tytuł źródła")),
    ("source_abbreviation", gettext_noop("skrót źródła")),
    ("issn", "ISSN"),
    ("e_issn", "e-ISSN"),
    ("isbn", "ISBN"),
    ("e_isbn", "e-ISBN"),
    ("publisher", gettext_noop("wydawca")),
    ("language", gettext_noop("język")),
    ("abstract", gettext_noop("streszczenie")),
    ("volume", gettext_noop("tom")),
    ("issue", gettext_noop("numer")),
    ("pages", gettext_noop("strony")),
    ("url", gettext_noop("adres WWW")),
    ("license_url", gettext_noop("licencja")),
    ("keywords", gettext_noop("słowa kluczowe")),
)

#: To samo dla kluczy słownika ``FetchedPublication.extra``.
POLA_EXTRA_DO_UZUPELNIENIA = (
    ("article_number", gettext_noop("numer artykułu")),
    ("original_title", gettext_noop("tytuł oryginalny")),
    ("dostep_dnia", gettext_noop("dostęp dnia")),
    ("doi_nadrzednego", gettext_noop("DOI wydawnictwa nadrzędnego")),
    # FD#722: PBN jako drugie źródło (import po DOI z CrossRef).
    ("pbn_open_access", gettext_noop("dane Open Access")),
)

#: Ile wyników jednego zapytania o ISBN czytamy — do rozstrzygnięcia „jedna
#: praca czy kilka” wystarczy garść, a wynik PBN potrafi mieć wiele stron.
_MAKS_WYNIKOW_ISBN = 5


#: Timeout (połączenie, odczyt) w sekundach dla zapytań do drugiego źródła.
#: Celowo krótki: drugie źródło jest dodatkiem i nie może wstrzymać importu.
#: Nadpisywalny ustawieniem ``IMPORTER_DRUGIE_ZRODLO_TIMEOUT``.
DOMYSLNY_TIMEOUT_DRUGIEGO_ZRODLA = (5, 15)


def timeout_drugiego_zrodla():
    return getattr(
        settings, "IMPORTER_DRUGIE_ZRODLO_TIMEOUT", DOMYSLNY_TIMEOUT_DRUGIEGO_ZRODLA
    )


def jedna_szybka_proba(client):
    """Przestaw TEN egzemplarz klienta PBN na krótki timeout i jedną próbę.

    Zwykły klient ponawia nieudane połączenie 15 razy z timeoutem do 120 s
    — dobre dla synchronizacji w tle, zabójcze dla importu: niedostępny PBN
    wstrzymałby na kilka minut każdy import, także ten po DOI z CrossRef,
    który PBN-u wcale nie potrzebuje. Zmiana dotyczy tylko przekazanego
    egzemplarza; inne moduły dostają klienta z domyślnym zachowaniem.
    """
    from .pbn_siec import utwardz_klienta_pbn

    client.transport.timeout = timeout_drugiego_zrodla()
    # Jedna próba GET i bezpieczny klient HTTP (limity rozmiaru i czasu, bez
    # proxy ze środowiska) — także dla POST z wyszukiwania.
    return utwardz_klienta_pbn(client)


def _wpis(zrodlo, stan, **reszta):
    return {"zrodlo": zrodlo, "stan": stan, **reszta}


def _komunikat(msgid, **args) -> dict:
    """Pola wpisu z komunikatem dla redaktora.

    ``komunikat`` — tekst po polsku (tak jak dotąd), ``komunikat_i18n`` —
    szablon i dane, z których kreator składa komunikat w języku
    oglądającego (``importer_zrodla_i18n.komunikat_zrodla``).
    """
    tekst = msgid % args if args else msgid
    return {"komunikat": tekst, "komunikat_i18n": {"msgid": msgid, "args": args}}


def _puste(wartosc) -> bool:
    return wartosc is None or wartosc == "" or wartosc == []


def _jezyk_rozpoznawalny(kod) -> bool:
    """Czy kod języka z drugiego źródła trafi w słownik języków BPP.

    Nierozpoznawalnego kodu nie przenosimy: zablokowałby wykrywanie języka
    z tytułu, które bez niego by zadziałało.
    """
    from .views.publikacja import _resolve_jezyk

    return _resolve_jezyk(kod) is not None


def uzupelnij_brakujace_pola(glowne, dodatkowe, klucze=None) -> list[str]:
    """Przenieś z ``dodatkowe`` pola, których ``glowne`` nie ma.

    Zwraca nazwy uzupełnionych pól (do pokazania redaktorowi). Niczego nie
    nadpisuje. Do listy ``klucze`` (jeśli podana) dopisuje nazwy pól
    w danych sesji — po nich da się uzupełnienie wycofać, gdy redaktor
    odrzuci pracę, z której pochodzi.
    """
    uzupelnione = []
    klucze = klucze if klucze is not None else []
    for pole, etykieta in POLA_DO_UZUPELNIENIA:
        if not _puste(getattr(glowne, pole, None)):
            continue
        wartosc = getattr(dodatkowe, pole, None)
        if _puste(wartosc):
            continue
        if pole == "language" and not _jezyk_rozpoznawalny(wartosc):
            continue
        setattr(glowne, pole, wartosc)
        if pole == "keywords":
            glowne.extra["keyword_languages"] = dodatkowe.extra.get("keyword_languages")
        uzupelnione.append(etykieta)
        klucze.append(pole)

    for klucz, etykieta in POLA_EXTRA_DO_UZUPELNIENIA:
        wartosc = dodatkowe.extra.get(klucz)
        if _puste(glowne.extra.get(klucz)) and not _puste(wartosc):
            glowne.extra[klucz] = wartosc
            uzupelnione.append(etykieta)
            klucze.append(klucz)
    return uzupelnione


def _klucz_osoby(osoba):
    """``(nazwisko, (imiona…))`` w zapisie do porównań — bez znaków
    diakrytycznych, kropek i wielkości liter."""
    nazwisko = normalize_nazwisko_do_porownania(osoba.get("family") or "")
    imiona = normalize_nazwisko_do_porownania(
        (osoba.get("given") or "").replace(".", " ")
    )
    return nazwisko, tuple(imiona.split())


def _imiona_zgodne(a, b) -> bool:
    """Czy dwa zapisy imion mogą oznaczać tę samą osobę.

    Dwa PEŁNE pierwsze imiona muszą być równe („Jan” to nie „Jerzy”, choć
    inicjał ten sam). Po samym inicjale porównujemy tylko wtedy, gdy
    któraś strona podała inicjał zamiast imienia („J.” ↔ „Jan”).
    """
    if a == b:
        return True
    if not a or not b:
        return False
    pierwsze_a, pierwsze_b = a[0], b[0]
    if len(pierwsze_a) > 1 and len(pierwsze_b) > 1:
        return pierwsze_a == pierwsze_b
    return pierwsze_a[0] == pierwsze_b[0]


def _po_nazwisku(osoby):
    wynik = {}
    for osoba in osoby:
        nazwisko, imiona = _klucz_osoby(osoba)
        if nazwisko:
            wynik.setdefault(nazwisko, []).append((imiona, osoba))
    return wynik


def _jedyna_osoba(kandydaci):
    """Zwróć kandydata, jeśli wszyscy na liście to jedna i ta sama osoba.

    Ta sama osoba bywa na liście dwa razy — jako redaktor i jako autor
    (FD#619); wtedy oba wpisy mają te same identyfikatory i imię.
    """
    if not kandydaci:
        return None
    rozne = {
        (o.get("pbn_uid") or "", o.get("orcid") or "", _klucz_osoby(o))
        for o in kandydaci
    }
    return kandydaci[0] if len(rozne) == 1 else None


def _rola(osoba):
    return osoba.get("typ_ogolny", const.TO_AUTOR)


def _orcid(osoba) -> str:
    return (osoba.get("orcid") or "").strip().upper()


def _orcidy_sprzeczne(a, b) -> bool:
    """Dwa różne, niepuste numery ORCID = na pewno dwie różne osoby."""
    return bool(_orcid(a) and _orcid(b) and _orcid(a) != _orcid(b))


def _ta_sama_osoba(osoba, po_orcid, obcy_po_nazwisku, glowni_po_nazwisku):
    """Znajdź w drugim źródle osobę odpowiadającą ``osoba`` albo ``None``.

    Kolejność: ORCID, potem nazwisko z imieniem (``_imiona_zgodne``;
    identyczny zapis ma pierwszeństwo). Łączymy tylko jednoznacznie w OBIE
    strony: jedna osoba w drugim źródle i jeden wiersz w źródle głównym.
    Przy dwóch „Kowalskich J.” albo dwóch różnych osobach zapisanych
    identycznie wolimy nie uzupełnić nic, niż przypisać identyfikator PBN
    nie tej osobie.

    Sprzeczne numery ORCID wykluczają dopasowanie po nazwisku: „Jan
    Kowalski” z innym ORCID-em to inny Jan Kowalski — a identyfikator osoby
    z PBN ma potem pierwszeństwo przy wyborze autora w BPP, więc pomyłka
    przypisałaby publikację komuś innemu.
    """
    orcid = _orcid(osoba)
    if orcid and orcid in po_orcid:
        # Ten sam ORCID u kilku różnych osób w drugim źródle to błąd danych
        # — nie zgadujemy, której dotyczy.
        druga = _jedyna_osoba(po_orcid[orcid])
        # BPP-3V: ten sam ORCID przy wyraźnie innym nazwisku lub imieniu to
        # błąd jednego ze źródeł, nie ta sama osoba.
        if druga is None or not zapisy_zgodne(
            osoba.get("family"),
            osoba.get("given"),
            druga.get("family"),
            druga.get("given"),
        ):
            return None
        return druga

    nazwisko, imiona = _klucz_osoby(osoba)
    zgodni = [
        (i, o)
        for i, o in obcy_po_nazwisku.get(nazwisko, [])
        if _imiona_zgodne(imiona, i) and not _orcidy_sprzeczne(osoba, o)
    ]
    identyczni = [(i, o) for i, o in zgodni if i == imiona]
    druga = _jedyna_osoba([o for _, o in identyczni or zgodni])
    if druga is None:
        return None

    # Ta sama osoba jako redaktor i autor (FD#619) to dwa wiersze o różnych
    # rolach — liczymy wiersze w obrębie jednej roli.
    imiona_drugiej = _klucz_osoby(druga)[1]
    wiersze = [
        o
        for i, o in glowni_po_nazwisku.get(nazwisko, [])
        if _rola(o) == _rola(osoba)
        and _imiona_zgodne(i, imiona_drugiej)
        and not _orcidy_sprzeczne(o, druga)
    ]
    return druga if len(wiersze) == 1 else None


def _oznacz_pochodzenie(osoby, znacznik):
    """Zapisz przy osobach wziętych w całości z drugiego źródła, skąd są
    ich identyfikatory."""
    if znacznik:
        for osoba in osoby:
            osoba["pochodzenie"] = {
                k: znacznik for k in ("pbn_uid", "orcid") if osoba.get(k)
            }
    return osoby


def _indeks_orcid(osoby):
    wynik = {}
    for osoba in osoby:
        if _orcid(osoba):
            wynik.setdefault(_orcid(osoba), []).append(osoba)
    return wynik


def uzupelnij_autorow(glowne, dodatkowe, znacznik=None) -> dict:
    """Uzupełnij autorom identyfikatory osób w PBN i numery ORCID.

    Lista osób zostaje taka, jak w źródle głównym (kolejność, role, zapis
    nazwisk) — drugie źródło dokłada tylko identyfikatory. Wyjątek: gdy
    źródło główne nie podało ŻADNEJ osoby, bierzemy całą listę z drugiego.

    ``znacznik`` — skąd są dopisywane wartości (identyfikator pracy w PBN
    albo nazwa źródła); trafia do ``osoba["pochodzenie"]`` i dalej do
    ``ImportedAuthor.pochodzenie``, żeby dało się je wycofać po zmianie
    odpowiednika w PBN.

    Zwraca ``{"pbn_uid": n, "orcid": n, "dodani": n}``.
    """
    wynik = {"pbn_uid": 0, "orcid": 0, "dodani": 0}
    obcy = [dict(o) for o in (dodatkowe.authors or [])]
    if not obcy:
        return wynik

    if not glowne.authors:
        glowne.authors = _oznacz_pochodzenie(obcy, znacznik)
        wynik["dodani"] = len(obcy)
        return wynik

    po_orcid = _indeks_orcid(obcy)
    obcy_po_nazwisku = _po_nazwisku(obcy)
    glowni_po_nazwisku = _po_nazwisku(glowne.authors)

    for osoba in glowne.authors:
        druga = _ta_sama_osoba(osoba, po_orcid, obcy_po_nazwisku, glowni_po_nazwisku)
        if druga is None:
            continue
        for klucz in ("pbn_uid", "orcid"):
            if not osoba.get(klucz) and druga.get(klucz):
                osoba[klucz] = druga[klucz]
                wynik[klucz] += 1
                if znacznik:
                    osoba.setdefault("pochodzenie", {})[klucz] = znacznik
    return wynik


def _odpowiednik_po_nazwisku(osoba, obcy_po_nazwisku):
    """Jedyna osoba drugiego źródła o zgodnym nazwisku i imieniu — bez
    patrzenia na ORCID (to on jest tu sprawdzany)."""
    nazwisko, imiona = _klucz_osoby(osoba)
    zgodni = [
        (i, o)
        for i, o in obcy_po_nazwisku.get(nazwisko, [])
        if _imiona_zgodne(imiona, i)
    ]
    identyczni = [(i, o) for i, o in zgodni if i == imiona]
    return _jedyna_osoba([o for _, o in identyczni or zgodni])


def _zapis(osoba) -> str:
    return f"{osoba.get('family') or ''} {osoba.get('given') or ''}".strip()


def porownaj_orcidy(glowne, dodatkowe, popraw=False) -> list[dict]:
    """ORCID-y osób, w których źródło główne nie zgadza się z drugim.

    Rozbieżność to: inny ORCID tej samej osoby w obu źródłach albo ORCID,
    który drugie źródło podaje przy kimś innym. Sam brak ORCID-u w drugim
    źródle rozbieżnością nie jest (Crossref często nie ma ORCID-ów).

    ``popraw`` — przyjmij ORCID z drugiego źródła, gdy ORCID źródła
    głównego drugie źródło przypisuje komuś innemu. Tylko dla PDF-a:
    GROBID łączy ikonki ORCID z nazwiskami po położeniu na stronie
    i potrafi dać ORCID sąsiada osobie, która go nie ma (BPP-3V).
    Kolejność ma znaczenie: wywołuj przed ``uzupelnij_autorow``.
    """
    obcy = list(dodatkowe.authors or [])
    obcy_po_nazwisku = _po_nazwisku(obcy)
    wlasciciel = {_orcid(o): o for o in obcy if _orcid(o)}

    wynik = []
    for pozycja, osoba in enumerate(glowne.authors or [], start=1):
        nasz = _orcid(osoba)
        druga = _odpowiednik_po_nazwisku(osoba, obcy_po_nazwisku)
        jego = _orcid(druga) if druga else ""
        inny_wlasciciel = wlasciciel.get(nasz)
        cudzy = bool(
            nasz
            and inny_wlasciciel is not None
            and inny_wlasciciel is not druga
            and not zapisy_zgodne(
                osoba.get("family"),
                osoba.get("given"),
                inny_wlasciciel.get("family"),
                inny_wlasciciel.get("given"),
            )
        )
        if not cudzy and not (nasz and jego and nasz != jego):
            continue
        poprawiono = popraw and cudzy
        wynik.append(
            {
                "pozycja": pozycja,
                "osoba": _zapis(osoba),
                "orcid_zrodla": nasz,
                "orcid_drugiego": jego,
                "w_drugim_przy": _zapis(inny_wlasciciel) if cudzy else "",
                "poprawiono": poprawiono,
            }
        )
        if poprawiono:
            osoba["orcid"] = jego
            if jego:
                osoba.setdefault("pochodzenie", {})["orcid"] = ZRODLO_CROSSREF
    return wynik


def _polacz(glowne, dodatkowe, wpis) -> dict:
    wpis["klucze"] = []
    wpis["pola"] = uzupelnij_brakujace_pola(glowne, dodatkowe, wpis["klucze"])
    # Dla PBN znacznikiem jest identyfikator pracy (wycofujemy dane
    # konkretnej pracy), dla pozostałych źródeł — nazwa źródła.
    znacznik = wpis["identyfikator"] if wpis["zrodlo"] == ZRODLO_PBN else wpis["zrodlo"]
    wpis["autorzy"] = uzupelnij_autorow(glowne, dodatkowe, znacznik)
    return wpis


# --- PBN jako drugie źródło ---------------------------------------------------


#: Znaczniki w tytułach z CrossRef (``<i>``, ``<sub>``, ``<jats:bold>``). Znak
#: „<” w treści (np. „p < 0,05”) nie jest znacznikiem.
# ``[^<>]*`` zamiast ``[\w:-]*[^<>]*``: ten sam język, ale bez nakładających
# się kwantyfikatorów — czas liniowy także dla „<a<a<a…” bez ``>``.
_ZNACZNIK = re.compile(r"</?[a-z][^<>]*>", re.IGNORECASE)

#: Tytuły dłuższe od tego są przycinane przed porównaniem (tytuł pochodzi
#: z pobranej strony, BibTeX-u albo PDF-a — nie ufamy jego długości).
MAX_DLUGOSC_TYTULU = 2000


def _uproszczony_tytul(tytul) -> str:
    tytul = html.unescape((tytul or "")[: MAX_DLUGOSC_TYTULU * 2])
    tytul = _ZNACZNIK.sub("", tytul)[:MAX_DLUGOSC_TYTULU]
    return "".join(z for z in normalize_nazwisko_do_porownania(tytul) if z.isalnum())


def _ten_sam_tytul(a, b) -> bool:
    a, b = _uproszczony_tytul(a), _uproszczony_tytul(b)
    if not a or not b:
        return False
    # Podtytuł bywa tylko po jednej stronie („Tytuł” ↔ „Tytuł. Podtytuł”).
    return a == b or a.startswith(b) or b.startswith(a)


def _identyfikatory_po_isbn(client, isbny) -> list[str]:
    """Identyfikatory prac w PBN o podanych numerach ISBN (bez powtórzeń).

    ISBN idzie w formie kanonicznej i w obu wariantach (ISBN-10/ISBN-13):
    PBN nie normalizuje zapytania ani nie przelicza wariantów.
    """
    znalezione = []
    warianty = []
    for isbn in isbny:
        for wariant in warianty_isbn(isbn):
            if wariant not in warianty:
                warianty.append(wariant)
    for wariant in warianty:
        wyniki = client.search_publications(isbn=wariant)
        for elem in itertools.islice(wyniki, _MAKS_WYNIKOW_ISBN):
            if not isinstance(elem, dict) or elem.get("status") == DELETED:
                continue
            mongo_id = elem.get("mongoId")
            if mongo_id and mongo_id not in znalezione:
                znalezione.append(mongo_id)
    return znalezione


def _szukaj_w_pbn_po_isbn(client, uczelnia, result):
    """Zwróć ``(dane publikacji | None, wpis | None)`` dla szukania po ISBN."""
    from pbn_api.exceptions import (
        AccessDeniedException,
        HttpException,
        PraceSerwisoweException,
    )

    from .views.pbn_search import _pbn_url

    isbny = [i for i in (result.isbn, result.e_isbn) if isinstance(i, str) and i]
    try:
        znalezione = _identyfikatory_po_isbn(client, isbny)
        if len(znalezione) > 1:
            return None, _wpis(
                ZRODLO_PBN,
                STAN_NIEJEDNOZNACZNE,
                po="ISBN",
                **_komunikat(
                    gettext_noop(
                        "W PBN jest kilka prac o tym numerze ISBN (%(liczba)s). "
                        "Wskaż właściwą w kroku „Sprawdź w innych źródłach”."
                    ),
                    liczba=len(znalezione),
                ),
            )
        if not znalezione:
            return None, None
        # Identyfikator z odpowiedzi PBN — sprawdzamy, zanim trafi do ścieżki.
        from .pbn_siec import pbn_uid_lub_none

        uid = pbn_uid_lub_none(znalezione[0])
        if uid is None:
            return None, None
        dane = client.get_publication_by_id(uid)
    except (
        HttpException,
        AccessDeniedException,
        PraceSerwisoweException,
        requests.RequestException,
    ) as e:
        from .bledy_polaczenia import zglos_blad_polaczenia

        komunikat = zglos_blad_polaczenia(ZRODLO_PBN, e, isbn=isbny)
        return None, _wpis(
            ZRODLO_PBN,
            STAN_NIE_SPRAWDZONO,
            komunikat=f"Wyszukiwanie po ISBN: {komunikat}"[:300],
        )

    from .providers.pbn import _get_current_version_object

    tytul_pbn = (_get_current_version_object(dane) or {}).get("title", "")
    if not _ten_sam_tytul(result.title, tytul_pbn):
        return None, _wpis(
            ZRODLO_PBN,
            STAN_NIEJEDNOZNACZNE,
            po="ISBN",
            url=_pbn_url(uczelnia, znalezione[0]) or "",
            **_komunikat(
                gettext_noop(
                    "W PBN jest praca o tym numerze ISBN, ale o innym tytule: "
                    "„%(tytul)s”. Jeśli to ta sama praca, wskaż ją "
                    "w kroku „Sprawdź w innych źródłach”."
                ),
                tytul=tytul_pbn[:200],
            ),
        )
    return dane, None


def _szukaj_w_pbn(client, uczelnia, result):
    """Znajdź pracę w PBN: po DOI, a książkę także po ISBN.

    Zwraca ``(dane publikacji | None, po_czym, wpis | None)``; ``wpis`` jest
    ustawiony, gdy wynik jest inny niż „znaleziono” i inny niż zwykły brak.
    """
    from .views.pbn_check import _get_pbn_publication_by_doi

    doi = normalize_doi(result.doi) if isinstance(result.doi, str) else None
    if doi:
        dane, blad = _get_pbn_publication_by_doi(client, doi)
        if blad is not None and (blad["pbn_needs_auth"] or blad["pbn_error"]):
            return (
                None,
                None,
                _wpis(
                    ZRODLO_PBN,
                    STAN_NIE_SPRAWDZONO,
                    komunikat=(
                        blad["pbn_error"] or gettext_noop("PBN odmówił dostępu.")
                    )[:300],
                ),
            )
        if isinstance(dane, dict) and dane.get("mongoId"):
            return dane, "DOI", None

    if result.publication_type in TYPY_Z_WLASNYMI_REDAKTORAMI:
        dane, wpis = _szukaj_w_pbn_po_isbn(client, uczelnia, result)
        if dane is not None or wpis is not None:
            return dane, "ISBN", wpis
    return None, None, None


def _dolacz_pbn(session, result) -> dict:
    from .providers.pbn import (
        _get_pbn_client,
        _save_to_pbn_publication,
        publikacja_z_danych_pbn,
    )
    from .views.pbn_search import _pbn_url

    try:
        client = jedna_szybka_proba(_get_pbn_client(session.uczelnia))
    except ValueError:
        # ValueError = uczelnia nie ma skonfigurowanego dostępu do PBN.
        return _wpis(
            ZRODLO_PBN,
            STAN_NIE_SPRAWDZONO,
            **_komunikat(gettext_noop("Dostęp do PBN nie jest skonfigurowany.")),
        )

    dane, po_czym, wpis = _szukaj_w_pbn(client, session.uczelnia, result)
    if wpis is not None:
        return wpis
    if dane is None:
        return _wpis(ZRODLO_PBN, STAN_BRAK)
    if dane.get("status") == DELETED:
        # Pracy usuniętej z PBN nie wiążemy — rekord BPP wskazywałby na
        # publikację, której w PBN już nie ma.
        return _wpis(
            ZRODLO_PBN,
            STAN_BRAK,
            **_komunikat(gettext_noop("W PBN jest tylko usunięty rekord tej pracy.")),
        )

    mongo_id = dane["mongoId"]
    z_pbn = publikacja_z_danych_pbn(dane, mongo_id)
    if z_pbn is None:
        return _wpis(ZRODLO_PBN, STAN_BRAK)

    _save_to_pbn_publication(mongo_id, dane)
    session.matched_data["pbn_mongo_id"] = mongo_id
    return _polacz(
        result,
        z_pbn,
        _wpis(
            ZRODLO_PBN,
            STAN_ZNALEZIONO,
            po=po_czym,
            tytul=z_pbn.title or "",
            identyfikator=mongo_id,
            url=_pbn_url(session.uczelnia, mongo_id) or "",
        ),
    )


# --- CrossRef jako drugie źródło ----------------------------------------------


def _pobierz_z_crossref(doi):
    """Dane pracy z CrossRef albo ``None``, gdy CrossRef nie zna DOI.

    Osobna funkcja, żeby testy mogły podstawić odpowiedź bez sieci.
    """
    from .providers import get_provider

    provider = get_provider(ZRODLO_CROSSREF)
    # Krótszy timeout niż przy imporcie zaczętym od CrossRef: tu CrossRef
    # jest dodatkiem (biblioteka CrossRef sama zapytania nie ponawia).
    provider.timeout = timeout_drugiego_zrodla()
    return provider.fetch(doi)


def _dolacz_crossref(result, popraw_orcidy=False) -> dict | None:
    """Uzupełnij ``result`` danymi z CrossRef. ``None`` = praca bez DOI
    (nie ma o co pytać). ``popraw_orcidy`` — patrz ``porownaj_orcidy``."""
    doi = normalize_doi(result.doi) if isinstance(result.doi, str) else None
    if not doi:
        return None

    try:
        z_crossref = _pobierz_z_crossref(doi)
    except requests.RequestException as e:
        from .bledy_polaczenia import zglos_blad_polaczenia

        return _wpis(
            ZRODLO_CROSSREF,
            STAN_NIE_SPRAWDZONO,
            komunikat=zglos_blad_polaczenia(ZRODLO_CROSSREF, e, doi=doi)[:300],
        )
    if z_crossref is None:
        return _wpis(ZRODLO_CROSSREF, STAN_BRAK)

    rozbieznosci = porownaj_orcidy(result, z_crossref, popraw=popraw_orcidy)
    wpis = _polacz(
        result,
        z_crossref,
        _wpis(
            ZRODLO_CROSSREF,
            STAN_ZNALEZIONO,
            po="DOI",
            tytul=z_crossref.title or "",
            identyfikator=doi,
            url=f"https://doi.org/{doi}",
        ),
    )
    if rozbieznosci:
        wpis["rozbieznosci_orcid"] = rozbieznosci
    return wpis


# --- Repozytorium DSpace uczelni: odpowiednik po DOI --------------------------


def _klient_dspace(api_endpoint, adres_ip=""):
    """Publiczny klient wyszukiwarki repozytorium. Osobna funkcja, żeby testy
    mogły podstawić klienta bez sieci. ``adres_ip`` — połączenie bezpośrednie
    (``Uczelnia.dspace_adres_ip``)."""
    from dspace_api.wyszukiwanie import PublicznyKlientDSpace

    return PublicznyKlientDSpace(
        api_endpoint, timeout=timeout_drugiego_zrodla(), adres_ip=adres_ip
    )


def _dolacz_dspace(session, result) -> dict | None:
    """Znajdź pracę w repozytorium DSpace uczelni po DOI.

    ``None`` (źródło pominięte po cichu) = uczelnia nie ma adresu API DSpace
    albo praca nie ma DOI. Do repozytorium wysyłamy wyłącznie DOI.
    Odpowiednik jest PEWNY tylko przy jednym rekordzie z tym samym DOI —
    jak w wyszukiwaniu odpowiedników (``dspace_api.wyszukiwanie``); wtedy
    trafia do ``session.matched_data[KLUCZ_DSPACE]`` i przy tworzeniu
    rekordu w BPP zapisuje się jako ``Odpowiednik_DSpace``.
    """
    from dspace_api.links import handle_do_zapisu
    from dspace_api.polaczenie import adres_ip_dspace
    from dspace_api.wyszukiwanie import _normalizuj_doi_z_wartosci

    uczelnia = session.uczelnia
    endpoint = (getattr(uczelnia, "dspace_api_endpoint", "") or "").strip()
    if not endpoint:
        return None
    doi = _normalizuj_doi_z_wartosci(result.doi if isinstance(result.doi, str) else "")
    if not doi:
        return None

    start = time.monotonic()
    try:
        rekordy = _klient_dspace(endpoint, adres_ip_dspace(uczelnia)).szukaj_po_doi(doi)
    except (requests.RequestException, ValueError):
        # ValueError: odpowiedź, która nie jest JSON-em. Repozytorium to
        # dodatek — import idzie dalej bez odpowiednika.
        logger.warning(
            "Sesja importu %s: repozytorium DSpace (%s) nie odpowiedziało "
            "na zapytanie o DOI %s (%.1f s)",
            session.pk,
            endpoint,
            doi,
            time.monotonic() - start,
            exc_info=True,
        )
        return _wpis(
            ZRODLO_DSPACE,
            STAN_NIE_SPRAWDZONO,
            **_komunikat(
                gettext_noop(
                    "Repozytorium nie odpowiedziało — spróbuj później "
                    "albo wskaż odpowiednik ręcznie w formularzu pracy."
                )
            ),
        )
    logger.info(
        "Sesja importu %s: repozytorium DSpace sprawdzone po DOI w %.1f s",
        session.pk,
        time.monotonic() - start,
    )

    zgodne = [r for r in rekordy if doi in r.doi]
    if not zgodne:
        return _wpis(ZRODLO_DSPACE, STAN_BRAK)
    if len(zgodne) > 1:
        return _wpis(
            ZRODLO_DSPACE,
            STAN_NIEJEDNOZNACZNE,
            **_komunikat(
                gettext_noop(
                    "W repozytorium jest %(liczba)s rekordów z tym DOI — "
                    "odpowiednik trzeba wskazać ręcznie w formularzu pracy."
                ),
                liczba=len(zgodne),
            ),
        )

    rekord = zgodne[0]
    handle = handle_do_zapisu(uczelnia, rekord.handle)
    session.matched_data[KLUCZ_DSPACE] = {
        "handle": handle,
        "uuid": rekord.uuid,
        "url": rekord.url,
    }
    return _wpis(
        ZRODLO_DSPACE,
        STAN_ZNALEZIONO,
        po="DOI",
        tytul=rekord.tytul or "",
        identyfikator=handle or rekord.uuid,
        url=rekord.url,
    )


def _bezpiecznie(session, zrodlo, funkcja, *args):
    """Wywołaj dołączenie jednego źródła tak, by jego awaria nie zabrała
    redaktorowi danych, które już ma (ani nie zablokowała kolejnego
    źródła)."""
    try:
        return funkcja(*args)
    except Exception:
        logger.exception(
            "Sesja importu %s: błąd łączenia ze źródłem %s", session.pk, zrodlo
        )
        capture_exception()
        return _wpis(
            zrodlo,
            STAN_NIE_SPRAWDZONO,
            **_komunikat(
                gettext_noop("Nieoczekiwany błąd podczas sprawdzania tego źródła.")
            ),
        )


def polacz_zrodla(session, result, znak_zycia=None) -> list[dict]:
    """Sprawdź pozostałe źródła i uzupełnij ``result`` tym, czego mu brakuje.

    Import spoza PBN sprawdza PBN; każdy import poza zaczętym od CrossRef
    sprawdza CrossRef (gdy praca ma DOI); każdy import z DOI sprawdza
    repozytorium DSpace uczelni (gdy ma ustawiony adres API).

    Wywoływane w zadaniu pobierania, zaraz po odpowiedzi dostawcy i PRZED
    dopasowaniem typu, języka i autorów — dzięki temu identyfikator osoby
    w PBN dociągnięty do autora z CrossRef od razu służy do dopasowania.

    ``znak_zycia`` — wywoływane przed każdym źródłem; zadanie pobierania
    odświeża nim ``modified`` sesji, żeby wolne źródło nie zostało wzięte
    za zawieszone zadanie.

    Zmienia ``result`` w miejscu oraz ``session.matched_data`` (odpowiednik
    pracy w PBN i w repozytorium DSpace). Zwraca listę wpisów dla
    ``normalized_data[KLUCZ_ZRODEL]``.
    """
    # Ponowienie pobierania zaczyna od zera — odpowiednik z poprzedniej
    # próby mógł dotyczyć innej odpowiedzi dostawcy.
    session.matched_data.pop("pbn_mongo_id", None)
    session.matched_data.pop(KLUCZ_DSPACE, None)

    # Patent nie trafia do PBN i nie ma DOI w CrossRef.
    if result.publication_type == "patent":
        return []

    wpisy = []
    if session.provider_name == ZRODLO_PBN:
        # Praca pobrana z PBN ma w PBN odpowiednik z definicji.
        mongo_id = result.extra.get("pbn_uid")
        if mongo_id:
            session.matched_data["pbn_mongo_id"] = mongo_id
    else:
        # Najpierw PBN: książka znaleziona po ISBN może dopiero stamtąd
        # dostać numer DOI, o który zapytamy CrossRef.
        if znak_zycia is not None:
            znak_zycia()
        wpisy.append(_bezpiecznie(session, ZRODLO_PBN, _dolacz_pbn, session, result))

    if session.provider_name != ZRODLO_CROSSREF:
        if znak_zycia is not None:
            znak_zycia()
        wpisy.append(
            _bezpiecznie(
                session,
                ZRODLO_CROSSREF,
                _dolacz_crossref,
                result,
                session.provider_name == ZRODLO_PDF,
            )
        )

    # Na końcu: DOI mógł dopiero przyjść z PBN.
    if znak_zycia is not None:
        znak_zycia()
    wpisy.append(_bezpiecznie(session, ZRODLO_DSPACE, _dolacz_dspace, session, result))
    return [w for w in wpisy if w is not None]


# --- Profil instytucji w PBN: dyscypliny z oświadczeń -------------------------


class NiekompletneOswiadczenia(Exception):
    """PBN podał oświadczenia, których nie udało się zapisać w komplecie."""


def _pobierz_oswiadczenia_pracy(client, pub, uczelnia) -> int:
    """Podmień lokalną kopię oświadczeń instytucji dla jednej pracy.

    Robi to samo, co ``download_statements_of_publication`` klienta PBN, ale
    z kontrolą kompletności: zapis pojedynczego oświadczenia potrafi zostać
    PO CICHU pominięty (PBN zwraca błąd 500 przy pobieraniu osoby, pracy
    albo instytucji, której nie ma w lokalnej kopii). Tamta funkcja
    zatwierdziłaby wtedy usunięcie starego zestawu i zostawiła niepełny
    nowy. Tu niepełny wynik wycofuje całą podmianę — lepsza nieświeża
    kopia niż dziurawa. Zwraca liczbę oświadczeń.
    """
    from django.db import transaction

    from pbn_api.models import OswiadczenieInstytucji
    from pbn_integrator.utils import zapisz_oswiadczenie_instytucji

    from .pbn_siec import pbn_uid_do_zapytania

    # ``pub.pk`` trafia do zapytania (``?publicationId=`` + id) bez kodowania.
    elementy = [
        dict(e)
        for e in client.get_institution_statements_of_single_publication(
            pbn_uid_do_zapytania(pub.pk)
        )
    ]

    def lokalne():
        # Multi-hosted: tylko oświadczenia instytucji tej uczelni — jak
        # w ``download_statements_of_publication``.
        qs = OswiadczenieInstytucji.objects.filter(publicationId_id=pub.pk)
        if uczelnia is not None and uczelnia.pbn_uid_id is not None:
            qs = qs.filter(institutionId_id=uczelnia.pbn_uid_id)
        return qs

    with transaction.atomic():
        lokalne().delete()
        for element in elementy:
            # ``zapisz_…`` zmienia słownik w miejscu — dajemy mu kopię.
            zapisz_oswiadczenie_instytucji(dict(element), None, client=client)
        oczekiwane = len({e.get("id") for e in elementy})
        zapisane = lokalne().count()
        if zapisane < oczekiwane:
            raise NiekompletneOswiadczenia(
                f"praca {pub.pk}: PBN podał {oczekiwane} oświadczeń, "
                f"zapisano {zapisane}"
            )
    return zapisane


def _odswiez_oswiadczenia(session, user, mongo_id) -> str:
    """Pobierz z PBN aktualne oświadczenia instytucji dla tej pracy.

    Profil instytucji wymaga osobistego tokenu PBN redaktora. Bez niego
    (albo gdy PBN odmówi) zostają oświadczenia z lokalnej kopii danych PBN.
    Zwraca opis, skąd są oświadczenia.
    """
    from pbn_api.exceptions import (
        AccessDeniedException,
        HttpException,
        PraceSerwisoweException,
        WillNotExportError,
    )
    from pbn_api.models import Publication

    from .views.pbn_search import _operator_pbn_logged_in

    lokalne = OSWIADCZENIA_LOKALNE
    if not _operator_pbn_logged_in(user, session.uczelnia):
        return lokalne
    pub = Publication.objects.filter(pk=mongo_id).first()
    if pub is None:
        return lokalne
    try:
        client = jedna_szybka_proba(
            session.uczelnia.pbn_client(user.pbn_token_dla(session.uczelnia))
        )
        _pobierz_oswiadczenia_pracy(client, pub, session.uczelnia)
    except (
        HttpException,
        AccessDeniedException,
        PraceSerwisoweException,
        WillNotExportError,
        NiekompletneOswiadczenia,
        NiepoprawnyPbnUid,
        requests.RequestException,
    ) as e:
        logger.warning("PBN: nie udało się pobrać oświadczeń pracy %s: %s", mongo_id, e)
        return lokalne
    return gettext_noop("pobrane z PBN")


def _dyscyplina_z_oswiadczenia(oswiadczenie):
    from bpp.models import Dyscyplina_Naukowa

    try:
        return oswiadczenie.get_bpp_discipline()
    except (Dyscyplina_Naukowa.DoesNotExist, KeyError, TypeError):
        # Dyscyplina spoza słownika BPP albo oświadczenie bez nazwy
        # dyscypliny — nie ma czego podpowiedzieć.
        return None


#: Rola osoby w importerze → typ oświadczenia w PBN.
_TYP_OSWIADCZENIA = {const.TO_AUTOR: "AUTHOR", const.TO_REDAKTOR: "EDITOR"}


def _oswiadczenia_po_osobie(session) -> dict:
    """Oświadczenia instytucji dla pracy tej sesji z lokalnej kopii danych
    PBN: ``{(identyfikator osoby, typ oświadczenia): oświadczenie}``."""
    from pbn_api.models import OswiadczenieInstytucji

    mongo_id = (session.matched_data or {}).get("pbn_mongo_id")
    if not mongo_id or session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT:
        return {}

    oswiadczenia = OswiadczenieInstytucji.objects.filter(publicationId_id=mongo_id)
    uczelnia = session.uczelnia
    if uczelnia is not None and uczelnia.pbn_uid_id:
        oswiadczenia = oswiadczenia.filter(institutionId_id=uczelnia.pbn_uid_id)
    return {(o.personId_id, o.type): o for o in oswiadczenia}


def _dyscyplina_z_pbn(po_osobie, imported):
    """Dyscyplina z oświadczenia autora w PBN albo ``None``."""
    if imported.matched_autor is None:
        return None
    # Dopasowany autor BPP jest pewniejszy niż identyfikator z danych
    # dostawcy: przy ręcznym wyborze redaktora mogą wskazywać różne osoby.
    osoba = imported.matched_autor.pbn_uid_id or imported.pbn_uid
    oswiadczenie = po_osobie.get((osoba, _TYP_OSWIADCZENIA.get(imported.typ_ogolny)))
    if oswiadczenie is None:
        return None
    return _dyscyplina_z_oswiadczenia(oswiadczenie)


#: Powody, dla których dyscypliny z oświadczenia nie da się przyjąć.
INNE_PRZYPISANIE = "inne_przypisanie"
SPOZA_UCZELNI = "spoza_uczelni"
BEZ_DOPISYWANIA = "bez_dopisywania"


def _przeszkoda_dla_dyscypliny(session, imported, dyscyplina, rok) -> str | None:
    """Dlaczego dyscypliny z oświadczenia nie da się zapisać w rekordzie
    pracy — albo ``None``, gdy się da.

    Te same reguły, co przy tworzeniu rekordu: autor z przypisaniem na rok
    pracy musi mieć w nim tę dyscyplinę (FD#623, ``INNE_PRZYPISANIE``);
    autor bez przypisania dostanie je przy tworzeniu rekordu tylko jako
    autor uczelni (FD#620, FD#640; inaczej ``SPOZA_UCZELNI``) i tylko gdy
    uczelnia nie wyłączyła dopisywania dyscyplin (``BEZ_DOPISYWANIA``).
    Oświadczenia,
    którego nie da się zapisać, nie przyjmujemy — zablokowałoby utworzenie
    pracy — ale redaktor widzi je przy autorze (``uwagi_o_dyscyplinach``).
    """
    from django.db.models import Q

    from bpp.models import Autor_Dyscyplina

    from .dyscypliny import (
        _uczelnia_autora,
        dopisywanie_dozwolone_dla,
        ma_przypisanie_na_rok,
    )

    autor = imported.matched_autor
    if not rok:
        return None
    if ma_przypisanie_na_rok(autor, rok):
        zgodne = (
            Autor_Dyscyplina.objects.filter(autor=autor, rok=rok)
            .filter(
                Q(dyscyplina_naukowa=dyscyplina) | Q(subdyscyplina_naukowa=dyscyplina)
            )
            .exists()
        )
        return None if zgodne else INNE_PRZYPISANIE
    if not autor.jest_autorem_uczelni(_uczelnia_autora(session, imported)):
        return SPOZA_UCZELNI
    if not dopisywanie_dozwolone_dla(session, imported):
        return BEZ_DOPISYWANIA
    return None


def zastosuj_dyscypliny_z_profilu(session, tylko=None) -> dict:
    """Ustaw dopasowanym autorom dyscypliny z oświadczeń w profilu instytucji.

    Bez sieci — czyta lokalną kopię oświadczeń. Oświadczenie z PBN jest
    mocniejsze niż domysł „autor ma jedną dyscyplinę”, ale nigdy nie
    nadpisuje wyboru redaktora ani dyscypliny ze zgłoszenia publikacji.
    Zwraca ``{"dyscypliny": ustawione, "pominiete": …, "pominiete_spoza": …}``:
    ``pominiete`` to oświadczenia niezgodne z przypisaniem dyscyplin autora
    w BPP na rok pracy, ``pominiete_spoza`` — oświadczenia autorów bez
    przypisania na ten rok, którzy nie są autorami uczelni,
    ``pominiete_bez_dopisywania`` — autorów uczelni bez przypisania na ten
    rok, gdy uczelnia wyłączyła dopisywanie dyscyplin.

    ``tylko`` — identyfikatory wierszy autorów, do których ograniczyć
    działanie (np. właśnie utworzeni autorzy); ``None`` = wszyscy.
    """
    wynik = {
        "dyscypliny": 0,
        "pominiete": 0,
        "pominiete_spoza": 0,
        "pominiete_bez_dopisywania": 0,
    }
    po_osobie = _oswiadczenia_po_osobie(session)
    if not po_osobie:
        return wynik

    mongo_id = session.matched_data["pbn_mongo_id"]
    rok = (session.normalized_data or {}).get("year")
    Zrodlo = ImportedAuthor.DyscyplinaSource
    licznik = {
        INNE_PRZYPISANIE: "pominiete",
        SPOZA_UCZELNI: "pominiete_spoza",
        BEZ_DOPISYWANIA: "pominiete_bez_dopisywania",
    }
    wiersze = session.authors.filter(matched_autor__isnull=False)
    if tylko is not None:
        wiersze = wiersze.filter(pk__in=tylko)
    for imported in wiersze.select_related(
        "matched_autor", "matched_jednostka__uczelnia"
    ):
        if imported.dyscyplina_source in (Zrodlo.MANUAL, Zrodlo.ZGLOSZENIE):
            continue
        dyscyplina = _dyscyplina_z_pbn(po_osobie, imported)
        if dyscyplina is None:
            continue
        przeszkoda = _przeszkoda_dla_dyscypliny(session, imported, dyscyplina, rok)
        if przeszkoda is not None:
            wynik[licznik[przeszkoda]] += 1
            continue
        imported.matched_dyscyplina = dyscyplina
        imported.dyscyplina_source = Zrodlo.PBN_PROFIL
        imported.pochodzenie = {**imported.pochodzenie, "dyscyplina": mongo_id}
        imported.save(
            update_fields=["matched_dyscyplina", "dyscyplina_source", "pochodzenie"]
        )
        wynik["dyscypliny"] += 1
    return wynik


OSWIADCZENIA_LOKALNE = gettext_noop("z lokalnej kopii danych PBN")


def _odpowiednik_do_profilu(session):
    """Identyfikator pracy w PBN, dla której czytamy profil instytucji."""
    mongo_id = (session.matched_data or {}).get("pbn_mongo_id")
    if not mongo_id or session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT:
        return None
    return mongo_id


def odswiez_oswiadczenia_profilu(session, user) -> str | None:
    """Część sieciowa: pobierz z PBN aktualne oświadczenia tej pracy.

    Zwraca opis, skąd są oświadczenia, albo ``None``, gdy praca nie ma
    odpowiednika w PBN. Zmienia wyłącznie lokalną kopię danych PBN — stanu
    sesji nie dotyka, więc zadanie pobierania może ją wołać bez blokady.
    """
    mongo_id = _odpowiednik_do_profilu(session)
    if mongo_id is None:
        return None
    try:
        return _odswiez_oswiadczenia(session, user, mongo_id)
    except Exception:
        # Jak w ``polacz_zrodla``: dodatek nie może wywrócić importu.
        # Nieudane odświeżenie nie rusza lokalnej kopii (podmiana jest
        # atomowa), więc dyscypliny bierzemy z niej.
        logger.exception(
            "Sesja importu %s: błąd pobierania oświadczeń z profilu instytucji",
            session.pk,
        )
        capture_exception()
        return OSWIADCZENIA_LOKALNE


def zastosuj_profil_instytucji(session, skad) -> dict | None:
    """Część zapisująca stan sesji: dyscypliny z oświadczeń → autorzy.

    ``skad`` — wynik ``odswiez_oswiadczenia_profilu``. Zwraca wpis dla
    ``normalized_data[KLUCZ_ZRODEL]`` (``None`` bez odpowiednika w PBN).
    """
    if _odpowiednik_do_profilu(session) is None:
        return None
    wynik = zastosuj_dyscypliny_z_profilu(session)
    return _wpis(
        ZRODLO_PROFIL,
        STAN_ZNALEZIONO if wynik["dyscypliny"] else STAN_BRAK,
        oswiadczenia=skad or OSWIADCZENIA_LOKALNE,
        **wynik,
    )


def dolacz_profil_instytucji(session, user) -> dict | None:
    """Dociągnij dyscypliny z oświadczeń w profilu instytucji w PBN.

    ``None``, gdy praca nie ma odpowiednika w PBN (nie ma czego sprawdzać).
    """
    skad = odswiez_oswiadczenia_profilu(session, user)
    return zastosuj_profil_instytucji(session, skad)


def _dyscypliny_ze_zgloszenia(session) -> dict:
    """``{pk autora BPP: dyscyplina}`` ze zgłoszenia publikacji tej sesji."""
    from .views.authors import _zgloszenie_dla_prefilla

    zgloszenie = _zgloszenie_dla_prefilla(session)
    if zgloszenie is None:
        return {}

    from zglos_publikacje.models import Zgloszenie_Publikacji_Autor

    return {
        zpa.autor_id: zpa.dyscyplina_naukowa
        for zpa in Zgloszenie_Publikacji_Autor.objects.filter(
            rekord=zgloszenie, autor__isnull=False, dyscyplina_naukowa__isnull=False
        ).select_related("dyscyplina_naukowa")
    }


def _dyscypliny_na_rok(autorzy, rok) -> dict:
    """``{pk autora BPP: [dyscypliny przypisane na rok]}``."""
    from bpp.models import Autor_Dyscyplina

    wynik = {}
    if not rok:
        return wynik
    for ad in Autor_Dyscyplina.objects.filter(
        rok=rok, autor_id__in=autorzy
    ).select_related("dyscyplina_naukowa", "subdyscyplina_naukowa"):
        wynik.setdefault(ad.autor_id, []).extend(
            d
            for d in (ad.dyscyplina_naukowa, ad.subdyscyplina_naukowa)
            if d is not None
        )
    return wynik


def uwagi_o_dyscyplinach(session) -> dict:
    """Rozbieżności między dyscypliną z oświadczenia w PBN a pozostałymi
    źródłami — do pokazania przy autorze w kroku „Dopasowanie autorów”.

    Zwraca ``{pk wiersza autora: uwaga}`` tylko dla autorów, u których coś
    się nie zgadza. ``uwaga`` to słownik:

    * ``pbn`` — dyscyplina z oświadczenia w profilu instytucji,
    * ``przyjeta`` — dyscyplina, z którą autor trafi do rekordu (lub ``None``),
    * ``zgloszenie`` — dyscyplina ze zgłoszenia publikacji, gdy jest inna
      niż w PBN,
    * ``na_rok`` — dyscypliny przypisane autorowi w BPP na rok pracy, gdy
      nie ma wśród nich tej z PBN (wtedy to ostrzeżenie: takiej dyscypliny
      nie da się zapisać w rekordzie, a PBN zapewne nie przyjmie
      oświadczenia z inną),
    * ``spoza_uczelni`` — autor nie ma przypisania na rok pracy i nie jest
      autorem uczelni, więc dyscypliny z PBN nie przyjęto,
    * ``bez_dopisywania`` — autor uczelni nie ma przypisania na rok pracy,
      a uczelnia wyłączyła dopisywanie dyscyplin, więc dyscypliny z PBN nie
      przyjęto,
    * ``rok`` — rok pracy.

    Liczone przy wyświetlaniu, z bieżącego stanu bazy — niczego nie zmienia.
    """
    po_osobie = _oswiadczenia_po_osobie(session)
    if not po_osobie:
        return {}

    rok = (session.normalized_data or {}).get("year")
    wiersze = list(
        session.authors.filter(matched_autor__isnull=False).select_related(
            "matched_autor", "matched_dyscyplina", "matched_jednostka__uczelnia"
        )
    )

    ze_zgloszenia = _dyscypliny_ze_zgloszenia(session)
    na_rok = _dyscypliny_na_rok([w.matched_autor_id for w in wiersze], rok)

    uwagi = {}
    for imported in wiersze:
        z_pbn = _dyscyplina_z_pbn(po_osobie, imported)
        if z_pbn is None:
            continue
        uwaga = {"pbn": z_pbn, "przyjeta": imported.matched_dyscyplina, "rok": rok}
        w_zgloszeniu = ze_zgloszenia.get(imported.matched_autor_id)
        if w_zgloszeniu is not None and w_zgloszeniu != z_pbn:
            uwaga["zgloszenie"] = w_zgloszeniu
        przypisane = na_rok.get(imported.matched_autor_id)
        if przypisane and z_pbn not in przypisane:
            uwaga["na_rok"] = przypisane
        elif imported.matched_dyscyplina != z_pbn:
            przeszkoda = _przeszkoda_dla_dyscypliny(session, imported, z_pbn, rok)
            if przeszkoda == SPOZA_UCZELNI:
                uwaga["spoza_uczelni"] = True
            elif przeszkoda == BEZ_DOPISYWANIA:
                uwaga["bez_dopisywania"] = True
        if len(uwaga) > 3:
            uwagi[imported.pk] = uwaga
    return uwagi


def tytul_w_zrodle(session, wpis) -> dict | None:
    """Tytuł pracy w drugim źródle i czy różni się od tytułu importowanej pracy.

    Wpisy sesji sprzed zapisywania tytułu: PBN czytamy z lokalnej kopii.
    """
    if wpis.get("stan") != STAN_ZNALEZIONO:
        return None
    tytul = wpis.get("tytul")
    if not tytul and wpis.get("zrodlo") == ZRODLO_PBN and wpis.get("identyfikator"):
        praca = _publikacja_odpowiednika(wpis["identyfikator"])
        tytul = praca.title if praca else ""
    if not tytul:
        return None
    dane = session.normalized_data or {}
    wlasne = [t for t in (dane.get("title"), dane.get("original_title")) if t]
    return {
        "tytul": tytul,
        "inny": bool(wlasne) and not any(_ten_sam_tytul(t, tytul) for t in wlasne),
    }


# --- Jedyna osoba bez pary ----------------------------------------------------


def _publikacja_odpowiednika(mongo_id):
    """Dane pracy z lokalnej kopii PBN (bez sieci) albo ``None``."""
    from pbn_api.models import Publication

    from .providers.pbn import publikacja_z_danych_pbn

    pub = Publication.objects.filter(pk=mongo_id).first()
    if pub is None or not isinstance(pub.versions, list):
        return None
    return publikacja_z_danych_pbn(
        {"mongoId": mongo_id, "versions": pub.versions}, mongo_id
    )


def _osoba_z_wiersza(wiersz) -> dict:
    return {
        "family": wiersz.family_name,
        "given": wiersz.given_name,
        "orcid": wiersz.orcid,
        "pbn_uid": wiersz.pbn_uid,
        "typ_ogolny": wiersz.typ_ogolny,
    }


def pozostale_osoby_z_pbn(session) -> dict:
    """Podpowiedzi dla wierszy, których importer nie umiał połączyć z PBN.

    Zdarza się, że dostawca ma w danych błąd (np. samo imię w polu
    nazwiska) i autora nie da się rozpoznać, choć wszyscy pozostali są już
    połączeni. Gdy w danej roli zostaje DOKŁADNIE jeden wiersz i DOKŁADNIE
    jedna osoba z PBN, to zapewne ta sama osoba — ale tylko zapewne, więc
    to podpowiedź do zatwierdzenia, nigdy automat.

    Zwraca ``{pk wiersza: osoba z PBN}``. Bez sieci; niczego nie zmienia.
    """
    mongo_id = (session.matched_data or {}).get("pbn_mongo_id")
    if not mongo_id:
        return {}
    z_pbn = _publikacja_odpowiednika(mongo_id)
    if z_pbn is None or not z_pbn.authors:
        return {}

    wiersze = list(session.authors.select_related("matched_autor"))
    osoby_wierszy = {w.pk: _osoba_z_wiersza(w) for w in wiersze}
    po_orcid = _indeks_orcid(z_pbn.authors)
    obcy_po_nazwisku = _po_nazwisku(z_pbn.authors)
    glowni_po_nazwisku = _po_nazwisku(osoby_wierszy.values())

    def uid_pary(wiersz):
        if wiersz.pbn_uid:
            return wiersz.pbn_uid
        if wiersz.matched_autor and wiersz.matched_autor.pbn_uid_id:
            return wiersz.matched_autor.pbn_uid_id
        druga = _ta_sama_osoba(
            osoby_wierszy[wiersz.pk], po_orcid, obcy_po_nazwisku, glowni_po_nazwisku
        )
        return druga.get("pbn_uid") if druga else None

    podpowiedzi = {}
    for rola in (const.TO_AUTOR, const.TO_REDAKTOR):
        osoby = {
            o["pbn_uid"]: o
            for o in z_pbn.authors
            if _rola(o) == rola and o.get("pbn_uid")
        }
        w_roli = [w for w in wiersze if w.typ_ogolny == rola]
        zajete = {w.pk: uid_pary(w) for w in w_roli}
        bez_pary = [w for w in w_roli if zajete[w.pk] not in osoby]
        wolne = [o for uid, o in osoby.items() if uid not in zajete.values()]
        # Choć jedna para musi się zgadzać — inaczej to mogą być po prostu
        # dwie różne prace.
        if len(bez_pary) != 1 or len(wolne) != 1 or len(w_roli) < 2:
            continue
        wiersz, osoba = bez_pary[0], wolne[0]
        # Autora wybranego ręcznie, który ma odpowiednik w PBN, nie ruszamy
        # (``zajete``); bez odpowiednika podpowiedź może go uzupełnić.
        if zajete[wiersz.pk] or _orcidy_sprzeczne(osoby_wierszy[wiersz.pk], osoba):
            continue
        podpowiedzi[wiersz.pk] = osoba
    return podpowiedzi


def przyjmij_osobe_z_pbn(session, imported, pbn_uid) -> bool:
    """Wpisz wierszowi dane podpowiedzianej osoby z PBN i dopasuj go od nowa.

    ``pbn_uid`` — osoba, którą widział redaktor; ``False``, gdy podpowiedź
    jest już inna. Dotychczasowy zapis zostaje w ``pochodzenie``, żeby dało
    się go przywrócić po zmianie odpowiednika w PBN.
    """
    from .views.authors import _dopasuj_ponownie, _prefill_dyscypliny_z_zgloszen

    osoba = pozostale_osoby_z_pbn(session).get(imported.pk)
    if osoba is None or osoba["pbn_uid"] != pbn_uid:
        return False

    mongo_id = session.matched_data["pbn_mongo_id"]
    pochodzenie = {
        **(imported.pochodzenie or {}),
        "pbn_uid": mongo_id,
        "zapis": mongo_id,
        "poprzedni_zapis": {
            pole: getattr(imported, pole)
            for pole in ("family_name", "given_name", "zapisany_jako")
        },
    }
    reczne = imported.match_status == ImportedAuthor.MatchStatus.MANUAL
    stary_zapis = f"{imported.family_name} {imported.given_name}".strip()
    imported.family_name = (osoba.get("family") or "").strip()[:255]
    imported.given_name = (osoba.get("given") or "").strip()[:255]
    # Zapis zmieniony ręcznie przez redaktora zostaje.
    if imported.zapisany_jako in ("", stary_zapis):
        imported.zapisany_jako = (
            f"{imported.family_name} {imported.given_name}".strip()[:512]
        )
    imported.pbn_uid = osoba["pbn_uid"][:32]
    if not imported.orcid and osoba.get("orcid"):
        imported.orcid = osoba["orcid"][:50]
        pochodzenie["orcid"] = mongo_id
    imported.pochodzenie = pochodzenie
    if reczne:
        # Ręczny wybór autora BPP zostaje; PBN UID redaktor ustawi mu
        # osobnym przyciskiem.
        imported.save()
    else:
        _dopasuj_ponownie(imported, (session.normalized_data or {}).get("year"))
    zastosuj_dyscypliny_z_profilu(session, tylko=[imported.pk])
    _prefill_dyscypliny_z_zgloszen(session)
    imported.refresh_from_db()
    return True


# --- Zmiana odpowiednika w kroku „Sprawdź w PBN” ------------------------------


class _DaneSesji:
    """``normalized_data`` sesji widziane jak ``FetchedPublication`` — żeby
    uzupełnianie brakujących pól działało też po pobraniu danych."""

    def __init__(self, dane):
        object.__setattr__(self, "_dane", dane)

    def __getattr__(self, nazwa):
        return self._dane.get(nazwa)

    def __setattr__(self, nazwa, wartosc):
        self._dane[nazwa] = wartosc

    @property
    def extra(self):
        return self._dane


def _wycofaj_pola_pracy(dane, mongo_id):
    """Oznacz wpis pracy jako wycofany i usuń pola, które z niej przyszły."""
    for wpis in dane.get(KLUCZ_ZRODEL) or []:
        if (
            wpis.get("zrodlo") != ZRODLO_PBN
            or wpis.get("identyfikator") != mongo_id
            or wpis.get("wycofano")
        ):
            continue
        wpis["wycofano"] = True
        for klucz in wpis.get("klucze") or []:
            # Rok redaktor potwierdza w kroku weryfikacji — to już jego dana.
            if klucz == "year":
                continue
            dane[klucz] = [] if klucz == "keywords" else None
            if klucz == "abstract":
                dane["abstracts"] = []


def _wycofaj_wartosci_autora(imported, mongo_id) -> bool:
    """Zabierz wierszowi autora wartości pochodzące z pracy ``mongo_id``.

    Zwraca ``True``, gdy zabrano identyfikator osoby albo ORCID (dopasowanie
    automatyczne trzeba wtedy policzyć od nowa).
    """
    pochodzenie = dict(imported.pochodzenie or {})
    zabrano_identyfikator = False
    for pole in ("pbn_uid", "orcid"):
        if pochodzenie.get(pole) == mongo_id:
            setattr(imported, pole, "")
            del pochodzenie[pole]
            zabrano_identyfikator = True
    if pochodzenie.get("zapis") == mongo_id:
        # Redaktor przyjął osobę z tej pracy (``przyjmij_osobe_z_pbn``).
        nadany = f"{imported.family_name} {imported.given_name}".strip()[:512]
        poprzedni = pochodzenie.pop("poprzedni_zapis", {})
        del pochodzenie["zapis"]
        reczny_zapis = imported.zapisany_jako != nadany
        for pole, wartosc in poprzedni.items():
            if pole != "zapisany_jako" or not reczny_zapis:
                setattr(imported, pole, wartosc)
    if pochodzenie.get("dyscyplina") == mongo_id:
        del pochodzenie["dyscyplina"]
        # Dyscyplinę zmienioną potem ręcznie (inne źródło) zostawiamy.
        if imported.dyscyplina_source == ImportedAuthor.DyscyplinaSource.PBN_PROFIL:
            imported.matched_dyscyplina = None
            imported.dyscyplina_source = ""
    imported.pochodzenie = pochodzenie
    imported.save()
    return zabrano_identyfikator


def _wycofaj_prace(session, mongo_id) -> set:
    """Wycofaj z sesji wszystko, co przyszło z pracy ``mongo_id`` w PBN.

    Zwraca identyfikatory wierszy autorów, którym zabrano identyfikator
    osoby albo ORCID (ich automatyczne dopasowanie trzeba policzyć od nowa).
    Jawne decyzje redaktora zostają: ręczne dopasowanie autora i ręcznie
    wybrana dyscyplina nie są ruszane.
    """
    _wycofaj_pola_pracy(session.normalized_data, mongo_id)
    return {
        imported.pk
        for imported in session.authors.all()
        if mongo_id in (imported.pochodzenie or {}).values()
        and _wycofaj_wartosci_autora(imported, mongo_id)
    }


def _dolacz_wybrana_prace(session, mongo_id) -> set:
    """Dociągnij dane pracy wskazanej przez redaktora jako odpowiednik.

    Czyta lokalną kopię pracy (wybór w kroku „Sprawdź w PBN” właśnie ją
    zapisał). Uzupełnia brakujące pola i identyfikatory osób — tak jak przy
    pobieraniu danych. Zwraca identyfikatory wierszy autorów, którym coś
    dopisano.
    """
    from .views.pbn_search import _pbn_url

    z_pbn = _publikacja_odpowiednika(mongo_id)
    wpis = _wpis(
        ZRODLO_PBN,
        STAN_ZNALEZIONO,
        reczny=True,
        tytul=(z_pbn.title if z_pbn else "") or "",
        identyfikator=mongo_id,
        url=_pbn_url(session.uczelnia, mongo_id) or "",
        klucze=[],
        pola=[],
        autorzy={"pbn_uid": 0, "orcid": 0, "dodani": 0},
    )
    session.normalized_data.setdefault(KLUCZ_ZRODEL, []).append(wpis)
    if z_pbn is None:
        return set()

    dane = session.normalized_data
    wpis["pola"] = uzupelnij_brakujace_pola(_DaneSesji(dane), z_pbn, wpis["klucze"])
    if "abstract" in wpis["klucze"] and not dane.get("abstracts"):
        dane["abstracts"] = [{"text": dane["abstract"], "language": None}]

    wiersze = list(session.authors.all())
    if not wiersze:
        return set()
    osoby = [_osoba_z_wiersza(w) for w in wiersze]
    wpis["autorzy"] = uzupelnij_autorow(
        SimpleNamespace(authors=osoby), z_pbn, znacznik=mongo_id
    )
    zmienione = set()
    for imported, osoba in zip(wiersze, osoby, strict=True):
        dopisane = osoba.get("pochodzenie")
        if not dopisane:
            continue
        for pole in dopisane:
            setattr(imported, pole, osoba[pole][: 32 if pole == "pbn_uid" else 50])
        imported.pochodzenie = {**(imported.pochodzenie or {}), **dopisane}
        imported.save()
        zmienione.add(imported.pk)
    return zmienione


def po_zmianie_odpowiednika(session, user, poprzedni) -> bool:
    """Przelicz sesję po zmianie albo usunięciu odpowiednika pracy w PBN.

    Wołane z kroku „Sprawdź w PBN”, gdy ``matched_data["pbn_mongo_id"]``
    ma już nową wartość, a ``poprzedni`` to wartość sprzed zmiany. Bez tego
    w sesji zostawały dane autorów z pracy, którą redaktor odrzucił:
    identyfikatory osób (i oparte na nich dopasowania), numery ORCID,
    dyscypliny z oświadczeń — i trafiały do rekordu oraz kartotek autorów.

    Kolejność: wycofaj dane poprzedniej pracy → dociągnij dane nowej →
    dopasuj od nowa autorów, których identyfikatory się zmieniły (tylko
    dopasowania automatyczne) → dyscypliny z oświadczeń nowej pracy →
    uzupełnienie ze zgłoszenia publikacji. Zwraca ``True``, gdy cokolwiek
    przeliczono.
    """
    from django.db import transaction

    from .views.authors import (
        _apply_dyscyplina,
        _dopasuj_ponownie,
        _prefill_dyscypliny_z_zgloszen,
    )

    nowy = (session.matched_data or {}).get("pbn_mongo_id")
    if nowy == poprzedni:
        return False

    rok = (session.normalized_data or {}).get("year")
    Status = ImportedAuthor.MatchStatus
    with transaction.atomic():
        zmienione = _wycofaj_prace(session, poprzedni) if poprzedni else set()
        if nowy:
            zmienione |= _dolacz_wybrana_prace(session, nowy)

        for imported in session.authors.filter(pk__in=zmienione).exclude(
            match_status=Status.MANUAL
        ):
            _dopasuj_ponownie(imported, rok)

        # Autor, któremu zabrano dyscyplinę z oświadczenia, wraca do tego,
        # co importer wie sam (jedyna dyscyplina na rok pracy).
        for imported in session.authors.filter(
            matched_autor__isnull=False,
            matched_dyscyplina__isnull=True,
            dyscyplina_source="",
        ).exclude(match_status=Status.MANUAL):
            _apply_dyscyplina(imported, imported.matched_autor, rok)
            if imported.matched_dyscyplina_id:
                imported.save()

        dane = session.normalized_data
        dane[KLUCZ_ZRODEL] = [
            w for w in dane.get(KLUCZ_ZRODEL) or [] if w.get("zrodlo") != ZRODLO_PROFIL
        ]
        session.save(update_fields=["normalized_data", "modified"])

    # Sieć (oświadczenia nowej pracy) poza transakcją.
    profil = dolacz_profil_instytucji(session, user)
    if profil is not None:
        session.normalized_data[KLUCZ_ZRODEL].append(profil)
        session.save(update_fields=["normalized_data", "modified"])
    _prefill_dyscypliny_z_zgloszen(session)
    return True
