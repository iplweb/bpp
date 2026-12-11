"""Zrzut surowych danych z API POL-on do tabeli :class:`PolonRekord`.

Zapis jest idempotentny: rekord identyfikuje trójka (instytucja, rodzaj,
identyfikator z POL-on); ponowne pobranie nadpisuje JSON i datę ostatniego
pobrania, a data pierwszego pobrania zostaje.
"""

import logging
from urllib.parse import quote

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

from .models import PolonPobranie, PolonPolaczenie, PolonRekord, RodzajDanych

logger = logging.getLogger(__name__)

DOMYSLNY_ROZMIAR_STRONY = 100

#: Endpointy listujące (ścieżka, klucze identyfikatora) są opisane
#: w pakiecie ``polon2-client`` (:mod:`polon2_client.resources`); na
#: produkcji sprawdzony jest na razie tylko ``EMPLOYEES``.
ZASOBY: dict[str, Resource] = {
    RodzajDanych.PRACOWNIK: EMPLOYEES,
    RodzajDanych.PROJEKT: PROJECTS,
    RodzajDanych.PATENT: PATENTS,
    RodzajDanych.OSIAGNIECIE_ARTYSTYCZNE: ARTISTIC_ACHIEVEMENTS,
}


class PobieranieJuzTrwa(Exception):
    """Dla tego połączenia trwa już inne pobieranie."""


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
}


def pobierz_szczegoly_pracownikow(polaczenie, pobranie, identyfikatory, klient):
    """Dla każdego pracownika pobiera szczegóły (:data:`SZCZEGOLY_PRACOWNIKA`)
    i zapisuje je w :attr:`PolonRekord.szczegoly`.

    Błąd HTTP pojedynczego zapytania (np. 404) jest zapisywany przy rekordzie
    (klucz ``_bledy``) i nie przerywa reszty. Brak uprawnień (HTTP 401/403)
    do danego rodzaju szczegółów wyłącza go do końca przebiegu — nie ma sensu
    pytać o to samo dla każdego pracownika. Wygasły token i błąd sieci
    przerywają całość (wyjątek idzie dalej).
    """
    bez_uprawnien = {}
    for ident in identyfikatory:
        szczegoly, bledy = {}, {}
        for klucz, zapytanie in SZCZEGOLY_PRACOWNIKA.items():
            if klucz in bez_uprawnien:
                continue
            try:
                szczegoly[klucz] = strip_identity_data(zapytanie(klient, ident))
            except PolonPermissionError as e:
                bez_uprawnien[klucz] = str(e)
                bledy[klucz] = str(e)
            except PolonHTTPError as e:
                bledy[klucz] = str(e)
        if bledy:
            szczegoly["_bledy"] = bledy
        PolonRekord.objects.filter(
            instytucja_uuid=polaczenie.instytucja_uuid,
            rodzaj=RodzajDanych.PRACOWNIK,
            identyfikator=ident,
        ).update(szczegoly=szczegoly, szczegoly_pobrano=timezone.now())
        pobranie.liczba_szczegolow += 1
        pobranie.save(update_fields=["liczba_szczegolow"])

    if bez_uprawnien:
        pobranie.ostrzezenia = "\n".join(
            f"Pominięto „{k}” — brak uprawnień: {v}" for k, v in bez_uprawnien.items()
        )
        pobranie.save(update_fields=["ostrzezenia"])
        logger.warning("POL-on: brak uprawnień do szczegółów: %s", bez_uprawnien)


def zapisz_strone(polaczenie, rodzaj, elementy, pobranie, zasob: Resource):
    """Upsert jednej strony rekordów. Zwraca (zapisane, nowe, pominięte)."""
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

    istniejace = set(
        PolonRekord.objects.filter(
            instytucja_uuid=polaczenie.instytucja_uuid,
            rodzaj=rodzaj,
            identyfikator__in=list(rekordy),
        ).values_list("identyfikator", flat=True)
    )
    PolonRekord.objects.bulk_create(
        [
            PolonRekord(
                uczelnia_id=polaczenie.uczelnia_id,
                instytucja_uuid=polaczenie.instytucja_uuid,
                rodzaj=rodzaj,
                identyfikator=ident,
                dane=dane,
                pierwsze_pobranie=teraz,
                ostatnie_pobranie=teraz,
                pobranie=pobranie,
            )
            for ident, dane in rekordy.items()
        ],
        update_conflicts=True,
        unique_fields=["instytucja_uuid", "rodzaj", "identyfikator"],
        update_fields=["dane", "ostatnie_pobranie", "pobranie", "uczelnia"],
    )
    return len(rekordy), len(set(rekordy) - istniejace), pominiete


