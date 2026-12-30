"""Poziom dostępu „Wszyscy — niezalogowani po weryfikacji (captcha)”.

Raporty dostępne dotąd dla wszystkich przechodzą na nowy poziom: osoba
niezalogowana przed raportem i przed każdym eksportem przechodzi weryfikację
chroniącą przed automatami. Administrator może przywrócić dostęp bez
weryfikacji w adminie („Wszyscy — niezalogowani bez weryfikacji”).
"""

from django.db import migrations, models

WSZYSCY = "wszyscy"
WSZYSCY_CAPTCHA = "wszyscy_captcha"


def wszyscy_za_captcha(apps, schema_editor):
    DefinicjaRaportu = apps.get_model("nowe_raporty", "DefinicjaRaportu")
    DefinicjaRaportu.objects.filter(poziom_dostepu=WSZYSCY).update(
        poziom_dostepu=WSZYSCY_CAPTCHA
    )


def captcha_na_wszyscy(apps, schema_editor):
    DefinicjaRaportu = apps.get_model("nowe_raporty", "DefinicjaRaportu")
    DefinicjaRaportu.objects.filter(poziom_dostepu=WSZYSCY_CAPTCHA).update(
        poziom_dostepu=WSZYSCY
    )


class Migration(migrations.Migration):
    dependencies = [
        ("nowe_raporty", "0004_fd527_etykiety_kbn_na_mnisw"),
    ]

    operations = [
        migrations.AlterField(
            model_name="definicjaraportu",
            name="poziom_dostepu",
            field=models.CharField(
                choices=[
                    (
                        "wszyscy_captcha",
                        "Wszyscy — niezalogowani po weryfikacji (captcha)",
                    ),
                    ("wszyscy", "Wszyscy — niezalogowani bez weryfikacji"),
                    ("zalogowani", "Zalogowani"),
                    ("staff", "Redagujący (is_staff)"),
                    ("superuser", "Superużytkownicy"),
                ],
                default="zalogowani",
                help_text="„Po weryfikacji (captcha)”: osoba niezalogowana, zanim "
                "zobaczy raport albo pobierze jego eksport (Word, XLSX), przechodzi "
                "za każdym razem weryfikację chroniącą przed automatami — "
                "w przeglądarce, bez usług firm trzecich. Zalogowani jej nie "
                "przechodzą.",
                max_length=20,
                verbose_name="Poziom dostępu",
            ),
        ),
        migrations.RunPython(wszyscy_za_captcha, captcha_na_wszyscy),
    ]
