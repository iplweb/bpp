import decimal
import sys
from contextlib import nullcontext
from decimal import Decimal
from types import SimpleNamespace

from django.utils import timezone

from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Uczelnia,
    przebuduj_prace_autora_po_udanej_transakcji,
)
from bpp.wersjonowanie import zmiana_rekordu
from bpp.zglaszanie_bledow import capture_exception
from ewaluacja_common.models import Rodzaj_Autora
from import_common.core import matchuj_autora, matchuj_dyscypline, normalize_date
from import_polon.cofanie import migawka, zarejestruj
from import_polon.models import (
    ImportPlikuPolon,
    RodzajZmiany,
    WierszImportuPlikuPolon,
)
from import_polon.utils import read_excel_or_csv_dataframe_guess_encoding

# Komunikaty oznaczające „w bazie jest już to samo, co w pliku".
#
# Zbiór sprawdzamy DOKŁADNYM dopasowaniem, nie ``startswith``. Powód: gdyby
# ktoś dopisał kiedyś trzeci komunikat zaczynający się tak samo, ale ZNACZĄCY
# zmianę, prefiksowe dopasowanie po cichu zaliczyłoby go do „bez zmian".
# Przy dokładnym dopasowaniu nowy tekst spoza zbioru domyślnie liczy się jako
# zmiana — to bezpieczniejsza strona pomyłki, a dopisanie go do zbioru jest
# świadomą decyzją.
#
# ``views.plik_polon`` filtruje wiersze po PREFIKSIE ``KOMUNIKAT_BEZ_ZMIAN``
# i pozostaje poprawny, bo oba warianty się od niego zaczynają.
# „jak w POL-on”, nie „jak w XLSX”: dane przychodzą z pliku z POL-on albo
# wprost z API POL-on (polon_api.import_dyscyplin) — ten sam komunikat.
KOMUNIKAT_BEZ_ZMIAN = "W BPP jest identycznie jak w POL-on"
KOMUNIKAT_BEZ_ZMIAN_BRAK_DYSCYPLIN = (
    f"{KOMUNIKAT_BEZ_ZMIAN} (brak danych o dyscyplinach)."
)
# Dawne brzmienie — zapisane w wierszach wcześniejszych importów; filtr
# „tylko zmiany” ma je dalej pomijać.
_DAWNY_KOMUNIKAT_BEZ_ZMIAN = "W BPP jest identycznie jak w XLSX"
KOMUNIKATY_BEZ_ZMIAN = frozenset(
    {
        KOMUNIKAT_BEZ_ZMIAN,
        KOMUNIKAT_BEZ_ZMIAN_BRAK_DYSCYPLIN,
        _DAWNY_KOMUNIKAT_BEZ_ZMIAN,
        f"{_DAWNY_KOMUNIKAT_BEZ_ZMIAN} (brak danych o dyscyplinach).",
    }
)

# Liczniki tworzące PODZIAŁ ZUPEŁNY I ROZŁĄCZNY wierszy pliku: każdy wiersz
# wpada do dokładnie jednego koszyka, a ich suma == ``wierszy_w_pliku``.
# Gwarantuje to kaskada w ``analyze_file_import_polon``: trzy ``continue``,
# a potem rozłączne ``if bledy: … else: …``. Test pilnuje, że suma się domyka —
# dzięki temu dołożenie w przyszłości kolejnej gałęzi ``continue`` bez
# aktualizacji licznika zapali się na czerwono, zamiast po cichu zgubić wiersze.
KLUCZE_PARTYCJI = (
    "odrzuconych_zatrudnienie",
    "odrzuconych_obca_uczelnia",
    "ukrytych_niedopasowanych",
    "bez_warunkow",
    "uproszczonych",
    "z_bledem",
    "ze_zmianami",
    "bez_zmian",
)


KOMUNIKAT_UPROSZCZONE = (
    "Uproszczone warunki zatrudnienia w POL-on (np. inna osoba prowadząca "
    "zajęcia) — pominięto, nic nie zmieniam."
)

KOMUNIKAT_UPROSZCZONE_Z_DYSCYPLINA = (
    "Osoba ma w POL-on tylko uproszczone warunki zatrudnienia, ale ma "
    "dyscyplinę ({gdzie}) — nic nie zmieniam, sprawdź ręcznie."
)

KOMUNIKAT_BRAK_WARUNKOW = (
    "Zatrudnienie trwa, ale POL-on nie ma na ten dzień warunków zatrudnienia "
    "(np. delegowanie albo urlop) — nic nie zmieniam."
)

Stan = WierszImportuPlikuPolon.Stan


class Operacja(str):
    """Opis operacji (tekst do kolumny „rezultat”) z jej rodzajem i wartościami
    przed/po — żeby filtr i podgląd nie musiały czytać tekstu komunikatu."""

    def __new__(cls, tekst, rodzaj, *zmiany):
        obj = super().__new__(cls, tekst)
        obj.rodzaj = rodzaj
        #: krotki (pole, przed, po)
        obj.zmiany = [
            {
                "rodzaj": str(rodzaj),
                "pole": pole,
                "przed": _tekst(przed),
                "po": _tekst(po),
            }
            for pole, przed, po in zmiany
        ]
        return obj


