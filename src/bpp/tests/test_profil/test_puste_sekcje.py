"""Sekcje profilu autora, które nic nie wnoszą, znikają po stronie serwera.

Każda z nich odpada tym samym mechanizmem co inne puste sekcje: builder
danych zwraca ``None``, sekcja szablonowa jest pomijana w
``przygotuj_sekcje`` (próg liczby prac) albo partial nie renderuje pustego
elementu. Dzięki temu nie zostaje pusta ramka ani dziura w pasie.
"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string
from django.utils import timezone, translation
from model_bakery import baker

from bpp import profil_autora_dane
from bpp.models import Autor, Autor_Jednostka
from bpp.profil_autora import KLUCZ_EKSPORT, KLUCZ_RAPORT, KLUCZ_WYSZUKIWARKA
from bpp.profil_autora_dane import (
    _wspolautorzy,
    _wykres_if_lata,
    _wykres_lata,
    _wykres_pk_lata,
    przygotuj_sekcje,
)


def _praca(rok, impact_factor=0, punkty_kbn=0):
    praca = SimpleNamespace(**dict.fromkeys(profil_autora_dane._Praca.__slots__))
    praca.id = (1, rok)
    praca.rok = rok
    praca.impact_factor = Decimal(impact_factor)
    praca.punkty_kbn = Decimal(punkty_kbn)
    praca.charakter_formalny_nazwa = "Artykuł"
    return praca


@pytest.fixture
def indeks(monkeypatch):
    """Podmień indeks prac autora na listę podaną w teście (bez bazy)."""
    prace = []
    monkeypatch.setattr(
        profil_autora_dane, "_indeks_prac", lambda autor, request=None: prace
    )
    return prace


def _klucze(autor):
    return [s["klucz"] for s in przygotuj_sekcje(autor, uczelnia=None, request=None)]


# --- Podsumowanie: kafle IF = 0 i punkty = 0 --------------------------------


def _render_podsumowania(impact_factor, punkty_kbn):
    with translation.override("pl"):
        return render_to_string(
            "browse/autor_sekcje/podsumowanie.html",
            {
                "nazwa": "Podsumowanie dorobku w bazie danych",
                "dane": {
                    "liczba": 3,
                    "impact_factor": Decimal(impact_factor),
                    "punkty_kbn": Decimal(punkty_kbn),
                    "rok_od": 2020,
                    "rok_do": 2022,
                },
            },
        )


def test_podsumowanie_bez_kafla_if_gdy_zero():
    html = _render_podsumowania(0, 40)
    assert "łączny Impact Factor" not in html
    assert "łącznie punktów MNiSW" in html


def test_podsumowanie_bez_kafla_punktow_gdy_zero():
    html = _render_podsumowania("1.5", 0)
    assert "łącznie punktów MNiSW" not in html
    assert "łączny Impact Factor" in html


def test_podsumowanie_z_niezerowymi_ma_trzy_kafle():
    html = _render_podsumowania("1.5", 40)
    assert html.count("autor-page__podsumowanie-kafel") == 3


# --- Wykresy: jeden niezerowy rok ------------------------------------------


def test_wykres_if_z_jednym_niezerowym_rokiem_znika(indeks):
    indeks += [_praca(2023), _praca(2024), _praca(2025, impact_factor="12")]
    assert _wykres_if_lata(None, None, None) is None


def test_wykres_punktow_z_jednym_niezerowym_rokiem_znika(indeks):
    indeks += [_praca(2023), _praca(2024, punkty_kbn=100)]
    assert _wykres_pk_lata(None, None, None) is None


def test_wykres_if_z_dwoma_niezerowymi_latami_zostaje(indeks):
    indeks += [_praca(2023, impact_factor="1"), _praca(2025, impact_factor="2")]
    assert _wykres_if_lata(None, None, None) is not None


def test_wykres_publikacji_z_jednym_rokiem_znika(indeks):
    indeks += [_praca(2025), _praca(2025)]
    assert _wykres_lata(None, None, None) is None


# --- Współautorzy -----------------------------------------------------------


def _polaczenie(autor, liczba):
    from powiazania_autorow.models import AuthorConnection

    return baker.make(
        AuthorConnection,
        primary_author=autor,
        secondary_author=baker.make(Autor),
        shared_publications_count=liczba,
    )


@pytest.mark.django_db
def test_wspolautorzy_wszyscy_z_jedna_wspolna_praca_znikaja(indeks):
    indeks += [_praca(2023), _praca(2024)]
    autor = baker.make(Autor)
    _polaczenie(autor, 1)
    _polaczenie(autor, 1)
    assert _wspolautorzy(autor, 10, None) is None


@pytest.mark.django_db
def test_wspolautorzy_przy_jednej_pracy_autora_znikaja(indeks):
    # Lista współautorów jednej pracy to tylko jej lista autorów.
    indeks.append(_praca(2023))
    autor = baker.make(Autor)
    _polaczenie(autor, 2)
    assert _wspolautorzy(autor, 10, None) is None


@pytest.mark.django_db
def test_wspolautorzy_z_kilkoma_wspolnymi_pracami_zostaja(indeks):
    indeks += [_praca(2023), _praca(2024)]
    autor = baker.make(Autor)
    _polaczenie(autor, 2)
    _polaczenie(autor, 1)
    dane = _wspolautorzy(autor, 10, None)
    assert [w["liczba"] for w in dane["wspolautorzy"]] == [2, 1]


# --- Identyfikatory: sam BPP ID ---------------------------------------------


def _render_identyfikatorow(**pola):
    autor = SimpleNamespace(
        pk=12436,
        orcid=None,
        system_kadrowy_id=None,
        identyfikatory_do_wyswietlenia=[],
    )
    for nazwa, wartosc in pola.items():
        setattr(autor, nazwa, wartosc)
    return render_to_string(
        "browse/autor_sekcje/identyfikatory.html",
        {"autor": autor, "link_do_pbn": None},
    )


@pytest.mark.django_db
def test_sam_bpp_id_bez_naglowka_identyfikatorow():
    html = _render_identyfikatorow()
    assert "Identyfikatory" not in html
    assert "BPP ID" in html
    assert "12436" in html


@pytest.mark.django_db
def test_identyfikatory_z_orcid_maja_naglowek():
    html = _render_identyfikatorow(orcid="0000-0002-0452-0404")
    assert "Identyfikatory" in html
    assert "BPP ID" in html


# --- Autor bez prac / z jedną pracą: wyszukiwarka, raport, eksport ----------


@pytest.mark.django_db
def test_autor_bez_prac_bez_wyszukiwarki_raportu_eksportu(indeks):
    klucze = _klucze(baker.make(Autor))
    assert KLUCZ_WYSZUKIWARKA not in klucze
    assert KLUCZ_RAPORT not in klucze
    assert KLUCZ_EKSPORT not in klucze


@pytest.mark.django_db
def test_autor_z_jedna_praca_bez_wyszukiwarki(indeks):
    indeks.append(_praca(2023))
    klucze = _klucze(baker.make(Autor))
    assert KLUCZ_WYSZUKIWARKA not in klucze
    assert KLUCZ_RAPORT in klucze
    assert KLUCZ_EKSPORT in klucze


@pytest.mark.django_db
def test_autor_z_dwiema_pracami_ma_wyszukiwarke(indeks):
    indeks += [_praca(2023), _praca(2024)]
    assert KLUCZ_WYSZUKIWARKA in _klucze(baker.make(Autor))


def _render_wyszukiwarki(lata, jednostki):
    # Lata i jednostki dostarcza widok (tylko z prac widocznych dla
    # oglądającego, por. ``profil_autora_dane.lata_prac``).
    autor = SimpleNamespace(pk=7, __str__=lambda self: "Autor")
    return render_to_string(
        "browse/autor_sekcje/wyszukiwarka.html",
        {
            "autor": autor,
            "typy": [],
            "lata_prac": lata,
            "jednostki_z_pracami": jednostki,
        },
    )


def _jednostka(pk):
    return SimpleNamespace(pk=pk, nazwa=f"Jednostka {pk}", slug=f"jednostka-{pk}")


def test_wyszukiwarka_bez_filtra_lat_przy_jednym_roku():
    html = _render_wyszukiwarki([2025], [_jednostka(1), _jednostka(2)])
    assert 'id="filtr-lata"' not in html
    assert 'id="filtr-jednostki"' in html


def test_wyszukiwarka_bez_filtra_jednostek_przy_jednej_jednostce():
    html = _render_wyszukiwarki([2024, 2025], [_jednostka(1)])
    assert 'id="filtr-lata"' in html
    assert 'id="filtr-jednostki"' not in html


# --- Raport autora: rok = ostatni rok z pracami ------------------------------


@pytest.fixture
def raport_autorow_publiczny():
    from nowe_raporty.models import DefinicjaRaportu

    DefinicjaRaportu.objects.filter(slug="raport-autorow").delete()
    return baker.make(
        DefinicjaRaportu,
        slug="raport-autorow",
        aktywny=True,
        poziom_dostepu=DefinicjaRaportu.DOSTEP_WSZYSCY,
    )


@pytest.fixture
def autor_uczelni(uczelnia, jednostka):
    autor = baker.make(Autor, nazwisko="Testowy", imiona="Jan")
    baker.make(
        Autor_Jednostka,
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=date(2015, 1, 1),
    )
    return autor


@pytest.mark.django_db
def test_raport_za_ostatni_rok_z_pracami(
    client, autor_uczelni, jednostka, wydawnictwo_ciagle, raport_autorow_publiczny
):
    wydawnictwo_ciagle.rok = 2019
    wydawnictwo_ciagle.save()
    wydawnictwo_ciagle.dodaj_autora(autor_uczelni, jednostka)

    tresc = client.get(autor_uczelni.get_absolute_url()).content.decode()
    assert "Raport za rok 2019" in tresc
    assert f"Raport za rok {timezone.now().year}" not in tresc


@pytest.mark.django_db
def test_raport_rok_pomija_prace_o_ukrytym_statusie(
    client,
    uczelnia,
    autor_uczelni,
    jednostka,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    raport_autorow_publiczny,
):
    # Ta sama bramka statusów co lista prac: praca ukryta przed anonimem nie
    # wyznacza roku raportu.
    from bpp.models import Status_Korekty

    ukryty = baker.make(Status_Korekty, nazwa="ukryty-w-tescie")
    uczelnia.ukryj_status_korekty_set.create(status_korekty=ukryty)

    wydawnictwo_ciagle.rok = 2019
    wydawnictwo_ciagle.save()
    wydawnictwo_ciagle.dodaj_autora(autor_uczelni, jednostka)
    wydawnictwo_zwarte.rok = 2022
    wydawnictwo_zwarte.status_korekty = ukryty
    wydawnictwo_zwarte.save()
    wydawnictwo_zwarte.dodaj_autora(autor_uczelni, jednostka)

    tresc = client.get(autor_uczelni.get_absolute_url()).content.decode()
    assert "Raport za rok 2019" in tresc
    assert "Raport za rok 2022" not in tresc
