"""Lżejszy formularz jednostki w adminie.

- jednostka nadrzędna (w formularzu i w wierszach „powiązań jednostka-rodzic”)
  wybierana przez autocomplete zamiast listy wszystkich jednostek,
- pracownicy: domyślnie tylko bieżące zatrudnienia, pełna lista po
  ``?zatrudnienia=wszystkie``,
- lista funkcji w wierszach pracowników renderowana raz na formset.
"""

import datetime
import re

import pytest
from django import forms
from django.urls import reverse
from model_bakery import baker

from bpp.admin.jednostka import GotoweOpcjeSelect
from bpp.models import Autor, Autor_Jednostka, Funkcja_Autora
from bpp.models.jednostka import Jednostka_Rodzic

DAWNO = datetime.date(2020, 12, 31)


def _url(jednostka, **parametry):
    url = reverse("admin:bpp_jednostka_change", args=(jednostka.pk,))
    if parametry:
        url += "?" + "&".join(f"{k}={v}" for k, v in parametry.items())
    return url


def _formularz(res):
    return [f for f in res.forms.values() if f.id == "jednostka_form"][0]


def _prefiks(form, fragment):
    return [
        k[: -len("-TOTAL_FORMS")]
        for k in form.fields
        if k.endswith("-TOTAL_FORMS") and fragment in k
    ][0]


def _select(html, nazwa):
    m = re.search(
        rf'<select[^>]*name="{re.escape(nazwa)}"[^>]*>(.*?)</select>', html, re.S
    )
    assert m, nazwa
    return m.group(0), m.group(1)


@pytest.fixture
def pracownicy(jednostka):
    funkcja = baker.make(Funkcja_Autora, nazwa="zz test kierownik", skrot="zzk.")
    biezacy = Autor_Jednostka.objects.create(
        autor=baker.make(Autor, nazwisko="Bieżący", imiona="Jan"),
        jednostka=jednostka,
        funkcja=funkcja,
    )
    byly = Autor_Jednostka.objects.create(
        autor=baker.make(Autor, nazwisko="Były", imiona="Adam"),
        jednostka=jednostka,
        rozpoczal_prace=datetime.date(2010, 1, 1),
        zakonczyl_prace=DAWNO,
    )
    return biezacy, byly, funkcja


@pytest.mark.django_db
def test_jednostka_nadrzedna_przez_autocomplete(
    admin_client, jednostka, druga_jednostka
):
    html = admin_client.get(_url(jednostka)).content.decode()

    for nazwa in ("parent", "jednostka_rodzic_set-0-parent"):
        znacznik, opcje = _select(html, nazwa)
        assert "bpp/jednostka-autocomplete/" in znacznik
        # Lista nie zawiera wszystkich jednostek — tylko (ewentualnie) wybraną.
        assert druga_jednostka.nazwa not in opcje


@pytest.mark.django_db
def test_jednostka_nadrzedna_zapis_i_walidacja_potomka(
    admin_app, jednostka, jednostka_podrzedna, druga_jednostka
):
    # Potomek jako rodzic — MPTTAdminForm dalej odrzuca (pętla w drzewie).
    form = _formularz(admin_app.get(_url(jednostka)))
    form["parent"].force_value(jednostka_podrzedna.pk)
    res = form.submit(expect_errors=True)
    assert res.status_code == 200
    jednostka.refresh_from_db()
    assert jednostka.parent_id != jednostka_podrzedna.pk

    # Zwykła zmiana rodzica przechodzi.
    form = _formularz(admin_app.get(_url(jednostka)))
    form["parent"].force_value(druga_jednostka.pk)
    res = form.submit()
    assert res.status_code == 302
    jednostka.refresh_from_db()
    assert jednostka.parent_id == druga_jednostka.pk


@pytest.mark.django_db
def test_powiazanie_jednostka_rodzic_zapis(admin_app, jednostka, druga_jednostka):
    form = _formularz(admin_app.get(_url(jednostka)))
    prefiks = _prefiks(form, "jednostka_rodzic")
    form[f"{prefiks}-0-parent"].force_value(druga_jednostka.pk)
    form[f"{prefiks}-0-od"] = "2020-01-01"

    res = form.submit()

    assert res.status_code == 302
    assert Jednostka_Rodzic.objects.filter(
        jednostka=jednostka, parent=druga_jednostka
    ).exists()


@pytest.mark.django_db
def test_domyslnie_tylko_biezace_zatrudnienia(admin_client, jednostka, pracownicy):
    biezacy, byly, _ = pracownicy

    res = admin_client.get(_url(jednostka))
    html = res.content.decode()
    assert "Bieżący" in html
    assert "Były" not in html
    assert "Pokazano bieżące zatrudnienia (1)" in html
    assert "?zatrudnienia=wszystkie" in html
    assert "także zakończone (2)" in html

    res = admin_client.get(_url(jednostka, zatrudnienia="wszystkie"))
    html = res.content.decode()
    assert "Bieżący" in html
    assert "Były" in html
    assert "Pokazano wszystkie zatrudnienia (2)" in html
    assert "Pokaż tylko bieżące (1)" in html


