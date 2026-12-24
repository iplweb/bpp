"""Zawartość rekordów ``/oai/``: pola oai_dc dla każdego typu publikacji."""

import pytest
from denorm import denorms

from bpp.models import Jezyk
from bpp.tests.test_views.oai_pomoc import (
    NS,
    charakter_w_oai,
    ident,
    kod_bledu,
    lista,
    oai,
    pola_dc,
)
from bpp.tests.util import any_autor

TYPY = ["wydawnictwo_ciagle", "wydawnictwo_zwarte", "patent", "doktorat", "habilitacja"]


def _wypelnij(praca, nazwa_w_primo="Artykuł", **pola):
    """Zapisz publikację z danymi jak z życia zamiast losowych z ``baker``."""
    wartosci = {
        "tytul_oryginalny": "Zażółć gęślą jaźń",
        "rok": 2021,
        "informacje": "2021, t. 5",
        "szczegoly": "s. 1–10",
        "www": "https://example.org/praca?a=1&b=2",
        "jezyk": Jezyk.objects.get_or_create(skrot="pol.", nazwa="polski")[0],
    }
    if hasattr(praca, "tytul"):
        wartosci["tytul"] = "A “quoted” title: α→β"
    if praca._meta.model_name not in ("praca_doktorska", "praca_habilitacyjna"):
        # doktorat i habilitacja mają charakter ustalony przez model
        if praca._meta.model_name != "patent":
            praca.charakter_formalny = charakter_w_oai(nazwa_w_primo)
    for nazwa, wartosc in (wartosci | pola).items():
        setattr(praca, nazwa, wartosc)
    praca.save()
    return praca


def _pokaz_charakter_w_oai(praca, nazwa_w_primo):
    """Charakter patentu, doktoratu i habilitacji jest stały — zmieniamy słownik."""
    charakter = praca.charakter_formalny
    charakter.nazwa_w_primo = nazwa_w_primo
    charakter.save()


def _dodaj_autora(praca, autor, jednostka):
    if hasattr(praca, "dodaj_autora"):
        praca.dodaj_autora(autor, jednostka)
    else:
        praca.autor = autor
        praca.save()


def _z_oai(client, praca):
    """Pola rekordu z ``GetRecord``, po sprawdzeniu, że ``ListRecords`` daje to samo."""
    denorms.flush()
    pojedynczy = oai(
        client, verb="GetRecord", metadataPrefix="oai_dc", identifier=ident(praca)
    )
    assert kod_bledu(pojedynczy) is None
    pola = pola_dc(pojedynczy)

    z_listy = [
        pola_dc(rekord)
        for rekord in lista(client, "ListRecords").iterfind(".//oai:record", NS)
        if rekord.findtext("oai:header/oai:identifier", namespaces=NS) == ident(praca)
    ]
    assert z_listy == [pola]
    return pola


@pytest.fixture(params=TYPY)
def praca(request, uczelnia):
    praca = _wypelnij(request.getfixturevalue(request.param))
    _pokaz_charakter_w_oai(praca, "Typ z Primo")
    return praca


@pytest.mark.django_db
def test_komplet_pol(praca, client, autor_jan_kowalski, jednostka):
    _dodaj_autora(praca, autor_jan_kowalski, jednostka)
    praca.slowa_kluczowe.add("rak płuca")
    praca.slowa_kluczowe_eng = ["lung cancer"]
    praca.save()

    pola = _z_oai(client, praca)

    tytuly = ["Zażółć gęślą jaźń"]
    if hasattr(praca, "tytul"):
        tytuly.append("A “quoted” title: α→β")
    zrodlo = "2021, t. 5 s. 1–10"
    if getattr(praca, "zrodlo", None):
        zrodlo = f"{praca.zrodlo.nazwa} {zrodlo}"
    oczekiwane = {
        "title": tytuly,
        "creator": ["Kowalski Jan"],
        "subject": ["rak płuca", "lung cancer"],
        "type": ["Typ z Primo"],
        "source": [zrodlo, "https://example.org/praca?a=1&b=2"],
        "language": ["polski"],
        "date": ["2021"],
    }
    if hasattr(praca, "wydawca_opis"):
        oczekiwane["publisher"] = ["Wydawnictwo FOLIUM"]
    assert pola == oczekiwane


