"""Przeglądanie wydawców: indeks A–Z, strona wydawcy, pole „Wydawca”
w multiseeku (razem z aliasami) i kafel na stronie głównej."""

import importlib
import json
import re

import pytest
from django.apps import apps
from django.db import connection
from django.urls import reverse
from model_bakery import baker
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.models import Wydawca, Wydawnictwo_Zwarte
from bpp.multiseek_registry import registry
from bpp.util.text import slugify_wydawca
from bpp.views.browse import _liczba_prac_wydawcy


@pytest.fixture
def wydawcy(db, standard_data):
    """Główny wydawca z aliasem, drugi wydawca bez prac."""
    glowny = baker.make(Wydawca, nazwa="Akademickie Wydawnictwo")
    alias = baker.make(Wydawca, nazwa="Wyd. Akademickie", alias_dla=glowny)
    pusty = baker.make(Wydawca, nazwa="Bez Prac")
    baker.make(
        Wydawnictwo_Zwarte, tytul_oryginalny="Książka 2020", rok=2020, wydawca=glowny
    )
    baker.make(
        Wydawnictwo_Zwarte, tytul_oryginalny="Książka 2022", rok=2022, wydawca=alias
    )
    return glowny, alias, pusty


def test_wszystkie_pk_z_aliasami_posrednimi(db):
    a = baker.make(Wydawca, nazwa="A")
    b = baker.make(Wydawca, nazwa="B", alias_dla=a)
    c = baker.make(Wydawca, nazwa="C", alias_dla=b)
    baker.make(Wydawca, nazwa="D")
    assert a.wszystkie_pk() == sorted([a.pk, b.pk, c.pk])


def test_indeks_wydawcow_tylko_glowni_z_pracami(client, wydawcy):
    glowny, alias, pusty = wydawcy
    resp = client.get(reverse("bpp:browse_wydawcy"))
    html = resp.content.decode()
    assert resp.status_code == 200
    assert glowny.nazwa in html
    assert "2 publikacje" in html  # praca aliasu liczona u głównego
    assert alias.nazwa not in html
    assert pusty.nazwa not in html


def test_liczba_prac_wydawcy_z_aliasami(wydawcy):
    glowny, alias, pusty = wydawcy
    obcy = baker.make(Wydawca, nazwa="Obcy")
    baker.make(Wydawnictwo_Zwarte, rok=2021, wydawca=obcy)
    liczby = dict(
        Wydawca.objects.annotate(n=_liczba_prac_wydawcy()).values_list("pk", "n")
    )
    assert liczby[glowny.pk] == 2
    assert liczby[alias.pk] == 1
    assert liczby[pusty.pk] == 0
    assert liczby[obcy.pk] == 1


def test_liczba_prac_wydawcy_liczy_alias_z_kosza(wydawcy):
    glowny, alias, _pusty = wydawcy
    # Bezpośrednio w SQL, z pominięciem triggerów: guard kosza nie pozwala
    # usunąć do kosza aliasu z pracami.
    with connection.cursor() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        cur.execute(
            "UPDATE bpp_wydawca SET deleted_at = now() WHERE id = %s", [alias.pk]
        )
        cur.execute("SET LOCAL session_replication_role = origin")
    wynik = Wydawca.objects.annotate(n=_liczba_prac_wydawcy()).get(pk=glowny.pk)
    assert wynik.n == 2


def test_liczba_prac_wydawcy_szuka_w_indeksie(wydawcy):
    """Regresja: OR przez złączenie z aliasami czytał całość dla każdego
    wydawcy, zamiast szukać w indeksie po jego PK."""
    with connection.cursor() as cur:
        # Tabela testowa jest mała: bez tego planner i tak wybierze Seq Scan.
        cur.execute("SET LOCAL enable_seqscan = off")
        cur.execute("SET LOCAL enable_bitmapscan = off")
    plan = Wydawca.objects.annotate(n=_liczba_prac_wydawcy()).values_list("n").explain()
    wzorzec = r"bpp_rekord_mat_wydawca_id_idx.*\n\s*Index Cond: \(wydawca_id ="
    assert re.search(wzorzec, plan), plan


def test_indeks_wydawcow_literka_i_szukanie(client, wydawcy):
    glowny, _alias, _pusty = wydawcy
    html = client.get(reverse("bpp:browse_wydawcy_literka", args=("A",))).content
    assert glowny.nazwa in html.decode()
    html = client.get(reverse("bpp:browse_wydawcy_literka", args=("Z",))).content
    assert glowny.nazwa not in html.decode()
    html = client.get(reverse("bpp:browse_wydawcy") + "?search=akadem").content
    assert glowny.nazwa in html.decode()


