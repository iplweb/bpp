"""Powłoka panelu /admin/ (admin/base.html na szablonie grappelli z forka).

Skrypty panelu są w plikach (ostra CSP), a dane dostają z atrybutów data-*.
Testy pilnują, że te dane są na stronie i że nie wróciły dodatki, których
BPP nie używa (przełącznik trybu ciemnego Django, nagłówek „Django
administration”).
"""

import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_admin_dane_dla_skryptow(admin_client):
    tresc = admin_client.get(reverse("admin:index")).content.decode()

    assert 'id="grp-globals"' in tresc  # grp_globals.js z forka grappelli
    assert 'id="bpp-admin-csrf"' in tresc  # admin-baza.js: nagłówek X-CSRFToken
    assert 'id="bpp-session-security"' in tresc
    assert 'id="session_security_warning"' in tresc
    assert "data-warn-after=" in tresc
    assert f'data-log-url="{reverse("admin_dashboard:log_menu_click")}"' in tresc
    # Wylogowanie przez ogólne „logout” (kończy też sesję SSO).
    assert f'<form id="logout-form" action="{reverse("logout")}"' in tresc


@pytest.mark.django_db
def test_admin_bez_dodatkow_grappelli_spoza_bpp(admin_client):
    tresc = admin_client.get(reverse("admin:index")).content.decode()

    assert "admin/js/theme.js" not in tresc
    assert 'id="site-name"' not in tresc
    assert "grp-switch-user" not in tresc
    assert "javascript:" not in tresc


@pytest.mark.django_db
def test_strona_logowania_bez_sesji(client):
    tresc = client.get(reverse("admin:login")).content.decode()

    assert 'id="id_username"' in tresc
    assert "bpp-session-security" not in tresc  # brak sesji do pilnowania
