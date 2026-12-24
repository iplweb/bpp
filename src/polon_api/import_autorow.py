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
    StanowiskoDydaktyczne,
    Tytul,
    Wymiar_Etatu,
)
from bpp.wersjonowanie import zmiana_rekordu
from import_common.core import matchuj_autora
from import_common.core.stanowisko import (
    STATUS_STANOWISKO_TWARDY,
    STATUS_STANOWISKO_ZGADYWANIE,
    sklasyfikuj_stanowisko,
    zaproponuj_skrot_stanowiska,
)
from import_common.normalization import (
    kanonizuj_wymiar_etatu,
    normalize_funkcja_autora,
    normalize_grupa_pracownicza,
    normalize_tytul_naukowy,
    parsuj_wymiar_etatu,
)
from import_polon.cofanie import migawka, zarejestruj
from import_polon.core.import_polon import autor_z_innej_uczelni

from . import pracownik
from .models import PolonRekord, RodzajDanych, WierszImportuAutorowPolon
from .teksty import tekst_z_polon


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


# Pozycje słowników, których w BPP brak, dopisujemy tak jak import
# pracowników z pliku (import_pracownikow/pipeline/integrate.py) — w tej samej
# znormalizowanej postaci. W podglądzie powstaje tylko niezapisany obiekt.
NOWA_POZYCJA = " (nowa pozycja słownika)"

# Stanowisko bez treści — nie dopisujemy go do słownika.
STANOWISKA_POMIJANE = {"inne", "inny", "inna"}


def _do_dlugosci_pola(model, pole, wartosc):
    """Tekst z POL-on (bez znaków sterujących) przycięty do długości pola."""
    limit = model._meta.get_field(pole).max_length or 512
    return tekst_z_polon(wartosc, limit=limit)


def _pozycja_slownika(model, zapisz, nazwa, **pola):
    """``(obiekt, nowa)``: istniejący wpis o tej nazwie albo nowy — zapisany
    tylko przy zapisie do bazy."""
    nazwa = _do_dlugosci_pola(model, "nazwa", nazwa)
    pola = {k: _do_dlugosci_pola(model, k, v) for k, v in pola.items()}
    istniejacy = model.objects.filter(nazwa__iexact=nazwa).first()
    if istniejacy is not None:
        return istniejacy, False
    if zapisz:
        return model.objects.create(nazwa=nazwa, **pola), True
    return model(nazwa=nazwa, **pola), True


def _wymiar_etatu(wartosc: Decimal | None, zapisz=False):
    """``(Wymiar_Etatu, nowa)`` albo ``(None, False)``."""
    if wartosc is None:
        return None, False
    for w in Wymiar_Etatu.objects.all():
        try:
            ulamek = parsuj_wymiar_etatu(w.nazwa)
        except ValueError:
            continue  # nazwa słownikowa spoza formatów „N/M etatu” itp.
        if ulamek is not None and Fraction(ulamek) == Fraction(wartosc):
            return w, False
    nazwa = kanonizuj_wymiar_etatu(Fraction(wartosc).limit_denominator(100))
    return _pozycja_slownika(Wymiar_Etatu, zapisz, nazwa)


def _klucze_grupy(napis):
    """Nazwy, pod którymi grupa z POL-on może być w słowniku BPP:
    „Pracownik badawczo-dydaktyczny” → pełna nazwa, „badawczo-dydaktyczny”,
    „badawczo-dydaktyczna” i skrót „bd” (pierwsze litery członów)."""
    pelna = normalize_grupa_pracownicza(napis).lower()
    rdzen = pelna
    for przedrostek in ("pracownicy ", "pracownik "):
        if rdzen.startswith(przedrostek):
            rdzen = rdzen[len(przedrostek) :]
    klucze = {pelna, rdzen}
    if rdzen.endswith("y"):
        klucze.add(rdzen[:-1] + "a")
    if rdzen and " " not in rdzen:
        klucze.add("".join(czlon[0] for czlon in rdzen.split("-") if czlon))
    return klucze


def _grupa(warunki, zapisz=False):
    """``(Grupa_Pracownicza, nowa)`` albo ``(None, False)``."""
    napisy = [n for n in (warunki.grupa_etykieta, warunki.grupa_stanowisk) if n]
    if not napisy:
        return None, False
    slownik = {g.nazwa.strip().lower(): g for g in Grupa_Pracownicza.objects.all()}
    for napis in napisy:
        for klucz in _klucze_grupy(napis):
            if klucz in slownik:
                return slownik[klucz], False
    nazwa = normalize_grupa_pracownicza(napisy[0])
    return _pozycja_slownika(Grupa_Pracownicza, zapisz, nazwa)


