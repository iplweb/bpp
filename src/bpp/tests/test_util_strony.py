"""Rozbijanie pola „strony” na pierwszą i ostatnią stronę (metadane cytowań,
COinS). Przykłady z prawdziwych danych — wpisywanych ręcznie, w różnych
konwencjach."""

import pytest
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle
from bpp.util.strony import liczba_stron, rozbij_strony


@pytest.mark.parametrize(
    "strony,oczekiwane",
    [
        ("19-31", ("19", "31")),
        ("55–60", ("55", "60")),
        ("97—107", ("97", "107")),
        ("54 - 68", ("54", "68")),
        ("297--316", ("297", "316")),
        ("p.1-9", ("1", "9")),
        ("s. 433-435", ("433", "435")),
        ("pp. 12-15", ("12", "15")),
        ("254-272.", ("254", "272")),
        ("[1-16]", ("1", "16")),
        ("154[-160", ("154", "160")),
        ("181 195", ("181", "195")),
        ("e79-e82", ("e79", "e82")),
        ("311.e1-311.e15", ("311.e1", "311.e15")),
        ("160-1 - 160-15", ("160-1", "160-15")),
        ("20250221-1 - 20250221-16", ("20250221-1", "20250221-16")),
        ("e70195-1 - e70195-19", ("e70195-1", "e70195-19")),
        # Pojedyncza strona / numer artykułu: tylko pierwsza.
        ("435", ("435", None)),
        ("s. 435", ("435", None)),
        ("S59", ("S59", None)),
        ("e70158", ("e70158", None)),
        ("104753", ("104753", None)),
        # Numer artykułu wygrywa z zakresem stron w pliku PDF.
        ("e70158: 1-13", ("e70158", None)),
        ("art. 16579 [ 1-5]", ("16579", None)),
        ("art.110917 [8 s.]", ("110917", None)),
        ("article number 3842", ("3842", None)),
        ("art. ID  8752", ("8752", None)),
        ("Numer artykułu: 105298", ("105298", None)),
        ("ID article 107728", ("107728", None)),
        ("art. id. nr art. 104731", ("104731", None)),
        ("art. 100464 s. 1-7", ("100464", None)),
        ("1-19, [nr art. 1928]", ("1928", None)),
        # Nie do rozszyfrowania — lepiej nic niż śmieci.
        ("", (None, None)),
        (None, (None, None)),
        ("24 pp", (None, None)),
        ("26(7p.)", (None, None)),
        ("31-30, 226-249, 768-782", (None, None)),
        ("Article4-Article4", (None, None)),
        ("92=103", (None, None)),
    ],
)
def test_rozbij_strony(strony, oczekiwane):
    assert rozbij_strony(strony) == oczekiwane


@pytest.mark.parametrize(
    "strony,oczekiwane",
    [
        ("270", 270),
        ("270 s.", 270),
        ("XII, 270 s.", None),
        ("", None),
        ("157-166", None),
    ],
)
def test_liczba_stron(strony, oczekiwane):
    assert liczba_stron(strony) == oczekiwane


@pytest.mark.django_db
def test_metody_modelu_uzywaja_parsera():
    praca = baker.make(Wydawnictwo_Ciagle, strony="s. 55–60")
    assert praca.pierwsza_strona() == "55"
    assert praca.ostatnia_strona() == "60"

    praca.strony = "e70158"
    assert praca.pierwsza_strona() == "e70158"
    assert praca.ostatnia_strona() == ""
