"""„Cofnij ten import” — dyscypliny, nieobecności i autorzy z API POL-on."""

import uuid
from decimal import Decimal

import pytest
from django.contrib.admin.models import LogEntry
from django.urls import reverse
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import (
    Autor,
    Autor_Absencja,
    Autor_Dyscyplina,
    Autor_Jednostka,
    Grupa_Pracownicza,
    Tytul,
    Wymiar_Etatu,
)
from import_polon import cofanie
from import_polon.models import ImportPlikuAbsencji, ImportPlikuPolon, ZmianaZImportu
from polon_api.models import ImportAutorowPolon, PolonRekord, RodzajDanych

from .atrapy import szczegoly_pracownika
from .test_import_nieobecnosci import nieobecnosci

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")
ROK = 2025
W = ZmianaZImportu.Wynik


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


def _rekord(polaczenie, ident="e1", lata=None, nazwisko="Nowak", **kw):
    teraz = timezone.now()
    szczegoly = szczegoly_pracownika(**kw)
    if lata is not None:
        szczegoly["nieobecnosci"] = nieobecnosci(lata)
    return PolonRekord.objects.create(
        uczelnia=polaczenie.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator=ident,
        dane={"employeeId": ident, "name": "Jan", "surname": nazwisko},
        szczegoly=szczegoly,
        szczegoly_pobrano=teraz,
        pierwsze_pobranie=teraz,
        ostatnie_pobranie=teraz,
    )


def _bez_oswiadczen(polaczenie):
    """Pracownik e1 bez oświadczeń w POL-on (import usunie jego wpis
    dyscypliny) + niedopasowany e9 z oświadczeniami (bez nich import za ten
    rok odmówiłby pracy)."""
    r = _rekord(polaczenie, n=False)
    r.szczegoly["oswiadczenia_dyscypliny"]["myInstDisciplineStatement"][
        "disciplineStatements"
    ] = []
    r.save()
    _rekord(polaczenie, "e9", nazwisko="Nieznany", orcid=None)


def _uruchom(imp):
    imp.run(MockProgress(imp))
    imp.refresh_from_db()
    assert imp.finished_successfully, imp.traceback
    return imp


def _nieobecnosci(polaczenie, owner):
    return _uruchom(
        ImportPlikuAbsencji.objects.create(
            owner=owner,
            uczelnia=polaczenie.uczelnia,
            zrodlo=ImportPlikuAbsencji.Zrodlo.API,
            zapisz_zmiany_do_bazy=True,
        )
    )


def _dyscypliny(polaczenie, owner):
    return _uruchom(
        baker.make(
            ImportPlikuPolon,
            owner=owner,
            uczelnia=polaczenie.uczelnia,
            zrodlo=ImportPlikuPolon.Zrodlo.API,
            rok=ROK,
            ignoruj_miejsce_pracy=True,
            ukryj_niezmatchowanych_autorow=False,
            zapisz_zmiany_do_bazy=True,
        )
    )


# --- nieobecności -----------------------------------------------------------


@pytest.mark.django_db
def test_cofniecie_nieobecnosci_przywraca_stan_sprzed_importu(polaczenie, admin_user):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    autor.autor_absencja_set.create(rok=2023, ile_dni=10)
    _rekord(polaczenie, lata={2023: 30, 2024: 120})
    imp = _nieobecnosci(polaczenie, admin_user)
    assert imp.mozna_cofnac

    plan = cofanie.plan(imp)
    assert [p.do_przywrocenia for p in plan] == [True, True]

    cofanie.cofnij(imp, admin_user, "test")
    assert dict(autor.autor_absencja_set.values_list("rok", "ile_dni")) == {2023: 10}
    assert not imp.mozna_cofnac
    assert imp.cofniecie["przywrocono"] == 2
    assert imp.cofniecie["kto"] == admin_user
    # Cofnięcie widać w historii autora.
    assert LogEntry.objects.filter(
        object_id=str(autor.pk), change_message__startswith="Cofnięcie importu"
    ).exists()


@pytest.mark.django_db
def test_recznie_zmieniona_nieobecnosc_to_konflikt(polaczenie, admin_user):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    autor.autor_absencja_set.create(rok=2023, ile_dni=10)
    _rekord(polaczenie, lata={2023: 30, 2024: 120})
    imp = _nieobecnosci(polaczenie, admin_user)

    # Po imporcie ktoś poprawia ręcznie rok 2023, a 2024 usuwa.
    Autor_Absencja.objects.filter(autor=autor, rok=2023).update(ile_dni=45)
    Autor_Absencja.objects.filter(autor=autor, rok=2024).delete()

    plan = {p.zmiana.opis: p for p in cofanie.plan(imp)}
    assert "teraz „45”" in plan["nieobecności za 2023"].konflikt
    assert plan["nieobecności za 2024"].konflikt == "rekord usunięto po imporcie"

    pozycje = cofanie.cofnij(imp, admin_user, "test")
    assert all(p.konflikt for p in pozycje)
    # Ręczna zmiana zostaje.
    assert dict(autor.autor_absencja_set.values_list("rok", "ile_dni")) == {2023: 45}
    assert set(imp.zmiany_z_importu.values_list("wynik_cofniecia", flat=True)) == {
        W.KONFLIKT
    }