@pytest.mark.django_db
def test_puste_pola_nie_daja_pustych_elementow(
    praca, client, autor_jan_kowalski, jednostka
):
    puste = {"informacje": "", "szczegoly": "", "www": ""}
    if hasattr(praca, "tytul"):
        puste["tytul"] = ""
    if hasattr(praca, "wydawca_opis"):
        puste["wydawca_opis"] = ""
    if hasattr(praca, "zrodlo"):
        puste["zrodlo"] = None
    _wypelnij(praca, **puste)
    _pokaz_charakter_w_oai(praca, "Typ z Primo")
    _dodaj_autora(praca, autor_jan_kowalski, jednostka)

    assert _z_oai(client, praca) == {
        "title": ["Zażółć gęślą jaźń"],
        "creator": ["Kowalski Jan"],
        "type": ["Typ z Primo"],
        "language": ["polski"],
        "date": ["2021"],
    }


@pytest.mark.django_db
def test_praca_bez_autorow_i_slow(uczelnia, wydawnictwo_zwarte, client):
    pola = _z_oai(client, _wypelnij(wydawnictwo_zwarte))
    assert "creator" not in pola
    assert "subject" not in pola


@pytest.mark.django_db
def test_kilku_autorow_kazdy_osobno(
    uczelnia, wydawnictwo_ciagle_z_dwoma_autorami, client
):
    pola = _z_oai(client, _wypelnij(wydawnictwo_ciagle_z_dwoma_autorami))
    assert pola["creator"] == ["Kowalski Jan", "Nowak Jan"]


@pytest.mark.django_db
def test_znaki_specjalne_poza_tytulem(uczelnia, wydawnictwo_ciagle, client):
    """Pola bez HTML-a: ``&`` i ``<`` wracają z XML-a dokładnie takie, jak w bazie."""
    praca = _wypelnij(
        wydawnictwo_ciagle, informacje="t. „5”", www="https://example.org/?a=1&b=<2>"
    )
    praca.slowa_kluczowe.add("B&B <test>")
    pola = _z_oai(client, praca)
    assert pola["source"][0].endswith("t. „5” s. 1–10")
    assert pola["source"][1] == "https://example.org/?a=1&b=<2>"
    assert pola["subject"] == ["B&B <test>"]


@pytest.mark.django_db
def test_tytul_i_zrodlo_bez_html(uczelnia, wydawnictwo_ciagle, client):
    """BPP trzyma te pola jako HTML; odbiorca ma dostać zwykły tekst."""
    praca = _wypelnij(
        wydawnictwo_ciagle,
        tytul_oryginalny="Wpływ <i>E. coli</i> & pH < 7",
        tytul="H<sub>2</sub>O & CO<sub>2</sub>",
        informacje="Cell & Tissue",
        szczegoly="p < 0.05",
    )
    pola = _z_oai(client, praca)
    assert pola["title"] == ["Wpływ E. coli & pH < 7", "H2O & CO2"]
    assert pola["source"][0].endswith(" Cell & Tissue p < 0.05")


@pytest.mark.django_db
def test_znak_sterujacy_nie_wywraca_odpowiedzi(uczelnia, wydawnictwo_ciagle, client):
    """Np. tabulator pionowy wklejony z PDF-a — XML go nie dopuszcza."""
    praca = _wypelnij(
        wydawnictwo_ciagle, tytul_oryginalny="Tytuł\x0b pracy", informacje="t.\x02 5"
    )
    pola = _z_oai(client, praca)
    assert pola["title"][0] == "Tytuł pracy"
    assert "t. 5" in pola["source"][0]


@pytest.mark.django_db
def test_rekord_bez_nazwy_w_primo_niewidoczny(uczelnia, wydawnictwo_ciagle, client):
    praca = _wypelnij(wydawnictwo_ciagle)
    assert kod_bledu(lista(client)) is None
    _pokaz_charakter_w_oai(praca, "")
    assert kod_bledu(lista(client)) == "noRecordsMatch"


@pytest.mark.django_db
def test_rekord_w_koszu_znika(uczelnia, wydawnictwo_ciagle, client):
    """Rekord usunięty po prostu znika — ``/oai/`` nie wystawia nagrobków."""
    praca = _wypelnij(wydawnictwo_ciagle)
    argumenty = {
        "verb": "GetRecord",
        "metadataPrefix": "oai_dc",
        "identifier": ident(praca),
    }
    assert kod_bledu(oai(client, **argumenty)) is None
    praca.delete()
    assert kod_bledu(oai(client, **argumenty)) == "idDoesNotExist"
    assert kod_bledu(lista(client)) == "noRecordsMatch"


@pytest.mark.django_db
def test_autor_z_apostrofem(uczelnia, wydawnictwo_ciagle, client, jednostka):
    autor = any_autor(nazwisko="O'Brien", imiona="Anna")
    praca = _wypelnij(wydawnictwo_ciagle)
    _dodaj_autora(praca, autor, jednostka)
    assert _z_oai(client, praca)["creator"] == ["O'Brien Anna"]
