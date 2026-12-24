"""Komunikat błędu scalania w deduplikatorze autorów jest wstawiany jako tekst.

Komunikat przychodzi z serwera i może zawierać nazwy z bazy (np. nazwę
jednostki z walidacji afiliacji), więc nie może być interpretowany jako HTML.
"""

import pytest
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor, Jednostka, RodzajJednostki
from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun

ZNACZNIKI = '<img src=x onerror="window.__xss=1">'


@pytest.mark.django_db(transaction=True)
def test_deduplikator_blad_scalania_jako_tekst(
    channels_live_server, admin_page: Page, uczelnia, jednostka, wydawnictwo_ciagle
):
    rodzaj = RodzajJednostki.objects.create(
        nazwa="Rodzaj bez afiliacji", autor_moze_afiliowac=True
    )
    Jednostka.objects.filter(pk=jednostka.pk).update(
        nazwa=ZNACZNIKI + " Wydz", rodzaj=rodzaj
    )
    jednostka.refresh_from_db()

    glowny = baker.make(Autor, nazwisko="Kowalski", imiona="Jan")
    duplikat = baker.make(Autor, nazwisko="Kowalski", imiona="Jan")
    wydawnictwo_ciagle.dodaj_autora(duplikat, jednostka, afiliuje=True)
    # Rodzaj jednostki zmieniony już po przypisaniu autorstwa: przeniesienie
    # autorstwa na głównego autora nie przejdzie walidacji afiliacji.
    RodzajJednostki.objects.filter(pk=rodzaj.pk).update(autor_moze_afiliowac=False)

    scan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED,
        finished_at=timezone.now(),
    )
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

    admin_page.goto(
        channels_live_server.url + reverse("deduplikator_autorow:duplicate_authors")
    )
    admin_page.on("dialog", lambda dialog: dialog.accept())
    with admin_page.expect_response(lambda r: "/scal-autorow/" in r.url) as info:
        admin_page.locator(f"#merge-no-pbn-btn-{duplikat.pk}").click()
    assert info.value.json()["success"] is False

    alert = admin_page.locator(".merge-error-alert")
    expect(alert).to_contain_text("Błąd scalania")
    expect(alert).to_contain_text(ZNACZNIKI)
    expect(admin_page.locator(".merge-error-alert img")).to_have_count(0)
    admin_page.wait_for_timeout(500)
    assert admin_page.evaluate("window.__xss") is None
    assert Autor.objects.filter(pk=duplikat.pk).exists()
