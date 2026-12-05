"""Zapis rekordu z formularza wypełnionego z CrossRef (``?identyfikator_doi=``)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jezyk, Typ_KBN, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from crossref_bpp.models import CrossrefAPICache

DOI = "10.1234/crossref-zapis"

MODELE = [
    ("wydawnictwo_ciagle", Wydawnictwo_Ciagle, "AC"),
    ("wydawnictwo_zwarte", Wydawnictwo_Zwarte, "KSP"),
]


@pytest.fixture
def z_crossref(db, jezyki, autor_jan_nowak, jednostka):
    jednostka.dodaj_autora(autor_jan_nowak)
    Jezyk.objects.filter(skrot_crossref="en").update(skrot_crossref=None)
    Jezyk.objects.filter(pk=jezyki["ang."].pk).update(
        skrot_crossref="en", widoczny=True
    )
    CrossrefAPICache.objects.create(
        doi=DOI,
        data={
            "DOI": DOI,
            "language": "en",
            "title": ["Tytuł z CrossRef"],
            "abstract": "Streszczenie z CrossRef",
            "published": {"date-parts": [[2024]]},
            "author": [
                {
                    "given": autor_jan_nowak.imiona,
                    "family": autor_jan_nowak.nazwisko,
                }
            ],
        },
    )
    return autor_jan_nowak


def _url(nazwa):
    return reverse(f"admin:bpp_{nazwa}_add") + f"?identyfikator_doi={DOI}"


@pytest.mark.parametrize("nazwa,model,skrot_charakteru", MODELE)
def test_rekord_z_crossref_daje_sie_zapisac(
    admin_app,
    z_crossref,
    jednostka,
    zrodlo,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
    nazwa,
    model,
    skrot_charakteru,
):
    form = admin_app.get(_url(nazwa)).forms[f"{nazwa}_form"]

    # Autor i streszczenie pochodzą z CrossRef — test ich nie wpisuje.
    assert form["autorzy_set-0-autor"].value == str(z_crossref.pk)
    assert form["streszczenia-0-streszczenie"].value == "Streszczenie z CrossRef"

    form["charakter_formalny"].force_value(
        str(charaktery_formalne[skrot_charakteru].pk)
    )
    form["typ_kbn"].force_value(str(Typ_KBN.objects.get(skrot="PO").pk))
    form["status_korekty"].force_value(str(next(iter(statusy_korekt.values())).pk))
    if model is Wydawnictwo_Ciagle:
        form["zrodlo"].force_value(str(zrodlo.pk))

    res = form.submit()
    assert res.status_code == 302, res.html.select(".errorlist, .errornote")

    rekord = model.objects.get()
    assert rekord.tytul_oryginalny == "Tytuł z CrossRef"
    assert rekord.doi == DOI
    autorstwo = rekord.autorzy_set.get()
    assert autorstwo.autor == z_crossref
    assert autorstwo.jednostka == jednostka
    streszczenie = rekord.streszczenia.get()
    assert streszczenie.streszczenie == "Streszczenie z CrossRef"
    assert streszczenie.jezyk_streszczenia.skrot_crossref == "en"


@pytest.mark.parametrize("nazwa,model,skrot_charakteru", MODELE)
def test_prefiksy_inlineow_z_doi_sa_unikalne(
    admin_client, z_crossref, nazwa, model, skrot_charakteru
):
    formsety = admin_client.get(_url(nazwa)).context["inline_admin_formsets"]
    prefiksy = [f.formset.prefix for f in formsety]
    assert len(prefiksy) == len(set(prefiksy)), prefiksy


@pytest.mark.parametrize("nazwa,model,skrot_charakteru", MODELE)
def test_edycja_z_doi_w_adresie_pokazuje_autorow_rekordu(
    admin_client,
    z_crossref,
    jednostka,
    typy_odpowiedzialnosci,
    nazwa,
    model,
    skrot_charakteru,
):
    """Przy istniejącym rekordzie ``instance`` też musi dotrzeć do inline'ów."""
    rekord = baker.make(model)
    rekord.dodaj_autora(z_crossref, jednostka)
    url = reverse(f"admin:bpp_{nazwa}_change", args=[rekord.pk])

    res = admin_client.get(url, {"identyfikator_doi": DOI})

    autorzy = next(
        f.formset
        for f in res.context["inline_admin_formsets"]
        if f.formset.prefix == "autorzy_set"
    )
    assert [f.instance.autor for f in autorzy.initial_forms] == [z_crossref]
