"""Pobieranie surowych danych z API POL-on do tabeli :class:`PolonRekord`.

Pobiera użytkownik — swoim tokenem (:class:`PolonToken`) — dane uczelni
powiązanej z instytucją POL-on (:class:`PolonInstytucja`). Zapis jest
idempotentny: rekord identyfikuje trójka (instytucja, rodzaj,
identyfikator z POL-on); ponowne pobranie nadpisuje JSON i datę ostatniego
pobrania, a data pierwszego pobrania zostaje.

Historia zmian (django-reversion): rekord dostaje nową wersję TYLKO, gdy
jego dane (:attr:`PolonRekord.dane`) albo szczegóły
(:attr:`PolonRekord.szczegoly`) różnią się od zapisanych — porównujemy
treść JSON. Niezmienione rekordy dostają tylko nową datę ostatniego
pobrania (bez wersji). Wersje zapisujemy hurtowo na końcu pobrania, po
jednej na rekord (stan po całym pobraniu, razem ze szczegółami), z
komentarzem: które pobranie i czyim tokenem.
"""

import logging
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from urllib.parse import quote

from django.conf import settings
from django.db import connections
from django.utils import timezone
from polon2_client import (
    ARTISTIC_ACHIEVEMENTS,
    EMPLOYEES,
    PATENTS,
    PROJECTS,
    PolonError,
    PolonHTTPError,
    PolonPermissionError,
    PolonReloginRequired,
    Resource,
    strip_identity_data,
)

from bpp.wersjonowanie import (
    opis_uzytkownika,
    zapewnij_wersje_poczatkowe,
    zapisz_wersje_utworzenia,
)
from bpp.zrodlo_zmian import ZRODLO_NARZEDZIE, zrodlo_zmian

from .dlawik import Dlawik
from .models import (
    NiegotowePolaczenie,
    PolonPobranie,
    PolonRekord,
    PolonToken,
    RodzajDanych,
)
from .straz import PobieranieAnulowane
from .teksty import tekst_z_polon

logger = logging.getLogger(__name__)

DOMYSLNY_ROZMIAR_STRONY = 100

#: Ile rekordów naraz przy hurtowym zapisie wersji.
PACZKA_WERSJI = 500

#: Endpointy listujące (ścieżka, klucze identyfikatora) są opisane
#: w pakiecie ``polon2-client`` (:mod:`polon2_client.resources`); na
#: produkcji sprawdzony jest na razie tylko ``EMPLOYEES``.
#: Jednostki organizacyjne uczelni (institutions-api). Nie stronicowane:
#: jedno zapytanie zwraca drzewo (``childUnits``), które spłaszczamy.
#: Ścieżka zależy od rodzaju instytucji (:data:`PREFIKSY_INSTYTUCJI`).
JEDNOSTKI = Resource(
    "units",
    "institutions-api/{prefiks}/{uuid}/units",
    ("uuid",),
    description="Jednostki organizacyjne (institutions-api)",
)

#: Rodzaj instytucji (``institution/{uuid}/kind``) → część ścieżki API.
PREFIKSY_INSTYTUCJI = {
    "PUBLIC_UNIVERSITY": "public-university",
    "NONPUBLIC_UNIVERSITY": "nonpublic-university",
    "ECCLESIASTICAL_UNIVERSITY": "ecclesiastical-university",
    "SCIENTIFIC_INSTITUTION": "scientific-institution",
}

KOMUNIKAT_BRAK_ROLI_INSTYTUCJE = (
    "Konto w POL-on nie ma roli w module „Instytucje” (podgląd danych "
    "instytucji) — poproś administratora POL-on uczelni o jej nadanie, "
    "a potem pobierz dane ponownie."
)

ZASOBY: dict[str, Resource] = {
    RodzajDanych.PRACOWNIK: EMPLOYEES,
    RodzajDanych.PROJEKT: PROJECTS,
    RodzajDanych.PATENT: PATENTS,
    RodzajDanych.OSIAGNIECIE_ARTYSTYCZNE: ARTISTIC_ACHIEVEMENTS,
    RodzajDanych.JEDNOSTKA: JEDNOSTKI,
}


