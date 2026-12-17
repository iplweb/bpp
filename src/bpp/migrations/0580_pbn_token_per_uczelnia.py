"""Tokeny PBN osobno dla każdej uczelni.

PBN wydaje token użytkownika w ramach aplikacji konkretnej uczelni, więc
jeden token na konto (``bpp_bppuser.pbn_token``) nie wystarczał w instalacji
z kilkoma uczelniami — drugie logowanie nadpisywało pierwsze.

Starych tokenów świadomie NIE przenosimy: po aktualizacji każdy loguje się
do PBN ponownie (menu PBN → autoryzuj PBN API) i dostaje token dla uczelni,
na której stronie to zrobił. Tokeny PBN i tak wygasają, a w instalacji
wielouczelnianej nie wiadomo, która aplikacja wydała stary token.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import bpp.fields


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0579_uczelnia_indeks_autorow_ukryj_bylych_pracownikow"),
    ]

    operations = [
        # Pola znikają z modelu, ale kolumny zostają w bazie na jedno wydanie:
        # cofnięcie obrazu na poprzednią wersję (bez cofania migracji) musi
        # działać, a stary kod czyta ``bpp_bppuser.pbn_token`` przy każdym
        # zapytaniu o użytkownika. Domyślna wartość w bazie pozwala nowemu
        # kodowi zakładać konta bez tej kolumny (jest NOT NULL). Kolumny
        # usunie migracja kolejnego wydania.
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(model_name="bppuser", name="pbn_token"),
                migrations.RemoveField(model_name="bppuser", name="pbn_token_updated"),
            ],
            database_operations=[
                migrations.RunSQL(
                    "ALTER TABLE bpp_bppuser ALTER COLUMN pbn_token SET DEFAULT ''",
                    "ALTER TABLE bpp_bppuser ALTER COLUMN pbn_token DROP DEFAULT",
                ),
            ],
        ),
        migrations.CreateModel(
            name="PBNTokenUzytkownika",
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
                    "token",
                    bpp.fields.EncryptedTextField(
                        blank=True, default="", max_length=128
                    ),
                ),
                (
                    "updated",
                    models.DateTimeField(
                        blank=True,
                        help_text="Kiedy zapisano token.",
                        null=True,
                        verbose_name="ustawiony",
                    ),
                ),
                (
                    "uczelnia",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tokeny_pbn_uzytkownikow",
                        to="bpp.uczelnia",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tokeny_pbn",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="użytkownik",
                    ),
                ),
            ],
            options={
                "verbose_name": "token PBN użytkownika",
                "verbose_name_plural": "tokeny PBN użytkowników",
            },
        ),
        migrations.AddConstraint(
            model_name="pbntokenuzytkownika",
            constraint=models.UniqueConstraint(
                fields=("user", "uczelnia"), name="bpp_pbntoken_user_uczelnia_uniq"
            ),
        ),
    ]
