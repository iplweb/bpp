"""Bramki regresyjne na N+1 w formularzach i wyszukiwaniu modułu redagowania.

Jak w ``test_admin_select_related.py``: nie przybijamy konkretnej liczby
zapytań, tylko sprawdzamy, że liczba zapytań do danej tabeli NIE rośnie
z liczbą wierszy (autorów publikacji, pracowników jednostki).
"""

import pytest
from django.contrib import admin as dj_admin
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from bpp.admin.helpers.wyszukiwanie import (
    _SZUKANY_TEKST,
    WyszukiwaniePomijaPolaLiczboweMixin,
)
from bpp.models import (
    Autor,
    Autor_Jednostka,
    Funkcja_Autora,
    Jednostka,
    Wydawnictwo_Ciagle,
)


def _zapytania_do(ctx, tabela):
    return sum(f'FROM "{tabela}"' in q["sql"] for q in ctx.captured_queries)


def _policz(admin_client, url, tabele):
    with CaptureQueriesContext(connection) as ctx:
        res = admin_client.get(url)
    assert res.status_code == 200
    return {t: _zapytania_do(ctx, t) for t in tabele}, res


def _nowy_autor():
    return baker.make(Autor, imiona="Jan", nazwisko="Testowy", tytul=None)


def _dodaj_autorow(publikacja, jednostka, ile):
    for _ in range(ile):
        publikacja.dodaj_autora(_nowy_autor(), jednostka)


@pytest.mark.django_db
def test_formularz_publikacji_nie_skaluje_zapytan_z_autorami(
    admin_client, wydawnictwo_ciagle, jednostka, typy_odpowiedzialnosci
):
    """Formset autorów: wycinek do 25 autorów liczony raz, słowniki raz.

    Regresja: ``get_queryset()`` formsetu zwracał nowy wycinek przy każdym
    wywołaniu — przy 25 autorach ~140 zapytań do tabeli powiązań i ~2300
    obiektów na jedno otwarcie formularza. Listy „typ odpowiedzialności”
    i „kierunek studiów” szły osobnym zapytaniem w każdym wierszu.
    """
    url = reverse(
        "admin:bpp_wydawnictwo_ciagle_change", args=(wydawnictwo_ciagle.pk,)
    )
    tabele = [
        "bpp_wydawnictwo_ciagle_autor",
        "bpp_typ_odpowiedzialnosci",
        "bpp_kierunek_studiow",
        "bpp_uczelnia",
    ]

    _dodaj_autorow(wydawnictwo_ciagle, jednostka, 1)
    przy_malej, _ = _policz(admin_client, url, tabele)

    _dodaj_autorow(wydawnictwo_ciagle, jednostka, 5)
    przy_duzej, res = _policz(admin_client, url, tabele)

    assert przy_duzej == przy_malej
    # Formularz dalej pokazuje wszystkich autorów i pełne listy wyboru.
    assert res.context["inline_admin_formsets"][0].formset.total_form_count() >= 6


@pytest.mark.django_db
def test_formularz_jednostki_nie_skaluje_zapytan_z_pracownikami(
    admin_client, jednostka
):
    """Formularz jednostki: autorzy (pole tylko do odczytu) dołączeni JOIN-em,
    lista funkcji jedna na formset, uczelnia jednostek z list wyboru
    pobierana raz."""
    funkcja = baker.make(Funkcja_Autora)
    url = reverse("admin:bpp_jednostka_change", args=(jednostka.pk,))
    tabele = ["bpp_autor", "bpp_funkcja_autora", "bpp_uczelnia", "bpp_tytul"]

    def dodaj(ile):
        for _ in range(ile):
            Autor_Jednostka.objects.create(
                autor=_nowy_autor(), jednostka=jednostka, funkcja=funkcja
            )

    dodaj(1)
    przy_malej, _ = _policz(admin_client, url, tabele)
    dodaj(5)
    przy_duzej, res = _policz(admin_client, url, tabele)

    assert przy_duzej == przy_malej
    assert funkcja.nazwa in res.content.decode()