@dataclass
class _Strona:
    items: list
    total_pages: int = 1


def _rodzaj_instytucji(klient, uuid):
    """Rodzaj instytucji z POL-on (np. ``PUBLIC_UNIVERSITY``) — API zwraca
    go jako zwykły tekst, nie JSON."""
    url = klient.url(f"institutions-api/institution/{uuid}/kind")
    # polon2-client >= 0.3: (status, treść z limitem rozmiaru, odpowiedź).
    status, tresc, _ = klient._send(url, None, True)
    tekst = tresc.decode("utf-8", "replace")
    if status in (401, 403):
        raise PolonPermissionError(status, url, KOMUNIKAT_BRAK_ROLI_INSTYTUCJE)
    if status >= 400:
        raise PolonHTTPError(status, url, tekst)
    return tekst_z_polon(tekst, limit=100).strip('"')


def _splaszcz_jednostki(jednostki, rodzic=None):
    for jednostka in jednostki or []:
        if not isinstance(jednostka, dict):
            continue
        dzieci = jednostka.get("childUnits") or []
        rekord = {k: v for k, v in jednostka.items() if k != "childUnits"}
        if rodzic and not rekord.get("parentUuid"):
            rekord["parentUuid"] = rodzic
        yield rekord
        yield from _splaszcz_jednostki(dzieci, rekord.get("uuid"))


def pobierz_jednostki(klient, uuid):
    """Wszystkie jednostki organizacyjne instytucji, płasko (z
    ``parentUuid``)."""
    rodzaj = _rodzaj_instytucji(klient, uuid)
    prefiks = PREFIKSY_INSTYTUCJI.get(rodzaj)
    if prefiks is None:
        raise PolonHTTPError(
            400, f"institution/{uuid}/kind", f"nieobsługiwany rodzaj: {rodzaj}"
        )
    try:
        drzewo = klient.get(
            JEDNOSTKI.path.format(prefiks=prefiks, uuid=uuid), institution=True
        )
    except PolonPermissionError as e:
        raise PolonPermissionError(
            e.status_code, e.url, KOMUNIKAT_BRAK_ROLI_INSTYTUCJE
        ) from e
    return list(_splaszcz_jednostki(drzewo if isinstance(drzewo, list) else []))


def _strony(klient, token, rodzaj, zasob, rozmiar_strony):
    if rodzaj == RodzajDanych.JEDNOSTKA:
        yield _Strona(pobierz_jednostki(klient, token.instytucja_uuid))
        return
    yield from klient.paginate(zasob, page_size=rozmiar_strony)


class PobieranieJuzTrwa(Exception):
    """Dla tej uczelni trwa już inne pobieranie."""


def _sciezka_pracownika(wersja, nazwa):
    def pobierz_sciezke(klient, ident):
        return klient.get(
            f"employees-api/{wersja}/employee/{quote(str(ident), safe='')}/{nazwa}"
        )

    return pobierz_sciezke


#: Zapytania o szczegóły pracownika: klucz w :attr:`PolonRekord.szczegoly`
#: → funkcja ``(klient, employeeId)``. Metody klienta tam, gdzie
#: ``polon2-client`` je ma; warunki zatrudnienia (grupa stanowisk, wymiar
#: etatu) i oświadczenia o liczbie N — wprost ze ścieżek z OpenAPI
#: ``employees-api``.
SZCZEGOLY_PRACOWNIKA = {
    "dane": lambda k, i: k.employee(i),
    "zatrudnienia": lambda k, i: k.employments(i),
    "zatrudnienia_archiwalne": lambda k, i: k.archive_employments(i),
    "warunki_zatrudnienia": _sciezka_pracownika("v1.0", "actualConditions"),
    "warunki_zatrudnienia_archiwalne": _sciezka_pracownika("v1.0", "archiveConditions"),
    "oswiadczenia_dyscypliny": lambda k, i: k.discipline_statements(i),
    "oswiadczenia_dyscypliny_archiwalne": lambda k, i: k.discipline_statements(
        i, archive=True
    ),
    "oswiadczenia_n": _sciezka_pracownika("v1.1", "actualNStatements"),
    "oswiadczenia_n_archiwalne": _sciezka_pracownika("v1.1", "archiveNStatements"),
    "stopnie_tytuly": lambda k, i: k.degrees_and_titles(i),
    "funkcje": lambda k, i: k.managerial_functions(i),
    # Nieobecności (długotrwałe) — wpływają na liczbę N; ze wszystkich
    # instytucji pracownika, z podziałem na lata.
    "nieobecnosci": _sciezka_pracownika("v1.0", "absence"),
}


