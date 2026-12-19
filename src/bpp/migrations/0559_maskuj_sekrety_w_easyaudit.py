"""Maskuje sekrety integracji uczelni w istniejących wpisach easy-audit.

Do tej pory zmiana pola ``EncryptedTextField`` modelu ``Uczelnia`` (token
aplikacji PBN, sekret ORCID, hasła Clarivate i DSpace) zapisywała w
``easyaudit_crudevent.changed_fields`` starą i nową wartość jawnym tekstem,
a ``object_json_repr`` zawierał szyfrogram (przed szyfrowaniem pól albo bez
klucza — wartość jawną). Nowe wpisy maskuje backend
``bpp.easyaudit_shim.BackendMaskujacySekrety``; ta migracja poprawia wpisy
zapisane wcześniej.

Wydajność: tabela zdarzeń bywa duża, ale przetwarzamy wyłącznie wiersze
typu treści ``bpp.uczelnia`` (indeks na ``content_type_id``), partiami po
kluczu głównym, każdą partię w osobnej transakcji (migracja nieatomowa —
przerwana w połowie da się bezpiecznie uruchomić ponownie, maskowanie jest
idempotentne). Zapisujemy tylko wiersze, które faktycznie się zmieniły.

Działa na surowym SQL, bez zależności od migracji easyaudit: gdy tabeli
nie ma (easyaudit niezainstalowany albo świeża baza, w której jego
migracje jeszcze nie przeszły), nie ma też czego maskować.
"""

from django.db import migrations, transaction

#: Pola ``EncryptedTextField`` modelu ``Uczelnia`` w chwili tej migracji.
#: Lista zamrożona celowo — migracja nie może zależeć od bieżącego modelu.
POLA = (
    "clarivate_password",
    "dspace_api_password",
    "orcid_client_secret",
    "pbn_app_token",
)

TABELA = "easyaudit_crudevent"

ROZMIAR_PARTII = 500


def maskuj(apps, schema_editor):
    from bpp.easyaudit_shim import zamaskuj_changed_fields, zamaskuj_object_json

    connection = schema_editor.connection
    if TABELA not in connection.introspection.table_names():
        return

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM django_content_type WHERE app_label = %s AND model = %s",
            ["bpp", "uczelnia"],
        )
        wiersz = cursor.fetchone()
    if wiersz is None:
        return
    content_type_id = wiersz[0]

    ostatnie_id = 0
    zamaskowane = 0
    while True:
        with transaction.atomic(using=connection.alias):
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT id, object_json_repr, changed_fields FROM {TABELA} "
                    "WHERE content_type_id = %s AND id > %s "
                    "ORDER BY id LIMIT %s",
                    [content_type_id, ostatnie_id, ROZMIAR_PARTII],
                )
                partia = cursor.fetchall()
                if not partia:
                    break
                for pk, object_json, changed_fields in partia:
                    nowy_json = zamaskuj_object_json(object_json, POLA)
                    nowe_pola = zamaskuj_changed_fields(changed_fields, POLA)
                    if nowy_json != object_json or nowe_pola != changed_fields:
                        cursor.execute(
                            f"UPDATE {TABELA} SET object_json_repr = %s, "
                            "changed_fields = %s WHERE id = %s",
                            [nowy_json, nowe_pola, pk],
                        )
                        zamaskowane += 1
                ostatnie_id = partia[-1][0]

    if zamaskowane:
        print(f"\n  Zamaskowano sekrety w {zamaskowane} wpisach dziennika zmian.")


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("bpp", "0558_puste_hasla_nieuzywalne"),
    ]

    operations = [
        migrations.RunPython(maskuj, migrations.RunPython.noop),
    ]
