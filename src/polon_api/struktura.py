"""Porównanie struktury uczelni z POL-on z jednostkami w BPP.

Źródło: jednostki organizacyjne pobrane z POL-on (:class:`PolonRekord`
rodzaju „jednostka”, spłaszczone drzewo z ``parentUuid`` — patrz
:func:`polon_api.pobieranie.pobierz_jednostki`). Pola wg specyfikacji
OpenAPI ``institutions-api`` (``UnitDetailsDto``): ``uuid``, ``name``,
``parentUuid``, ``kind``, ``status``, ``creationDate``,
``liquidationDate``.

Dopasowanie jednostki POL-on do :class:`bpp.models.Jednostka`:

1. po UUID — :attr:`Jednostka.polon_uuid` (jednostka powiązana),
2. propozycja po nazwie — ta sama nazwa (bez różnic w wielkości liter
   i odstępach), jednoznacznie po obu stronach; propozycja niczego nie
   zapisuje, dopóki użytkownik jej nie zatwierdzi.

Zmiany w BPP (po podglądzie i potwierdzeniu) to tylko: powiązanie
jednostki BPP z jednostką POL-on (zapis UUID) oraz dopisanie jednostki,
której w BPP brak. Różnice nazw, jednostki nadrzędnej i aktywności są
pokazywane, ale niczego same nie zmieniają.
"""

import re
import unicodedata
import uuid as uuidlib
from dataclasses import dataclass, field
from datetime import date

from django.db import transaction
from django.db.models import TextChoices
from django.utils import timezone

from bpp.models import Jednostka
from bpp.wersjonowanie import zarejestruj_utworzenie, zmiana_rekordu

from .models import PolonPobranie, PolonRekord, RodzajDanych
from .pracownik import data as _data_iso

#: Wartości ``status`` jednostki w POL-on oznaczające jednostkę
#: zlikwidowaną. Specyfikacja OpenAPI nie podaje listy wartości (pole jest
#: zwykłym tekstem), więc rozstrzyga przede wszystkim ``liquidationDate``;
#: status sprawdzamy dodatkowo, po fragmencie słowa.
ZNACZNIKI_LIKWIDACJI = ("LIQUIDAT", "ZLIKWID", "CLOSED", "DELETED", "INACTIVE")

AKCJA_DOPISZ = "dopisz"
AKCJA_POWIAZ = "powiaz:"
PREFIKS_POLA = "akcja-"


def klucz_uuid(wartosc) -> str:
    """UUID w postaci kanonicznej (małe litery, z myślnikami), żeby UUID
    z POL-on i z :attr:`Jednostka.polon_uuid` dało się porównać."""
    try:
        return str(uuidlib.UUID(str(wartosc)))
    except ValueError:
        return str(wartosc)


def _data(wartosc):
    try:
        return _data_iso(wartosc)
    except ValueError:
        return None  # niepoprawna data z POL-on — traktujemy jak brak


class Stan(TextChoices):
    POWIAZANA = "powiazana", "powiązana (UUID)"
    PROPOZYCJA = "propozycja", "ta sama nazwa — do powiązania"
    TYLKO_POLON = "tylko_polon", "tylko w POL-on"
    TYLKO_BPP = "tylko_bpp", "tylko w BPP"


def normalizuj_nazwe(nazwa) -> str:
    """Nazwa do porównania: bez cudzysłowów, wielkości liter, nadmiarowych
    odstępów i polskich znaków (literówki typu „Ksiegowy” zdarzają się
    po obu stronach)."""
    nazwa = re.sub(r"[„”\"“]", "", str(nazwa or "")).casefold()
    nazwa = nazwa.replace("ł", "l")
    nazwa = "".join(
        z for z in unicodedata.normalize("NFKD", nazwa) if not unicodedata.combining(z)
    )
    return " ".join(nazwa.split())


