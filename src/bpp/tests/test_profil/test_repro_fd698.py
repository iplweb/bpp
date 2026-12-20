"""FD#698 i FD#666: opcje uczelni dla podstrony autora i strony głównej.

FD#698 (klient): uczelnia z niepełnymi danymi sprzed 2026 r. chce ukryć
historię zatrudnienia, metryki ewaluacyjne i przycisk „Raport za ostatnie
4 lata” na podstronie autora oraz pokazać na stronie głównej komunikat, że
baza jest uzupełniana. Wszystko jako opcje w ustawieniach uczelni —
domyślnie zachowanie bez zmian.

FD#666: sekcja „Historia zatrudnienia” nie pojawia się, gdy jedynym
miejscem zatrudnienia jest aktualna jednostka (powtarzałaby „Aktualna
jednostka”).
"""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka
from bpp.models.fields import OpcjaWyswietlaniaField

HISTORIA = "Historia zatrudnienia"
METRYKI = "Metryki ewaluacyjne"
RAPORT_4_LATA = "Raport za ostatnie 4 lata"

pytestmark = pytest.mark.django_db


def _tresc(client, url):
    resp = client.get(url)
    assert resp.status_code == 200
    return resp.content.decode()


def _ustaw(uczelnia, **opcje):
    for nazwa, wartosc in opcje.items():
        setattr(uczelnia, nazwa, wartosc)
    uczelnia.save()


@pytest.fixture
def autor_jedno_miejsce(uczelnia, jednostka):
    autor = baker.make(Autor)
    baker.make(
        Autor_Jednostka,
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=date(2020, 1, 1),
    )
    autor.refresh_from_db()
    assert autor.aktualna_jednostka_id == jednostka.pk
    return autor


@pytest.fixture
def autor_dwa_miejsca(uczelnia, jednostka, druga_jednostka):
    autor = baker.make(Autor)
    baker.make(
        Autor_Jednostka,
        autor=autor,
        jednostka=druga_jednostka,
        rozpoczal_prace=date(2010, 1, 1),
        zakonczyl_prace=date(2019, 12, 31),
    )
    baker.make(
        Autor_Jednostka,
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=date(2020, 1, 1),
    )
    autor.refresh_from_db()
    return autor


# --- FD#666: jedno miejsce zatrudnienia → bez sekcji historii -------------


def test_fd666_jedno_miejsce_bez_historii_zatrudnienia(client, autor_jedno_miejsce):
    tresc = _tresc(client, autor_jedno_miejsce.get_absolute_url())
    assert HISTORIA not in tresc
    # Jednostka nadal widoczna — w „Aktualna jednostka”.
    assert "Aktualna jednostka" in tresc
    assert autor_jedno_miejsce.aktualna_jednostka.nazwa in tresc


def test_fd666_dwa_miejsca_pokazuja_historie(client, autor_dwa_miejsca):
    assert HISTORIA in _tresc(client, autor_dwa_miejsca.get_absolute_url())


def test_fd666_jedyny_wpis_inna_jednostka_niz_aktualna_zostaje(
    client, uczelnia, jednostka, druga_jednostka
):
    # Jedyny wpis z datą to NIE aktualna jednostka (aktualną wyznacza wpis
    # bez daty) — historia jest jedynym miejscem, gdzie ją widać.
    autor = baker.make(Autor)
    baker.make(
        Autor_Jednostka,
        autor=autor,
        jednostka=druga_jednostka,
        rozpoczal_prace=date(2010, 1, 1),
        zakonczyl_prace=date(2015, 12, 31),
    )
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=jednostka)
    assert HISTORIA in _tresc(client, autor.get_absolute_url())


# --- FD#698 pkt 1: historia zatrudnienia ------------------------------------


def test_historia_zatrudnienia_nigdy(client, uczelnia, autor_dwa_miejsca, admin_user):
    _ustaw(
        uczelnia,
        pokazuj_historie_zatrudnienia_na_stronie_autora=(
            OpcjaWyswietlaniaField.POKAZUJ_NIGDY
        ),
    )
    client.force_login(admin_user)
    assert HISTORIA not in _tresc(client, autor_dwa_miejsca.get_absolute_url())


def test_historia_zatrudnienia_tylko_zalogowanym(
    client, uczelnia, autor_dwa_miejsca, normal_django_user
):
    _ustaw(
        uczelnia,
        pokazuj_historie_zatrudnienia_na_stronie_autora=(
            OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM
        ),
    )
    url = autor_dwa_miejsca.get_absolute_url()
    assert HISTORIA not in _tresc(client, url)
    # Każdy zalogowany, bez wymogu grupy raportów.
    client.force_login(normal_django_user)
    assert HISTORIA in _tresc(client, url)


