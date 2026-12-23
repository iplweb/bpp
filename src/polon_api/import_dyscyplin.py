"""Import dyscyplin autorów z API POL-on — źródło danych dla importu
:class:`import_polon.models.ImportPlikuPolon`.

Z pobranych rekordów pracowników (:class:`PolonRekord` ze szczegółami)
budujemy wiersze o TYCH SAMYCH kolumnach, co raport XLSX z POL-on, i podajemy
je do tego samego rdzenia importu
(:func:`import_polon.core.import_polon.analyze_rows_import_polon`). Dzięki temu
logika (dopasowanie autora, rodzaj autora N/B/Z, wymiar etatu, udziały,
podgląd i zapis do bazy, historia zmian) jest jedna — zmienia się tylko
źródło danych.

Stan „na dzień”: 31 grudnia roku importu, a dla roku bieżącego — dzień
uruchomienia importu (tak jak raport XLSX, który jest migawką na dzień
wygenerowania).
"""

from datetime import date

from django.utils import timezone

from . import pracownik
from .models import PolonRekord, RodzajDanych


def dzien_stanu(rok: int) -> date:
    dzis = timezone.localdate()
    return min(date(rok, 12, 31), dzis)


def _nazwy_n(dyscypliny):
    """Nazwy dyscyplin z oświadczenia N, w kolejności z oświadczenia
    o dyscyplinach, gdy oba dotyczą tych samych dyscyplin (udział procentowy
    w XLSX odnosi się do pierwszej z nich)."""
    kody_n = {kod for _, kod in dyscypliny.n if kod}
    oswiadczone = [d for d in (dyscypliny.dyscyplina1, dyscypliny.dyscyplina2) if d]
    if kody_n and kody_n == {kod for _, kod in oswiadczone if kod}:
        return [nazwa for nazwa, _ in oswiadczone]
    return [nazwa for nazwa, _ in dyscypliny.n]


#: Szczegóły pracownika, z których import bierze dane:
#: klucze w :attr:`PolonRekord.szczegoly` (bieżące i archiwalne).
ZATRUDNIENIA = ("zatrudnienia", "zatrudnienia_archiwalne")
WARUNKI = ("warunki_zatrudnienia", "warunki_zatrudnienia_archiwalne")
OSWIADCZENIA = ("oswiadczenia_dyscypliny", "oswiadczenia_dyscypliny_archiwalne")
OSWIADCZENIA_N = ("oswiadczenia_n", "oswiadczenia_n_archiwalne")


def _niepobrane(szczegoly, zatrudnienie, dyscypliny) -> list[str]:
    """Czego NIE POBRANO z POL-on, a bez czego nie da się ustalić stanu
    pracownika — opisy dla użytkownika, pusta lista gdy dane są kompletne.

    Nieudane zapytanie (np. brak uprawnień) nie zostawia klucza
    w ``szczegoly``. Bez tego sprawdzenia „nie wiemy” wyglądałoby jak „nie ma”
    i import usunąłby dyscyplinę albo zmienił rodzaj autora z N na Z. Gdy
    zatrudnienie albo oświadczenie na ten dzień znaleziono, brak drugiej części
    (np. archiwum) nie szkodzi. Warunki muszą być pobrane w całości: wymiar
    etatu to suma umów, a część z nich może być w archiwum.
    """
    ma_dyscypline = bool(dyscypliny.dyscyplina1 or dyscypliny.n)
    sprawdzenia = (
        ("zatrudnienia", ZATRUDNIENIA, zatrudnienie is not None),
        ("oświadczenia o dyscyplinach", OSWIADCZENIA, bool(dyscypliny.dyscyplina1)),
        ("oświadczenia o zaliczeniu do liczby N", OSWIADCZENIA_N, bool(dyscypliny.n)),
        (
            "warunki zatrudnienia",
            WARUNKI,
            # Bez dyscypliny etat i grupa stanowisk nie są do niczego potrzebne.
            not ma_dyscypline,
        ),
    )
    return [
        opis
        for opis, klucze, znane in sprawdzenia
        if not znane
        and any(not isinstance(szczegoly.get(k), (dict, list)) for k in klucze)
    ]


