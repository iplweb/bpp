from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nowe_raporty", "0004_fd527_etykiety_kbn_na_mnisw"),
    ]

    operations = [
        migrations.AddField(
            model_name="definicjaraportu",
            name="captcha_dla_niezalogowanych",
            field=models.BooleanField(
                default=False,
                help_text="Osoba niezalogowana, zanim zobaczy raport i pobierze jego "
                "eksporty (Word, XLSX), musi przejść weryfikację chroniącą przed "
                "automatami. Weryfikacja odbywa się w przeglądarce, bez usług firm "
                "trzecich; zalogowani jej nie przechodzą. Ma znaczenie tylko przy "
                "poziomie dostępu „Wszyscy”.",
                verbose_name="Weryfikacja (captcha) dla niezalogowanych",
            ),
        ),
    ]
