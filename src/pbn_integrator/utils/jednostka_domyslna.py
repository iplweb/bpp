"""Przypisanie autora z PBN do jednostki domyślnej uczelni (FD 728).

PBN podaje bieżące zatrudnienie naukowca (``currentEmployments``) tylko na
poziomie instytucji — bez wydziału ani jednostki. Autor utworzony z takiego
naukowca nie dostawał dotąd żadnego przypisania do jednostki, więc BPP
pokazywało go jako „autora spoza uczelni”, choć w PBN i POL-on jest
pracownikiem. Teraz trafia do jednostki domyślnej uczelni, w której PBN
podaje zatrudnienie; właściwą jednostkę ustala potem import kadrowy albo
redaktor.
"""

from __future__ import annotations

import logging
from datetime import date

from django.db import transaction

from bpp.models import Autor_Jednostka, Jednostka, Uczelnia
from bpp.wersjonowanie import zarejestruj_utworzenie

logger = logging.getLogger(__name__)

# Tak nazywa jednostkę domyślną kreator importu z PBN („Jednostka Domyślna
# <skrót uczelni>”) i starsze bazy („Jednostka Domyślna”). Model nie ma flagi —
# patrz też ``przemapuj_prace_autora.forms.PREFIKS_JEDNOSTKI_DOMYSLNEJ``.
PREFIKS_JEDNOSTKI_DOMYSLNEJ = "Jednostka Domyślna"


def jednostka_domyslna_uczelni(uczelnia):
    """Jednostka domyślna ``uczelnia`` albo ``None``, gdy nie da się jej
    jednoznacznie wskazać. Niczego nie tworzy.

    Kolejność: „Jednostka Domyślna <skrót>” (kreator importu z PBN), potem
    „Jednostka Domyślna”, potem jedyna jednostka uczelni z tym prefiksem.
    Kilka pasujących (np. „Jednostka Domyślna - <wydział>” z komendy
    ``zaloz_jednostki_domyslne``) i żadna dokładnie → ``None``.
    """
    jednostki = Jednostka.objects.filter(uczelnia=uczelnia)
    for nazwa in (
        f"{PREFIKS_JEDNOSTKI_DOMYSLNEJ} {uczelnia.skrot}",
        PREFIKS_JEDNOSTKI_DOMYSLNEJ,
    ):
        jednostka = jednostki.filter(nazwa__iexact=nazwa).first()
        if jednostka is not None:
            return jednostka

    kandydaci = list(
        jednostki.filter(nazwa__istartswith=PREFIKS_JEDNOSTKI_DOMYSLNEJ)[:2]
    )
    if len(kandydaci) == 1:
        return kandydaci[0]
    return None


def biezace_zatrudnienia(scientist):
    """Lista ``currentEmployments`` z bieżącej wersji naukowca PBN."""
    return scientist.value("object", "currentEmployments", return_none=True) or []


def _data(wartosc):
    if not wartosc:
        return None
    try:
        return date.fromisoformat(str(wartosc)[:10])
    except ValueError:
        logger.warning("Nieczytelna data zatrudnienia z PBN: %r", wartosc)
        return None


def ma_jednostke_uczelni(autor, uczelnia):
    """Czy autor ma jakiekolwiek przypisanie do jednostki ``uczelnia`` innej
    niż jej jednostka obca (także zakończone — były pracownik)."""
    qs = Autor_Jednostka.objects.filter(autor=autor, jednostka__uczelnia=uczelnia)
    if uczelnia.obca_jednostka_id is not None:
        qs = qs.exclude(jednostka_id=uczelnia.obca_jednostka_id)
    return qs.exists()


def brakujace_przypisania(autor, zatrudnienia):
    """Lista ``(uczelnia, jednostka_domyslna, rozpoczal_prace)`` dla uczelni,
    w których PBN podaje bieżące zatrudnienie, a autor nie ma żadnej jej
    jednostki. Uczelnia bez jednoznacznej jednostki domyślnej jest pomijana
    (z ostrzeżeniem w logu)."""
    wynik = []
    widziane = set()
    for zatrudnienie in zatrudnienia:
        institution_id = zatrudnienie.get("institutionId")
        if not institution_id or institution_id in widziane:
            continue
        widziane.add(institution_id)

        for uczelnia in Uczelnia.objects.filter(pbn_uid_id=institution_id):
            if ma_jednostke_uczelni(autor, uczelnia):
                continue
            jednostka = jednostka_domyslna_uczelni(uczelnia)
            if jednostka is None:
                logger.warning(
                    "Autor %s pracuje wg PBN w %s, ale uczelnia nie ma "
                    "jednoznacznej jednostki domyślnej — pomijam przypisanie.",
                    autor.pk,
                    uczelnia.skrot,
                )
                continue
            od = _data(zatrudnienie.get("from") or zatrudnienie.get("startDate"))
            wynik.append((uczelnia, jednostka, od))
    return wynik


def przypisz_do_jednostki_domyslnej(autor, zatrudnienia, user=None, skad=""):
    """Utwórz przypisania z ``brakujace_przypisania`` i zapisz je w historii.

    ``zatrudnienia`` to ``currentEmployments`` naukowca PBN (przekazywane
    wprost, bo tworzenie autora w integratorze zjada je z wersji naukowca).
    Zwraca listę utworzonych ``Autor_Jednostka``.
    """
    utworzone = []
    for _uczelnia, jednostka, od in brakujace_przypisania(autor, zatrudnienia):
        with transaction.atomic():
            aj = Autor_Jednostka.objects.create(
                autor=autor, jednostka=jednostka, rozpoczal_prace=od
            )
        zarejestruj_utworzenie(
            user,
            aj,
            "Przypisano do jednostki domyślnej — w PBN bieżące zatrudnienie "
            f"w uczelni{f' ({skad})' if skad else ''}.",
        )
        utworzone.append(aj)
    return utworzone