def _tekst(wartosc):
    return "brak" if wartosc is None or wartosc == "" else str(wartosc)


def _opis_wpisu(dyscyplina, procent, subdyscyplina, procent_sub, etat, rodzaj):
    """Cały wpis dyscypliny w jednym zdaniu — przy utworzeniu i usunięciu."""
    czesci = []
    for nazwa, ile in ((dyscyplina, procent), (subdyscyplina, procent_sub)):
        if nazwa is not None:
            czesci.append(f"{nazwa} ({ile}%)" if ile is not None else str(nazwa))
    czesci.append(f"etat {_tekst(etat)}")
    czesci.append(f"rodzaj autora: {_tekst(rodzaj)}")
    return ", ".join(czesci)


def _klasyfikuj(ops):
    """``(stan, zmiany, rodzaje)`` wiersza z listy operacji."""
    zmiany, rodzaje = [], []
    for op in ops:
        if not isinstance(op, Operacja):
            continue
        zmiany.extend(op.zmiany)
        if op.rodzaj not in rodzaje:
            rodzaje.append(op.rodzaj)
    rodzaje = [str(r) for r in rodzaje]
    if not rodzaje:
        return Stan.BEZ_ZMIAN, zmiany, rodzaje
    return Stan.ZMIANA, zmiany, rodzaje


def _normalize_zatrudnienie_date(value):
    dt = normalize_date(value)
    if dt is None or timezone.is_aware(dt):
        return dt
    return timezone.make_aware(dt)


def _format_none(value, none_text="pustego"):
    """Format value for display, replacing None with Polish text."""
    return none_text if value is None else value


def validate_zatrudnienie_starts_with_university(zatrudnienie_value, uczelnia=None):
    """
    Check if ZATRUDNIENIE field starts with a valid university name.

    Multi-hosted: gdy podano ``uczelnia`` (uczelnia importu), akceptowana jest
    WYŁĄCZNIE jej nazwa — wiersz pracownika innej uczelni współistniejącej w
    bazie zostaje odrzucony. Bez ``uczelnia`` (stare importy / brak
    rozstrzygnięcia) — zachowanie wsteczne: dopasowanie do dowolnej uczelni
    w systemie.

    Returns (is_valid, university_name) tuple.
    """
    if not zatrudnienie_value or not isinstance(zatrudnienie_value, str):
        return False, None

    zatrudnienie_clean = zatrudnienie_value.strip()

    if uczelnia is not None:
        university_names = [uczelnia.nazwa]
    else:
        # Get all university names from the system
        university_names = Uczelnia.objects.values_list("nazwa", flat=True)

    for university_name in university_names:
        if zatrudnienie_clean.startswith(university_name):
            return True, university_name

    return False, None


def _komunikat_odrzucenia_zatrudnienia(zatrudnienie, uczelnia):
    """Komunikat REKORD ZIGNOROWANY dla wiersza z niepasującym ZATRUDNIENIE.

    Multi-hosted: gdy import ma przypisaną uczelnię, wskazujemy JEJ nazwę;
    w trybie wstecznym (bez uczelni) — komunikat jak dawniej.
    """
    if uczelnia is not None:
        powod = f"nie zaczyna się od nazwy uczelni importu ('{uczelnia.nazwa}')."
    else:
        powod = "nie zaczyna się od nazwy żadnej uczelni w systemie."
    return f"REKORD ZIGNOROWANY: Pole 'ZATRUDNIENIE' ('{zatrudnienie}') {powod}"


def autor_z_innej_uczelni(autor, uczelnia):
    """Czy dopasowany autor jest ZATRUDNIONY W INNEJ uczelni niż uczelnia importu.

    Multi-hosted: ``matchuj_autora`` dopasowuje globalnie (po nazwisku/ORCID/PBN),
    więc dla importu uczelni X może trafić autora uczelni Y. Zapis jego danych
    (dyscypliny, rodzaj autora, ORCID) byłby mutacją cudzych rekordów. Guard
    odrzuca tylko autorów o JEDNOZNACZNIE obcej przynależności — z ustawioną
    ``aktualna_jednostka`` należącą do innej uczelni. Autor bez aktualnej
    jednostki (nieznana przynależność) NIE jest odrzucany (unikamy regresji dla
    świeżo utworzonych/niepowiązanych autorów). Bez ``uczelnia`` — brak guardu.
    """
    if uczelnia is None or autor is None:
        return False
    aktualna_jednostka = autor.aktualna_jednostka
    if aktualna_jednostka is None:
        return False
    return aktualna_jednostka.uczelnia_id != uczelnia.pk


def _process_disciplines_from_row(row):
    """
    Extract discipline information from XLS row.
    Returns tuple: (dyscyplina_naukowa_name, subdyscyplina_naukowa_name, jest_w_n)
    """
    jest_w_n = False
    dyscyplina_naukowa = None
    subdyscyplina_naukowa = None

    if (row.get("OSWIADCZENIE_N", "") or "").strip().lower() == "tak":
        jest_w_n = True
        dyscyplina_naukowa = row.get("DYSCYPLINA_N")
        subdyscyplina_naukowa = row.get("DYSCYPLINA_N_KOLEJNA")
    elif (row.get("OSWIADCZENIE_O_DYSCYPLINACH") or "").strip().lower() == "tak":
        dyscyplina_naukowa = row.get("OSWIADCZONA_DYSCYPLINA_PIERWSZA")
        subdyscyplina_naukowa = row.get("OSWIADCZONA_DYSCYPLINA_DRUGA")

    return dyscyplina_naukowa, subdyscyplina_naukowa, jest_w_n


