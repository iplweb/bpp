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


def wiersz_xlsx(rekord: PolonRekord, dzien: date, nazwa_instytucji="") -> dict | None:
    """Wiersz w formacie raportu XLSX z POL-on dla pracownika zatrudnionego
    w ``dzien``; ``None``, gdy w tym dniu nie był zatrudniony."""
    szczegoly = rekord.szczegoly or {}
    zatrudnienie = pracownik.zatrudnienie_na_dzien(szczegoly, dzien)
    if zatrudnienie is None:
        return None
    inst = rekord.instytucja_uuid
    imie, drugie, nazwisko = pracownik.imiona_nazwisko(rekord.dane or {}, szczegoly)
    warunki = pracownik.warunki_na_dzien(szczegoly, dzien, inst)
    dyscypliny = pracownik.dyscypliny_na_dzien(szczegoly, dzien, inst)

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
    if szczegoly.get("_bledy"):
        wiersz["BLEDY_POBIERANIA"] = "; ".join(
            f"{k}: {v}" for k, v in szczegoly["_bledy"].items()
        )
    return wiersz


def wiersze_dla_uczelni(uczelnia, rok: int) -> tuple[list[dict], dict]:
    """Wiersze importu dla wszystkich pracowników uczelni pobranych z POL-on
    (ze szczegółami). Zwraca ``(wiersze, statystyki)``."""
    dzien = dzien_stanu(rok)
    powiazanie = getattr(uczelnia, "polon_instytucja", None)
    nazwa = powiazanie.instytucja_nazwa if powiazanie else ""
    rekordy = PolonRekord.objects.filter(
        uczelnia=uczelnia, rodzaj=RodzajDanych.PRACOWNIK
    ).order_by("identyfikator")
    if powiazanie is not None and powiazanie.instytucja_uuid:
        rekordy = rekordy.filter(instytucja_uuid=powiazanie.instytucja_uuid)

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
