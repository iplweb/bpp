"""Automatyczne wylogowanie (django-session-security) w części publicznej.

Strona wyświetlona po POST-cie nie może być po wygaśnięciu sesji wczytana
ponownie z tym samym POST-em — przeglądarka zapytałaby „Wysłać formularz
ponownie?” i zostawiła dane na ekranie.
"""

import pytest
from playwright.sync_api import Page

WYGAS_SESJE = """() => {
    var s = window.sessionSecurity;
    s.lastActivity = new Date(Date.now() - (s.expireAfter + 5) * 1000);
    s.apply();
}"""


@pytest.mark.django_db(transaction=True)
def test_wygasniecie_sesji_na_stronie_po_post(admin_page: Page, channels_live_server):
    url = channels_live_server.url + "/"

    # Dokument z POST-u: serwer odda tę samą stronę, co na GET.
    def post_jako_get(route):
        if route.request.method == "POST":
            route.fulfill(response=route.fetch(method="GET", post_data=None))
        else:
            route.continue_()

    admin_page.route(url, post_jako_get)
    admin_page.goto(url)
    with admin_page.expect_navigation():
        admin_page.evaluate(
            """(adres) => {
                var f = document.createElement("form");
                f.method = "post";
                f.action = adres;
                document.body.appendChild(f);
                f.submit();
            }""",
            url,
        )
    admin_page.wait_for_function("window.sessionSecurity !== null")
    admin_page.unroute(url)

    okienka = []
    admin_page.on("dialog", lambda d: (okienka.append(d.type), d.dismiss()))
    with admin_page.expect_request(lambda r: r.is_navigation_request()) as zadanie:
        admin_page.evaluate(WYGAS_SESJE)

    assert zadanie.value.method == "GET"
    assert okienka == []
