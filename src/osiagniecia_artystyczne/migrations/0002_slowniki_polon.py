"""Słowniki POL-on (rodzaje i typy osiągnięć, zasięgi, kraje) z kopii
dołączonej do BPP — pobranej 11.12.2026 z publicznego API POL-on.
Aktualizacja: ``manage.py odswiez_slowniki_osiagniec_artystycznych``."""

from django.db import migrations

from osiagniecia_artystyczne.slowniki import wczytaj_kopie, zastosuj


def wczytaj(apps, schema_editor):
    modele = {
        nazwa: apps.get_model("osiagniecia_artystyczne", nazwa)
        for nazwa in (
            "Rodzaj_Osiagniecia",
            "Typ_Osiagniecia",
            "Zasieg_Osiagniecia",
            "Kraj",
        )
    }
    zastosuj(wczytaj_kopie(), modele)


class Migration(migrations.Migration):
    dependencies = [("osiagniecia_artystyczne", "0001_initial")]

    operations = [migrations.RunPython(wczytaj, migrations.RunPython.noop)]
