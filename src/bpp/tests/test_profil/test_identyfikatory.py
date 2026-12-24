"""Profile autora w Web of Science, Scopus, Google Scholar i portalu uczelni.

Od FD#708 to typy słownika „Typy identyfikatorów autorów” (migracja 0569),
nie pola ``Autor`` — wklejony adres profilu skraca do identyfikatora
``Typ_Identyfikatora_Autora.normalizuj``, a format sprawdza ``wzorzec``.
"""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("typy_identyfikatorow_autora"),
]

WOS = "Web of Science ResearcherID"
SCOPUS = "Scopus Author ID"
SCHOLAR = "Google Scholar"
PROFIL_UCZELNI = "Profil w portalu uczelni"


def _typ(nazwa):
    return Typ_Identyfikatora_Autora.objects.get(nazwa=nazwa)


@pytest.mark.parametrize(
    "nazwa,wejscie,oczekiwane",
    [
        # FD#708: parametr zapytania — reszta adresu (&hl=pl) odpada.
        (
            SCHOLAR,
            "https://scholar.google.com/citations?user=qc6CJjYAAAAJ&hl=pl",
            "qc6CJjYAAAAJ",
        ),
        # Inna kolejność parametrów i krajowa domena Google.
        (
            SCHOLAR,
            "https://scholar.google.pl/citations?hl=pl&user=qc6CJjYAAAAJ",
            "qc6CJjYAAAAJ",
        ),
        (SCHOLAR, "qc6CJjYAAAAJ", "qc6CJjYAAAAJ"),
        (
            WOS,
            "https://www.webofscience.com/wos/author/record/A-1234-2008",
            "A-1234-2008",
        ),
        (WOS, "https://www.webofscience.com/wos/author/record/1234567", "1234567"),
        # Inna podstrona WoS — ResearcherID wyciąga wzorzec.
        (
            WOS,
            "https://www.webofscience.com/wos/author/rid/B-2222-2011",
            "B-2222-2011",
        ),
        (WOS, "  A-1234-2008 ", "A-1234-2008"),
        (
            SCOPUS,
            "https://www.scopus.com/authid/detail.uri?authorId=7004212771",
            "7004212771",
        ),
        (
            SCOPUS,
            "https://www.scopus.com/authid/detail.uri?authorId=7004212771&origin=x",
            "7004212771",
        ),
        (SCOPUS, "57190000001", "57190000001"),
        # Portal uczelni nie ma szablonu — zostaje cały adres.
        (
            PROFIL_UCZELNI,
            "https://ppm.example.edu.pl/info/author/X1/",
            "https://ppm.example.edu.pl/info/author/X1/",
        ),
    ],
)
def test_wklejony_adres_daje_identyfikator(nazwa, wejscie, oczekiwane):
    identyfikator = Identyfikator_Autora.objects.create(
        autor=baker.make(Autor), typ=_typ(nazwa), wartosc=wejscie
    )
    identyfikator.refresh_from_db()
    assert identyfikator.wartosc == oczekiwane


@pytest.mark.parametrize(
    "nazwa,wartosc,adres",
    [
        (
            WOS,
            "A-1234-2008",
            "https://www.webofscience.com/wos/author/record/A-1234-2008",
        ),
        (
            SCOPUS,
            "7004212771",
            "https://www.scopus.com/authid/detail.uri?authorId=7004212771",
        ),
        (
            SCHOLAR,
            "qc6CJjYAAAAJ",
            "https://scholar.google.com/citations?user=qc6CJjYAAAAJ",
        ),
    ],
)
def test_adres_profilu_z_identyfikatora(nazwa, wartosc, adres):
    assert _typ(nazwa).url_dla(wartosc) == adres