def test_strona_wydawcy(client, wydawcy):
    glowny, alias, _pusty = wydawcy
    resp = client.get(reverse("bpp:browse_wydawca", args=(glowny.slug,)))
    html = resp.content.decode()
    assert resp.status_code == 200
    assert "2 publikacje w bazie" in html
    assert "data-zakres-lat" in html
    assert "Publikacje w latach" in html
    assert f'name="wydawca" value="{glowny.pk}"' in html
    assert alias.nazwa in html  # sekcja „Także jako”


def test_get_absolute_url_po_slugu_toplevelu(wydawcy):
    glowny, alias, _pusty = wydawcy
    url = reverse("bpp:browse_wydawca", args=(glowny.slug,))
    assert glowny.get_absolute_url() == url
    assert alias.get_absolute_url() == url


def test_indeks_wydawcow_linkuje_po_slugu(client, wydawcy):
    glowny, _alias, _pusty = wydawcy
    html = client.get(reverse("bpp:browse_wydawcy")).content.decode()
    assert f'href="{glowny.get_absolute_url()}"' in html


def test_alias_przekierowuje_na_wydawce(client, wydawcy):
    glowny, alias, _pusty = wydawcy
    resp = client.get(reverse("bpp:browse_wydawca", args=(alias.slug,)))
    assert resp.status_code == 301
    assert resp["Location"] == reverse("bpp:browse_wydawca", args=(glowny.slug,))


def test_stary_adres_po_pk_przekierowuje_na_slug(client, wydawcy):
    glowny, alias, _pusty = wydawcy
    oczekiwany = reverse("bpp:browse_wydawca", args=(glowny.slug,))
    for wydawca in (glowny, alias):
        resp = client.get(f"/bpp/wydawca/{wydawca.pk}/")
        assert resp.status_code == 301
        assert resp["Location"] == oczekiwany


def test_nieistniejacy_wydawca_404(client, db):
    assert client.get("/bpp/wydawca/999999999/").status_code == 404
    assert client.get("/bpp/wydawca/nie-ma-takiego/").status_code == 404


@pytest.mark.parametrize(
    "nazwa,slug",
    [
        ("1984", "wydawca-1984"),
        ("Wydawnictwo Naukowe PWN", "Wydawnictwo-Naukowe-PWN"),
        ("Łódź 2000", "Lodz-2000"),
        ("", ""),
    ],
)
def test_slugify_wydawca(nazwa, slug):
    assert slugify_wydawca(nazwa) == slug
    assert slugify_wydawca(slugify_wydawca(nazwa)) == slug


@pytest.mark.django_db
def test_slug_wydawcy_z_samych_cyfr_i_unikalny(client):
    a = Wydawca.objects.create(nazwa="1984")
    b = Wydawca.objects.create(nazwa="1984.")  # ten sam slug bazowy
    assert a.slug == "wydawca-1984"
    assert b.slug == "wydawca-1984-2"
    assert client.get(a.get_absolute_url()).status_code == 200
    # Adres po pk nadal przekierowuje, nie jest brany za slug.
    resp = client.get(f"/bpp/wydawca/{a.pk}/")
    assert resp.status_code == 301
    assert resp["Location"] == a.get_absolute_url()


@pytest.mark.django_db
def test_migracja_wypelnia_unikalne_slugi():
    migracja = importlib.import_module("bpp.migrations.0505_wydawca_slug_dane")
    a = Wydawca.objects.create(nazwa="2001")
    b = Wydawca.objects.create(nazwa="2001!")
    c = Wydawca.objects.create(nazwa="Inne Wydawnictwo", alias_dla=a)
    for w in (a, b, c):  # „stare” wartości, które migracja nadpisze
        Wydawca.objects.filter(pk=w.pk).update(slug=f"stary-{w.pk}")

    migracja.wypelnij_slugi(apps, None)

    slugi = dict(Wydawca.objects.values_list("pk", "slug"))
    assert slugi[a.pk] == "wydawca-2001"
    assert slugi[b.pk] == "wydawca-2001-2"
    assert slugi[c.pk] == "Inne-Wydawnictwo"
    assert len(set(slugi.values())) == len(slugi)