@dataclass
class JednostkaPolon:
    uuid: str
    nazwa: str
    rodzic_uuid: str | None
    rodzaj: str
    status: str
    utworzona: date | None
    zlikwidowana: date | None
    poziom: int = 0

    @classmethod
    def z_danych(cls, uuid, dane):
        return cls(
            uuid=klucz_uuid(uuid),
            nazwa=str(dane.get("name") or "").strip(),
            rodzic_uuid=(
                klucz_uuid(dane["parentUuid"]) if dane.get("parentUuid") else None
            ),
            rodzaj=str(dane.get("kind") or ""),
            status=str(dane.get("status") or ""),
            utworzona=_data(dane.get("creationDate")),
            zlikwidowana=_data(dane.get("liquidationDate")),
        )

    @property
    def aktywna(self) -> bool:
        if self.zlikwidowana is not None and self.zlikwidowana <= timezone.localdate():
            return False
        status = self.status.upper()
        return not any(z in status for z in ZNACZNIKI_LIKWIDACJI)

    def opis_aktywnosci(self) -> str:
        if self.aktywna:
            return "działa"
        if self.zlikwidowana:
            return f"zlikwidowana {self.zlikwidowana:%Y-%m-%d}"
        return f"zlikwidowana (status {self.status})"


@dataclass
class Wiersz:
    stan: str
    polon: JednostkaPolon | None = None
    jednostka: Jednostka | None = None
    roznice: list = field(default_factory=list)
    uwagi: list = field(default_factory=list)
    poziom: int = 0

    @property
    def nazwa_pola(self):
        return PREFIKS_POLA + self.polon.uuid if self.polon else ""

    @property
    def domyslna_akcja(self):
        if self.stan == Stan.PROPOZYCJA:
            return f"{AKCJA_POWIAZ}{self.jednostka.pk}"
        return ""

    @property
    def klasa_poziomu(self):
        return min(self.poziom, 9)

    def get_stan_display(self):
        return Stan(self.stan).label


@dataclass
class Porownanie:
    wiersze: list
    polon: dict  # uuid → JednostkaPolon
    jednostki: dict  # pk → Jednostka (jednostki uczelni)
    wolne: list  # jednostki BPP bez polon_uuid (do ręcznego powiązania)
    ostatnie_pobranie: PolonPobranie | None = None

    @property
    def opcje_wolnych(self):
        """``(pk, etykieta)`` jednostek BPP do ręcznego powiązania, z wcięciem
        poziomu drzewa."""
        return [(j.pk, "– " * j.level + j.nazwa) for j in self.wolne]

    def liczby(self):
        wynik = dict.fromkeys(Stan.values, 0)
        for w in self.wiersze:
            wynik[w.stan] += 1
        return [(s, Stan(s).label, wynik[s]) for s in Stan.values]


def rekordy_jednostek(uczelnia):
    rekordy = PolonRekord.objects.filter(
        uczelnia=uczelnia, rodzaj=RodzajDanych.JEDNOSTKA
    )
    powiazanie = getattr(uczelnia, "polon_instytucja", None)
    if powiazanie is not None and powiazanie.instytucja_uuid:
        rekordy = rekordy.filter(instytucja_uuid=powiazanie.instytucja_uuid)
    return rekordy


def jednostki_polon(uczelnia) -> dict:
    """Jednostki z POL-on w kolejności drzewa (rodzic przed dziećmi,
    rodzeństwo alfabetycznie), z poziomem zagnieżdżenia."""
    wszystkie = {
        klucz_uuid(r.identyfikator): JednostkaPolon.z_danych(
            r.identyfikator, r.dane or {}
        )
        for r in rekordy_jednostek(uczelnia).only("identyfikator", "dane")
    }
    dzieci = {}
    for j in wszystkie.values():
        # Rodzic spoza pobranych jednostek (np. sama instytucja) = korzeń.
        rodzic = j.rodzic_uuid if j.rodzic_uuid in wszystkie else None
        dzieci.setdefault(rodzic, []).append(j)

    wynik = {}

    def odwiedz(rodzic, poziom):
        for j in sorted(dzieci.get(rodzic, []), key=lambda x: x.nazwa.casefold()):
            if j.uuid in wynik:
                continue  # zabezpieczenie przed cyklem w danych
            j.poziom = poziom
            wynik[j.uuid] = j
            odwiedz(j.uuid, poziom + 1)

    odwiedz(None, 0)
    # Jednostki w cyklu (nieosiągalne z korzenia) — na końcu, bez wcięcia.
    for uuid, j in wszystkie.items():
        wynik.setdefault(uuid, j)
    return wynik


