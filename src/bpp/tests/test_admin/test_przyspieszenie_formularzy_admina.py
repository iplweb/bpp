"""Bramki regresyjne na N+1 w formularzach i wyszukiwaniu modułu redagowania.

Jak w ``test_admin_select_related.py``: nie przybijamy konkretnej liczby
zapytań, tylko sprawdzamy, że liczba zapytań do danej tabeli NIE rośnie
z liczbą wierszy (autorów publikacji, pracowników jednostki).
"""

import pytest
from dal import autocomplete
from django.contrib import admin as dj_admin
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from bpp.admin.helpers.autocomplete_zbiorczo import ModelSelect2Zbiorczo
from bpp.admin.helpers.wyszukiwanie import (
    _SZUKANY_TEKST,
    WyszukiwaniePomijaPolaLiczboweMixin,
)
from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Autor_Jednostka,
    Dyscyplina_Naukowa,
    Funkcja_Autora,
    Jednostka,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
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
    url = reverse("admin:bpp_wydawnictwo_ciagle_change", args=(wydawnictwo_ciagle.pk,))
    tabele = [
        "bpp_wydawnictwo_ciagle_autor",
        "bpp_typ_odpowiedzialnosci",
        "bpp_kierunek_studiow",
        "bpp_uczelnia",
        # Wybrane pozycje widżetów autocomplete (autor, jednostka,
        # dyscyplina) — jedno zapytanie na pole, nie na wiersz.
        "bpp_autor",
        "bpp_jednostka",
        "bpp_dyscyplina_naukowa",
    ]
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="99.1")

    def dodaj(ile):
        _dodaj_autorow(wydawnictwo_ciagle, jednostka, ile)
        Wydawnictwo_Ciagle_Autor.objects.filter(rekord=wydawnictwo_ciagle).update(
            dyscyplina_naukowa=dyscyplina
        )

    dodaj(1)
    przy_malej, _ = _policz(admin_client, url, tabele)

    dodaj(5)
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
        # Wybrana jednostka w wierszach zatrudnienia, dyscyplina
        # i subdyscyplina w wierszach dyscyplin — jedno zapytanie na pole.
        "bpp_jednostka",
        "bpp_dyscyplina_naukowa",
        "ewaluacja_common_rodzaj_autora",
    ]
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="99.1")
    subdyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa 2", kod="99.2")
    rok = [2000]

    def dodaj(ile):
        for _ in range(ile):
            Autor_Jednostka.objects.create(
                autor=autor_jan_kowalski,
                jednostka=baker.make(Jednostka, uczelnia=uczelnia, parent=wydzial),
            )
            rok[0] += 1
            Autor_Dyscyplina.objects.create(
                autor=autor_jan_kowalski,
                rok=rok[0],
                dyscyplina_naukowa=dyscyplina,
                subdyscyplina_naukowa=subdyscyplina,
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


POLA_AUTOCOMPLETE = ("autor", "jednostka", "dyscyplina_naukowa")


def _formset_autorow(rf, admin_user, publikacja, data=None):
    request = rf.get("/")
    request.user = admin_user
    model_admin = dj_admin.site._registry[Wydawnictwo_Ciagle]
    (inline,) = [
        i
        for i in model_admin.get_inline_instances(request, publikacja)
        if i.model is Wydawnictwo_Ciagle_Autor
    ]
    formset_class = inline.get_formset(request, publikacja)
    return formset_class(data=data, instance=publikacja, prefix="autorzy")


def _html_widgetow(formset):
    return [
        str(form[nazwa])
        for form in formset.forms
        for nazwa in POLA_AUTOCOMPLETE
        if nazwa in form.fields
    ]


def _dane_post(formset, zmien):
    """Dane POST odtworzone z wierszy formsetu, z podmienionymi polami."""
    data = {
        "autorzy-TOTAL_FORMS": str(len(formset.forms)),
        "autorzy-INITIAL_FORMS": str(formset.initial_form_count()),
        "autorzy-MIN_NUM_FORMS": "0",
        "autorzy-MAX_NUM_FORMS": "1000",
    }
    for i, form in enumerate(formset.forms):
        for nazwa in ("id", *POLA_AUTOCOMPLETE):
            wartosc = form[nazwa].value()
            data[f"autorzy-{i}-{nazwa}"] = "" if wartosc is None else str(wartosc)
    data.update(zmien)
    return data


@pytest.mark.django_db
def test_widzety_autocomplete_zbiorczo_ten_sam_html(
    rf, admin_user, wydawnictwo_ciagle, jednostka, typy_odpowiedzialnosci, monkeypatch
):
    """``ModelSelect2Zbiorczo`` renderuje ten sam HTML co ``ModelSelect2``
    — także dla danych z POST-a z nieistniejącym kluczem i śmieciami —
    a wybrane pozycje czyta jednym zapytaniem na pole."""
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="99.1")
    _dodaj_autorow(wydawnictwo_ciagle, jednostka, 4)
    Wydawnictwo_Ciagle_Autor.objects.filter(rekord=wydawnictwo_ciagle).update(
        dyscyplina_naukowa=dyscyplina
    )

    def renderuj(data=None):
        formset = _formset_autorow(rf, admin_user, wydawnictwo_ciagle, data)
        with CaptureQueriesContext(connection) as ctx:
            html = _html_widgetow(formset)
        return html, ctx

    po_staremu = autocomplete.ModelSelect2.filter_choices_to_render
    po_nowemu = ModelSelect2Zbiorczo.filter_choices_to_render

    nowy_html, nowe = renderuj()
    monkeypatch.setattr(ModelSelect2Zbiorczo, "filter_choices_to_render", po_staremu)
    stary_html, stare = renderuj()

    assert nowy_html == stary_html
    assert any(f'value="{dyscyplina.pk}" selected' in h for h in nowy_html)
    for tabela in ("bpp_autor", "bpp_jednostka", "bpp_dyscyplina_naukowa"):
        assert _zapytania_do(nowe, tabela) == 1
        assert _zapytania_do(stare, tabela) == 4

    # Formularz odesłany z błędami: nieistniejący autor, śmieci w jednostce,
    # pusta dyscyplina.
    dane = _dane_post(
        _formset_autorow(rf, admin_user, wydawnictwo_ciagle),
        {
            "autorzy-0-autor": "999999999",
            "autorzy-1-jednostka": "abc",
            "autorzy-2-dyscyplina_naukowa": "",
        },
    )
    stary_html, _ = renderuj(dane)
    monkeypatch.setattr(ModelSelect2Zbiorczo, "filter_choices_to_render", po_nowemu)
    nowy_html, _ = renderuj(dane)
    assert nowy_html == stary_html
