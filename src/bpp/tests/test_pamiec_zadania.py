"""Pamięć na czas żądania (``bpp.util.pamiec_zadania``) i jej użycia."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from model_bakery import baker

from bpp.models import Jednostka
from bpp.templatetags.user_in_group import has_group
from bpp.util.pamiec_zadania import PamiecZadaniaMiddleware, zapamietaj


def _w_zadaniu(funkcja):
    """Uruchom ``funkcja()`` tak, jakby była wołana podczas żądania."""
    wynik = {}

    def widok(request):
        wynik["wartosc"] = funkcja()

    PamiecZadaniaMiddleware(widok)(object())
    return wynik["wartosc"]


def test_poza_zadaniem_liczy_za_kazdym_razem():
    wywolania = []

    def oblicz():
        wywolania.append(1)
        return len(wywolania)

    assert zapamietaj("klucz", oblicz) == 1
    assert zapamietaj("klucz", oblicz) == 2


def test_w_zadaniu_liczy_raz_a_po_zadaniu_zapomina():
    wywolania = []

    def oblicz():
        wywolania.append(1)
        return len(wywolania)

    assert _w_zadaniu(lambda: [zapamietaj("k", oblicz) for _ in range(3)]) == [
        1,
        1,
        1,
    ]
    # Następne żądanie zaczyna od pustej pamięci.
    assert _w_zadaniu(lambda: zapamietaj("k", oblicz)) == 2


def test_wyjatek_nie_jest_zapamietywany():
    proby = []

    def oblicz():
        proby.append(1)
        if len(proby) == 1:
            raise LookupError
        return "ok"

    def w_zadaniu():
        with pytest.raises(LookupError):
            zapamietaj("k", oblicz)
        return zapamietaj("k", oblicz)

    assert _w_zadaniu(w_zadaniu) == "ok"


@pytest.mark.django_db
def test_str_jednostek_czyta_uczelnie_raz_na_zadanie(uczelnia, settings):
    settings.DJANGO_BPP_SKROT_WYDZIALU_W_NAZWIE_JEDNOSTKI = True
    jednostki_pk = [
        baker.make(Jednostka, uczelnia=uczelnia, nazwa=f"J{i}").pk for i in range(3)
    ]

    def nazwy():
        # Świeże obiekty — bez cache'u FK na instancjach.
        jednostki = list(Jednostka.objects.filter(pk__in=jednostki_pk))
        with CaptureQueriesContext(connection) as zapytania:
            [str(j) for j in jednostki]
        return [
            q["sql"] for q in zapytania.captured_queries if "bpp_uczelnia" in q["sql"]
        ]

    assert len(_w_zadaniu(nazwy)) == 1


@pytest.mark.django_db
def test_has_group_anonim_bez_zapytan():
    with CaptureQueriesContext(connection) as zapytania:
        assert has_group(AnonymousUser(), "wprowadzanie danych") is False
    assert zapytania.captured_queries == []


@pytest.mark.django_db
def test_has_group_zalogowany(normal_django_user):
    grupa = Group.objects.create(name="grupa-testowa")
    assert has_group(normal_django_user, "grupa-testowa") is False

    normal_django_user.groups.add(grupa)
    normal_django_user.__dict__.pop("cached_groups", None)
    assert has_group(normal_django_user, "grupa-testowa") is True
    # Grupa, której nie ma w bazie — False, nie wyjątek.
    assert has_group(normal_django_user, "nie-ma-takiej-grupy") is False
