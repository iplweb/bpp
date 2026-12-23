import os
import re

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page

from bpp.models import Uczelnia
from django_bpp.playwright_util import proper_click_element, wait_for_page_load


@pytest.mark.timeout(300)
@pytest.mark.django_db(transaction=True)
def test_integracyjny(admin_page: Page, channels_live_server):
    """Wzorcowy plik od listy importów do wyników analizy. Zadania wykonuje
    serwer testowy, między stronami przechodzi sama przeglądarka."""
    baker.make(Uczelnia)
    admin_page.goto(channels_live_server.url + reverse("import_dyscyplin:index"))

    # Accept cookies
    admin_page.evaluate("Cookielaw.accept()")
    wait_for_page_load(admin_page)

    admin_page.click("#add-new-file")
    file_path = os.path.join(
        os.path.dirname(__file__), "../static/import_dyscyplin/xlsx/default.xlsx"
    )
    admin_page.set_input_files("#id_plik", file_path)
    admin_page.click("#id_submit")

    admin_page.wait_for_url(re.compile("/okresl-kolumny/"), timeout=20000)
    wait_for_page_load(admin_page)
    proper_click_element(admin_page, "#submit-id-submit")

    admin_page.wait_for_url(re.compile(r"/detail/\d+/\?notification=1"), timeout=60000)
    # Wiersze dociąga DataTables.
    admin_page.wait_for_function(
        "() => document.body.textContent.includes('Lubelski')", timeout=60000
    )
