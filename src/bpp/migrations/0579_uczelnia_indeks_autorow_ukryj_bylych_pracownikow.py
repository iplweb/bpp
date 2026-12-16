from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0578_merge_0577"),
    ]

    operations = [
        migrations.AddField(
            model_name="uczelnia",
            name="indeks_autorow_ukryj_bylych_pracownikow",
            field=models.BooleanField(
                default=False,
                help_text="""Pracownik jest pokazywany tylko wtedy, gdy ma aktualną
        jednostkę w zaznaczonej uczelni. Osoba, która była przypisana do
        jednostki uczelni, ale nie ma już aktualnej jednostki (np. zakończyła
        pracę), znika z indeksu. Nie dotyczy osób bez żadnego przypisania
        (decyduje o nich opcja „Pokazuj w indeksie autorów osoby bez
        przypisania do żadnej jednostki”) ani autorów z jednostek obcych.""",
                verbose_name="Ukryj w indeksie autorów byłych pracowników",
            ),
        ),
    ]
