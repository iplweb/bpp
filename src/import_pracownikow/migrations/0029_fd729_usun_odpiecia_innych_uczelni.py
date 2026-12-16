"""FD 729: usuwa niewykonane odpięcia wskazujące jednostkę innej uczelni niż
uczelnia importu.

Przed poprawką analiza w instalacji z kilkoma uczelniami tworzyła odpięcia
także dla zatrudnień na innych uczelniach. Takie wiersze zostałyby na liście
„Ludzie spoza XLS” starych importów, a po zaznaczeniu — zakończyłyby
zatrudnienie przy zapisie osób. Odpięć wykonanych nie ruszamy (historia
w audycie importu). Importy bez ustalonej uczelni zostają bez zmian.
"""

from django.db import migrations
from django.db.models import F


def usun_odpiecia_innych_uczelni(apps, schema_editor):
    ImportPracownikowOdpiecie = apps.get_model(
        "import_pracownikow", "ImportPracownikowOdpiecie"
    )
    ImportPracownikowOdpiecie.objects.filter(
        wykonane=False, parent__uczelnia__isnull=False
    ).exclude(autor_jednostka__jednostka__uczelnia=F("parent__uczelnia")).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("import_pracownikow", "0028_nadpisuj_daty_zatrudnienia"),
    ]

    operations = [
        migrations.RunPython(
            usun_odpiecia_innych_uczelni, migrations.RunPython.noop, elidable=True
        ),
    ]
