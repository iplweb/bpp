# Migracja scalająca: PR 1534 (polon_uuid jednostki) i PR 1539 (zakładki
# w formularzach) dodały równolegle migrację 0593.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0593_jednostka_polon_uuid"),
        ("bpp", "0593_zakladki_w_formularzach"),
    ]

    operations = []
