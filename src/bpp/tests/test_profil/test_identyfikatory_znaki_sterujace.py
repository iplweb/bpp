"""Identyfikatory autora z ``%00`` i niepoprawnym UTF-8 (po PR 1425, FD#708).

``abc%00`` po odkodowaniu dawało ``abc\\x00`` — PostgreSQL nie przyjmuje NUL
w polu tekstowym, zapis kończył się błędem 500. ``ABC%FF`` (bajty spoza
UTF-8) odkodowywało się do ``ABC�`` — nieodwracalnie.
"""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora
from bpp.models.identyfikator_autora import odkoduj

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("typy_identyfikatorow_autora"),
]

LUDZIE_NAUKI = "Ludzie Nauki"
BLAD = "identyfikator zawiera niedozwolone znaki sterujące"


def _typ(nazwa):
    return Typ_Identyfikatora_Autora.objects.get(nazwa=nazwa)


@pytest.mark.parametrize(
    "wartosc,oczekiwana",
    [
        ("przemys%C5%82aw", "przemysław"),
        ("ABC%FF", "ABC%FF"),
        ("pawe%B3", "pawe%B3"),  # Latin-2 „ł” — nie UTF-8
        ("abc%00", "abc%00"),
        ("abc%0A", "abc%0A"),
        ("%2525", "%2525"),
    ],
)
def test_odkoduj(wartosc, oczekiwana):
    assert odkoduj(wartosc) == oczekiwana


def test_niepoprawne_utf8_zapisuje_sie_bez_zmian():
    identyfikator = Identyfikator_Autora(
        autor=baker.make(Autor), typ=_typ(LUDZIE_NAUKI), wartosc="ABC%FF"
    )
    identyfikator.full_clean()
    identyfikator.save()
    identyfikator.refresh_from_db()
    assert identyfikator.wartosc == "ABC%FF"


def test_zakodowane_polskie_litery_nadal_sie_odkodowuja():
    identyfikator = Identyfikator_Autora(
        autor=baker.make(Autor), typ=_typ(LUDZIE_NAUKI), wartosc="przemys%C5%82aw"
    )
    identyfikator.full_clean()
    assert identyfikator.wartosc == "przemysław"


@pytest.mark.parametrize(
    "wartosc",
    [
        "abc%00",
        "abc%0a",
        # Parametr zapytania odkodowuje parse_qsl.
        "https://scholar.google.com/citations?user=abc%00",
    ],
)
def test_znaki_sterujace_to_blad_walidacji(wartosc):
    nazwa = "Google Scholar" if wartosc.startswith("http") else LUDZIE_NAUKI
    identyfikator = Identyfikator_Autora(
        autor=baker.make(Autor), typ=_typ(nazwa), wartosc=wartosc
    )
    with pytest.raises(ValidationError) as e:
        identyfikator.full_clean()
    assert BLAD in str(e.value.message_dict["wartosc"])


def test_profil_edycja_abc00_daje_blad_formularza(client, django_user_model):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(username="autor-nul", password="x")
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
    client.force_login(user)

    pole = f"identyfikator_{_typ(LUDZIE_NAUKI).pk}"
    resp = client.post(reverse("bpp:profil-edycja"), {pole: "abc%00"})
    assert resp.status_code == 200
    assert BLAD in resp.content.decode()
    assert not autor.identyfikatory.exists()


def test_inline_w_adminie_abc00_daje_blad_formularza(admin_client):
    # Identyfikator_AutoraInline — ten sam w adminie autora i profilu autora.
    autor = baker.make(Autor)
    resp = admin_client.post(
        reverse("admin:bpp_profilautora_change", args=[autor.pk]),
        {
            "biogram": "",
            "www": "",
            "wybrane_publikacje-TOTAL_FORMS": "0",
            "wybrane_publikacje-INITIAL_FORMS": "0",
            "identyfikatory-TOTAL_FORMS": "1",
            "identyfikatory-INITIAL_FORMS": "0",
            "identyfikatory-0-typ": str(_typ(LUDZIE_NAUKI).pk),
            "identyfikatory-0-wartosc": "abc%00",
        },
    )
    assert resp.status_code == 200
    assert BLAD in resp.content.decode()
    assert not autor.identyfikatory.exists()