def pobierz(
    polaczenie: PolonPolaczenie,
    rodzaj,
    uzytkownik=None,
    rozmiar_strony=DOMYSLNY_ROZMIAR_STRONY,
    klient=None,
    szczegoly=True,
) -> PolonPobranie:
    """Pobiera wszystkie strony danego rodzaju i zapisuje je w bazie.

    Błąd API jest zapisywany w :class:`PolonPobranie` (status „błąd”)
    i rzucany dalej. Wygasły token dodatkowo oznacza połączenie jako
    wymagające ponownego logowania.
    """
    rodzaj = RodzajDanych(rodzaj)
    zasob = ZASOBY[rodzaj]
    if not polaczenie.instytucja_uuid:
        raise PolonError(
            "Połączenie z POL-on nie ma wybranej instytucji — wybierz ją w panelu."
        )
    pobranie = PolonPobranie.objects.create(
        polaczenie=polaczenie, rodzaj=rodzaj, uzytkownik=uzytkownik
    )
    klient = klient or polaczenie.klient()
    identyfikatory = []
    try:
        for strona in klient.paginate(zasob, page_size=rozmiar_strony):
            # Bez transakcji wokół zapytań do API: odświeżenie tokena musi
            # zatwierdzić się od razu (patrz KlientPolonBPP.refresh).
            zapisane, nowe, pominiete = zapisz_strone(
                polaczenie, rodzaj, strona.items, pobranie, zasob
            )
            identyfikatory.extend(
                i for i in map(zasob.record_id, strona.items) if i is not None
            )
            pobranie.liczba_stron += 1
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
                polaczenie, pobranie, dict.fromkeys(identyfikatory), klient
            )
    except PolonError as e:
        if isinstance(e, PolonReloginRequired):
            polaczenie.oznacz_wymaga_logowania(e)
        pobranie.status = PolonPobranie.Status.BLAD
        pobranie.blad = str(e)
        pobranie.zakonczono = timezone.now()
        pobranie.save(update_fields=["status", "blad", "zakonczono"])
        raise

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
    if polaczenie.ostatni_blad:
        polaczenie.ostatni_blad = ""
        polaczenie.save(update_fields=["ostatni_blad"])
    return pobranie


def pobierz_wszystko(polaczenie, rodzaje=None, uzytkownik=None, **kw):
    """Pobiera kolejno podane rodzaje (domyślnie wszystkie).

    Błąd jednego rodzaju (np. brak roli w module patentów) nie przerywa
    pozostałych — jest zapisany w jego :class:`PolonPobranie`. Wygasły
    token przerywa całość (kolejne próby i tak by się nie udały).

    Dla jednego połączenia naraz działa tylko jedno pobieranie (znacznik
    :attr:`PolonPolaczenie.pobieranie_od`); drugie kończy się
    :class:`PobieranieJuzTrwa`.
    Zwraca listę ``(rodzaj, pobranie albo wyjątek)``.
    """
    if not polaczenie.zajmij_pobieranie():
        polaczenie.refresh_from_db(fields=["pobieranie_od"])
        raise PobieranieJuzTrwa(
            f"{polaczenie}: pobieranie danych z POL-on już trwa (od "
            f"{timezone.localtime(polaczenie.pobieranie_od):%Y-%m-%d %H:%M})."
        )
    try:
        kw.setdefault("klient", polaczenie.klient())
        wyniki = []
        for rodzaj in rodzaje or list(RodzajDanych):
            try:
                wyniki.append((rodzaj, pobierz(polaczenie, rodzaj, uzytkownik, **kw)))
            except PolonReloginRequired:
                raise
            except PolonError as e:
                logger.warning("POL-on: pobieranie %s nie powiodło się: %s", rodzaj, e)
                wyniki.append((rodzaj, e))
        return wyniki
    finally:
        polaczenie.zwolnij_pobieranie()
