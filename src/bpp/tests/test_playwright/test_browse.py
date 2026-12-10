import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor, Zrodlo


@pytest.fixture(scope="function")
def autorzy_page(page: Page, live_server):
    # Create many authors starting with A and B to ensure letter pills appear
    # even when filtered by letter (pagination requires > 1 page)
    for i in range(60):
        baker.make(Autor, nazwisko=f"Atest{i}", imiona="foo")
    for i in range(60):
        baker.make(Autor, nazwisko=f"Btest{i}", imiona="bar")

    page.goto(live_server.url + reverse("bpp:browse_autorzy"))
    page.wait_for_load_state("load")
    page.evaluate("Cookielaw.accept()")
    return page


@pytest.mark.django_db
def test_autorzy_search_form(autorzy_page: Page, live_server):
    page = autorzy_page

    # Search for "Atest"
    page.fill("input[name='search']", "Atest")
    page.press("input[name='search']", "Enter")
    page.wait_for_function(
        "() => document.body && document.body.textContent.includes('Atest')"
    )

    # Reload and search for "Btest"
    page.goto(live_server.url + reverse("bpp:browse_autorzy"))
    page.fill("input[name='search']", "Btest")
    page.press("input[name='search']", "Enter")
    page.wait_for_function(
        "() => document.body && !document.body.textContent.includes('Atest')"
    )


@pytest.mark.django_db
@pytest.mark.serial
def test_autorzy_literki(autorzy_page: Page):
    page = autorzy_page

    # Click on letter A (using the letter pill selector from the modern template)
    page.locator("a.autorzy-letter-pill.autorzy-letter-single", has_text="A").click()
    expect(page.locator("body")).to_contain_text("Atest")
    expect(page.locator("body")).not_to_contain_text("Btest")

    # Click on letter B
    page.locator("a.autorzy-letter-pill.autorzy-letter-single", has_text="B").click()
    expect(page.locator("body")).to_contain_text("Btest")
    expect(page.locator("body")).not_to_contain_text("Atest")


@pytest.fixture(scope="function")
def zrodla_page(page: Page, live_server):
    # Create many sources starting with A and B to ensure letter pills appear
    # even when filtered by letter (pagination requires > 1 page)
    for i in range(80):
        baker.make(Zrodlo, nazwa=f"Atest{i}")
    for i in range(80):
        baker.make(Zrodlo, nazwa=f"Btest{i}")

    page.goto(live_server.url + reverse("bpp:browse_zrodla"))
    page.wait_for_load_state("load")
    page.evaluate("Cookielaw.accept()")
    return page


@pytest.mark.django_db
def test_zrodla_literki(zrodla_page: Page):
    page = zrodla_page

    # Click on letter A (using the letter pill selector from the template)
    page.locator("a.letter-pill.letter-single", has_text="A").click()
    expect(page.locator("body")).to_contain_text("Atest")
    expect(page.locator("body")).not_to_contain_text("Btest")

    # Click on letter B
    page.locator("a.letter-pill.letter-single", has_text="B").click()
    expect(page.locator("body")).to_contain_text("Btest")
    expect(page.locator("body")).not_to_contain_text("Atest")


@pytest.mark.django_db
def test_zrodla_search_form(zrodla_page: Page, live_server):
    page = zrodla_page

    # Search for "Atest"
    page.fill("input[name='search']", "Atest")
    page.press("input[name='search']", "Enter")
    page.wait_for_function(
        "() => document.body && document.body.textContent.includes('Atest')"
    )

    # Reload and search for "Btest"
    page.goto(live_server.url + reverse("bpp:browse_zrodla"))
    page.fill("input[name='search']", "Btest")
    page.press("input[name='search']", "Enter")
    page.wait_for_function(
        "() => document.body && !document.body.textContent.includes('Atest')"
    )


def _otworz_strone_autora(page, live_server, autor):
    # Ciasteczko zgody ustawiamy przed wejściem: ``Cookielaw.accept()``
    # przeładowuje stronę, co ściga się z dalszymi krokami testu.
    page.context.add_cookies(
        [{"name": "cookielaw_accepted", "value": "1", "url": live_server.url}]
    )
    page.goto(live_server.url + reverse("bpp:browse_autor", args=(autor.pk,)))


def _czy_post_build_search(odpowiedz):
    return (
        odpowiedz.url.endswith("/bpp/build_search/")
        and odpowiedz.request.method == "POST"
    )


@pytest.mark.django_db
def test_autor_pokaz_wszystkie_prace_wysyla_token(
    page: Page, live_server, uczelnia, autor_jan_kowalski
):
    """Strona autora jest w cache_publiczny, więc nie ma tokenu CSRF w HTML-u.
    Przycisk „Pokaż wszystkie prace” musi dosłać token pobrany w locie
    (token-wyszukiwania.js) i dojść do listy wyników bez błędu 403."""
    _otworz_strone_autora(page, live_server, autor_jan_kowalski)

    with page.expect_response(_czy_post_build_search) as wyslanie:
        page.locator(".autor-page__quick-actions-form button[type=submit]").click()
    assert wyslanie.value.status == 302
    assert "csrfmiddlewaretoken=" in (wyslanie.value.request.post_data or "")

    page.wait_for_url("**/multiseek/results/")
    expect(page.locator("body")).not_to_contain_text("CSRF")


@pytest.mark.django_db
def test_autor_przycisk_poza_formularzem_zachowuje_wartosc(
    page: Page, live_server, uczelnia, autor_jan_kowalski
):
    """Słupki wykresu lat to przyciski poza formularzem (atrybut form=)
    z name=rok. Po dosłaniu tokenu wartość klikniętego przycisku nadal
    musi dojść do BuildSearch."""
    _otworz_strone_autora(page, live_server, autor_jan_kowalski)
    page.evaluate(
        """() => {
            const form = document.querySelector(".autor-page__quick-actions-form");
            form.id = "formularz-testowy";
            const przycisk = document.createElement("button");
            przycisk.type = "submit";
            przycisk.id = "przycisk-testowy";
            przycisk.setAttribute("form", "formularz-testowy");
            przycisk.name = "rok";
            przycisk.value = "2020";
            przycisk.textContent = "2020";
            document.body.prepend(przycisk);
        }"""
    )

    with page.expect_response(_czy_post_build_search) as wyslanie:
        page.click("#przycisk-testowy")
    dane = wyslanie.value.request.post_data or ""
    assert wyslanie.value.status == 302
    assert "csrfmiddlewaretoken=" in dane
    assert "rok=2020" in dane
