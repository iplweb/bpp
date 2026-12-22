"""Formularze edycji publikacji w adminie podzielone na zakładki
(``grp_tabs``, django-grappelli) i przełącznik „jedna strona” w profilu
użytkownika oraz w ustawieniach uczelni."""

import re

import pytest
from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse

from bpp.admin.helpers import zakladki as z
from bpp.admin.helpers.zakladki import (
    REPOZYTORIUM_DSPACE,
    ZakladkiFormularzaMixin,
    zakladki_wlaczone,
)
from bpp.models import (
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
    Uczelnia,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from bpp.models.profile import ZakladkiFormularzy

MODELE = [
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
]


def _admin(model):
    model_admin = admin.site._registry[model]
    assert isinstance(model_admin, ZakladkiFormularzaMixin)
    return model_admin


@pytest.mark.parametrize("model", MODELE, ids=lambda m: m.__name__)
def test_kazda_sekcja_jest_w_zakladce(model):
    """Sekcja, której nie wymienia żadna zakładka, wypadłaby nad pasek
    zakładek — pilnuje literówek w tytułach i nowych fieldsetów/inline'ów."""
    model_admin = _admin(model)
    w_zakladkach = [p for _, pozycje in model_admin.grp_tabs for p in pozycje]
    for nazwa, _ in model_admin.fieldsets:
        assert nazwa in w_zakladkach, nazwa
    for inline in model_admin.inlines:
        assert any(
            isinstance(p, type) and issubclass(inline, p) for p in w_zakladkach
        ), inline


@pytest.mark.parametrize("model", MODELE, ids=lambda m: m.__name__)
def test_zakladki_wymieniaja_istniejace_sekcje(model):
    model_admin = _admin(model)
    # Sekcję „Repozytorium DSpace” dokłada przy edycji DSpaceLinkAdminMixin
    # (``get_fieldsets``), więc nie ma jej w ``fieldsets``.
    tytuly = {nazwa for nazwa, _ in model_admin.fieldsets} | {REPOZYTORIUM_DSPACE}
    for _, pozycje in model_admin.grp_tabs:
        for pozycja in pozycje:
            if isinstance(pozycja, str):
                assert pozycja in tytuly, pozycja
            else:
                assert pozycja in model_admin.inlines, pozycja


def _zakladki(res):
    assert res.status_code == 200
    return re.findall(r'data-grp-tab="([^"]+)"', res.content.decode())


@pytest.mark.django_db
def test_formularz_wydawnictwa_ciaglego_ma_zakladki(admin_client):
    res = admin_client.get(reverse("admin:bpp_wydawnictwo_ciagle_add"))
    assert _zakladki(res) == [
        "opis",
        "autorzy",
        "punktacja-i-ewaluacja",
        "identyfikatory-i-linki",
        "tytuy-i-streszczenia",  # slugify Django gubi „ł”
        "granty-i-nagrody",
        "repozytorium",
        "adnotacje",
    ]
    tresc = res.content.decode()
    # Pole trafia do panelu swojej zakładki.
    assert (
        tresc.index('id="grp-tabpanel-punktacja-i-ewaluacja"')
        < tresc.index('name="impact_factor"')
        < tresc.index('id="grp-tabpanel-identyfikatory-i-linki"')
        < tresc.index('name="doi"')
    )
    assert (
        tresc.index('id="grp-tabpanel-autorzy"')
        < tresc.index('id="autorzy_set-group"')
        < tresc.index('id="grp-tabpanel-punktacja-i-ewaluacja"')
    )


@pytest.mark.parametrize("model", MODELE, ids=lambda m: m.__name__)
@pytest.mark.django_db
def test_formularze_publikacji_maja_zakladki(admin_client, model):
    url = reverse(f"admin:bpp_{model._meta.model_name}_add")
    zakladki = _zakladki(admin_client.get(url))
    assert zakladki[0] == "opis"
    assert "adnotacje" in zakladki


@pytest.mark.django_db
def test_sekcje_w_zakladkach_sa_rozwiniete(admin_client):
    res = admin_client.get(reverse("admin:bpp_wydawnictwo_ciagle_add"))
    tresc = res.content.decode()
    fieldsety = re.findall(r'<fieldset[^>]*class="([^"]*\bgrp-module\b[^"]*)"', tresc)
    assert fieldsety
    assert not [k for k in fieldsety if "grp-closed" in k.split()]


@pytest.mark.django_db
def test_jedna_strona_w_profilu_wylacza_zakladki(admin_client, admin_user):
    admin_user.zakladki_w_formularzach = ZakladkiFormularzy.JEDNA_STRONA
    admin_user.save()
    res = admin_client.get(reverse("admin:bpp_wydawnictwo_ciagle_add"))
    assert _zakladki(res) == []
    # Dawny wygląd: sekcje zwinięte jak przed wprowadzeniem zakładek.
    assert "grp-closed" in res.content.decode()


@pytest.mark.django_db
def test_uczelnia_bez_zakladek(admin_client, admin_user, uczelnia):
    Uczelnia.objects.filter(pk=uczelnia.pk).update(zakladki_w_formularzach_edycji=False)
    res = admin_client.get(reverse("admin:bpp_wydawnictwo_ciagle_add"))
    assert _zakladki(res) == []

    # Świadoma preferencja użytkownika wygrywa z ustawieniem uczelni.
    admin_user.zakladki_w_formularzach = ZakladkiFormularzy.ZAKLADKI
    admin_user.save()
    res = admin_client.get(reverse("admin:bpp_wydawnictwo_ciagle_add"))
    assert _zakladki(res)


@pytest.mark.django_db
def test_zakladki_wlaczone_domyslnie_bez_uczelni(admin_user):
    request = RequestFactory().get("/")
    request.user = admin_user
    assert zakladki_wlaczone(request)


@pytest.mark.django_db
def test_profil_pokazuje_ustawienie_tylko_redaktorom(client, django_user_model):
    zwykly = django_user_model.objects.create_user(username="u1", password="p")
    client.force_login(zwykly)
    res = client.get(reverse("bpp:profil-uzytkownika"))
    assert "zakladki_w_formularzach" not in res.content.decode()

    redaktor = django_user_model.objects.create_user(
        username="u2", password="p", is_staff=True
    )
    client.force_login(redaktor)
    res = client.get(reverse("bpp:profil-uzytkownika"))
    assert "zakladki_w_formularzach" in res.content.decode()

    res = client.post(
        reverse("bpp:profil-uzytkownika"),
        {
            "zwijaj_dlugie_listy_autorow": 0,
            "zakladki_w_formularzach": ZakladkiFormularzy.JEDNA_STRONA.value,
        },
        follow=True,
    )
    assert res.status_code == 200
    redaktor.refresh_from_db()
    assert redaktor.zakladki_w_formularzach == ZakladkiFormularzy.JEDNA_STRONA


@pytest.mark.parametrize(
    "model", [Wydawnictwo_Ciagle, Wydawnictwo_Zwarte], ids=lambda m: m.__name__
)
def test_uklad_identyfikatorow_wydawnictwa(model):
    """DOI i zaraz po nim „Odpowiednik w PBN” („Pobierz z PBN” szuka po DOI),
    a OpenAccess tuż pod adresami WWW."""
    model_admin = _admin(model)
    sekcje = dict(model_admin.fieldsets)
    pozycje = dict(model_admin.grp_tabs)[z.ZAKLADKA_IDENTYFIKATORY]
    assert pozycje[:3] == (z.IDENTYFIKATORY, z.ADRESY_WWW, z.OPENACCESS)
    assert sekcje[z.IDENTYFIKATORY]["fields"] == (
        "doi",
        "pbn_uid",
        "pubmed_id",
        "pmc_id",
        "issn",
        "e_issn",
    )


@pytest.mark.parametrize(
    "model",
    [Wydawnictwo_Ciagle, Wydawnictwo_Zwarte, Praca_Doktorska, Praca_Habilitacyjna],
    ids=lambda m: m.__name__,
)
def test_liczba_cytowan_w_punktacji_numer_odbitki_w_adnotacjach(model):
    sekcje = dict(_admin(model).fieldsets)
    assert "liczba_cytowan" in sekcje[z.PUNKTACJA]["fields"]
    assert "numer_odbitki" in sekcje[z.ADNOTACJE]["fields"]
    # Każde pole dokładnie raz — przy przenoszeniu nic nie ginie ani się nie
    # powtarza.
    pola = [p for opcje in sekcje.values() for p in opcje["fields"]]
    assert len(pola) == len(set(pola))
    assert {"www", "public_www", "dane_badawcze"} <= set(pola)


def test_praca_doktorska_autor_i_promotor_w_zakladce_autorzy():
    model_admin = _admin(Praca_Doktorska)
    sekcje = dict(model_admin.fieldsets)
    pozycje = dict(model_admin.grp_tabs)[z.ZAKLADKA_AUTORZY]
    pola = [p for n in pozycje for p in sekcje[n]["fields"]]
    assert pola == ["autor", "jednostka", "promotor"]
    assert "autor" not in sekcje["Praca doktorska"]["fields"]
