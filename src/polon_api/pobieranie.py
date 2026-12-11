"""Zrzut surowych danych z API POL-on do tabeli :class:`PolonRekord`.

Zapis jest idempotentny: rekord identyfikuje trójka (instytucja, rodzaj,
identyfikator z POL-on); ponowne pobranie nadpisuje JSON i datę ostatniego
pobrania, a data pierwszego pobrania zostaje.
"""

import logging
from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from .dane_osobowe import usun_dane_identyfikacyjne
from .exceptions import PolonError, PolonWymaganePonowneLogowanie
from .models import PolonPobranie, PolonPolaczenie, PolonRekord, RodzajDanych

logger = logging.getLogger(__name__)

DOMYSLNY_ROZMIAR_STRONY = 100


@dataclass(frozen=True)
class Zrodlo:
    """Endpoint listujący danego rodzaju danych (ze specyfikacji OpenAPI
    modułu: ``https://polon2.opi.org.pl/<moduł>-api/v3/api-docs``)."""

    sciezka: str
    #: Klucze identyfikatora rekordu, sprawdzane po kolei.
    klucze_id: tuple
    parametry: dict = field(default_factory=dict)


ZRODLA = {
    # Zweryfikowane na produkcji (200, stronicowanie page/size, ``content``).
    RodzajDanych.PRACOWNIK: Zrodlo(
        "employees-api/v2.0/employees/find", ("employeeId",)
    ),
    # Poniższe — według specyfikacji OpenAPI, jeszcze bez próby na
    # produkcji. projects-api nie opisuje odpowiedzi /projects/v2, stąd
    # kilka kandydatów na identyfikator.
    RodzajDanych.PROJEKT: Zrodlo(
        "projects-api/projects/v2", ("projectId", "id", "uuid")
    ),
    RodzajDanych.PATENT: Zrodlo("patents-api/patents", ("id",)),
    RodzajDanych.OSIAGNIECIE_ARTYSTYCZNE: Zrodlo(
        "arts-api/v1.0/artisticAchievements/find", ("achievementId",)
    ),
}


def identyfikator(rekord, klucze_id):
    if not isinstance(rekord, dict):
        return None
    for klucz in klucze_id:
        wartosc = rekord.get(klucz)
        if wartosc not in (None, ""):
            return str(wartosc)
    return None


def zapisz_strone(polaczenie, rodzaj, elementy, pobranie, klucze_id):
    """Upsert jednej strony rekordów. Zwraca (zapisane, nowe, pominięte)."""
    teraz = timezone.now()
    rekordy = {}
    pominiete = 0
    for element in elementy:
        ident = identyfikator(element, klucze_id)
        if ident is None:
            pominiete += 1
            continue
        rekordy[ident] = usun_dane_identyfikacyjne(element)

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
) -> PolonPobranie:
    """Pobiera wszystkie strony danego rodzaju i zapisuje je w bazie.

    Błąd API jest zapisywany w :class:`PolonPobranie` (status „błąd”)
    i rzucany dalej. Wygasły token dodatkowo oznacza połączenie jako
    wymagające ponownego logowania.
    """
    rodzaj = RodzajDanych(rodzaj)
    zrodlo = ZRODLA[rodzaj]
    if not polaczenie.instytucja_uuid:
        raise PolonError(
            "Połączenie z POL-on nie ma wybranej instytucji — wybierz ją w panelu."
        )
    pobranie = PolonPobranie.objects.create(
        polaczenie=polaczenie, rodzaj=rodzaj, uzytkownik=uzytkownik
    )
    klient = klient or polaczenie.klient()
    try:
        for strona in klient.stronicuj(
            zrodlo.sciezka, params=zrodlo.parametry, rozmiar_strony=rozmiar_strony
        ):
            with transaction.atomic():
                zapisane, nowe, pominiete = zapisz_strone(
                    polaczenie, rodzaj, strona.elementy, pobranie, zrodlo.klucze_id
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
    except PolonError as e:
        if isinstance(e, PolonWymaganePonowneLogowanie):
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
            ", ".join(zrodlo.klucze_id),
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
    Zwraca listę ``(rodzaj, pobranie albo wyjątek)``.
    """
    kw.setdefault("klient", polaczenie.klient())
    wyniki = []
    for rodzaj in rodzaje or list(RodzajDanych):
        try:
            wyniki.append((rodzaj, pobierz(polaczenie, rodzaj, uzytkownik, **kw)))
        except PolonWymaganePonowneLogowanie:
            raise
        except PolonError as e:
            logger.warning("POL-on: pobieranie %s nie powiodło się: %s", rodzaj, e)
            wyniki.append((rodzaj, e))
    return wyniki