def zglos_postep(pobranie, postep_byl=True, sprawdz=True, **etap):
    """Zapisuje bieżący etap pobierania (:attr:`PolonPobranie.postep`)
    jednym UPDATE-em — bez nadpisywania liczników zapisywanych osobno.

    ``postep_byl`` — coś się naprawdę ruszyło (nowe zapytanie, strona):
    wtedy odnawia też :attr:`PolonPobranie.sygnal`, po którym strażnik
    poznaje zawieszone pobieranie. ``sprawdz`` — kończy pobieranie
    (:class:`PobieranieAnulowane`), gdy strażnik albo użytkownik je
    przerwał.
    """
    pobranie.postep = etap
    pola = {"postep": etap}
    if postep_byl:
        pola["sygnal"] = pobranie.sygnal = timezone.now()
    PolonPobranie.objects.filter(pk=pobranie.pk).update(**pola)
    if sprawdz:
        sprawdz_przerwanie(pobranie)


def sprawdz_przerwanie(pobranie):
    przerwane = (
        PolonPobranie.objects.filter(pk=pobranie.pk)
        .values_list("przerwij", "blad")
        .first()
    )
    if przerwane and przerwane[0]:
        raise PobieranieAnulowane(przerwane[1] or "Pobieranie przerwane.")


class _Zmiany:
    """Rekordy zmienione (albo nowe) w jednym pobraniu — do wersji na końcu."""

    def __init__(self):
        self.pks = set()

    def przed_zmiana(self, pks):
        """Wołać PRZED nadpisaniem istniejących rekordów: rekord bez żadnej
        wersji (np. sprzed włączenia historii) dostaje wersję z dotychczasową
        treścią, żeby po nadpisaniu dało się ją odtworzyć. Rekordy zmienione
        już w tym pobraniu pomijamy — ich wersja powstanie na końcu."""
        pks = [pk for pk in pks if pk not in self.pks]
        if pks:
            with zrodlo_zmian(ZRODLO_NARZEDZIE):
                zapewnij_wersje_poczatkowe(PolonRekord, pks)

    def dodaj(self, pks):
        self.pks.update(pks)


#: Domyślna liczba równoległych zapytań o szczegóły pracowników; dławik
#: (:class:`polon_api.dlawik.Dlawik`) zmniejsza ją, gdy POL-on odpowiada
#: HTTP 429/503. Ustawienie: ``POLON_API_ROWNOLEGLE_ZAPYTANIA``.
DOMYSLNIE_ROWNOLEGLE = 8

#: Co ile sekund (najwyżej) zapisujemy postęp przy pobieraniu równoległym.
CO_ILE_POSTEP = 2


def rownolegle_zapytania():
    return max(
        1,
        int(getattr(settings, "POLON_API_ROWNOLEGLE_ZAPYTANIA", DOMYSLNIE_ROWNOLEGLE)),
    )


def _szczegoly_osoby(klient, ident, bez_uprawnien, blokada, licznik, stop=None):
    """Wszystkie zapytania o szczegóły jednego pracownika.

    W puli wątków wysyła tylko zapytania HTTP — zapis w bazie robi wątek
    główny.
    """
    szczegoly, bledy = {}, {}
    for klucz, zapytanie in SZCZEGOLY_PRACOWNIKA.items():
        if stop is not None and stop.is_set():
            raise PobieranieAnulowane("Pobieranie przerwane.")
        if klucz in bez_uprawnien:
            continue
        try:
            szczegoly[klucz] = strip_identity_data(zapytanie(klient, ident))
        except PolonPermissionError as e:
            with blokada:
                bez_uprawnien.setdefault(klucz, tekst_z_polon(e))
            bledy[klucz] = tekst_z_polon(e)
        except PolonHTTPError as e:
            bledy[klucz] = tekst_z_polon(e)
        finally:
            with blokada:
                licznik[0] += 1
    if bledy:
        szczegoly["_bledy"] = bledy
    return ident, szczegoly