def wiersz_xlsx(rekord: PolonRekord, dzien: date, nazwa_instytucji="") -> dict | None:
    """Wiersz w formacie raportu XLSX z POL-on dla pracownika zatrudnionego
    w ``dzien``; ``None``, gdy w tym dniu nie był zatrudniony. Gdy części danych
    nie pobrano, wiersz ma ``NIEPOBRANE`` — rdzeń importu pokaże błąd i niczego
    nie zmieni."""
    szczegoly = rekord.szczegoly or {}
    zatrudnienie = pracownik.zatrudnienie_na_dzien(szczegoly, dzien)
    inst = rekord.instytucja_uuid
    warunki = pracownik.warunki_na_dzien(szczegoly, dzien, inst)
    dyscypliny = pracownik.dyscypliny_na_dzien(szczegoly, dzien, inst)
    niepobrane = _niepobrane(szczegoly, zatrudnienie, dyscypliny)
    if zatrudnienie is None:
        if "zatrudnienia" not in niepobrane:
            return None
        zatrudnienie = (None, None)
    imie, drugie, nazwisko = pracownik.imiona_nazwisko(rekord.dane or {}, szczegoly)

    wiersz = {
        "POLON_ID": rekord.identyfikator,
        "STAN_NA_DZIEN": dzien.isoformat(),
        "IMIE": imie,
        "DRUGIE": drugie,
        "NAZWISKO": nazwisko,
        "ORCID": pracownik.orcid(szczegoly) or "",
        "STOPIEN_TYTUL_AKTUALNY_NA_DZIEN_WYGENEROWANIA_RAPORTU": (
            pracownik.stopien_lub_tytul(szczegoly)
        ),
        "ZATRUDNIENIE": nazwa_instytucji,
        "ZATRUDNIENIE_OD": zatrudnienie[0].isoformat() if zatrudnienie[0] else None,
        "ZATRUDNIENIE_DO": zatrudnienie[1].isoformat() if zatrudnienie[1] else None,
        "WIELKOSC_ETATU_PREZENTACJA_DZIESIETNA": (
            str(warunki.wymiar_etatu) if warunki.wymiar_etatu is not None else None
        ),
        "GRUPA_STANOWISK": warunki.grupa_stanowisk or "",
        "STANOWISKO": warunki.stanowisko or "",
        "OSWIADCZENIE_N": "tak" if dyscypliny.n else "nie",
        "DYSCYPLINA_N": None,
        "DYSCYPLINA_N_KOLEJNA": None,
        "OSWIADCZENIE_O_DYSCYPLINACH": "tak" if dyscypliny.dyscyplina1 else "nie",
        "OSWIADCZONA_DYSCYPLINA_PIERWSZA": (
            dyscypliny.dyscyplina1[0] if dyscypliny.dyscyplina1 else None
        ),
        "OSWIADCZONA_DYSCYPLINA_DRUGA": (
            dyscypliny.dyscyplina2[0] if dyscypliny.dyscyplina2 else None
        ),
        "PROCENTOWY_UDZIAL_PIERWSZA_DYSCYPLINA": dyscypliny.procent1,
    }
    if dyscypliny.n:
        nazwy = _nazwy_n(dyscypliny)
        wiersz["DYSCYPLINA_N"] = nazwy[0] if nazwy else None
        wiersz["DYSCYPLINA_N_KOLEJNA"] = nazwy[1] if len(nazwy) > 1 else None
    if niepobrane:
        wiersz["NIEPOBRANE"] = ", ".join(niepobrane)
    if szczegoly.get("_bledy"):
        wiersz["BLEDY_POBIERANIA"] = "; ".join(
            f"{k}: {v}" for k, v in szczegoly["_bledy"].items()
        )
    return wiersz


def _rekordy_pracownikow(uczelnia):
    powiazanie = getattr(uczelnia, "polon_instytucja", None)
    rekordy = PolonRekord.objects.filter(
        uczelnia=uczelnia, rodzaj=RodzajDanych.PRACOWNIK
    ).order_by("identyfikator")
    if powiazanie is not None and powiazanie.instytucja_uuid:
        rekordy = rekordy.filter(instytucja_uuid=powiazanie.instytucja_uuid)
    return rekordy


