"""Indeksy trygramowe (GIN) dla wyszukiwania ``?q=`` w adminie.

Wyszukiwanie w listach admina (publikacje ciągłe, zwarte, autorzy) szuka
słowa w kilkunastu kolumnach naraz. Jeden indeks na tabelę obejmuje
sklejenie tych kolumn; ``WyszukiwanieTrygramoweMixin`` zawęża nim wiersze,
a dokładne warunki Django sprawdza tylko na wskazanych przez indeks.

Wyrażenie musi być IDENTYCZNE z ``wyrazenie_trygramowe()`` w
``bpp/admin/helpers/wyszukiwanie.py`` — tu jest zamrożona kopia (migracja nie
może zależeć od kodu, który się zmienia). Zmiana listy kolumn = nowa
migracja.

``CREATE INDEX CONCURRENTLY`` nie blokuje zapisu do tabel w trakcie
budowania, ale nie działa w transakcji — stąd ``atomic = False``.
Rozszerzenie ``pg_trgm`` zakłada już migracja 0287 (jest też w baseline).
"""

from django.db import migrations

KOLUMNY = {
    "bpp_wydawnictwo_ciagle": (
        "tytul",
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "issn",
        "e_issn",
        "adnotacje",
        "doi",
        "pbn_uid_id",
        "id",
        "rok",
        "liczba_znakow_wydawniczych",
    ),
    "bpp_wydawnictwo_zwarte": (
        "tytul",
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "isbn",
        "wydawca_opis",
        "redakcja",
        "adnotacje",
        "doi",
        "pbn_uid_id",
        "id",
        "rok",
        "liczba_znakow_wydawniczych",
    ),
    "bpp_zrodlo": ("nazwa", "skrot"),
    "bpp_autor": (
        "imiona",
        "nazwisko",
        "pseudonim",
        "poprzednie_nazwiska",
        "email",
        "www",
        "telefon",
        "orcid",
        "id",
        "pbn_id",
        "system_kadrowy_id",
    ),
}


def _wyrazenie(kolumny):
    return (
        "UPPER("
        + " || '|' || ".join(f"COALESCE(\"{k}\"::text, '')" for k in kolumny)
        + ")"
    )


def _nazwa(tabela):
    return f"{tabela}_admin_szukaj_trgm"


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("bpp", "0553_uczelnia_przyspieszaj_nawigacje"),
    ]

    operations = [
        migrations.RunSQL(
            sql=["CREATE EXTENSION IF NOT EXISTS pg_trgm;"]
            + [
                f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {_nazwa(tabela)} "
                f"ON {tabela} USING GIN ({_wyrazenie(kolumny)} gin_trgm_ops);"
                for tabela, kolumny in KOLUMNY.items()
            ],
            reverse_sql=[
                f"DROP INDEX CONCURRENTLY IF EXISTS {_nazwa(tabela)};"
                for tabela in KOLUMNY
            ],
        ),
    ]
