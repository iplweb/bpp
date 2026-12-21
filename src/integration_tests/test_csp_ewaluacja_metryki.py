"""Moduły ewaluacji (metryki, liczba N, optymalizacja publikacji) pod
WYMUSZANĄ ostrą polityką CSP w prawdziwym Chromium.

Skrypty tych stron przeniesiono z szablonów do plików
``<app>/static/<app>/js/``; tu sprawdzamy, że po przeniesieniu nadal
działają (wykresy się rysują, filtry wysyłają formularz), a przeglądarka
nie zgłasza naruszeń CSP ani błędów JS. Mechanizm podmiany nagłówka:
``integration_tests.test_csp_ostra_w_przegladarce``.
"""

from decimal import Decimal

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


@pytest.fixture
def metryka(transactional_db, uczelnia, jednostka):
    from bpp.models import Autor, Dyscyplina_Naukowa
    from ewaluacja_common.models import OkresEwaluacji
    from ewaluacja_common.okres import okres_domyslny
    from ewaluacja_metryki.models import MetrykaAutora

    okres = okres_domyslny() or OkresEwaluacji.objects.create(rok_od=2026, rok_do=2030)
    autor = baker.make(Autor, nazwisko="Cspowski", imiona="Jan")
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Dyscyplina CSP", kod="9.9")
    return MetrykaAutora.objects.create(
        autor=autor,
        dyscyplina_naukowa=dyscyplina,
        jednostka=jednostka,
        uczelnia=uczelnia,
        okres=okres,
        slot_maksymalny=Decimal("4.0"),
        slot_nazbierany=Decimal("2.0"),
        punkty_nazbierane=Decimal("100.0"),
        slot_wszystkie=Decimal("3.0"),
        punkty_wszystkie=Decimal("150.0"),
        srednia_za_slot_nazbierana=Decimal("50.0"),
        procent_wykorzystania_slotow=Decimal("75.0"),
        prace_nazbierane=[],
    )


def _lista(live_server, **parametry):
    url = live_server.url + reverse("ewaluacja_metryki:lista")
    if parametry:
        url += "?" + "&".join(f"{k}={v}" for k, v in parametry.items())
    return url


