"""Odtworzenie ``ostatnio_zmieniony`` z historii zmian (FD#651).

Od wersji 202611.1409 nocny ``denorm_rebuild`` (22:00) ustawiał bieżącą datę
wszystkim publikacjom spoza kosza. Przywracamy najpóźniejszą znaną datę zmiany:
historia admina (``LogEntry``), easyaudit, reversion, a gdy ich brak —
``utworzono``. Do historii liczą się też przywrócenie z kosza i nagrobek
OAI/CERIF (odpięcie ostatniego autora uczelni): BPP świadomie podbija wtedy datę,
a cofnięcie jej ukryłoby zmianę przed harvesterem. Zmiany, których żaden z tych dzienników nie zapisał (importy,
skrypty), są nie do odtworzenia — rekord dostaje wtedy datę wcześniejszą.

Naprawa ustępuje redaktorom: małe paczki w krótkich transakcjach, rekordy
zajęte przez kogoś są pomijane (``SKIP LOCKED``) i próbowane ponownie, a zapis
następuje tylko, gdy znacznik jest nadal taki, jak przy odczycie — równoległa
edycja zawsze wygrywa. Uruchamia ją ``bpp.przeliczenia`` po starcie workera
z nową wersją, czyli gdy nikt już nie psuje dat.
"""

import datetime
import logging
import time
from zoneinfo import ZoneInfo

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.db import OperationalError, connection, transaction
from django.db.models import Max
from django.utils import timezone

logger = logging.getLogger(__name__)

STREFA = ZoneInfo("Europe/Warsaw")
#: Soft-delete publikacji trafił na serwery testowe 21.11, na produkcję 22.11.
PIERWSZY_DZIEN = datetime.datetime(2026, 11, 21, tzinfo=STREFA)
#: Godziny, w których zmierzono stemple nocnego przeliczenia (wszystkie serwery).
GODZINY_PRZELICZENIA = (22, 23)

ROZMIAR_PACZKI = 100
PRZERWA_S = 0.2
PROBY = 3
PRZERWA_MIEDZY_PROBAMI_S = 30
#: ``lock_not_available`` i ``deadlock_detected`` — paczkę ponawiamy później.
KODY_ZAJETOSCI = {"55P03", "40P01"}


def _daty_z_dziennikow(model):
    """``{pk: najpóźniejsza data}`` z dzienników zmian. Po jednym zapytaniu
    grupującym na dziennik: ``object_id`` nie ma wszędzie indeksu, podzapytanie
    na rekord trwałoby na dużej bazie minuty."""
    from django.contrib.admin.models import LogEntry
    from reversion.models import Version

    from bpp.wersjonowanie import KOMENTARZ_WERSJI_POCZATKOWEJ
    from cerif_export.models import OdpietaPrzynaleznosc

    ct = ContentType.objects.get_for_model(model)
    zrodla = [
        (LogEntry.objects.filter(content_type=ct), "action_time"),
        (
            # Wersja początkowa to punkt odniesienia, nie zmiana rekordu.
            Version.objects.filter(content_type=ct).exclude(
                revision__comment=KOMENTARZ_WERSJI_POCZATKOWEJ
            ),
            "revision__date_created",
        ),
        (OdpietaPrzynaleznosc.objects.filter(content_type=ct), "utworzono"),
    ]
    if apps.is_installed("easyaudit"):
        from easyaudit.models import CRUDEvent

        zrodla.append((CRUDEvent.objects.filter(content_type=ct), "datetime"))

    daty = {}
    for qs, pole in zrodla:
        for object_id, data in (
            qs.order_by().values_list("object_id").annotate(data=Max(pole))
        ):
            if object_id is None or data is None:
                continue
            pk = str(object_id)
            if pk not in daty or data > daty[pk]:
                daty[pk] = data
    return daty


def wyznacz_poprawki(model, do=None):
    """Lista ``(pk, obecna data, poprawna data)`` rekordów ze stemplem nocnego
    przeliczenia. Data, która nie cofa znacznika, nie jest poprawką.

    ``do`` — górna granica stempli (początek pierwszej próby naprawy): późniejsze
    daty są prawdziwe, bo działa już poprawiony kod."""
    kandydaci = list(
        model.objects.filter(
            ostatnio_zmieniony__gte=PIERWSZY_DZIEN,
            ostatnio_zmieniony__lt=do or timezone.now(),
        )
        .order_by("pk")
        .values_list("pk", "ostatnio_zmieniony", "utworzono", "restored_at")
    )
    kandydaci = [
        k for k in kandydaci if k[1].astimezone(STREFA).hour in GODZINY_PRZELICZENIA
    ]
    if not kandydaci:
        return []

    daty = _daty_z_dziennikow(model)
    poprawki = []
    for pk, obecna, utworzono, przywrocono in kandydaci:
        znane = [
            d for d in (daty.get(str(pk)), utworzono, przywrocono) if d is not None
        ]
        if znane and max(znane) < obecna:
            poprawki.append((pk, obecna, max(znane)))
    return poprawki


