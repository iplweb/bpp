# FD 669: angielskie nazwy jednostek, uczelni i słowników.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0581_uczelnia_liczniki_strony_glownej"),
    ]

    operations = [
        migrations.AddField(
            model_name="charakter_formalny",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="charakter_formalny",
            name="skrot_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywany w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się skrót polski.",
                max_length=128,
                verbose_name="Skrót angielski",
            ),
        ),
        migrations.AddField(
            model_name="dyscyplina_naukowa",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="funkcja_autora",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="funkcja_autora",
            name="skrot_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywany w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się skrót polski.",
                max_length=128,
                verbose_name="Skrót angielski",
            ),
        ),
        migrations.AddField(
            model_name="jednostka",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="jezyk",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="jezyk",
            name="skrot_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywany w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się skrót polski.",
                max_length=128,
                verbose_name="Skrót angielski",
            ),
        ),
        migrations.AddField(
            model_name="typ_kbn",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="typ_kbn",
            name="skrot_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywany w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się skrót polski.",
                max_length=128,
                verbose_name="Skrót angielski",
            ),
        ),
        migrations.AddField(
            model_name="typ_odpowiedzialnosci",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="typ_odpowiedzialnosci",
            name="skrot_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywany w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się skrót polski.",
                max_length=128,
                verbose_name="Skrót angielski",
            ),
        ),
        migrations.AddField(
            model_name="tytul",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
        migrations.AddField(
            model_name="tytul",
            name="skrot_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywany w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się skrót polski.",
                max_length=128,
                verbose_name="Skrót angielski",
            ),
        ),
        migrations.AddField(
            model_name="uczelnia",
            name="nazwa_en",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Pokazywana w angielskiej wersji strony publicznej. Puste = w wersji angielskiej pokazuje się nazwa polska.",
                max_length=512,
                verbose_name="Nazwa angielska",
            ),
        ),
    ]
