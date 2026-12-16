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
        jednostkę w zaznaczonej uczelni albo trwające (niezakończone)
        przypisanie do jej jednostki. Osoba, której wszystkie przypisania do
        jednostek uczelni są zakończone, znika z indeksu. Nie dotyczy osób bez
        żadnego przypisania (decyduje o nich opcja „Pokazuj w indeksie autorów
        osoby bez przypisania do żadnej jednostki”) ani autorów z jednostek
        obcych.""",
                verbose_name="Ukryj w indeksie autorów byłych pracowników",
            ),
        ),
    ]
