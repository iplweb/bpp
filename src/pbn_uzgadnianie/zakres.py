"""Etap 1: odświeżenie kopii danych PBN i ustalenie zakresu uzgadniania.

Zakres to prace z PROFILU INSTYTUCJI w PBN — odczytanego w tym przebiegu,
nie z całej lokalnej tabeli publikacji PBN (w niej są też prace obce:
książki nadrzędne, prace pobrane przy innych okazjach, wpisy po pracach
zdjętych z profilu — FD#552).
"""

import contextvars
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, connections
from django.utils import timezone
from pbn_client.const import PBN_GET_INSTITUTION_PUBLICATIONS_V2
from requests.exceptions import ConnectionError as BladPolaczenia
from requests.exceptions import Timeout

from bpp.zglaszanie_bledow import capture_exception
from pbn_api.exceptions import HttpException, PublicationNotFound
from pbn_api.models import Publication
from pbn_integrator.utils import zapisz_mongodb
from pbn_integrator.utils.mongodb_ops import zapisz_publikacje_instytucji
from pbn_integrator.utils.publications import zapisz_publikacje_instytucji_v2

from .dyscypliny import pobierz_oswiadczenia
from .odpowiedniki import identyfikatory, rekordy_bpp_uczelni

logger = logging.getLogger(__name__)


class Anulowano(Exception):
    """Użytkownik anulował przebieg."""


def _dopisz(profil, pbn_uid, wersja=None, rok=None):
    wpis = profil.setdefault(pbn_uid, {"wersje": [], "rok": None})
    if wersja and str(wersja) not in wpis["wersje"]:
        wpis["wersje"].append(str(wersja))
    if rok and not wpis["rok"]:
        wpis["rok"] = int(rok)


def _blad(bledy, etap, opis, pbn_uid=None):
    """Loguje bieżący wyjątek z tracebackiem i dopisuje go do raportu."""
    logger.exception("Uzgodnienie z PBN, %s: %s (%s)", etap, opis, pbn_uid)
    capture_exception(sys.exc_info(), extra={"etap": etap, "pbn_uid": pbn_uid})
    bledy.append({"etap": etap, "pbn_uid": pbn_uid, "opis": opis})


#: Ile razy próbujemy pobrać stronę profilu, gdy PBN odpowie błędem 5xx,
#: i ile sekund czekamy przed kolejną próbą (rośnie z numerem próby).
PROBY_STRONY = 3
PRZERWA_PO_BLEDZIE_S = 5


def _ponawiaj_strony(zasob):
    """Kolejne strony ``zasob`` (``PageableResource``) pobierane z ponowieniem.

    Profil dużej uczelni to ponad sto stron po kilka sekund; pojedynczy
    chwilowy błąd 5xx PBN (widziany na PBN Alpha: 500 z pustą treścią,
    a ta sama strona chwilę później w porządku) przerywał całe pobranie.
    Błędy 4xx (np. unieważniony token) przerywają od razu, jak dotąd.
    """
    metoda = getattr(zasob, "method", None)
    if metoda is None:
        return zasob  # nie stronicowany (np. lista w testach)

    def z_ponowieniem(url, **kw):
        for proba in range(1, PROBY_STRONY + 1):
            try:
                return metoda(url, **kw)
            except (HttpException, Timeout, BladPolaczenia) as e:
                chwilowy = not isinstance(e, HttpException) or e.status_code >= 500
                if not chwilowy or proba == PROBY_STRONY:
                    raise
                logger.warning(
                    "PBN: %s dla %s (próba %s z %s) — ponawiam",
                    getattr(e, "status_code", type(e).__name__),
                    url,
                    proba,
                    PROBY_STRONY,
                )
                time.sleep(PRZERWA_PO_BLEDZIE_S * proba)

    zasob.method = z_ponowieniem
    return zasob


