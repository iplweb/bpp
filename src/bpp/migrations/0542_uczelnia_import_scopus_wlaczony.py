from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0541_uczelnia_pokazuj_ukryty_jezyk_fd513"),
    ]

    operations = [
        migrations.AddField(
            model_name="uczelnia",
            name="import_scopus_wlaczony",
            field=models.BooleanField(
                default=False,
                help_text="Włącza import CiteScore z pliku Scopus (operacje → import "
                "punktacji źródeł). Zaznacz dopiero po sprawdzeniu, że umowa uczelni "
                "z Elsevier pozwala te wartości pobierać, przechowywać w BPP "
                "i publikować. Ręczne wpisywanie CiteScore przy źródle działa "
                "niezależnie od tego ustawienia.",
                verbose_name="Uczelnia ma licencję pozwalającą na import z pliku "
                "Scopus",
            ),
        ),
    ]