def _rodzic_polon(polon, j):
    return polon.get(j.rodzic_uuid) if j.rodzic_uuid else None


def _roznice(j, jednostka, polon, odpowiedniki, wiersz):
    # Różnicę pokazujemy dokładnie (także literówki i polskie znaki), choć
    # dopasowanie po nazwie je pomija.
    if " ".join(j.nazwa.split()) != " ".join(jednostka.nazwa.split()):
        wiersz.roznice.append(f"Nazwa: POL-on „{j.nazwa}”, BPP „{jednostka.nazwa}”")

    rodzic = _rodzic_polon(polon, j)
    if rodzic is None:
        if jednostka.parent_id is not None:
            wiersz.roznice.append(
                "Jednostka nadrzędna: w POL-on najwyższy poziom, w BPP "
                f"„{jednostka.parent.nazwa}”"
            )
    elif rodzic.uuid not in odpowiedniki:
        wiersz.uwagi.append(
            f"Jednostka nadrzędna w POL-on („{rodzic.nazwa}”) nie ma "
            "odpowiednika w BPP."
        )
    elif odpowiedniki[rodzic.uuid].pk != jednostka.parent_id:
        w_bpp = f"„{jednostka.parent.nazwa}”" if jednostka.parent_id else "brak"
        wiersz.roznice.append(
            f"Jednostka nadrzędna: POL-on „{rodzic.nazwa}”, BPP {w_bpp}"
        )

    if j.aktywna != jednostka.aktualna:
        w_bpp = "aktualna" if jednostka.aktualna else "nieaktualna"
        wiersz.roznice.append(f"Aktywność: POL-on {j.opis_aktywnosci()}, BPP {w_bpp}")


def _po_nazwie(jednostki):
    wynik = {}
    for j in jednostki:
        wynik.setdefault(normalizuj_nazwe(j.nazwa), []).append(j)
    return wynik


@dataclass
class _Dopasowanie:
    po_uuid: dict  # uuid POL-on → Jednostka powiązana
    propozycje: dict  # uuid POL-on → Jednostka o tej samej nazwie
    polon_po_nazwie: dict  # nazwa → niepowiązane jednostki POL-on
    wolne_po_nazwie: dict  # nazwa → jednostki BPP bez UUID

    @classmethod
    def policz(cls, polon, jednostki):
        po_uuid = {klucz_uuid(j.polon_uuid): j for j in jednostki if j.polon_uuid}
        wolne_po_nazwie = _po_nazwie(j for j in jednostki if not j.polon_uuid)
        polon_po_nazwie = _po_nazwie(j for j in polon if j.uuid not in po_uuid)
        # Propozycje po nazwie — tylko jednoznaczne po obu stronach.
        propozycje = {
            z_polon[0].uuid: wolne_po_nazwie[nazwa][0]
            for nazwa, z_polon in polon_po_nazwie.items()
            if len(z_polon) == 1 and len(wolne_po_nazwie.get(nazwa, [])) == 1
        }
        return cls(po_uuid, propozycje, polon_po_nazwie, wolne_po_nazwie)

    @property
    def odpowiedniki(self):
        return {**self.propozycje, **self.po_uuid}

    def uwagi_bez_pary(self, j):
        nazwa = normalizuj_nazwe(j.nazwa)
        if len(self.polon_po_nazwie.get(nazwa, [])) > 1:
            return ["W POL-on jest kilka jednostek o tej nazwie — powiąż ręcznie."]
        if len(self.wolne_po_nazwie.get(nazwa, [])) > 1:
            return ["W BPP jest kilka jednostek o tej nazwie — powiąż ręcznie."]
        return []


