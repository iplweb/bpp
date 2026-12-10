"""Dawny slug obiektu z publiczną stroną → 301 na bieżący adres
(``bpp.stary_slug``)."""

import importlib

import pytest
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, StarySlug, Uczelnia, Wydawca, Zrodlo

pytestmark = pytest.mark.django_db


def _historia(obiekt):
    return set(
        StarySlug.objects.filter(
            content_type=ContentType.objects.get_for_model(obiekt),
            object_id=obiekt.pk,
        ).values_list("slug", flat=True)
    )


def _zmien_slug(obiekt, pole, wartosc):
    """Zmień pole, z którego powstaje slug, i każ AutoSlugField wyliczyć
    go od nowa (jak ``rebuild_slugs``)."""
    stary = obiekt.slug
    setattr(obiekt, pole, wartosc)
    obiekt.slug = None
    obiekt.save()
    obiekt.refresh_from_db()
    assert obiekt.slug != stary
    return stary


def _sprawdz_przekierowanie(client, nazwa_url, stary, nowy):
    res = client.get(reverse(f"bpp:{nazwa_url}", args=(stary,)))
    assert res.status_code == 301
    assert res["Location"] == reverse(f"bpp:{nazwa_url}", args=(nowy,))


def test_autor_dawny_slug_przekierowuje(client):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Dawny", slug="")
    stary = _zmien_slug(autor, "nazwisko", "Obecny")

    _sprawdz_przekierowanie(client, "browse_autor", stary, autor.slug)
    assert client.get(autor.get_absolute_url()).status_code == 200


def test_jednostka_dawny_slug_przekierowuje(client, jednostka):
    stary = _zmien_slug(jednostka, "nazwa", "Jednostka Po Zmianie Nazwy")

    _sprawdz_przekierowanie(client, "browse_jednostka", stary, jednostka.slug)

    # Dawny adres wydziału (``/wydzial/<slug>/``) prosto na bieżący.
    res = client.get(reverse("bpp:browse_wydzial", args=(stary,)))
    assert res.status_code == 301
    assert res["Location"] == reverse("bpp:browse_jednostka", args=(jednostka.slug,))


def test_jednostka_z_ujemnym_pk_zapisuje_dawny_slug(uczelnia):
    """Jednostki ze starych wdrożeń mają ujemne pk („Błędna”) — zmiana ich
    sluga nie może kończyć się błędem zapisu historii."""
    from bpp.models import Jednostka

    jednostka = baker.make(
        Jednostka, pk=-7, nazwa="Jednostka Błędna", uczelnia=uczelnia
    )

    stary = _zmien_slug(jednostka, "nazwa", "Jednostka Błędna Po Zmianie")

    assert _historia(jednostka) == {stary}


def test_zrodlo_dawny_slug_przekierowuje(client):
    zrodlo = baker.make(Zrodlo, nazwa="Czasopismo Dawne")
    stary = _zmien_slug(zrodlo, "nazwa", "Czasopismo Obecne")

    _sprawdz_przekierowanie(client, "browse_zrodlo", stary, zrodlo.slug)


def test_wydawca_dawny_slug_przekierowuje(client):
    wydawca = Wydawca.objects.create(nazwa="Wydawnictwo Dawne")
    stary = _zmien_slug(wydawca, "nazwa", "Wydawnictwo Obecne")

    _sprawdz_przekierowanie(client, "browse_wydawca", stary, wydawca.slug)


def test_uczelnia_dawny_slug_przekierowuje_takze_artykul(client, uczelnia):
    stary = _zmien_slug(uczelnia, "skrot", "NOWA")

    _sprawdz_przekierowanie(client, "browse_uczelnia", stary, uczelnia.slug)

    res = client.get(reverse("bpp:browse_artykul", args=(stary, "jakis-artykul")))
    assert res.status_code == 301
    assert res["Location"] == reverse(
        "bpp:browse_artykul", args=(uczelnia.slug, "jakis-artykul")
    )


def test_przekierowanie_zachowuje_query_string(client):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Dawny", slug="")
    stary = _zmien_slug(autor, "nazwisko", "Obecny")

    res = client.get(reverse("bpp:browse_autor", args=(stary,)) + "?a=1&b=2")

    assert res.status_code == 301
    assert res["Location"] == autor.get_absolute_url() + "?a=1&b=2"


