from django.db import migrations


class Migration(migrations.Migration):
    # CREATE INDEX CONCURRENTLY nie może działać w bloku transakcji —
    # stąd atomic = False. CONCURRENTLY: dziennik admina na produkcji ma
    # setki tysięcy wierszy (UML: 618 tys.), a zwykły CREATE INDEX
    # blokowałby zapisy do niego, czyli każdy zapis w adminie.
    atomic = False

    dependencies = [
        ("bpp", "0553_uczelnia_przyspieszaj_nawigacje"),
    ]

    operations = [
        migrations.RunSQL(
            # Filtry „Utworzone przez” / „Ostatnio zmienione przez” na
            # listach publikacji w adminie (``LogEntryFilterBase``) budują
            # listę użytkowników z ``django_admin_log`` po (content_type,
            # action_flag). Bez tego indeksu planista szedł po wpisach
            # każdego użytkownika i odrzucał resztę — na bazie UML ~20 ms
            # na filtr, dwa filtry na każdej stronie listy. Z indeksem
            # 0,2 ms (index-only scan).
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
            "bpp_admin_log_ct_flaga_user_idx "
            "ON django_admin_log (content_type_id, action_flag, user_id)",
            "DROP INDEX CONCURRENTLY IF EXISTS bpp_admin_log_ct_flaga_user_idx",
        ),
    ]