def _szczegoly_osoby_w_watku(*args):
    try:
        return _szczegoly_osoby(*args)
    finally:
        # Odświeżenie tokena w wątku puli otwiera mu własne połączenie
        # z bazą — zamykamy je (dotyczy tylko połączeń tego wątku).
        connections.close_all()


def _zapisz_szczegoly(token, ident, szczegoly, zmiany):
    rekord = (
        PolonRekord.objects.filter(
            instytucja_uuid=token.instytucja_uuid,
            rodzaj=RodzajDanych.PRACOWNIK,
            identyfikator=ident,
        )
        .values_list("pk", "szczegoly")
        .first()
    )
    if rekord is None:
        return
    pk, zapisane = rekord
    teraz = timezone.now()
    if zapisane == szczegoly:
        PolonRekord.objects.filter(pk=pk).update(szczegoly_pobrano=teraz)
    else:
        zmiany.przed_zmiana([pk])
        PolonRekord.objects.filter(pk=pk).update(
            szczegoly=szczegoly, szczegoly_pobrano=teraz
        )
        zmiany.dodaj([pk])


def _pobierz_rownolegle(
    klient, identyfikatory, watki, zapisz, postep, pobranie, wspolne
):
    """Szczegóły pracowników w puli ``watki`` wątków; zapis (``zapisz``)
    i postęp (``postep``) w wątku wywołującym. ``wspolne`` to
    ``(bez_uprawnien, blokada, licznik)`` dzielone z wątkami."""
    # Token odświeżony przed startem puli, żeby wątki nie zaczynały
    # od odświeżania naraz.
    klient._access_token()
    pula = ThreadPoolExecutor(watki, thread_name_prefix="polon-szczegoly")
    stop = threading.Event()
    try:
        zadania = [
            pula.submit(_szczegoly_osoby_w_watku, klient, ident, *wspolne, stop)
            for ident in identyfikatory
        ]
        czekajace = set(zadania)
        while czekajace:
            # Co kilka sekund odświeżamy postęp (licznik zapytań), także
            # gdy żaden pracownik jeszcze się nie skończył.
            gotowe, czekajace = wait(
                czekajace, timeout=CO_ILE_POSTEP, return_when=FIRST_COMPLETED
            )
            for zadanie in gotowe:
                zapisz(*zadanie.result())
            if not gotowe:
                postep(pobranie.liczba_szczegolow)
    except BaseException:
        # Błąd (wygasły token) albo przerwanie: reszta nie startuje,
        # wątki w toku kończą się przy najbliższym zapytaniu; nie czekamy
        # na nie (mogą wisieć na odpowiedzi serwera).
        stop.set()
        pula.shutdown(wait=False, cancel_futures=True)
        raise
    pula.shutdown(wait=True)


