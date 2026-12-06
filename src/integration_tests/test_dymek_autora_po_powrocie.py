"""Dymek autora na stronie pracy nie zostaje na stałe po kliknięciu i „wstecz”.

Kliknięcie w nazwisko daje mu fokus; przeglądarka po powrocie przyciskiem
„wstecz” przywraca stronę razem z tym fokusem. Gdy fokus pokazywał dymek
(``:focus-within``), dymek klikniętego autora wisiał bez końca, a najechanie
na kolejne nazwiska dokładało ich dymki.
"""

from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load


def _url(wydawnictwo_ciagle):
    return reverse(
        "bpp:browse_praca",
        args=(
            ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
            wydawnictwo_ciagle.pk,
        ),
    )


def test_dymek_autora_chowa_sie_po_powrocie_wstecz(
    channels_live_server,
    page: Page,
    transactional_db,
    wydawnictwo_ciagle,
    autor_jan_kowalski,
    autor_jan_nowak,
    jednostka,
    typ_odpowiedzialnosci_autor,
    denorms,
):
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    wydawnictwo_ciagle.dodaj_autora(autor_jan_nowak, jednostka)
    denorms.flush()

    page.goto(channels_live_server.url + _url(wydawnictwo_ciagle))
    wait_for_page_load(page)

    tipy = page.locator("[data-author-tip]")
    expect(tipy).to_have_count(2)
    dymki = page.locator(".author-tip__dymek")
    pierwszy = tipy.nth(0)

    # Najechanie myszą pokazuje dymek.
    pierwszy.locator("a").first.hover()
    expect(pierwszy.locator(".author-tip__dymek")).to_be_visible()

    # Kliknięcie myszą daje nazwisku fokus. Po „wstecz” przeglądarka
    # przywraca stronę z pamięci (bfcache) razem z tym fokusem — testowy
    # Chromium tego nie robi, więc odtwarzamy ten stan wprost: klik bez
    # przejścia na stronę autora.
    pierwszy.locator("a").first.evaluate(
        "el => el.addEventListener('click', e => e.preventDefault(), {once: true})"
    )
    pierwszy.locator("a").first.click()
    # Strona wraca z pamięci (zdarzenie pageshow z persisted=true).
    page.evaluate(
        "() => window.dispatchEvent("
        "new PageTransitionEvent('pageshow', {persisted: true}))"
    )

    # Mysz poza nazwiskami: żaden dymek nie wisi, mimo fokusu po kliknięciu.
    page.mouse.move(0, 0)
    for i in range(2):
        expect(dymki.nth(i)).to_be_hidden()

    # Najechanie na drugiego autora pokazuje tylko jego dymek.
    tipy.nth(1).locator("a").first.hover()
    expect(dymki.nth(1)).to_be_visible()
    expect(dymki.nth(0)).to_be_hidden()

    # Po odjechaniu myszą chowa się i on.
    page.mouse.move(0, 0)
    expect(dymki.nth(1)).to_be_hidden()


def test_dymek_autora_pokazuje_sie_przy_fokusie_z_klawiatury(
    channels_live_server,
    page: Page,
    transactional_db,
    wydawnictwo_ciagle,
    autor_jan_kowalski,
    jednostka,
    typ_odpowiedzialnosci_autor,
    denorms,
):
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    denorms.flush()

    page.goto(channels_live_server.url + _url(wydawnictwo_ciagle))
    wait_for_page_load(page)

    tip = page.locator("[data-author-tip]").first
    link = tip.locator("a").first
    dymek = tip.locator(".author-tip__dymek")

    # Fokus z klawiatury pokazuje dymek (dla czytników ekranu i nawigacji
    # Tabem), Escape go chowa.
    page.keyboard.press("Shift")  # ostatnie wejście: klawiatura, nie mysz
    link.focus()
    expect(dymek).to_be_visible()
    page.keyboard.press("Escape")
    expect(dymek).to_be_hidden()
