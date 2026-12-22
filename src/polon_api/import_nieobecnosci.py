"""Import nieobecności z API POL-on — źródło danych dla importu
:class:`import_polon.models.ImportPlikuAbsencji`.

Jak w imporcie dyscyplin (:mod:`polon_api.import_dyscyplin`): z pobranych
szczegółów pracowników budujemy wiersze o TYCH SAMYCH kolumnach, co plik
XLSX z POL-on (``IMIE``, ``NAZWISKO``, ``ORCID``, ``ROK_NIEOBECNOSC`` =
„rok - dni”), i podajemy je do tego samego rdzenia
(:func:`import_polon.core.import_absencji.analyze_rows_import_absencji`):
dopasowanie autora, podgląd, zapis, cofanie — bez zmian.

Dane POL-on (``szczegoly["nieobecnosci"]``)::

    {"myInstAbsence": {"institutionName", "employeeInInstitutionId",
                       "absenceResponses": [{"year", "absence", "absenceId"}]},
     "otherInstAbsences": [ ...ten sam kształt, inne instytucje... ]}

Importujemy wyłącznie ``myInstAbsence`` — nieobecności w instytucji uczelni.
BPP trzyma jedną liczbę dni na autora i rok (``Autor_Absencja``), dotyczącą
zatrudnienia w uczelni, tak jak plik XLSX z POL-on dla instytucji.
Nieobecności w innych instytucjach dotyczą tamtych zatrudnień (i tamtych
liczb N), więc ich nie doliczamy — pokazujemy je w podglądzie, w kolumnie
POL-on, żeby było je widać.
"""

from . import pracownik
from .import_dyscyplin import _rekordy_pracownikow


def _lista(wartosc):
    return wartosc if isinstance(wartosc, list) else []


def _obiekt(wartosc):
    return wartosc if isinstance(wartosc, dict) else {}


def _dni_wg_lat(nieobecnosci_instytucji) -> dict[int, int]:
    """``{rok: dni}`` z jednego bloku instytucji (lata zsumowane, gdy POL-on
    poda kilka wpisów za ten sam rok)."""
    lata = {}
    for wpis in _lista(_obiekt(nieobecnosci_instytucji).get("absenceResponses")):
        wpis = _obiekt(wpis)
        try:
            rok, dni = int(wpis.get("year")), int(wpis.get("absence"))
        except (TypeError, ValueError):
            continue  # wpis bez roku albo liczby dni — nie ma czego importować
        lata[rok] = lata.get(rok, 0) + dni
    return lata


def _w_innych_instytucjach(nieobecnosci, rok) -> str:
    opisy = []
    for blok in _lista(nieobecnosci.get("otherInstAbsences")):
        dni = _dni_wg_lat(blok).get(rok)
        if dni:
            nazwa = _obiekt(blok).get("institutionName") or "inna instytucja"
            opisy.append(f"{nazwa}: {dni} dni")
    return "; ".join(opisy)


def wiersze_rekordu(rekord) -> list[dict]:
    """Wiersze w formacie pliku XLSX dla jednego pracownika (rok po roku)."""
    szczegoly = rekord.szczegoly or {}
    nieobecnosci = _obiekt(szczegoly.get("nieobecnosci"))
    lata = _dni_wg_lat(nieobecnosci.get("myInstAbsence"))
    if not lata:
        return []
    imie, drugie, nazwisko = pracownik.imiona_nazwisko(rekord.dane or {}, szczegoly)
    wspolne = {
        "POLON_ID": rekord.identyfikator,
        "IMIE": imie,
        "DRUGIE": drugie,
        "NAZWISKO": nazwisko,
        "ORCID": pracownik.orcid(szczegoly) or "",
        "STOPIEN_TYTUL_AKTUALNY_NA_DZIEN_WYGENEROWANIA_RAPORTU": (
            pracownik.stopien_lub_tytul(szczegoly)
        ),
    }
    return [
        {
            **wspolne,
            "ROK_NIEOBECNOSC": f"{rok} - {dni}",
            "NIEOBECNOSCI_W_INNYCH_INSTYTUCJACH": _w_innych_instytucjach(
                nieobecnosci, rok
            ),
        }
        for rok, dni in sorted(lata.items())
    ]


def wiersze_dla_uczelni(uczelnia) -> tuple[list[dict], dict]:
    """Wiersze importu dla pracowników uczelni z pobranymi szczegółami.
    Zwraca ``(wiersze, statystyki)``."""
    wiersze = []
    statystyki = {"pracownikow_w_polon": 0, "bez_szczegolow": 0, "z_nieobecnosciami": 0}
    for rekord in _rekordy_pracownikow(uczelnia).iterator():
        statystyki["pracownikow_w_polon"] += 1
        if not rekord.szczegoly_pobrano:
            statystyki["bez_szczegolow"] += 1
            continue
        wiersze_pracownika = wiersze_rekordu(rekord)
        if wiersze_pracownika:
            statystyki["z_nieobecnosciami"] += 1
            wiersze.extend(wiersze_pracownika)
    wiersze.sort(
        key=lambda w: (w["NAZWISKO"].lower(), w["IMIE"].lower(), w["ROK_NIEOBECNOSC"])
    )
    return wiersze, statystyki


def analyze_api_import_absencji(fn, parent_model, p):
    """Odpowiednik :func:`analyze_file_import_absencji` dla źródła „API
    POL-on” (``fn`` jest ignorowane — import nie ma pliku)."""
    from import_polon.core.import_absencji import analyze_rows_import_absencji

    if parent_model.uczelnia is None:
        raise ValueError("Import z API POL-on wymaga wskazania uczelni.")
    wiersze, statystyki_api = wiersze_dla_uczelni(parent_model.uczelnia)
    p.log(
        f"POL-on: {statystyki_api['pracownikow_w_polon']} pracowników, "
        f"z nieobecnościami: {statystyki_api['z_nieobecnosciami']} "
        f"({len(wiersze)} lat), bez pobranych szczegółów: "
        f"{statystyki_api['bez_szczegolow']}."
    )
    wynik = analyze_rows_import_absencji(wiersze, parent_model, p)
    wynik["statystyki"]["polon_api"] = statystyki_api
    return wynik
