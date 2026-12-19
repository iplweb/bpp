"""Dołączanie plików pracy do rekordu jako elementy repozytorium.

Wspólne dla importera publikacji (plik PDF, z którego odczytano dane,
oraz pliki zgłoszenia powiązanego z importem) i dla dodawania pracy
w redagowaniu na podstawie zgłoszenia (``?numer_zgloszenia=``).

Zasady:

* plik jest KOPIOWANY (``element_repozytorium_upload_to``) — oryginał
  zostaje przy zgłoszeniu albo w plikach importera,
* element dostaje rodzaj „pełny tekst” i tryb dostępu NIEJAWNY — o tym,
  czy plik ma być publiczny, decyduje redaktor,
* ponowne wywołanie nie dubluje plików: plik o tej samej treści (rozmiar
  i SHA-256), który rekord już ma — także w koszu — jest pomijany,
* brak pliku na dysku nie jest błędem: rekord zostaje bez elementu,
  a wywołujący dostaje nazwę pliku do komunikatu dla redaktora.
"""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass, field

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile

from bpp.const import TRYB_DOSTEPU

logger = logging.getLogger(__name__)

RODZAJ_PELNY_TEKST = "pełny tekst"

#: Długość pola ``Element_Repozytorium.nazwa_pliku``.
_MAKS_NAZWA = 200


@dataclass
class WynikDolaczania:
    dolaczone: list[str] = field(default_factory=list)
    juz_byly: list[str] = field(default_factory=list)
    brakujace: list[str] = field(default_factory=list)

    def komunikat_o_brakujacych(self) -> str:
        if not self.brakujace:
            return ""
        return (
            "Nie dołączono do rekordu (nie ma ich już na serwerze): "
            + ", ".join(f"„{n}”" for n in self.brakujace)
            + ". Dodaj je ręcznie w sekcji „Elementy repozytorium”."
        )

    def komunikat_o_dolaczonych(self) -> str:
        if not self.dolaczone:
            return ""
        return (
            "Dołączono do rekordu jako elementy repozytorium (niejawne — "
            "żeby udostępnić plik, zmień tryb dostępu): "
            + ", ".join(f"„{n}”" for n in self.dolaczone)
            + "."
        )


def _czytaj(zrodlo) -> bytes | None:
    """Treść pliku: ścieżka na dysku albo ``FieldFile``. ``None`` = brak."""
    if not zrodlo:
        return None
    if isinstance(zrodlo, str | os.PathLike):
        try:
            with open(zrodlo, "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None
    if not zrodlo.storage.exists(zrodlo.name):
        return None
    with zrodlo.storage.open(zrodlo.name, "rb") as f:
        return f.read()


def _skrot(dane: bytes) -> str:
    return hashlib.sha256(dane).hexdigest()


def _skroty_plikow_rekordu(rekord, rozmiar) -> set[str]:
    """Skróty plików rekordu (także w koszu) o danym rozmiarze."""
    from bpp.models import Element_Repozytorium

    skroty = set()
    for el in Element_Repozytorium.global_objects.filter(
        content_type=ContentType.objects.get_for_model(rekord), object_id=rekord.pk
    ).exclude(plik=""):
        try:
            if el.plik.size != rozmiar:
                continue
        except FileNotFoundError:
            continue  # plik elementu zniknął z dysku — nie jest duplikatem
        dane = _czytaj(el.plik)
        if dane is not None:
            skroty.add(_skrot(dane))
    return skroty


def dolacz_pliki_do_rekordu(rekord, pliki) -> WynikDolaczania:
    """Dołącz pliki do ``rekord`` jako elementy repozytorium.

    ``pliki`` — pary ``(zrodlo, nazwa)``: ``zrodlo`` to ścieżka na dysku
    albo ``FieldFile``, ``nazwa`` — nazwa pokazywana redaktorowi.
    """
    from bpp.models import Element_Repozytorium

    wynik = WynikDolaczania()
    for zrodlo, nazwa in pliki:
        nazwa = (nazwa or os.path.basename(str(getattr(zrodlo, "name", zrodlo))))[
            :_MAKS_NAZWA
        ]
        dane = _czytaj(zrodlo)
        if dane is None:
            logger.warning(
                "Plik „%s” (%s) nie istnieje — nie dołączono go do rekordu %s",
                nazwa,
                getattr(zrodlo, "name", zrodlo),
                rekord.pk,
            )
            wynik.brakujace.append(nazwa)
            continue
        if _skrot(dane) in _skroty_plikow_rekordu(rekord, len(dane)):
            wynik.juz_byly.append(nazwa)
            continue
        element = Element_Repozytorium(
            rekord=rekord,
            rodzaj=RODZAJ_PELNY_TEKST,
            nazwa_pliku=nazwa,
            tryb_dostepu=TRYB_DOSTEPU.NIEJAWNY.value,
        )
        element.plik.save(nazwa, ContentFile(dane), save=True)
        wynik.dolaczone.append(nazwa)
    return wynik


def pliki_zgloszenia(zgloszenie) -> list:
    """Plik główny i załączniki zgłoszenia jako pary ``(FieldFile, nazwa)``."""
    pliki = []
    if zgloszenie.plik:
        pliki.append(
            (
                zgloszenie.plik,
                zgloszenie.oryginalna_nazwa_pliku
                or os.path.basename(zgloszenie.plik.name),
            )
        )
    for zalacznik in zgloszenie.zalaczniki.all():
        if zalacznik.plik:
            pliki.append(
                (
                    zalacznik.plik,
                    zalacznik.oryginalna_nazwa_pliku
                    or os.path.basename(zalacznik.plik.name),
                )
            )
    return pliki
