"""Usuń oczekujące pary kandydatów, w których autor jest w koszu.

Od wprowadzenia kosza dla autorów (``bpp.0518_autor_soft_delete``) scalony
duplikat nie znika z bazy, więc ``CASCADE`` na ``DuplicateCandidate`` przestał
kasować jego pozostałe pary. Zostawały na liście duplikatów, a próba ich
scalenia kończyła się komunikatem „Nie znaleziono autora” (GlitchTip BPP-52).
Migracja robi jednorazowo to, co dawniej robiła kaskada.
"""

from django.db import migrations
from django.db.models import Q


def usun_pary_z_autorami_w_koszu(apps, schema_editor):
    DuplicateCandidate = apps.get_model("deduplikator_autorow", "DuplicateCandidate")
    DuplicateCandidate.objects.filter(status="pending").filter(
        Q(main_autor__deleted_at__isnull=False)
        | Q(duplicate_autor__deleted_at__isnull=False)
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("deduplikator_autorow", "0013_okres_skanu"),
        ("bpp", "0518_autor_soft_delete"),
    ]

    operations = [
        migrations.RunPython(usun_pary_z_autorami_w_koszu, migrations.RunPython.noop),
    ]