def _wszystkie_strony(zasob, nadzorca, opis, procent_od, procent_do):
    """Wszystkie wpisy stronicowanej odpowiedzi PBN, strony pobierane
    równolegle (po pierwszej stronie wiadomo, ile ich jest; profil dużej
    uczelni to ponad sto stron po kilka sekund). Kolejność wpisów jak w PBN.
    Lista (np. w testach) przechodzi bez zmian."""
    if not hasattr(zasob, "fetch_page"):
        return list(zasob)
    zasob = _ponawiaj_strony(zasob)
    strony = {0: zasob.fetch_page(0) or []}
    numery = list(range(1, zasob.total_pages))

    def pobierz(nr):
        strony[nr] = zasob.fetch_page(nr) or []

    if numery:
        _rownolegle(pobierz, numery, nadzorca, opis, procent_od, procent_do)
    return [elem for nr in sorted(strony) for elem in strony[nr]]


def _rownolegle(zadanie, elementy, nadzorca, opis, procent_od, procent_do):
    """Wywołuje ``zadanie(element)`` dla każdego elementu, na
    ``PBN_UZGADNIANIE_WATKI`` wątkach (jak „Pobieranie danych z PBN”).

    Kolejność zlecania = kolejność ``elementy``. Postęp i anulowanie obsługuje
    wątek główny (nadzorca pisze przez własne połączenie z bazą). Błędy
    pojedynczych prac ``zadanie`` łapie samo (do raportu); każdy inny wyjątek
    przerywa całość — jak przy pracy w jednym wątku. ``1`` = bez wątków
    (testy: wątek nie widziałby danych z transakcji testu).
    """
    ile = len(elementy)

    def postep(nr):
        nadzorca.sprawdz_anulowanie()
        if nr == 1 or nr == ile or not nr % 25:
            nadzorca.etap(
                f"{opis}: {nr} z {ile}",
                procent_od + (procent_do - procent_od) * nr // ile,
            )

    watki = settings.PBN_UZGADNIANIE_WATKI
    if watki <= 1:
        for nr, element in enumerate(elementy, 1):
            postep(nr)
            zadanie(element)
        return

    def w_watku(element):
        try:
            return zadanie(element)
        finally:
            # Każdy wątek ma własne połączenie z bazą — zamykamy je po sobie.
            connections.close_all()

    with ThreadPoolExecutor(max_workers=watki) as wykonawca:
        # copy_context: wątek nie dziedziczy ContextVar-ów (np. autor historii
        # zmian, wybieracz wersji importera).
        zlecone = [
            wykonawca.submit(contextvars.copy_context().run, w_watku, element)
            for element in elementy
        ]
        try:
            for nr, wynik in enumerate(as_completed(zlecone), 1):
                wynik.result()
                postep(nr)
        except BaseException:
            for wynik in zlecone:
                wynik.cancel()
            raise


def _od_najnowszych(profil, pbn_uids):
    """Najpierw najnowsze prace; bez roku — na końcu."""
    return sorted(pbn_uids, key=lambda uid: -(profil[uid]["rok"] or 0))


def _w_latach(profil, pbn_uid, rok_od, rok_do):
    """Czy szczegóły pracy są potrzebne: rok z zakresu albo nieznany (rok
    ustali dopiero publikacja — patrz ``wyznacz_zakres``)."""
    rok = profil[pbn_uid]["rok"]
    return rok is None or rok_od <= rok <= rok_do


def _czytaj_liste_profilu(client, uczelnia, nadzorca):
    """Lista prac z profilu (API v1 i v2), strony po 100 pozycji — bez
    pobierania szczegółów. Zwraca ``(profil, pozycje_v1, pozycje_v2)``;
    pozycje to ``{pbn_uid: [wpis profilu, …]}`` (praca bywa w profilu
    kilka razy — każdy autor osobno)."""
    profil, v1, v2 = {}, {}, {}

    for elem in _wszystkie_strony(
        client.get_institution_publications(page_size=100),
        nadzorca,
        "Pobieranie listy prac i osób z profilu instytucji (strony)",
        2,
        4,
    ):
        pbn_uid = elem.get("publicationId")
        if elem.get("institutionId") != uczelnia.pbn_uid_id or not pbn_uid:
            continue
        _dopisz(
            profil,
            pbn_uid,
            wersja=elem.get("publicationVersion"),
            rok=elem.get("publicationYear"),
        )
        v1.setdefault(pbn_uid, []).append(dict(elem))

    for elem in _wszystkie_strony(
        # pbn_client daje v2 po 10 pozycji (dla 5 tys. prac ~500 stron);
        # API przyjmuje 100.
        client.transport.get_pages(PBN_GET_INSTITUTION_PUBLICATIONS_V2, page_size=100),
        nadzorca,
        "Pobieranie listy prac z profilu instytucji (API v2, strony)",
        4,
        6,
    ):
        pbn_uid = elem.get("objectId")
        if not pbn_uid:
            continue
        _dopisz(profil, pbn_uid)
        v2.setdefault(pbn_uid, []).append(dict(elem))

    return profil, v1, v2