def _wiersz_bpp(jednostka, obca_id):
    wiersz = Wiersz(stan=Stan.TYLKO_BPP, jednostka=jednostka, poziom=jednostka.level)
    if jednostka.polon_uuid:
        wiersz.uwagi.append(
            f"Powiązana z UUID {jednostka.polon_uuid}, którego nie ma "
            "w pobranych danych POL-on (jednostka usunięta w POL-on albo "
            "dane pochodzą z innej instytucji)."
        )
    if jednostka.pk == obca_id:
        wiersz.uwagi.append("Obca jednostka uczelni — w POL-on jej nie będzie.")
    elif not jednostka.skupia_pracownikow:
        wiersz.uwagi.append("Nie skupia pracowników.")
    return wiersz


def porownaj(uczelnia) -> Porownanie:
    polon = jednostki_polon(uczelnia)
    jednostki = {
        j.pk: j
        for j in Jednostka.objects.filter(uczelnia=uczelnia)
        .select_related("parent")
        .order_by("tree_id", "lft")
    }
    d = _Dopasowanie.policz(polon.values(), jednostki.values())
    odpowiedniki = d.odpowiedniki

    wiersze, uzyte = [], set()
    for j in polon.values():
        wiersz = Wiersz(stan=Stan.TYLKO_POLON, polon=j, poziom=j.poziom)
        jednostka = odpowiedniki.get(j.uuid)
        if jednostka is None:
            wiersz.uwagi = d.uwagi_bez_pary(j)
        else:
            wiersz.stan = Stan.POWIAZANA if j.uuid in d.po_uuid else Stan.PROPOZYCJA
            wiersz.jednostka = jednostka
            uzyte.add(jednostka.pk)
            _roznice(j, jednostka, polon, odpowiedniki, wiersz)
        wiersze.append(wiersz)

    obca_id = getattr(uczelnia, "obca_jednostka_id", None)
    wiersze += [
        _wiersz_bpp(jednostka, obca_id)
        for jednostka in jednostki.values()
        if jednostka.pk not in uzyte
    ]
    wolne = [j for j in jednostki.values() if not j.polon_uuid]
    ostatnie = (
        PolonPobranie.objects.filter(uczelnia=uczelnia, rodzaj=RodzajDanych.JEDNOSTKA)
        .order_by("-rozpoczeto")
        .first()
    )
    return Porownanie(wiersze, polon, jednostki, wolne, ostatnie)


# --- Plan zmian (podgląd) i zapis -----------------------------------------


@dataclass
class Operacja:
    """Jedna zmiana w BPP: powiązanie (``jednostka`` istniejąca) albo
    dopisanie (``jednostka`` ``None``; rodzic istniejący albo dopisywany
    w tym samym planie — ``rodzic_uuid``)."""

    polon: JednostkaPolon
    jednostka: Jednostka | None = None
    rodzic: Jednostka | None = None
    rodzic_uuid: str | None = None
    skrot: str = ""

    @property
    def dopisanie(self):
        return self.jednostka is None

    def opis(self, polon):
        if not self.dopisanie:
            return (
                f"Powiązanie: jednostka BPP „{self.jednostka.nazwa}” ↔ jednostka "
                f"POL-on „{self.polon.nazwa}” ({self.polon.uuid})"
            )
        if self.rodzic is not None:
            pod = f"pod „{self.rodzic.nazwa}”"
        elif self.rodzic_uuid:
            pod = f"pod „{polon[self.rodzic_uuid].nazwa}” (dopisywaną wyżej)"
        else:
            pod = "na najwyższym poziomie"
        aktualna = "" if self.polon.aktywna else ", nieaktualna"
        return (
            f"Dopisanie: „{self.polon.nazwa}” (skrót „{self.skrot}”{aktualna}) {pod}, "
            f"UUID {self.polon.uuid}"
        )


def akcje_z_formularza(dane) -> dict:
    """``{uuid jednostki POL-on: akcja}`` z danych formularza (POST)."""
    return {
        klucz_uuid(klucz[len(PREFIKS_POLA) :]): wartosc
        for klucz, wartosc in dane.items()
        if klucz.startswith(PREFIKS_POLA) and wartosc
    }