def _determine_research_type(row):
    """
    Determine if author is research type (B) based on employment data.
    Returns boolean.
    """
    from import_polon.models import ImportPolonOverride

    grupa_stanowisk = (row.get("GRUPA_STANOWISK", "") or "").strip()

    try:
        override = ImportPolonOverride.objects.get(
            grupa_stanowisk__iexact=grupa_stanowisk
        )
        return override.jest_badawczy
    except ImportPolonOverride.DoesNotExist:
        if grupa_stanowisk.lower() in [
            "pracownik badawczo-dydaktyczny",
            "pracownik badawczo-techniczny",
        ]:
            return True
        return False


def _match_disciplines(dyscyplina_naukowa_name, subdyscyplina_naukowa_name, bledy):
    """
    Match discipline names to database objects.
    Returns tuple: (dyscyplina_xlsx, subdyscyplina_xlsx, updated_bledy)
    """
    dyscyplina_xlsx = None
    if dyscyplina_naukowa_name:
        dyscyplina_xlsx = matchuj_dyscypline(kod=None, nazwa=dyscyplina_naukowa_name)
        if dyscyplina_naukowa_name is not None and dyscyplina_xlsx is None:
            bledy.append(
                "Nie udało się dopasować dyscypliny po stronie BPP do dyscypliny z POL-on"
            )

    subdyscyplina_xlsx = None
    if subdyscyplina_naukowa_name:
        subdyscyplina_xlsx = matchuj_dyscypline(
            kod=None, nazwa=subdyscyplina_naukowa_name
        )
        if subdyscyplina_naukowa_name is not None and subdyscyplina_xlsx is None:
            bledy.append(
                "Nie udało się dopasować subdyscypliny po stronie BPP do dyscypliny z POL-on"
            )

    return dyscyplina_xlsx, subdyscyplina_xlsx


def _calculate_discipline_percentages(row, dyscyplina_xlsx, bledy):
    """
    Calculate discipline percentage splits.
    Returns tuple: (procent_dyscypliny, procent_subdyscypliny, updated_bledy)
    """
    procent_dyscypliny = Decimal("0.00")

    if dyscyplina_xlsx:
        try:
            procent_dyscypliny = Decimal(row["PROCENTOWY_UDZIAL_PIERWSZA_DYSCYPLINA"])
        except (ValueError, TypeError, decimal.InvalidOperation):
            bledy.append(
                "Nie można skonwertować procentowego udziału dyscypliny do dziesiętnego typu "
                "danych (decimal.Decimal)"
            )

    procent_subdyscypliny = Decimal("100.00") - procent_dyscypliny
    if procent_subdyscypliny == Decimal("100.00"):
        procent_subdyscypliny = Decimal("0.00")

    return procent_dyscypliny, procent_subdyscypliny


def _process_wymiar_etatu(row, autor, bledy, ma_dyscypline=True):
    """
    Process and validate wymiar_etatu (employment fraction).
    Returns tuple: (wymiar_etatu, updated_bledy)

    Wymiar jest potrzebny tylko do wpisu dyscypliny (``Autor_Dyscyplina``).
    Osoba bez oświadczeń o dyscyplinach — w POL-on zwykle z uproszczonymi
    warunkami zatrudnienia (np. inna osoba prowadząca zajęcia), które etatu
    nie podają — nie ma czego importować, więc pusty wymiar nie jest błędem.
    """
    wymiar_etatu = row.get("WIELKOSC_ETATU_PREZENTACJA_DZIESIETNA")
    if wymiar_etatu is None and autor is not None and ma_dyscypline:
        bledy.append(
            "Pole Wymiar etatu nie może być puste dla zidentyfikowanego autora "
            "z oświadczeniem o dyscyplinach — w POL-on brak wymiaru etatu na "
            "ten dzień (uproszczone warunki zatrudnienia albo brak warunków); "
            "uzupełnij warunki zatrudnienia w POL-on."
        )

    if wymiar_etatu is not None:
        try:
            wymiar_etatu = Decimal(wymiar_etatu)
        except (TypeError, ValueError, decimal.InvalidOperation):
            try:
                wymiar_etatu = Decimal(wymiar_etatu.replace(",", "."))
            except (TypeError, ValueError, decimal.InvalidOperation):
                if autor is not None:
                    bledy.append(
                        "Brak możliwości skonwertowania wymiaru etatu na liczbę"
                    )

    return wymiar_etatu


def _determine_rodzaj_autora_skrot(jest_w_n_xlsx, jest_badawczy_xlsx):
    """Determine author type code based on XLS flags."""
    if jest_w_n_xlsx:
        return "N"
    if jest_badawczy_xlsx:
        return "B"
    return "Z"