def _funkcja(napis, zapisz=False):
    """``(Funkcja_Autora, nowa)`` albo ``(None, False)``."""
    if not napis or not napis.strip():
        return None, False
    norm = normalize_funkcja_autora(napis)
    funkcja = Funkcja_Autora.objects.filter(
        Q(nazwa__iexact=napis.strip()) | Q(nazwa__iexact=norm) | Q(skrot__iexact=norm)
    ).first()
    if funkcja is not None:
        return funkcja, False
    return _pozycja_slownika(Funkcja_Autora, zapisz, norm, skrot=norm)


def _stanowisko(napis, zapisz, uwagi):
    """``(StanowiskoDydaktyczne, nowa)`` albo ``(None, False)``."""
    stanowisko, status, _ = sklasyfikuj_stanowisko(napis)
    if status == STATUS_STANOWISKO_TWARDY:
        return stanowisko, False
    if napis.strip().lower() in STANOWISKA_POMIJANE:
        uwagi.append(f"Stanowisko „{napis}” w POL-on — pomijam.")
        return None, False
    if status == STATUS_STANOWISKO_ZGADYWANIE:
        uwagi.append(
            f"Stanowisko „{napis}” — w słowniku BPP jest tylko podobne "
            f"„{stanowisko}”; nie przypisuję (sprawdź słownik stanowisk)."
        )
        return None, False
    nazwa = _do_dlugosci_pola(StanowiskoDydaktyczne, "nazwa", napis)
    istniejace = StanowiskoDydaktyczne.objects.filter(nazwa__iexact=nazwa).first()
    if istniejace is not None:
        return istniejace, False
    skrot = zaproponuj_skrot_stanowiska(nazwa)
    if zapisz:
        from import_pracownikow.pipeline.integrate import unikalny_skrot_stanowiska

        return StanowiskoDydaktyczne.objects.create(
            nazwa=nazwa, skrot=unikalny_skrot_stanowiska(skrot)
        ), True
    return StanowiskoDydaktyczne(nazwa=nazwa, skrot=skrot), True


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


def _uzupelnij(obj, pole, nowa, opis, zmiany, uwagi, nowa_pozycja=False):
    """Ustawia ``obj.pole = nowa``, gdy w BPP puste; różnicę raportuje."""
    obecna = getattr(obj, pole)
    if nowa is None:
        return False
    if obecna is None or obecna == "":
        setattr(obj, pole, nowa)
        dopisek = NOWA_POZYCJA if nowa_pozycja else ""
        zmiany.append(f"{opis}: ustawiam „{nowa}”{dopisek}")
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


def _uzupelnij_warunki(aj, warunki, opis, zmiany, uwagi, zapisz=False):
    grupa, nowa = _grupa(warunki, zapisz)
    _uzupelnij(aj, "grupa_pracownicza", grupa, f"{opis} — grupa", zmiany, uwagi, nowa)

    etat, nowa = _wymiar_etatu(warunki.wymiar_etatu, zapisz)
    _uzupelnij(aj, "wymiar_etatu", etat, f"{opis} — wymiar etatu", zmiany, uwagi, nowa)

    if warunki.stanowisko:
        stanowisko, nowa = _stanowisko(warunki.stanowisko, zapisz, uwagi)
        _uzupelnij(
            aj, "stanowisko", stanowisko, f"{opis} — stanowisko", zmiany, uwagi, nowa
        )


def _uzupelnij_funkcje(aj, funkcje, opis, zmiany, uwagi, zapisz=False):
    if not funkcje:
        return
    nazwa = funkcje[0]["function"]
    funkcja, nowa = _funkcja(nazwa, zapisz)
    _uzupelnij(aj, "funkcja", funkcja, f"{opis} — funkcja", zmiany, uwagi, nowa)
    if len(funkcje) > 1:
        uwagi.append(
            "Inne funkcje w POL-on: " + ", ".join(f["function"] for f in funkcje[1:])
        )


#: Pola, które import zmienia — tylko je zapamiętujemy do cofnięcia.
POLA_AUTORA = ("polon_id", "orcid", "tytul_id")
POLA_ZATRUDNIENIA = (
    "grupa_pracownicza_id",
    "wymiar_etatu_id",
    "stanowisko_id",
    "funkcja_id",
)


