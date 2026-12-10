"""Ukryte poprzednie nazwiska (``pokazuj_poprzednie_nazwiska=False``) nie
pojawiają się w miejscach publicznych: indeks autorów, adres strony autora
(slug), mapa strony, API, podpowiedzi i globalna wyszukiwarka."""

import importlib

import pytest
from django.apps import apps
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor
from bpp.views.autocomplete.search_services import globalne_wyszukiwanie_autora
from django_bpp.sitemaps import AutorSitemap

pytestmark = pytest.mark.django_db

POPRZEDNIE = "Przedslubna"


def _autor(pokazuj, **kw):
    return baker.make(
        Autor,
        imiona="Zofia",
        nazwisko="Obecna",
        poprzednie_nazwiska=POPRZEDNIE,
        pokazuj_poprzednie_nazwiska=pokazuj,
        slug="",  # nadaje AutoSlugField, nie model_bakery
        **kw,
    )


def test_indeks_autorow_nie_pokazuje_ukrytego_poprzedniego_nazwiska(client):
    _autor(pokazuj=False)

    res = client.get(reverse("bpp:browse_autorzy"))

    tresc = res.content.decode()
    assert "Obecna" in tresc
    assert POPRZEDNIE not in tresc


def test_indeks_autorow_pokazuje_jawne_poprzednie_nazwisko(client):
    _autor(pokazuj=True)

    res = client.get(reverse("bpp:browse_autorzy"))

    assert POPRZEDNIE in res.content.decode()


@pytest.mark.parametrize("pokazuj", [True, False])
def test_metody_nazwy_respektuja_flage(pokazuj):
    autor = Autor(
        imiona="Zofia",
        nazwisko="Obecna",
        poprzednie_nazwiska=POPRZEDNIE,
        pokazuj_poprzednie_nazwiska=pokazuj,
    )
    for nazwa in (str(autor), autor.get_full_name()):
        assert (POPRZEDNIE in nazwa) is pokazuj
    assert (POPRZEDNIE in autor.get_full_name_surname_first()) is pokazuj


@pytest.mark.parametrize("pokazuj", [True, False])
def test_slug_nowego_autora_bez_poprzednich_nazwisk(pokazuj):
    autor = _autor(pokazuj=pokazuj)

    assert autor.slug == "Zofia-Obecna"


def test_wylaczenie_flagi_zmienia_slug_z_poprzednim_nazwiskiem():
    autor = _autor(pokazuj=True)
    # Slug nadany dawniej, gdy powstawał także z poprzednich nazwisk.
    Autor.objects.filter(pk=autor.pk).update(slug=f"Zofia-Obecna-{POPRZEDNIE}")
    autor.refresh_from_db()

    autor.pokazuj_poprzednie_nazwiska = False
    autor.save()

    autor.refresh_from_db()
    assert POPRZEDNIE not in autor.slug
    assert autor.slug.startswith("Zofia-Obecna")


def test_slug_z_jawnym_poprzednim_nazwiskiem_zostaje():
    autor = _autor(pokazuj=True)
    Autor.objects.filter(pk=autor.pk).update(slug=f"Zofia-Obecna-{POPRZEDNIE}")
    autor.refresh_from_db()

    autor.save()

    autor.refresh_from_db()
    assert autor.slug == f"Zofia-Obecna-{POPRZEDNIE}"


def test_migracja_zmienia_slugi_z_ukrytym_poprzednim_nazwiskiem():
    ukryty = _autor(pokazuj=False)
    jawny = _autor(pokazuj=True)
    zajety = baker.make(Autor, imiona="Zofia", nazwisko="Obecna", slug="")
    Autor.objects.filter(pk=ukryty.pk).update(slug=f"Zofia-Obecna-{POPRZEDNIE}-2")
    Autor.objects.filter(pk=jawny.pk).update(slug=f"Zofia-Obecna-{POPRZEDNIE}")
    Autor.objects.filter(pk=zajety.pk).update(slug="Zofia-Obecna")

    migracja = importlib.import_module(
        "bpp.migrations.0563_autor_slug_bez_ukrytych_poprzednich_nazwisk"
    )
    migracja.usun_ukryte_poprzednie_nazwiska_ze_slugow(apps, None)

    ukryty.refresh_from_db()
    jawny.refresh_from_db()
    assert POPRZEDNIE not in ukryty.slug
    assert ukryty.slug not in ("Zofia-Obecna", "")
    assert ukryty.slug.startswith("Zofia-Obecna-")
    assert jawny.slug == f"Zofia-Obecna-{POPRZEDNIE}"


def test_strona_autora_i_mapa_strony_bez_ukrytego_poprzedniego_nazwiska(client):
    autor = _autor(pokazuj=False)

    res = client.get(autor.get_absolute_url())

    assert res.status_code == 200
    assert POPRZEDNIE not in res.content.decode()
    adresy = [AutorSitemap().location(a) for a in AutorSitemap().items()]
    assert adresy
    assert not [a for a in adresy if POPRZEDNIE in a]


def test_api_bez_ukrytego_poprzedniego_nazwiska(client):
    autor = _autor(pokazuj=False)

    res = client.get(f"/api/v1/autor/{autor.pk}/")

    assert res.status_code == 200
    assert POPRZEDNIE not in res.content.decode()


def test_globalna_wyszukiwarka_etykieta_bez_ukrytego_poprzedniego_nazwiska():
    _autor(pokazuj=False)
    querysets = []

    globalne_wyszukiwanie_autora(querysets, "Obecna", tylko_wyszukiwalni=True)

    etykiety = [str(a) for qs in querysets for a in qs]
    assert etykiety
    assert not [e for e in etykiety if POPRZEDNIE in e]


@pytest.mark.parametrize("nowe_poprzednie", ["", "Inna"])
def test_wylaczenie_flagi_razem_ze_zmiana_poprzednich_nazwisk_zmienia_slug(
    nowe_poprzednie,
):
    """Wyłączenie flagi w tym samym zapisie co wyczyszczenie albo zmiana
    poprzednich nazwisk — slug z nazwiskiem zapisanym dotąd w bazie też jest
    nadawany od nowa."""
    autor = _autor(pokazuj=True)
    Autor.objects.filter(pk=autor.pk).update(slug=f"Zofia-Obecna-{POPRZEDNIE}")
    autor.refresh_from_db()

    autor.pokazuj_poprzednie_nazwiska = False
    autor.poprzednie_nazwiska = nowe_poprzednie
    autor.save()

    autor.refresh_from_db()
    assert POPRZEDNIE not in autor.slug
    assert autor.slug.startswith("Zofia-Obecna")


@pytest.mark.parametrize("szablon", ["autorzy.html", "autorzy_modern_bordered.html"])
def test_indeks_autorow_zalogowany_widzi_ukryte_poprzednie_nazwisko(
    client, django_user_model, uczelnia, szablon, monkeypatch
):
    """Opis pola: zalogowani widzą poprzednie nazwiska zawsze — także
    w indeksie autorów (w obu wariantach szablonu); anonim nie."""
    from bpp.views.browse import AutorzyView

    monkeypatch.setattr(AutorzyView, "template_name", f"browse/{szablon}")
    _autor(pokazuj=False)
    url = reverse("bpp:browse_autorzy")

    assert POPRZEDNIE not in client.get(url).content.decode()

    client.force_login(django_user_model.objects.create_user(username="czytelnik"))
    tresc = client.get(url).content.decode()
    assert f"Obecna ({POPRZEDNIE}) Zofia" in tresc
