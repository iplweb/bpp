"""FD#708, zgłoszenie z 15.12.2026 po wdrożeniu słownika identyfikatorów:

- wklejony adres OpenAlex ``https://openalex.org/authors/A5088850408``
  zapisywał się jako „authors”,
- link do Ludzie Nauki z polskimi znakami w identyfikatorze był kodowany
  dwa razy (``%25C5%2582``) i portal pokazywał stronę wylogowania.
"""

import importlib

import pytest
from django.apps import apps as global_apps
from model_bakery import baker

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("typy_identyfikatorow_autora"),
]

LN_ADRES = (
    "https://ludzie.nauka.gov.pl/ln/profiles/"
    "przemys%C5%82aw.kowalczewski.0m48ivYFFqC"
)

m76 = importlib.import_module(
    "bpp.migrations.0576_identyfikatory_autora_poprawki_adresow"
)


def _typ(nazwa):
    return Typ_Identyfikatora_Autora.objects.get(nazwa=nazwa)


def _zapisz(nazwa, wartosc):
    identyfikator = Identyfikator_Autora.objects.create(
        autor=baker.make(Autor), typ=_typ(nazwa), wartosc=wartosc
    )
    identyfikator.refresh_from_db()
    return identyfikator


@pytest.mark.parametrize(
    "wklejone",
    [
        "https://openalex.org/authors/A5088850408",
        "https://openalex.org/A5088850408",
        "A5088850408",
    ],
)
def test_openalex_adres_profilu_daje_identyfikator(wklejone):
    identyfikator = _zapisz("OpenAlex", wklejone)
    assert identyfikator.wartosc == "A5088850408"
    assert identyfikator.url == "https://openalex.org/authors/A5088850408"


def test_ludzie_nauki_link_kodowany_raz():
    identyfikator = _zapisz("Ludzie Nauki", LN_ADRES)
    assert identyfikator.wartosc == "przemysław.kowalczewski.0m48ivYFFqC"
    assert identyfikator.url == LN_ADRES


def test_zakodowany_identyfikator_wpisany_recznie():
    identyfikator = _zapisz("Ludzie Nauki", "przemys%C5%82aw.kowalczewski.0m48ivYFFqC")
    assert identyfikator.url == LN_ADRES


def test_strona_autora_linkuje_poprawnie(client):
    identyfikator = _zapisz("Ludzie Nauki", LN_ADRES)
    tresc = client.get(identyfikator.autor.get_absolute_url()).content.decode()
    assert f'href="{LN_ADRES}"' in tresc or f"href={LN_ADRES}" in tresc
    assert "%25C5" not in tresc


def test_migracja_naprawia_zapisane_dane():
    Typ = Typ_Identyfikatora_Autora
    openalex = _typ("OpenAlex")
    Typ.objects.filter(pk=openalex.pk).update(
        szablon_url=m76.OPENALEX_STARY_SZABLON, wzorzec=""
    )
    ln = _typ("Ludzie Nauki")
    autor = baker.make(Autor)
    # Stan z produkcji — zapis z pominięciem normalizacji w save().
    zle_ln = Identyfikator_Autora.objects.bulk_create(
        [
            Identyfikator_Autora(
                autor=autor,
                typ=ln,
                wartosc="przemys%C5%82aw.kowalczewski.0m48ivYFFqC",
            ),
            Identyfikator_Autora(autor=autor, typ=openalex, wartosc="authors"),
        ]
    )[0]
    adres = Identyfikator_Autora.objects.create(
        autor=baker.make(Autor), typ=ln, wartosc="https://example.com/a%C5%82"
    )

    m76.migruj(global_apps, None)

    openalex.refresh_from_db()
    assert openalex.szablon_url == m76.OPENALEX_SZABLON
    assert openalex.wzorzec == m76.OPENALEX_WZORZEC
    assert not Identyfikator_Autora.objects.filter(typ=openalex).exists()
    zle_ln.refresh_from_db()
    assert zle_ln.wartosc == "przemysław.kowalczewski.0m48ivYFFqC"
    # Pełny adres (spoza szablonu) zostaje bez zmian.
    adres.refresh_from_db()
    assert adres.wartosc == "https://example.com/a%C5%82"


def test_migracja_nie_rusza_szablonu_zmienionego_przez_administratora():
    openalex = _typ("OpenAlex")
    Typ_Identyfikatora_Autora.objects.filter(pk=openalex.pk).update(
        szablon_url="https://openalex.org/inne/{id}", wzorzec=""
    )
    m76.migruj(global_apps, None)
    openalex.refresh_from_db()
    assert openalex.szablon_url == "https://openalex.org/inne/{id}"


def test_kolejne_zapisy_nie_dekoduja_dalej():
    identyfikator = _zapisz("Ludzie Nauki", "a%2525b")
    identyfikator.save()
    identyfikator.refresh_from_db()
    assert identyfikator.wartosc == "a%2525b"
