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
from dataclasses import dataclass
from datetime import date

from django.db import transaction
from django.db.models import Q

from bpp.models import Autor_Jednostka, Jednostka, Uczelnia
from bpp.wersjonowanie import zarejestruj_utworzenie

logger = logging.getLogger(__name__)

# Tak nazywa jednostkę domyślną kreator importu z PBN („Jednostka Domyślna
# <skrót uczelni>”) i starsze bazy („Jednostka Domyślna”). Model nie ma flagi —
# patrz też ``przemapuj_prace_autora.forms.PREFIKS_JEDNOSTKI_DOMYSLNEJ``.
PREFIKS_JEDNOSTKI_DOMYSLNEJ = "Jednostka Domyślna"


@dataclass(frozen=True)
class Przypisanie:
    """Planowane przypisanie autora do jednostki domyślnej uczelni."""

    uczelnia: Uczelnia
    jednostka: Jednostka
    od: date | None
    do: date | None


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
    if scientist is None:
        return []
    return scientist.value("object", "currentEmployments", return_none=True) or []


def q_zatrudniony_w(institution_id, prefiks=""):
    """``Q`` na naukowca PBN (albo, z ``prefiks="pbn_uid__"``, na autora):
    bieżąca wersja (``current: true`` — nie musi być pierwsza na liście)
    ma zatrudnienie w instytucji ``institution_id``."""
    return Q(
        **{
            f"{prefiks}versions__contains": [
                {
                    "current": True,
                    "object": {
                        "currentEmployments": [{"institutionId": str(institution_id)}]
                    },
                }
            ]
        }
    )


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


def brakujace_przypisania(autor, zatrudnienia, uczelnie=None, jednostki=None):
    """Lista ``Przypisanie`` dla uczelni, w których PBN podaje bieżące
    zatrudnienie, a autor nie ma żadnej jej jednostki.

    ``uczelnie`` — zawężenie do tych uczelni (domyślnie wszystkie);
    ``jednostki`` — słownik ``{uczelnia.pk: jednostka domyślna | None}``
    wyliczony raz dla wielu autorów (komenda). Uczelnia bez jednoznacznej
    jednostki domyślnej jest pomijana (z ostrzeżeniem w logu)."""
    if uczelnie is None:
        uczelnie = list(Uczelnia.objects.exclude(pbn_uid_id=None))
    if jednostki is None:
        jednostki = {}

    wynik = []
    widziane = set()
    for zatrudnienie in zatrudnienia:
        institution_id = zatrudnienie.get("institutionId")
        for uczelnia in uczelnie:
            if uczelnia.pbn_uid_id != institution_id or uczelnia.pk in widziane:
                continue
            widziane.add(uczelnia.pk)
            if ma_jednostke_uczelni(autor, uczelnia):
                continue
            if uczelnia.pk not in jednostki:
                jednostki[uczelnia.pk] = jednostka_domyslna_uczelni(uczelnia)
            jednostka = jednostki[uczelnia.pk]
            if jednostka is None:
                logger.warning(
                    "Autor %s pracuje wg PBN w %s, ale uczelnia nie ma "
                    "jednoznacznej jednostki domyślnej — pomijam przypisanie.",
                    autor.pk,
                    uczelnia.skrot,
                )
                continue
            wynik.append(
                Przypisanie(
                    uczelnia=uczelnia,
                    jednostka=jednostka,
                    od=_data(zatrudnienie.get("from") or zatrudnienie.get("startDate")),
                    do=_data(zatrudnienie.get("to") or zatrudnienie.get("endDate")),
                )
            )
    return wynik


def utworz_przypisania(autor, plan, user=None, skad=""):
    """Utwórz przypisania z ``plan`` (lista ``Przypisanie``) razem z wpisem
    w historii — każde atomowo. Zwraca listę utworzonych ``Autor_Jednostka``."""
    utworzone = []
    komentarz = (
        "Przypisano do jednostki domyślnej — w PBN bieżące zatrudnienie "
        f"w uczelni{f' ({skad})' if skad else ''}."
    )
    for przypisanie in plan:
        with transaction.atomic():
            aj = Autor_Jednostka.objects.create(
                autor=autor,
                jednostka=przypisanie.jednostka,
                rozpoczal_prace=przypisanie.od,
                zakonczyl_prace=przypisanie.do,
            )
            zarejestruj_utworzenie(user, aj, komentarz)
        utworzone.append(aj)
    return utworzone


def przypisz_do_jednostki_domyslnej(autor, zatrudnienia, user=None, skad=""):
    """``brakujace_przypisania`` + ``utworz_przypisania`` dla jednego autora.

    ``zatrudnienia`` to ``currentEmployments`` naukowca PBN (przekazywane
    wprost, bo tworzenie autora w integratorze zjada je z wersji naukowca).
    """
    return utworz_przypisania(
        autor, brakujace_przypisania(autor, zatrudnienia), user=user, skad=skad
    )
