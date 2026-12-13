"""FD#708: identyfikatory autora w serwisach ze słownika (Ludzie Nauki, Most
Wiedzy, …) — typy definiuje administrator, nie programista."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker
from reversion.models import Version

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora
from bpp.models.identyfikator_autora import waliduj_szablon_url

pytestmark = pytest.mark.django_db


def _typ(nazwa):
    return Typ_Identyfikatora_Autora.objects.get(nazwa=nazwa)


def test_wpisy_startowe_slownika():
    nazwy = set(Typ_Identyfikatora_Autora.objects.values_list("nazwa", flat=True))
    assert {"Ludzie Nauki", "Most Wiedzy", "OpenAlex", "ResearchGate"} <= nazwy


@pytest.mark.parametrize(
    "nazwa,wklejone,oczekiwane",
    [
        (
            "Most Wiedzy",
            "https://mostwiedzy.pl/pl/jan-kowalski,123456-0",
            "jan-kowalski,123456-0",
        ),
        # Podstrona profilu i adres bez https — nadal ten sam identyfikator.
        (
            "Most Wiedzy",
            "http://mostwiedzy.pl/pl/jan-kowalski,123456-0/bio",
            "jan-kowalski,123456-0",
        ),
        # Angielska wersja nie pasuje do szablonu: zostaje cały adres.
        (
            "Most Wiedzy",
            "https://mostwiedzy.pl/en/jan-kowalski,123456-0",
            "https://mostwiedzy.pl/en/jan-kowalski,123456-0",
        ),
        (
            "ResearchGate",
            "https://researchgate.net/profile/Jan-Kowalski-2?ev=hdr",
            "Jan-Kowalski-2",
        ),
        ("OpenAlex", "  A5023888391  ", "A5023888391"),
        ("OpenAlex", "https://openalex.org/A5023888391", "A5023888391"),
    ],
)
def test_wklejony_adres_skracany_do_identyfikatora(nazwa, wklejone, oczekiwane):
    autor = baker.make(Autor)
    identyfikator = Identyfikator_Autora.objects.create(
        autor=autor, typ=_typ(nazwa), wartosc=wklejone
    )
    identyfikator.refresh_from_db()
    assert identyfikator.wartosc == oczekiwane


def test_adres_profilu():
    typ = _typ("Most Wiedzy")
    assert (
        typ.url_dla("jan-kowalski,1-0") == "https://mostwiedzy.pl/pl/jan-kowalski,1-0"
    )
    # Zapisany cały adres — link wprost do niego.
    adres = "https://mostwiedzy.pl/en/jan-kowalski,1-0"
    assert typ.url_dla(adres) == adres
    # Znaki spoza adresu nie wychodzą z szablonu.
    assert typ.url_dla('x"><script>') == "https://mostwiedzy.pl/pl/x%22%3E%3Cscript%3E"


def test_typ_bez_szablonu_linkuje_tylko_pelne_adresy():
    typ = Typ_Identyfikatora_Autora.objects.create(nazwa="Inny serwis")
    assert typ.url_dla("abc") == ""
    assert typ.url_dla("https://example.org/abc") == "https://example.org/abc"
    assert typ.url_dla("javascript:alert(1)") == ""


@pytest.mark.parametrize(
    "szablon",
    [
        "https://example.org/profil",  # bez znacznika
        "https://example.org/{id}/{id}",  # dwa znaczniki
        "javascript:alert('{id}')",  # nie http(s)
        "example.org/{id}",
    ],
)
def test_walidacja_szablonu(szablon):
    with pytest.raises(ValidationError):
        waliduj_szablon_url(szablon)


def test_jeden_identyfikator_na_serwis():
    autor = baker.make(Autor)
    Identyfikator_Autora.objects.create(autor=autor, typ=_typ("OpenAlex"), wartosc="A1")
    with pytest.raises(ValidationError, match="ma już identyfikator"):
        Identyfikator_Autora(
            autor=autor, typ=_typ("OpenAlex"), wartosc="A2"
        ).validate_constraints()


def test_strona_autora_pokazuje_identyfikatory(client):
    autor = baker.make(Autor)
    Identyfikator_Autora.objects.create(
        autor=autor,
        typ=_typ("Most Wiedzy"),
        wartosc="https://mostwiedzy.pl/pl/jan-kowalski,123456-0",
    )
    Identyfikator_Autora.objects.create(
        autor=autor,
        typ=_typ("Ludzie Nauki"),
        wartosc="https://ludzie.nauka.gov.pl/inny/adres/profilu",
    )
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Most Wiedzy" in tresc
    assert 'href="https://mostwiedzy.pl/pl/jan-kowalski,123456-0"' in tresc
    assert 'data-kopiuj="jan-kowalski,123456-0"' in tresc
    assert "Ludzie Nauki" in tresc
    assert 'href="https://ludzie.nauka.gov.pl/inny/adres/profilu"' in tresc
    # Kolejność wg słownika: Ludzie Nauki (10) przed Mostem Wiedzy (20).
    assert tresc.index("Ludzie Nauki") < tresc.index("Most Wiedzy")


def test_strona_autora_bez_identyfikatorow(client):
    autor = baker.make(Autor)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Most Wiedzy" not in tresc


def test_typu_w_uzyciu_nie_da_sie_usunac():
    from django.db.models import ProtectedError

    typ = _typ("OpenAlex")
    Identyfikator_Autora.objects.create(autor=baker.make(Autor), typ=typ, wartosc="A1")
    with pytest.raises(ProtectedError):
        typ.delete()


def test_autor_z_identyfikatorem_trafia_do_kosza():
    autor = baker.make(Autor)
    Identyfikator_Autora.objects.create(autor=autor, typ=_typ("OpenAlex"), wartosc="A1")
    autor.delete()
    assert Autor.deleted_objects.filter(pk=autor.pk).exists()
    assert Identyfikator_Autora.objects.filter(autor_id=autor.pk).exists()


# --- moduł redagowania ---------------------------------------------------


def test_slownik_w_adminie(admin_client):
    res = admin_client.get(reverse("admin:bpp_typ_identyfikatora_autora_changelist"))
    assert res.status_code == 200
    assert "Most Wiedzy" in res.content.decode()


def test_dodanie_typu_przez_admina(admin_client):
    res = admin_client.post(
        reverse("admin:bpp_typ_identyfikatora_autora_add"),
        {
            "nazwa": "Mój serwis",
            "szablon_url": "https://example.org/profil/{id}",
            "podpowiedz": "",
        },
    )
    assert res.status_code == 302, res.content.decode()
    typ = _typ("Mój serwis")
    assert typ.url_dla("abc") == "https://example.org/profil/abc"
    # kolejność ustawia się przeciąganiem na liście; nowy typ trafia na koniec
    assert typ.kolejnosc == max(
        Typ_Identyfikatora_Autora.objects.values_list("kolejnosc", flat=True)
    )


def _dane_profilu(**kw):
    dane = {
        "biogram": "",
        "www": "",
        "wos_researcherid": "",
        "scopus_author_id": "",
        "google_scholar_id": "",
        "url_profilu_uczelni": "",
        "wybrane_publikacje-TOTAL_FORMS": "0",
        "wybrane_publikacje-INITIAL_FORMS": "0",
        "identyfikatory-TOTAL_FORMS": "0",
        "identyfikatory-INITIAL_FORMS": "0",
    }
    return {**dane, **kw}


def test_inline_w_profilu_autora(admin_client):
    autor = baker.make(Autor, nazwisko="Kowalska", imiona="Ewa")
    url = reverse("admin:bpp_profilautora_change", args=[autor.pk])
    assert "identyfikatory-TOTAL_FORMS" in admin_client.get(url).content.decode()

    res = admin_client.post(
        url,
        _dane_profilu(
            **{
                "identyfikatory-TOTAL_FORMS": "1",
                "identyfikatory-0-typ": str(_typ("Most Wiedzy").pk),
                "identyfikatory-0-wartosc": "https://mostwiedzy.pl/pl/ewa-k,9-0/bio",
            }
        ),
    )
    assert res.status_code == 302, res.content.decode()
    assert list(autor.identyfikatory.values_list("wartosc", flat=True)) == ["ewa-k,9-0"]
    # Identyfikatory trafiają do historii wersji autora.
    wersja = Version.objects.get_for_object(autor).first()
    assert wersja.revision.version_set.filter(
        content_type__model="identyfikator_autora"
    ).exists()


def test_inline_w_adminie_autora(admin_client):
    autor = baker.make(Autor)
    tresc = admin_client.get(
        reverse("admin:bpp_autor_change", args=[autor.pk])
    ).content.decode()
    assert "identyfikatory-TOTAL_FORMS" in tresc


# --- samodzielna edycja profilu przez autora -----------------------------


def _user_z_autorem(django_user_model):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(
        username="autor-fd708", password="x", email="fd708@example.com"
    )
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
    return user, autor


def test_autor_sam_wpisuje_identyfikator(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    url = reverse("bpp:profil-edycja")
    pole = f"identyfikator_{_typ('Ludzie Nauki').pk}"

    tresc = client.get(url).content.decode()
    assert f'name="{pole}"' in tresc

    client.post(url, {"zapisz": "profile", pole: "abc123"})
    assert autor.identyfikatory.get().wartosc == "abc123"

    # Puste pole usuwa identyfikator.
    client.post(url, {"zapisz": "profile", pole: ""})
    assert not autor.identyfikatory.exists()


def test_pole_nieobecne_w_danych_nie_kasuje_identyfikatora(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    Identyfikator_Autora.objects.create(autor=autor, typ=_typ("OpenAlex"), wartosc="A1")
    client.force_login(user)
    client.post(reverse("bpp:profil-edycja"), {"biogram": "B"})
    assert autor.identyfikatory.get().wartosc == "A1"
    # Pominięte pole nie jest też zapisane w historii jako zmiana.
    komentarz = Version.objects.get_for_object(autor).first().revision.comment
    assert "Biogram" in komentarz
    assert "OpenAlex" not in komentarz


def test_podglad_pokazuje_niezapisany_identyfikator(
    client, django_user_model, uczelnia
):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    pole = f"identyfikator_{_typ('OpenAlex').pk}"
    tresc = client.post(
        reverse("bpp:profil-podglad"), {pole: "A5023888391"}
    ).content.decode()
    assert 'href="https://openalex.org/A5023888391"' in tresc
    assert not autor.identyfikatory.exists()