def _zatrudnienie(autor, imp, rekord, dzien, zmiany, uwagi):
    """Uzupełnienia na bieżącym ``Autor_Jednostka``; zwraca ``(obiekt do
    zapisania, jego stan sprzed zmian)`` albo ``(None, None)``."""
    szczegoly = rekord.szczegoly or {}
    inst = rekord.instytucja_uuid
    w_polon = pracownik.zatrudnienie_na_dzien(szczegoly, dzien)
    aj = _wybierz_zatrudnienie(autor, imp, w_polon, dzien, uwagi)
    if aj is None:
        return None, None
    stan_przed = migawka(aj, POLA_ZATRUDNIENIA)
    przed = len(zmiany)
    opis = f"Zatrudnienie w „{aj.jednostka}”"
    warunki = pracownik.warunki_na_dzien(szczegoly, dzien, inst)
    zapisz = imp.zapisz_zmiany_do_bazy
    _uzupelnij_warunki(aj, warunki, opis, zmiany, uwagi, zapisz)
    funkcje = pracownik.funkcje_na_dzien(szczegoly, dzien, inst)
    _uzupelnij_funkcje(aj, funkcje, opis, zmiany, uwagi, zapisz)
    if len(zmiany) > przed:
        return aj, stan_przed
    return None, None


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


def _tylko_uproszczone(rekord, dzien):
    """Same uproszczone warunki i żadnego oświadczenia o dyscyplinach."""
    szczegoly, inst = rekord.szczegoly or {}, rekord.instytucja_uuid
    if not pracownik.warunki_na_dzien(szczegoly, dzien, inst).uproszczone:
        return False
    if {"oswiadczenia_dyscypliny", "oswiadczenia_n"} & set(
        szczegoly.get("_bledy") or ()
    ):
        return False  # bez kompletu danych nie wiadomo, czy ma oświadczenie
    dyscypliny = pracownik.dyscypliny_na_dzien(szczegoly, dzien, inst)
    return not (dyscypliny.dyscyplina1 or dyscypliny.n)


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

    if imp.pomin_uproszczone and _tylko_uproszczone(rekord, dzien):
        wiersz.status = Status.POMINIETY
        wiersz.uwagi = [
            "Uproszczone warunki zatrudnienia w POL-on (np. inna osoba "
            "prowadząca zajęcia) — pominięto."
        ]
        wiersz.save()
        return wiersz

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
    autor_przed = migawka(autor, POLA_AUTORA)
    if not autor.polon_id:
        autor.polon_id = rekord.identyfikator
        pola.append("polon_id")
        zmiany.append(f"Identyfikator POL-on: ustawiam „{rekord.identyfikator}”")
    _uzupelnij_orcid(autor, orcid, pola, zmiany, uwagi)
    _uzupelnij_tytul(autor, tytul_str, imp.aktualizuj_tytuly, pola, zmiany, uwagi)
    aj, aj_przed = _zatrudnienie(autor, imp, rekord, dzien, zmiany, uwagi)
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
                atrybuty = [Autor._meta.get_field(k).attname for k in pola]
                zarejestruj(
                    imp,
                    autor,
                    {k: autor_przed[k] for k in atrybuty},
                    migawka(autor, atrybuty),
                    opis="dane autora",
                    autor=autor,
                )
            if aj is not None:
                aj.save()
                zarejestruj(
                    imp,
                    aj,
                    aj_przed,
                    migawka(aj, POLA_ZATRUDNIENIA),
                    opis=f"zatrudnienie w „{aj.jednostka}”",
                    autor=autor,
                )
    wiersz.save()
    return wiersz


def analizuj_import_autorow(imp, p):
    dzien = timezone.localdate()
    rekordy = PolonRekord.objects.filter(
        uczelnia=imp.uczelnia,
        rodzaj=RodzajDanych.PRACOWNIK,
        szczegoly_pobrano__isnull=False,
    ).order_by("identyfikator")
    powiazanie = getattr(imp.uczelnia, "polon_instytucja", None)
    if powiazanie is not None:
        rekordy = rekordy.filter(instytucja_uuid=powiazanie.instytucja_uuid)

    statystyki = dict.fromkeys(WierszImportuAutorowPolon.Status.values, 0)
    lista = list(rekordy)
    for rekord in p.track(lista, total=len(lista), label="Autorzy z POL-on"):
        wiersz = przetworz_rekord(imp, rekord, dzien)
        statystyki[wiersz.status] += 1
    statystyki["razem"] = len(lista)
    return statystyki