def _opis_dyscypliny(parent_model):
    return f"dyscypliny za {parent_model.rok}"


def _create_new_autor_dyscyplina(
    autor,
    parent_model,
    dyscyplina_xlsx,
    subdyscyplina_xlsx,
    procent_dyscypliny,
    procent_subdyscypliny,
    wymiar_etatu,
    zatrudnienie_od,
    zatrudnienie_do,
    jest_w_n_xlsx,
    jest_badawczy_xlsx,
):
    """Create new Autor_Dyscyplina record."""
    ops = []
    if dyscyplina_xlsx:
        rodzaj_autora_skrot = _determine_rodzaj_autora_skrot(
            jest_w_n_xlsx, jest_badawczy_xlsx
        )
        if parent_model.zapisz_zmiany_do_bazy:
            ad = autor.autor_dyscyplina_set.create(
                rodzaj_autora=Rodzaj_Autora.objects.get(skrot=rodzaj_autora_skrot),
                rok=parent_model.rok,
                dyscyplina_naukowa=dyscyplina_xlsx,
                subdyscyplina_naukowa=subdyscyplina_xlsx,
                wymiar_etatu=wymiar_etatu,
                procent_dyscypliny=procent_dyscypliny,
                procent_subdyscypliny=procent_subdyscypliny,
                zatrudnienie_od=zatrudnienie_od,
                zatrudnienie_do=zatrudnienie_do,
            )
            zarejestruj(
                parent_model,
                ad,
                None,
                migawka(ad),
                opis=_opis_dyscypliny(parent_model),
                autor=autor,
            )
        ops.append(
            Operacja(
                "Brak wpisu dla tego roku, utworzono zgodnie z POL-on",
                RodzajZmiany.NOWY_WPIS,
                (
                    f"Wpis za {parent_model.rok}",
                    None,
                    _opis_wpisu(
                        dyscyplina_xlsx,
                        procent_dyscypliny,
                        subdyscyplina_xlsx,
                        procent_subdyscypliny,
                        wymiar_etatu,
                        rodzaj_autora_skrot,
                    ),
                ),
            )
        )
    else:
        ops.append(KOMUNIKAT_BEZ_ZMIAN_BRAK_DYSCYPLIN)
    return ops


def _update_autor_dyscyplina_fields(
    ad,
    dyscyplina_xlsx,
    subdyscyplina_xlsx,
    procent_dyscypliny,
    procent_subdyscypliny,
    wymiar_etatu,
):
    """Update Autor_Dyscyplina field values. Returns list of operations."""
    ops = []

    if ad.dyscyplina_naukowa != dyscyplina_xlsx:
        if dyscyplina_xlsx is None:
            ops.append(
                Operacja(
                    f"POTENCJALNY PROBLEM. Autor ma w systemie przypisaną dyscyplinę {ad.dyscyplina_naukowa}, "
                    "wg danych z POL-on miałbym ją usunąć. Proszę zweryfikować manualnie. ",
                    RodzajZmiany.RECZNIE,
                )
            )
        else:
            ops.append(
                Operacja(
                    f"Zmieniam dyscyplinę z {_format_none(ad.dyscyplina_naukowa, 'żadną')} "
                    f"na {_format_none(dyscyplina_xlsx, 'żadną')}",
                    RodzajZmiany.DYSCYPLINA,
                    ("Dyscyplina", ad.dyscyplina_naukowa, dyscyplina_xlsx),
                )
            )
            ad.dyscyplina_naukowa = dyscyplina_xlsx

    if ad.subdyscyplina_naukowa != subdyscyplina_xlsx:
        ops.append(
            Operacja(
                f"Zmieniam subdyscyplinę z {_format_none(ad.subdyscyplina_naukowa, 'żadną')} "
                f"na {_format_none(subdyscyplina_xlsx, 'żadną')}",
                RodzajZmiany.DYSCYPLINA,
                ("Subdyscyplina", ad.subdyscyplina_naukowa, subdyscyplina_xlsx),
            )
        )
        ad.subdyscyplina_naukowa = subdyscyplina_xlsx

    if ad.procent_dyscypliny != procent_dyscypliny:
        ops.append(
            Operacja(
                f"Zmieniam procent dyscypliny z {_format_none(ad.procent_dyscypliny)} "
                f"na {_format_none(procent_dyscypliny)}",
                RodzajZmiany.PROCENT,
                ("Procent dyscypliny", ad.procent_dyscypliny, procent_dyscypliny),
            )
        )
        ad.procent_dyscypliny = procent_dyscypliny

    # Bez drugiej dyscypliny pusty procent i 0 znaczą to samo — to nie zmiana.
    if ad.procent_subdyscypliny != procent_subdyscypliny and (
        subdyscyplina_xlsx is not None
        or ad.procent_subdyscypliny
        or procent_subdyscypliny
    ):
        ops.append(
            Operacja(
                f"Zmieniam procent subdyscypliny z {_format_none(ad.procent_subdyscypliny)} "
                f"na {_format_none(procent_subdyscypliny)}",
                RodzajZmiany.PROCENT,
                (
                    "Procent subdyscypliny",
                    ad.procent_subdyscypliny,
                    procent_subdyscypliny,
                ),
            )
        )
        ad.procent_subdyscypliny = procent_subdyscypliny

    if ad.wymiar_etatu != wymiar_etatu:
        ops.append(
            Operacja(
                f"Zmieniam wymiar etatu z {_format_none(ad.wymiar_etatu)} "
                f"na {_format_none(wymiar_etatu)}",
                RodzajZmiany.ETAT,
                ("Wymiar etatu", ad.wymiar_etatu, wymiar_etatu),
            )
        )
        ad.wymiar_etatu = wymiar_etatu

    return ops


