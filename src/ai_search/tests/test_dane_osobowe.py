"""Dane osobowe są zasłaniane, zanim pytanie opuści formularz."""

import pytest
from django.urls import reverse

from ai_search import forms
from ai_search.models import AISearchQuery, Rozmowa
from ai_search.tests.test_czat import (  # noqa: F401
    SKRYPT,
    _ai,
    _napisz,
    _odpowiedz,
    model,
    redaktor,
)

PESEL = "4405140" + "1359"


@pytest.mark.django_db
def test_pesel_z_czatu_nie_trafia_do_modelu_ani_do_bazy(redaktor, model):  # noqa: F811
    wyslane = model(_odpowiedz(error="Nie ma takich danych."))
    _, adres = _napisz(redaktor, f"mój pesel {PESEL}, znajdź moje prace")

    assert PESEL not in wyslane()[0]
    assert "mój pesel [pesel], znajdź moje prace" in wyslane()[0]
    assert PESEL not in str(Rozmowa.objects.get().tury)
    assert PESEL not in AISearchQuery.objects.get().pytanie
    assert "[pesel]" in redaktor.get(adres).content.decode()


@pytest.mark.parametrize("klasa", [forms.CzatForm, forms.AISearchForm])
@pytest.mark.parametrize(
    "pytanie,oczekiwane",
    [
        ("prace jan.kowalski@uczelnia.example", "prace [email]"),
        (f"pesel: {PESEL}", "pesel: [pesel]"),
        ("DOI 10.1016/j.cell.2020.01.001", "DOI 10.1016/j.cell.2020.01.001"),
        ("ORCID 0000-0002-1825-0097", "ORCID 0000-0002-1825-0097"),
        ("prace żółwia\nz lat 2021–2024", "prace żółwia\nz lat 2021–2024"),
    ],
)
def test_filtr_w_obu_formularzach(klasa, pytanie, oczekiwane):
    form = klasa({"pytanie": pytanie})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["pytanie"] == oczekiwane


@pytest.mark.django_db
def test_awaria_filtra_blokuje_wyslanie(redaktor, model, monkeypatch, caplog):  # noqa: F811
    wyslane = model()
    monkeypatch.setattr("bpp.sentry_config.pii_strip_event", None)
    r = redaktor.post(
        reverse("ai_search:czat"), {"pytanie": "prace o cukrzycy"}, headers=SKRYPT
    )
    assert r.status_code == 400
    assert "nie wysłano" in r.json()["blad"]
    assert wyslane() == []
    assert "RuntimeError" in caplog.text
    assert "cukrzycy" not in caplog.text
