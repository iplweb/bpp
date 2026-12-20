"""Moduły PBN pod WYMUSZANĄ ostrą polityką CSP w prawdziwym Chromium.

Skrypty tych stron siedziały inline w szablonach; teraz są w plikach .js
(``src/<app>/static/<app>/js/``), a wartości z szablonu (adresy, teksty)
dostają przez atrybuty ``data-*``. Testy sprawdzają, że strona nie zgłasza
naruszeń CSP ani błędów JS i że przeniesiony kod nadal działa.

Nic nie jest wysyłane do PBN: testy klikają tylko akcje lokalne (podgląd,
przełączniki, pobranie pliku), a odpowiedzi, które mogłyby ruszyć zadania,
są podmieniane przez ``page.route``.
"""

import json
import re

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


@pytest.fixture
def uczelnia_pbn(uczelnia):
    uczelnia.pbn_integracja = True
    uczelnia.save(update_fields=["pbn_integracja"])
    return uczelnia


def test_kolejka_eksportu_lista_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Auto-odświeżanie listy (pbn_export_queue/js/lista.js) pobiera liczniki
    z adresu w data-counts-url."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("pbn_export_queue:export-queue-list"),
    )
    with admin_page.expect_response(lambda r: "/counts/" in r.url) as info:
        admin_page.locator("#auto-refresh-toggle").check()
    assert info.value.status == 200
    expect(admin_page.locator("#progress-container")).to_have_class(
        re.compile(r"\bactive\b")
    )
    admin_page.locator("#auto-refresh-toggle").uncheck()
    expect(admin_page.locator("#progress-container")).not_to_have_class(
        re.compile(r"\bactive\b")
    )

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_kolejka_eksportu_licznik_przycisku_ponow(
    channels_live_server,
    admin_page: Page,
    uczelnia,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
):
    """Odświeżanie liczników (lista.js) aktualizuje też przycisk „Wyślij
    oczekujące (N)”: liczbę w tekście (ikona zostaje) i w potwierdzeniu,
    a przy zerze chowa przycisk."""
    from pbn_export_queue.models import PBN_Export_Queue

    for rekord in (wydawnictwo_ciagle, wydawnictwo_zwarte):
        baker.make(
            PBN_Export_Queue,
            rekord_do_wysylki=rekord,
            zamowil=admin_page.authorized_user,
            retry_after_user_authorised=True,
        )

    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("pbn_export_queue:export-queue-list"),
    )
    przycisk = admin_page.locator('button[data-ponow="autoryzacja"]')
    expect(przycisk).to_contain_text("(2)")

    def odswiez_liczniki():
        toggle = admin_page.locator("#auto-refresh-toggle")
        with admin_page.expect_response(lambda r: "/counts/" in r.url):
            toggle.check()
        toggle.uncheck()

    PBN_Export_Queue.objects.filter_rekord_do_wysylki(wydawnictwo_ciagle).update(
        retry_after_user_authorised=False
    )
    odswiez_liczniki()
    expect(przycisk).to_contain_text("(1)")
    expect(przycisk.locator(".fi-clock")).to_be_attached()
    assert "(1)" in przycisk.get_attribute("data-confirm")

    PBN_Export_Queue.objects.update(retry_after_user_authorised=False)
    odswiez_liczniki()
    expect(przycisk).to_be_hidden()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_kolejka_eksportu_szczegoly_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia, wydawnictwo_ciagle
):
    """Podświetlanie JSON, pobranie pliku i przełącznik widoku komunikatów
    (pbn_export_queue/js/szczegoly.js)."""
    from pbn_api.models.sentdata import SentData
    from pbn_export_queue.models import PBN_Export_Queue

    element = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=admin_page.authorized_user,
        zakonczono_pomyslnie=False,
        komunikat=("2025-01-01 10:00:00.000000+01:00\n=====\nWysyłka nieudana\n"),
    )
    baker.make(
        SentData,
        content_type=ContentType.objects.get_for_model(wydawnictwo_ciagle),
        object_id=wydawnictwo_ciagle.pk,
        data_sent={"tytul": "Praca CSP", "rok": 2024},
        exception='(400, "/api/v1/publications", \'{"message": "Error"}\')',
        api_response_status=400,
    )

    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("pbn_export_queue:export-queue-detail", args=[element.pk]),
    )

    expect(admin_page.locator(".json-highlight__key").first).to_be_attached()

    przycisk = admin_page.locator(".download-file-btn")
    with admin_page.expect_download() as pobranie:
        przycisk.click()
    assert pobranie.value.suggested_filename == f"pbn_export_{element.pk}.json"
    expect(przycisk).to_have_text("Pobrano!")

    expect(admin_page.locator("#raw-messages")).to_be_hidden()
    admin_page.locator("[data-action=toggle-komunikat-view]").click()
    expect(admin_page.locator("#raw-messages")).to_be_visible()
    expect(admin_page.locator("#formatted-messages")).to_be_hidden()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_pobieranie_z_pbn_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Panel pobierania (pbn_downloader_app/js/main.js) odpytuje o status
    zadań z adresów w data-url-*. Przycisków pobierania nie klikamy."""
    bledy = _wymus_ostra_polityke(admin_page)
    with admin_page.expect_response(lambda r: "/api/task-status/" in r.url) as info:
        _otworz(
            admin_page, channels_live_server.url + reverse("pbn_downloader_app:main")
        )
    assert info.value.status == 200
    expect(admin_page.locator("#task-no-data")).to_be_visible()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_import_pbn_panel_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia_pbn
):
    """Kafelki presetów ładowane z data-presets-url i okno konfiguracji
    (pbn_import/js/dashboard.js). Importu nie uruchamiamy."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, channels_live_server.url + reverse("pbn_import:dashboard"))

    karta = admin_page.locator(".pbn-import__preset-card").first
    expect(karta).to_be_visible()
    karta.locator(".select-preset-btn").click()
    expect(admin_page.locator("#import-config-modal")).to_be_visible()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_import_pbn_szczegoly_sesji_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Rozwijanie szczegółów błędu w logach (pbn_import/js/session-detail.js)."""
    from pbn_import.models import ImportLog, ImportSession

    sesja = baker.make(
        ImportSession, user=admin_page.authorized_user, status="failed", config={}
    )
    ImportLog.objects.create(
        session=sesja,
        level="error",
        step="test",
        message="Błąd importu CSP",
        details={"traceback": "Traceback (most recent call last): ..."},
    )

    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("pbn_import:session_detail", args=[sesja.pk]),
    )
    przycisk = admin_page.locator("[data-action=toggle-details]").first
    przycisk.click()
    expect(przycisk).to_have_text("Ukryj szczegóły")
    expect(
        admin_page.locator(".pbn-import__log-message-expanded").first
    ).to_be_visible()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_wysylka_oswiadczen_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Strona wysyłki oświadczeń (pbn_wysylka_oswiadczen/js/main.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("pbn_wysylka_oswiadczen:main"),
    )
    # Panel statusu odświeżany z adresu w data-status-url — bez startu zadania.
    with admin_page.expect_response(lambda r: "status" in r.url) as info:
        admin_page.evaluate("refreshStatusPanel()")
    assert info.value.status == 200

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_komparator_publikacji_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("komparator_publikacji_pbn:comparison_list"),
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_komparator_udzialow_status_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Status zadania (komparator_pbn_udzialy/js/task-status.js): adres API
    i teksty z data-*. Odpowiedź API podmieniona — nic nie startuje."""
    admin_page.route(
        "**/api/task/*/status/",
        lambda route: route.fulfill(
            content_type="application/json",
            body=json.dumps({"status": "PENDING"}),
        ),
    )
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("komparator_pbn_udzialy:task_status", args=["zadanie-csp"]),
    )
    expect(admin_page.locator("#status-container")).to_contain_text(
        "Zadanie oczekuje w kolejce..."
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_komparator_zrodel_status_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("pbn_komparator_zrodel:task_status", args=["zadanie-csp"]),
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_oswiadczenia_auto_pobieranie_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Gotowy plik pobiera się sam po podmianie fragmentu _progress.html przez
    htmx (oswiadczenia/js/auto-pobieranie.js) — skrypt z fragmentu pod ostrą
    CSP by się nie wykonał."""
    from oswiadczenia.models import OswiadczeniaExportTask

    zadanie = baker.make(
        OswiadczeniaExportTask,
        user=admin_page.authorized_user,
        status="running",
        total_items=2,
        processed_items=1,
    )

    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("oswiadczenia:task-status", args=[zadanie.pk]),
    )
    expect(admin_page.locator("#download-link")).to_have_count(0)

    zadanie.result_file.save("oswiadczenia-csp.zip", ContentFile(b"PK\x05\x06"))
    zadanie.status = "completed"
    zadanie.save()

    with admin_page.expect_download(timeout=15000) as pobranie:
        expect(admin_page.locator("#download-link")).to_be_visible(timeout=10000)
    assert pobranie.value.suggested_filename.endswith(".zip")

    _sprawdz_brak_naruszen(admin_page, bledy)
