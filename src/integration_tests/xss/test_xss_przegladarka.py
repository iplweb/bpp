"""„Trujące” dane w przeglądarce: żaden ładunek nie może się wykonać.

Każda strona z ``strony.py`` jest otwierana z zatrutymi danymi; potem
scenariusze interaktywne (podpowiedzi wyszukiwarki, autouzupełnianie
w adminie). Po każdym kroku tracker sprawdza wywołania ``__x``, okna
dialogowe i wstrzyknięte węzły. Opis: docs/deweloper/ochrona-przed-xss.md.
"""

import json

import pytest
from django.urls import reverse
from django.utils import translation
from model_bakery import baker
from multiseek.logic import EQUAL_FEMALE, EQUAL_NONE
from multiseek.models import SearchForm
from playwright.sync_api import Page, expect

from bpp.models import BppUser
from django_bpp.playwright_util import przejdz_do_zakladki, wait_for_page_load
from integration_tests.xss.ladunki import PREFIKS, SELEKTOR_WSTRZYKNIETYCH, ladunek
from integration_tests.xss.strony import STRONY, parametry


def _zaloguj_admina(request):
    # Dokłada ciasteczko sesji admina do tej samej strony przeglądarki.
    request.getfixturevalue("admin_page")


def _otworz(page: Page, url: str, nazwa: str):
    odpowiedz = page.goto(url)
    wait_for_page_load(page)
    assert odpowiedz is not None and odpowiedz.status < 400, (
        f"{nazwa}: HTTP {odpowiedz and odpowiedz.status} dla {url}"
    )


@pytest.mark.parametrize("strona", parametry(STRONY))
def test_strona_z_trujacymi_danymi(
    transactional_db,
    page: Page,
    channels_live_server,
    trujace_dane,
    tracker,
    request,
    strona,
):
    for nazwa in strona.fikstury:
        request.getfixturevalue(nazwa)
    if strona.rola == "admin":
        _zaloguj_admina(request)
    t = tracker(page)

    _otworz(page, channels_live_server.url + strona.url(trujace_dane), strona.nazwa)
    t.sprawdz(strona.nazwa)


def test_tracker_wykrywa_wykonanie(
    transactional_db, page: Page, channels_live_server, trujace_dane, tracker
):
    """Meta-test: ładunek wstawiony jako HTML na stronie BPP musi zostać
    wykryty. Chroni przed fałszywą zielenią (np. CSP w testach, zmiana
    ładunku albo trackera)."""
    t = tracker(page)
    _otworz(page, channels_live_server.url + "/", "strona główna")
    page.evaluate(
        "html => document.body.insertAdjacentHTML('beforeend', html)", ladunek(42)
    )
    trafienia, wezly = t.wyniki()
    assert 42 in trafienia
    assert wezly > 0
    with pytest.raises(AssertionError, match="wykonane ładunki"):
        t.sprawdz("meta-test")


# ---------------------------------------------------------------------------
# Wyszukiwarka (multiseek): podpowiedzi, wybór, odtworzenie formularza
# ---------------------------------------------------------------------------


def _otworz_wyszukiwarke(page: Page, url: str):
    _otworz(page, url, "wyszukiwarka")
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    page.wait_for_selector("#multiseek-szukaj", state="visible")


@pytest.mark.parametrize(
    "pole",
    ["Nazwisko i imię", "Jednostka", "Źródło", "Wydawca", "Słowa kluczowe"],
)
def test_wyszukiwarka_podpowiedzi_i_wynik(
    transactional_db,
    page: Page,
    channels_live_server,
    trujace_dane,
    tracker,
    pole,
):
    t = tracker(page)
    _otworz_wyszukiwarke(page, channels_live_server.url + reverse("multiseek:index"))

    page.select_option("#frame-0 select#type", label=pole)
    page.locator("#frame-0 .select2-selection").first.click()
    page.locator(".select2-search__field").fill(PREFIKS)
    opcja = page.locator(".select2-results__option", has_text=PREFIKS).first
    expect(opcja).to_be_visible()
    t.sprawdz(f"wyszukiwarka, podpowiedzi pola {pole}")

    opcja.click()
    expect(page.locator("#frame-0 .select2-selection__rendered").first).to_contain_text(
        PREFIKS
    )
    t.sprawdz(f"wyszukiwarka, wybrane pole {pole}")

    page.locator("#multiseek-szukaj").click()
    wait_for_page_load(page)
    page.wait_for_timeout(1000)
    t.sprawdz(f"wyszukiwarka, wyniki dla pola {pole}")


@pytest.mark.parametrize(
    ("pole", "operator", "obiekt"),
    [
        ("Nazwisko i imię", str(EQUAL_NONE), "autor"),
        ("Jednostka", str(EQUAL_FEMALE), "jednostka"),
        ("Źródło", str(EQUAL_NONE), "zrodlo"),
    ],
)
def test_wyszukiwarka_odtworzony_formularz(
    transactional_db,
    page: Page,
    channels_live_server,
    trujace_dane,
    tracker,
    pole,
    operator,
    obiekt,
):
    with translation.override("pl"):
        formularz = SearchForm.objects.create(
            name=f"formularz {obiekt}",
            public=True,
            owner=baker.make(BppUser),
            data=json.dumps(
                {
                    "form_data": [
                        None,
                        {
                            "field": pole,
                            "operator": operator,
                            "value": str(getattr(trujace_dane, obiekt).pk),
                            "prev_op": None,
                        },
                    ]
                }
            ),
        )
    t = tracker(page)
    _otworz_wyszukiwarke(page, channels_live_server.url + reverse("multiseek:index"))
    # Wczytanie zapisanego formularza to POST (multiseek.js), nie link.
    with page.expect_navigation():
        page.evaluate("pk => multiseek.loadFormById(pk)", formularz.pk)
    page.wait_for_selector("#multiseek-szukaj", state="visible")
    expect(page.locator("#frame-0 .select2-selection__rendered").first).to_contain_text(
        PREFIKS
    )
    t.sprawdz(f"wyszukiwarka, odtworzony formularz ({pole})")


