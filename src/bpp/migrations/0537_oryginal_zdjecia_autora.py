import bpp.models.oryginal_zdjecia
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0536_rekord_mat_wydawca_id_idx"),
    ]

    operations = [
        migrations.CreateModel(
            name="OryginalZdjeciaAutora",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "plik",
                    models.ImageField(
                        upload_to=bpp.models.oryginal_zdjecia._sciezka,
                        verbose_name="Oryginał",
                    ),
                ),
                (
                    "kadr",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text="Ostatnio użyty kadr „x,y,bok,obrot”; pusty = "
                        "automatyczny.",
                        max_length=64,
                        verbose_name="Kadr",
                    ),
                ),
                (
                    "zdjecie_nazwa",
                    models.CharField(max_length=255, verbose_name="Plik zdjęcia"),
                ),
                (
                    "autor",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="oryginal_zdjecia",
                        to="bpp.autor",
                    ),
                ),
            ],
            options={
                "verbose_name": "oryginał zdjęcia autora",
                "verbose_name_plural": "oryginały zdjęć autorów",
            },
        ),
    ]