def _update_rodzaj_autora(ad, jest_w_n_xlsx, jest_badawczy_xlsx):
    """Update author type (rodzaj_autora). Returns (ops, rodzaj_autora_zmieniony)."""
    obecny = ad.rodzaj_autora
    nowy_skrot = _determine_rodzaj_autora_skrot(jest_w_n_xlsx, jest_badawczy_xlsx)
    if obecny is not None:
        if obecny.skrot == nowy_skrot:
            return [], False
        if not jest_w_n_xlsx:
            if obecny.skrot == "N":
                # Osoba wypadająca z N dostaje Z, także na stanowisku badawczym.
                nowy_skrot = "Z"
            elif obecny.skrot not in ("B", "Z"):
                # Inne rodzaje (np. doktorant) zmienia tylko oświadczenie N.
                return [], False

    ad.rodzaj_autora = Rodzaj_Autora.objects.get(skrot=nowy_skrot)
    czasownik = "Ustawiam" if obecny is None else "Zmieniam"
    op = Operacja(
        f"{czasownik} rodzaj autora na {ad.rodzaj_autora}",
        RodzajZmiany.RODZAJ_AUTORA,
        ("Rodzaj autora", obecny and obecny.skrot, nowy_skrot),
    )
    return [op], True


def _sync_autor_dyscyplina(
    autor,
    parent_model,
    dyscyplina_xlsx,
    subdyscyplina_xlsx,
    procent_dyscypliny,
    procent_subdyscypliny,
    wymiar_etatu,
    zatrudnienie_od,
    zatrudnienie_do,
    jest_w_n_xlsx,
    jest_badawczy_xlsx,
):
    """
    Create or update Autor_Dyscyplina record based on XLS data.
    Returns list of operation descriptions.
    """
    try:
        ad = autor.autor_dyscyplina_set.get(rok=parent_model.rok)
    except Autor_Dyscyplina.DoesNotExist:
        return _create_new_autor_dyscyplina(
            autor,
            parent_model,
            dyscyplina_xlsx,
            subdyscyplina_xlsx,
            procent_dyscypliny,
            procent_subdyscypliny,
            wymiar_etatu,
            zatrudnienie_od,
            zatrudnienie_do,
            jest_w_n_xlsx,
            jest_badawczy_xlsx,
        )

    # Stan sprzed importu — do cofnięcia (``import_polon.cofanie``).
    przed = migawka(ad)

    # Record exists - check for deletion
    if dyscyplina_xlsx is None and subdyscyplina_xlsx is None:
        ops = [
            Operacja(
                "Usuwam wpis dyscypliny dla autora (brak dyscyplin w POL-on)",
                RodzajZmiany.USUNIECIE,
                (
                    f"Wpis za {parent_model.rok}",
                    _opis_wpisu(
                        ad.dyscyplina_naukowa,
                        ad.procent_dyscypliny,
                        ad.subdyscyplina_naukowa,
                        ad.procent_subdyscypliny,
                        ad.wymiar_etatu,
                        ad.rodzaj_autora and ad.rodzaj_autora.skrot,
                    ),
                    None,
                ),
            )
        ]
        if parent_model.zapisz_zmiany_do_bazy:
            pk = ad.pk
            ad.delete()
            zarejestruj(
                parent_model,
                ad,
                przed,
                None,
                pk=pk,
                opis=_opis_dyscypliny(parent_model),
                autor=autor,
            )
            przebuduj_prace_autora_po_udanej_transakcji(
                autor_id=ad.autor_id, rok=ad.rok
            )
        return ops

    # Update fields
    ops = _update_autor_dyscyplina_fields(
        ad,
        dyscyplina_xlsx,
        subdyscyplina_xlsx,
        procent_dyscypliny,
        procent_subdyscypliny,
        wymiar_etatu,
    )

    # Update author type
    rodzaj_ops, rodzaj_autora_zmieniony = _update_rodzaj_autora(
        ad, jest_w_n_xlsx, jest_badawczy_xlsx
    )
    ops.extend(rodzaj_ops)

    # Save changes if any
    if ops:
        if parent_model.zapisz_zmiany_do_bazy:
            ad.zatrudnienie_od = zatrudnienie_od
            ad.zatrudnienie_do = zatrudnienie_do
            ad.save()
            zarejestruj(
                parent_model,
                ad,
                przed,
                migawka(ad),
                opis=_opis_dyscypliny(parent_model),
                autor=autor,
            )

            if rodzaj_autora_zmieniony:
                przebuduj_prace_autora_po_udanej_transakcji(
                    autor_id=ad.autor_id, rok=ad.rok
                )
    else:
        ops.append(KOMUNIKAT_BEZ_ZMIAN)

    return ops


