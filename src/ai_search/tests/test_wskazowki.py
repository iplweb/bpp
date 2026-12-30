"""Katalog stron BPP i wskazówka: adresy i dostęp dopisuje BPP, nie model."""

import re

import pytest
from django.contrib.auth.models import Group
from django.test import RequestFactory
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from ai_search import wskazowki
from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models.fields import OpcjaWyswietlaniaField


@pytest.fixture
def zadanie(django_user_model, uczelnia):
    def _zadanie(**pola):
        request = RequestFactory().get("/")
        request.user = baker.make(django_user_model, is_staff=True, **pola)
        request.user.groups.add(
            Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0]
        )
        return request

    return _zadanie


@pytest.mark.parametrize("strona", wskazowki.STRONY.values(), ids=lambda s: s.klucz)
def test_strona_katalogu_ma_dzialajacy_adres(strona):
    """Literówka w nazwie adresu wyszłaby dopiero u użytkownika."""
    if strona.url:
        assert strona.adres().startswith("/")
    assert strona.menu and strona.opis


def test_wskazowka_z_modelu_pomija_nieznane_strony():
    wskazowka = wskazowki.z_modelu(
        wskazowki.WskazowkaModelu(
            tekst="  Ranking  jest tu.\n\n ",
            strony=["ranking_autorow", "zmyslona", "ranking_autorow"],
        )
    )
    assert wskazowka.tekst == "Ranking jest tu."
    assert wskazowka.strony == ["ranking_autorow"]


def test_pusta_wskazowka_nie_jest_odpowiedzia():
    assert wskazowki.z_modelu(wskazowki.WskazowkaModelu(tekst="  \n ")) is None


def test_tekst_wskazowki_ma_limit():
    tekst = wskazowki.czysty_tekst("a" * 5000)
    assert len(tekst) == wskazowki.MAKS_TEKST


@pytest.mark.django_db
def test_dostepna_strona_dostaje_adres_i_droge_w_menu(zadanie):
    dane = {"tekst": "Tam.", "strony": ["ranking_autorow"]}
    [strona] = wskazowki.do_pokazania(dane, zadanie(is_superuser=True))["strony"]
    assert strona["adres"] == reverse("bpp:ranking_autorow_formularz")
    assert "ranking autorów" in str(strona["menu"])
    assert not strona["niedostepna"]


@pytest.mark.django_db
def test_strona_wylaczona_przez_uczelnie_jest_bez_adresu(zadanie, uczelnia):
    """„Nigdy” wyłącza ranking także superużytkownikowi: link by nie zadziałał."""
    uczelnia.pokazuj_ranking_autorow = OpcjaWyswietlaniaField.POKAZUJ_NIGDY
    uczelnia.save()
    dane = {"tekst": "Tam.", "strony": ["ranking_autorow"]}
    [strona] = wskazowki.do_pokazania(dane, zadanie(is_superuser=True))["strony"]
    assert strona["adres"] == ""
    assert strona["niedostepna"]


@pytest.mark.django_db
def test_redaktor_bez_uprawnienia_nie_dostaje_adresu_edycji(zadanie):
    dane = {"tekst": "Tam.", "strony": ["jednostki_edycja", "szukaj_precyzyjnie"]}
    jednostki, szukaj = wskazowki.do_pokazania(dane, zadanie())["strony"]
    assert jednostki["niedostepna"] and not jednostki["adres"]
    assert szukaj["adres"] and not szukaj["niedostepna"]


def test_bez_zadania_strony_sa_bez_oceny_dostepu():
    """Transkrypt w panelu administratora: nie wiemy, kto pytał."""
    dane = {"tekst": "Tam.", "strony": ["ranking_autorow", "usunieta_z_katalogu"]}
    [strona] = wskazowki.do_pokazania(dane)["strony"]
    assert strona["adres"] == "" and not strona["niedostepna"]


def test_warunek_daje_gotowe_tabele():
    dane = {"tekst": "Liczby:", "warunek": "rok >= 2021"}
    suma, krzyzowa = wskazowki.do_pokazania(dane)["tabele"]
    assert "postac=table" in suma["adres"] and "query=rok+%3E%3D+2021" in suma["adres"]
    assert "pivot_row=charakter_formalny" in krzyzowa["adres"]
    assert "pivot_col=koszyk_pk" in krzyzowa["adres"]


def test_przyklady_w_prompcie_uzywaja_istniejacych_kluczy():
    prompt = wskazowki.opis_dla_modelu()
    przyklady = prompt.split("STRONY BPP:")[0]
    for lista in re.findall(r'wskazowka = \{.*?"strony": \[(.*?)\]', przyklady):
        for klucz in re.findall(r'"(\w+)"', lista):
            assert klucz in wskazowki.STRONY, klucz
    for klucz in wskazowki.STRONY:
        assert f"- {klucz}: " in prompt


def test_prompt_nie_zalezy_od_jezyka_interfejsu():
    """Tytuły stron są tłumaczone: bez tego angielski interfejs dawałby inny
    prompt, czyli drugi wpis w cache dostawcy."""
    po_polsku = wskazowki.opis_dla_modelu()
    with translation.override("en"):
        assert wskazowki.opis_dla_modelu() == po_polsku


def test_strona_dokumentacji_wpisana_jako_strona_bpp_zostaje_linkiem():
    wskazowka = wskazowki.z_modelu(
        wskazowki.WskazowkaModelu(
            tekst="Tam.",
            strony=["redaktor/duplikaty", "ranking_autorow", "zmyslona/strona"],
        )
    )
    assert wskazowka.strony == ["ranking_autorow"]
    [zrodlo] = wskazowka.zrodla
    assert zrodlo["adres"] == "https://iplweb.github.io/bpp/redaktor/duplikaty/"
    assert "Duplikaty" in zrodlo["tytul"]
