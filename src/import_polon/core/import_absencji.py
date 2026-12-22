import sys

from bpp.models import Autor_Absencja
from bpp.zglaszanie_bledow import capture_exception
from import_polon.cofanie import migawka, zarejestruj
from import_polon.core.import_polon import _dopasuj_autora, autor_z_innej_uczelni
from import_polon.models import ImportPlikuAbsencji, WierszImportuPlikuAbsencji
from import_polon.utils import read_excel_or_csv_dataframe_guess_encoding

# „jak w POL-on”, nie „jak w XLS”: dane z pliku z POL-on albo wprost z API.
# (Wiersze bez zmian rozpoznajemy po ``wymaga_zmiany``, nie po tekście.)
KOMUNIKAT_ABSENCJA_BEZ_ZMIAN = "W BPP jest identycznie jak w POL-on"


def _parse_rok_nieobecnosc(value: str) -> tuple[int, int] | None:
    """Parse 'YYYY - DDD' format into (year, days) tuple."""
    if not value:
        return None
    try:
        rok, ile_dni = (int(x) for x in value.split(" - ", 2))
        return rok, ile_dni
    except (ValueError, TypeError, AttributeError):
        return None


def _validate_row(row: dict, autor) -> tuple[list[str], int | None, int | None]:
    """Validate row data and return (errors, rok, ile_dni).

    Rok i liczbę dni odczytujemy także dla niedopasowanego autora — podgląd
    pokazuje je w kolumnach źródła (POL-on)."""
    bledy = []
    rok, ile_dni = None, None

    rok_nieobecnosc = str(row.get("ROK_NIEOBECNOSC", "") or "").strip()
    if not rok_nieobecnosc:
        bledy.append("Pusta wartość w kolumnie 'ROK_NIEOBECNOSC'.")
    else:
        parsed = _parse_rok_nieobecnosc(rok_nieobecnosc)
        if parsed is None:
            bledy.append(
                "Wartość w kolumnie 'ROK_NIEOBECNOSC' ma nieprawidłowy format; "
                "oczekiwany: liczba,spacja,myślnik,spacja,liczba. "
                "Czyli np. '2017 - 306'. "
            )
        else:
            rok, ile_dni = parsed

    if autor is None:
        bledy.insert(0, "Nie udało się dopasować autora")
    return bledy, rok, ile_dni


def _process_absence_record(autor, rok: int, ile_dni: int, parent_model):
    """Utwórz albo zaktualizuj wpis absencji (przy zapisie do bazy).

    Zwraca ``(rezultat, dni_w_bpp_przed, wymaga_zmiany)``."""
    zapisz = parent_model.zapisz_zmiany_do_bazy
    opis = f"nieobecności za {rok}"
    try:
        aa = Autor_Absencja.objects.get(autor=autor, rok=rok)
    except Autor_Absencja.DoesNotExist:
        if zapisz:
            aa = Autor_Absencja.objects.create(autor=autor, rok=rok, ile_dni=ile_dni)
            zarejestruj(parent_model, aa, None, migawka(aa), opis=opis, autor=autor)
        return "utworzono nowy wpis absencji", None, True

    przed_dni = aa.ile_dni
    if aa.ile_dni == ile_dni:
        return KOMUNIKAT_ABSENCJA_BEZ_ZMIAN, przed_dni, False
    rezultat = f"{aa.ile_dni} -> {ile_dni}"
    if zapisz:
        przed = migawka(aa)
        aa.ile_dni = ile_dni
        aa.save()
        zarejestruj(parent_model, aa, przed, migawka(aa), opis=opis, autor=autor)
    return rezultat, przed_dni, True


def analyze_file_import_absencji(fn, parent_model: ImportPlikuAbsencji, p):
    try:
        data = read_excel_or_csv_dataframe_guess_encoding(fn)
    except ValueError as e:
        # Handle file format errors gracefully
        error_msg = str(e)
        capture_exception(
            sys.exc_info(),
            extra={"context": "import_absencji", "error_type": "file_format"},
        )
        WierszImportuPlikuAbsencji.objects.create(
            parent=parent_model,
            dane_z_xls={},
            nr_wiersza=0,
            rezultat=f"Błąd: {error_msg}",
        )
        p.log(error_msg)
        raise ValueError(error_msg) from e
    except Exception as e:
        # Handle any other unexpected errors
        error_msg = f"Błąd podczas wczytywania pliku: {str(e)}"
        capture_exception(
            sys.exc_info(),
            extra={"context": "import_absencji", "error_type": "unexpected"},
        )
        WierszImportuPlikuAbsencji.objects.create(
            parent=parent_model,
            dane_z_xls={},
            nr_wiersza=0,
            rezultat=error_msg,
        )
        p.log(error_msg)
        raise

    return analyze_rows_import_absencji(data.to_dict("records"), parent_model, p)


def analyze_rows_import_absencji(records, parent_model: ImportPlikuAbsencji, p):
    """Rdzeń importu absencji: wiersze w formacie pliku XLSX z POL-on (z pliku
    albo zbudowane z danych API POL-on, :mod:`polon_api.import_nieobecnosci`).

    Autora dopasowujemy tak samo jak w imporcie dyscyplin: identyfikator
    POL-on (kolumna ``POLON_ID`` — tylko z API), potem ORCID, PBN, imię
    i nazwisko, tytuł."""
    total = len(records)
    statystyki = {"wierszy": total, "ze_zmianami": 0, "bez_zmian": 0, "z_bledem": 0}
    # ``p.track`` aktualizuje pasek postępu (throttlowany) i sprawdza anulowanie
    # przed każdym wierszem — zastępuje ręczne ``send_progress``.
    for n_row, row in p.track(
        list(enumerate(records)), total=total, label="Import absencji"
    ):
        autor = _dopasuj_autora(row)
        wiersz = WierszImportuPlikuAbsencji(
            parent=parent_model, dane_z_xls=row, nr_wiersza=n_row + 1, autor=autor
        )
        if autor_z_innej_uczelni(autor, parent_model.uczelnia):
            wiersz.rezultat = (
                f"REKORD ZIGNOROWANY: Dopasowany autor ({autor}) jest "
                "zatrudniony w innej uczelni niż uczelnia importu — pominięto."
            )
            statystyki["z_bledem"] += 1
            wiersz.save()
            continue

        bledy, rok, ile_dni = _validate_row(row, autor)
        wiersz.rok, wiersz.ile_dni = rok, ile_dni
        if bledy:
            wiersz.rezultat = ". ".join(bledy)
            statystyki["z_bledem"] += 1
        else:
            assert rok is not None and ile_dni is not None
            wiersz.rezultat, wiersz.ile_dni_w_bpp, wiersz.wymaga_zmiany = (
                _process_absence_record(autor, rok, ile_dni, parent_model)
            )
            statystyki["ze_zmianami" if wiersz.wymaga_zmiany else "bez_zmian"] += 1
        wiersz.save()
    return {"statystyki": statystyki}
