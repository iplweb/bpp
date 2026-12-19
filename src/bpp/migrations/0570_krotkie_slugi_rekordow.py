"""Krótsze slugi publikacji: licznik wejść na dawne adresy + triggery denorm.

Slug publikacji zależy teraz tylko od tytułu (``get_slug``), więc triggery
denorm, które przeliczały go po zmianie autorów, źródła czy wydawnictwa
nadrzędnego, są zbędne. ``install_triggers`` (``post_migrate``) tworzy tylko
triggery z bieżącego kodu i nie kasuje tych, których kod już nie zna —
dlatego zdejmujemy wszystkie triggery denorm, a ``post_migrate`` na końcu
``migrate`` instaluje komplet od nowa (jak w 0403).

Samych slugów migracja NIE przelicza: robi to kolejka denorm w tle, po
starcie nowego workera (``bpp.przeliczenia``, wpis ``slugi_rekordow``) —
na dużej bazie (setki tysięcy rekordów) w migracji trwałoby to za długo,
a znaczniki dodane tutaj mogłyby zostać przeliczone starym kodem.
"""

from django.core.management import call_command
from django.db import migrations, models


def zdejmij_triggery_denorm(apps, schema_editor):
    # Reinstalacja: sygnał ``post_migrate`` (``denorm.apps``) po wszystkich
    # migracjach, na kompletnym schemacie.
    call_command("denorm_drop")


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0569_uczelnia_altmetric_ksztalty_plumx_wyglad"),
    ]

    operations = [
        migrations.AddField(
            model_name="staryslug",
            name="licznik_trafien",
            field=models.PositiveIntegerField(default=0, verbose_name="Liczba wejść"),
        ),
        migrations.AddField(
            model_name="staryslug",
            name="ostatnie_trafienie",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="Ostatnie wejście"
            ),
        ),
        migrations.RunPython(zdejmij_triggery_denorm, migrations.RunPython.noop),
    ]