def _update_autor_orcid(autor, orcid, parent_model):
    """
    Update author's ORCID if needed.
    Returns list of operation descriptions.
    """
    ops = []
    if autor.orcid is None and orcid:
        przed = migawka(autor, ["orcid"])
        autor.orcid = orcid
        ops.append(
            Operacja("Ustawiam ORCID. ", RodzajZmiany.ORCID, ("ORCID", None, orcid))
        )
        if parent_model.zapisz_zmiany_do_bazy:
            autor.save()
            zarejestruj(
                parent_model,
                autor,
                przed,
                migawka(autor, ["orcid"]),
                opis="ORCID autora",
                autor=autor,
            )
    return ops


def _domknij_statystyki(parent_model, statystyki):
    """Uzupełnia liczniki o to, co da się ustalić dopiero po całej pętli."""
    if parent_model.ignoruj_miejsce_pracy:
        # Walidacja ZATRUDNIENIE była wyłączona, więc licznik nie jest „zero" —
        # jest „nie mierzono". Zero sugerowałoby, że sprawdzono i nikt nie
        # odpadł. ``None`` przechodzi przez JSON, a szablon pokaże „n/d".
        statystyki["odrzuconych_zatrudnienie"] = None

    # Jedno ciężkie zapytanie (Autor_Dyscyplina × kiedykolwiek_zatrudnieni ×
    # Count prac) — raz, tutaj. Liczone przy renderowaniu listy kosztowałoby
    # tyle zapytań, ile importów na stronie.
    statystyki["do_odpiecia"] = parent_model.autorzy_niezmatchowani().count()

    return statystyki


def analyze_file_import_polon(fn, parent_model: ImportPlikuPolon, p):
    try:
        data = read_excel_or_csv_dataframe_guess_encoding(fn)
    except ValueError as e:
        # Handle file format errors gracefully
        error_msg = str(e)
        capture_exception(
            sys.exc_info(),
            extra={"context": "import_polon", "error_type": "file_format"},
        )
        WierszImportuPlikuPolon.objects.create(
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
            extra={"context": "import_polon", "error_type": "unexpected"},
        )
        WierszImportuPlikuPolon.objects.create(
            parent=parent_model,
            dane_z_xls={},
            nr_wiersza=0,
            rezultat=error_msg,
        )
        p.log(error_msg)
        raise

    return analyze_rows_import_polon(data.to_dict("records"), parent_model, p)


def _dopasuj_autora(row):
    """Autor dla wiersza: najpierw po identyfikatorze pracownika w POL-on
    (kolumna ``POLON_ID`` — tylko w imporcie z API POL-on), potem jak
    zawsze — ``matchuj_autora`` (ORCID, PBN, imię i nazwisko, tytuł)."""
    polon_id = row.get("POLON_ID")
    if polon_id:
        autor = Autor.objects.filter(polon_id=polon_id).first()
        if autor is not None:
            return autor
    return matchuj_autora(
        imiona=(
            (row.get("IMIE", "") or "") + " " + (row.get("DRUGIE", "") or "")
        ).strip(),
        nazwisko=row.get("NAZWISKO", ""),
        pbn_uid_id=row.get("IDETYFIKATOR_OSOBY_PBN")
        or row.get("IDENTYFIKATOR_OSOBY_PBN"),
        orcid=row.get("ORCID", "") or "",
        tytul_str=row.get(
            "STOPIEN_TYTUL_AKTUALNY_NA_DZIEN_WYGENEROWANIA_RAPORTU", None
        ),
    )


def _dane_wiersza(row, autor):
    """``(bledy, dane)`` — dane z wiersza do porównania z BPP; ``dane`` to
    argumenty :func:`_sync_autor_dyscyplina`. Błędy wstrzymują zmiany."""
    # Process disciplines
    bledy = []
    # Import z API: bez kompletu danych „nie ma dyscypliny” znaczy tylko
    # „nie wiemy” — błąd wstrzymuje wszystkie zmiany u tej osoby.
    if row.get("NIEPOBRANE"):
        bledy.append(
            f"Niepełne dane z POL-on (nie pobrano: {row['NIEPOBRANE']}) — "
            "nic nie zmieniam; pobierz dane z POL-on ponownie"
        )
    dyscyplina_naukowa_name, subdyscyplina_naukowa_name, jest_w_n_xlsx = (
        _process_disciplines_from_row(row)
    )
    jest_badawczy_xlsx = _determine_research_type(row)

    # Match disciplines to database objects
    dyscyplina_xlsx, subdyscyplina_xlsx = _match_disciplines(
        dyscyplina_naukowa_name, subdyscyplina_naukowa_name, bledy
    )

    # Calculate percentages
    procent_dyscypliny, procent_subdyscypliny = _calculate_discipline_percentages(
        row, dyscyplina_xlsx, bledy
    )

    # Process employment details
    wymiar_etatu = _process_wymiar_etatu(
        row,
        autor,
        bledy,
        # Przy niepełnych danych pusty etat to skutek pobrania — bez rady
        # „uzupełnij warunki w POL-on”.
        ma_dyscypline=not (row.get("NIEPOBRANE") or row.get("BRAK_WARUNKOW"))
        and bool(
            dyscyplina_naukowa_name or subdyscyplina_naukowa_name or jest_w_n_xlsx
        ),
    )
    zatrudnienie_od = _normalize_zatrudnienie_date(row.get("ZATRUDNIENIE_OD"))
    zatrudnienie_do = _normalize_zatrudnienie_date(row.get("ZATRUDNIENIE_DO"))

    # Handle author not found
    if autor is None:
        bledy.append("Nie udało się dopasować autora")

    return bledy, {
        "dyscyplina_xlsx": dyscyplina_xlsx,
        "subdyscyplina_xlsx": subdyscyplina_xlsx,
        "procent_dyscypliny": procent_dyscypliny,
        "procent_subdyscypliny": procent_subdyscypliny,
        "wymiar_etatu": wymiar_etatu,
        "zatrudnienie_od": zatrudnienie_od,
        "zatrudnienie_do": zatrudnienie_do,
        "jest_w_n_xlsx": jest_w_n_xlsx,
        "jest_badawczy_xlsx": jest_badawczy_xlsx,
    }