def _skroty():
    from bpp.admin.jednostka_import import abbreviate_wydzial, unique_skrot

    zajete = set(Jednostka.objects.values_list("skrot", flat=True))
    return lambda nazwa: unique_skrot(abbreviate_wydzial(nazwa), zajete, 128)


def _blad_powiazania(porownanie, uuid, akcja, wybrane):
    """Błąd akcji „powiąż” albo ``None`` (wtedy dopisuje wybór do
    ``wybrane``: pk jednostki BPP → uuid POL-on)."""
    polon = porownanie.polon
    try:
        pk = int(akcja[len(AKCJA_POWIAZ) :])
    except ValueError:
        return f"Nieprawidłowa akcja dla „{polon[uuid].nazwa}”."
    jednostka = porownanie.jednostki.get(pk)
    if jednostka is None:
        return f"Jednostki BPP nr {pk} nie ma wśród jednostek uczelni."
    if jednostka.polon_uuid:
        return (
            f"Jednostka BPP „{jednostka.nazwa}” jest już powiązana "
            f"z UUID {jednostka.polon_uuid}."
        )
    if pk in wybrane:
        return (
            f"Jednostkę BPP „{jednostka.nazwa}” wybrano dla dwóch "
            f"jednostek POL-on: „{polon[wybrane[pk]].nazwa}” "
            f"i „{polon[uuid].nazwa}”."
        )
    wybrane[pk] = uuid
    return None


def _blad_akcji(porownanie, powiazane, uuid, akcja, wybrane):
    polon = porownanie.polon
    if uuid not in polon:
        return f"Jednostki POL-on {uuid} nie ma w pobranych danych."
    if uuid in powiazane:
        return (
            f"„{polon[uuid].nazwa}” jest już powiązana z jednostką BPP "
            f"„{powiazane[uuid].nazwa}”."
        )
    if akcja.startswith(AKCJA_POWIAZ):
        return _blad_powiazania(porownanie, uuid, akcja, wybrane)
    if akcja != AKCJA_DOPISZ:
        return f"Nieprawidłowa akcja dla „{polon[uuid].nazwa}”."
    return None


class _Dopisywanie:
    """Plan dopisania jednostek (w kolejności drzewa POL-on)."""

    def __init__(self, polon, odpowiedniki):
        self.polon = polon
        self.odpowiedniki = odpowiedniki
        self.dopisywane = set()
        self.nazwy_zajete = {
            normalizuj_nazwe(n)
            for n in Jednostka.objects.values_list("nazwa", flat=True)
        }
        self.nowy_skrot = _skroty()

    def operacja(self, j):
        """``(operacja, None)`` albo ``(None, błąd)``."""
        if not j.nazwa:
            return None, f"Jednostka POL-on {j.uuid} nie ma nazwy — nie dopiszę jej."
        if normalizuj_nazwe(j.nazwa) in self.nazwy_zajete:
            return None, (
                f"„{j.nazwa}”: jednostka o tej nazwie jest już w BPP (nazwy "
                "jednostek muszą być unikalne) — powiąż ją zamiast dopisywać."
            )
        operacja = Operacja(polon=j)
        rodzic = _rodzic_polon(self.polon, j)
        if rodzic is not None:
            if rodzic.uuid in self.odpowiedniki:
                operacja.rodzic = self.odpowiedniki[rodzic.uuid]
            elif rodzic.uuid in self.dopisywane:
                operacja.rodzic_uuid = rodzic.uuid
            else:
                return None, (
                    f"„{j.nazwa}”: jednostka nadrzędna „{rodzic.nazwa}” nie ma "
                    "odpowiednika w BPP — najpierw ją dopisz albo powiąż."
                )
        operacja.skrot = self.nowy_skrot(j.nazwa)
        self.nazwy_zajete.add(normalizuj_nazwe(j.nazwa))
        self.dopisywane.add(j.uuid)
        return operacja, None


