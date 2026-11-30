"""Biogramy w Markdownie → HTML (edytor wizualny jest jedynym edytorem).

Wynik jest tym, co dotąd pokazywała strona autora (ten sam render). Rekordy
w koszu są zamrożone triggerem — zostają w Markdownie i nadal się renderują.
"""

from django.db import migrations, models

from bpp.util.biogram import FORMAT_HTML, FORMAT_MARKDOWN, renderuj_biogram


def zamien_markdown_na_html(apps, schema_editor):
    Autor = apps.get_model("bpp", "Autor")
    wiersze = (
        Autor.objects.filter(biogram_format=FORMAT_MARKDOWN, deleted_at__isnull=True)
        .exclude(biogram="")
        .values_list("pk", "biogram")
    )
    for pk, biogram in list(wiersze):
        # update(), nie save(): to zmiana zapisu, nie edycja autora.
        Autor.objects.filter(pk=pk).update(
            biogram=renderuj_biogram(biogram, FORMAT_MARKDOWN),
            biogram_format=FORMAT_HTML,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0536_rekord_mat_wydawca_id_idx"),
    ]

    operations = [
        migrations.AlterField(
            model_name="autor",
            name="biogram_format",
            field=models.CharField(
                choices=[("md", "Markdown"), ("html", "HTML")],
                default="html",
                editable=False,
                max_length=4,
                verbose_name="Format biogramu",
            ),
        ),
        migrations.RunPython(
            zamien_markdown_na_html, migrations.RunPython.noop, elidable=True
        ),
    ]
