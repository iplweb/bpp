"""Strona książki nie pokazuje rozdziałów o ukrytym statusie korekty
osobom bez uprawnień redaktorskich (ta sama reguła co strona rekordu)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Status_Korekty, Ukryj_Status_Korekty, Wydawnictwo_Zwarte


@pytest.fixture
def ksiazka_z_ukrytym_rozdzialem(wydawnictwo_zwarte, uczelnia, denorms):
    ukryty = baker.make(Status_Korekty, nazwa="ukryty-rozdzial-test")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia, status_korekty=ukryty, podglad=True
    )
    baker.make(
        Wydawnictwo_Zwarte,
        wydawnictwo_nadrzedne=wydawnictwo_zwarte,
        tytul_oryginalny="Rozdzial jawny",
        strony="1-10",
    )
    baker.make(
        Wydawnictwo_Zwarte,
        wydawnictwo_nadrzedne=wydawnictwo_zwarte,
        tytul_oryginalny="Rozdzial tajny",
        strony="11-20",
        status_korekty=ukryty,
    )
    denorms.flush()
    wydawnictwo_zwarte.refresh_from_db()
    return reverse("bpp:browse_praca_by_slug", args=(wydawnictwo_zwarte.slug,))


@pytest.mark.django_db
def test_anonim_nie_widzi_ukrytego_rozdzialu(client, ksiazka_z_ukrytym_rozdzialem):
    res = client.get(ksiazka_z_ukrytym_rozdzialem)

    assert res.status_code == 200
    assert b"Rozdzial jawny" in res.content
    assert b"Rozdzial tajny" not in res.content
    assert "Rekordy powiązane (1)" in res.content.decode()


@pytest.mark.django_db
def test_redaktor_widzi_ukryty_rozdzial(admin_client, ksiazka_z_ukrytym_rozdzialem):
    res = admin_client.get(ksiazka_z_ukrytym_rozdzialem)

    assert res.status_code == 200
    assert b"Rozdzial jawny" in res.content
    assert b"Rozdzial tajny" in res.content
