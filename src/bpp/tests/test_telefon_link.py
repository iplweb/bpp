"""Klikalne numery telefonów (``tel:``) na stronach autora i jednostki."""

from datetime import date

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka
from bpp.models.fields import OpcjaWyswietlaniaField
from bpp.templatetags.telefon import adres_tel, telefon_link


@pytest.mark.parametrize(
    "numer,adres",
    [
        ("+48 81 448 60 01", "tel:+48814486001"),
        ("81 448 60 02 wew. 12", "tel:814486002;ext=12"),
        ("(81) 448-60-03 w. 7", "tel:814486003;ext=7"),
        ("0048 81 448 60 04", "tel:+48814486004"),
        ("81 448 60 05 ext. 300", "tel:814486005;ext=300"),
        ("brak", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_adres_tel(numer, adres):
    assert adres_tel(numer) == adres


def test_telefon_link_escapuje_i_bez_cyfr_zwraca_tekst():
    assert telefon_link("brak") == "brak"
    html = telefon_link("81 448 60 00 <b>")
    assert 'href="tel:814486000"' in html
    assert "&lt;b&gt;" in html


@pytest.mark.django_db
def test_strona_autora_telefony_klikalne(client, uczelnia, jednostka):
    uczelnia.pokazuj_telefony = OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
    uczelnia.save(update_fields=["pokazuj_telefony"])
    autor = baker.make(Autor, nazwisko="Dzwoniący", telefon="+48 81 448 60 01")
    Autor_Jednostka.objects.create(
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=date(2020, 1, 1),
        telefon="81 448 60 02 wew. 12",
    )

    tresc = client.get(reverse("bpp:browse_autor", args=(autor.slug,))).content
    tresc = tresc.decode()

    assert 'href="tel:+48814486001"' in tresc
    assert 'href="tel:814486002;ext=12"' in tresc


@pytest.mark.django_db
def test_strona_jednostki_telefon_klikalny(client, uczelnia, jednostka):
    jednostka.telefon = "81 448 60 00"
    jednostka.save(update_fields=["telefon"])

    res = client.get(reverse("bpp:browse_jednostka", args=(jednostka.slug,)))

    assert 'href="tel:814486000"' in res.content.decode()