def pierwszy_rok_danych(uczelnia) -> int | None:
    """Najwcześniejszy rok, za który pobrane dane POL-on mają oświadczenia
    (o dyscyplinach albo o zaliczeniu do liczby N) w instytucji uczelni;
    ``None``, gdy nie ma żadnego.

    Dla wcześniejszych lat POL-on nic nie wie: import „stanu” na taki rok
    nie utworzyłby wpisów, za to usunąłby istniejące w BPP (brak oświadczenia
    w POL-on = „brak dyscyplin”). Takiego roku nie wolno więc wybrać."""
    najwczesniejsza = None
    for rekord in _rekordy_pracownikow(uczelnia).iterator():
        szczegoly = rekord.szczegoly or {}
        oswiadczenia = list(
            pracownik._oswiadczenia_dyscyplin(szczegoly, rekord.instytucja_uuid)
        ) + list(pracownik._oswiadczenia_n(szczegoly))
        for o in oswiadczenia:
            od = pracownik.data(o.get("statementFrom"))
            if od is not None and (najwczesniejsza is None or od < najwczesniejsza):
                najwczesniejsza = od
    return najwczesniejsza.year if najwczesniejsza else None


def wiersze_dla_uczelni(uczelnia, rok: int) -> tuple[list[dict], dict]:
    """Wiersze importu dla wszystkich pracowników uczelni pobranych z POL-on
    (ze szczegółami). Zwraca ``(wiersze, statystyki)``."""
    dzien = dzien_stanu(rok)
    powiazanie = getattr(uczelnia, "polon_instytucja", None)
    nazwa = powiazanie.instytucja_nazwa if powiazanie else ""
    rekordy = _rekordy_pracownikow(uczelnia)

    wiersze = []
    statystyki = {"pracownikow_w_polon": 0, "bez_szczegolow": 0, "niezatrudnionych": 0}
    for rekord in rekordy.iterator():
        statystyki["pracownikow_w_polon"] += 1
        if not rekord.szczegoly_pobrano:
            statystyki["bez_szczegolow"] += 1
            continue
        wiersz = wiersz_xlsx(rekord, dzien, nazwa)
        if wiersz is None:
            statystyki["niezatrudnionych"] += 1
            continue
        wiersze.append(wiersz)
    wiersze.sort(key=lambda w: (w["NAZWISKO"].lower(), w["IMIE"].lower()))
    return wiersze, statystyki


def analyze_api_import_polon(fn, parent_model, p):
    """Odpowiednik :func:`analyze_file_import_polon` dla źródła „API POL-on”
    (``fn`` jest ignorowane — import nie ma pliku)."""
    from import_polon.core.import_polon import analyze_rows_import_polon

    if parent_model.uczelnia is None:
        raise ValueError("Import z API POL-on wymaga wskazania uczelni.")
    pierwszy = pierwszy_rok_danych(parent_model.uczelnia)
    if pierwszy is None or parent_model.rok < pierwszy:
        # Formularz tego nie przepuści; tu na wypadek importu założonego
        # inaczej (admin, shell) — bez tego zniknęłyby wpisy dyscyplin w BPP.
        raise ValueError(
            f"POL-on nie ma danych za rok {parent_model.rok} "
            + (f"(oświadczenia od {pierwszy})" if pierwszy else "(brak oświadczeń)")
            + " — import przerwany, nic nie zmieniono."
        )
    wiersze, statystyki_api = wiersze_dla_uczelni(
        parent_model.uczelnia, parent_model.rok
    )
    p.log(
        f"POL-on: {statystyki_api['pracownikow_w_polon']} pracowników, "
        f"zatrudnionych na {dzien_stanu(parent_model.rok):%Y-%m-%d}: {len(wiersze)}, "
        f"bez pobranych szczegółów: {statystyki_api['bez_szczegolow']}."
    )
    wynik = analyze_rows_import_polon(wiersze, parent_model, p)
    wynik["statystyki"]["polon_api"] = statystyki_api
    return wynik