@pytest.mark.parametrize(
    "nazwa,wartosc",
    [(WOS, "nie-id"), (SCOPUS, "12ab"), (SCHOLAR, "za-krotki")],
)
def test_walidacja_odrzuca_bledny_format(nazwa, wartosc):
    identyfikator = Identyfikator_Autora(
        autor=baker.make(Autor), typ=_typ(nazwa), wartosc=wartosc
    )
    with pytest.raises(ValidationError) as exc:
        identyfikator.full_clean()
    assert "wartosc" in exc.value.message_dict


def test_strona_autora_pokazuje_linki_profili(client, uczelnia):
    autor = baker.make(Autor)
    for nazwa, wartosc in (
        (WOS, "A-1234-2008"),
        (SCOPUS, "7004212771"),
        (SCHOLAR, "qc6CJjYAAAAJ"),
        (PROFIL_UCZELNI, "https://ppm.example.edu.pl/info/author/X1/"),
    ):
        Identyfikator_Autora.objects.create(
            autor=autor, typ=_typ(nazwa), wartosc=wartosc
        )
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "https://www.webofscience.com/wos/author/record/A-1234-2008" in tresc
    assert "https://www.scopus.com/authid/detail.uri?authorId=7004212771" in tresc
    assert "https://scholar.google.com/citations?user=qc6CJjYAAAAJ" in tresc
    assert "https://ppm.example.edu.pl/info/author/X1/" in tresc
    assert PROFIL_UCZELNI in tresc


def test_strona_autora_bez_profili_nie_pokazuje_kart(client):
    autor = baker.make(Autor)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Web of Science" not in tresc
    assert "Google Scholar" not in tresc
    assert PROFIL_UCZELNI not in tresc


def _zaloguj_autora(client, django_user_model, username):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(username=username, password="x")
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
    client.force_login(user)
    return autor


def _pole(nazwa):
    return f"identyfikator_{_typ(nazwa).pk}"


def test_autor_zapisuje_profile_wklejajac_adresy(client, django_user_model):
    autor = _zaloguj_autora(client, django_user_model, "autor-id")
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {
            _pole(WOS): "https://www.webofscience.com/wos/author/record/ABC-1234-2019",
            _pole(SCOPUS): (
                "https://www.scopus.com/authid/detail.uri?authorId=7004212771"
            ),
            _pole(SCHOLAR): (
                "https://scholar.google.com/citations?user=qc6CJjYAAAAJ&hl=pl"
            ),
            _pole(PROFIL_UCZELNI): "https://ppm.example.edu.pl/info/author/X1/",
        },
    )
    assert resp.status_code == 302, resp.content.decode()
    zapisane = dict(autor.identyfikatory.values_list("typ__nazwa", "wartosc"))
    assert zapisane == {
        WOS: "ABC-1234-2019",
        SCOPUS: "7004212771",
        SCHOLAR: "qc6CJjYAAAAJ",
        PROFIL_UCZELNI: "https://ppm.example.edu.pl/info/author/X1/",
    }


def test_bledny_identyfikator_pokazuje_blad_formularza(client, django_user_model):
    autor = _zaloguj_autora(client, django_user_model, "autor-err")
    resp = client.post(reverse("bpp:profil-edycja"), {_pole(SCOPUS): "abc"})
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert "Scopus Author ID: identyfikator ma niepoprawny format" in tresc
    assert "Sam ciąg cyfr" in tresc
    assert not autor.identyfikatory.exists()


def test_autor_bez_pbn_nie_ma_linku_do_pbn(client, uczelnia):
    autor = baker.make(Autor, pbn_uid=None)
    assert autor.link_do_pbn(uczelnia) is None
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Profil w PBN" not in tresc


def test_autor_z_pbn_ma_link_do_pbn(client, uczelnia):
    autor = baker.make(Autor, pbn_uid=baker.make("pbn_api.Scientist"))
    assert f"/{autor.pbn_uid_id}/" in autor.link_do_pbn(uczelnia)
    assert "Profil w PBN" in client.get(autor.get_absolute_url()).content.decode()
