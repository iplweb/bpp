"""Reguły pobierania z wyprzedzeniem (Speculation Rules API) w prawdziwym
Chromium.

Żądania prefetch wykonuje proces przeglądarki, więc Playwright (ani CDP
``Network`` strony) ich nie widzi. Sprawdzamy więc przez CDP ``Preload``:

* Chromium sparsował nasze reguły bez błędu (``ruleSetUpdated``),
* kandydatem do pobrania jest link do strony publicznej, a NIE linki do
  eksportów, plików, admina, wylogowania, z ``target=_blank``,
  ``download`` czy klasą ``no-prefetch`` (``preloadingAttemptSourcesUpdated``).
"""

import time

from django.urls import reverse
from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load

STRONA = "/bpp/autor/999999/"

#: Linki, których Chromium NIE może wybrać: (adres, atrybut, wartość).
WYKLUCZONE = [
    ("/bpp/autor/999998/eksport.bib", "", ""),
    ("/bpp/autor/999996/?format=xlsx", "", ""),
    ("/bpp/raporty/ranking-autorow/2020/2024/?_export=xlsx", "", ""),
    ("/bpp/api/bibtex/wydawnictwo_ciagle/1/?pobierz=1", "", ""),
    ("/bpp/plik.pdf", "", ""),
    ("/admin/", "", ""),
    ("/multiseek/", "", ""),
    ("/logout/", "", ""),
    ("/bpp/autor/999997/", "class", "no-prefetch"),
    ("/bpp/autor/999995/", "target", "_blank"),
    ("/bpp/autor/999994/", "download", ""),
]

DOLACZ_LINKI = """
(linki) => {
    for (const [href, atrybut, wartosc] of linki) {
        const a = document.createElement("a");
        a.href = href;
        a.textContent = href;
        if (atrybut) a.setAttribute(atrybut, wartosc);
        document.body.prepend(a);
    }
}
"""


def _kandydaci(zdarzenia):
    urle = set()
    for dane in zdarzenia:
        for zrodlo in dane.get("preloadingAttemptSources", []):
            if zrodlo["key"]["action"] == "Prefetch":
                urle.add(zrodlo["key"]["url"])
    return urle


def test_chromium_wybiera_tylko_dozwolone_linki(
    channels_live_server, page: Page, transactional_db, uczelnia
):
    assert uczelnia.przyspieszaj_nawigacje

    cdp = page.context.new_cdp_session(page)
    reguly, zrodla = [], []
    cdp.on("Preload.ruleSetUpdated", lambda d: reguly.append(d["ruleSet"]))
    cdp.on("Preload.preloadingAttemptSourcesUpdated", lambda d: zrodla.append(d))
    cdp.send("Preload.enable")

    page.goto(channels_live_server.url + reverse("bpp:browse_autorzy"))
    wait_for_page_load(page)
    page.evaluate(DOLACZ_LINKI, [[STRONA, "", ""], *map(list, WYKLUCZONE)])

    baza = channels_live_server.url
    koniec = time.monotonic() + 10
    while baza + STRONA not in _kandydaci(zrodla) and time.monotonic() < koniec:
        page.wait_for_timeout(200)

    assert reguly, "Chromium nie zgłosił zestawu reguł"
    for regula in reguly:
        assert "errorType" not in regula, regula.get("errorMessage")

    kandydaci = _kandydaci(zrodla)
    assert baza + STRONA in kandydaci
    przepuszczone = [href for href, _, _ in WYKLUCZONE if baza + href in kandydaci]
    assert przepuszczone == []
