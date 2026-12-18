"""Karta „Linki zewnętrzne” na stronie pracy: rodzaje linków i ich kolejność.

FD#707: kolejność linków (i ich widoczność) ustawia administrator uczelni
w adminie (Uczelnia → Wygląd strony → Strona rekordu). Konfiguracja jest
trzymana w ``Uczelnia.kolejnosc_linkow_zewnetrznych`` (JSON, lista pozycji
``{"klucz": str, "widoczny": bool}``). Puste = kolejność domyślna.

Dodanie nowego rodzaju linku to zmiana kodu, bez migracji danych —
``uzupelnij_brakujace`` dokleja rodzaje nieobecne w zapisanej konfiguracji
na końcu (jako widoczne), więc nowy link nie zniknie u nikogo po cichu.

Moduł jest czysty (nie importuje modeli) — można go używać w formularzach,
adminie i migracjach.
"""

from dataclasses import dataclass

from django.utils.translation import gettext_noop

KLUCZ_REPOZYTORIUM = "repozytorium"
KLUCZ_DOI = "doi"
KLUCZ_WWW = "www"
KLUCZ_DANE_BADAWCZE = "dane_badawcze"
KLUCZ_PUBMED = "pubmed"
KLUCZ_PMC = "pmc"
KLUCZ_PROFIL_INSTYTUCJI = "profil_instytucji"
KLUCZ_PBN = "pbn"


@dataclass(frozen=True)
class RodzajLinku:
    klucz: str
    nazwa: str


#: Wszystkie rodzaje linków w KOLEJNOŚCI DOMYŚLNEJ (nowe instalacje i nowe
#: uczelnie): repozytorium uczelni, DOI, strona WWW, inne bazy, PBN na końcu.
KATALOG = (
    RodzajLinku(KLUCZ_REPOZYTORIUM, "Repozytorium uczelni (DSpace)"),
    RodzajLinku(KLUCZ_DOI, "DOI"),
    RodzajLinku(KLUCZ_WWW, "Strona WWW"),
    RodzajLinku(KLUCZ_DANE_BADAWCZE, "Surowe dane badawcze"),
    RodzajLinku(KLUCZ_PUBMED, "PubMed"),
    RodzajLinku(KLUCZ_PMC, "PMC (PubMed Central)"),
    RodzajLinku(
        KLUCZ_PROFIL_INSTYTUCJI,
        "Profil instytucji w PBN (tylko dla zalogowanych)",
    ),
    RodzajLinku(KLUCZ_PBN, "PBN"),
)

KATALOG_WG_KLUCZA = {r.klucz: r for r in KATALOG}

DOMYSLNA_KOLEJNOSC = tuple(r.klucz for r in KATALOG)

#: Kolejność sprzed FD#707 — migracja zapisuje ją istniejącym uczelniom,
#: żeby aktualizacja nie przestawiła im linków bez pytania. Nowy rodzaj
#: (surowe dane badawcze) trafia u nich na koniec (``uzupelnij_brakujace``).
KOLEJNOSC_SPRZED_FD707 = (
    KLUCZ_PBN,
    KLUCZ_PROFIL_INSTYTUCJI,
    KLUCZ_DOI,
    KLUCZ_PUBMED,
    KLUCZ_PMC,
    KLUCZ_WWW,
    KLUCZ_REPOZYTORIUM,
)

#: Domyślna etykieta linku do repozytorium (gdy uczelnia nie ustawi własnej).
#: Po polsku; na stronie tłumaczona (``etykieta_linku_repozytorium``, FD 669).
DOMYSLNA_ETYKIETA_REPOZYTORIUM = gettext_noop("Repozytorium DSpace")


def waliduj_kolejnosc(wartosc):
    """Sanityzuj zapisaną konfigurację do listy ``{"klucz", "widoczny"}``.

    Odrzuca nieznane i zduplikowane klucze oraz pozycje o złym kształcie.
    Nie dokleja brakujących — to robi ``uzupelnij_brakujace``."""
    if not isinstance(wartosc, list):
        return []
    wynik = []
    widziane = set()
    for pozycja in wartosc:
        if not isinstance(pozycja, dict):
            continue
        klucz = pozycja.get("klucz")
        if klucz not in KATALOG_WG_KLUCZA or klucz in widziane:
            continue
        widziane.add(klucz)
        wynik.append({"klucz": klucz, "widoczny": bool(pozycja.get("widoczny", True))})
    return wynik


def uzupelnij_brakujace(pozycje):
    """Doklej na końcu (jako widoczne) rodzaje nieobecne w ``pozycje``.

    Puste ``pozycje`` = kolejność domyślna."""
    obecne = {p["klucz"] for p in pozycje}
    return list(pozycje) + [
        {"klucz": klucz, "widoczny": True}
        for klucz in DOMYSLNA_KOLEJNOSC
        if klucz not in obecne
    ]


def kolejnosc_widocznych(wartosc):
    """Klucze widocznych rodzajów linków w kolejności wyświetlania."""
    return [
        p["klucz"]
        for p in uzupelnij_brakujace(waliduj_kolejnosc(wartosc))
        if p["widoczny"]
    ]


def pozycje_dla_kolejnosci(klucze):
    """Konfiguracja (wszystkie widoczne) dla podanej kolejności kluczy."""
    return [{"klucz": k, "widoczny": True} for k in klucze]
