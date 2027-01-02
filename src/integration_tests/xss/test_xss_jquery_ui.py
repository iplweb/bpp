"""Regresje XSS w jQuery UI dostarczanym w rzeczywistym bundlu BPP.

Bez wymuszania CSP: test ma wykryć powrót podatnego kodu biblioteki,
nawet jeśli aplikacja nie przekazuje dziś do tych opcji danych z zewnątrz.
"""

import pytest
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load
from integration_tests.xss.ladunki import Tracker


@pytest.mark.parametrize("opcja", ["position.of", "altField", "prevText"])
def test_jquery_ui_nie_wykonuje_html_w_opcjach(
    transactional_db, channels_live_server, page: Page, uczelnia, opcja
):
    tracker = Tracker(page, {901: opcja})
    page.goto(channels_live_server.url + "/")
    wait_for_page_load(page)
    blad = page.evaluate(
        """opcja => {
            // Samo jQuery też ma .position(), ale ignoruje opcję of.
            // Brak modułu UI nie może dać fałszywie zielonego testu XSS.
            if (!jQuery.ui || !jQuery.ui.position ||
                typeof jQuery.fn.datepicker !== "function") {
                return "Bundle nie zawiera modułów position i datepicker jQuery UI";
            }
            const html = "<img src=x onerror=__x(901)>";
            const pole = jQuery("<input>").appendTo(document.body);
            try {
                if (opcja === "position.of") {
                    pole.position({of: html});
                } else {
                    pole.datepicker({[opcja]: html});
                    pole.datepicker("setDate", new Date(2027, 0, 15));
                    pole.datepicker("show");
                }
            } catch (blad) {
                // Poprawiona biblioteka odrzuca HTML użyty jako selektor.
                // Inny błąd zgłosimy po kontroli trackera: nawet przerwany
                // widget mógł już utworzyć obrazek wykonujący onerror.
                if (opcja === "prevText" || !String(blad.message).includes(
                    "Syntax error, unrecognized expression"
                )) {
                    return String(blad);
                }
            }
            return null;
        }""",
        opcja,
    )
    tracker.sprawdz(f"jQuery UI: {opcja}")
    assert blad is None, blad
    if opcja == "prevText":
        poprzedni_miesiac = page.locator("#ui-datepicker-div .ui-datepicker-prev")
        expect(poprzedni_miesiac).to_be_visible()
        expect(poprzedni_miesiac).to_have_text("<img src=x onerror=__x(901)>")
