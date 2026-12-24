import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0561_bppuser_autor_potwierdzony_opis"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.CreateModel(
            name="StarySlug",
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
                ("object_id", models.PositiveIntegerField(verbose_name="ID obiektu")),
                ("slug", models.CharField(max_length=1024, verbose_name="Dawny slug")),
                (
                    "utworzono",
                    models.DateTimeField(auto_now_add=True, verbose_name="Data zmiany"),
                ),
                (
                    "content_type",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        to="contenttypes.contenttype",
                        verbose_name="Typ obiektu",
                    ),
                ),
            ],
            options={
                "verbose_name": "dawny slug",
                "verbose_name_plural": "dawne slugi",
                "indexes": [
                    models.Index(
                        fields=["content_type", "object_id"],
                        name="bpp_staryslug_obiekt",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("content_type", "slug"),
                        name="bpp_staryslug_unikalny_w_typie",
                    )
                ],
            },
        ),
    ]
