"""Autor spoza BPP w zgłoszeniu publikacji.

Wiersz autora zgłoszenia może opisywać osobę, której nie ma w BPP: pusty
``autor`` (i ``jednostka``) oraz imiona, nazwisko, ORCID i afiliacja
tekstem. Constraint pilnuje, żeby każdy wiersz był albo autorem z BPP
z jednostką, albo autorem spoza BPP z nazwiskiem. Dotychczasowe wiersze
(zawsze z autorem i jednostką) spełniają go bez zmian.
"""

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("zglos_publikacje", "0032_fd527_etykiety_mnisw"),
    ]

    operations = [
        migrations.AddField(
            model_name="zgloszenie_publikacji_autor",
            name="afiliacja",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Afiliacja podana przez zgłaszającego albo odczytana z PDF.",
                max_length=1024,
                verbose_name="Afiliacja (autor spoza BPP)",
            ),
        ),
        migrations.AddField(
            model_name="zgloszenie_publikacji_autor",
            name="imiona",
            field=models.CharField(
                blank=True,
                default="",
                max_length=512,
                verbose_name="Imiona (autor spoza BPP)",
            ),
        ),
        migrations.AddField(
            model_name="zgloszenie_publikacji_autor",
            name="nazwisko",
            field=models.CharField(
                blank=True,
                default="",
                max_length=256,
                verbose_name="Nazwisko (autor spoza BPP)",
            ),
        ),
        migrations.AddField(
            model_name="zgloszenie_publikacji_autor",
            name="orcid",
            field=models.CharField(
                blank=True,
                default="",
                max_length=19,
                validators=[
                    django.core.validators.RegexValidator(
                        code="orcid_invalid_format",
                        message="Identyfikator ORCID to 4 grupy po 4 znaki oddzielone myślnikami, np. 0000-0002-1825-0097.",
                        regex="^\\d{4}-\\d{4}-\\d{4}-\\d{3}[\\dX]$",
                    )
                ],
                verbose_name="ORCID (autor spoza BPP)",
            ),
        ),
        migrations.AlterField(
            model_name="zgloszenie_publikacji_autor",
            name="autor",
            field=models.ForeignKey(
                blank=True,
                help_text="Puste dla autora spoza BPP (patrz imiona i nazwisko).",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="bpp.autor",
            ),
        ),
        migrations.AlterField(
            model_name="zgloszenie_publikacji_autor",
            name="jednostka",
            field=models.ForeignKey(
                blank=True,
                help_text="Wymagana dla autora z BPP; autor spoza BPP jej nie ma.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to="bpp.jednostka",
            ),
        ),
        migrations.AddConstraint(
            model_name="zgloszenie_publikacji_autor",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("autor__isnull", False), ("jednostka__isnull", False)),
                    models.Q(
                        ("autor__isnull", True),
                        ("jednostka__isnull", True),
                        models.Q(("nazwisko", ""), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="zgloszenie_autor_z_bpp_albo_nazwisko",
                violation_error_message=(
                    "Wybierz autora z bazy (z jednostką) albo wpisz nazwisko "
                    "autora spoza BPP."
                ),
            ),
        ),
    ]
