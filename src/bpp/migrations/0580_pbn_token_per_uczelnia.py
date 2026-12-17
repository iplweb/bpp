"""Tokeny PBN osobno dla każdej uczelni.

Stary token (``bpp_bppuser.pbn_token``) przenosimy do nowej tabeli tylko
wtedy, gdy wiadomo, do której uczelni należy — czyli gdy w systemie jest
dokładnie jedna (nieusunięta) uczelnia. W instalacji wielouczelnianej nie
zgadujemy: token mógł zostać wydany przez aplikację PBN dowolnej z nich
(drugie logowanie nadpisywało pierwsze). Taki token zostaje w starej
kolumnie; komenda ``pbn_przypisz_stare_tokeny`` może go przypisać po
sprawdzeniu w PBN, a użytkownik może się po prostu zalogować ponownie.

Kopiujemy surowym SQL-em: szyfrogram przechodzi 1:1, także wtedy, gdy
migracja leci bez klucza szyfrowania albo z innym kluczem (ORM odczytałby
taką wartość jako pustą i token by przepadł).

Stare kolumny zostają (pod nazwami pól ``stary_pbn_token*``) — usunie je
osobna migracja w kolejnym wydaniu. Cofnięcie przy kilku uczelniach jest
stratne — patrz :func:`oddaj_tokeny`.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import bpp.fields

PRZENIES_SQL = """
INSERT INTO bpp_pbntokenuzytkownika (user_id, uczelnia_id, token, updated)
SELECT u.id, %s, u.pbn_token, u.pbn_token_updated
  FROM bpp_bppuser u
 WHERE u.pbn_token IS NOT NULL AND u.pbn_token <> ''
ON CONFLICT (user_id, uczelnia_id) DO NOTHING
"""

WYCZYSC_STARE_SQL = """
UPDATE bpp_bppuser SET pbn_token = '', pbn_token_updated = NULL
"""

ODDAJ_SQL = """
UPDATE bpp_bppuser u
   SET pbn_token = t.token, pbn_token_updated = t.updated
  FROM bpp_pbntokenuzytkownika t
 WHERE t.user_id = u.id AND t.uczelnia_id = %s
"""


def _jedyna_uczelnia(cursor):
    cursor.execute("SELECT id FROM bpp_uczelnia WHERE deleted_at IS NULL")
    wiersze = cursor.fetchall()
    return wiersze[0][0] if len(wiersze) == 1 else None


def przenies_tokeny(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        uczelnia_id = _jedyna_uczelnia(cursor)
        if uczelnia_id is None:
            return
        cursor.execute(PRZENIES_SQL, [uczelnia_id])


def oddaj_tokeny(apps, schema_editor):
    """Cofnięcie: przy jednej uczelni stara kolumna dostaje dokładnie stan
    nowej tabeli — także „brak tokenu” (np. po zmianie aplikacji PBN), żeby
    stara wersja nie wskrzesiła tokenu, który BPP już skasowało.

    Przy kilku uczelniach cofnięcie jest STRATNE: jedna kolumna nie pomieści
    tokenów kilku aplikacji PBN, a zgadywać nie będziemy — tokeny zapisane
    po wdrożeniu przepadają razem z tabelą (stara kolumna zostaje, jaka była)
    i użytkownicy logują się do PBN ponownie."""
    with schema_editor.connection.cursor() as cursor:
        uczelnia_id = _jedyna_uczelnia(cursor)
        if uczelnia_id is None:
            return
        cursor.execute(WYCZYSC_STARE_SQL)
        cursor.execute(ODDAJ_SQL, [uczelnia_id])


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0579_uczelnia_indeks_autorow_ukryj_bylych_pracownikow"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RenameField(
                    model_name="bppuser",
                    old_name="pbn_token",
                    new_name="stary_pbn_token",
                ),
                migrations.AlterField(
                    model_name="bppuser",
                    name="stary_pbn_token",
                    field=bpp.fields.EncryptedTextField(
                        blank=True, db_column="pbn_token", default="", max_length=128
                    ),
                ),
                migrations.RenameField(
                    model_name="bppuser",
                    old_name="pbn_token_updated",
                    new_name="stary_pbn_token_updated",
                ),
                migrations.AlterField(
                    model_name="bppuser",
                    name="stary_pbn_token_updated",
                    field=models.DateTimeField(
                        blank=True, db_column="pbn_token_updated", null=True
                    ),
                ),
            ],
            database_operations=[],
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
        migrations.RunPython(przenies_tokeny, oddaj_tokeny),
    ]
