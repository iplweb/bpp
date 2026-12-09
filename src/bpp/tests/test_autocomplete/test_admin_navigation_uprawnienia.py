"""Nawigacja admina podpowiada rekordy tylko modeli, które użytkownik może
oglądać (prawo ``view`` albo ``change``); sam ``is_staff`` nie wystarcza."""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Wydawnictwo_Ciagle

TYTUL = "Bardzo tajny tytul nawigacji"


@pytest.fixture
def pracownik(django_user_model):
    return django_user_model.objects.create_user(
        username="pracownik", password="has" + "lo-testowe-2", is_staff=True
    )


def _szukaj(client, q):
    res = client.get(reverse("bpp:admin-navigation-autocomplete"), {"q": q})
    assert res.status_code == 200
    return res.content.decode()


@pytest.mark.django_db
def test_nawigacja_bez_prawa_podgladu_nie_podpowiada_publikacji(client, pracownik):
    baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=TYTUL, rok=2024)
    baker.make(Autor, nazwisko="Nawigacyjny", imiona="Jan")
    client.force_login(pracownik)

    tresc = _szukaj(client, "tajny tytul")
    assert "tajny" not in tresc.lower()

    assert "Nawigacyjny" not in _szukaj(client, "Nawigacyjny")


@pytest.mark.django_db
def test_nawigacja_z_prawem_podgladu_podpowiada_publikacje(client, pracownik):
    w = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=TYTUL, rok=2024)
    w.opis_bibliograficzny_cache = TYTUL
    w.save()
    pracownik.user_permissions.add(
        Permission.objects.get(
            codename="view_wydawnictwo_ciagle", content_type__app_label="bpp"
        )
    )
    client.force_login(pracownik)

    assert TYTUL in _szukaj(client, str(w.pk))


@pytest.mark.django_db
def test_nawigacja_superuzytkownik_bez_zmian(admin_client):
    w = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=TYTUL, rok=2024)
    w.opis_bibliograficzny_cache = TYTUL
    w.save()

    assert TYTUL in _szukaj(admin_client, str(w.pk))
