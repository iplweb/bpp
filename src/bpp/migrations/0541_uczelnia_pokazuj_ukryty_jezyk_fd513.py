from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0540_jezyk_kody_crossref_fd513"),
    ]

    operations = [
        migrations.AddField(
            model_name="uczelnia",
            name="pokazuj_ukryty_jezyk_po_uzyciu",
            field=models.BooleanField(
                default=True,
                verbose_name="Ustawiaj status „widoczny” językom ukrytym, gdy tworzony "
                "jest rekord z nimi",
                help_text="Dotyczy rekordów dodawanych importerem publikacji i formularzem "
                "wypełnianym danymi z CrossRef, gdy źródło podaje język ukryty na listach "
                "wyboru. Włączone: zapisanie rekordu w tym języku z powrotem pokazuje "
                "go na listach. Wyłączone: rekord dostaje ten język, ale język "
                "pozostaje ukryty.",
            ),
        ),
    ]
