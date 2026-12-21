"""Szablon logowania do panelu: ``admin/login.html`` nadpisany w BPP."""

import pytest
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string


def _plik_js(sciezka):
    with open(finders.find(sciezka), encoding="utf-8") as plik:
        return plik.read()


@pytest.fixture
def strona_logowania(client, db):
    response = client.get("/admin/login/?next=/admin/bpp/")
    assert response.status_code == 200
    return response.content.decode()


def test_logowanie_bez_zdarzenia_load_z_jquery(strona_logowania):
    # .load(fn) jako zdarzenie usunięto w jQuery 3 — kończy się wyjątkiem.
    assert "$(window).load(" not in strona_logowania
    # Fokus ustawia plik (ostra CSP: bez skryptów inline).
    assert "bpp/js/admin-logowanie-fokus." in strona_logowania
    assert 'getElementById("id_username")' in _plik_js(
        "bpp/js/admin-logowanie-fokus.js"
    )


@pytest.mark.parametrize(
    "fragment",
    [
        'class="grp-login',
        "csrfmiddlewaretoken",
        'id="id_username"',
        'id="id_password"',
        'name="next" value="/admin/bpp/"',
        'type="submit"',
        # extrahead z admin/base_site.html
        "htmx",
        "bpp/js/admin-pokaz-strone.",
    ],
)
def test_logowanie_zachowuje_elementy_strony(strona_logowania, fragment):
    assert strona_logowania.count(fragment) >= 1


def test_logowanie_extrahead_base_site_tylko_raz(strona_logowania):
    assert strona_logowania.count("bpp/js/admin-pokaz-strone.") == 1


def test_logowanie_microsoft_dziedziczy_poprawke(db):
    # django_microsoft_auth renderuje microsoft/admin_login.html, który w BPP
    # dziedziczy z admin/login.html.
    html = render_to_string("microsoft/admin_login.html")
    assert "$(window).load(" not in html
    assert 'id="id_username"' in html
