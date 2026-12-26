"""Wskazywanie osoby w czacie: „prace Kowalskiego”, a Kowalskich jest pięciu.

Model podaje nazwisko z pytania. Szuka BPP: jedną pasującą osobę model dostaje
od razu, a gdy pasuje kilka, wybiera użytkownik. Model poznaje wyłącznie numer
osoby w bazie — nazwisk, jednostek i liczby prac z BPP mu nie wysyłamy.
"""

from dataclasses import dataclass

from django.contrib.postgres.search import TrigramSimilarity
from django.db import OperationalError
from django.db.models import Count
from pydantic import BaseModel, ConfigDict

from ai_search.funkcje import wszystkie_pola_wymagane
from bpp.models import Autor
from bpp.models.cache import Autorzy
from bpp.util.statement_timeout import statement_timeout
from bpp.util.uczelnia_scope import scope_autor_do_uczelni, scope_autorzy_do_uczelni

#: Ile osób pokazujemy do wyboru; przy dłuższej liście trzeba podać imię.
MAKS_OSOB = 20
#: Ile nazwisk naraz.
MAKS_NAZWISK = 5
DLUGOSC_NAZWISKA = (2, 100)
#: Od tego podobieństwa (0–1) nazwisko uznajemy za literówkę szukanego.
PODOBIENSTWO = 0.45
LIMIT_CZASU_MS = 3000


class Osoba(BaseModel):
    """Prośba modelu o ustalenie, o kogo chodzi w pytaniu."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=wszystkie_pola_wymagane)
    nazwisko: str
    imiona: str | None = None
    #: Pytający chce kogoś innego niż osoba ustalona wcześniej.
    inna: bool | None = None

    @property
    def nazwa(self) -> str:
        return _oczysc(f"{self.nazwisko} {self.imiona or ''}")

    @property
    def klucz(self) -> str:
        return self.nazwa.casefold()


@dataclass
class Wybor:
    """Osoby, spośród których musi wybrać użytkownik (od największej liczby prac)."""

    klucz: str
    nazwa: str
    kandydaci: list[int]
    #: Pasuje więcej osób, niż pokazujemy.
    wiecej: bool = False


def _oczysc(tekst: str) -> str:
    return " ".join(tekst.replace("\0", "").split())


def _z_liczba_prac(autorzy, uczelnia) -> list[tuple[int, int]]:
    """Pary (numer autora, liczba prac), od największej liczby."""
    numery = list(autorzy.order_by().values_list("pk", flat=True).distinct())
    prace = dict(
        scope_autorzy_do_uczelni(Autorzy.objects.filter(autor__in=numery), uczelnia)
        .values_list("autor_id")
        .annotate(ile=Count("rekord_id", distinct=True))
    )
    return sorted(((pk, prace.get(pk, 0)) for pk in numery), key=lambda p: (-p[1], p))


def znajdz(osoba: Osoba, uczelnia=None) -> tuple[list[int], bool]:
    """(numery pasujących osób, czy na pewno o nie chodzi).

    Najpierw nazwisko dokładnie takie, potem człon nazwiska (Kowalska-Nowak),
    na końcu podobne. Osoby podobne albo bez zgodnego imienia to tylko
    propozycje: nawet jedną musi potwierdzić użytkownik."""
    nazwisko, imiona = _oczysc(osoba.nazwisko), _oczysc(osoba.imiona or "")
    if not DLUGOSC_NAZWISKA[0] <= len(nazwisko) <= DLUGOSC_NAZWISKA[1]:
        return [], False
    wszyscy = scope_autor_do_uczelni(Autor.objects.all(), uczelnia)
    proby = [
        (wszyscy.filter(nazwisko__iexact=nazwisko), True),
        (wszyscy.filter(nazwisko__icontains=nazwisko), False),
        (
            wszyscy.annotate(podobne=TrigramSimilarity("nazwisko", nazwisko)).filter(
                podobne__gte=PODOBIENSTWO
            ),
            False,
        ),
    ]
    with statement_timeout(LIMIT_CZASU_MS):
        for autorzy, pewne in proby:
            z_imieniem = autorzy
            for imie in imiona.split():
                # Inicjał („J.”) wystarczy.
                z_imieniem = z_imieniem.filter(imiona__icontains=imie.rstrip("."))
            if imiona and (pary := _z_liczba_prac(z_imieniem, uczelnia)):
                return [pk for pk, _ile in pary], pewne
            if pary := _z_liczba_prac(autorzy, uczelnia):
                return [pk for pk, _ile in pary], pewne and not imiona
    return [], False


def _linia(nazwa: str, numery: list[int]) -> str:
    return f'osoba "{nazwa}": id {", ".join(map(str, numery))}'


def sprawdz(
    prosby: list[Osoba], ustalone: dict, uczelnia=None
) -> tuple[list[str], Wybor | None]:
    """(linie dla modelu, osoba do wskazania przez użytkownika albo ``None``).

    ``ustalone``: {klucz: {"nazwa", "numery"}} z tej rozmowy; dopisujemy do
    niego osoby, które pasują jednoznacznie."""
    linie = []
    for osoba in prosby[:MAKS_NAZWISK]:
        znana = None if osoba.inna else ustalone.get(osoba.klucz)
        if znana:
            linie.append(_linia(znana["nazwa"], znana["numery"]))
            continue
        try:
            numery, pewne = znajdz(osoba, uczelnia)
        except OperationalError:
            linie.append(
                f'osoba "{osoba.nazwa}": nie udało się sprawdzić, '
                "szukaj po nazwisku operatorem ~"
            )
            continue
        if osoba.inna and osoba.klucz in ustalone:
            # „Innego Kowalskiego”: bez tego, o którego właśnie nie chodzi.
            dotad = ustalone[osoba.klucz]["numery"]
            numery, pewne = [pk for pk in numery if pk not in dotad], False
        if not numery:
            linie.append(f'osoba "{osoba.nazwa}": nikogo takiego nie ma w BPP')
        elif len(numery) == 1 and pewne:
            ustalone[osoba.klucz] = {"nazwa": osoba.nazwa, "numery": numery}
            linie.append(_linia(osoba.nazwa, numery))
        else:
            return linie, Wybor(
                klucz=osoba.klucz,
                nazwa=osoba.nazwa,
                kandydaci=numery[:MAKS_OSOB],
                wiecej=len(numery) > MAKS_OSOB,
            )
    return linie, None


def do_pokazania(numery: list[int], uczelnia=None) -> list[Autor]:
    """Autorzy z listy, z liczbą prac (``ile_prac``), w kolejności z listy."""
    autorzy = Autor.objects.select_related("tytul", "aktualna_jednostka").filter(
        pk__in=numery
    )
    prace = dict(_z_liczba_prac(autorzy, uczelnia))
    wg_numeru = {autor.pk: autor for autor in autorzy}
    wynik = []
    for pk in numery:
        if autor := wg_numeru.get(pk):  # mógł zostać tymczasem usunięty
            autor.ile_prac = prace.get(pk, 0)
            wynik.append(autor)
    return wynik


def opis_ustalonych(ustalone: dict) -> str:
    return "\n".join(_linia(o["nazwa"], o["numery"]) for o in ustalone.values())