# --- dyscypliny -------------------------------------------------------------


@pytest.mark.django_db
def test_cofniecie_dyscyplin_usuwa_utworzone_i_przywraca_zmienione(
    polaczenie,
    admin_user,
    dyscyplina1,
    dyscyplina2,
    dyscyplina3,
    rodzaj_autora_n,
    rodzaj_autora_b,
    rodzaj_autora_z,
):
    nowy = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    stary = baker.make(Autor, imiona="Adam", nazwisko="Kowalski", polon_id="e2")
    ad = Autor_Dyscyplina.objects.create(
        autor=stary,
        rok=ROK,
        dyscyplina_naukowa=dyscyplina3,
        procent_dyscypliny=Decimal("100.00"),
        rodzaj_autora=rodzaj_autora_z,
        wymiar_etatu=Decimal("0.50"),
    )
    _rekord(polaczenie)
    _rekord(polaczenie, "e2", orcid=None)

    imp = _dyscypliny(polaczenie, admin_user)
    ad.refresh_from_db()
    assert ad.dyscyplina_naukowa == dyscyplina1
    assert ad.rodzaj_autora.skrot == "N"
    assert Autor_Dyscyplina.objects.filter(autor=nowy, rok=ROK).exists()

    pozycje = cofanie.cofnij(imp, admin_user, "test")
    assert all(p.do_przywrocenia for p in pozycje)
    assert not Autor_Dyscyplina.objects.filter(autor=nowy, rok=ROK).exists()
    ad.refresh_from_db()
    assert ad.dyscyplina_naukowa == dyscyplina3
    assert ad.subdyscyplina_naukowa is None
    assert ad.procent_dyscypliny == Decimal("100.00")
    assert ad.wymiar_etatu == Decimal("0.50")
    assert ad.rodzaj_autora == rodzaj_autora_z


@pytest.mark.django_db
def test_cofniecie_odtwarza_usuniety_wpis_dyscypliny(
    polaczenie, admin_user, dyscyplina1, rodzaj_autora_n, rodzaj_autora_z
):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    ad = Autor_Dyscyplina.objects.create(
        autor=autor,
        rok=ROK,
        dyscyplina_naukowa=dyscyplina1,
        procent_dyscypliny=Decimal("100.00"),
        rodzaj_autora=rodzaj_autora_z,
        wymiar_etatu=Decimal("1.00"),
    )
    # W POL-on brak oświadczeń — import usuwa wpis.
    _bez_oswiadczen(polaczenie)
    imp = _dyscypliny(polaczenie, admin_user)
    assert not Autor_Dyscyplina.objects.filter(pk=ad.pk).exists()

    cofanie.cofnij(imp, admin_user, "test")
    odtworzony = Autor_Dyscyplina.objects.get(pk=ad.pk)
    assert odtworzony.dyscyplina_naukowa == dyscyplina1
    assert odtworzony.rodzaj_autora == rodzaj_autora_z


@pytest.mark.django_db
def test_nowy_wpis_w_miejscu_usunietego_to_konflikt(
    polaczenie, admin_user, dyscyplina1, dyscyplina2, rodzaj_autora_z
):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    Autor_Dyscyplina.objects.create(
        autor=autor,
        rok=ROK,
        dyscyplina_naukowa=dyscyplina1,
        rodzaj_autora=rodzaj_autora_z,
    )
    _bez_oswiadczen(polaczenie)
    imp = _dyscypliny(polaczenie, admin_user)
    Autor_Dyscyplina.objects.create(
        autor=autor,
        rok=ROK,
        dyscyplina_naukowa=dyscyplina2,
        rodzaj_autora=rodzaj_autora_z,
    )

    pozycje = {p.zmiana.opis: p for p in cofanie.cofnij(imp, admin_user, "test")}
    assert "nowy wpis" in pozycje[f"dyscypliny za {ROK}"].konflikt
    assert pozycje["ORCID autora"].do_przywrocenia
    assert Autor_Dyscyplina.objects.get(autor=autor).dyscyplina_naukowa == (dyscyplina2)


@pytest.mark.django_db
def test_ponowny_zapis_tego_samego_importu_cofa_sie_w_calosci(
    polaczenie, admin_user, dyscyplina1, dyscyplina2, rodzaj_autora_n
):
    """Dwa przebiegi zapisu (np. „Ponów” na zapisanym imporcie) — zmiany
    tego samego rekordu cofamy od ostatniej."""
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    _rekord(polaczenie)
    imp = _dyscypliny(polaczenie, admin_user)
    Autor_Dyscyplina.objects.filter(autor=autor).delete()
    # Kasowanie ręczne między przebiegami → pierwsza zmiana to konflikt.
    imp.on_restart()
    _uruchom(imp)

    pozycje = cofanie.cofnij(imp, admin_user, "test")
    assert [(p.zmiana.opis, bool(p.konflikt)) for p in pozycje] == [
        (f"dyscypliny za {ROK}", False),
        ("ORCID autora", False),
        (f"dyscypliny za {ROK}", True),
    ]
    assert not Autor_Dyscyplina.objects.filter(autor=autor).exists()


