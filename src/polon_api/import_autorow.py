"""Wzbogacenie autorów BPP danymi pracowników z POL-on (podgląd → zapis).

Dla każdego pobranego pracownika (rekord z listy + szczegóły):

1. dopasowanie autora BPP — po identyfikatorze POL-on (:attr:`Autor.polon_id`),
   potem po ORCID, potem :func:`import_common.core.matchuj_autora` (imię,
   nazwisko, tytuł); autora zatrudnionego w innej uczelni pomijamy (jak import
   POLON z pliku),
2. propozycje zmian — WYŁĄCZNIE uzupełnienie pustych pól:

   * :attr:`Autor.polon_id` ← ``employeeId``,
   * :attr:`Autor.orcid` ← ``additionalData.orcid`` (gdy żaden inny autor nie
     ma tego ORCID),
   * :attr:`Autor.tytul` ← ``additionalData.degreeOrTitle`` (słownik tytułów;
     zastąpienie innego tytułu tylko z opcją „Aktualizuj tytuły”),
   * bieżące zatrudnienie autora w jednostce uczelni (``Autor_Jednostka``):
     grupa pracownicza, wymiar etatu, stanowisko (z warunków zatrudnienia)
     i funkcja (z funkcji kierowniczych) — wyłącznie gdy w BPP puste
     i wartość jest w słowniku BPP.

POL-on nie podaje jednostek organizacyjnych, więc nowych powiązań autor–
jednostka nie tworzymy; różnice (inne wartości, brak zatrudnienia w BPP) są
tylko raportowane w uwagach.
"""

from decimal import Decimal
from fractions import Fraction

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from bpp.models import (
    Autor,
    Autor_Jednostka,
    Funkcja_Autora,
    Grupa_Pracownicza,
    Tytul,
    Wymiar_Etatu,
)
from bpp.wersjonowanie import zmiana_rekordu
from import_common.core import matchuj_autora
from import_common.core.stanowisko import (
    STATUS_STANOWISKO_TWARDY,
    sklasyfikuj_stanowisko,
)
from import_common.normalization import (
    normalize_funkcja_autora,
    normalize_tytul_naukowy,
    parsuj_wymiar_etatu,
)
from import_polon.core.import_polon import autor_z_innej_uczelni

from . import pracownik
from .models import PolonRekord, RodzajDanych, WierszImportuAutorowPolon


def _tytul(napis):
    if not napis:
        return None
    for warunek in (
        Q(nazwa__iexact=napis),
        Q(skrot__iexact=napis),
        Q(skrot__iexact=normalize_tytul_naukowy(napis)),
    ):
        znalezione = list(Tytul.objects.filter(warunek)[:2])
        if len(znalezione) == 1:
            return znalezione[0]
    return None


def _wymiar_etatu(wartosc: Decimal | None):
    if wartosc is None:
        return None
    for w in Wymiar_Etatu.objects.all():
        try:
            ulamek = parsuj_wymiar_etatu(w.nazwa)
        except ValueError:
            continue  # nazwa słownikowa spoza formatów „N/M etatu” itp.
        if ulamek is not None and Fraction(ulamek) == Fraction(wartosc):
            return w
    return None


def _grupa(warunki):
    for nazwa in (warunki.grupa_etykieta, warunki.grupa_stanowisk):
        if nazwa:
            grupa = Grupa_Pracownicza.objects.filter(nazwa__iexact=nazwa).first()
            if grupa is not None:
                return grupa
    return None


def _funkcja(napis):
    if not napis:
        return None
    norm = normalize_funkcja_autora(napis)
    return Funkcja_Autora.objects.filter(
        Q(nazwa__iexact=napis) | Q(nazwa__iexact=norm) | Q(skrot__iexact=norm)
    ).first()