@pytest.mark.django_db
def test_zapis_przy_biezacych_nie_rusza_zakonczonych(admin_app, jednostka, pracownicy):
    biezacy, byly, _ = pracownicy
    inna = baker.make(Funkcja_Autora, nazwa="zz test adiunkt", skrot="zza.")

    form = _formularz(admin_app.get(_url(jednostka)))
    prefiks = _prefiks(form, "autor_jednostka")
    assert form[f"{prefiks}-INITIAL_FORMS"].value == "1"
    form[f"{prefiks}-0-funkcja"] = str(inna.pk)

    res = form.submit()

    assert res.status_code == 302
    biezacy.refresh_from_db()
    byly.refresh_from_db()
    assert biezacy.funkcja == inna
    assert byly.zakonczyl_prace == DAWNO
    assert Autor_Jednostka.objects.filter(jednostka=jednostka).count() == 2


@pytest.mark.django_db
def test_zapis_przy_wszystkich_zatrudnieniach(admin_app, jednostka, pracownicy):
    biezacy, byly, _ = pracownicy

    form = _formularz(admin_app.get(_url(jednostka, zatrudnienia="wszystkie")))
    prefiks = _prefiks(form, "autor_jednostka")
    assert form[f"{prefiks}-INITIAL_FORMS"].value == "2"
    for i in range(2):
        if form[f"{prefiks}-{i}-id"].value == str(byly.pk):
            form[f"{prefiks}-{i}-zakonczyl_prace"] = "2021-06-30"

    # Formularz wysyłany pod ten sam adres (z parametrem) — formset widzi
    # te same wiersze co przy wyświetleniu.
    res = form.submit()

    assert res.status_code == 302
    byly.refresh_from_db()
    assert byly.zakonczyl_prace == datetime.date(2021, 6, 30)


@pytest.mark.django_db
def test_formularz_dodawania_jednostki(admin_client):
    res = admin_client.get(reverse("admin:bpp_jednostka_add"))
    assert res.status_code == 200
    assert "zatrudnienia-przelacznik" not in res.content.decode()


def _opcje(html):
    return re.findall(r'<option value="([^"]*)"( selected)?>(.*?)</option>', html)


@pytest.mark.django_db
@pytest.mark.parametrize("wybrana", [None, "", "a&b"])
def test_gotowe_opcje_jak_zwykly_select(wybrana):
    choices = [("", "---------"), ("1", "zwykła"), ("a&b", "<b>znaki</b> & co")]
    attrs = {"id": "id_x", "required": True, "data-context": "available-source"}

    zwykly = forms.Select(choices=choices).render("x", wybrana, attrs)
    szybki = GotoweOpcjeSelect(choices=choices)
    szybki.gotowe_opcje = GotoweOpcjeSelect.przygotuj_opcje(choices)
    gotowy = szybki.render("x", wybrana, attrs)

    assert _opcje(gotowy) == _opcje(zwykly)
    assert len(_opcje(gotowy)) == 3
    for atrybut in ('name="x"', 'id="id_x"', "required", 'data-context="'):
        assert atrybut in gotowy
    assert "<b>" not in gotowy


def test_gotowe_opcje_bez_przygotowania_to_zwykly_select():
    choices = [("", "---------"), ("1", "jeden")]
    assert GotoweOpcjeSelect(choices=choices).render("x", "1") == forms.Select(
        choices=choices
    ).render("x", "1")


@pytest.mark.django_db
def test_jednostka_bez_pracownikow_tylko_zakonczeni(admin_client, jednostka):
    baker.make(
        Autor_Jednostka,
        autor=baker.make(Autor),
        jednostka=jednostka,
        rozpoczal_prace=datetime.date(2010, 1, 1),
        zakonczyl_prace=DAWNO,
    )
    html = admin_client.get(_url(jednostka)).content.decode()
    assert "Pokazano bieżące zatrudnienia (0)" in html
    assert "także zakończone (1)" in html


@pytest.mark.django_db
def test_nakladanie_z_ukrytym_zakonczonym_okresem_to_blad(admin_app, jednostka):
    """Zakończony okres nie jest w formularzu, ale sprawdzanie nakładania
    okresów i tak bierze go z bazy."""
    autor = baker.make(Autor, nazwisko="Okresowy", imiona="Jan")
    Autor_Jednostka.objects.create(
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=datetime.date(2010, 1, 1),
        zakonczyl_prace=DAWNO,
    )
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=jednostka, rozpoczal_prace=datetime.date(2022, 1, 1)
    )

    form = _formularz(admin_app.get(_url(jednostka)))
    prefiks = _prefiks(form, "autor_jednostka")
    assert form[f"{prefiks}-INITIAL_FORMS"].value == "1"
    form[f"{prefiks}-0-rozpoczal_prace"] = "2015-01-01"

    res = form.submit(expect_errors=True)

    assert res.status_code == 200
    assert "nakładają się" in res.text
