"""FD 669: tytuł naukowy przy nazwisku w wersji angielskiej — część przed
imieniem i nazwiskiem („Prof.”) i część po nich („PhD, DSc”)."""

import pytest
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from bpp.models import Autor, Tytul


@pytest.fixture
def tytul():
    return baker.make(Tytul, nazwa="tytuł FD669", skrot="prof. dr hab. FD669")


@pytest.fixture
def autor(tytul):
    return baker.make(
        Autor, imiona="Jan", nazwisko="Kowalski", tytul=tytul, pseudonim=""
    )


def _ustaw(tytul, przed, po):
    tytul.skrot_en_przed = przed
    tytul.skrot_en_po = po
    tytul.save()


def _wspolautor(autor):
    return " ".join(
        render_to_string(
            "browse/autor_sekcje/_wspolautor_nazwa.html", {"a": autor}
        ).split()
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "przed,po,oczekiwany",
    [
        ("Prof.", "PhD, DSc", "Prof. Jan Kowalski, PhD, DSc"),
        ("", "PhD", "Jan Kowalski, PhD"),
        ("Prof.", "", "Prof. Jan Kowalski"),
        ("", "", "Jan Kowalski, prof. dr hab. FD669"),
    ],
)
def test_angielski_tytul_przed_i_po(autor, tytul, przed, po, oczekiwany):
    _ustaw(tytul, przed, po)
    with translation.override("en"):
        assert str(autor) == oczekiwany


@pytest.mark.django_db
def test_polski_bez_zmian(autor, tytul):
    _ustaw(tytul, "Prof.", "PhD, DSc")
    with translation.override("pl"):
        assert str(autor) == "Kowalski Jan, prof. dr hab. FD669"
        tresc = _wspolautor(autor)
    assert "Kowalski Jan" in tresc
    assert "prof. dr hab. FD669" in tresc
    assert "PhD" not in tresc


@pytest.mark.django_db
def test_autor_bez_tytulu(tytul):
    autor = baker.make(Autor, imiona="Anna", nazwisko="Nowak", tytul=None)
    with translation.override("en"):
        assert str(autor) == "Anna Nowak"
    with translation.override("pl"):
        assert str(autor) == "Nowak Anna"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "przed,po,nazwa,tytul_po",
    [
        ("Prof.", "PhD, DSc", "Prof. Jan Kowalski", "PhD, DSc"),
        ("", "PhD", "Jan Kowalski", "PhD"),
        ("Prof.", "", "Prof. Jan Kowalski", None),
        ("", "", "Jan Kowalski", "prof. dr hab. FD669"),
    ],
)
def test_lista_wspolautorow_po_angielsku(autor, tytul, przed, po, nazwa, tytul_po):
    _ustaw(tytul, przed, po)
    with translation.override("en"):
        tresc = _wspolautor(autor)
    assert f'wspolautor-nazwisko">{nazwa}</span>' in tresc
    if tytul_po:
        assert f'wspolautor-tytul">{tytul_po}</span>' in tresc
    else:
        assert "wspolautor-tytul" not in tresc


@pytest.mark.django_db
def test_naglowek_strony_autora(client, autor, tytul, uczelnia):
    _ustaw(tytul, "Prof.", "PhD, DSc")
    url = reverse("bpp:browse_autor", args=(autor.slug,))
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    tresc = client.get(url, follow=True).content.decode("utf-8")
    assert "Prof. Jan Kowalski, PhD, DSc</h1>" in tresc
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "pl"
    tresc = client.get(url, follow=True).content.decode("utf-8")
    assert "Kowalski Jan, prof. dr hab. FD669</h1>" in tresc


@pytest.mark.django_db
def test_dymek_autora(autor, tytul):
    from types import SimpleNamespace

    from bpp.templatetags.prace import opis_afiliacji_autora

    _ustaw(tytul, "Prof.", "PhD, DSc")
    wpis = SimpleNamespace(autor=autor, jednostka=None, dyscyplina_naukowa=None)
    with translation.override("en"):
        assert opis_afiliacji_autora(wpis)[0] == "Prof. Jan Kowalski, PhD, DSc"
    with translation.override("pl"):
        assert opis_afiliacji_autora(wpis)[0] == "prof. dr hab. FD669 Jan Kowalski"