def zaplanuj(porownanie: Porownanie, akcje: dict) -> tuple[list, list]:
    """Plan zmian z wybranych akcji: ``(operacje, bledy)``. Sprawdza stan
    bazy na nowo (formularz mógł być otwarty dawno), więc ten sam plan liczy
    się przy podglądzie i przy zapisie."""
    powiazane = {
        klucz_uuid(j.polon_uuid): j
        for j in porownanie.jednostki.values()
        if j.polon_uuid
    }
    wybrane = {}
    bledy = [
        blad
        for uuid, akcja in akcje.items()
        if (blad := _blad_akcji(porownanie, powiazane, uuid, akcja, wybrane))
    ]
    odpowiedniki = dict(powiazane)
    for pk, uuid in wybrane.items():
        odpowiedniki[uuid] = porownanie.jednostki[pk]

    # Kolejność drzewa POL-on: rodzic jest planowany przed dziećmi.
    dopisywanie = _Dopisywanie(porownanie.polon, odpowiedniki)
    operacje = []
    for uuid, j in porownanie.polon.items():
        akcja = akcje.get(uuid)
        if not akcja or uuid in powiazane:
            continue
        if akcja.startswith(AKCJA_POWIAZ):
            if uuid in odpowiedniki:
                operacje.append(Operacja(polon=j, jednostka=odpowiedniki[uuid]))
        elif akcja == AKCJA_DOPISZ:
            operacja, blad = dopisywanie.operacja(j)
            if blad:
                bledy.append(blad)
            else:
                operacje.append(operacja)
    return operacje, bledy


KOMENTARZ = "Porównanie struktury uczelni z POL-on"


class StrukturaZmieniona(Exception):
    """Stan jednostek zmienił się w trakcie zapisu — cały plan wycofany."""


def zastosuj(uczelnia, operacje, user) -> tuple[int, int]:
    """Zapisuje plan w jednej transakcji, z historią zmian każdej jednostki.
    Zwraca ``(powiązane, dopisane)``.

    :raises StrukturaZmieniona: jednostkę powiązano w międzyczasie (zapis
        wycofany w całości).
    """
    nowe = {}
    powiazane = dopisane = 0
    with transaction.atomic():
        for op in operacje:
            if not op.dopisanie:
                jednostka = Jednostka.objects.select_for_update(of=("self",)).get(
                    pk=op.jednostka.pk
                )
                if jednostka.polon_uuid:
                    # Ktoś powiązał ją w międzyczasie (po sprawdzeniu planu).
                    raise StrukturaZmieniona(
                        f"Jednostka BPP „{jednostka.nazwa}” jest już powiązana "
                        f"z UUID {jednostka.polon_uuid} — nic nie zapisano."
                    )
                komentarz = (
                    f"{KOMENTARZ}: powiązano z jednostką POL-on "
                    f"„{op.polon.nazwa}” ({op.polon.uuid})"
                )
                with zmiana_rekordu(user, jednostka, komentarz):
                    jednostka.polon_uuid = op.polon.uuid
                    jednostka.save(update_fields=["polon_uuid"])
                powiazane += 1
                continue
            rodzic = op.rodzic or nowe.get(op.rodzic_uuid)
            jednostka = Jednostka.objects.create(
                uczelnia=uczelnia,
                nazwa=op.polon.nazwa[:512],
                skrot=op.skrot,
                parent=rodzic,
                polon_uuid=op.polon.uuid,
                aktualna=op.polon.aktywna,
                # „aktualna” liczy się z historii jednostki nadrzędnej
                # (Jednostka_Rodzic) — zlikwidowanej w POL-on ustawiamy
                # ręczne nadpisanie, żeby została nieaktualna.
                aktualna_override=None if op.polon.aktywna else False,
            )
            nowe[op.polon.uuid] = jednostka
            zarejestruj_utworzenie(
                user,
                jednostka,
                f"{KOMENTARZ}: dopisano jednostkę POL-on „{op.polon.nazwa}” "
                f"({op.polon.uuid})",
            )
            dopisane += 1
    return powiazane, dopisane
