"""FD 669: strona jednostki, lista jednostek i strona pracy po angielsku.

Język wybiera ciasteczko ``django_language``. Etykiety strony są tłumaczone,
dane z bazy (tytuły, nazwy jednostek) zostają w brzmieniu z bazy. Gdy praca
ma streszczenie po angielsku, na stronie angielskiej jest ono pierwsze.
"""

import pytest
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jednostka, Jezyk, RodzajJednostki
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle_Streszczenie


def _pobierz(client, url, jezyk=None):
    if jezyk:
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode("utf-8")


@pytest.fixture
def wydzial_strukturalny(uczelnia):
    """Węzeł w stylu wydziałowym z dwiema podjednostkami (bez przekierowania)."""
    rodzaj, _ = RodzajJednostki.objects.get_or_create(
        nazwa="Wydział", defaults={"pokazuj_strukture_podjednostek": True}
    )
    if not rodzaj.pokazuj_strukture_podjednostek:
        rodzaj.pokazuj_strukture_podjednostek = True
        rodzaj.save()
    wezel = Jednostka.objects.create(
        nazwa="Wydział FD669", uczelnia=uczelnia, parent=None, rodzaj=rodzaj
    )
    for numer in (1, 2):
        Jednostka.objects.create(
            nazwa=f"Katedra FD669 nr {numer}",
            skrot=f"KF{numer}",
            parent=wezel,
            uczelnia=uczelnia,
            aktualna=True,
            widoczna=True,
        )
    return wezel


# --- Strona jednostki ---------------------------------------------------------


@pytest.mark.django_db
def test_jednostka_po_angielsku(client, jednostka):
    tresc = _pobierz(
        client, reverse("bpp:browse_jednostka", args=(jednostka.slug,)), "en"
    )
    assert "Show all publications" in tresc
    assert "Search publications" in tresc
    assert "Embed this unit&#x27;s publications" in tresc or (
        "Embed this unit's publications" in tresc
    )
    # Nazwa jednostki z bazy bez zmian.
    assert jednostka.nazwa in tresc
    assert "Pokaż wszystkie publikacje" not in tresc


@pytest.mark.django_db
def test_jednostka_po_polsku_bez_zmian(client, jednostka):
    url = reverse("bpp:browse_jednostka", args=(jednostka.slug,))
    for jezyk in (None, "pl"):
        tresc = _pobierz(client, url, jezyk)
        assert "Pokaż wszystkie publikacje" in tresc
        assert "Wyszukaj publikacje" in tresc
        assert "Show all publications" not in tresc


@pytest.mark.django_db
def test_jednostka_strukturalna_cache_fragmentu_nie_miesza_jezykow(
    client, wydzial_strukturalny
):
    """Najpierw render PL (rozgrzewa fragment-cache), potem EN tej samej strony."""
    url = reverse("bpp:browse_jednostka", args=(wydzial_strukturalny.slug,))

    tresc_pl = _pobierz(client, url, "pl")
    assert "<div>Jednostki aktualne</div>" in tresc_pl

    tresc_en = _pobierz(client, url, "en")
    assert "<div>Current units</div>" in tresc_en
    assert "<div>Jednostki aktualne</div>" not in tresc_en

    # I z powrotem: polski nie dostaje angielskiego fragmentu.
    tresc_pl_znowu = _pobierz(client, url, "pl")
    assert "<div>Jednostki aktualne</div>" in tresc_pl_znowu
    assert "Current units" not in tresc_pl_znowu


# --- Lista jednostek ----------------------------------------------------------


@pytest.mark.django_db
def test_lista_jednostek_po_angielsku(client, jednostka):
    tresc = _pobierz(client, reverse("bpp:browse_jednostki"), "en")
    assert "Index of units" in tresc
    assert jednostka.nazwa in tresc
    assert "Indeks jednostek" not in tresc


