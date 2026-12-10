"""Testy sekcji „Osiągnięcia (RAD-on)" na podstronie autora.

Sekcja jest tylko-szablonowa (dane pobiera klient JS na żywo z RAD-on). Partial
bramkuje się po ``autor.orcid`` i renderuje kontener ``[data-radon-osiagniecia]``
z ORCID-em, imieniem i nazwiskiem — resztę robi ``radon-profil.js`` w przeglądarce.
"""

import pytest
from bs4 import BeautifulSoup
from model_bakery import baker

from bpp.models import Autor
from bpp.profil_autora import KLUCZ_RADON
from bpp.profil_autora_dane import przygotuj_sekcje

pytestmark = pytest.mark.django_db


def test_radon_w_domyslnym_ukladzie():
    autor = baker.make(Autor)
    sekcje = przygotuj_sekcje(autor, uczelnia=None, request=None)
    klucze = [s["klucz"] for s in sekcje]
    assert KLUCZ_RADON in klucze


def test_kontener_renderuje_sie_gdy_autor_ma_orcid(client):
    autor = baker.make(
        Autor, imiona="Przemysław", nazwisko="Nowak",
        orcid="0000-0002-1825-0097",
    )
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "data-radon-osiagniecia" in tresc
    assert 'data-orcid="0000-0002-1825-0097"' in tresc
    assert 'data-nazwisko="Nowak"' in tresc
    assert "informacje pobrane z RAD-on" in tresc


def test_brak_kontenera_gdy_autor_bez_orcid(client):
    autor = baker.make(Autor, nazwisko="Bezorcidowy", orcid="")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "data-radon-osiagniecia" not in tresc


def test_sekcja_radon_jest_w_karcie(client):
    # FD#712: sekcja RAD-on była jedyną bez ramki — ma stać w karcie
    # (`autor-page__karta`) jak pozostałe sekcje profilu.
    autor = baker.make(Autor, orcid="0000-0002-1825-0097")
    soup = BeautifulSoup(
        client.get(autor.get_absolute_url()).content.decode(), "html.parser"
    )
    sekcja = soup.select_one(
        f'[data-sekcja="{KLUCZ_RADON}"] > .autor-page__karta '
        "> [data-radon-osiagniecia]"
    )
    assert sekcja is not None