def test_lista_metryk_tabela_pod_ostra_polityka(
    channels_live_server, admin_page: Page, metryka
):
    """Kółka wykorzystania slotów i filtry (ewaluacja_metryki/js/lista.js,
    dawniej inline)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, _lista(channels_live_server))

    # circleProgress rysuje <canvas> w kółku metryki z danych json_script.
    expect(admin_page.locator(f".circle-progress-{metryka.pk} canvas")).to_have_count(1)

    # Filtr tekstowy: formularz wysyła się sam po 500 ms od ostatniego znaku.
    with admin_page.expect_navigation():
        admin_page.locator('#filter-form input[name="nazwisko"]').fill("Cspow")
    assert "nazwisko=Cspow" in admin_page.url

    # Select: formularz wysyła się od razu po zmianie.
    with admin_page.expect_navigation():
        admin_page.locator("#widok-select").select_option("mapa_ciepla")
    assert "widok=mapa_ciepla" in admin_page.url

    # Wykres Plotly narysowany pod ostrą polityką.
    expect(admin_page.locator("#heatmap-container .main-svg").first).to_be_attached()

    _sprawdz_brak_naruszen(admin_page, bledy)


@pytest.mark.parametrize(
    "widok,kontener",
    [
        ("mapa_ciepla_bloki", "heatmap-blocky-container"),
        ("mapa_konturowa", "contour-container"),
        ("wykres_babelkowy", "bubble-container"),
        ("kontury_z_punktami", "contour-scatter-container"),
        ("efektywnosc_babelki", "efektywnosc-babelki-container"),
        ("efektywnosc_mapa_ciepla", "efektywnosc-mapa-ciepla-container"),
    ],
)
def test_lista_metryk_wykresy_pod_ostra_polityka(
    channels_live_server, admin_page: Page, metryka, widok, kontener
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, _lista(channels_live_server, widok=widok))
    expect(admin_page.locator(f"#{kontener} .main-svg").first).to_be_attached()
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_statystyki_metryk_pod_ostra_polityka(
    channels_live_server, admin_page: Page, metryka
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page, channels_live_server.url + reverse("ewaluacja_metryki:statystyki")
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_szczegoly_metryki_pod_ostra_polityka(
    channels_live_server, admin_page: Page, metryka
):
    """Kółko wykorzystania slotów (ewaluacja_metryki/js/szczegoly.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse(
            "ewaluacja_metryki:szczegoly",
            kwargs={
                "autor_slug": metryka.autor.slug,
                "dyscyplina_kod": metryka.dyscyplina_naukowa.kod,
            },
        ),
    )
    expect(admin_page.locator(".circle-progress-detail canvas")).to_have_count(1)
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_metryki_jednostek_filtr_pod_ostra_polityka(
    channels_live_server, admin_page: Page, metryka
):
    """Filtrowanie jednostek na żywo (ewaluacja_metryki/js/filtr-jednostek.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("ewaluacja_metryki:metryki_jednostek"),
    )
    admin_page.locator("#metryki-jednostek-q").fill("zzzz-nie-ma-takiej")
    expect(admin_page.locator("#metryki-jednostek-brak")).to_be_visible()
    expect(admin_page.locator("#metryki-jednostek-licznik")).to_contain_text(
        "Znaleziono 0 z "
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


@pytest.mark.parametrize(
    "nazwa_url",
    [
        "ewaluacja_liczba_n:index",
        "ewaluacja_liczba_n:autorzy-list",
        "ewaluacja_liczba_n:udzialy-za-calosc-list",
        "ewaluacja_optymalizuj_publikacje:index",
    ],
)
def test_liczba_n_i_optymalizacja_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia, nazwa_url
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, channels_live_server.url + reverse(nazwa_url))
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_liczba_n_filtr_wysyla_formularz_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Wyszukiwanie na liście autorów liczby N wysyła formularz
    (ewaluacja_liczba_n/js/filtry-listy.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("ewaluacja_liczba_n:autorzy-list"),
    )
    with admin_page.expect_navigation():
        admin_page.locator("#search-input").fill("Cspow")
    assert "Cspow" in admin_page.url
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_liczba_n_komentarze_jako_etykiety_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Komentarz udziałów (lata, zaokrąglenia, bonus) zamieniany na etykiety
    (ewaluacja_liczba_n/js/komentarze-udzialow.js) — tekst, nie HTML."""
    from bpp.models import Autor, Dyscyplina_Naukowa
    from ewaluacja_liczba_n.models import IloscUdzialowDlaAutoraZaCalosc

    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Dyscyplina <b>CSP</b>")
    IloscUdzialowDlaAutoraZaCalosc.objects.create(
        autor=baker.make(Autor, nazwisko="Cspowski", imiona="Jan"),
        dyscyplina_naukowa=dyscyplina,
        uczelnia=uczelnia,
        ilosc_udzialow=Decimal("2"),
        ilosc_udzialow_monografie=Decimal("1"),
        komentarz=(
            "Lata z danymi: 2022, 2023"
            "<br>Ilość udziałów zaokrąglona: 1.2345 → 2.0000"
            f"<br>+1 slot (+0.5 monografie): {dyscyplina.nazwa}"
        ),
    )
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("ewaluacja_liczba_n:udzialy-za-calosc-list"),
    )

    komentarz = admin_page.locator(".komentarz-content").first
    expect(komentarz.locator(".year-label")).to_have_text(["2022", "2023"])
    expect(komentarz.locator(".rounded-label.total")).to_have_text(
        "UDZIAŁY 1.23 → 2.00"
    )
    bonus = komentarz.locator(".rounded-label.bonus")
    expect(bonus).to_have_text("+1 SLOT: Dyscyplina <b>CSP</b>")
    expect(bonus.locator("b")).to_have_count(0)

    _sprawdz_brak_naruszen(admin_page, bledy)
