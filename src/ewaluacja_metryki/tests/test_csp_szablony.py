"""Szablony metryk bez skryptów inline (CSP bez 'unsafe-inline'): odświeżenie
strony zamawia znacznik data-odswiez-strone-po, a kod jest w pliku
ewaluacja_metryki/js/odswiez-strone.js."""

from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import RequestFactory


def test_status_box_po_zakonczeniu_zamawia_odswiezenie_bez_skryptu_inline():
    request = RequestFactory().get("/", HTTP_HX_REQUEST="true")
    status = SimpleNamespace(
        w_trakcie=False,
        data_zakonczenia=None,
        anulowane=False,
        okres=None,
    )
    html = render_to_string(
        "ewaluacja_metryki/partials/status_box.html",
        {
            "status_generowania": status,
            "previous_status_was_running": True,
            "request": request,
        },
    )
    assert 'data-odswiez-strone-po="1000"' in html
    assert "<script" not in html


def test_brak_metryk_w_trakcie_zamawia_odswiezenie_z_pliku():
    stan = SimpleNamespace(
        ma_metryki=False,
        w_trakcie=True,
        uruchomiono_teraz=False,
        okres="2022-2025",
        status=SimpleNamespace(liczba_do_przetworzenia=0),
    )
    html = render_to_string(
        "ewaluacja_metryki/_brak_metryk.html", {"stan_metryk": stan}
    )
    assert 'data-odswiez-strone-po="15000"' in html
    assert "ewaluacja_metryki/js/odswiez-strone." in html
    assert "<script>" not in html