def pobierz_szczegoly_pracownikow(token, pobranie, identyfikatory, klient, zmiany):
    """Dla każdego pracownika pobiera szczegóły (:data:`SZCZEGOLY_PRACOWNIKA`)
    i zapisuje je w :attr:`PolonRekord.szczegoly`.

    Pracownicy idą równolegle (:func:`rownolegle_zapytania` wątków, liczba
    zapytań naraz pilnowana przez dławik klienta). Błąd HTTP pojedynczego
    zapytania (np. 404) jest zapisywany przy rekordzie (klucz ``_bledy``)
    i nie przerywa reszty. Brak uprawnień (HTTP 401/403) do danego rodzaju
    szczegółów wyłącza go do końca przebiegu — nie ma sensu pytać o to samo
    dla każdego pracownika. Wygasły token i błąd sieci przerywają całość
    (wyjątek idzie dalej).
    """
    identyfikatory = list(identyfikatory)
    liczba_osob = len(identyfikatory)
    watki = min(rownolegle_zapytania(), max(liczba_osob, 1))
    if watki > 1 and getattr(klient, "dlawik", False) is None:
        klient.dlawik = Dlawik(watki)
    bez_uprawnien, blokada, licznik = {}, threading.Lock(), [0]
    wspolne = (bez_uprawnien, blokada, licznik)
    od = timezone.now().isoformat()
    ostatnio = [-1]

    def postep(gotowe):
        # Znak życia tylko, gdy od ostatniego razu poszło jakieś zapytanie —
        # wątki zawieszone na odpowiedzi nie mogą udawać postępu.
        postep_byl = licznik[0] != ostatnio[0]
        ostatnio[0] = licznik[0]
        zglos_postep(
            pobranie,
            postep_byl=postep_byl,
            etap="szczegoly",
            gotowe=gotowe,
            z=liczba_osob,
            zapytania=licznik[0],
            zapytan_na_osobe=len(SZCZEGOLY_PRACOWNIKA),
            naraz=klient.dlawik.limit if getattr(klient, "dlawik", None) else 1,
            od=od,
        )

    def zapisz(ident, szczegoly):
        _zapisz_szczegoly(token, ident, szczegoly, zmiany)
        pobranie.liczba_szczegolow += 1
        pobranie.save(update_fields=["liczba_szczegolow"])
        postep(pobranie.liczba_szczegolow)

    postep(0)
    if watki == 1:
        for ident in identyfikatory:
            zapisz(*_szczegoly_osoby(klient, ident, *wspolne))
    else:
        _pobierz_rownolegle(
            klient, identyfikatory, watki, zapisz, postep, pobranie, wspolne
        )

    if bez_uprawnien:
        pobranie.ostrzezenia = "\n".join(
            f"Pominięto „{k}” — brak uprawnień: {v}" for k, v in bez_uprawnien.items()
        )
        pobranie.save(update_fields=["ostrzezenia"])
        logger.warning("POL-on: brak uprawnień do szczegółów: %s", bez_uprawnien)


def zapisz_strone(token, rodzaj, elementy, pobranie, zasob: Resource, zmiany):
    """Zapis jednej strony rekordów. Zwraca (zapisane, nowe, pominięte).

    Nowe rekordy — ``bulk_create``; rekordy o zmienionej treści (albo
    uczelni) — ``bulk_update`` i oznaczenie do wersji; niezmienione — tylko
    data ostatniego pobrania i numer pobrania (bez wersji).
    """
    teraz = timezone.now()
    rekordy = {}
    pominiete = 0
    for element in elementy:
        ident = zasob.record_id(element)
        if ident is None:
            pominiete += 1
            continue
        rekordy[ident] = strip_identity_data(element)

    if not rekordy:
        return 0, 0, pominiete

    istniejace = {
        ident: (pk, dane, uczelnia_id)
        for ident, pk, dane, uczelnia_id in PolonRekord.objects.filter(
            instytucja_uuid=token.instytucja_uuid,
            rodzaj=rodzaj,
            identyfikator__in=list(rekordy),
        ).values_list("identyfikator", "pk", "dane", "uczelnia_id")
    }
    nowe, zmienione, bez_zmian = [], [], []
    for ident, dane in rekordy.items():
        if ident not in istniejace:
            nowe.append(
                PolonRekord(
                    uczelnia_id=token.uczelnia_id,
                    instytucja_uuid=token.instytucja_uuid,
                    rodzaj=rodzaj,
                    identyfikator=ident,
                    dane=dane,
                    pierwsze_pobranie=teraz,
                    ostatnie_pobranie=teraz,
                    pobranie=pobranie,
                )
            )
            continue
        pk, zapisane, uczelnia_id = istniejace[ident]
        if zapisane == dane and uczelnia_id == token.uczelnia_id:
            bez_zmian.append(pk)
        else:
            zmienione.append(
                PolonRekord(
                    pk=pk,
                    uczelnia_id=token.uczelnia_id,
                    dane=dane,
                    ostatnie_pobranie=teraz,
                    pobranie=pobranie,
                )
            )

    if nowe:
        PolonRekord.objects.bulk_create(nowe)
        zmiany.dodaj(r.pk for r in nowe)
    if zmienione:
        zmiany.przed_zmiana([r.pk for r in zmienione])
        PolonRekord.objects.bulk_update(
            zmienione, ["uczelnia", "dane", "ostatnie_pobranie", "pobranie"]
        )
        zmiany.dodaj(r.pk for r in zmienione)
    if bez_zmian:
        PolonRekord.objects.filter(pk__in=bez_zmian).update(
            ostatnie_pobranie=teraz, pobranie=pobranie
        )
    return len(rekordy), len(nowe), pominiete


