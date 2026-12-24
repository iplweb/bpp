"""FD#699: w raporcie metryk jednostek przy nazwisku osoby widać jej funkcję
(np. „Rektor-Komendant”) — tylko gdy funkcja ma zaznaczone „pokazuj za
nazwiskiem”, tak jak na stronie autora."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Funkcja_Autora
from bpp.models.profile import BppUser
from ewaluacja_metryki.metryki_jednostek import zbuduj_metryki_jednostki

from .conftest import wybierz_okres
from .test_metryki_jednostek import klinika  # noqa: F401 — fikstura

pytestmark = pytest.mark.django_db


def _nadaj_funkcje(metryka, nazwa, pokazuj_za_nazwiskiem):
    """Funkcja w podstawowym miejscu pracy — stąd trigger bierze
    ``Autor.aktualna_funkcja``."""
    funkcja = baker.make(
        Funkcja_Autora,
        nazwa=nazwa,
        skrot=nazwa[:10],
        pokazuj_za_nazwiskiem=pokazuj_za_nazwiskiem,
    )
    Autor_Jednostka.objects.create(
        autor=metryka.autor,
        jednostka=metryka.jednostka,
        funkcja=funkcja,
        podstawowe_miejsce_pracy=True,
    )
    autor = Autor.objects.get(pk=metryka.autor_id)
    assert autor.aktualna_funkcja == funkcja
    return funkcja


@pytest.fixture
def klinika_z_funkcjami(klinika):  # noqa: F811
    jednostka, _, metryki = klinika
    _nadaj_funkcje(metryki["Filarowa"], "Rektor-Komendant", True)
    _nadaj_funkcje(metryki["Wsparcie"], "Funkcja Ukryta", False)
    return jednostka


def _html(client, jednostka, okres):
    user = baker.make(BppUser, is_superuser=True, is_staff=True)
    client.force_login(user)
    wybierz_okres(client, okres)
    url = reverse("ewaluacja_metryki:metryki_jednostki", args=[jednostka.pk])
    res = client.get(url, {"format": "html"})
    assert res.status_code == 200
    return res.content.decode()


def test_funkcja_widoczna_przy_nazwisku(client, klinika_z_funkcjami, okres_2022):
    tresc = _html(client, klinika_z_funkcjami, okres_2022)
    assert '<span class="funkcja-osoby">Rektor-Komendant</span>' in tresc
    # lista osób w zaleceniach
    assert "Filarowa Jan (Rektor-Komendant)" in tresc


def test_funkcja_bez_pokazuj_za_nazwiskiem_niewidoczna(
    client, klinika_z_funkcjami, okres_2022
):
    tresc = _html(client, klinika_z_funkcjami, okres_2022)
    assert "Wsparcie" in tresc
    assert "Funkcja Ukryta" not in tresc


def test_wiersz_funkcja(klinika_z_funkcjami, okres_2022):
    raport = zbuduj_metryki_jednostki(
        klinika_z_funkcjami, klinika_z_funkcjami.uczelnia, okres_2022
    )
    (grupa,) = raport.grupy
    funkcje = {w.autor.nazwisko: w.funkcja for w in grupa.wiersze}
    assert funkcje["Filarowa"].nazwa == "Rektor-Komendant"
    assert funkcje["Wsparcie"] is None
    assert funkcje["Zerowa"] is None


def test_lista_metryk_pokazuje_funkcje(client, klinika_z_funkcjami, okres_2022):
    user = baker.make(BppUser, is_superuser=True, is_staff=True)
    client.force_login(user)
    wybierz_okres(client, okres_2022)
    res = client.get(reverse("ewaluacja_metryki:lista"))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Rektor-Komendant" in tresc
    assert "Funkcja Ukryta" not in tresc