def test_build_search_wydawca_lapie_prace_aliasow(client, wydawcy):
    glowny, _alias, _pusty = wydawcy
    resp = client.post(
        reverse("bpp:browse_build_search"),
        {"wydawca": str(glowny.pk), "rok": ["2020", "2021", "2022"]},
    )
    assert resp.status_code == 302
    dane = json.loads(client.session[MULTISEEK_SESSION_KEY])
    pola = [f for f in dane["form_data"] if isinstance(f, dict)]
    assert ("Wydawca", str(glowny.pk)) in [(f["field"], f["value"]) for f in pola]

    tytuly = set(
        registry.get_query_for_model(dane).values_list("tytul_oryginalny", flat=True)
    )
    assert tytuly == {"Książka 2020", "Książka 2022"}


def test_publiczny_autocomplete_wydawcy_bez_logowania(client, wydawcy):
    glowny, alias, _pusty = wydawcy
    resp = client.get(reverse("bpp:public-wydawca-autocomplete") + "?q=Akademickie")
    assert resp.status_code == 200
    ids = {r["id"] for r in resp.json()["results"]}
    assert str(glowny.pk) in ids
    assert str(alias.pk) not in ids


@pytest.mark.django_db
def test_kafel_wydawcow_na_stronie_glownej(client, uczelnia):
    html = client.get("/").content.decode()
    assert reverse("bpp:browse_wydawcy") in html
    assert "Wydawcy" in html


@pytest.fixture
def wydawca_ksiazki_rozdzialy(db, standard_data):
    """Wydawca z dwiema książkami (2020, 2021) i trzema rozdziałami (2021)."""
    from bpp import const
    from bpp.models import Charakter_Formalny

    ksiazka = baker.make(
        Charakter_Formalny,
        nazwa="Książka testowa",
        skrot="KST",
        charakter_ogolny=const.CHARAKTER_OGOLNY_KSIAZKA,
    )
    rozdzial = baker.make(
        Charakter_Formalny,
        nazwa="Rozdział testowy",
        skrot="RZT",
        charakter_ogolny=const.CHARAKTER_OGOLNY_ROZDZIAL,
    )
    wydawca = baker.make(Wydawca, nazwa="Wydawnictwo Książkowe")
    for rok in (2020, 2021):
        baker.make(
            Wydawnictwo_Zwarte,
            tytul_oryginalny=f"Monografia {rok}",
            rok=rok,
            wydawca=wydawca,
            charakter_formalny=ksiazka,
        )
    for nr in range(3):
        baker.make(
            Wydawnictwo_Zwarte,
            tytul_oryginalny=f"Rozdział {nr}",
            rok=2021,
            wydawca=wydawca,
            charakter_formalny=rozdzial,
        )
    return wydawca


def test_podzial_wydawcy_na_ksiazki_i_rozdzialy(wydawca_ksiazki_rozdzialy):
    from bpp.podzial_wydawcy import podzial_wydawcy

    wynik = podzial_wydawcy(wydawca_ksiazki_rozdzialy.prace())
    assert [(k["wartosc"], k["opis"]) for k in wynik["podzial"]] == [
        ("książka", "2 książki"),
        ("rozdział", "3 rozdziały"),
    ]
    wykresy = {w["nazwa"]: w for w in wynik["wykresy_kategorii"]}
    assert wykresy["Książki w latach"]["dane"]["dane"] == [(2020, 1), (2021, 1)]
    assert wykresy["Rozdziały w latach"]["dane"]["dane"] == [(2021, 3)]
    assert wykresy["Rozdziały w latach"]["pola"] == [("charakter_ogolny", "rozdział")]


@pytest.mark.parametrize(
    "liczba,nazwa,mianownik,biernik",
    [
        (1, "książka", "1 książka", "1 książkę"),
        (4, "książka", "4 książki", "4 książki"),
        (5, "książka", "5 książek", "5 książek"),
        (12, "książka", "12 książek", "12 książek"),
        (22, "książka", "22 książki", "22 książki"),
        (1, "rozdział", "1 rozdział", "1 rozdział"),
        (5, "artykuł", "5 artykułów", "5 artykułów"),
        (1, "inna praca", "1 inna praca", "1 inną pracę"),
        (2, "inna praca", "2 inne prace", "2 inne prace"),
        (5, "inna praca", "5 innych prac", "5 innych prac"),
    ],
)
def test_odmiana_liczby_prac_wydawcy(liczba, nazwa, mianownik, biernik):
    from polish_inflection import BIERNIK

    from bpp.podzial_wydawcy import KATEGORIE, _z_liczba

    assert nazwa in [kategoria[2] for kategoria in KATEGORIE]
    assert _z_liczba(liczba, nazwa) == mianownik
    assert _z_liczba(liczba, nazwa, BIERNIK) == biernik


