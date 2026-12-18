"""Panel ułatwień dostępu (panel_dostepnosci.html) — następca widgetu UserWay.

Opis: docs/deweloper/panel-dostepnosci.md.
"""

import json

import pytest
from django.test import Client
from django.urls import reverse

from django_bpp.csp import DOMYSLNA_POLITYKA

STRONA = "/bpp/ulatwienia-dostepu/"


def _kontrast(a, b):
    """Kontrast WCAG dwóch kolorów `rgb(r, g, b)` z getComputedStyle."""

    def luminancja(rgb):
        kanaly = [int(x) / 255 for x in rgb[rgb.index("(") + 1 : -1].split(",")[:3]]
        kanaly = [
            k / 12.92 if k <= 0.03928 else ((k + 0.055) / 1.055) ** 2.4 for k in kanaly
        ]
        return 0.2126 * kanaly[0] + 0.7152 * kanaly[1] + 0.0722 * kanaly[2]

    la, lb = luminancja(a), luminancja(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_bez_userway_w_csp():
    assert "userway" not in DOMYSLNA_POLITYKA


@pytest.mark.django_db
@pytest.mark.parametrize("motyw", ["app-blue", "app-green-auto", "app-uafm-ciemny"])
def test_panel_na_pasku_przy_kazdym_motywie(client, uczelnia, motyw):
    uczelnia.theme_name = motyw
    uczelnia.save()
    tresc = client.get("/").content.decode()
    # Dwie kopie: pasek tytułowy (telefon) i pasek menu (komputer).
    assert tresc.count("bpp-dostepnosc bpp-dostepnosc--pasek") == 2
    assert 'class="bpp-dostepnosc__przycisk"' in tresc
    # Bez elementu form: testy (webtest) i skrypty biorą pierwszy formularz
    # strony. Grupy radio każdej kopii mają własne nazwy.
    panel = tresc[tresc.index("bpp-dostepnosc bpp-dostepnosc--pasek") :]
    panel = panel[: panel.index("bpp-dostepnosc__uwaga")]
    assert "<form" not in panel
    assert 'name="bpp-dostepnosc-tekst-telefon"' in tresc
    assert 'name="bpp-dostepnosc-tekst-komputer"' in tresc
    assert "userway" not in tresc.lower()
    # Skrypt startowy ZA arkuszami stylów — arkusz wysokiego kontrastu,
    # który dołącza, musi być ostatni w kaskadzie.
    start = tresc.index("bpp/js/panel-dostepnosci-start")
    assert tresc.rindex('rel="stylesheet"', 0, start) > 0
    assert 'rel="stylesheet"' not in tresc[start : tresc.index("</head>")]
    # Arkusz kontrastu tylko jako bezczynny szablon (bez pobierania).
    szablon = tresc.index('<template id="bpp-wysoki-kontrast-szablon">')
    assert szablon < start
    assert (
        "scss/wysoki-kontrast" in tresc[szablon : tresc.index("</template>", szablon)]
    )
    assert "data-podglad" not in tresc[start : tresc.index("</head>")]


@pytest.mark.django_db
def test_podglad_konfiguratora_nie_stosuje_zapisanych(superuser_client, uczelnia):
    tresc = superuser_client.get("/?podglad_motywu=1").content.decode()
    start = tresc.index("bpp/js/panel-dostepnosci-start")
    assert "data-podglad" in tresc[start : tresc.index("</script>", start)]


@pytest.mark.django_db
def test_strona_ulatwien_dostepu(uczelnia):
    assert reverse("bpp:browse_ulatwienia_dostepu") == STRONA
    res = Client().get(STRONA)
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "bpp-dostepnosc bpp-dostepnosc--strona" in tresc
    # Link w stopce na każdej stronie.
    assert f'href="{STRONA}"' in Client().get("/").content.decode()


@pytest.mark.django_db
def test_deklaracja_dostepnosci_w_panelu(client, uczelnia):
    tresc = client.get("/").content.decode()
    assert "Deklaracja dostępności</a>" not in tresc

    uczelnia.pokazuj_deklaracje_dostepnosci = (
        uczelnia.DeklaracjaDostepnosciChoices.TEKST
    )
    uczelnia.deklaracja_dostepnosci_tekst = "Treść deklaracji."
    uczelnia.save()
    tresc = client.get("/").content.decode()
    adres = reverse("bpp:browse_deklaracja_dostepnosci")
    assert tresc.count(f'<a href="{adres}">Deklaracja dostępności</a>') == 2

    uczelnia.pokazuj_deklaracje_dostepnosci = (
        uczelnia.DeklaracjaDostepnosciChoices.ZEWNETRZNY_URL
    )
    uczelnia.deklaracja_dostepnosci_url = "https://example.com/deklaracja"
    uczelnia.save()
    tresc = client.get("/").content.decode()
    assert (
        tresc.count(
            '<a href="https://example.com/deklaracja">Deklaracja dostępności</a>'
        )
        == 2
    )


# --- W przeglądarce -------------------------------------------------------------


def _przycisk(page):
    return page.locator(".bpp-dostepnosc__przycisk:visible")


def _panel(page):
    return page.locator(".bpp-dostepnosc__panel:visible")


def _atrybuty(page):
    return page.evaluate(
        "Object.fromEntries([...document.documentElement.attributes]"
        ".filter((a) => /^data-(kontrast|tekst|dostepnosc)/.test(a.name))"
        ".map((a) => [a.name, a.value]))"
    )


@pytest.mark.django_db(transaction=True)
def test_panel_otwieranie_zapis_i_przeladowanie(channels_live_server, page, uczelnia):
    uczelnia.theme_name = "app-blue-auto"
    uczelnia.save()

    page.emulate_media(color_scheme="light")
    page.goto(channels_live_server.url + "/")
    page.wait_for_load_state("networkidle")
    assert _atrybuty(page) == {}
    rozmiar = page.evaluate("getComputedStyle(document.documentElement).fontSize")

    _przycisk(page).click()
    assert _przycisk(page).get_attribute("aria-expanded") == "true"
    _panel(page).get_by_label("Wysoki kontrast").check()
    _panel(page).get_by_text("125%").click()
    _panel(page).get_by_label("Podkreślone linki").check()

    assert _atrybuty(page) == {
        "data-kontrast": "wysoki",
        "data-tekst": "2",
        "data-dostepnosc-linki": "",
    }
    zapis = json.loads(page.evaluate("localStorage.getItem('bpp-dostepnosc')"))
    assert zapis == {"kontrast": "wysoki", "tekst": "2", "linki": True}
    page.wait_for_function("document.getElementById('bpp-wysoki-kontrast')?.sheet")
    assert page.evaluate(
        "getComputedStyle(document.documentElement).backgroundColor"
    ) == ("rgb(255, 255, 255)")
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(0, 0, 0)"
    wiekszy = page.evaluate("getComputedStyle(document.documentElement).fontSize")
    assert float(wiekszy[:-2]) == pytest.approx(float(rozmiar[:-2]) * 1.25, abs=0.1)

    # Escape zamyka panel i wraca na przycisk.
    page.keyboard.press("Escape")
    assert _przycisk(page).get_attribute("aria-expanded") == "false"
    assert page.evaluate(
        "document.activeElement.classList.contains('bpp-dostepnosc__przycisk')"
    )

    # Po przeładowaniu ustawienia są od pierwszej klatki (skrypt startowy).
    page.reload()
    page.wait_for_load_state("networkidle")
    assert _atrybuty(page)["data-kontrast"] == "wysoki"
    assert page.locator("link#bpp-wysoki-kontrast").count() == 1
    assert page.locator(".bpp-dostepnosc[data-zmienione]:visible").count() == 1

    _przycisk(page).click()
    _panel(page).get_by_role("button", name="Przywróć domyślne").click()
    assert _atrybuty(page) == {}
    assert page.evaluate("localStorage.getItem('bpp-dostepnosc')") is None


@pytest.mark.django_db(transaction=True)
def test_wysoki_kontrast_ciemny_bez_jasnych_plam(channels_live_server, page, uczelnia):
    """Wysoki kontrast w trybie ciemnym: czarne tło, biały tekst, linki
    AAA (7:1) — na motywie, który sam nie ma trybu ciemnego w systemie."""
    from bpp.tests.tryb_ciemny_audyt_js import JS_AUDYT

    uczelnia.theme_name = "app-green"
    uczelnia.save()

    page.goto(channels_live_server.url + "/")
    page.evaluate(
        "localStorage.setItem('bpp-dostepnosc', '{\"kontrast\": \"wysoki\"}');"
        "localStorage.setItem('bpp-tryb-kolorow', 'ciemny')"
    )
    page.reload()
    page.wait_for_load_state("networkidle")
    tlo = page.evaluate("getComputedStyle(document.documentElement).backgroundColor")
    assert tlo == "rgb(0, 0, 0)"
    assert page.evaluate("getComputedStyle(document.body).color") == (
        "rgb(255, 255, 255)"
    )
    link = page.evaluate(
        "getComputedStyle(document.querySelector('main a[href], #content a[href]')"
        " || document.querySelector('a[href]')).color"
    )
    assert _kontrast(link, tlo) >= 7
    assert page.evaluate(JS_AUDYT, [0.8, 40])["plamy"] == []


@pytest.mark.django_db(transaction=True)
def test_panel_na_telefonie(channels_live_server, page, uczelnia):
    """Telefon: przycisk na pasku tytułowym, panel mieści się w oknie."""
    page.set_viewport_size({"width": 390, "height": 800})
    page.goto(channels_live_server.url + "/")
    page.wait_for_load_state("networkidle")
    assert page.locator(".title-bar .bpp-dostepnosc__przycisk").is_visible()
    _przycisk(page).click()
    ramka = _panel(page).bounding_box()
    assert ramka["x"] >= 0
    assert ramka["x"] + ramka["width"] <= 390
