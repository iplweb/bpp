from django.db import migrations


class Migration(migrations.Migration):
    # CREATE INDEX CONCURRENTLY nie może działać w bloku transakcji.
    atomic = False

    dependencies = [
        ("bpp", "0533_uczelnia_wydruk_wyszukiwania"),
    ]

    operations = [
        migrations.RunSQL(
            # Indeks wydawców A–Z i strona wydawcy filtrują Rekord po
            # ``wydawca_id``; bez indeksu to Seq Scan po całej, szerokiej
            # tabeli — w indeksie A–Z osobno dla każdego wydawcy.
            # IF NOT EXISTS: na bazach produkcyjnych indeks o tej nazwie
            # założono ręcznie przed wydaniem tej migracji (2026-11-29).
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
            "bpp_rekord_mat_wydawca_id_idx ON bpp_rekord_mat (wydawca_id)",
            "DROP INDEX CONCURRENTLY IF EXISTS bpp_rekord_mat_wydawca_id_idx",
        ),
    ]
