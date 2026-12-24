"""Strażnik pobierania z POL-on: przerywa pobieranie bez postępu."""

import logging
from datetime import timedelta

from django.db.models import Max
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import PolonInstytucja, PolonPobranie

logger = logging.getLogger(__name__)

#: Po tylu minutach bez żadnego postępu pobieranie uznajemy za zawieszone.
BEZ_POSTEPU_MINUT = 5


class PobieranieAnulowane(Exception):
    """Pobieranie przerwane przez strażnika albo przez użytkownika."""


def przerwij_pobieranie(uczelnia, powod):
    """Oznacza trwające pobrania uczelni jako przerwane (błąd z powodem)
    i zwalnia uczelnię, żeby można było pobrać dane od nowa. Zadanie
    w tle, jeśli jeszcze żyje, zauważy to przy najbliższym postępie
    i skończy się. Zwraca liczbę przerwanych pobrań."""
    teraz = timezone.now()
    przerwane = PolonPobranie.objects.filter(
        uczelnia=uczelnia, status=PolonPobranie.Status.W_TOKU
    ).update(
        przerwij=True,
        status=PolonPobranie.Status.BLAD,
        blad=powod,
        zakonczono=teraz,
    )
    PolonInstytucja.objects.filter(uczelnia=uczelnia).update(pobieranie_od=None)
    logger.warning("POL-on: przerwano pobieranie (%s): %s", uczelnia, powod)
    return przerwane


def ostatni_postep(instytucja):
    """Czas ostatniego postępu pobierania, które trwa dla ``instytucja``
    (albo jego startu, gdy nic jeszcze nie przyszło)."""
    if instytucja.pobieranie_od is None:
        return None
    sygnal = PolonPobranie.objects.filter(
        uczelnia_id=instytucja.uczelnia_id,
        rozpoczeto__gte=instytucja.pobieranie_od,
    ).aggregate(ostatni=Max(Coalesce("sygnal", "rozpoczeto")))["ostatni"]
    return max(filter(None, [sygnal, instytucja.pobieranie_od]))


def straz_pobierania(teraz=None):
    """Przerywa pobierania, w których od :data:`BEZ_POSTEPU_MINUT` minut
    nic się nie dzieje (zawieszone zapytanie, zabity worker, błąd, który
    nie zwolnił uczelni). Zwraca listę przerwanych uczelni."""
    teraz = teraz or timezone.now()
    granica = teraz - timedelta(minutes=BEZ_POSTEPU_MINUT)
    przerwane = []
    for instytucja in PolonInstytucja.objects.filter(
        pobieranie_od__lt=granica
    ).select_related("uczelnia"):
        ostatni = ostatni_postep(instytucja)
        if ostatni is not None and ostatni < granica:
            przerwij_pobieranie(
                instytucja.uczelnia,
                f"Pobieranie przerwane automatycznie: od {BEZ_POSTEPU_MINUT} "
                f"minut brak postępu (ostatni o "
                f"{timezone.localtime(ostatni):%H:%M}). Pobierz dane ponownie.",
            )
            przerwane.append(instytucja.uczelnia)
    return przerwane
