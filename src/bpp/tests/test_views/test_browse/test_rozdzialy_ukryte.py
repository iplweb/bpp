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


# --- Kierunek odwrotny: jawny rozdział ukrytej książki ---------------------------


@pytest.fixture
def jawny_rozdzial_ukrytej_ksiazki(uczelnia, denorms):
    ukryty = baker.make(Status_Korekty, nazwa="ukryta-ksiazka-test")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia, status_korekty=ukryty, podglad=True
    )
    ksiazka = baker.make(
        Wydawnictwo_Zwarte,
        tytul_oryginalny="Ksiazka tajna",
        szczegoly="Szczegoly ksiazki QWERTY",
        status_korekty=ukryty,
    )
    rozdzial = baker.make(
        Wydawnictwo_Zwarte,
        wydawnictwo_nadrzedne=ksiazka,
        tytul_oryginalny="Rozdzial jawny ukrytej",
        informacje="",
        szczegoly="",
    )
    denorms.flush()
    ksiazka.refresh_from_db()
    rozdzial.refresh_from_db()
    return ksiazka, reverse("bpp:browse_praca_by_slug", args=(rozdzial.slug,))


@pytest.mark.django_db
def test_anonim_nie_widzi_ukrytej_ksiazki_nadrzednej(
    client, jawny_rozdzial_ukrytej_ksiazki
):
    ksiazka, url = jawny_rozdzial_ukrytej_ksiazki

    res = client.get(url)

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Rozdzial jawny ukrytej" in tresc
    assert "Szczegoly ksiazki QWERTY" not in tresc
    assert ksiazka.slug not in tresc


@pytest.mark.django_db
def test_redaktor_widzi_ukryta_ksiazke_nadrzedna(
    admin_client, jawny_rozdzial_ukrytej_ksiazki
):
    ksiazka, url = jawny_rozdzial_ukrytej_ksiazki

    tresc = admin_client.get(url).content.decode()

    assert "Szczegoly ksiazki QWERTY" in tresc
    assert ksiazka.slug in tresc


@pytest.mark.django_db
def test_podpowiedz_nadrzednych_pomija_ksiazke_z_samymi_ukrytymi_rozdzialami(
    client, uczelnia
):
    """Publiczna podpowiedź wydawnictw nadrzędnych nie zdradza, że jawna
    książka ma rozdział o ukrytym statusie."""
    ukryty = baker.make(Status_Korekty, nazwa="ukryty-rozdzial-ac-test")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia, status_korekty=ukryty, podglad=True
    )
    ksiazka = baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Ksiazka ZXCV")
    rozdzial = baker.make(
        Wydawnictwo_Zwarte, wydawnictwo_nadrzedne=ksiazka, status_korekty=ukryty
    )
    url = reverse("bpp:public-wydawnictwo-nadrzedne-autocomplete")

    assert b"Ksiazka ZXCV" not in client.get(url, {"q": "ZXCV"}).content

    rozdzial.status_korekty = baker.make(Status_Korekty)
    rozdzial.save()
    assert b"Ksiazka ZXCV" in client.get(url, {"q": "ZXCV"}).content