def dopasuj_autora(rekord, imie, drugie, nazwisko, orcid, tytul_str):
    """``(autor, sposób)`` albo ``(None, None)``."""
    autor = Autor.objects.filter(polon_id=rekord.identyfikator).first()
    if autor is not None:
        return autor, "identyfikator POL-on"
    if orcid:
        autor = Autor.objects.filter(orcid__iexact=orcid).first()
        if autor is not None:
            return autor, "ORCID"
    autor = matchuj_autora(
        imiona=f"{imie} {drugie}".strip(),
        nazwisko=nazwisko,
        tytul_str=tytul_str,
    )
    if autor is not None:
        return autor, "imię i nazwisko"
    return None, None


def _biezace_zatrudnienia(autor, uczelnia, dzien):
    return list(
        Autor_Jednostka.objects.filter(
            autor=autor,
            jednostka__uczelnia=uczelnia,
            jednostka__skupia_pracownikow=True,
        )
        .filter(Q(rozpoczal_prace__isnull=True) | Q(rozpoczal_prace__lte=dzien))
        .filter(Q(zakonczyl_prace__isnull=True) | Q(zakonczyl_prace__gte=dzien))
        .select_related(
            "jednostka", "grupa_pracownicza", "wymiar_etatu", "stanowisko", "funkcja"
        )
    )


def _uzupelnij(obj, pole, nowa, opis, zmiany, uwagi):
    """Ustawia ``obj.pole = nowa``, gdy w BPP puste; różnicę raportuje."""
    obecna = getattr(obj, pole)
    if nowa is None:
        return False
    if obecna is None or obecna == "":
        setattr(obj, pole, nowa)
        zmiany.append(f"{opis}: ustawiam „{nowa}”")
        return True
    if obecna != nowa:
        uwagi.append(f"{opis}: w BPP „{obecna}”, w POL-on „{nowa}” — bez zmian")
    return False


def _wybierz_zatrudnienie(autor, imp, w_polon, dzien, uwagi):
    """Bieżące ``Autor_Jednostka`` do uzupełnienia albo ``None`` (z uwagą)."""
    biezace = _biezace_zatrudnienia(autor, imp.uczelnia, dzien)
    if w_polon is None:
        if biezace:
            uwagi.append(
                "W POL-on brak bieżącego zatrudnienia w instytucji, a w BPP "
                "autor jest zatrudniony — sprawdź ręcznie."
            )
        return None
    if not biezace:
        uwagi.append(
            f"W POL-on zatrudniony od {w_polon[0] or '?'}, w BPP brak bieżącego "
            "zatrudnienia w jednostce uczelni — POL-on nie podaje jednostki, "
            "dodaj powiązanie ręcznie."
        )
        return None
    if len(biezace) > 1:
        biezace = [aj for aj in biezace if aj.podstawowe_miejsce_pracy]
        if len(biezace) != 1:
            uwagi.append(
                "Kilka bieżących zatrudnień w BPP bez jednego podstawowego "
                "miejsca pracy — danych o zatrudnieniu nie uzupełniam."
            )
            return None
    return biezace[0]


def _uzupelnij_warunki(aj, warunki, opis, zmiany, uwagi):
    grupa = _grupa(warunki)
    if grupa is None and warunki.grupa_etykieta:
        uwagi.append(
            f"Grupa pracownicza „{warunki.grupa_etykieta}” — brak w słowniku BPP."
        )
    _uzupelnij(aj, "grupa_pracownicza", grupa, f"{opis} — grupa", zmiany, uwagi)

    etat = _wymiar_etatu(warunki.wymiar_etatu)
    if etat is None and warunki.wymiar_etatu is not None:
        uwagi.append(f"Wymiar etatu {warunki.wymiar_etatu} — brak w słowniku BPP.")
    _uzupelnij(aj, "wymiar_etatu", etat, f"{opis} — wymiar etatu", zmiany, uwagi)

    if warunki.stanowisko:
        stanowisko, status, _ = sklasyfikuj_stanowisko(warunki.stanowisko)
        if status != STATUS_STANOWISKO_TWARDY:
            stanowisko = None
            uwagi.append(f"Stanowisko „{warunki.stanowisko}” — brak w słowniku BPP.")
        _uzupelnij(aj, "stanowisko", stanowisko, f"{opis} — stanowisko", zmiany, uwagi)