def _zmien_autora(parent_model, autor, row, nr_wiersza, dane, nr_importu=None):
    """Różnice między wierszem a BPP: ``(ops, zmieniono)``. Zapisuje je, gdy
    ``parent_model.zapisz_zmiany_do_bazy`` — wtedy zmiany (do cofnięcia)
    rejestruje na ``parent_model``: imporcie albo zapisie wybranych osób."""
    # Historia autora w adminie (LogEntry + wersja) — tylko gdy import
    # faktycznie zapisuje do bazy.
    historia = (
        zmiana_rekordu(None, autor, "")
        if parent_model.zapisz_zmiany_do_bazy
        else nullcontext(SimpleNamespace())
    )
    with historia as zmiana:
        # Sync author discipline data
        ops = _sync_autor_dyscyplina(autor, parent_model, **dane)

        # Update ORCID if needed
        orcid_ops = _update_autor_orcid(autor, row.get("ORCID", "") or "", parent_model)
        ops.extend(orcid_ops)

        # Klasyfikujemy po STRUKTURZE ``ops``, nie po sklejonym
        # ``rezultat``. Parsowanie tekstu dałoby tu błąd: operacja ORCID
        # doklejana jest PO sentinelu, więc wiersz zmieniający wyłącznie
        # ORCID ma ``rezultat`` zaczynający się od „W BPP jest
        # identycznie…", choć jest zmianą.
        zmieniono = any(op not in KOMUNIKATY_BEZ_ZMIAN for op in ops)
        zmiana.pomin = not zmieniono
        zrodlo = (
            "z API POL-on"
            if parent_model.zrodlo == parent_model.Zrodlo.API
            else "POLON"
        )
        zmiana.komentarz = (
            f"Import {zrodlo} nr {nr_importu or parent_model.pk} (rok {parent_model.rok}, "
            f"wiersz {nr_wiersza}): {', '.join(ops)}"
        )
    return ops, zmieniono


def _ocen_uproszczone(row, autor, parent_model):
    """``(stan, rezultat)`` dla osoby, która ma w POL-on tylko uproszczone
    warunki zatrudnienia, a import ma takie pomijać; ``None`` — zwykła ścieżka.

    Pomijamy także osoby bez autora w BPP, zanim „ukryj niedopasowanych” je
    schowa: w zakładce „Pominięci” ma być widać wszystkich."""
    if (
        not parent_model.pomin_uproszczone
        or not row.get("UPROSZCZONE_WARUNKI")
        or row.get("NIEPOBRANE")
    ):
        return None
    gdzie = []
    if "tak" in (row.get("OSWIADCZENIE_O_DYSCYPLINACH"), row.get("OSWIADCZENIE_N")):
        gdzie.append("oświadczenie w POL-on")
    if (
        autor is not None
        and autor.autor_dyscyplina_set.filter(rok=parent_model.rok).exists()
    ):
        gdzie.append(f"wpis w BPP za {parent_model.rok}")
    if gdzie:
        return Stan.SPRAWDZ, KOMUNIKAT_UPROSZCZONE_Z_DYSCYPLINA.format(
            gdzie=", ".join(gdzie)
        )
    return Stan.POMINIETY, KOMUNIKAT_UPROSZCZONE


