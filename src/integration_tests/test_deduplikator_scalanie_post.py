"""Przyciski scalania w deduplikatorze autorów wysyłają POST z tokenem CSRF.

Widok scalania przyjmuje tylko POST, więc oba przyciski (scalenie jednego
duplikatu i „Scal wszystkie”) muszą nadal działać z przeglądarki.
"""

import pytest
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from playwright.sync_api import Page

from bpp.models import Autor
from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun

# Adres scalania bywa poprzedzony okresem ewaluacji (/<okres>/scal-autorow/).
URL_SCALANIA = "/scal-autorow/"


@pytest.fixture
def skan_z_duplikatem(transactional_db):
    scan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED,
        finished_at=timezone.now(),
    )
    glowny = baker.make(Autor, nazwisko="Kowalski", imiona="Jan")
    duplikat = baker.make(Autor, nazwisko="Kowalski", imiona="Jan")
    DuplicateCandidate.objects.create(
        scan_run=scan,
        main_autor=glowny,
        duplicate_autor=duplikat,
        confidence_score=85,
        confidence_percent=0.85,
        main_autor_name=str(glowny),
        duplicate_autor_name=str(duplikat),
        scan_mode="pbn",
    )
    return glowny, duplikat


def _scal_i_sprawdz(page: Page, channels_live_server, selektor, duplikat):
    page.goto(
        channels_live_server.url + reverse("deduplikator_autorow:duplicate_authors")
    )
    page.on("dialog", lambda dialog: dialog.accept())

    with page.expect_response(lambda r: URL_SCALANIA in r.url) as info:
        page.locator(selektor).click()

    odpowiedz = info.value
    assert odpowiedz.request.method == "POST"
    assert odpowiedz.status == 200, odpowiedz.text()
    assert odpowiedz.json()["success"] is True
    assert not Autor.objects.filter(pk=duplikat.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_deduplikator_scal_jednego_wysyla_post(
    channels_live_server, admin_page: Page, uczelnia, skan_z_duplikatem
):
    _glowny, duplikat = skan_z_duplikatem
    _scal_i_sprawdz(
        admin_page,
        channels_live_server,
        f"#merge-no-pbn-btn-{duplikat.pk}",
        duplikat,
    )


@pytest.mark.django_db(transaction=True)
def test_deduplikator_scal_wszystkie_wysyla_post(
    channels_live_server, admin_page: Page, uczelnia, skan_z_duplikatem
):
    _glowny, duplikat = skan_z_duplikatem
    _scal_i_sprawdz(admin_page, channels_live_server, "#merge-all-no-pbn-btn", duplikat)