def _zapisz_pozycje_v1(client, bledy, pbn_uid, pozycje):
    for elem in pozycje:
        try:
            zapisz_publikacje_instytucji(elem, None, client=client)
        except HttpException as e:
            _blad(bledy, "profil instytucji", f"PBN zwrócił błąd: {e}", pbn_uid)
        except (Timeout, BladPolaczenia) as e:
            # Jedna praca bez odpowiedzi PBN nie przerywa pobierania.
            _blad(bledy, "profil instytucji", f"PBN nie odpowiedział: {e}", pbn_uid)


def _zapisz_pozycje_v2(client, bledy, pbn_uid, pozycje):
    for elem in pozycje:
        try:
            zapisz_publikacje_instytucji_v2(client, elem)
        except (HttpException, IntegrityError, Timeout, BladPolaczenia) as e:
            # IntegrityError: PBN nie oddał samej publikacji (błąd 500 po ich
            # stronie), więc wiersza profilu nie ma do czego podpiąć.
            # Timeout / błąd połączenia: jedna praca bez odpowiedzi PBN nie
            # przerywa pobierania.
            _blad(bledy, "profil instytucji (v2)", f"Nie zapisano: {e}", pbn_uid)


def pobierz_profil_instytucji(client, uczelnia, nadzorca, bledy, rok_od, rok_do):
    """Czyta profil instytucji z PBN (API v1 i v2) i zapisuje go w kopii.

    Zwraca ``{pbn_uid: {"wersje": [...], "rok": int | None}}`` — WSZYSTKIE
    prace profilu (bez filtra lat; filtr nakłada ``wyznacz_zakres``). Lista
    profilu to strony po 100 pozycji; szczegóły (publikacja, osoba — każda
    to osobne zapytanie do PBN) pobieramy tylko dla prac z ``rok_od``–
    ``rok_do``, od najnowszych, równolegle. Dla dużej uczelni to setki
    zapytań zamiast kilkunastu tysięcy.
    """
    profil, v1, v2 = _czytaj_liste_profilu(client, uczelnia, nadzorca)
    potrzebne = [u for u in profil if _w_latach(profil, u, rok_od, rok_do)]

    for pozycje, zapisz, opis, procent_od, procent_do in (
        (v1, _zapisz_pozycje_v1, "Pobieranie prac i osób z profilu instytucji", 6, 8),
        (v2, _zapisz_pozycje_v2, "Pobieranie prac z profilu (API v2)", 8, 10),
    ):
        _rownolegle(
            lambda uid, pozycje=pozycje, zapisz=zapisz: zapisz(
                client, bledy, uid, pozycje[uid]
            ),
            _od_najnowszych(profil, [u for u in potrzebne if u in pozycje]),
            nadzorca,
            opis,
            procent_od,
            procent_do,
        )
    return profil


def _rok_z_kopii(pbn_uid):
    return Publication.objects.filter(pk=pbn_uid).values_list("year", flat=True).first()


def wyznacz_zakres(profil, rok_od, rok_do):
    """Prace profilu z lat ``rok_od``–``rok_do`` → posortowana lista ``pbn_uid``.

    Rok bierzemy z profilu instytucji, a gdy go tam nie ma — z kopii
    publikacji. Prace bez ustalonego roku trafiają na osobną listę
    (raport: „rok nieznany”), nie do zakresu.
    """
    w_zakresie, bez_roku = [], []
    for pbn_uid in sorted(profil):
        rok = profil[pbn_uid]["rok"] or _rok_z_kopii(pbn_uid)
        if rok is None:
            bez_roku.append(pbn_uid)
        elif rok_od <= rok <= rok_do:
            w_zakresie.append(pbn_uid)
    return w_zakresie, bez_roku