@pytest.mark.django_db
def test_lista_jednostek_po_polsku_bez_zmian(client, jednostka):
    tresc = _pobierz(client, reverse("bpp:browse_jednostki"))
    assert "Indeks jednostek" in tresc
    assert "Index of units" not in tresc


# --- Strona pracy -------------------------------------------------------------


def _url_pracy(praca):
    ct = ContentType.objects.get_for_model(praca)
    return reverse("bpp:browse_praca", args=(ct.pk, praca.pk))


@pytest.fixture
def praca_ze_streszczeniami(wydawnictwo_ciagle, jezyki):
    polski = Jezyk.objects.get(skrot_crossref="pl")
    angielski = Jezyk.objects.get(skrot_crossref="en")
    baker.make(
        Wydawnictwo_Ciagle_Streszczenie,
        rekord=wydawnictwo_ciagle,
        jezyk_streszczenia=polski,
        streszczenie="Polskie streszczenie FD669.",
    )
    baker.make(
        Wydawnictwo_Ciagle_Streszczenie,
        rekord=wydawnictwo_ciagle,
        jezyk_streszczenia=angielski,
        streszczenie="English abstract FD669.",
    )
    return wydawnictwo_ciagle


@pytest.mark.django_db
def test_praca_po_angielsku(client, wydawnictwo_ciagle):
    tresc = _pobierz(client, _url_pracy(wydawnictwo_ciagle), "en")
    for tekst in (
        "Bibliographic description",
        "Publication details",
        "Year:",
        "Publication type:",
        "MNiSW points",
        "Impact Factor",
        "Identifiers",
    ):
        assert tekst in tresc, tekst
    assert "Szczegóły publikacji" not in tresc


@pytest.mark.django_db
def test_praca_po_polsku_bez_zmian(client, wydawnictwo_ciagle):
    tresc = _pobierz(client, _url_pracy(wydawnictwo_ciagle))
    assert "Szczegóły publikacji" in tresc
    assert "Punkty MNiSW" in tresc
    assert "Publication details" not in tresc


@pytest.mark.django_db
def test_praca_angielskie_streszczenie_pierwsze_po_angielsku(
    client, praca_ze_streszczeniami
):
    url = _url_pracy(praca_ze_streszczeniami)

    tresc_en = _pobierz(client, url, "en")
    assert "Abstracts" in tresc_en
    # Tylko treść strony — metadane cytowań w <head> mają stałą kolejność.
    tresc_en = tresc_en.split('id="main-content"', 1)[1]
    assert tresc_en.index("English abstract FD669.") < tresc_en.index(
        "Polskie streszczenie FD669."
    )


@pytest.mark.django_db
def test_praca_po_polsku_kolejnosc_streszczen_bez_zmian(
    client, praca_ze_streszczeniami
):
    from bpp.templatetags.jezyk_danych import jezyk_angielski

    oczekiwana = [s.streszczenie for s in praca_ze_streszczeniami.streszczenia.all()]
    tresc = _pobierz(client, _url_pracy(praca_ze_streszczeniami), "pl")
    tresc = tresc.split('id="main-content"', 1)[1]
    pozycje = [tresc.index(s) for s in oczekiwana]
    assert pozycje == sorted(pozycje)
    assert jezyk_angielski(Jezyk.objects.get(skrot_crossref="en"))
    assert not jezyk_angielski(Jezyk.objects.get(skrot_crossref="pl"))


@pytest.mark.django_db
def test_pelny_rekord_po_angielsku(client, wydawnictwo_ciagle):
    if not wydawnictwo_ciagle.slug:
        pytest.skip("rekord bez sluga")
    from bpp.models.cache import Rekord

    rekord = Rekord.objects.get_original(wydawnictwo_ciagle)
    tresc = _pobierz(
        client,
        reverse("bpp:browse_praca_pelny_rekord", args=(rekord.slug,)),
        "en",
    )
    assert "Full record (Dublin Core)" in tresc
    assert "Show simple record" in tresc