# ---------------------------------------------------------------------------
# Globalna wyszukiwarka (strona publiczna) i nawigacja w adminie
# ---------------------------------------------------------------------------


def test_globalna_wyszukiwarka(
    transactional_db, page: Page, channels_live_server, trujace_dane, tracker
):
    t = tracker(page)
    _otworz(page, channels_live_server.url + "/", "strona główna")
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    page.wait_for_function("() => typeof window.openGlobalSearch === 'function'")
    page.keyboard.press("/")
    page.wait_for_selector("#globalSearchInput", state="visible")
    page.fill("#globalSearchInput", PREFIKS)
    expect(page.locator("#globalSearchResults")).to_contain_text(PREFIKS)
    t.sprawdz("globalna wyszukiwarka, wyniki")


def test_globalna_wyszukiwarka_podswietla_tylko_tekst(
    transactional_db, page: Page, channels_live_server, jednostka
):
    # Etykieta z ampersandem: w HTML-u z serwera to „&amp;”. Podświetlenie
    # frazy „amp” ma objąć wyłącznie tekst („Amp”), nie encję — inaczej
    # użytkownik widzi dosłowne „&amp;” z podświetlonym „amp”.
    from bpp.models import Autor

    baker.make(Autor, nazwisko="Ampicylinowski & Syn", imiona="Jan")
    _otworz(page, channels_live_server.url + "/", "strona główna")
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    page.wait_for_function("() => typeof window.openGlobalSearch === 'function'")
    page.keyboard.press("/")
    page.wait_for_selector("#globalSearchInput", state="visible")
    page.fill("#globalSearchInput", "amp")
    pozycja = page.locator("#globalSearchResults .search-result-item").filter(
        has_text="Ampicylinowski"
    )
    expect(pozycja.first).to_be_visible()
    tekst = pozycja.first.text_content()
    assert "Ampicylinowski & Syn" in tekst
    assert "&amp;" not in tekst
    podswietlenia = pozycja.first.locator("[class^='search-highlight']")
    # Jedno trafienie: „Amp” na początku nazwiska; encja &amp; to tekst „&”.
    assert podswietlenia.all_text_contents() == ["Amp"]


def test_admin_nawigacja(
    transactional_db,
    page: Page,
    channels_live_server,
    trujace_dane,
    tracker,
    request,
):
    _zaloguj_admina(request)
    t = tracker(page)
    _otworz(page, channels_live_server.url + reverse("admin:index"), "admin")
    page.locator(
        ".globalNavForm .select2-selection, #div_id_global_nav_value .select2-selection"
    ).first.click()
    page.locator(".select2-search__field").fill(PREFIKS)
    expect(
        page.locator(".select2-results__option", has_text=PREFIKS).first
    ).to_be_visible()
    t.sprawdz("admin, nawigacja: podpowiedzi")


# ---------------------------------------------------------------------------
# Autouzupełnianie w formularzach admina (DAL/select2)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "rekord", "pole"),
    [
        ("wydawnictwo_ciagle", "ciagle", "zrodlo"),
        ("wydawnictwo_ciagle", "ciagle", "konferencja"),
        ("wydawnictwo_ciagle", "ciagle", "autorzy_set-0-autor"),
        ("wydawnictwo_ciagle", "ciagle", "autorzy_set-0-jednostka"),
        ("wydawnictwo_zwarte", "zwarte", "wydawca"),
        ("wydawnictwo_zwarte", "zwarte", "seria_wydawnicza"),
    ],
)
def test_admin_autouzupelnianie(
    transactional_db,
    page: Page,
    channels_live_server,
    trujace_dane,
    tracker,
    request,
    model,
    rekord,
    pole,
):
    _zaloguj_admina(request)
    t = tracker(page)
    _otworz(
        page,
        channels_live_server.url
        + reverse(
            f"admin:bpp_{model}_change", args=(getattr(trujace_dane, rekord).pk,)
        ),
        f"admin {model}",
    )
    # Etykieta zapisanej wartości (selected) jest renderowana przy otwarciu.
    t.sprawdz(f"admin {model}: formularz")

    if pole.startswith("autorzy_set-"):
        # Autorzy rekordu są w osobnej zakładce formularza.
        przejdz_do_zakladki(page, "autorzy")
    kontener = page.locator(f"#select2-id_{pole}-container")
    expect(kontener).to_contain_text(PREFIKS)
    kontener.click()
    page.locator(".select2-container--open .select2-search__field").fill(PREFIKS)
    expect(
        page.locator(".select2-results__option", has_text=PREFIKS).first
    ).to_be_visible()
    t.sprawdz(f"admin {model}: podpowiedzi pola {pole}")

    page.keyboard.press("Enter")
    expect(page.locator(SELEKTOR_WSTRZYKNIETYCH)).to_have_count(0)
    t.sprawdz(f"admin {model}: wybór w polu {pole}")