def _uzupelnij_funkcje(aj, funkcje, opis, zmiany, uwagi):
    if not funkcje:
        return
    nazwa = funkcje[0]["function"]
    funkcja = _funkcja(nazwa)
    if funkcja is None:
        uwagi.append(f"Funkcja „{nazwa}” — brak w słowniku funkcji BPP.")
    _uzupelnij(aj, "funkcja", funkcja, f"{opis} — funkcja", zmiany, uwagi)
    if len(funkcje) > 1:
        uwagi.append(
            "Inne funkcje w POL-on: " + ", ".join(f["function"] for f in funkcje[1:])
        )


def _zatrudnienie(autor, imp, rekord, dzien, zmiany, uwagi):
    """Uzupełnienia na bieżącym ``Autor_Jednostka``; zwraca obiekt do
    zapisania albo ``None``."""
    szczegoly = rekord.szczegoly or {}
    inst = rekord.instytucja_uuid
    w_polon = pracownik.zatrudnienie_na_dzien(szczegoly, dzien)
    aj = _wybierz_zatrudnienie(autor, imp, w_polon, dzien, uwagi)
    if aj is None:
        return None
    przed = len(zmiany)
    opis = f"Zatrudnienie w „{aj.jednostka}”"
    warunki = pracownik.warunki_na_dzien(szczegoly, dzien, inst)
    _uzupelnij_warunki(aj, warunki, opis, zmiany, uwagi)
    funkcje = pracownik.funkcje_na_dzien(szczegoly, dzien, inst)
    _uzupelnij_funkcje(aj, funkcje, opis, zmiany, uwagi)
    return aj if len(zmiany) > przed else None


def _powod_pominiecia(autor, imp, rekord):
    if autor_z_innej_uczelni(autor, imp.uczelnia):
        return (
            f"Dopasowany autor ({autor}) jest zatrudniony w innej uczelni — pominięto."
        )
    if autor.polon_id and autor.polon_id != rekord.identyfikator:
        return (
            f"Autor ({autor}) ma już inny identyfikator POL-on "
            f"({autor.polon_id}) — pominięto; sprawdź ręcznie."
        )
    return None


def _uzupelnij_orcid(autor, orcid, pola, zmiany, uwagi):
    if not orcid:
        return
    if autor.orcid:
        if autor.orcid.upper() != orcid:
            uwagi.append(f"ORCID: w BPP {autor.orcid}, w POL-on {orcid} — bez zmian.")
        return
    inny = Autor.objects.filter(orcid__iexact=orcid).exclude(pk=autor.pk).first()
    if inny is not None:
        uwagi.append(f"ORCID {orcid} ma już inny autor ({inny}) — bez zmian.")
        return
    autor.orcid = orcid
    pola.append("orcid")
    zmiany.append(f"ORCID: ustawiam „{orcid}”")


def _uzupelnij_tytul(autor, tytul_str, aktualizuj, pola, zmiany, uwagi):
    if not tytul_str:
        return
    tytul = _tytul(tytul_str)
    if tytul is None:
        uwagi.append(f"Tytuł „{tytul_str}” — brak w słowniku tytułów BPP.")
        return
    if autor.tytul_id == tytul.pk:
        return
    if autor.tytul_id is not None and not aktualizuj:
        uwagi.append(
            f"Tytuł: w BPP „{autor.tytul}”, w POL-on „{tytul}” — bez "
            "zmian (zaznacz „Aktualizuj tytuły”, żeby zmienić)."
        )
        return
    if autor.tytul_id is None:
        zmiany.append(f"Tytuł: ustawiam „{tytul}”")
    else:
        zmiany.append(f"Tytuł: zmieniam „{autor.tytul}” na „{tytul}”")
    autor.tytul = tytul
    pola.append("tytul")


