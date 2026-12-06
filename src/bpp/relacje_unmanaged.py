"""Czy każdy model ``managed = False`` ma w bazie swoją tabelę albo widok.

Widoki i tabele „mat” tworzy SQL w migracjach, nie Django. Gdy migracja
skasuje relację (np. ``DROP TABLE ... CASCADE`` zabiera zależne widoki
innych aplikacji) i nic jej nie odtworzy, model dalej istnieje, a każda
strona, która go czyta, kończy się błędem 500 — tak zniknął raport
rozbieżności dyscyplin (GlitchTip BPP-3N).

Testy tego nie widzą: startują z ``baseline.sql``, gdzie kolejność
migracji jest inna niż na serwerze aktualizowanym latami. Sprawdzenie
musi więc działać na prawdziwej bazie:

- system check ``bpp.W401`` (``check --database default``, ``migrate``),
- zgłoszenie do GlitchTipa/Rollbara na końcu każdego ``migrate``
  (sygnał ``post_migrate``) — przy wdrożeniu dowiadujemy się od razu,
  a nie dopiero, gdy ktoś otworzy zepsutą stronę.
"""

from django.apps import apps
from django.db import connections

# Modele unmanaged, których tabele powstają w locie (tabele tymczasowe
# tworzone przez widok/raport na czas sesji) — w bazie ich normalnie nie ma.
TABELE_TWORZONE_W_LOCIE = frozenset(
    {
        "bpp_temporary_cpaq",
        "bpp_temporary_cpaq_2",
        "bpp_temporary_cpasg",
        "bpp_temporary_cpasg_2",
        "raport_slotow_raportzerowyentry",
    }
)


def brakujace_relacje(using="default"):
    """Lista ``(etykieta modelu, nazwa relacji)`` modeli unmanaged bez
    tabeli/widoku w bazie. Pusta lista dla niezmigrowanej bazy (przed
    pierwszym ``migrate`` brakuje wszystkiego i nie ma o czym mówić)."""
    connection = connections[using]
    with connection.cursor() as cursor:
        istniejace = set(
            connection.introspection.table_names(cursor, include_views=True)
        )
    if "django_migrations" not in istniejace:
        return []

    wynik = []
    for model in apps.get_models():
        meta = model._meta
        if meta.managed or meta.proxy:
            continue
        if meta.db_table in TABELE_TWORZONE_W_LOCIE:
            continue
        if meta.db_table not in istniejace:
            wynik.append((meta.label, meta.db_table))
    return sorted(wynik)


def opis_brakow(braki):
    return ", ".join(f"{tabela} ({etykieta})" for etykieta, tabela in braki)


def _ostatnia_aplikacja_z_modelami():
    # ``emit_post_migrate_signal`` wysyła sygnał po kolei do aplikacji
    # z modułem modeli — ostatnia z nich oznacza koniec ``post_migrate``,
    # czyli moment, gdy inne handlery (np. odtwarzające widoki) już działały.
    return [a for a in apps.get_app_configs() if a.models_module is not None][-1]


def zglos_braki_po_migracji(sender, using="default", **kwargs):
    """Handler ``post_migrate``: zgłoś brakujące relacje (poziom error).

    Podpięty bez ``sender``, działa raz — przy ostatniej aplikacji."""
    if sender is not _ostatnia_aplikacja_z_modelami():
        return

    braki = brakujace_relacje(using=using)
    if not braki:
        return

    from bpp.zglaszanie_bledow import capture_message

    capture_message(
        "Po migracji w bazie brakuje tabel/widoków modeli unmanaged: "
        + opis_brakow(braki),
        level="error",
        extra={"braki": braki, "baza": using},
    )