def test_zapis_bez_zmiany_sluga_nie_tworzy_historii():
    autor = baker.make(Autor, imiona="Jan", nazwisko="Staly", slug="")
    autor.nazwisko = "Staly"
    autor.save()
    autor.save(update_fields=["nazwisko"])

    assert _historia(autor) == set()


def test_rebuild_slugs_zapisuje_dawne_slugi(client, jednostka):
    # Nazwa zmieniona — slug zostaje dawny, dopóki ``rebuild_slugs`` go
    # nie przeliczy.
    jednostka.nazwa = "Jednostka Przemianowana"
    jednostka.save()
    stary = jednostka.slug

    call_command("rebuild_slugs")

    jednostka.refresh_from_db()
    assert jednostka.slug != stary
    assert _historia(jednostka) == {stary}
    _sprawdz_przekierowanie(client, "browse_jednostka", stary, jednostka.slug)


def test_migracja_ukrytych_poprzednich_nazwisk_zapisuje_dawny_slug(client):
    autor = baker.make(
        Autor,
        imiona="Zofia",
        nazwisko="Obecna",
        poprzednie_nazwiska="Przedslubna",
        pokazuj_poprzednie_nazwiska=False,
        slug="",
    )
    stary = "Zofia-Obecna-Przedslubna"
    Autor.objects.filter(pk=autor.pk).update(slug=stary)

    migracja = importlib.import_module(
        "bpp.migrations.0563_autor_slug_bez_ukrytych_poprzednich_nazwisk"
    )
    migracja.usun_ukryte_poprzednie_nazwiska_ze_slugow(apps, None)

    autor.refresh_from_db()
    assert autor.slug == "Zofia-Obecna"
    assert _historia(autor) == {stary}
    _sprawdz_przekierowanie(client, "browse_autor", stary, autor.slug)


def test_zapis_autora_z_ukrytym_poprzednim_nazwiskiem_zapisuje_dawny_slug():
    autor = baker.make(
        Autor,
        imiona="Zofia",
        nazwisko="Obecna",
        poprzednie_nazwiska="Przedslubna",
        pokazuj_poprzednie_nazwiska=False,
        slug="",
    )
    stary = "Zofia-Obecna-Przedslubna"
    Autor.objects.filter(pk=autor.pk).update(slug=stary)
    autor.refresh_from_db()

    autor.save()

    assert autor.slug == "Zofia-Obecna"
    assert _historia(autor) == {stary}


def test_nowy_obiekt_nie_przejmuje_dawnego_sluga_innego(client):
    pierwszy = baker.make(Autor, imiona="Jan", nazwisko="Wspolny", slug="")
    stary = _zmien_slug(pierwszy, "nazwisko", "Inny")
    assert _historia(pierwszy) == {stary}

    # Nowy obiekt o tej samej nazwie NIE dostaje dawnego sluga pierwszego —
    # stare linki dalej prowadzą do pierwszego, nowy ma kolejny wariant.
    drugi = baker.make(Autor, imiona="Jan", nazwisko="Wspolny", slug="")
    assert drugi.slug == f"{stary}-2"
    assert _historia(pierwszy) == {stary}

    res = client.get(reverse("bpp:browse_autor", args=(stary,)))
    assert res.status_code == 301
    assert res["Location"] == pierwszy.get_absolute_url()


@pytest.mark.parametrize(
    ("model", "pole", "wartosc_1", "wartosc_2"),
    [
        (Zrodlo, "nazwa", "Czasopismo Wspolne", "Czasopismo Inne"),
        (Wydawca, "nazwa", "Wydawca Wspolny", "Wydawca Inny"),
    ],
)
def test_dawny_slug_zajety_takze_dla_innych_modeli(model, pole, wartosc_1, wartosc_2):
    pierwszy = baker.make(model, **{pole: wartosc_1})
    stary = _zmien_slug(pierwszy, pole, wartosc_2)

    drugi = baker.make(model, **{pole: wartosc_1})

    assert drugi.slug != stary
    assert _historia(pierwszy) == {stary}


