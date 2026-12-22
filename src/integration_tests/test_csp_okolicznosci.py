"""Nakładki okolicznościowe w Chromium: krok „Okoliczności” konfiguratora
i strona z żałobą, pod wymuszaną ostrą polityką CSP."""

import pytest
from django.urls import reverse
from django.utils.timezone import localdate
from playwright.sync_api import Page, expect

from bpp.models import OkolicznoscWygladu
from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)

# Zamiast kompilatora motywów: od razu odsyła pusty CSS dla każdego wariantu.
_ATRAPA_KOMPILATORA = """
self.onmessage = function (e) {
    var css = {};
    e.data.warianty.forEach(function (w) { css[w[0]] = "/* atrapa */"; });
    self.postMessage({ id: e.data.id, css: css });
};
"""


def _otworz_konfigurator(page: Page, live_server):
    """Konfigurator bez kompilowania motywu (3 MB Sassa i kilka sekund
    procesora) — okoliczności od motywu nie zależą."""
    page.route(
        "**/motyw-kompilator-worker.js*",
        lambda route: route.fulfill(
            content_type="text/javascript", body=_ATRAPA_KOMPILATORA
        ),
    )
    _otworz(page, live_server.url + reverse("bpp:konfigurator_wygladu"))


def test_zaloba_z_konfiguratora(channels_live_server, admin_page: Page, uczelnia):
    page = admin_page
    bledy = _wymus_ostra_polityke(page)
    _otworz_konfigurator(page, channels_live_server)

    page.locator('.kroki [data-krok="okolicznosci"]').click()
    karta = page.locator('details[data-okolicznosc="zaloba"]')
    karta.locator("summary").click()

    # Podgląd działa przed włączeniem i nie zmienia strony.
    karta.get_by_role("button", name="Pokaż na podglądzie").click()
    ramka = page.frame_locator("iframe[data-podglad]").first
    expect(ramka.locator('html[data-okolicznosc="zaloba"]')).to_be_attached(
        timeout=15000
    )
    assert not OkolicznoscWygladu.objects.exists()

    # Koniec przed początkiem: błąd przy polu, nic nie zapisane.
    dzis = localdate().isoformat()
    karta.locator("[name=wlaczona]").check()
    karta.locator("[name=koniec]").fill("2020-01-01")
    karta.get_by_role("button", name="Zapisz").click()
    expect(karta.locator('[data-pole="koniec"] .blad')).to_be_visible()

    karta.locator("[name=koniec]").fill(dzis)
    karta.locator("[name=komunikat]").fill("Z żalem żegnamy")
    karta.get_by_role("button", name="Zapisz").click()
    aktywna = page.locator("#okolicznosc-aktywna")
    expect(aktywna).to_contain_text("Teraz na stronie: Żałoba")
    assert OkolicznoscWygladu.objects.get().wlaczona

    aktywna.get_by_role("button", name="Wyłącz teraz").click()
    expect(aktywna).to_be_hidden()
    assert not OkolicznoscWygladu.objects.get().wlaczona
    _sprawdz_brak_naruszen(page, bledy)
    # Po „Wyłącz teraz” podgląd wczytuje się od nowa — nie czekamy na niego.
    page.unroute_all(behavior="ignoreErrors")


def test_szukanie_opcji_znajduje_okolicznosci(
    channels_live_server, admin_page: Page, uczelnia
):
    page = admin_page
    _otworz_konfigurator(page, channels_live_server)
    szukaj = page.locator("#szukaj-opcji")
    karty = page.locator("details[data-okolicznosc]:visible")
    dodaj = page.locator("#okolicznosc-dodaj")

    szukaj.fill("zaloba")
    expect(karty).to_have_count(1)
    expect(karty.locator("[name=komunikat]")).to_be_visible()
    expect(dodaj).to_be_hidden()
    expect(page.locator("#wynik-szukania")).to_have_text("1 opcja")

    szukaj.fill("święta")
    expect(karty).to_have_count(3)
    szukaj.fill("jubileusz")
    expect(karty).to_have_count(0)
    expect(dodaj).to_be_visible()

    # Opcja motywu nie wyciąga okoliczności, a wyczyszczenie wraca do kroku.
    szukaj.fill("favicon")
    expect(page.locator(".krok-okolicznosci")).to_be_hidden()
    szukaj.fill("")
    page.locator('.kroki [data-krok="okolicznosci"]').click()
    expect(karty).to_have_count(4)
    expect(page.locator("details[data-okolicznosc][open]")).to_have_count(0)


@pytest.mark.parametrize("szerokosc", [390, 1280])
def test_szarosci_nie_psuja_przyklejonego_paska(
    transactional_db, channels_live_server, page: Page, uczelnia, szerokosc
):
    dzis = localdate()
    OkolicznoscWygladu.objects.create(
        uczelnia=uczelnia,
        rodzaj="zaloba",
        wlaczona=True,
        poczatek=dzis,
        koniec=dzis,
        komunikat="Z żalem żegnamy",
    )
    bledy = _wymus_ostra_polityke(page)
    page.set_viewport_size({"width": szerokosc, "height": 700})
    _otworz(page, channels_live_server.url + "/")
    assert "grayscale" in page.evaluate(
        "getComputedStyle(document.documentElement).filter"
    )
    expect(page.locator(".bpp-okolicznosc-ozdoba:visible")).to_have_count(1)
    # Kir stoi w miejscu logo BPP, nie obok niego.
    expect(page.locator(".top-bar .bpp-logo")).to_be_hidden()
    expect(page.get_by_text("Z żalem żegnamy")).to_be_visible()
    # Element position: fixed zostaje przy oknie także po przewinięciu.
    przewiniecie, gora = page.evaluate(
        """() => {
            document.body.style.minHeight = "3000px";
            const e = document.createElement("div");
            e.style.cssText = "position: fixed; top: 0; height: 1px; width: 1px";
            document.body.append(e);
            window.scrollTo(0, 500);
            return [window.scrollY, e.getBoundingClientRect().top];
        }"""
    )
    # Bez równości z 500: przeglądarka potrafi skorygować przewinięcie o parę
    # pikseli (w CI było 496).
    assert przewiniecie > 100
    assert gora == 0
    _sprawdz_brak_naruszen(page, bledy)
