"""FD#727: „Wzbogać z PBN” wskazuje zdublowanego autora w BPP.

Gdy autor rekordu ma inny identyfikator osoby w PBN niż osoba podana przez
PBN, a w BPP istnieje osobny rekord autora z identyfikatorem z PBN, wiersz
„do sprawdzenia” pokazuje tego autora i link do deduplikatora autorów.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor
from importer_publikacji.wzbogacanie import zrodla
from importer_publikacji.wzbogacanie.autorzy import DO_SPRAWDZENIA, porownaj_autorow
from pbn_api.models import Publication, Scientist

pytestmark = pytest.mark.django_db

UID_POLON = "5ebee2be752340254fc43dd3"
UID_PUSTEJ_OSOBY = "69f1cc332ce0c46128f2bdc0"
UID_PUBLIKACJI = "69f1cc332ce0c46128f2bdbe"

OSOBA_Z_PBN = {"family": "Białoń-Janusz", "given": "Anna", "pbn_uid": UID_POLON}


@pytest.fixture
def duplikat_w_rekordzie(wydawnictwo_ciagle, jednostka):
    autor = baker.make(
        Autor,
        imiona="Anna",
        nazwisko="Białoń-Janusz",
        pbn_uid=baker.make(Scientist, pk=UID_PUSTEJ_OSOBY),
    )
    wydawnictwo_ciagle.dodaj_autora(autor, jednostka)
    return autor


@pytest.fixture
def autor_z_polon():
    return baker.make(
        Autor,
        imiona="Anna",
        nazwisko="Białoń-Janusz",
        orcid="0000-0003-2118-3304",
        pbn_uid=baker.make(Scientist, pk=UID_POLON),
    )


def test_wskazuje_autora_bpp_z_identyfikatorem_z_pbn(
    wydawnictwo_ciagle, duplikat_w_rekordzie, autor_z_polon
):
    wynik = porownaj_autorow(wydawnictwo_ciagle, [OSOBA_Z_PBN])

    (wiersz,) = wynik.wiersze
    assert wiersz.status == DO_SPRAWDZENIA
    assert wiersz.autor_wg_pbn == autor_z_polon


def test_bez_takiego_autora_w_bpp_nic_nie_wskazuje(
    wydawnictwo_ciagle, duplikat_w_rekordzie
):
    (wiersz,) = porownaj_autorow(wydawnictwo_ciagle, [OSOBA_Z_PBN]).wiersze

    assert wiersz.status == DO_SPRAWDZENIA
    assert wiersz.autor_wg_pbn is None


def test_zgodny_identyfikator_nic_nie_wskazuje(wydawnictwo_ciagle, jednostka):
    autor = baker.make(
        Autor,
        imiona="Anna",
        nazwisko="Białoń-Janusz",
        pbn_uid=baker.make(Scientist, pk=UID_POLON),
    )
    wydawnictwo_ciagle.dodaj_autora(autor, jednostka)

    (wiersz,) = porownaj_autorow(wydawnictwo_ciagle, [OSOBA_Z_PBN]).wiersze

    assert wiersz.autor_wg_pbn is None


def test_widok_pokazuje_link_do_deduplikatora(
    admin_client, wydawnictwo_ciagle, duplikat_w_rekordzie, autor_z_polon, mocker
):
    mocker.patch.object(
        zrodla,
        "_klient_pbn_bez_ponowien",
        side_effect=AssertionError("widok nie może łączyć się z PBN"),
    )
    wydawnictwo_ciagle.pbn_uid = Publication.objects.create(
        mongoId=UID_PUBLIKACJI,
        status="ACTIVE",
        versions=[
            {
                "current": True,
                "object": {
                    "title": wydawnictwo_ciagle.tytul_oryginalny,
                    "authors": {
                        UID_POLON: {"lastName": "Białoń-Janusz", "name": "Anna"}
                    },
                },
            }
        ],
    )
    wydawnictwo_ciagle.save()
    url = reverse(
        "admin:bpp_wydawnictwo_ciagle_wzbogac", args=(wydawnictwo_ciagle.pk, "pbn")
    )

    tresc = admin_client.get(url).content.decode()

    assert "osobnym rekordem autora" in tresc
    assert reverse("admin:bpp_autor_change", args=(autor_z_polon.pk,)) in tresc
    assert "search_lastname=Bia%C5%82o%C5%84-Janusz" in tresc
