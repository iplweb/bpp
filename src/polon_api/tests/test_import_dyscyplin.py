"""Import dyscyplin z danych API POL-on przez rdzeń importu POLON (XLSX)."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina
from import_polon.models import ImportPlikuPolon
from polon_api import pracownik
from polon_api.import_dyscyplin import wiersz_xlsx
from polon_api.models import PolonRekord, RodzajDanych

from .atrapy import szczegoly_pracownika

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")
ROK = 2025


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


def _rekord(polaczenie, ident="e1", dane=None, **kw):
    teraz = timezone.now()
    return PolonRekord.objects.create(
        uczelnia=polaczenie.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator=ident,
        dane=dane or {"employeeId": ident, "name": "Jan", "surname": "Nowak"},
        szczegoly=szczegoly_pracownika(**kw),
        szczegoly_pobrano=teraz,
        pierwsze_pobranie=teraz,
        ostatnie_pobranie=teraz,
    )


def test_udzial_procentowy_na_dzien():
    sz = szczegoly_pracownika()
    assert pracownik.dyscypliny_na_dzien(sz, date(2023, 12, 31)).procent1 == 60
    assert pracownik.dyscypliny_na_dzien(sz, date(2025, 12, 31)).procent1 == 75
    assert pracownik.dyscypliny_na_dzien(sz, date(2018, 12, 31)).dyscyplina1 is None


def test_warunki_zatrudnienia_na_dzien():
    w = pracownik.warunki_na_dzien(
        szczegoly_pracownika(licznik=1, mianownik=2, grupa="grupa badawcza"),
        date(2025, 6, 1),
    )
    assert w.wymiar_etatu == Decimal("0.50")
    assert w.grupa_stanowisk == "Pracownik badawczy"
    assert w.grupa_etykieta == "grupa badawcza"


@pytest.mark.django_db
def test_wiersz_jak_w_raporcie_xlsx(polaczenie):
    wiersz = wiersz_xlsx(_rekord(polaczenie), date(2025, 12, 31), "Instytucja")
    assert wiersz["POLON_ID"] == "e1"
    assert wiersz["OSWIADCZENIE_N"] == "tak"
    # Kolejność N wg oświadczenia o dyscyplinach (udział dotyczy pierwszej).
    assert wiersz["DYSCYPLINA_N"] == "memetyka stosowana"
    assert wiersz["DYSCYPLINA_N_KOLEJNA"] == "druga dyscyplina"
    assert wiersz["PROCENTOWY_UDZIAL_PIERWSZA_DYSCYPLINA"] == 75
    assert wiersz["WIELKOSC_ETATU_PREZENTACJA_DZIESIETNA"] == "1.00"
    assert wiersz["GRUPA_STANOWISK"] == "Pracownik badawczo-dydaktyczny"
    assert wiersz["ZATRUDNIENIE_OD"] == "2015-10-01"
    assert wiersz["ORCID"] == "0000-0002-1825-0097"


@pytest.mark.django_db
def test_niezatrudniony_na_dzien_pominiety(polaczenie):
    r = _rekord(polaczenie, zatrudniony_od="2015-10-01", zatrudniony_do="2020-09-30")
    assert wiersz_xlsx(r, date(2025, 12, 31)) is None


def _import(polaczenie, owner, zapisz):
    imp = baker.make(
        ImportPlikuPolon,
        owner=owner,
        uczelnia=polaczenie.uczelnia,
        zrodlo=ImportPlikuPolon.Zrodlo.API,
        rok=ROK,
        ignoruj_miejsce_pracy=True,
        ukryj_niezmatchowanych_autorow=False,
        zapisz_zmiany_do_bazy=zapisz,
    )
    imp.run(MockProgress(imp))
    return imp


@pytest.mark.django_db
def test_podglad_i_zapis_dyscyplin_z_api(
    polaczenie,
    admin_user,
    dyscyplina1,
    dyscyplina2,
    rodzaj_autora_n,
    rodzaj_autora_b,
    rodzaj_autora_z,
):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    _rekord(polaczenie)
    _rekord(
        polaczenie,
        "e2",
        dane={"employeeId": "e2", "name": "Nikt", "surname": "Nieznany"},
        orcid=None,
    )

    podglad = _import(polaczenie, admin_user, zapisz=False)
    assert podglad.nazwa_pliku == "API POL-on"
    assert podglad.finished_successfully or podglad.traceback is None
    wiersze = {w.dane_z_xls["POLON_ID"]: w for w in podglad.get_details_set()}
    assert wiersze["e1"].autor == autor
    assert "utworzono" in wiersze["e1"].rezultat
    assert wiersze["e2"].autor is None
    assert not Autor_Dyscyplina.objects.exists()

    _import(polaczenie, admin_user, zapisz=True)
    ad = Autor_Dyscyplina.objects.get(autor=autor, rok=ROK)
    assert ad.dyscyplina_naukowa == dyscyplina1
    assert ad.subdyscyplina_naukowa == dyscyplina2
    assert ad.procent_dyscypliny == Decimal("75.00")
    assert ad.procent_subdyscypliny == Decimal("25.00")
    assert ad.wymiar_etatu == Decimal("1.00")
    assert ad.rodzaj_autora.skrot == "N"

    # Idempotentnie: drugi zapis nic nie zmienia.
    ponownie = _import(polaczenie, admin_user, zapisz=True)
    w = ponownie.get_details_set().get(autor=autor)
    assert w.rezultat.startswith("W BPP jest identycznie")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "klucze",
    [
        ("oswiadczenia_dyscypliny", "oswiadczenia_n"),
        ("oswiadczenia_n",),
        ("warunki_zatrudnienia",),
        ("warunki_zatrudnienia_archiwalne",),
        ("zatrudnienia",),
    ],
)
@pytest.mark.parametrize("z_bledem", [True, False])
def test_niepelne_pobranie_nie_zmienia_dyscyplin(
    klucze,
    z_bledem,
    polaczenie,
    admin_user,
    dyscyplina1,
    dyscyplina2,
    rodzaj_autora_n,
    rodzaj_autora_b,
    rodzaj_autora_z,
):
    """„Nie pobrano” to nie „nie ma”: wpis w BPP zostaje bez zmian.

    ``z_bledem=False``: po pierwszym braku uprawnień pobieranie pomija dany
    rodzaj szczegółów u kolejnych osób, bez wpisu w ``_bledy``."""
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    # Druga osoba ma komplet danych — import za ten rok w ogóle rusza.
    _rekord(
        polaczenie,
        "e2",
        dane={"employeeId": "e2", "name": "Nikt", "surname": "Nieznany"},
        orcid=None,
    )
    rekord = _rekord(polaczenie)
    _import(polaczenie, admin_user, zapisz=True)
    przed = Autor_Dyscyplina.objects.filter(autor=autor).values().get()
    assert przed["rodzaj_autora_id"] == rodzaj_autora_n.pk

    for klucz in klucze:
        del rekord.szczegoly[klucz]
    if z_bledem:
        rekord.szczegoly["_bledy"] = dict.fromkeys(klucze, "HTTP 403")
    rekord.save()
    imp = _import(polaczenie, admin_user, zapisz=True)

    assert Autor_Dyscyplina.objects.filter(autor=autor).values().get() == przed
    w = imp.get_details_set().get(autor=autor)
    assert "Niepełne dane z POL-on" in w.rezultat
    # Osoba jest w wynikach, więc nie trafia na listę „nie ma w POL-on”.
    assert not imp.autorzy_niezmatchowani().filter(autor=autor).exists()


@pytest.mark.django_db
def test_kompletne_dane_bez_oswiadczen_nadal_usuwaja_wpis(
    polaczenie,
    admin_user,
    dyscyplina1,
    dyscyplina2,
    rodzaj_autora_n,
    rodzaj_autora_b,
    rodzaj_autora_z,
):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    _rekord(
        polaczenie,
        "e2",
        dane={"employeeId": "e2", "name": "Nikt", "surname": "Nieznany"},
        orcid=None,
    )
    rekord = _rekord(polaczenie)
    _import(polaczenie, admin_user, zapisz=True)
    rekord.szczegoly["oswiadczenia_dyscypliny"] = {}
    rekord.szczegoly["oswiadczenia_n"] = {}
    rekord.save()
    _import(polaczenie, admin_user, zapisz=True)
    assert not Autor_Dyscyplina.objects.filter(autor=autor).exists()


@pytest.mark.django_db
def test_brak_archiwum_nie_szkodzi_gdy_sa_biezace_dane(polaczenie):
    rekord = _rekord(polaczenie)
    for klucz in list(rekord.szczegoly):
        if klucz.endswith("_archiwalne") and not klucz.startswith("warunki"):
            del rekord.szczegoly[klucz]
    assert "NIEPOBRANE" not in wiersz_xlsx(rekord, date(2025, 12, 31))


@pytest.mark.django_db
def test_pusta_odpowiedz_to_nie_brak_oswiadczenia(polaczenie):
    rekord = _rekord(polaczenie)
    rekord.szczegoly["oswiadczenia_n"] = None
    wiersz = wiersz_xlsx(rekord, date(2025, 12, 31))
    assert wiersz["NIEPOBRANE"] == "oświadczenia o zaliczeniu do liczby N"


@pytest.mark.django_db
def test_spoza_n_bez_archiwum_oswiadczen_n_to_niepelne_dane(polaczenie):
    rekord = _rekord(polaczenie, n=False)
    assert "NIEPOBRANE" not in wiersz_xlsx(rekord, date(2025, 12, 31))
    del rekord.szczegoly["oswiadczenia_n_archiwalne"]
    assert "NIEPOBRANE" in wiersz_xlsx(rekord, date(2025, 12, 31))
