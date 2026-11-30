"""Akcje na listach z przeciąganiem (adminsortable2) w szablonach Grappelli.

GlitchTip BPP-FRONTEND-12/13: adminsortable2 podmienia ``actions.js`` Grappelli
na wersję dla zwykłego admina Django; ta szuka ``#changelist-form`` i pada.
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page

from bpp.models import RodzajJednostki, Wydawnictwo_Ciagle_Autor


@pytest.fixture
def bledy(admin_page: Page):
    lista = []
    admin_page.on("pageerror", lambda e: lista.append(str(e)))
    return lista


def _otworz(page, server, url):
    page.goto(server.url + url)
    page.wait_for_selector("tr input.action-select")
    page.wait_for_function("() => typeof window.Actions === 'function'")


def _sprawdz_zaznaczanie(page):
    wiersze = page.locator("tr input.action-select")
    ile = wiersze.count()
    licznik = page.locator("span.grp-action-counter")

    wiersze.first.check()
    assert "1" in licznik.inner_text()
    assert page.locator("tr.grp-selected").count() == 1

    page.locator("#action-toggle").check()
    assert page.locator("tr input.action-select:checked").count() == ile
    assert page.locator("tr.grp-selected").count() == ile


def test_autorzy_rekordu(
    channels_live_server, admin_page: Page, bledy, wydawnictwo_ciagle_z_autorem
):
    url = reverse("admin:bpp_wydawnictwo_ciagle_autor_changelist")
    _otworz(
        admin_page,
        channels_live_server,
        f"{url}?rekord__id__exact={wydawnictwo_ciagle_z_autorem.pk}",
    )
    assert Wydawnictwo_Ciagle_Autor.objects.exists()
    _sprawdz_zaznaczanie(admin_page)
    assert bledy == []


def test_slownik_rodzajow_jednostek(
    channels_live_server, admin_page: Page, bledy, transactional_db
):
    baker.make(RodzajJednostki, _quantity=3)
    _otworz(
        admin_page,
        channels_live_server,
        reverse("admin:bpp_rodzajjednostki_changelist"),
    )
    _sprawdz_zaznaczanie(admin_page)
    assert bledy == []


def test_przeciagniecie_nie_udaje_niezapisanych_zmian(
    channels_live_server, admin_page: Page, bledy, transactional_db
):
    """Zdarzenie „change” z przeciągania nie może włączyć ostrzeżenia
    o niezapisanych zmianach (poprawka z actions.js adminsortable2)."""
    baker.make(RodzajJednostki, _quantity=3)
    _otworz(
        admin_page,
        channels_live_server,
        reverse("admin:bpp_rodzajjednostki_changelist"),
    )
    admin_page.evaluate(
        """() => {
            window.pytania = 0;
            window.confirm = () => { window.pytania += 1; return false; };
            const tb = document.getElementById("result_list").tBodies[0];
            tb.classList.add("ignore-list-changes");
            tb.dispatchEvent(new Event("change", {bubbles: true}));
            tb.classList.remove("ignore-list-changes");
            document.querySelector("#grp-changelist-form")
                .addEventListener("submit", (e) => e.preventDefault());
            document.querySelector("#grp-changelist-form button[name=index]").click();
        }"""
    )
    assert admin_page.evaluate("window.pytania") == 0
    assert bledy == []
