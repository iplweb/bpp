"""Widoki raportu rozbieżności odtwarzane sygnałem ``post_migrate``.

GlitchTip BPP-3N: na bazach aktualizowanych od grudnia 2025 migracje
``bpp`` 0401–0403 (``DROP TABLE bpp_autorzy_mat/bpp_rekord_mat CASCADE``)
skasowały trzy widoki raportu, a migracje „recreate” 0018–0020 wczytały
zły plik SQL. Raport zwracał błąd 500. Testy startują z baseline, gdzie
widoki są — dlatego tu kasujemy je ręcznie, jak zrobiła to migracja.
"""

from unittest import mock

import pytest
from django.apps import apps
from django.db import connection
from django.db.models.signals import post_migrate
from django.urls import reverse

from bpp.relacje_unmanaged import brakujace_relacje
from rozbieznosci_dyscyplin.models import RozbieznosciView

WIDOKI = [
    # kolejność: od zależnego
    "rozbieznosci_dyscyplin_rozbieznosciview",
    "rozbieznosci_dyscyplin_rozbiezneprzypisaniaview",
    "rozbieznosci_dyscyplin_brakprzypisaniaview",
]


def skasuj_widoki():
    with connection.cursor() as cur:
        for widok in WIDOKI:
            cur.execute(f"DROP VIEW {widok}")


def wyslij_post_migrate():
    """``post_migrate`` tak, jak wysyła go ``migrate`` dla tej aplikacji."""
    config = apps.get_app_config("rozbieznosci_dyscyplin")
    post_migrate.send(
        sender=config,
        app_config=config,
        verbosity=0,
        interactive=False,
        using="default",
        apps=apps,
        plan=[],
    )


@pytest.mark.django_db
def test_post_migrate_odtwarza_skasowane_widoki(zle_przypisana_praca):
    przed = RozbieznosciView.objects.count()
    assert przed > 0

    skasuj_widoki()
    assert {tabela for _, tabela in brakujace_relacje()} == set(WIDOKI)

    wyslij_post_migrate()

    assert brakujace_relacje() == []
    assert RozbieznosciView.objects.count() == przed


@pytest.mark.django_db
def test_raport_po_odtworzeniu_widokow_z_wyszukiwaniem_djangoql(
    admin_app, zle_przypisana_praca
):
    """Dokładnie żądanie z BPP-3N: wyszukiwanie djangoql + filtr."""
    skasuj_widoki()
    wyslij_post_migrate()

    res = admin_app.get(
        reverse("admin:rozbieznosci_dyscyplin_rozbieznosciview_changelist"),
        {"q-l": "on", "q": "rok>=2022", "pracuje_na_uczelni": "tak"},
    )
    assert res.status_code == 200


@pytest.mark.django_db
def test_post_migrate_pomija_baze_przed_migracja_0011():
    """Baza budowana od zera, zatrzymana przed 0011: tabele ``bpp`` mogą
    nie mieć kolumn widoków — handler nic nie robi."""
    skasuj_widoki()
    with mock.patch(
        "rozbieznosci_dyscyplin.widoki.MigrationRecorder.applied_migrations",
        return_value={},
    ):
        wyslij_post_migrate()

    assert {tabela for _, tabela in brakujace_relacje()} == set(WIDOKI)