# --- FD#698 pkt 2: metryki ewaluacyjne --------------------------------------


@pytest.fixture
def metryka(autor_jan_kowalski, dyscyplina1, uczelnia):
    from ewaluacja_metryki.models import MetrykaAutora

    return MetrykaAutora.objects.create(
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        uczelnia=uczelnia,
        slot_maksymalny=Decimal("4.0"),
        slot_nazbierany=Decimal("2.0"),
        punkty_nazbierane=Decimal("100.0"),
        slot_wszystkie=Decimal("3.0"),
        punkty_wszystkie=Decimal("150.0"),
    )


def test_metryki_domyslnie_widoczne_dla_superusera(client, metryka, admin_user):
    client.force_login(admin_user)
    assert METRYKI in _tresc(client, metryka.autor.get_absolute_url())


def test_metryki_nigdy_ukryte_nawet_dla_superusera(
    client, uczelnia, metryka, admin_user
):
    _ustaw(
        uczelnia,
        pokazuj_metryki_na_stronie_autora=OpcjaWyswietlaniaField.POKAZUJ_NIGDY,
    )
    client.force_login(admin_user)
    tresc = _tresc(client, metryka.autor.get_absolute_url())
    assert METRYKI not in tresc
    assert metryka.get_absolute_url() not in tresc


def test_metryki_tylko_zespol_ukrywa_przed_autorem(
    client, uczelnia, metryka, normal_django_user
):
    # Autor oglądający własną stronę widzi metryki domyślnie; „tylko dla
    # zespołu” chowa je przed nim.
    normal_django_user.autor = metryka.autor
    normal_django_user.autor_potwierdzony = True
    normal_django_user.save()
    client.force_login(normal_django_user)
    url = metryka.autor.get_absolute_url()
    assert METRYKI in _tresc(client, url)
    _ustaw(
        uczelnia,
        pokazuj_metryki_na_stronie_autora=(
            OpcjaWyswietlaniaField.POKAZUJ_GDY_W_ZESPOLE
        ),
    )
    assert METRYKI not in _tresc(client, url)


# --- FD#698 pkt 3: „Raport za ostatnie 4 lata” ------------------------------


@pytest.fixture
def raport_autorow_publiczny(autor_jedno_miejsce, jednostka, wydawnictwo_ciagle):
    # Raport autora jest na stronie tylko autora z pracami.
    wydawnictwo_ciagle.dodaj_autora(
        autor_jedno_miejsce, jednostka, zapisany_jako="Autor T."
    )
    from nowe_raporty.models import DefinicjaRaportu

    DefinicjaRaportu.objects.filter(slug="raport-autorow").delete()
    return baker.make(
        DefinicjaRaportu,
        slug="raport-autorow",
        aktywny=True,
        poziom_dostepu=DefinicjaRaportu.DOSTEP_WSZYSCY,
    )


def test_raport_4_lata_domyslnie_widoczny(
    client, uczelnia, autor_jedno_miejsce, raport_autorow_publiczny
):
    assert RAPORT_4_LATA in _tresc(client, autor_jedno_miejsce.get_absolute_url())


def test_raport_4_lata_nigdy(
    client, uczelnia, autor_jedno_miejsce, raport_autorow_publiczny
):
    _ustaw(
        uczelnia,
        pokazuj_raport_autora_za_4_lata=OpcjaWyswietlaniaField.POKAZUJ_NIGDY,
    )
    tresc = _tresc(client, autor_jedno_miejsce.get_absolute_url())
    assert RAPORT_4_LATA not in tresc
    # Pozostałe przyciski raportu zostają.
    assert "Raport za rok" in tresc
    assert reverse("nowe_raporty:raport_form", args=["raport-autorow"]) in tresc


# --- FD#698 pkt 4: komunikat na stronie głównej -----------------------------


def test_komunikat_strony_glownej_domyslnie_brak(client, uczelnia):
    assert "uczelnia__komunikat" not in _tresc(client, "/")


def test_komunikat_strony_glownej_widoczny(client, uczelnia):
    _ustaw(
        uczelnia,
        komunikat_strony_glownej=(
            "<p>Baza jest uzupełniana. <script>alert(1)</script></p>"
        ),
    )
    tresc = _tresc(client, "/")
    assert "uczelnia__komunikat" in tresc
    assert "Baza jest uzupełniana." in tresc
    # Treść sanityzowana — bez skryptów.
    assert "<script>alert(1)</script>" not in tresc
