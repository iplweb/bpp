# FD 745: angielska nazwa dyscypliny 2.11 „ochrona dziedzictwa i konserwacja
# zabytków”, której brakowało w 0586 (dyscyplina doszła do wykazu później).
#
# Jak w 0586: wypełnia TYLKO puste pole angielskie, dopasowanie po kodzie.
# Cofnięcie migracji niczego nie zmienia.

import importlib

from django.db import migrations

_0586 = importlib.import_module("bpp.migrations.0586_wersja_angielska_slowniki_dane")

DYSCYPLINY = {
    "2.11": "heritage protection and conservation of monuments",
}


def naprzod(apps, schema_editor):
    Dyscyplina_Naukowa = apps.get_model("bpp", "Dyscyplina_Naukowa")
    for obj in Dyscyplina_Naukowa.objects.all():
        nazwa_en = DYSCYPLINY.get(_0586._kod_dyscypliny(obj.kod))
        if nazwa_en:
            _0586._ustaw_puste(obj, {"nazwa_en": nazwa_en})


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0587_wersja_angielska_slowniki_uczelni"),
    ]

    operations = [
        migrations.RunPython(naprzod, migrations.RunPython.noop),
    ]
