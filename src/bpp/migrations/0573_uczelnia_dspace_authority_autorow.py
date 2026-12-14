from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0572_identyfikatory_ze_slownika"),
    ]

    operations = [
        migrations.AddField(
            model_name="uczelnia",
            name="dspace_authority_autorow",
            field=models.BooleanField(
                default=False,
                help_text="Gdy zaznaczone, każdy autor w eksporcie do DSpace "
                "dostaje w polu authority swój identyfikator z BPP, a jeśli ma "
                "ORCID — także ORCID (bpp:123|orcid:0000-0000-0000-000X). Dzięki "
                "temu repozytorium może linkować do strony autora w BPP. Zaznacz "
                "dopiero wtedy, gdy pole autora (dc.contributor.author) jest "
                "w DSpace kontrolowane słownikiem (authority-controlled) — "
                "inaczej DSpace odrzuci zapis.",
                verbose_name="Wysyłaj identyfikatory autorów (authority)",
            ),
        ),
    ]