def odswiez_oswiadczenia(client, uczelnia, pbn_uids, nadzorca, bledy):
    """Oświadczenia instytucji (dyscypliny) dla prac z zakresu, prosto z PBN.

    Zwraca ``{pbn_uid: [oświadczenia]}``; pracy, dla której PBN zwrócił
    błąd, w słowniku NIE ma (znaczy: „nie wiadomo”, a nie „brak oświadczeń”).
    """
    wynik = {}

    def pobierz(pbn_uid):
        try:
            oswiadczenia = pobierz_oswiadczenia(
                client,
                uczelnia,
                pbn_uid,
                lambda opis: _blad(bledy, "oświadczenia", opis, pbn_uid),
            )
        except IntegrityError as e:
            # Kopia nie przyjęła oświadczenia (np. PBN nie oddał osoby).
            _blad(bledy, "oświadczenia", f"Nie zapisano w kopii: {e}", pbn_uid)
            return
        except (Timeout, BladPolaczenia) as e:
            _blad(bledy, "oświadczenia", f"PBN nie odpowiedział: {e}", pbn_uid)
            return
        if oswiadczenia is not None:
            wynik[pbn_uid] = oswiadczenia

    _rownolegle(pobierz, pbn_uids, nadzorca, "Pobieranie oświadczeń z PBN", 30, 60)
    # Kolejność jak w zakresie (wątki kończą w dowolnej kolejności).
    return {u: wynik[u] for u in pbn_uids if u in wynik}


def odswiez_publikacje(client, pbn_uids, nadzorca, bledy):
    """Pobiera z PBN aktualne dane (wszystkie wersje) wskazanych publikacji.

    Samo „Pobieranie danych z PBN” dociąga tylko publikacje, których w kopii
    jeszcze nie ma — istniejących nie odświeża, więc po zmianie w PBN kopia
    byłaby nieaktualna. Zwraca listę ``pbn_uid``, których w PBN już nie ma.
    """
    nie_istnieja = set()

    def odswiez(pbn_uid):
        try:
            dane = client.get_publication_by_id(pbn_uid)
        except PublicationNotFound:
            # To nie awaria, tylko informacja: pracy nie ma już w PBN.
            logger.info("Uzgodnienie z PBN: pracy %s nie ma już w PBN", pbn_uid)
            nie_istnieja.add(pbn_uid)
            return
        except HttpException as e:
            _blad(bledy, "odświeżanie publikacji", f"PBN zwrócił błąd: {e}", pbn_uid)
            return
        except (Timeout, BladPolaczenia) as e:
            _blad(
                bledy, "odświeżanie publikacji", f"PBN nie odpowiedział: {e}", pbn_uid
            )
            return
        zapisz_mongodb(dane, Publication)

    _rownolegle(odswiez, pbn_uids, nadzorca, "Pobieranie publikacji z PBN", 10, 30)
    return [u for u in pbn_uids if u in nie_istnieja]


def _swieze(wpis, teraz):
    """Czy wynik wyszukiwania jest jeszcze świeży (próg jak dla ostrzeżeń)."""
    granica = teraz - timedelta(hours=settings.PBN_UZGADNIANIE_DANE_AKTUALNE_GODZIN)
    return datetime.fromisoformat(wpis["kiedy"]) >= granica


def wyszukaj_w_pbn(client, uczelnia, rok_od, rok_do, nadzorca, bledy, poprzednie):
    """Pyta PBN o rekordy BPP bez powiązania: po DOI, a książki także po ISBN.

    Profil instytucji nie mówi nic o pracach spoza profilu — bez tego kroku
    nie da się odróżnić „pracy nie ma w PBN” od „jest, ale gdzie indziej”.

    Zwraca ``{klucz: {"uids": [...], "kiedy": ISO}}``; pusta lista = PBN nie
    ma pracy o tym identyfikatorze. Jedno zapytanie na unikalny identyfikator;
    wyniki z ``poprzednie`` (wcześniejsze pobranie), póki świeże, są brane
    bez pytania. Klucza, dla którego PBN zwrócił błąd, w słowniku nie ma.
    """
    teraz = timezone.now()
    klucze = []
    for rekord in rekordy_bpp_uczelni(uczelnia, rok_od, rok_do).filter(pbn_uid_id=None):
        for klucz in identyfikatory(rekord):
            if klucz not in klucze:
                klucze.append(klucz)

    wynik = {}
    do_zapytania = []
    for klucz in klucze:
        stary = (poprzednie or {}).get(klucz)
        if stary and _swieze(stary, teraz):
            wynik[klucz] = stary
        else:
            do_zapytania.append(klucz)

    def szukaj(klucz):
        pole, _, wartosc = klucz.partition(":")
        try:
            uids = [e["mongoId"] for e in client.search_publications(**{pole: wartosc})]
            for pbn_uid in uids:
                zapisz_mongodb(client.get_publication_by_id(pbn_uid), Publication)
        except HttpException as e:
            _blad(bledy, "szukanie po DOI/ISBN", f"PBN zwrócił błąd: {e}", klucz)
            return
        except (Timeout, BladPolaczenia) as e:
            _blad(bledy, "szukanie po DOI/ISBN", f"PBN nie odpowiedział: {e}", klucz)
            return
        wynik[klucz] = {"uids": uids, "kiedy": timezone.now().isoformat()}

    _rownolegle(
        szukaj, do_zapytania, nadzorca, "Szukanie w PBN prac po DOI/ISBN", 60, 95
    )
    return {k: wynik[k] for k in klucze if k in wynik}


