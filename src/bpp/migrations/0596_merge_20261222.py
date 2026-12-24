# Migracja scalająca: PR 1564 (licznik odsłon) i okoliczności wyglądu z dev
# dodały równolegle migrację 0595.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0595_okolicznosci_wygladu"),
        ("bpp", "0595_uczelnia_licz_odslony"),
    ]

    operations = []
