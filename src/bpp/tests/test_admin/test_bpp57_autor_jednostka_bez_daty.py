"""GlitchTip BPP-57: drugi wiersz bez daty rozpoczęcia w tej samej jednostce.

Autor ma powiązanie z „Obcą jednostką” bez daty rozpoczęcia (takie wiersze
zakłada sam BPP przy zapisie autorstwa). Przestawienie w adminie autora innego
wiersza bez daty na tę samą jednostkę kończyło się błędem 500
(``bpp_autor_jednostka_bez_daty_unikalne``) i przepadała cała edycja. Teraz to
zwykły błąd formularza z podpowiedzią, co zrobić.
"""

import datetime

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka

KOMUNIKAT = "bez daty rozpoczęcia pracy"


def _formularz_autora(app, autor):
    res = app.get(reverse("admin:bpp_autor_change", args=(autor.pk,)))
    return res.forms["autor_form"]


def _indeks_wiersza(form, jednostka):
    for i in range(int(form["autor_jednostka_set-INITIAL_FORMS"].value)):
        if form[f"autor_jednostka_set-{i}-jednostka"].value == str(jednostka.pk):
            return i
    raise AssertionError(f"brak wiersza z jednostką {jednostka}")


@pytest.fixture
def autor_obcy_i_nasz(jednostka, obca_jednostka):
    autor = baker.make(Autor, nazwisko="Zajączkowska", imiona="Maria")
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=obca_jednostka, podstawowe_miejsce_pracy=True
    )
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    return autor


@pytest.mark.django_db
def test_zmiana_jednostki_na_juz_istniejaca_to_blad_formularza(
    admin_app, uczelnia, jednostka, obca_jednostka, autor_obcy_i_nasz
):
    form = _formularz_autora(admin_app, autor_obcy_i_nasz)
    i = _indeks_wiersza(form, jednostka)
    form[f"autor_jednostka_set-{i}-jednostka"].force_value(obca_jednostka.pk)

    res = form.submit(expect_errors=True)

    assert res.status_code == 200
    assert KOMUNIKAT in res.text
    assert "Rozpoczął pracę" in res.text
    assert set(
        Autor_Jednostka.objects.filter(autor=autor_obcy_i_nasz).values_list(
            "jednostka_id", flat=True
        )
    ) == {jednostka.pk, obca_jednostka.pk}


@pytest.mark.django_db
def test_nowy_wiersz_bez_daty_w_tej_samej_jednostce_to_blad_formularza(
    admin_app, uczelnia, jednostka, obca_jednostka, autor_obcy_i_nasz
):
    form = _formularz_autora(admin_app, autor_obcy_i_nasz)
    nowy = int(form["autor_jednostka_set-INITIAL_FORMS"].value)
    form[f"autor_jednostka_set-{nowy}-jednostka"].force_value(obca_jednostka.pk)

    res = form.submit(expect_errors=True)

    assert res.status_code == 200
    assert KOMUNIKAT in res.text
    assert Autor_Jednostka.objects.filter(autor=autor_obcy_i_nasz).count() == 2


@pytest.mark.django_db
def test_zmiana_istniejacego_wiersza_przechodzi(
    admin_app, uczelnia, jednostka, obca_jednostka, autor_obcy_i_nasz
):
    """Strażnik: właściwa droga — zostaje istniejący wiersz „Obca jednostka”,
    zbędny wiersz z drugą jednostką usuwamy."""
    form = _formularz_autora(admin_app, autor_obcy_i_nasz)
    j = _indeks_wiersza(form, jednostka)
    form[f"autor_jednostka_set-{j}-DELETE"] = True

    res = form.submit()

    assert res.status_code == 302
    (aj,) = Autor_Jednostka.objects.filter(autor=autor_obcy_i_nasz)
    assert aj.jednostka == obca_jednostka