def _zapisz_paczke(model, paczka):
    """Zwraca ``(liczba zapisanych, zajęte do ponowienia)``.

    Na blokady nie czekamy. Wiersz zajęty pomija ``SKIP LOCKED``; blokadę
    doradczą, którą biorą triggery cache (``bpp_refresh_*``, migracja 0432,
    także przy zmianie samych autorstw), próbujemy wziąć PRZED zapisem. Czekanie
    na nią z zablokowanym wierszem mogłoby zakleszczyć się z redaktorem i to
    jego transakcję odrzuciłaby baza. ``no_key`` nie wstrzymuje dopisywania
    autorów (``KEY SHARE`` na publikacji).
    """
    ct = ContentType.objects.get_for_model(model).pk
    zajete = []
    zapisane = 0
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET LOCAL lock_timeout = '500ms'")
        wolne = dict(
            model.objects.select_for_update(skip_locked=True, no_key=True, of=("self",))
            .filter(pk__in=[pk for pk, _, _ in paczka])
            .order_by("pk")
            .values_list("pk", "ostatnio_zmieniony")
        )
        for pk, obecna, poprawna in paczka:
            if pk not in wolne:
                # Zajęty albo już w koszu — kosz odsieje ponowny odczyt.
                zajete.append((pk, obecna, poprawna))
                continue
            if wolne[pk] != obecna:
                continue  # edytowany w międzyczasie
            cur.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", [ct, pk])
            if not cur.fetchone()[0]:
                zajete.append((pk, obecna, poprawna))
                continue
            zapisane += model.objects.filter(pk=pk).update(ostatnio_zmieniony=poprawna)
    return zapisane, zajete


def napraw_model(model, do=None):
    """Naprawia jeden model. Zwraca ``(poprawione, nadal zajęte)``."""
    poprawione = 0
    do_zrobienia = wyznacz_poprawki(model, do)
    logger.info("FD#651: %s: do poprawy %s", model.__name__, len(do_zrobienia))
    for proba in range(PROBY):
        if proba:
            time.sleep(PRZERWA_MIEDZY_PROBAMI_S)
            aktualne = dict(
                model.objects.filter(pk__in=[p[0] for p in do_zrobienia]).values_list(
                    "pk", "ostatnio_zmieniony"
                )
            )
            do_zrobienia = [p for p in do_zrobienia if aktualne.get(p[0]) == p[1]]
        zajete = []
        for start in range(0, len(do_zrobienia), ROZMIAR_PACZKI):
            paczka = do_zrobienia[start : start + ROZMIAR_PACZKI]
            try:
                n, pominiete = _zapisz_paczke(model, paczka)
            except OperationalError as e:
                if getattr(e.__cause__, "sqlstate", None) not in KODY_ZAJETOSCI and (
                    getattr(e.__cause__, "pgcode", None) not in KODY_ZAJETOSCI
                ):
                    raise
                n, pominiete = 0, paczka
            poprawione += n
            zajete += pominiete
            time.sleep(PRZERWA_S)
        do_zrobienia = zajete
        if not do_zrobienia:
            break
    logger.info("FD#651: %s: poprawiono %s", model.__name__, poprawione)
    return poprawione, len(do_zrobienia)


def napraw_ostatnio_zmieniony(do=None):
    """Naprawia wszystkie modele publikacji. Zwraca liczbę poprawionych."""
    from bpp.models import (
        Patent,
        Praca_Doktorska,
        Praca_Habilitacyjna,
        Wydawnictwo_Ciagle,
        Wydawnictwo_Zwarte,
    )

    razem = 0
    zajete = {}
    for model in (
        Wydawnictwo_Ciagle,
        Wydawnictwo_Zwarte,
        Patent,
        Praca_Doktorska,
        Praca_Habilitacyjna,
    ):
        poprawione, nadal_zajete = napraw_model(model, do)
        razem += poprawione
        if nadal_zajete:
            zajete[model.__name__] = nadal_zajete
    if zajete:
        # Wyjątek zostawia naprawę zaległą: następny start workera dokończy.
        raise RuntimeError(f"FD#651: rekordy nadal zajęte: {zajete}")
    return razem