def przetworz_rekord(imp, rekord: PolonRekord, dzien):
    """Jeden pracownik → :class:`WierszImportuAutorowPolon` (zapisany)."""
    szczegoly = rekord.szczegoly or {}
    imie, drugie, nazwisko = pracownik.imiona_nazwisko(rekord.dane or {}, szczegoly)
    orcid = pracownik.orcid(szczegoly)
    tytul_str = pracownik.stopien_lub_tytul(szczegoly)
    osoba = " ".join(x for x in (tytul_str, imie, drugie, nazwisko) if x)
    wiersz = WierszImportuAutorowPolon(
        parent=imp, rekord=rekord, polon_id=rekord.identyfikator, osoba=osoba[:512]
    )
    Status = WierszImportuAutorowPolon.Status

    autor, sposob = dopasuj_autora(rekord, imie, drugie, nazwisko, orcid, tytul_str)
    wiersz.autor = autor
    if autor is None:
        wiersz.status = Status.NIEDOPASOWANY
        wiersz.uwagi = ["Nie dopasowano autora w BPP — nowego nie tworzę."]
        wiersz.save()
        return wiersz
    powod = _powod_pominiecia(autor, imp, rekord)
    if powod:
        wiersz.status, wiersz.uwagi = Status.POMINIETY, [powod]
        wiersz.save()
        return wiersz

    zmiany, uwagi, pola = [], [f"Dopasowano po: {sposob}."], []
    if not autor.polon_id:
        autor.polon_id = rekord.identyfikator
        pola.append("polon_id")
        zmiany.append(f"Identyfikator POL-on: ustawiam „{rekord.identyfikator}”")
    _uzupelnij_orcid(autor, orcid, pola, zmiany, uwagi)
    _uzupelnij_tytul(autor, tytul_str, imp.aktualizuj_tytuly, pola, zmiany, uwagi)
    aj = _zatrudnienie(autor, imp, rekord, dzien, zmiany, uwagi)
    if szczegoly.get("_bledy"):
        uwagi.append(
            "Część szczegółów nie została pobrana: "
            + "; ".join(f"{k}: {v}" for k, v in szczegoly["_bledy"].items())
        )

    wiersz.status = Status.ZMIANY if zmiany else Status.BEZ_ZMIAN
    wiersz.zmiany, wiersz.uwagi = zmiany, uwagi
    if zmiany and imp.zapisz_zmiany_do_bazy:
        komentarz = f"Import autorów z POL-on: {'; '.join(zmiany)}"
        with transaction.atomic(), zmiana_rekordu(None, autor, komentarz):
            if pola:
                autor.save(update_fields=pola)
            if aj is not None:
                aj.save()
    wiersz.save()
    return wiersz


def analizuj_import_autorow(imp, p):
    dzien = timezone.localdate()
    rekordy = PolonRekord.objects.filter(
        uczelnia=imp.uczelnia,
        rodzaj=RodzajDanych.PRACOWNIK,
        szczegoly_pobrano__isnull=False,
    ).order_by("identyfikator")
    polaczenie = getattr(imp.uczelnia, "polon_polaczenie", None)
    if polaczenie is not None and polaczenie.instytucja_uuid:
        rekordy = rekordy.filter(instytucja_uuid=polaczenie.instytucja_uuid)

    statystyki = dict.fromkeys(WierszImportuAutorowPolon.Status.values, 0)
    lista = list(rekordy)
    for rekord in p.track(lista, total=len(lista), label="Autorzy z POL-on"):
        wiersz = przetworz_rekord(imp, rekord, dzien)
        statystyki[wiersz.status] += 1
    statystyki["razem"] = len(lista)
    return statystyki