def _zapisz_wersje(pobranie, zmiany):
    """Po wersji na każdy rekord zmieniony (albo nowy) w tym pobraniu."""
    if not zmiany.pks:
        return
    komentarz = (
        f"Pobranie z POL-on nr {pobranie.pk} "
        f"({pobranie.get_rodzaj_display().lower()}, "
        f"{timezone.localtime(pobranie.rozpoczeto):%Y-%m-%d %H:%M}) — "
        f"tokenem użytkownika {opis_uzytkownika(pobranie.uzytkownik)}"
    )
    with zrodlo_zmian(ZRODLO_NARZEDZIE):
        pks = sorted(zmiany.pks)
        for i in range(0, len(pks), PACZKA_WERSJI):
            zapisz_wersje_utworzenia(
                PolonRekord,
                pks[i : i + PACZKA_WERSJI],
                user=pobranie.uzytkownik,
                komentarz=komentarz,
            )
    pobranie.liczba_zmienionych = len(zmiany.pks) - pobranie.liczba_nowych
    pobranie.save(update_fields=["liczba_zmienionych"])


def pobierz(
    token: PolonToken,
    rodzaj,
    rozmiar_strony=DOMYSLNY_ROZMIAR_STRONY,
    klient=None,
    szczegoly=True,
) -> PolonPobranie:
    """Pobiera tokenem użytkownika wszystkie strony danego rodzaju i zapisuje
    je w bazie (rekordy uczelni powiązanej z instytucją tokena).

    Błąd API jest zapisywany w :class:`PolonPobranie` (status „błąd”)
    i rzucany dalej. Wygasły token dodatkowo oznacza token użytkownika jako
    wymagający ponownego logowania. Wersje rekordów zmienionych przed
    błędem i tak są zapisywane.

    :raises NiegotowePolaczenie: token nie działa albo instytucja nie
        zgadza się z uczelnią — nic nie pobieramy.
    """
    rodzaj = RodzajDanych(rodzaj)
    zasob = ZASOBY[rodzaj]
    token.instytucja_do_pobierania()
    pobranie = PolonPobranie.objects.create(
        uczelnia_id=token.uczelnia_id,
        instytucja_uuid=token.instytucja_uuid,
        rodzaj=rodzaj,
        uzytkownik=token.uzytkownik,
    )
    klient = klient or token.klient()
    identyfikatory = []
    zmiany = _Zmiany()
    zglos_postep(pobranie, etap="lista", strona=1)
    try:
        for strona in _strony(klient, token, rodzaj, zasob, rozmiar_strony):
            # Bez transakcji wokół zapytań do API: odświeżenie tokena musi
            # zatwierdzić się od razu (patrz KlientPolonBPP.refresh).
            zapisane, nowe, pominiete = zapisz_strone(
                token, rodzaj, strona.items, pobranie, zasob, zmiany
            )
            identyfikatory.extend(
                i for i in map(zasob.record_id, strona.items) if i is not None
            )
            pobranie.liczba_stron += 1
            zglos_postep(
                pobranie,
                etap="lista",
                strona=pobranie.liczba_stron + 1,
                stron=strona.total_pages,
            )
            pobranie.liczba_rekordow += zapisane
            pobranie.liczba_nowych += nowe
            pobranie.pominieto += pominiete
            pobranie.save(
                update_fields=[
                    "liczba_stron",
                    "liczba_rekordow",
                    "liczba_nowych",
                    "pominieto",
                ]
            )
        if szczegoly and rodzaj == RodzajDanych.PRACOWNIK:
            pobierz_szczegoly_pracownikow(
                token, pobranie, dict.fromkeys(identyfikatory), klient, zmiany
            )
    except PobieranieAnulowane:
        # Status i powód zapisał już ten, kto przerwał (strażnik/użytkownik).
        raise
    except PolonError as e:
        if isinstance(e, PolonReloginRequired):
            token.oznacz_wymaga_logowania(e)
        pobranie.status = PolonPobranie.Status.BLAD
        pobranie.blad = tekst_z_polon(e, limit=2000)
        pobranie.zakonczono = timezone.now()
        pobranie.save(update_fields=["status", "blad", "zakonczono"])
        raise
    finally:
        zglos_postep(pobranie, etap="wersje", sprawdz=False)
        _zapisz_wersje(pobranie, zmiany)
    # Przerwane w trakcie zapisu wersji — nie nadpisujemy statusu „błąd”.
    sprawdz_przerwanie(pobranie)

    if pobranie.pominieto:
        logger.warning(
            "POL-on %s: pominięto %d rekordów bez identyfikatora (klucze: %s)",
            rodzaj,
            pobranie.pominieto,
            ", ".join(zasob.id_keys),
        )
    pobranie.status = PolonPobranie.Status.ZAKONCZONE
    pobranie.zakonczono = timezone.now()
    pobranie.save(update_fields=["status", "zakonczono"])
    if token.ostatni_blad:
        token.ostatni_blad = ""
        token.save(update_fields=["ostatni_blad"])
    return pobranie


