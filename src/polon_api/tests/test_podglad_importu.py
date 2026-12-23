"""Strona wyników importu dyscyplin: zakładki, rodzaje zmian, osoby spoza POL-on."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Autor_Jednostka
from import_polon.core.import_polon import KLUCZE_PARTYCJI
from import_polon.models import ImportPlikuPolon, RodzajZmiany, WierszImportuPlikuPolon
from polon_api.models import PolonRekord, RodzajDanych

from .atrapy import szczegoly_pracownika

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")
ROK = 2025
Stan = WierszImportuPlikuPolon.Stan


@pytest.fixture
def slowniki(
    dyscyplina1, dyscyplina2, rodzaj_autora_n, rodzaj_autora_b, rodzaj_autora_z
):
    return dyscyplina1, dyscyplina2


@pytest.fixture
def osoba(polon_token):
    def zrob(ident, nazwisko, **kw):
        teraz = timezone.now()
        autor = baker.make(Autor, imiona="Jan", nazwisko=nazwisko, polon_id=ident)
        kw.setdefault("orcid", None)
        rekord = PolonRekord.objects.create(
            uczelnia=polon_token.uczelnia,
            instytucja_uuid=INSTYTUCJA,
            rodzaj=RodzajDanych.PRACOWNIK,
            identyfikator=ident,
            dane={"employeeId": ident, "name": "Jan", "surname": nazwisko},
            szczegoly=szczegoly_pracownika(**kw),
            szczegoly_pobrano=teraz,
            pierwsze_pobranie=teraz,
            ostatnie_pobranie=teraz,
        )
        return autor, rekord

    return zrob


@pytest.fixture
def uruchom(polon_token, admin_user):
    def zrob(zapisz=False):
        imp = baker.make(
            ImportPlikuPolon,
            owner=admin_user,
            uczelnia=polon_token.uczelnia,
            zrodlo=ImportPlikuPolon.Zrodlo.API,
            rok=ROK,
            ignoruj_miejsce_pracy=True,
            ukryj_niezmatchowanych_autorow=False,
            zapisz_zmiany_do_bazy=zapisz,
        )
        imp.run(MockProgress(imp))
        imp.refresh_from_db()
        imp.finished_successfully = True
        imp.save(update_fields=["finished_successfully"])
        return imp

    return zrob


def _url(imp):
    return reverse("import_polon:importplikupolon-results", args=[imp.pk])


def _wpis(autor, dyscyplina, rodzaj, **kw):
    pola = {
        "wymiar_etatu": Decimal("1.00"),
        "procent_dyscypliny": Decimal("75.00"),
        **kw,
    }
    return Autor_Dyscyplina.objects.create(
        autor=autor,
        rok=ROK,
        dyscyplina_naukowa=dyscyplina,
        rodzaj_autora=rodzaj,
        **pola,
    )


@pytest.mark.django_db
def test_rodzaje_zmian_i_wartosci_przed_po(
    osoba, uruchom, slowniki, rodzaj_autora_n, rodzaj_autora_z
):
    d1, d2 = slowniki
    nowy, _ = osoba("e1", "Nowy")
    zmieniany, _ = osoba("e2", "Zmieniany", orcid="0000-0002-1825-0097")
    _wpis(
        zmieniany,
        d1,
        rodzaj_autora_z,
        subdyscyplina_naukowa=d2,
        procent_subdyscypliny=Decimal("25.00"),
        wymiar_etatu=Decimal("0.50"),
    )
    usuwany, _ = osoba("e3", "Usuwany")
    PolonRekord.objects.filter(identyfikator="e3").update(
        szczegoly={
            **szczegoly_pracownika(n=False, orcid=None),
            "oswiadczenia_dyscypliny": {},
        }
    )
    _wpis(usuwany, d1, rodzaj_autora_n)

    wiersze = {w.autor: w for w in uruchom().get_details_set()}

    assert wiersze[nowy].stan == Stan.ZMIANA
    assert wiersze[nowy].rodzaje_zmian == [RodzajZmiany.NOWY_WPIS]
    assert wiersze[nowy].zmiany[0]["przed"] == "brak"
    assert "rodzaj autora: N" in wiersze[nowy].zmiany[0]["po"]

    w = wiersze[zmieniany]
    assert w.rodzaje_zmian == ["etat", "rodzaj_autora", "orcid"]
    assert [(z["pole"], z["przed"], z["po"]) for z in w.zmiany] == [
        ("Wymiar etatu", "0.50", "1.00"),
        ("Rodzaj autora", "Z", "N"),
        ("ORCID", "brak", "0000-0002-1825-0097"),
    ]

    assert wiersze[usuwany].rodzaje_zmian == [RodzajZmiany.USUNIECIE]
    assert wiersze[usuwany].zmiany[0]["po"] == "brak"


@pytest.mark.django_db
@pytest.mark.parametrize("zapisz", [False, True])
def test_delegowany_bez_warunkow_zostaje_bez_zmian(
    zapisz, osoba, uruchom, slowniki, rodzaj_autora_b
):
    """Zatrudnienie trwa, warunki się skończyły: ani błąd, ani zmiana B → Z."""
    autor, rekord = osoba("e1", "Delegowany", n=False)
    rekord.szczegoly["warunki_zatrudnienia"] = {}
    rekord.save()
    _wpis(autor, slowniki[0], rodzaj_autora_b, wymiar_etatu=Decimal("0.75"))
    przed = Autor_Dyscyplina.objects.filter(autor=autor).values().get()

    imp = uruchom(zapisz)

    assert Autor_Dyscyplina.objects.filter(autor=autor).values().get() == przed
    w = imp.get_details_set().get()
    assert w.stan == Stan.POMINIETY
    assert "nic nie zmieniam" in w.rezultat
    s = imp.statystyki
    assert (s["bez_warunkow"], s["z_bledem"]) == (1, 0)
    assert sum(s[k] or 0 for k in KLUCZE_PARTYCJI) == s["wierszy_w_pliku"]


@pytest.mark.django_db
def test_uproszczone_warunki_bez_etatu_nadal_do_sprawdzenia(osoba, uruchom, slowniki):
    osoba("e1", "Uproszczony", licznik=None, mianownik=None)
    w = uruchom().get_details_set().get()
    assert w.stan == Stan.SPRAWDZ
    assert "Wymiar etatu" in w.rezultat


@pytest.mark.django_db
def test_zakladki_i_filtr_rodzaju(
    osoba, uruchom, slowniki, admin_client, rodzaj_autora_n
):
    d1, d2 = slowniki
    osoba("e1", "Nowacki")
    etat, _ = osoba("e2", "Etatowy")
    _wpis(
        etat,
        d2,
        rodzaj_autora_n,
        subdyscyplina_naukowa=d1,
        wymiar_etatu=Decimal("0.50"),
    )
    osoba("e3", "Bledny", licznik=None, mianownik=None)
    imp = uruchom()

    def nazwiska(**get):
        res = admin_client.get(_url(imp), get)
        assert res.status_code == 200
        return [w.dane_z_xls["NAZWISKO"] for w in res.context["object_list"]]

    assert nazwiska() == ["Etatowy", "Nowacki"]
    assert nazwiska(widok="zmiana", rodzaj="nowy_wpis") == ["Nowacki"]
    assert nazwiska(rodzaj=["nowy_wpis", "etat"]) == ["Etatowy", "Nowacki"]
    assert nazwiska(widok="sprawdz") == ["Bledny"]
    # Rodzaj zmiany nie dotyczy innych zakładek.
    assert nazwiska(widok="sprawdz", rodzaj="etat") == ["Bledny"]
    assert len(nazwiska(widok="wszystkie")) == 3

    html = admin_client.get(_url(imp)).content.decode()
    assert "nowy wpis (1)" in html
    assert "Do sprawdzenia (1)" in html
    assert "stan na dzień: <strong>31 grudnia 2025" in html


@pytest.mark.django_db
def test_filtr_dyscypliny_obejmuje_osoby_spoza_n(
    osoba, uruchom, slowniki, admin_client
):
    osoba("e1", "Dydaktyk", n=False)
    imp = uruchom()
    res = admin_client.get(_url(imp), {"dyscyplina": slowniki[0].nazwa})
    assert len(res.context["object_list"]) == 1


@pytest.mark.django_db
def test_osoby_spoza_polon_z_powodem(
    osoba, uruchom, slowniki, admin_client, jednostka, polon_token, rodzaj_autora_n
):
    jednostka.uczelnia = polon_token.uczelnia
    jednostka.skupia_pracownikow = True
    jednostka.save()
    osoba("e1", "Pracujacy")
    z_polon, _ = osoba(
        "e2", "Zpolonu", zatrudniony_do="2025-09-30", orcid="0000-0002-1825-0097"
    )
    z_polon.polon_id = None
    z_polon.orcid = "0000-0002-1825-0097"
    z_polon.save()
    z_bpp = baker.make(Autor, nazwisko="Zbpp", imiona="Jan")
    bez_szczegolow, rekord = osoba("e3", "Niepobrany")
    rekord.szczegoly, rekord.szczegoly_pobrano = {}, None
    rekord.save()
    for autor in (z_polon, z_bpp, bez_szczegolow):
        Autor_Jednostka.objects.create(
            autor=autor,
            jednostka=jednostka,
            rozpoczal_prace=date(2015, 1, 1),
            zakonczyl_prace=date(2025, 6, 30),
        )
        _wpis(autor, slowniki[0], rodzaj_autora_n)

    res = admin_client.get(_url(uruchom()), {"widok": "spoza"})

    opisy = {ad.autor_id: ad.zatrudnienie_opis for ad in res.context["spoza_importu"]}
    assert opisy[z_polon.pk] == "POL-on: zatrudnienie od 2015-10-01 do 2025-09-30"
    assert "w BPP zatrudnienie do 2025-06-30" in opisy[z_bpp.pk]
    assert "nie pobrano danych o zatrudnieniu" in opisy[bez_szczegolow.pk]
    assert "Import niczego u nich nie zmienia" in res.content.decode()


@pytest.mark.django_db
def test_import_sprzed_stanow_ma_tylko_wszystkie(admin_client, admin_user):
    imp = baker.make(
        ImportPlikuPolon, owner=admin_user, rok=ROK, finished_successfully=True
    )
    baker.make(
        WierszImportuPlikuPolon,
        parent=imp,
        dane_z_xls={"NAZWISKO": "Dawny", "IMIE": "Jan"},
        nr_wiersza=1,
        rezultat="Zmieniam wymiar etatu z 1 na 2",
    )
    res = admin_client.get(_url(imp))
    assert len(res.context["object_list"]) == 1
    assert [z["etykieta"] for z in res.context["zakladki"]][0] == "Wszystkie"
    assert "Zmieniam wymiar etatu" in res.content.decode()