def analyze_rows_import_polon(records, parent_model: ImportPlikuPolon, p):
    """Rdzeń importu: wiersze w formacie raportu XLSX z POL-on (z pliku albo
    zbudowane z danych API POL-on, patrz :mod:`polon_api.import_dyscyplin`)."""
    total = len(records)

    # Liczniki do ``result_context`` — pokazywane na liście importów. Część z
    # nich (ile wierszy miał plik, ilu autorów przepadło po cichu) NIE JEST
    # odtwarzalna z bazy po zakończeniu importu, bo wiersze niedopasowane przy
    # ``ukryj_niezmatchowanych_autorow`` w ogóle nie trafiają do
    # ``WierszImportuPlikuPolon`` — stąd liczenie w locie, a nie zapytaniem.
    statystyki = dict.fromkeys(KLUCZE_PARTYCJI, 0)
    statystyki["wierszy_w_pliku"] = total
    statystyki["dopasowanych"] = 0

    # ``p.track`` aktualizuje pasek postępu (throttlowany) i sprawdza anulowanie
    # przed każdym wierszem — zastępuje ręczne ``send_progress`` z każdej gałęzi.
    for n_row, row in p.track(
        list(enumerate(records)), total=total, label="Import POLON"
    ):
        # Validate employment - skip if invalid (unless ignored)
        if not parent_model.ignoruj_miejsce_pracy:
            zatrudnienie = row.get("ZATRUDNIENIE", "")
            is_valid_employment, _ = validate_zatrudnienie_starts_with_university(
                zatrudnienie, uczelnia=parent_model.uczelnia
            )
            if not is_valid_employment:
                WierszImportuPlikuPolon.objects.create(
                    parent=parent_model,
                    dane_z_xls=row,
                    nr_wiersza=n_row + 1,
                    autor=None,
                    dyscyplina_naukowa=None,
                    subdyscyplina_naukowa=None,
                    rezultat=_komunikat_odrzucenia_zatrudnienia(
                        zatrudnienie, parent_model.uczelnia
                    ),
                    stan=Stan.POMINIETY,
                )
                statystyki["odrzuconych_zatrudnienie"] += 1
                continue

        # Match author
        autor = _dopasuj_autora(row)

        # Multi-hosted guard: nie dotykaj autora zatrudnionego w innej uczelni.
        # matchuj_autora dopasowuje globalnie, więc mógł trafić autora obcej
        # uczelni — jego danych (dyscypliny, rodzaj, ORCID) nie wolno modyfikować
        # przy imporcie dla naszej uczelni.
        if autor_z_innej_uczelni(autor, parent_model.uczelnia):
            WierszImportuPlikuPolon.objects.create(
                parent=parent_model,
                dane_z_xls=row,
                nr_wiersza=n_row + 1,
                autor=autor,
                dyscyplina_naukowa=None,
                subdyscyplina_naukowa=None,
                rezultat=(
                    f"REKORD ZIGNOROWANY: Dopasowany autor ({autor}) jest "
                    f"zatrudniony w innej uczelni niż uczelnia importu "
                    f"('{parent_model.uczelnia.nazwa}') — pominięto, aby nie "
                    f"modyfikować danych obcej uczelni."
                ),
                stan=Stan.POMINIETY,
            )
            statystyki["odrzuconych_obca_uczelnia"] += 1
            continue

        uproszczone = _ocen_uproszczone(row, autor, parent_model)
        if uproszczone is not None:
            stan, rezultat = uproszczone
            WierszImportuPlikuPolon.objects.create(
                parent=parent_model,
                dane_z_xls=row,
                nr_wiersza=n_row + 1,
                autor=autor,
                rezultat=rezultat,
                stan=stan,
            )
            statystyki["dopasowanych"] += int(autor is not None)
            statystyki["uproszczonych" if stan == Stan.POMINIETY else "z_bledem"] += 1
            continue

        # Skip unmatched authors if configured
        if autor is None and parent_model.ukryj_niezmatchowanych_autorow:
            statystyki["ukrytych_niedopasowanych"] += 1
            continue

        # Licznik ORTOGONALNY do partycji — przecina koszyki ``z_bledem``,
        # ``ze_zmianami`` i ``bez_zmian``, więc NIE sumuje się z nimi. Liczymy
        # go dopiero tutaj, po guardzie obcej uczelni: „dopasowany" znaczy
        # „rozpoznany jako NASZ autor", a nie „gdziekolwiek trafiony".
        statystyki["dopasowanych"] += int(autor is not None)

        bledy, dane = _dane_wiersza(row, autor)

        # Generate result
        stan, zmiany, rodzaje_zmian = Stan.SPRAWDZ, [], []
        if bledy:
            rezultat = ". ".join(bledy)
            statystyki["z_bledem"] += 1
        elif row.get("BRAK_WARUNKOW"):
            # Bez warunków nie znamy etatu ani grupy stanowisk, a pusta grupa
            # zmieniłaby rodzaj autora z B na Z — nie ruszamy niczego.
            stan, rezultat = Stan.POMINIETY, KOMUNIKAT_BRAK_WARUNKOW
            statystyki["bez_warunkow"] += 1
        else:
            ops, zmieniono = _zmien_autora(parent_model, autor, row, n_row + 1, dane)
            statystyki["ze_zmianami" if zmieniono else "bez_zmian"] += 1

            rezultat = ", ".join(ops)
            stan, zmiany, rodzaje_zmian = _klasyfikuj(ops)

        # Create result record
        WierszImportuPlikuPolon.objects.create(
            parent=parent_model,
            dane_z_xls=row,
            nr_wiersza=n_row + 1,
            autor=autor,
            dyscyplina_naukowa=dane["dyscyplina_xlsx"],
            subdyscyplina_naukowa=dane["subdyscyplina_xlsx"],
            rezultat=rezultat,
            stan=stan,
            zmiany=zmiany,
            rodzaje_zmian=rodzaje_zmian,
        )

    return {"statystyki": _domknij_statystyki(parent_model, statystyki)}
