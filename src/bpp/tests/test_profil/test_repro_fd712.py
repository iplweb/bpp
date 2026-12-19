"""FD#712: szerokości ⅓ i ⅔ w układzie podstrony autora.

Wcześniej sekcja mogła mieć tylko całą szerokość albo połowę. Teraz także
„⅓” i „⅔”; kolejne sekcje węższe od całej wypełniają pas (⅓+⅔, ⅔+⅓,
⅓+⅓+⅓), a niepełny pas rozciąga się proporcjonalnie na całą szerokość.
"""

import json
import re

import pytest
from model_bakery import baker

from bpp.admin.widgets.uklad_profilu import EdytorUkladuWidget
from bpp.models import Autor
from bpp.profil_autora import (
    KLUCZ_AFILIACJA,
    KLUCZ_WIZYTOWKA,
    SZEROKOSC_CALA,
    SZEROKOSC_DWIE_TRZECIE,
    SZEROKOSC_POL,
    SZEROKOSC_TRZECIA,
    waliduj_uklad,
    zloz_pasy,
)


def _s(klucz, szerokosc, **kw):
    return {"klucz": klucz, "szerokosc": szerokosc, **kw}


def _uklad(pasy):
    return [[(s["klucz"], s["kolumny"]) for s in pas] for pas in pasy]


# --- walidacja -----------------------------------------------------------------


@pytest.mark.parametrize("szerokosc", [SZEROKOSC_TRZECIA, SZEROKOSC_DWIE_TRZECIE])
def test_waliduj_zachowuje_nowe_szerokosci(szerokosc):
    out = waliduj_uklad([{"klucz": KLUCZ_AFILIACJA, "szerokosc": szerokosc}])
    assert out[0]["szerokosc"] == szerokosc


def test_waliduj_nieznana_szerokosc_nadal_wraca_do_domyslnej():
    out = waliduj_uklad([{"klucz": KLUCZ_AFILIACJA, "szerokosc": "ćwierć"}])
    assert out[0]["szerokosc"] == SZEROKOSC_POL


# --- składanie pasów -------------------------------------------------------------


def test_trzecia_i_dwie_trzecie_w_jednym_pasie():
    pasy = zloz_pasy([_s("a", SZEROKOSC_TRZECIA), _s("b", SZEROKOSC_DWIE_TRZECIE)])
    assert _uklad(pasy) == [[("a", 4), ("b", 8)]]


def test_dwie_trzecie_i_trzecia_w_jednym_pasie():
    pasy = zloz_pasy([_s("a", SZEROKOSC_DWIE_TRZECIE), _s("b", SZEROKOSC_TRZECIA)])
    assert _uklad(pasy) == [[("a", 8), ("b", 4)]]


def test_trzy_trzecie_w_jednym_pasie():
    pasy = zloz_pasy([_s(k, SZEROKOSC_TRZECIA) for k in "abc"])
    assert _uklad(pasy) == [[("a", 4), ("b", 4), ("c", 4)]]


def test_sekcja_ktora_sie_nie_miesci_zaczyna_nowy_pas():
    # ⅔ + ½ > cały pas → ⅔ zostaje sama (rozciągnięta), ½ zaczyna nowy pas
    pasy = zloz_pasy(
        [
            _s("a", SZEROKOSC_DWIE_TRZECIE),
            _s("b", SZEROKOSC_POL),
            _s("c", SZEROKOSC_POL),
        ]
    )
    assert _uklad(pasy) == [[("a", 12)], [("b", 6), ("c", 6)]]


def test_niepelny_pas_rozciaga_sie_proporcjonalnie():
    # ⅓ + ⅓, a potem sekcja na całą szerokość → dwie połowy
    pasy = zloz_pasy(
        [
            _s("a", SZEROKOSC_TRZECIA),
            _s("b", SZEROKOSC_TRZECIA),
            _s("c", SZEROKOSC_CALA),
        ]
    )
    assert _uklad(pasy) == [[("a", 6), ("b", 6)], [("c", 12)]]


def test_niepelny_pas_trzecia_i_pol():
    pasy = zloz_pasy([_s("a", SZEROKOSC_TRZECIA), _s("b", SZEROKOSC_POL)])
    assert _uklad(pasy) == [[("a", 5), ("b", 7)]]


def test_elastyczna_wypelnia_reszte_pasu_po_trzeciej():
    pasy = zloz_pasy(
        [
            _s("afiliacja", SZEROKOSC_TRZECIA),
            _s("wykresy", SZEROKOSC_CALA, elastyczna=True),
        ]
    )
    assert _uklad(pasy) == [[("afiliacja", 4), ("wykresy", 8)]]


def test_stare_zachowanie_pol_bez_zmian():
    pasy = zloz_pasy(
        [
            _s("a", SZEROKOSC_POL),
            _s("b", SZEROKOSC_POL),
            _s("c", SZEROKOSC_POL),
            _s("d", SZEROKOSC_CALA),
        ]
    )
    assert _uklad(pasy) == [[("a", 6), ("b", 6)], [("c", 12)], [("d", 12)]]


# --- edytor w adminie ------------------------------------------------------------


@pytest.mark.django_db
def test_edytor_oferuje_trzecia_i_dwie_trzecie():
    html = EdytorUkladuWidget().render(
        "uklad_profilu_autora",
        json.dumps([{"klucz": KLUCZ_AFILIACJA, "szerokosc": SZEROKOSC_TRZECIA}]),
    )
    m = re.search(
        rf'<select class="uklad-szerokosc-select" data-klucz="{KLUCZ_AFILIACJA}">'
        r"(.*?)</select>",
        html,
        re.S,
    )
    assert m
    assert f'value="{SZEROKOSC_DWIE_TRZECIE}"' in m.group(1)
    assert re.search(rf'value="{SZEROKOSC_TRZECIA}"\s+selected', m.group(1))


# --- podstrona autora --------------------------------------------------------------


def _cela(tresc, klucz):
    m = re.search(
        r'<div class="cell (large-\d+) (autor-page__pas-cela[^"]*)"'
        rf'\s+data-sekcja="{re.escape(klucz)}">',
        tresc,
    )
    assert m, f"brak sekcji {klucz} na stronie"
    return m.group(1), m.group(2)


@pytest.mark.django_db
def test_strona_autora_dwie_trzecie_i_trzecia(client, uczelnia):
    uczelnia.uklad_profilu_autora = [
        {"klucz": KLUCZ_WIZYTOWKA, "szerokosc": SZEROKOSC_DWIE_TRZECIE},
        {"klucz": KLUCZ_AFILIACJA, "szerokosc": SZEROKOSC_TRZECIA},
    ]
    uczelnia.save()

    autor = baker.make(Autor, biogram="Tekst biogramu", biogram_format="md")
    tresc = client.get(autor.get_absolute_url()).content.decode()

    klasa, cela = _cela(tresc, "wizytowka")
    assert klasa == "large-8"
    assert "--polowka" not in cela
    klasa, cela = _cela(tresc, "afiliacja")
    assert klasa == "large-4"
    assert "--polowka" in cela
    # w tym samym pasie
    miedzy = tresc[
        tresc.index('data-sekcja="wizytowka"') : tresc.index('data-sekcja="afiliacja"')
    ]
    assert 'autor-page__pas"' not in miedzy
