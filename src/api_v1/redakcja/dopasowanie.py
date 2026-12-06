"""Dopasowanie bez zapisu (``POST redakcja/dopasuj/``): autorzy, źródło,
duplikaty pracy. Asystent woła to przed utworzeniem rekordu, żeby zapytać
użytkownika o niejednoznaczności zamiast zgadywać."""

from bpp.models import Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from import_common.core.autor import matchuj_autora, znajdz_kandydatow_autora
from import_common.core.publikacja import matchuj_publikacje
from import_common.core.zrodlo import kandydaci_zrodla

from .autorzy import MAKS_KANDYDATOW, _opis_kandydata
from .typy import typ_modelu

MAKS_AUTOROW = 200


def _autorzy(lista):
    wynik = []
    for dane in lista[:MAKS_AUTOROW]:
        if not isinstance(dane, dict):
            continue
        nazwisko = (dane.get("nazwisko") or "").strip()
        imiona = (dane.get("imiona") or "").strip()
        orcid = (dane.get("orcid") or "").strip() or None
        dopasowany = matchuj_autora(imiona, nazwisko, orcid=orcid) if nazwisko else None
        kandydaci = (
            znajdz_kandydatow_autora(imiona, nazwisko, max_wyniki=MAKS_KANDYDATOW)
            if nazwisko
            else []
        )
        wynik.append(
            {
                "nazwisko": nazwisko,
                "imiona": imiona,
                "dopasowany": (
                    {"id": dopasowany.pk, "nazwa": str(dopasowany)}
                    if dopasowany
                    else None
                ),
                "kandydaci": [_opis_kandydata(k) for k in kandydaci],
            }
        )
    return wynik


def _zrodlo(dane):
    tytul = (dane.get("tytul") or "").strip() or None
    kandydaci, sposob = kandydaci_zrodla(
        tytul, issn=dane.get("issn") or None, e_issn=dane.get("e_issn") or None
    )
    return {
        "sposob": sposob or None,
        "kandydaci": [
            {
                "id": z.pk,
                "nazwa": z.nazwa,
                "issn": z.issn or None,
                "e_issn": z.e_issn or None,
            }
            for z in kandydaci
        ],
    }


def _praca(dane):
    tytul = (dane.get("tytul") or "").strip()
    rok = dane.get("rok")
    if not tytul or not rok:
        return []
    wynik = []
    for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte):
        znaleziony = matchuj_publikacje(
            model,
            tytul,
            rok,
            doi=(dane.get("doi") or None),
            isbn=(dane.get("isbn") or None),
        )
        if znaleziony is not None:
            wynik.append(
                {
                    "typ": typ_modelu(model),
                    "id": znaleziony.pk,
                    "opis": str(znaleziony),
                }
            )
    return wynik


def dopasuj(tresc):
    wynik = {}
    if isinstance(tresc.get("autorzy"), list):
        wynik["autorzy"] = _autorzy(tresc["autorzy"])
    if isinstance(tresc.get("zrodlo"), dict):
        wynik["zrodlo"] = _zrodlo(tresc["zrodlo"])
    if isinstance(tresc.get("praca"), dict):
        wynik["mozliwe_duplikaty"] = _praca(tresc["praca"])
    return wynik
