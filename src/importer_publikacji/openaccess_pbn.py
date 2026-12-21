"""Dane Open Access z bloku ``openAccess`` publikacji PBN (FD#722).

Wspólne dla kreatora importu (nowy rekord) i ekranu „Wzbogać z PBN”
(istniejący rekord). Licencję obsługuje osobno ``license_url`` (to samo
dopasowanie co dla CrossRef); tutaj są pozostałe pola: sposób udostępnienia,
wersja tekstu, czas udostępnienia, liczba miesięcy i data udostępnienia.

Słowniki dopasowujemy po ``skrot`` — tak samo jak import z PBN
(``pbn_integrator.importer.helpers.importuj_openaccess``) i eksport do PBN,
który wysyła ``skrot`` z powrotem.
"""

import datetime
import logging

from django.utils.translation import gettext_lazy

logger = logging.getLogger(__name__)

#: Klucz w ``FetchedPublication.extra`` i w danych sesji importu.
KLUCZ = "pbn_open_access"

#: Pole słownikowe rekordu BPP → klucz w bloku ``openAccess`` z PBN.
POLA_SLOWNIKOWE = {
    "openaccess_tryb_dostepu": "mode",
    "openaccess_wersja_tekstu": "textVersion",
    "openaccess_czas_publikacji": "releaseDateMode",
}

#: PBN zapisał kiedyś sam rok (np. ``"2025"``) jako sekundy od 1970 —
#: ``1970-01-01T00:33:45Z`` (ustalone przy FD#281). Takiej daty nie
#: proponujemy, redakcja uzupełni ją ręcznie.
DATA_ZEPSUTA_W_PBN = datetime.date(1970, 1, 1)

#: Pola daty udostępnienia — pełna data ALBO miesiąc i rok (FD#281).
POLA_DATY = (
    "openaccess_data_opublikowania",
    "openaccess_rok_udostepnienia",
    "openaccess_miesiac_udostepnienia",
)


def blok_open_access(obj: dict) -> dict | None:
    """Blok ``openAccess`` obiektu wersji publikacji PBN albo ``None``.

    Blok z samą licencją to też ``None`` — licencję niesie ``license_url``,
    a importer nie powinien wymieniać „danych Open Access” wśród pól
    uzupełnionych z PBN, gdy poza nią nic nie doszło."""
    blok = obj.get("openAccess")
    if not blok or not isinstance(blok, dict):
        return None
    if not any(v not in (None, "") for k, v in blok.items() if k != "license"):
        return None
    return blok


def _ma_pole(model, nazwa):
    return any(f.name == nazwa for f in model._meta.get_fields())


def znajdz_w_slowniku(model, pole, kod):
    """Pozycja słownika wskazywanego przez ``pole`` modelu dla kodu z PBN
    (np. ``OPEN_JOURNAL``) albo ``None``, gdy w słowniku BPP jej nie ma."""
    if not kod:
        return None
    slownik = model._meta.get_field(pole).related_model
    return slownik.objects.filter(skrot=kod).first()


def data_udostepnienia(oa: dict | None):
    """``(data, rok, miesiac)`` udostępnienia z bloku ``openAccess``.

    Pełna data (``releaseDate``) ma pierwszeństwo — wtedy rok i miesiąc są
    ``None``. Bez niej: miesiąc i rok (``releaseDateMonth``/``Year``).
    Sam rok (stare dane PBN) pomijamy — PBN odrzuca taki zapis, a BPP go nie
    przyjmuje (jak w imporcie z PBN). Nieznany miesiąc — też pomijamy."""
    from bpp.models.abstract.openaccess import (
        OPENACCESS_ROK_MAX_W_PRZOD,
        OPENACCESS_ROK_MIN,
    )
    from pbn_api.adapters.wydawnictwo import PBN_MIESIACE
    from pbn_api.daty import data_z_pbn

    if not oa:
        return None, None, None
    pelna = oa.get("releaseDate")
    if pelna:
        try:
            # FD#741: PBN podaje północ czasu polskiego w UTC
            # (``2025-12-19T23:00:00Z`` = 20 grudnia) — bez przeliczenia
            # strefy wychodził dzień wcześniej.
            data = data_z_pbn(pelna)
        except ValueError:
            logger.warning("Nieprawidłowa data udostępnienia OA z PBN: %r", pelna)
            return None, None, None
        if data == DATA_ZEPSUTA_W_PBN:
            logger.warning("Pomijam zepsutą datę udostępnienia OA z PBN: %r", pelna)
            return None, None, None
        return data, None, None
    rok, miesiac = oa.get("releaseDateYear"), oa.get("releaseDateMonth")
    if rok is None or not miesiac:
        return None, None, None
    try:
        rok, numer = int(rok), PBN_MIESIACE.index(miesiac) + 1
    except (TypeError, ValueError):
        logger.warning(
            "Nieznany miesiąc/rok udostępnienia OA z PBN: %r %r", miesiac, rok
        )
        return None, None, None
    # Ten sam zakres, co walidacja pola w modelu — zapis idzie z pominięciem
    # walidacji, więc rok spoza zakresu odrzucamy tutaj.
    rok_max = datetime.date.today().year + OPENACCESS_ROK_MAX_W_PRZOD
    if not OPENACCESS_ROK_MIN <= rok <= rok_max:
        logger.warning("Rok udostępnienia OA z PBN spoza zakresu: %r", rok)
        return None, None, None
    return None, rok, numer


