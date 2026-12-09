"""Wyszukiwarka pokazuje nazwy obiektów z bazy jako tekst, nie HTML.

Dotyczy etykiet pól autocomplete: na liście podpowiedzi oraz po odtworzeniu
zapisanego formularza.
"""

import json

import pytest
from django.urls import reverse
from django.utils import translation
from model_bakery import baker
from multiseek.logic import EQUAL_FEMALE, EQUAL_NONE
from multiseek.models import SearchForm
from playwright.sync_api import Page, expect
from taggit.models import Tag

from bpp.models import Autor, BppUser, Jednostka

ZNACZNIKI = '<img src=x onerror="window.__xss=1">'
PREFIKS = "Etykietatekst"


def _sprawdz_tekst(page: Page, kontener, oczekiwany):
    expect(page.locator(kontener).first).to_contain_text(oczekiwany)
    expect(page.locator(f"{kontener} img")).to_have_count(0)
    # Obrazek z błędnym adresem wywołuje onerror dopiero po nieudanym
    # pobraniu — dajemy przeglądarce chwilę.
    page.wait_for_timeout(500)
    assert page.evaluate("window.__xss") is None


def _otworz_wyszukiwarke(page: Page, url):
    page.goto(url)
    page.evaluate("Cookielaw.accept()")
    page.wait_for_selector("#multiseek-szukaj", state="visible")


@pytest.mark.django_db
@pytest.mark.parametrize("rodzaj", ["autor", "jednostka"])
def test_multiseek_odtworzony_formularz_etykieta_jako_tekst(
    rodzaj, page: Page, live_server, jednostka
):
    with translation.override("pl"):
        if rodzaj == "autor":
            obiekt = baker.make(
                Autor, nazwisko=ZNACZNIKI + PREFIKS, imiona="Jan", tytul=None
            )
            pole, operator = "Nazwisko i imię", str(EQUAL_NONE)
        else:
            Jednostka.objects.filter(pk=jednostka.pk).update(
                nazwa=ZNACZNIKI + PREFIKS
            )
            obiekt = Jednostka.objects.get(pk=jednostka.pk)
            pole, operator = "Jednostka", str(EQUAL_FEMALE)

    formularz = SearchForm.objects.create(
        name=f"formularz {rodzaj}",
        public=True,
        owner=baker.make(BppUser),
        data=json.dumps(
            {
                "form_data": [
                    None,
                    {
                        "field": pole,
                        "operator": operator,
                        "value": str(obiekt.pk),
                        "prev_op": None,
                    },
                ]
            }
        ),
    )

    _otworz_wyszukiwarke(page, live_server.url + reverse("multiseek:index"))
    # Wczytanie zapisanego formularza to POST (multiseek.js), nie link.
    with page.expect_navigation():
        page.evaluate("pk => multiseek.loadFormById(pk)", formularz.pk)
    page.wait_for_selector("#multiseek-szukaj", state="visible")

    _sprawdz_tekst(page, "#frame-0 .select2-selection__rendered", ZNACZNIKI)


@pytest.mark.django_db
@pytest.mark.parametrize("rodzaj", ["slowa_kluczowe", "jednostka"])
def test_multiseek_podpowiedzi_etykieta_jako_tekst(
    rodzaj, page: Page, live_server, jednostka
):
    if rodzaj == "slowa_kluczowe":
        Tag.objects.create(name=PREFIKS + ZNACZNIKI)
        pole = "Słowa kluczowe"
    else:
        Jednostka.objects.filter(pk=jednostka.pk).update(nazwa=PREFIKS + ZNACZNIKI)
        pole = "Jednostka"

    _otworz_wyszukiwarke(page, live_server.url + reverse("multiseek:index"))

    page.select_option("#frame-0 select#type", label=pole)
    page.locator("#frame-0 .select2-selection").first.click()
    page.locator(".select2-search__field").fill(PREFIKS)

    _sprawdz_tekst(page, ".select2-results__option", ZNACZNIKI)
