"""Filtr ``pola_rekordu``: pola pracy, których dany typ publikacji nie ma,
rozwiązują się w szablonie do ``None`` bez kosztownego nieudanego lookupu."""

from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string
from model_bakery import baker

from bpp.templatetags.prace import pola_rekordu


def test_pola_rekordu_brakujace_pole_to_none():
    pola = pola_rekordu(SimpleNamespace(isbn="978-83"))

    assert pola["isbn"] == "978-83"
    assert pola["wydawca"] is None


def test_pola_rekordu_pamieta_wartosc():
    licznik = []

    class Praca:
        @property
        def wydawca(self):
            licznik.append(1)
            return "Wydawca"

    pola = pola_rekordu(Praca())
    assert pola["wydawca"] == "Wydawca"
    assert pola["wydawca"] == "Wydawca"
    assert len(licznik) == 1


@pytest.mark.django_db
def test_metadane_artykulu_ze_zrodlem_bez_isbn(wydawnictwo_ciagle):
    # Artykuł nie ma pól isbn/wydawca — wcześniej nieudany lookup, teraz
    # None; źródło nadal trafia do metadanych.
    tresc = render_to_string(
        "browse/google_scholar.html",
        {"praca": wydawnictwo_ciagle, "autorzy": [], "rekord": None},
    )
    assert (
        f'<meta name="citation_journal_title" content="{wydawnictwo_ciagle.zrodlo}">'
        in tresc
    )
    assert "citation_isbn" not in tresc
    assert "citation_publisher" not in tresc
    assert "None" not in tresc


@pytest.mark.django_db
def test_metadane_ksiazki_z_isbn_i_wydawca(wydawnictwo_zwarte):
    wydawnictwo_zwarte.isbn = "978-83-01-00000-1"
    wydawnictwo_zwarte.wydawca = baker.make("bpp.Wydawca", nazwa="Wydawnictwo Testowe")
    wydawnictwo_zwarte.save()

    tresc = render_to_string(
        "browse/google_scholar.html",
        {"praca": wydawnictwo_zwarte, "autorzy": [], "rekord": None},
    )
    assert '<meta name="citation_isbn" content="978-83-01-00000-1">' in tresc
    assert '<meta name="citation_publisher" content="Wydawnictwo Testowe">' in tresc
    assert "citation_journal_title" not in tresc
    assert "None" not in tresc
