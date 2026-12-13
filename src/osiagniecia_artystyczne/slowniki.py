"""Słowniki osiągnięć artystycznych z POL-on.

Moduł „Osiągnięcia artystyczne” POL-on (``arts-api``) udostępnia słowniki
BEZ logowania (``/v1.0/dictionary/...``): rodzaje i typy osiągnięć
(``kindsAndTypes``), zasięgi (``publicationRanges``) i kraje (``countries``).
Nie używamy tu żadnego tokena POL-on.

Kopia słowników z dnia pobrania leży w ``dane/slowniki_polon.json`` —
wczytuje ją migracja danych, więc świeża instalacja ma słowniki bez dostępu
do sieci. Polecenie ``odswiez_slowniki_osiagniec_artystycznych`` pobiera
aktualne wartości z POL-on.

Zasady aktualizacji: pozycje dopasowujemy po kodzie POL-on; nową dopisujemy,
istniejącej poprawiamy nazwę, a pozycję, której w POL-on już nie ma,
oznaczamy jako nieaktualną (nie kasujemy — mogą jej używać rekordy).
Pozycji dopisanych przez redaktora (bez kodu) nie ruszamy.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import requests

ADRES_API = "https://polon2.opi.org.pl/arts-api/v1.0/dictionary/"
PLIK_KOPII = Path(__file__).parent / "dane" / "slowniki_polon.json"
#: Klucze słowników (= końcówki adresów API) — ten sam układ ma plik kopii.
KLUCZE = ("kindsAndTypes", "publicationRanges", "countries")
TIMEOUT = (10, 60)


class BladPobieraniaSlownikow(Exception):
    """POL-on nie oddał słowników (sieć, kod HTTP, nie-JSON)."""


def wczytaj_kopie(plik=PLIK_KOPII):
    with open(plik, encoding="utf-8") as f:
        return json.load(f)


def pobierz_z_polon(sesja=None):
    """Pobierz słowniki z publicznego API POL-on (bez logowania)."""
    sesja = sesja or requests
    wynik = {}
    for klucz in KLUCZE:
        adres = ADRES_API + klucz
        try:
            odpowiedz = sesja.get(adres, timeout=TIMEOUT)
            odpowiedz.raise_for_status()
            wynik[klucz] = odpowiedz.json()
        except (requests.RequestException, ValueError) as e:
            raise BladPobieraniaSlownikow(
                f"Nie udało się pobrać słownika {adres}: {e}"
            ) from e
    return wynik


@dataclass
class Licznik:
    dodane: int = 0
    zmienione: int = 0
    nieaktualne: int = 0
    przywrocone: int = 0

    def __str__(self):
        return (
            f"dodane: {self.dodane}, zmienione: {self.zmienione}, "
            f"oznaczone jako nieaktualne: {self.nieaktualne}, "
            f"przywrócone: {self.przywrocone}"
        )


@dataclass
class Wynik:
    liczniki: dict = field(default_factory=dict)

    def __str__(self):
        return "\n".join(f"{k}: {v}" for k, v in self.liczniki.items())


def _synchronizuj(model, wartosci, licznik):
    """``wartosci``: {kod: {pole: wartość}}. Zwraca {kod: obiekt}."""
    istniejace = {o.kod: o for o in model.objects.exclude(kod="")}
    wynik = {}
    for kod, pola in wartosci.items():
        obj = istniejace.get(kod)
        if obj is None:
            obj = model.objects.create(kod=kod, aktualny=True, **pola)
            licznik.dodane += 1
        else:
            zmiany = {k: v for k, v in pola.items() if getattr(obj, k) != v}
            if not obj.aktualny:
                zmiany["aktualny"] = True
                licznik.przywrocone += 1
            if zmiany:
                for k, v in zmiany.items():
                    setattr(obj, k, v)
                obj.save(update_fields=list(zmiany))
                if set(zmiany) - {"aktualny"}:
                    licznik.zmienione += 1
        wynik[kod] = obj
    for kod, obj in istniejace.items():
        if kod not in wartosci and obj.aktualny:
            obj.aktualny = False
            obj.save(update_fields=["aktualny"])
            licznik.nieaktualne += 1
    return wynik


def zastosuj(dane, modele):
    """Zapisz słowniki ``dane`` (układ jak w API) do bazy.

    ``modele`` — słownik z klasami modeli (``Rodzaj_Osiagniecia``,
    ``Typ_Osiagniecia``, ``Zasieg_Osiagniecia``, ``Kraj``); migracja danych
    podaje modele historyczne z ``apps.get_model``.
    """
    wynik = Wynik()

    rodzaje = {}
    for grupa in dane["kindsAndTypes"]["artKinds"]:
        kod_dyscypliny = grupa["discipline"]["code"]
        for rodzaj in grupa["kindValues"]:
            rodzaje[rodzaj["code"]] = {
                "nazwa": rodzaj["label"],
                "kod_dyscypliny_polon": kod_dyscypliny,
            }
    licznik = Licznik()
    rodzaje_wg_kodu = _synchronizuj(modele["Rodzaj_Osiagniecia"], rodzaje, licznik)
    wynik.liczniki["rodzaje osiągnięć"] = licznik

    typy = {}
    for typ in dane["kindsAndTypes"]["artTypes"]:
        rodzaj = rodzaje_wg_kodu.get(typ["kindCode"])
        if rodzaj is None:
            # Typ wskazuje rodzaj, którego nie ma w słowniku rodzajów —
            # niespójność po stronie POL-on; bez rodzaju typu nie zapiszemy.
            continue
        typy[typ["type"]["code"]] = {"nazwa": typ["type"]["label"], "rodzaj": rodzaj}
    licznik = Licznik()
    _synchronizuj(modele["Typ_Osiagniecia"], typy, licznik)
    wynik.liczniki["typy osiągnięć"] = licznik

    licznik = Licznik()
    _synchronizuj(
        modele["Zasieg_Osiagniecia"],
        {z["code"]: {"nazwa": z["label"]} for z in dane["publicationRanges"]},
        licznik,
    )
    wynik.liczniki["zasięgi"] = licznik

    licznik = Licznik()
    _synchronizuj(
        modele["Kraj"],
        # Kod „00” z pustą nazwą to w POL-on „brak kraju” — pomijamy.
        {
            k["code"]: {"nazwa": k["label"]}
            for k in dane["countries"]
            if k.get("label", "").strip()
        },
        licznik,
    )
    wynik.liczniki["kraje"] = licznik
    return wynik


def modele_biezace():
    from osiagniecia_artystyczne import models

    return {
        nazwa: getattr(models, nazwa)
        for nazwa in (
            "Rodzaj_Osiagniecia",
            "Typ_Osiagniecia",
            "Zasieg_Osiagniecia",
            "Kraj",
        )
    }