def test_strona_wydawcy_jedna_ksiazka(client, wydawca_ksiazki_rozdzialy):
    Wydawnictwo_Zwarte.objects.get(tytul_oryginalny="Monografia 2020").delete()
    html = client.get(wydawca_ksiazki_rozdzialy.get_absolute_url()).content.decode()
    assert "<strong>1 książka</strong>" in html


def _pozycje_menu(html):
    """Pozycje menu przycisku prac: [(nazwa, liczba)]."""
    return re.findall(
        r'class="przycisk-prac__pozycja[^"]*"[^>]*><span>([^<]*)</span>'
        r'<span class="przycisk-prac__liczba">(\d+)</span>',
        html,
    )


def test_strona_wydawcy_przycisk_prac_z_menu(client, wydawca_ksiazki_rozdzialy):
    """Przycisk „Pokaż wszystkie publikacje (N)” jak u autora: liczba prac,
    a książki i rozdziały są pozycjami menu (nie osobnymi przyciskami)."""
    html = client.get(wydawca_ksiazki_rozdzialy.get_absolute_url()).content.decode()
    assert "Pokaż wszystkie publikacje (5)" in html
    assert "przycisk-prac__glowny" in html
    pozycje = _pozycje_menu(html)
    assert pozycje[:2] == [("Książki", "2"), ("Rozdziały", "3")]
    assert 'id="wyszukaj-publikacje"' in html
    assert "button-show-all" not in html


def test_liczby_prac_wydawcy_bez_rodzajow_gdy_jeden_rodzaj(wydawcy):
    from bpp.views.browse import liczby_prac_wydawcy

    glowny, _alias, _pusty = wydawcy
    liczby = liczby_prac_wydawcy(glowny)
    # Dwie prace (także alias), ale jeden rodzaj — bez pozycji „Książki”.
    assert liczby["wszystkie"] == 2
    assert liczby["rodzaje"] == []


def test_strona_wydawcy_ksiazki_i_rozdzialy(client, wydawca_ksiazki_rozdzialy):
    html = client.get(wydawca_ksiazki_rozdzialy.get_absolute_url()).content.decode()
    assert "2 książki" in html
    assert "3 rozdziały" in html
    assert "Książki w latach" in html
    assert "Rozdziały w latach" in html
    assert "Publikacje w latach" not in html
    assert 'name="charakter_ogolny" value="książka"' in html
    assert 'name="charakter_ogolny" value="rozdział"' in html


def test_build_search_tylko_rozdzialy_wydawcy(client, wydawca_ksiazki_rozdzialy):
    resp = client.post(
        reverse("bpp:browse_build_search"),
        {
            "wydawca": str(wydawca_ksiazki_rozdzialy.pk),
            "charakter_ogolny": "rozdział",
        },
    )
    assert resp.status_code == 302
    dane = json.loads(client.session[MULTISEEK_SESSION_KEY])
    tytuly = set(
        registry.get_query_for_model(dane).values_list("tytul_oryginalny", flat=True)
    )
    assert tytuly == {"Rozdział 0", "Rozdział 1", "Rozdział 2"}


def test_menu_wydawcy_liczy_jak_wyszukiwarka(
    client, wydawca_ksiazki_rozdzialy, uczelnia
):
    """Książka ukryta tylko w wyszukiwarce (widoczna w podglądzie) nie może
    być liczona w menu — kliknięcie „Książki (N)” prowadzi do wyszukiwarki."""
    from bpp.models import Status_Korekty

    ukryty = baker.make(Status_Korekty, nazwa="tylko-w-wyszukiwarce")
    uczelnia.ukryj_status_korekty_set.create(
        status_korekty=ukryty, multiwyszukiwarka=True, podglad=False
    )
    ksiazka = Wydawnictwo_Zwarte.objects.get(tytul_oryginalny="Monografia 2020")
    ksiazka.status_korekty = ukryty
    ksiazka.save()

    html = client.get(wydawca_ksiazki_rozdzialy.get_absolute_url()).content.decode()
    assert _pozycje_menu(html)[:2] == [("Książki", "1"), ("Rozdziały", "3")]
