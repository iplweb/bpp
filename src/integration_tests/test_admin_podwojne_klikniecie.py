"""Moduł redagowania: podwójne kliknięcie nie wysyła formularza dwa razy
(bpp/js/blokada-wysylania.js, dal-blokada-podwojnego-tworzenia.js)."""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor, Konferencja, Typ_KBN, Wydawca
from django_bpp.playwright_util import wait_for_page_load

NAZWA = "Konferencja klikana dwa razy"


def _licz_posty(page: Page, fragment):
    posty = []
    page.on(
        "request",
        lambda r: posty.append(r) if r.method == "POST" and fragment in r.url else None,
    )
    return posty


def _otworz_konferencje(page: Page, live_server):
    page.goto(live_server.url + reverse("admin:bpp_konferencja_add"))
    wait_for_page_load(page)
    page.fill("#id_nazwa", NAZWA)
    return _licz_posty(page, reverse("admin:bpp_konferencja_add"))


def _odpowiadaj_204(page: Page, url):
    """Serwer „nic nie zwraca”: strona zostaje, więc widać stan blokady."""
    page.route(
        f"**{url}*",
        lambda route: (
            route.fulfill(status=204)
            if route.request.method == "POST"
            else route.fallback()
        ),
    )


def _kliknij(przycisk):
    """Klik bez czekania Playwrighta na aktywność przycisku i koniec nawigacji
    (``aria-disabled`` i odpowiedź 204 wstrzymałyby zwykłe ``click()``)."""
    przycisk.evaluate("b => b.click()")


@pytest.mark.parametrize("przycisk", ["_save", "_continue", "_addanother"])
def test_podwojne_klikniecie_jeden_post_jeden_rekord(
    channels_live_server, admin_page: Page, przycisk
):
    posty = _otworz_konferencje(admin_page, channels_live_server)
    # Odpowiedź serwera wstrzymana: drugi klik 200 ms po pierwszym, w trakcie
    # zapisu. (``dblclick`` w jednej chwili Chromium sam skleja w jedno żądanie).
    wstrzymane = []
    admin_page.route(
        f"**{reverse('admin:bpp_konferencja_add')}*",
        lambda route: (
            wstrzymane.append(route)
            if route.request.method == "POST"
            else route.fallback()
        ),
    )
    ramka = admin_page.locator(f"input[name={przycisk}]").bounding_box()
    for _ in range(2):
        admin_page.mouse.click(ramka["x"] + 15, ramka["y"] + ramka["height"] / 2)
        admin_page.wait_for_timeout(200)
    assert len(posty) == 1
    wstrzymane[0].continue_()

    expect(admin_page.locator(".grp-messagelist")).to_contain_text(NAZWA)
    assert len(posty) == 1
    # Nazwa klikniętego przycisku doszła do serwera.
    assert f'name="{przycisk}"' in posty[0].post_data or (
        f"{przycisk}=" in posty[0].post_data
    )
    konferencja = Konferencja.objects.get(nazwa=NAZWA)
    oczekiwany = {
        "_save": reverse("admin:bpp_konferencja_changelist"),
        "_continue": reverse("admin:bpp_konferencja_change", args=[konferencja.pk]),
        "_addanother": reverse("admin:bpp_konferencja_add"),
    }[przycisk]
    assert oczekiwany in admin_page.url


def test_inny_przycisk_i_enter_tez_zablokowane_a_bfcache_odblokowuje(
    channels_live_server, admin_page: Page
):
    posty = _otworz_konferencje(admin_page, channels_live_server)
    _odpowiadaj_204(admin_page, reverse("admin:bpp_konferencja_add"))

    zapisz = admin_page.locator("input[name=_save]")
    _kliknij(zapisz)
    expect(zapisz).to_have_attribute("aria-disabled", "true")
    admin_page.evaluate("document.getElementById('id_nazwa').focus()")
    _kliknij(admin_page.locator("input[name=_continue]"))
    # Enter w polu = wysłanie domyślnym przyciskiem.
    admin_page.keyboard.press("Enter")
    assert len(posty) == 1

    admin_page.evaluate(
        "dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"
    )
    expect(zapisz).not_to_have_attribute("aria-disabled", "true")
    expect(zapisz).to_have_value("Zapisz")
    _kliknij(zapisz)
    expect(zapisz).to_have_attribute("aria-disabled", "true")
    assert len(posty) == 2


def test_powrot_wstecz_pozwala_zapisac_ponownie(channels_live_server, admin_page: Page):
    _otworz_konferencje(admin_page, channels_live_server)
    admin_page.locator("input[name=_save]").click()
    expect(admin_page.locator(".grp-messagelist")).to_contain_text(NAZWA)

    admin_page.go_back()
    wait_for_page_load(admin_page)
    admin_page.fill("#id_nazwa", NAZWA + " II")
    admin_page.locator("input[name=_save]").click()
    expect(admin_page.locator(".grp-messagelist")).to_contain_text(NAZWA + " II")
    assert Konferencja.objects.filter(nazwa__startswith=NAZWA).count() == 2


