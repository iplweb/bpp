"""„Anuluj” w pytaniu ``data-confirm`` zatrzymuje też akcje wykonywane
skryptem, a nie tylko domyślne działanie przycisku (wysłanie formularza).

Skrypty stron słuchają kliknięć na ``document``, tak samo jak
``event-handlers.js``, który zadaje pytanie.
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page

from bpp.models import Autor
from django_bpp.playwright_util import wait_for_page_load
from import_dyscyplin.models import Import_Dyscyplin, Import_Dyscyplin_Row


def _kliknij_i_odpowiedz(page: Page, selektor, zgoda):
    pytania = []

    def na_dialog(d):
        pytania.append(d.message)
        (d.accept if zgoda else d.dismiss)()

    page.once("dialog", na_dialog)
    page.locator(selektor).click()
    page.wait_for_timeout(500)
    assert len(pytania) == 1


@pytest.mark.django_db(transaction=True)
def test_integracja_dyscyplin(admin_page: Page, uczelnia, channels_live_server):
    page = admin_page
    imp = baker.make(
        Import_Dyscyplin,
        owner=page.authorized_user,
        stan=Import_Dyscyplin.STAN.PRZEANALIZOWANY,
    )
    baker.make(
        Import_Dyscyplin_Row,
        parent=imp,
        autor=baker.make(Autor),
        stan=Import_Dyscyplin_Row.STAN.NOWY,
        original={},
    )
    zlecenia = []

    def zlecenie(route):
        zlecenia.append(route.request.url)
        route.fulfill(json={"status": "ok"})

    page.route("**/api/integruj/**", zlecenie)
    page.goto(
        channels_live_server.url + reverse("import_dyscyplin:detail", args=(imp.pk,))
    )
    wait_for_page_load(page)

    _kliknij_i_odpowiedz(page, "[data-integrate-action]", zgoda=False)
    assert zlecenia == []
    assert not page.locator("#modal1").is_visible()

    _kliknij_i_odpowiedz(page, "[data-integrate-action]", zgoda=True)
    assert len(zlecenia) == 1


@pytest.mark.django_db(transaction=True)
def test_czyszczenie_formularza_wyszukiwarki(
    admin_page: Page, uczelnia, channels_live_server
):
    page = admin_page
    page.goto(channels_live_server.url + reverse("multiseek:index"))
    wait_for_page_load(page)
    page.evaluate(
        """() => {
            window.__czyszczenia = 0;
            window.resetMultiseekTitle = () => { window.__czyszczenia += 1; };
        }"""
    )

    _kliknij_i_odpowiedz(page, "#resetFormButton", zgoda=False)
    assert page.evaluate("window.__czyszczenia") == 0

    _kliknij_i_odpowiedz(page, "#resetFormButton", zgoda=True)
    assert page.evaluate("window.__czyszczenia") == 1
