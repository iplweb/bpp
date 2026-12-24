"""Pliki PDF przesłane do importera (dostawca „Plik PDF”).

Zadanie Celery dostaje tylko id sesji importu, więc plik musi przeżyć
żądanie HTTP: zapisujemy go w ``MEDIA_ROOT/protected/importer_publikacji_pdf``
pod losową nazwą, a w ``ImportSession.identifier`` trafia klucz
``<32 znaki hex>/<oryginalna nazwa>``. Oryginalna nazwa jest tylko po to,
żeby redaktor rozpoznał sesję na liście — plik na dysku wskazuje wyłącznie
część hex, więc identyfikatora nie da się użyć do odczytu cudzej ścieżki.

``protected/`` nie jest serwowany publicznie (nginx/sendfile).
"""

import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from django.conf import settings
from django.utils.translation import gettext_noop

KATALOG_PDF = "importer_publikacji_pdf"

#: Nazwa dostawcy „Plik PDF” (``providers.pdf.NAZWA``) — powtórzona, żeby
#: ten moduł nie importował dostawców.
# Nazwa dostawcy jest kluczem w bazie (``ImportSession.provider_name``) —
# po polsku; ``gettext_noop`` tylko dodaje ją do katalogu tłumaczeń.
NAZWA_DOSTAWCY = gettext_noop("Plik PDF")

#: Limit rozmiaru przesyłanego PDF-a. GROBID czyta tylko nagłówek, ale
#: plik idzie do niego w całości.
MAX_ROZMIAR_PDF = 50 * 1024 * 1024

_KLUCZ_RE = re.compile(r"^([0-9a-f]{32})/([^/\\\x00-\x1f]{1,200})$")


def katalog_pdf() -> str:
    """Liczone w runtime, żeby działało ``override_settings(MEDIA_ROOT=…)``."""
    return os.path.join(settings.MEDIA_ROOT, "protected", KATALOG_PDF)


def _bezpieczna_nazwa(nazwa: str) -> str:
    nazwa = os.path.basename((nazwa or "").replace("\\", "/"))
    nazwa = re.sub(r"[\x00-\x1f]", "", nazwa).strip() or "plik.pdf"
    if len(nazwa) > 200:
        rdzen, ext = os.path.splitext(nazwa)
        nazwa = rdzen[: 200 - len(ext)] + ext
    return nazwa


def zapisz_pdf(plik) -> str:
    """Zapisz przesłany plik; zwraca klucz do ``ImportSession.identifier``."""
    os.makedirs(katalog_pdf(), exist_ok=True)
    hex_ = uuid.uuid4().hex
    with open(os.path.join(katalog_pdf(), f"{hex_}.pdf"), "wb") as out:
        for chunk in plik.chunks():
            out.write(chunk)
    return f"{hex_}/{_bezpieczna_nazwa(plik.name)}"


def poprawny_klucz(klucz: str) -> bool:
    return bool(_KLUCZ_RE.fullmatch(klucz or ""))


def nazwa_z_klucza(klucz: str) -> str:
    m = _KLUCZ_RE.fullmatch(klucz or "")
    return m.group(2) if m else ""


def sciezka_pdf(klucz: str) -> str | None:
    """Ścieżka pliku dla klucza albo ``None`` (zły klucz, brak pliku)."""
    m = _KLUCZ_RE.fullmatch(klucz or "")
    if not m:
        return None
    sciezka = os.path.join(katalog_pdf(), f"{m.group(1)}.pdf")
    return sciezka if os.path.isfile(sciezka) else None


# --- Zarządzanie plikami (strona w adminie) ----------------------------------

_PLIK_RE = re.compile(r"^([0-9a-f]{32})\.pdf$")


@dataclass
class PlikPdf:
    hex: str
    rozmiar: int
    zmieniony: datetime
    #: Sesje importu używające pliku (zwykle jedna; uzupełnia ``lista_plikow``).
    sesje: list = field(default_factory=list)

    @property
    def nazwa(self) -> str:
        """Oryginalna nazwa z identyfikatora sesji (gdy sesja istnieje)."""
        for sesja in self.sesje:
            nazwa = nazwa_z_klucza(sesja.identifier)
            if nazwa:
                return nazwa
        return f"{self.hex}.pdf"

    @property
    def sciezka(self) -> str:
        return os.path.join(katalog_pdf(), f"{self.hex}.pdf")


def lista_plikow() -> list[PlikPdf]:
    """Pliki w katalogu importera, najstarsze pierwsze, z sesjami importu."""
    from .models import ImportSession

    katalog = katalog_pdf()
    try:
        wpisy = list(os.scandir(katalog))
    except FileNotFoundError:
        return []  # nikt jeszcze nie przesłał PDF-a

    pliki = {}
    for wpis in wpisy:
        m = _PLIK_RE.match(wpis.name)
        if not m or not wpis.is_file():
            continue
        st = wpis.stat()
        pliki[m.group(1)] = PlikPdf(
            hex=m.group(1),
            rozmiar=st.st_size,
            zmieniony=datetime.fromtimestamp(st.st_mtime, tz=UTC),
        )

    if pliki:
        sesje = ImportSession.objects.filter(provider_name=NAZWA_DOSTAWCY).only(
            "pk", "identifier", "status", "created"
        )
        for sesja in sesje:
            plik = pliki.get(sesja.identifier[:32])
            if plik is not None:
                plik.sesje.append(sesja)

    return sorted(pliki.values(), key=lambda p: p.zmieniony)


def usun_pliki(hexy) -> tuple[int, int]:
    """Skasuj pliki o podanych kluczach; zwraca (liczba, bajty)."""
    liczba = bajty = 0
    for hex_ in hexy:
        if not re.fullmatch(r"[0-9a-f]{32}", hex_ or ""):
            continue
        sciezka = os.path.join(katalog_pdf(), f"{hex_}.pdf")
        try:
            rozmiar = os.path.getsize(sciezka)
            os.remove(sciezka)
        except FileNotFoundError:
            continue  # skasowany w międzyczasie (druga karta, drugi admin)
        liczba += 1
        bajty += rozmiar
    return liczba, bajty