def test_przerwane_wyslanie_nie_blokuje_formularza(
    channels_live_server, admin_page: Page
):
    """Walidacja HTML5 albo skrypt (np. anulowany „confirm”) zatrzymuje submit."""
    posty = _otworz_konferencje(admin_page, channels_live_server)
    admin_page.evaluate(
        """() => {
            const f = document.getElementById("konferencja_form");
            f.addEventListener("submit", e => e.preventDefault(), {once: true});
            f.noValidate = false;
            const p = document.getElementById("id_nazwa");
            p.required = true;
            p.value = "";
        }"""
    )
    zapisz = admin_page.locator("input[name=_save]")
    zapisz.click()  # HTML5: puste pole wymagane
    admin_page.fill("#id_nazwa", NAZWA)
    zapisz.click()  # preventDefault
    assert posty == []
    zapisz.click()
    expect(admin_page.locator(".grp-messagelist")).to_contain_text(NAZWA)
    assert len(posty) == 1


def test_formularz_do_innego_okna_nie_jest_blokowany(
    channels_live_server, admin_page: Page
):
    posty = _otworz_konferencje(admin_page, channels_live_server)
    _odpowiadaj_204(admin_page, reverse("admin:bpp_konferencja_add"))
    admin_page.evaluate(
        """() => {
            const r = document.createElement("iframe");
            r.name = "ramka";
            document.body.appendChild(r);
            document.getElementById("konferencja_form").target = "ramka";
        }"""
    )
    for ile in (1, 2):
        with admin_page.expect_request(lambda r: r.method == "POST"):
            admin_page.locator("input[name=_save]").click()
        assert len(posty) == ile


def test_lista_z_edycja_zapis_blokowany_akcje_krotko(
    channels_live_server, admin_page: Page
):
    baker.make(Typ_KBN, nazwa="testowy", skrot="tst.")
    url = reverse("admin:bpp_typ_kbn_changelist")
    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    posty = _licz_posty(admin_page, url)
    _odpowiadaj_204(admin_page, url)

    zapisz = admin_page.locator("#grp-changelist-form input[name=_save]")
    _kliknij(zapisz)
    expect(zapisz).to_have_attribute("aria-disabled", "true")
    _kliknij(zapisz)
    assert len(posty) == 1

    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    # Akcja może zwrócić plik (strona zostaje) — blokada tylko na chwilę.
    for czekaj_ms, ile in ((0, 2), (0, 2), (3200, 3)):
        admin_page.wait_for_timeout(czekaj_ms)
        admin_page.evaluate(
            """() => {
                const f = document.getElementById("grp-changelist-form");
                const b = document.createElement("button");
                b.name = "index";
                f.appendChild(b);
                f.requestSubmit(b);
                b.remove();
            }"""
        )
        admin_page.wait_for_timeout(250)
        assert len(posty) == ile


def _wpisz_w_liste(page: Page, pole, tekst):
    page.locator(f"#{pole} + .select2-container .select2-selection").click()
    page.locator(".select2-search__field").press_sequentially(tekst)
    opcja = page.locator(".dal-create")
    expect(opcja).to_contain_text(tekst)
    return opcja


def test_utworz_autora_z_listy_podwojne_klikniecie(
    channels_live_server, admin_page: Page
):
    admin_page.goto(
        channels_live_server.url + reverse("admin:bpp_autor_dyscyplina_add")
    )
    wait_for_page_load(admin_page)
    posty = _licz_posty(admin_page, reverse("bpp:autor-autocomplete"))

    _wpisz_w_liste(admin_page, "id_autor", "Bezzubik Dorota").dblclick()

    expect(admin_page.locator("#id_autor")).not_to_have_value("")
    assert len(posty) == 1
    autor = Autor.objects.get(nazwisko="Bezzubik")
    expect(admin_page.locator("#id_autor")).to_have_value(str(autor.pk))


def test_utworz_z_listy_po_bledzie_mozna_ponowic(
    channels_live_server, admin_page: Page
):
    admin_page.goto(
        channels_live_server.url + reverse("admin:bpp_wydawnictwo_zwarte_add")
    )
    wait_for_page_load(admin_page)
    url = reverse("bpp:wydawca-autocomplete")
    posty = _licz_posty(admin_page, url)
    opcja = _wpisz_w_liste(admin_page, "id_wydawca", "Nowy Wydawca Testowy")

    admin_page.route(
        f"**{url}*",
        lambda route: (
            route.fulfill(status=502)
            if route.request.method == "POST"
            else route.fallback()
        ),
    )
    with admin_page.expect_response(lambda r: r.status == 502):
        opcja.click()
    admin_page.unroute(f"**{url}*")

    opcja.dblclick()
    expect(admin_page.locator("#id_wydawca")).not_to_have_value("")
    assert len(posty) == 2
    assert Wydawca.objects.filter(nazwa="Nowy Wydawca Testowy").count() == 1
