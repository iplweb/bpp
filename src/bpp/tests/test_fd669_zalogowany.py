"""FD 669: strony dla zalogowanego (poza panelem /admin/) po angielsku."""

import pytest
from django.conf import settings

from django_bpp.forms import BppPasswordChangeForm


def _pobierz(client, url, jezyk="en"):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


@pytest.mark.django_db
def test_pasek_gorny_zalogowanego_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, "/")
    for tekst in (
        "evaluation metrics",
        "integrations",
        "publication deduplicator",
        "Import publications",
        "log in as another user",
    ):
        assert tekst in tresc, tekst
    for tekst in ("metryki ewaluacyjne", "deduplikator publikacji", "integracje<"):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_pasek_gorny_zalogowanego_po_polsku_bez_zmian(admin_client, uczelnia):
    tresc = _pobierz(admin_client, "/", "pl")
    assert "metryki ewaluacyjne" in tresc
    assert "deduplikator publikacji" in tresc
    assert "evaluation metrics" not in tresc


@pytest.mark.django_db
def test_profil_uzytkownika_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, "/bpp/profil/")
    assert "My profile" in tresc
    assert "Display settings" in tresc
    assert "Collapsing long author lists" in tresc
    assert "Ustawienia wyświetlania" not in tresc


@pytest.mark.django_db
def test_zmiana_hasla_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, "/password_change/")
    assert "Change password" in tresc
    assert "It does not need digits" in tresc


@pytest.mark.django_db
def test_podpowiedz_hasla_po_polsku_z_liczba_znakow(admin_user):
    form = BppPasswordChangeForm(user=admin_user)
    tekst = str(form.fields["new_password1"].help_text)
    assert f"Co najmniej {settings.PASSWORD_MIN_LENGTH} znaków" in tekst


@pytest.mark.django_db
def test_raport_slotow_autora_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, "/raport_slotow/raport-slotow-autor/")
    assert "Author selection" in tresc
    assert "Output format" in tresc
    assert "show in the browser" in tresc