# --- autorzy ----------------------------------------------------------------


@pytest.mark.django_db
def test_cofniecie_importu_autorow(polaczenie, admin_user, jednostka):
    grupa = Grupa_Pracownicza.objects.get_or_create(
        nazwa="pracownik badawczo-dydaktyczny"
    )[0]
    etat = Wymiar_Etatu.objects.get_or_create(nazwa="pełny etat")[0]
    tytul = Tytul.objects.get_or_create(
        skrot="dr hab.", defaults={"nazwa": "doktor habilitowany"}
    )[0]
    jednostka.skupia_pracownikow = True
    jednostka.uczelnia = polaczenie.uczelnia
    jednostka.save()
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", tytul=None, orcid=None)
    aj = Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    _rekord(polaczenie)

    imp = _uruchom(
        ImportAutorowPolon.objects.create(
            owner=admin_user, uczelnia=polaczenie.uczelnia, zapisz_zmiany_do_bazy=True
        )
    )
    autor.refresh_from_db()
    aj.refresh_from_db()
    assert (autor.polon_id, autor.tytul, aj.grupa_pracownicza, aj.wymiar_etatu) == (
        "e1",
        tytul,
        grupa,
        etat,
    )

    # Po imporcie ktoś ręcznie zmienia ORCID — tego cofnięcie nie ruszy,
    # pozostałe pola autora i zatrudnienia wracają.
    Autor.objects.filter(pk=autor.pk).update(orcid="0000-0001-5109-3700")
    plan = {p.zmiana.opis: p for p in cofanie.plan(imp)}
    assert "ORCID" in plan["dane autora"].konflikt

    cofanie.cofnij(imp, admin_user, "test")
    autor.refresh_from_db()
    aj.refresh_from_db()
    # Konflikt dotyczy całej zmiany autora — nic z niej nie nadpisujemy.
    assert autor.orcid == "0000-0001-5109-3700"
    assert autor.polon_id == "e1"
    assert aj.grupa_pracownicza is None
    assert aj.wymiar_etatu is None


# --- widoki -----------------------------------------------------------------


@pytest.mark.django_db
def test_ekran_cofniecia_pokazuje_plan_i_cofa(admin_client, admin_user, polaczenie):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    _rekord(polaczenie, lata={2024: 120})
    imp = _nieobecnosci(polaczenie, admin_user)

    wyniki = reverse("import_polon:importplikuabsencji-results", args=[imp.pk])
    assert "Cofnij ten import" in admin_client.get(wyniki).content.decode()

    url = imp.url_cofniecia
    tresc = admin_client.get(url).content.decode()
    assert "Tak, cofnij ten import" in tresc
    assert "nieobecności za 2024" in tresc
    assert "usunę wpis" in tresc

    res = admin_client.post(url)
    assert res.status_code == 302
    assert not autor.autor_absencja_set.exists()
    tresc = admin_client.get(url).content.decode()
    assert "Import cofnięto" in tresc
    assert "Tak, cofnij ten import" not in tresc

    # Drugi POST niczego już nie robi.
    autor.autor_absencja_set.create(rok=2024, ile_dni=1)
    admin_client.post(url)
    assert autor.autor_absencja_set.get().ile_dni == 1


@pytest.mark.django_db
def test_cofnac_moze_tylko_wlasciciel(
    client, django_user_model, admin_user, polaczenie
):
    baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    _rekord(polaczenie, lata={2024: 120})
    imp = _nieobecnosci(polaczenie, admin_user)
    inny = django_user_model.objects.create_superuser("inny", "inny@example.com", "x")
    client.force_login(inny)
    assert client.post(imp.url_cofniecia).status_code == 404
    assert Autor_Absencja.objects.exists()

    autorow = ImportAutorowPolon.objects.create(
        owner=admin_user, uczelnia=polaczenie.uczelnia
    )
    assert client.get(autorow.url_cofniecia).status_code == 403


@pytest.mark.django_db
def test_podgladu_nie_da_sie_cofnac(admin_client, admin_user, polaczenie):
    _rekord(polaczenie, lata={2024: 120})
    baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    imp = _uruchom(
        ImportPlikuAbsencji.objects.create(
            owner=admin_user,
            uczelnia=polaczenie.uczelnia,
            zrodlo=ImportPlikuAbsencji.Zrodlo.API,
        )
    )
    assert not imp.mozna_cofnac
    assert (
        "nie ma zmian do cofnięcia"
        in admin_client.get(imp.url_cofniecia).content.decode()
    )
