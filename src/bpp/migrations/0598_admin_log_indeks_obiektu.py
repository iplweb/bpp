from django.db import migrations


class Migration(migrations.Migration):
    # CONCURRENTLY nie działa w transakcji, a zwykły CREATE INDEX
    # blokowałby każdy zapis w adminie (por. 0554).
    atomic = False

    dependencies = [
        ("bpp", "0597_wymog_2fa"),
    ]

    operations = [
        migrations.RunSQL(
            # Podział „Kto utworzył rekord” w tabeli krzyżowej
            # (``bpp.pivot.rekord_redakcja``) szuka w ``django_admin_log``
            # wpisu o utworzeniu osobno dla każdej pracy. Bez indeksu po
            # ``object_id`` czytałby za każdym razem cały dziennik.
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
            "bpp_admin_log_ct_obiekt_flaga_idx "
            "ON django_admin_log (content_type_id, object_id, action_flag)",
            "DROP INDEX CONCURRENTLY IF EXISTS bpp_admin_log_ct_obiekt_flaga_idx",
        ),
    ]
