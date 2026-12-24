"""Automatyczne wylogowanie (django-session-security) w adminie.

Wygaśnięcie sesji musi opuścić stronę nawet wtedy, gdy strona pilnuje
niezapisanych zmian (``beforeunload``) albo jest wynikiem POST-u — inaczej
przeglądarka pokazuje pytanie „Opuścić stronę?” / „Wysłać formularz
ponownie?”, a dane zostają na ekranie bez nadzoru.
"""

import pytest
from django.urls import reverse
from playwright.sync_api import Page

# Cofa ostatnią aktywność za próg wygaśnięcia i każe skryptowi to sprawdzić.
WYGAS_SESJE = """() => {
    var s = window.sessionSecurity;
    s.lastActivity = new Date(Date.now() - (s.expireAfter + 5) * 1000);
    s.apply();
}"""


def _zbieraj_okienka(page):
    okienka = []

    def obsluz(dialog):
        okienka.append(dialog.type)
        dialog.dismiss()  # „zostań na stronie” — jak użytkownik, którego nie ma

    page.on("dialog", obsluz)
    return okienka


def _ubrudz_formularz(page):
    page.fill("#id_nazwa", "Niezapisana zmiana")
    page.press("#id_nazwa", "Tab")  # change → data-dirty na formularzu
    page.wait_for_function("window.sessionSecurity.trackingEnabled === true")
    page.fill("#id_skrot", "nz")
    page.press("#id_skrot", "Tab")
    page.wait_for_selector("form[data-dirty]", state="attached")


@pytest.mark.django_db(transaction=True)
def test_wygasniecie_sesji_mimo_innej_ochrony_przed_wyjsciem(
    admin_page: Page, channels_live_server
):
    url = channels_live_server.url + reverse("admin:bpp_funkcja_autora_add")
    admin_page.goto(url)
    _ubrudz_formularz(admin_page)
    # Inny kod strony (wtyczka, edytor) też pyta przed wyjściem.
    admin_page.evaluate("""() => window.addEventListener("beforeunload", (e) => {
        e.preventDefault();
        e.returnValue = "niezapisane";
    })""")
    okienka = _zbieraj_okienka(admin_page)

    with admin_page.expect_navigation():
        admin_page.evaluate(WYGAS_SESJE)

    assert okienka == []


@pytest.mark.django_db(transaction=True)
def test_wygasniecie_sesji_na_stronie_po_post(admin_page: Page, channels_live_server):
    url = channels_live_server.url + reverse("admin:bpp_funkcja_autora_add")
    admin_page.goto(url)
    # Pusty formularz: admin odpowiada na POST stroną z błędami.
    with admin_page.expect_navigation():
        admin_page.click("input[name=_save]")
    admin_page.wait_for_selector(".errornote, .grp-errornote, .errorlist")

    okienka = _zbieraj_okienka(admin_page)
    with admin_page.expect_request(lambda r: r.is_navigation_request()) as zadanie:
        admin_page.evaluate(WYGAS_SESJE)

    # Bez ponownego wysłania formularza (przeglądarka zapytałaby o zgodę).
    assert zadanie.value.method == "GET"
    assert okienka == []