@pytest.mark.django_db
def test_formularz_autora_nie_skaluje_zapytan_ze_slownikami(
    admin_client, autor_jan_kowalski, uczelnia, wydzial
):
    """Formularz autora: listy słowników w wierszach zatrudnienia — jedna na
    formset."""
    url = reverse("admin:bpp_autor_change", args=(autor_jan_kowalski.pk,))
    tabele = [
        "bpp_funkcja_autora",
        "bpp_stanowiskodydaktyczne",
        "bpp_grupa_pracownicza",
        "bpp_wymiar_etatu",
        "bpp_uczelnia",
    ]

    def dodaj(ile):
        for _ in range(ile):
            Autor_Jednostka.objects.create(
                autor=autor_jan_kowalski,
                jednostka=baker.make(Jednostka, uczelnia=uczelnia, parent=wydzial),
            )

    dodaj(1)
    przy_malej, _ = _policz(admin_client, url, tabele)
    dodaj(4)
    przy_duzej, _ = _policz(admin_client, url, tabele)

    assert przy_duzej == przy_malej


def _pola_wyszukiwania(model_admin, tekst):
    request = RequestFactory().get("/")
    setattr(request, _SZUKANY_TEKST, tekst)
    return model_admin.get_search_fields(request)


@pytest.mark.parametrize(
    "tekst,zostaja_liczbowe",
    [
        ("kowal", False),
        ("Jan Kowalski", False),
        ('"10.1000/abc"', False),
        ("123", True),
        ("-5", True),
        ("kowal 2020", True),
        ("", True),
    ],
)
def test_pomijanie_pol_liczbowych(tekst, zostaja_liczbowe):
    model_admin = dj_admin.site._registry[Wydawnictwo_Ciagle]
    assert isinstance(model_admin, WyszukiwaniePomijaPolaLiczboweMixin)
    pola = _pola_wyszukiwania(model_admin, tekst)
    for liczbowe in ("rok", "id", "liczba_znakow_wydawniczych"):
        assert (liczbowe in pola) is zostaja_liczbowe
    # Pola tekstowe i ścieżki przez relacje zostają zawsze.
    for tekstowe in ("tytul_oryginalny", "zrodlo__nazwa", "pbn_uid__pk"):
        assert tekstowe in pola


@pytest.mark.django_db
def test_wyszukiwanie_po_id_i_tytule(admin_client, wydawnictwo_ciagle):
    url = reverse("admin:bpp_wydawnictwo_ciagle_changelist")
    for tekst in (str(wydawnictwo_ciagle.pk), wydawnictwo_ciagle.tytul_oryginalny):
        res = admin_client.get(url, {"q": tekst})
        assert res.status_code == 200
        assert wydawnictwo_ciagle in res.context["cl"].result_list


@pytest.mark.django_db
def test_wyszukiwanie_po_slowach_kluczowych_bez_distinct_i_duplikatow(
    admin_client, wydawnictwo_ciagle
):
    """Dwa pasujące słowa kluczowe: rekord na liście raz, w SQL bez
    ``DISTINCT`` (planowanie ``DISTINCT`` po wszystkich kolumnach publikacji
    trwało dłużej niż samo zapytanie)."""
    wydawnictwo_ciagle.slowa_kluczowe.add("zzslowo pierwsze", "zzslowo drugie")
    url = reverse("admin:bpp_wydawnictwo_ciagle_changelist")

    with CaptureQueriesContext(connection) as ctx:
        res = admin_client.get(url, {"q": "zzslowo"})
    assert res.status_code == 200

    cl = res.context["cl"]
    assert list(cl.result_list) == [wydawnictwo_ciagle]
    assert cl.result_count == 1
    # (``SELECT DISTINCT rok`` filtra „rok” to co innego — szukamy DISTINCT
    # po całym rekordzie, który dokładał ChangeList.)
    assert not any(
        'DISTINCT "bpp_wydawnictwo_ciagle"."id"' in q["sql"]
        for q in ctx.captured_queries
    )
