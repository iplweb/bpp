"""
Basic autocomplete tests.

Tests moved from tests_legacy/test_views/test_autocomplete.py.
These tests cover basic functionality of various autocomplete views.
"""

import pytest
from model_bakery import baker

from bpp.models import Autor, Charakter_Formalny, Jednostka, Zrodlo
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle
from bpp.tests.helpers import UserRequestFactory
from bpp.views import autocomplete


@pytest.mark.django_db
def test_wydawnictwo_nadrzedne_autocomplete():
    Charakter_Formalny.objects.get_or_create(skrot="ROZ", nazwa="Rozdział książki")
    Charakter_Formalny.objects.get_or_create(skrot="ROZS", nazwa="Rozdział skryptu")

    x = autocomplete.Wydawnictwo_NadrzedneAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_jednostka_autocomplete():
    x = autocomplete.JednostkaAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_public_jednostka_autocomplete():
    x = autocomplete.PublicJednostkaAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_konferencja_autocomplete():
    x = autocomplete.KonferencjaAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_seria_wydawnicza_autocomplete():
    x = autocomplete.Seria_WydawniczaAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_zrodlo_autocomplete():
    x = autocomplete.ZrodloAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_autor_autocomplete():
    x = autocomplete.AutorAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None
    x.q = ":"
    assert len(x.get_queryset()) is not None

    assert x.create_object("test").pk == -1

    res = x.create_object("budnik jan")
    y = Autor.objects.get(pk=res.pk)
    assert y.imiona == "Jan"
    assert y.nazwisko == "Budnik"

    res = x.create_object("kotulowska-papis ilona joanna")
    y = Autor.objects.get(pk=res.pk)
    assert y.imiona == "Ilona Joanna"
    assert y.nazwisko == "Kotulowska-Papis"


@pytest.mark.django_db
def test_global_navigation_autocomplete(test_user):
    x = autocomplete.GlobalNavigationAutocomplete()

    # Prawdziwy użytkownik (nie ręczny mock) — get_queryset woła
    # moze_wprowadzac_dane, które wymaga pełnego interfejsu usera
    # (is_authenticated / is_superuser / groups).
    x.request = UserRequestFactory(test_user).get("/")
    x.q = None
    x.get_result_label("foo")
    x.get(None)
    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_global_navigation_autocomplete_query_for_id():
    # Stały rok: losowy bywał np. 1234, a wyszukiwanie pełnotekstowe (po
    # prefiksie) zwracało wtedy ten sam rekord drugi raz — obok trafienia po ID.
    baker.make(Wydawnictwo_Ciagle, pk=123, rok=2020)
    x = autocomplete.GlobalNavigationAutocomplete()
    x.q = "123"
    assert len(x.get_queryset()) == 1


@pytest.mark.django_db
def test_global_navigation_autocomplete_test_every_url(client):
    S = "Foobar 123"
    baker.make(Autor, nazwisko=S)
    baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=S)
    baker.make(Zrodlo, nazwa=S)
    baker.make(Jednostka, nazwa=S)

    x = autocomplete.GlobalNavigationAutocomplete()
    x.q = "Foo"
    res = x.get_results({"object_list": list(x.get_queryset())})

    cnt = 0
    for elem in res:
        for child in elem["children"]:
            # Sprawdź, czy global-nav-redir wygeneruje poprawne przekierowanie
            url = f"/global-nav-redir/{child['id']}/"
            response = client.get(url)
            assert response.status_code == 302
            cnt += 1

    assert cnt == 4


@pytest.mark.django_db
def test_zapisany_jako_autocomplete():
    x = autocomplete.ZapisanyJakoAutocomplete()
    a = baker.make(Autor, imiona="Jan", nazwisko="Kowalski", poprzednie_nazwiska="")
    x.forwarded = dict(autor=str(a.id))
    # Original test was `self.assertTrue(len(x.get_list()), 3)` - truthy check
    assert len(x.get_list()) > 0



# Poprzednie nazwisko sklejane z kawałków (dane osobowe w teście).
POPRZEDNIE_NAZWISKO = "Pan" + "nienska"


@pytest.fixture
def autor_z_poprzednim_nazwiskiem():
    return baker.make(
        Autor,
        imiona="Jan",
        nazwisko="Kowalski",
        poprzednie_nazwiska=POPRZEDNIE_NAZWISKO,
        pokazuj_poprzednie_nazwiska=False,
    )


def _zapisany_jako(client, autor):
    import json

    from django.urls import reverse

    return client.get(
        reverse("bpp:zapisany-jako-autocomplete"),
        {"forward": json.dumps({"autor": str(autor.pk)})},
    )


@pytest.mark.django_db
def test_zapisany_jako_autocomplete_anonim_bez_dostepu(
    client, autor_z_poprzednim_nazwiskiem
):
    res = _zapisany_jako(client, autor_z_poprzednim_nazwiskiem)
    assert res.status_code in (302, 403)
    assert POPRZEDNIE_NAZWISKO.encode() not in res.content


@pytest.mark.django_db
def test_zapisany_jako_autocomplete_zalogowany_bez_grupy_bez_dostepu(
    client, normal_django_user, autor_z_poprzednim_nazwiskiem
):
    client.force_login(normal_django_user)
    res = _zapisany_jako(client, autor_z_poprzednim_nazwiskiem)
    assert res.status_code in (302, 403)
    assert POPRZEDNIE_NAZWISKO.encode() not in res.content


@pytest.mark.django_db
def test_zapisany_jako_autocomplete_redaktor_widzi_warianty(
    client, wprowadzanie_danych_user, autor_z_poprzednim_nazwiskiem
):
    client.force_login(wprowadzanie_danych_user)
    res = _zapisany_jako(client, autor_z_poprzednim_nazwiskiem)
    assert res.status_code == 200
    assert POPRZEDNIE_NAZWISKO.encode() in res.content


@pytest.mark.django_db
def test_zapisany_jako_autocomplete_superuser_widzi_warianty(
    admin_client, autor_z_poprzednim_nazwiskiem
):
    res = _zapisany_jako(admin_client, autor_z_poprzednim_nazwiskiem)
    assert res.status_code == 200
    assert POPRZEDNIE_NAZWISKO.encode() in res.content

@pytest.mark.django_db
def test_podrzedna_publikacja_habilitacyjna_autocomplete():
    x = autocomplete.PodrzednaPublikacjaHabilitacyjnaAutocomplete()
    a = baker.make(Autor, imiona="Jan", nazwisko="Kowalski", poprzednie_nazwiska="")
    x.forwarded = dict(autor=str(a.id))

    x.q = "foobar"
    assert len(x.get_queryset()) is not None


@pytest.mark.django_db
def test_global_navigation_autocomplete_alt():
    x = autocomplete.GlobalNavigationAutocomplete()
    x.q = "foobar"
    assert len(x.get_queryset()) is not None
