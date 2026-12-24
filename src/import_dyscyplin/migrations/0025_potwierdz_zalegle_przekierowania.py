"""Oznacz stare przekierowania importu dyscyplin jako odebrane.

Do tej pory przeglądarka nigdy nie dostawała tych powiadomień, więc wszystkie
zostały w bazie jako nieodebrane. Bez tego karta otwarta w chwili aktualizacji
(np. z wypełnianym formularzem kolumn) po ponownym połączeniu gniazda dostałaby
przekierowanie z dawno zakończonego etapu.
"""

from django.db import migrations


def potwierdz(apps, schema_editor):
    apps.get_model("channels_broadcast", "Notification").objects.filter(
        channel_name__startswith="import_dyscyplin.import_dyscyplin-",
        acknowledged=False,
    ).update(acknowledged=True)


class Migration(migrations.Migration):
    dependencies = [
        ("import_dyscyplin", "0024_faza_b_ii2_repoint_wydzial"),
        ("channels_broadcast", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(potwierdz, migrations.RunPython.noop, elidable=True),
    ]