def zbuduj_zakres(client, uczelnia, rok_od, rok_do, nadzorca, poprzedni=None):
    """Pobranie danych z PBN. Zwraca słownik dla ``UzgodnienieZPBN.zakres``.

    ``poprzedni`` — zakres wcześniejszego pobrania tej uczelni:

    * ``{"profil": …}`` z kluczem ``uzyj_profilu`` — lista prac z profilu
      jest brana stamtąd (z JEJ datą), bez pobierania;
    * świeże wyniki wyszukiwania po DOI/ISBN są brane stamtąd zawsze.

    ``pobrano`` to chwile zakończenia pobierania każdego ze źródeł (ISO) —
    jedyne wiarygodne „z kiedy są dane”: daty modyfikacji wierszy kopii
    mówią, kiedy wiersz się ZMIENIŁ, a nie kiedy sprawdzono go w PBN.
    """
    poprzedni = poprzedni or {}
    bledy, pobrano = [], {}
    if poprzedni.get("uzyj_profilu"):
        profil = poprzedni["profil"]
        pobrano["profil"] = poprzedni["pobrano"]["profil"]
    else:
        profil = pobierz_profil_instytucji(
            client, uczelnia, nadzorca, bledy, rok_od, rok_do
        )
        pobrano["profil"] = timezone.now().isoformat()
    w_zakresie, bez_roku = wyznacz_zakres(profil, rok_od, rok_do)
    nie_istnieja = odswiez_publikacje(client, w_zakresie, nadzorca, bledy)
    pobrano["publikacje"] = timezone.now().isoformat()
    # Rok mógł się zmienić w PBN — po odświeżeniu sprawdzamy jeszcze raz
    # prace, dla których profil roku nie podał.
    w_zakresie, bez_roku = wyznacz_zakres(profil, rok_od, rok_do)
    oswiadczenia = odswiez_oswiadczenia(client, uczelnia, w_zakresie, nadzorca, bledy)
    pobrano["oswiadczenia"] = timezone.now().isoformat()
    szukane = wyszukaj_w_pbn(
        client, uczelnia, rok_od, rok_do, nadzorca, bledy, poprzedni.get("szukane")
    )
    # Data źródła = najstarszy z użytych wyników (część mogła być wzięta
    # z poprzedniego pobrania).
    pobrano["wyszukiwanie"] = min(
        (w["kiedy"] for w in szukane.values()), default=timezone.now().isoformat()
    )
    return {
        "pobrano": pobrano,
        "pobrano_lata": [rok_od, rok_do],
        "oswiadczenia": oswiadczenia,
        "szukane": szukane,
        "profil": profil,
        "w_zakresie": w_zakresie,
        "bez_roku": bez_roku,
        "nie_istnieja_w_pbn": nie_istnieja,
        "bledy_pobierania": bledy,
    }


def zawez_zakres(zakres, rok_od, rok_do):
    """Zakres pobrany dla szerszych lat, zawężony do ``rok_od``–``rok_do``."""
    w_zakresie, bez_roku = wyznacz_zakres(zakres["profil"], rok_od, rok_do)
    return {**zakres, "w_zakresie": w_zakresie, "bez_roku": bez_roku}