@pytest.mark.django_db
def test_druga_jednostka_z_data_przechodzi(
    admin_app, uczelnia, jednostka, obca_jednostka, autor_obcy_i_nasz
):
    """Strażnik: wiersz z datą rozpoczęcia w tej samej jednostce jest legalny
    (constraint dotyczy wyłącznie wierszy bez daty)."""
    form = _formularz_autora(admin_app, autor_obcy_i_nasz)
    nowy = int(form["autor_jednostka_set-INITIAL_FORMS"].value)
    form[f"autor_jednostka_set-{nowy}-jednostka"].force_value(obca_jednostka.pk)
    form[f"autor_jednostka_set-{nowy}-rozpoczal_prace"] = "2026-10-01"

    assert form.submit().status_code == 302
    assert Autor_Jednostka.objects.filter(
        autor=autor_obcy_i_nasz,
        jednostka=obca_jednostka,
        rozpoczal_prace=datetime.date(2026, 10, 1),
    ).exists()


# Kolejność zapisu: stan końcowy poprawny, ale pojedynczy UPDATE po drodze
# łamał natychmiastowy constraint (recenzja PR 1444). Formset odracza
# constrainty na czas zapisu.


@pytest.mark.django_db
def test_przestawienie_wierszy_bez_daty_a_na_b_b_na_c(
    admin_app, uczelnia, jednostka, druga_jednostka, obca_jednostka
):
    autor = baker.make(Autor, nazwisko="Przestawiany", imiona="Jan")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    Autor_Jednostka.objects.create(autor=autor, jednostka=druga_jednostka)

    form = _formularz_autora(admin_app, autor)
    # Inline sortuje po nazwie jednostki: „Druga…” zapisuje się PRZED
    # „Jednostka…”, więc to ona wchodzi na miejsce jeszcze zajęte.
    i = _indeks_wiersza(form, druga_jednostka)
    j = _indeks_wiersza(form, jednostka)
    assert i < j
    form[f"autor_jednostka_set-{i}-jednostka"].force_value(jednostka.pk)
    form[f"autor_jednostka_set-{j}-jednostka"].force_value(obca_jednostka.pk)

    res = form.submit()

    assert res.status_code == 302
    assert set(
        Autor_Jednostka.objects.filter(autor=autor).values_list(
            "jednostka_id", flat=True
        )
    ) == {jednostka.pk, obca_jednostka.pk}


@pytest.mark.django_db
def test_przesuniecie_obu_okresow_w_jednym_zapisie(admin_app, uczelnia, jednostka):
    """Dwa okresy z przerwą; pierwszy wydłużony poza dawny początek drugiego,
    drugi przesunięty dalej. Wiersze zapisują się w kolejności dat, więc
    wydłużony pierwszy chwilowo nachodził na jeszcze nieprzesunięty drugi.

    (Okresy przylegające dzień w dzień scala ``Autor.save()`` jeszcze przed
    zapisem inline'ów — dlatego przerwa.)"""
    autor = baker.make(Autor, nazwisko="Graniczny", imiona="Adam")
    Autor_Jednostka.objects.create(
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=datetime.date(2020, 1, 1),
        zakonczyl_prace=datetime.date(2021, 6, 30),
    )
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=jednostka, rozpoczal_prace=datetime.date(2022, 1, 1)
    )

    form = _formularz_autora(admin_app, autor)
    assert form["autor_jednostka_set-0-rozpoczal_prace"].value == "01.01.2020"
    form["autor_jednostka_set-0-zakonczyl_prace"] = "2022-02-28"
    form["autor_jednostka_set-1-rozpoczal_prace"] = "2022-06-01"

    res = form.submit()

    assert res.status_code == 302
    assert list(
        Autor_Jednostka.objects.filter(autor=autor)
        .order_by("rozpoczal_prace")
        .values_list("rozpoczal_prace", "zakonczyl_prace")
    ) == [
        (datetime.date(2020, 1, 1), datetime.date(2022, 2, 28)),
        (datetime.date(2022, 6, 1), None),
    ]


@pytest.mark.django_db
def test_poza_formsetem_constrainty_dzialaja_natychmiast(jednostka):
    """Strażnik: odroczenie obowiązuje tylko w zapisie formsetu — zwykły
    ``create`` duplikatu nadal wybucha od razu (na tym polega
    check-then-create w zapisie autorstwa)."""
    from django.db import IntegrityError, transaction

    autor = baker.make(Autor)
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    with pytest.raises(IntegrityError), transaction.atomic():
        Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
