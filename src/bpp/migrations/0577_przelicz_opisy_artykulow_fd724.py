from django.db import migrations


def przelicz_opisy_artykulow(apps, schema_editor):
    """FD#724: opis bibliograficzny artykułu z pustymi „Informacjami” składa
    się teraz z pól Rok, Tom, Nr zeszytu i Strony. Oznacz artykuły do
    przeliczenia ``opis_bibliograficzny_cache`` — tylko „dirty”, przeliczenie
    dokańcza asynchroniczna kolejka denorm (jak 0532)."""
    from denorm import denorms
    from django.db.models import Q

    from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle

    # Zmienia się opis tylko tam, gdzie „Informacje” są puste.
    denorms.rebuild_instances_of(
        Wydawnictwo_Ciagle, Q(informacje="") | Q(informacje__isnull=True)
    )


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0576_identyfikatory_autora_poprawki_adresow"),
    ]

    operations = [
        migrations.RunPython(przelicz_opisy_artykulow, migrations.RunPython.noop),
    ]