def pobierz_wszystko(token: PolonToken, rodzaje=None, **kw):
    """Pobiera tokenem użytkownika kolejno podane rodzaje (domyślnie
    wszystkie).

    Błąd jednego rodzaju (np. brak roli w module patentów) nie przerywa
    pozostałych — jest zapisany w jego :class:`PolonPobranie`. Wygasły
    token przerywa całość (kolejne próby i tak by się nie udały).

    Dla jednej uczelni naraz działa tylko jedno pobieranie (znacznik
    :attr:`PolonInstytucja.pobieranie_od`), także gdy zleca je dwóch
    różnych użytkowników; drugie kończy się :class:`PobieranieJuzTrwa`.
    Zwraca listę ``(rodzaj, pobranie albo wyjątek)``.

    :raises NiegotowePolaczenie: token nie działa albo instytucja nie
        zgadza się z uczelnią.
    """
    instytucja = token.instytucja_do_pobierania()
    if not instytucja.zajmij_pobieranie():
        instytucja.refresh_from_db(fields=["pobieranie_od"])
        raise PobieranieJuzTrwa(
            f"{instytucja.uczelnia}: pobieranie danych z POL-on już trwa (od "
            f"{timezone.localtime(instytucja.pobieranie_od):%Y-%m-%d %H:%M})."
        )
    try:
        kw.setdefault("klient", token.klient())
        wyniki = []
        for rodzaj in rodzaje or list(RodzajDanych):
            try:
                wyniki.append((rodzaj, pobierz(token, rodzaj, **kw)))
            except PolonReloginRequired:
                raise
            except PolonError as e:
                logger.warning("POL-on: pobieranie %s nie powiodło się: %s", rodzaj, e)
                wyniki.append((rodzaj, e))
        return wyniki
    finally:
        instytucja.zwolnij_pobieranie()


__all__ = [
    "DOMYSLNY_ROZMIAR_STRONY",
    "NiegotowePolaczenie",
    "PobieranieAnulowane",
    "PobieranieJuzTrwa",
    "SZCZEGOLY_PRACOWNIKA",
    "ZASOBY",
    "pobierz",
    "pobierz_szczegoly_pracownikow",
    "pobierz_wszystko",
    "zapisz_strone",
]
