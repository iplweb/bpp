"""Fikstury testów z „trującymi” danymi (patrz docs/deweloper/ochrona-przed-xss.md)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from denorm import denorms
from django.utils import timezone
from model_bakery import baker
from taggit.models import Tag

from bpp.models import (
    Autor,
    Dyscyplina_Naukowa,
    Jednostka,
    Konferencja,
    Rekord,
    Seria_Wydawnicza,
    Tytul,
    Uczelnia,
    Wydawca,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Zwarte,
    Zrodlo,
)
from integration_tests.xss.ladunki import Tracker, ladunek, ladunek_url


@dataclass
class TrujaceDane:
    uczelnia: Uczelnia
    wydzial: Jednostka
    jednostka: Jednostka
    autor: Autor
    drugi_autor: Autor
    zrodlo: Zrodlo
    wydawca: Wydawca
    dyscyplina: Dyscyplina_Naukowa
    konferencja: Konferencja
    seria: Seria_Wydawnicza
    tag: Tag
    ciagle: Wydawnictwo_Ciagle
    zwarte: Wydawnictwo_Zwarte
    # numer ładunku -> opis pola (do czytelnego raportu)
    pola: dict[int, str] = field(default_factory=dict)


def _zatruj(dane: TrujaceDane, numer: int, obiekt, pole: str, wartosc=None):
    """Ustawia pole przez ``QuerySet.update()`` — z pominięciem walidacji
    i sygnałów, jak stare rekordy i dane z importów."""
    wartosc = ladunek(numer) if wartosc is None else wartosc
    type(obiekt).objects.filter(pk=obiekt.pk).update(**{pole: wartosc})
    dane.pola[numer] = f"{type(obiekt).__name__}.{pole}"


@pytest.fixture
def trujace_dane(
    db,
    uczelnia,
    wydzial,
    jednostka,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    wydawca,
    dyscyplina1,
    tytuly,
    typy_odpowiedzialnosci,
) -> TrujaceDane:
    tytul = Tytul.objects.create(nazwa="tytuł trujący", skrot="tr.")
    autor = baker.make(
        Autor,
        nazwisko="Trujkowski",
        imiona="Jan",
        tytul=tytul,
        aktualna_jednostka=jednostka,
    )
    drugi_autor = baker.make(Autor, nazwisko="Trujkowski", imiona="Jan", tytul=None)
    konferencja = baker.make(Konferencja, nazwa="Konferencja trująca")
    seria = baker.make(Seria_Wydawnicza, nazwa="Seria trująca")
    zrodlo = wydawnictwo_ciagle.zrodlo

    wydawnictwo_ciagle.dodaj_autora(autor, jednostka, zapisany_jako="Trujkowski J.")
    wydawnictwo_ciagle.konferencja = konferencja
    wydawnictwo_ciagle.slowa_kluczowe.add("trucizna-tag")
    wydawnictwo_ciagle.save()
    wydawnictwo_zwarte.dodaj_autora(autor, jednostka)
    wydawnictwo_zwarte.wydawca = wydawca
    wydawnictwo_zwarte.seria_wydawnicza = seria
    wydawnictwo_zwarte.konferencja = konferencja
    wydawnictwo_zwarte.save()

    # Pola z dozwolonym HTML-em zapisujemy przez save(): sprawdzamy łańcuch
    # sanityzacja -> wyświetlenie.
    wydawnictwo_ciagle.tytul_oryginalny = ladunek(30) + " artykuł"
    wydawnictwo_ciagle.save()
    wydawnictwo_zwarte.tytul_oryginalny = ladunek(31) + " książka"
    wydawnictwo_zwarte.save()

    dane = TrujaceDane(
        uczelnia=uczelnia,
        wydzial=wydzial,
        jednostka=jednostka,
        autor=autor,
        drugi_autor=drugi_autor,
        zrodlo=zrodlo,
        wydawca=wydawca,
        dyscyplina=dyscyplina1,
        konferencja=konferencja,
        seria=seria,
        tag=Tag.objects.get(name="trucizna-tag"),
        ciagle=wydawnictwo_ciagle,
        zwarte=wydawnictwo_zwarte,
    )
    dane.pola[30] = "Wydawnictwo_Ciagle.tytul_oryginalny (save)"
    dane.pola[31] = "Wydawnictwo_Zwarte.tytul_oryginalny (save)"

    _zatruj(dane, 1, uczelnia, "nazwa")
    _zatruj(dane, 2, uczelnia, "skrot")
    _zatruj(dane, 3, wydzial, "nazwa")
    _zatruj(dane, 4, jednostka, "nazwa")
    _zatruj(dane, 5, jednostka, "skrot")
    _zatruj(dane, 6, autor, "nazwisko")
    _zatruj(dane, 7, autor, "imiona")
    _zatruj(dane, 8, autor, "poprzednie_nazwiska")
    _zatruj(dane, 9, autor, "pseudonim")
    _zatruj(dane, 10, autor, "www", ladunek_url(10))
    _zatruj(dane, 11, tytul, "skrot")
    _zatruj(dane, 12, drugi_autor, "nazwisko")
    _zatruj(dane, 13, zrodlo, "nazwa")
    _zatruj(dane, 14, zrodlo, "skrot")
    _zatruj(dane, 15, wydawca, "nazwa")
    _zatruj(dane, 16, dyscyplina1, "nazwa")
    _zatruj(dane, 17, konferencja, "nazwa")
    _zatruj(dane, 18, seria, "nazwa")
    _zatruj(dane, 19, dane.tag, "name")
    _zatruj(dane, 20, wydawnictwo_ciagle, "www", ladunek_url(20))
    _zatruj(dane, 21, wydawnictwo_zwarte, "public_www", ladunek_url(21))
    _zatruj(dane, 22, wydawnictwo_zwarte, "wydawca_opis")
    _zatruj(dane, 23, wydawnictwo_zwarte, "miejsce_i_rok")
    Wydawnictwo_Ciagle_Autor.objects.filter(
        rekord=wydawnictwo_ciagle, autor=autor
    ).update(zapisany_jako=ladunek(24))
    dane.pola[24] = "Wydawnictwo_Ciagle_Autor.zapisany_jako"

    denorms.flush()
    Rekord.objects.full_refresh()
    for obiekt in (
        uczelnia,
        wydzial,
        jednostka,
        autor,
        drugi_autor,
        zrodlo,
        wydawca,
        dyscyplina1,
        konferencja,
        seria,
        dane.tag,
        wydawnictwo_ciagle,
        wydawnictwo_zwarte,
    ):
        obiekt.refresh_from_db()
    return dane


@pytest.fixture
def trujacy_kandydat_duplikatu(trujace_dane):
    """Para autorów do deduplikatora (lista kandydatów)."""
    from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun

    scan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED, finished_at=timezone.now()
    )
    return DuplicateCandidate.objects.create(
        scan_run=scan,
        main_autor=trujace_dane.autor,
        duplicate_autor=trujace_dane.drugi_autor,
        confidence_score=85,
        confidence_percent=0.85,
        main_autor_name=str(trujace_dane.autor),
        duplicate_autor_name=str(trujace_dane.drugi_autor),
        scan_mode="pbn",
    )


@pytest.fixture
def trujace_udzialy_liczby_n(trujace_dane):
    """Wiersz liczby N z komentarzem zawierającym nazwę dyscypliny — tak jak
    składa go ``ewaluacja_liczba_n.utils``."""
    from ewaluacja_liczba_n.models import IloscUdzialowDlaAutoraZaCalosc

    return IloscUdzialowDlaAutoraZaCalosc.objects.create(
        autor=trujace_dane.autor,
        dyscyplina_naukowa=trujace_dane.dyscyplina,
        uczelnia=trujace_dane.uczelnia,
        ilosc_udzialow=Decimal("2"),
        ilosc_udzialow_monografie=Decimal("1"),
        komentarz=(
            "Lata z danymi: 2022, 2023<br>+1 slot (+0.5 monografie): "
            f"{trujace_dane.dyscyplina.nazwa} nie-raportowana"
        ),
    )


@pytest.fixture
def trujacy_doktorat(trujace_dane):
    """Praca doktorska autora z tytułem zapisanym z pominięciem sanityzacji
    (``QuerySet.update()`` — jak rekordy sprzed sanityzacji przy zapisie).
    Tytuł pokazuje sekcja „Stopnie naukowe” na stronie autora."""
    from bpp.models import Praca_Doktorska

    doktorat = baker.make(
        Praca_Doktorska,
        autor=trujace_dane.autor,
        jednostka=trujace_dane.jednostka,
        tytul_oryginalny="Doktorat trujący",
        rok=trujace_dane.ciagle.rok,
    )
    _zatruj(trujace_dane, 32, doktorat, "tytul_oryginalny")
    return doktorat


@pytest.fixture
def trujacy_wiersz_listy_ministerialnej(trujace_dane, admin_user):
    """Wiersz importu list ministerialnych ze źródłem, którego adres WWW to
    ``javascript:`` (szczegóły wiersza pokazują link do strony źródła)."""
    from import_list_ministerialnych.models import (
        ImportListMinisterialnych,
        WierszImportuListyMinisterialnej,
    )

    _zatruj(trujace_dane, 25, trujace_dane.zrodlo, "www", ladunek_url(25))
    trujace_dane.zrodlo.refresh_from_db()
    wiersz = baker.make(
        WierszImportuListyMinisterialnej,
        parent=baker.make(ImportListMinisterialnych, owner=admin_user),
        zrodlo=trujace_dane.zrodlo,
        nr_wiersza=1,
    )
    trujace_dane.wiersz_listy_ministerialnej = wiersz
    return wiersz


@pytest.fixture
def tracker(trujace_dane):
    """Fabryka trackera: ``tracker(page)`` przed pierwszą nawigacją."""

    def _tracker(page):
        return Tracker(page, trujace_dane.pola)

    return _tracker


@pytest.fixture
def raporty_domyslne(db):
    """Domyślne definicje nowych raportów (m.in. „raport-autorow”)."""
    from nowe_raporty.seeding import seed_default_reports

    seed_default_reports()
