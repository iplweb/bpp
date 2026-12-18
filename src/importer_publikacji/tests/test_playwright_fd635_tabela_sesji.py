"""FD#635 — lista sesji importu mieści się w oknie.

Przy szerokiej czcionce motywu (np. Fira Code), większym tekście albo
węższym oknie tabela sesji wychodziła poza prawą krawędź ekranu: kolumny
„Zmodyfikował” i „Kontynuuj” były ucięte. Teraz tabela przewija się
w poziomie we własnym kontenerze, a strona nie ma poziomego paska.
"""

import pytest
from playwright.sync_api import Page, expect

from importer_publikacji.models import ImportSession

LISTA = "/importer_publikacji/sessions/"

# Szerokość okna i strony oraz prawa krawędź elementu, w którym leży tabela.
POMIAR = """() => {
    const okno = document.documentElement.clientWidth;
    const przewijany = document.querySelector('#sessions-table').parentElement;
    return {
        okno: okno,
        strona: document.documentElement.scrollWidth,
        kontener: przewijany.className,
        kontenerPrawa: przewijany.getBoundingClientRect().right,
        overflowX: getComputedStyle(przewijany).overflowX,
        tabela: document.querySelector('#sessions-table').scrollWidth,
        widoczne: przewijany.clientWidth,
    };
}"""


@pytest.mark.playwright
def test_tabela_sesji_przewija_sie_we_wlasnym_kontenerze(
    channels_live_server, admin_page: Page, admin_user, uczelnia, transactional_db
):
    # Długi DOI i tytuł — jak na zrzucie od klienta.
    for nr in range(3):
        ImportSession.objects.create(
            created_by=admin_user,
            modified_by=admin_user,
            provider_name="CrossRef",
            identifier=f"10.70402/apoz.2026.wasb.978839807044{nr}",
            raw_data={},
            normalized_data={
                "title": "Współczesna architektura środowiska bezpieczeństwa "
                f"— wybrane zagadnienia {nr}",
                "doi": f"10.70402/apoz.2026.wasb.978839807044{nr}",
            },
            status=ImportSession.Status.FETCHED,
        )

    page = admin_page
    page.set_viewport_size({"width": 800, "height": 900})
    page.goto(channels_live_server.url + LISTA)
    expect(page.locator("#sessions-table tbody tr")).to_have_count(3)
    # DataTables skończył inicjalizację (tłumaczenia wczytane).
    expect(page.locator(".dataTables_info")).to_be_visible()

    wynik = page.evaluate(POMIAR)
    # Strona nie przewija się w poziomie, tabela nie wychodzi poza okno.
    assert wynik["strona"] <= wynik["okno"], wynik
    assert wynik["kontenerPrawa"] <= wynik["okno"] + 0.5, wynik
    assert wynik["overflowX"] == "auto", wynik

    # Ostatnia kolumna jest osiągalna przewinięciem kontenera w poziomie
    # (w pionie wiersz może być pod oknem — to zwykłe przewijanie strony).
    kontynuuj = page.locator("#sessions-table tbody tr").first.locator(
        "a", has_text="Kontynuuj"
    )
    expect(kontynuuj).to_be_visible()
    poziomo = page.evaluate(
        """() => {
            const k = document.querySelector('#sessions-table').parentElement;
            k.scrollLeft = k.scrollWidth;
            const a = [...document.querySelectorAll('#sessions-table a')]
                .find((a) => a.textContent.includes('Kontynuuj'))
                .getBoundingClientRect();
            const r = k.getBoundingClientRect();
            return {lewa: a.left, prawa: a.right,
                    kLewa: r.left, kPrawa: r.right};
        }"""
    )
    assert poziomo["lewa"] >= poziomo["kLewa"] - 0.5, poziomo
    assert poziomo["prawa"] <= poziomo["kPrawa"] + 0.5, poziomo

    # Wybór liczby pozycji i stronicowanie zostają poza kontenerem.
    expect(page.locator(".table-scroll .dataTables_length")).to_have_count(0)
    expect(page.locator(".table-scroll .dataTables_paginate")).to_have_count(0)