def test_zapis_obiektu_z_biezacym_slugiem_z_historii_go_nie_zmienia():
    """Obiekt, który JUŻ ma slug obecny w historii innego (np. dane sprzed
    tej zmiany), zachowuje go przy zapisie — bieżący slug wygrywa."""
    pierwszy = baker.make(Autor, imiona="Jan", nazwisko="Pierwszy", slug="")
    drugi = baker.make(Autor, imiona="Jan", nazwisko="Drugi", slug="")
    StarySlug.objects.create(
        content_type=ContentType.objects.get_for_model(Autor),
        object_id=pierwszy.pk,
        slug=drugi.slug,
    )
    slug = drugi.slug

    drugi.save()

    drugi.refresh_from_db()
    assert drugi.slug == slug


def test_biezacy_slug_wygrywa_nawet_z_wpisem_w_historii(client):
    pierwszy = baker.make(Autor, imiona="Jan", nazwisko="Pierwszy", slug="")
    drugi = baker.make(Autor, imiona="Jan", nazwisko="Drugi", slug="")
    StarySlug.objects.create(
        content_type=ContentType.objects.get_for_model(Autor),
        object_id=pierwszy.pk,
        slug=drugi.slug,
    )

    res = client.get(drugi.get_absolute_url())

    assert res.status_code == 200
    assert res.context["object"] == drugi


def test_powrot_do_dawnego_sluga_czysci_historie(client):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Tam", slug="")
    pierwotny = _zmien_slug(autor, "nazwisko", "Zpowrotem")
    posredni = _zmien_slug(autor, "nazwisko", "Tam")

    assert autor.slug == pierwotny
    assert _historia(autor) == {posredni}
    assert client.get(autor.get_absolute_url()).status_code == 200


def test_obiekt_w_koszu_pod_dawnym_slugiem_404(client):
    zrodlo = baker.make(Zrodlo, nazwa="Czasopismo Dawne")
    stary = _zmien_slug(zrodlo, "nazwa", "Czasopismo Obecne")

    zrodlo.delete()

    assert client.get(reverse("bpp:browse_zrodlo", args=(stary,))).status_code == 404
    # Bieżący adres — jak dotąd: 410 dla rekordu w koszu.
    assert client.get(zrodlo.get_absolute_url()).status_code == 410


def test_autor_ze_schowana_strona_pod_dawnym_slugiem_404(client, admin_client):
    autor = baker.make(
        Autor,
        imiona="Jan",
        nazwisko="Dawny",
        slug="",
        pokazuj_strone_autora=False,
        pokazuj_w_wyszukiwaniu=False,
        pokazuj_w_indeksie=False,
    )
    stary = _zmien_slug(autor, "nazwisko", "Schowany")
    url = reverse("bpp:browse_autor", args=(stary,))

    assert client.get(url).status_code == 404
    # Redaktor widzi schowaną stronę pod bieżącym adresem — i pod dawnym.
    assert admin_client.get(url).status_code == 301


def test_nieznany_slug_dalej_404(client):
    for nazwa_url in ("browse_autor", "browse_jednostka", "browse_wydzial"):
        res = client.get(reverse(f"bpp:{nazwa_url}", args=("nie-bylo",)))
        assert res.status_code == 404, nazwa_url


def test_trwale_skasowanie_obiektu_usuwa_historie():
    zrodlo = baker.make(Zrodlo, nazwa="Czasopismo Dawne")
    _zmien_slug(zrodlo, "nazwa", "Czasopismo Do Skasowania")
    assert _historia(zrodlo)

    zrodlo.delete()
    Zrodlo.global_objects.get(pk=zrodlo.pk).hard_delete()

    assert _historia(zrodlo) == set()


def test_uczelnia_w_koszu_pod_dawnym_slugiem_404(client):
    uczelnia = baker.make(Uczelnia, nazwa="Uczelnia Dawna", skrot="UDA")
    stary = _zmien_slug(uczelnia, "skrot", "UOB")

    uczelnia.delete()

    res = client.get(reverse("bpp:browse_uczelnia", args=(stary,)))
    assert res.status_code == 404
