"""Układ list udziałów (za rok i za cały okres) — wspólny szablon
``_lista_udzialow_base.html``, różne kolumny."""

import re
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils.html import strip_tags
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Dyscyplina_Naukowa
from ewaluacja_common.okres import KLUCZ_SESJI
from ewaluacja_liczba_n.models import (
    IloscUdzialowDlaAutoraZaCalosc,
    IloscUdzialowDlaAutoraZaRok,
)


@pytest.fixture
def udzialy(uczelnia, okres_2022_2025, rodzaj_autora_d):
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="informatyka", kod="2.3")
    autor = baker.make(Autor, nazwisko="Listowy", imiona="Jan", tytul=None)
    ad = baker.make(
        Autor_Dyscyplina,
        autor=autor,
        rok=2023,
        dyscyplina_naukowa=dyscyplina,
        subdyscyplina_naukowa=None,
        procent_dyscypliny=Decimal("50"),
        wymiar_etatu=Decimal("0.5"),
        rodzaj_autora=rodzaj_autora_d,
    )
    wspolne = {
        "autor": autor,
        "dyscyplina_naukowa": dyscyplina,
        "uczelnia": uczelnia,
    }
    baker.make(
        IloscUdzialowDlaAutoraZaRok,
        rok=2023,
        autor_dyscyplina=ad,
        ilosc_udzialow=Decimal("2"),
        ilosc_udzialow_monografie=Decimal("1"),
        **wspolne,
    )
    baker.make(
        IloscUdzialowDlaAutoraZaCalosc,
        okres=okres_2022_2025,
        rodzaj_autora=rodzaj_autora_d,
        komentarz="uwaga",
        ilosc_udzialow=Decimal("4"),
        ilosc_udzialow_monografie=Decimal("3"),
        **wspolne,
    )


def _komorki(html, znacznik, sekcja):
    fragment = re.search(f"<{sekcja}>(.*?)</{sekcja}>", html, re.S).group(1)
    return [
        " ".join(strip_tags(tresc).split())
        for tresc in re.findall(
            f"<{znacznik}[ >].*?</{znacznik}>",
            fragment,
            re.S,
        )
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa,naglowki,wiersz",
    [
        (
            "autorzy-list",
            [
                "Autor",
                "Rok",
                "Dyscyplina",
                "Wymiar etatu",
                "Wymiar etatudla dyscypliny",
                "Ilość udziałów",
                "Udziały - monografie",
                "Rodzaj autora",
            ],
            ["2023", "0,50", "0,2500", "2,00", "1,00", "doktorant"],
        ),
        (
            "udzialy-za-calosc-list",
            [
                "Autor",
                "Dyscyplina",
                "Rodzaj autora",
                "Ilość udziałów(2022–2025)",
                "Udziały - monografie",
                "Komentarz",
            ],
            ["doktorant", "4,00", "3,00", "uwaga"],
        ),
    ],
)
def test_kolumny_listy(admin_client, udzialy, okres_2022_2025, nazwa, naglowki, wiersz):
    sesja = admin_client.session
    sesja[KLUCZ_SESJI] = okres_2022_2025.pk
    sesja.save()

    html = admin_client.get(reverse(f"ewaluacja_liczba_n:{nazwa}")).content.decode()

    assert _komorki(html, "th", "thead") == naglowki
    komorki = _komorki(html, "td", "tbody")
    assert len(komorki) == len(naglowki)
    assert "Listowy" in komorki[0]
    assert [k for k in komorki[1:] if "informatyka" not in k] == wiersz
