"""Kopiowanie poziomów wydawców z jednego roku na inny (FD#718).

Jedna logika dla polecenia serwisowego ``klonuj_poziom_wydawcy`` i dla
przycisku „📋 Kopiuj na kolejny rok” w module redagowania:

- :func:`zaplanuj_kopiowanie` — podgląd: liczy, co zostałoby zrobione,
  niczego nie zapisuje,
- :func:`zastosuj_kopiowanie` — zapis planu w jednej transakcji
  (``bulk_create``).

Pole ``Wydawca.lista_poziomow`` (django-denorm) odświeżają triggery w bazie
danych — działają także przy ``bulk_create``, który nie wysyła sygnałów
Django.
"""

from dataclasses import dataclass, field

from django.db import transaction

from bpp.models.wydawca import Poziom_Wydawcy


@dataclass
class Rozbieznosc:
    """Wydawca ma już w roku docelowym poziom inny niż w roku źródłowym."""

    zrodlowy: Poziom_Wydawcy
    istniejacy: Poziom_Wydawcy

    @property
    def wydawca(self):
        return self.zrodlowy.wydawca


@dataclass
class PlanKopiowania:
    rok_zrodlowy: int
    rok_docelowy: int
    # Niezapisane obiekty ``Poziom_Wydawcy`` z rokiem docelowym.
    do_utworzenia: list = field(default_factory=list)
    # Ile wpisów w roku docelowym już jest i ma ten sam poziom.
    identyczne: int = 0
    rozbieznosci: list = field(default_factory=list)
    # Poziomy źródłowe przypięte do aliasów — aliasom nie wolno przypisywać
    # poziomu (``Poziom_Wydawcy.clean``), więc ich nie kopiujemy.
    pominiete_aliasy: int = 0
    # Wydawcy w koszu — poziomu na nowy rok nie potrzebują, a denorm
    # i tak nie odświeżyłby im ``lista_poziomow``.
    pominiete_kosz: int = 0

    @property
    def jest_cos_do_zrobienia(self):
        return bool(self.do_utworzenia)


def zaplanuj_kopiowanie(rok_zrodlowy, rok_docelowy):
    """Oblicza plan kopiowania poziomów z ``rok_zrodlowy`` na ``rok_docelowy``.

    Niczego nie zapisuje w bazie danych."""
    if rok_zrodlowy == rok_docelowy:
        raise ValueError("Rok docelowy musi być inny niż rok źródłowy.")

    plan = PlanKopiowania(rok_zrodlowy=rok_zrodlowy, rok_docelowy=rok_docelowy)

    istniejace = {
        pw.wydawca_id: pw for pw in Poziom_Wydawcy.objects.filter(rok=rok_docelowy)
    }

    zrodlowe = (
        Poziom_Wydawcy.objects.filter(rok=rok_zrodlowy)
        .select_related("wydawca")
        .order_by("wydawca__nazwa", "wydawca_id")
    )
    for pw in zrodlowe:
        if pw.wydawca.deleted_at is not None:
            plan.pominiete_kosz += 1
            continue
        if pw.wydawca.alias_dla_id is not None:
            plan.pominiete_aliasy += 1
            continue

        istniejacy = istniejace.get(pw.wydawca_id)
        if istniejacy is None:
            plan.do_utworzenia.append(
                Poziom_Wydawcy(rok=rok_docelowy, wydawca=pw.wydawca, poziom=pw.poziom)
            )
        elif istniejacy.poziom == pw.poziom:
            plan.identyczne += 1
        else:
            plan.rozbieznosci.append(Rozbieznosc(zrodlowy=pw, istniejacy=istniejacy))

    return plan


def zastosuj_kopiowanie(plan, nadpisz_rozbieznosci=False):
    """Zapisuje ``plan`` w jednej transakcji. Zwraca liczbę utworzonych wpisów.

    Istniejących wpisów w roku docelowym nie zmienia — chyba że
    ``nadpisz_rozbieznosci`` (wyłącznie polecenie serwisowe z ``--force``);
    wtedy rozbieżne poziomy przyjmują wartość z roku źródłowego.
    """
    with transaction.atomic():
        utworzone = Poziom_Wydawcy.objects.bulk_create(plan.do_utworzenia)
        if nadpisz_rozbieznosci:
            for r in plan.rozbieznosci:
                r.istniejacy.poziom = r.zrodlowy.poziom
                r.istniejacy.save(update_fields=["poziom"])
    return len(utworzone)