def ilosc_miesiecy(oa: dict | None):
    """Liczba miesięcy od publikacji do udostępnienia (``months``) albo
    ``None``."""
    if not oa:
        return None
    wartosc = oa.get("months")
    if wartosc in (None, ""):
        return None
    try:
        wartosc = int(wartosc)
    except (TypeError, ValueError):
        logger.warning("Nieprawidłowa liczba miesięcy OA z PBN: %r", wartosc)
        return None
    return wartosc if wartosc >= 0 else None


def pola_rekordu(model, oa: dict | None) -> dict:
    """Wartości pól Open Access (bez licencji) dla nowego rekordu ``model``.

    Pomija pola, których model nie ma (patent), i wartości nieznane
    w słownikach BPP — rekord powstaje, a redaktor uzupełni pole ręcznie."""
    if not oa:
        return {}
    wynik = {}
    for pole, klucz in POLA_SLOWNIKOWE.items():
        if not _ma_pole(model, pole) or not oa.get(klucz):
            continue
        pozycja = znajdz_w_slowniku(model, pole, oa[klucz])
        if pozycja is None:
            logger.warning(
                "Brak w słowniku BPP wartości Open Access z PBN %s=%r",
                klucz,
                oa[klucz],
            )
            continue
        wynik[pole] = pozycja

    miesiace = ilosc_miesiecy(oa)
    if miesiace is not None and _ma_pole(model, "openaccess_ilosc_miesiecy"):
        wynik["openaccess_ilosc_miesiecy"] = miesiace

    data, rok, miesiac = data_udostepnienia(oa)
    if data is not None and _ma_pole(model, "openaccess_data_opublikowania"):
        wynik["openaccess_data_opublikowania"] = data
    elif rok is not None and _ma_pole(model, "openaccess_rok_udostepnienia"):
        wynik["openaccess_rok_udostepnienia"] = rok
        wynik["openaccess_miesiac_udostepnienia"] = miesiac
    return wynik


#: Etykiety pól w podglądzie kreatora importu.
ETYKIETY = {
    "openaccess_tryb_dostepu": gettext_lazy("Tryb dostępu"),
    "openaccess_wersja_tekstu": gettext_lazy("Wersja tekstu"),
    "openaccess_czas_publikacji": gettext_lazy("Czas udostępnienia"),
    "openaccess_ilosc_miesiecy": gettext_lazy("Ilość miesięcy"),
    "data": gettext_lazy("Data udostępnienia"),
}


def opis_dla_redaktora(model, oa: dict | None) -> list[dict]:
    """Dane Open Access z PBN do pokazania przed utworzeniem rekordu:
    ``[{"etykieta", "wartosc", "zapisane"}]``. ``zapisane=False`` — wartość
    z PBN nie trafi do rekordu (brak w słowniku BPP albo niepełna data)."""
    if not oa:
        return []
    pola = pola_rekordu(model, oa)
    wynik = []
    for pole, klucz in POLA_SLOWNIKOWE.items():
        if not oa.get(klucz) or not _ma_pole(model, pole):
            continue
        wynik.append(
            {
                "etykieta": ETYKIETY[pole],
                "wartosc": str(pola.get(pole) or oa[klucz]),
                "zapisane": pole in pola,
            }
        )
    if "openaccess_ilosc_miesiecy" in pola:
        wynik.append(
            {
                "etykieta": ETYKIETY["openaccess_ilosc_miesiecy"],
                "wartosc": str(pola["openaccess_ilosc_miesiecy"]),
                "zapisane": True,
            }
        )
    if "openaccess_data_opublikowania" in pola:
        data = pola["openaccess_data_opublikowania"].strftime("%d.%m.%Y")
        wynik.append({"etykieta": ETYKIETY["data"], "wartosc": data, "zapisane": True})
    elif "openaccess_rok_udostepnienia" in pola:
        miesiac = pola["openaccess_miesiac_udostepnienia"]
        rok = pola["openaccess_rok_udostepnienia"]
        wynik.append(
            {
                "etykieta": ETYKIETY["data"],
                "wartosc": f"{miesiac:02d}.{rok}",
                "zapisane": True,
            }
        )
    return wynik
