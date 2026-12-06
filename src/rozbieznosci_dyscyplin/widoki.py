"""Odtwarzanie widoków raportu rozbieżności dyscyplin po każdym ``migrate``.

Widoki ``rozbieznosci_dyscyplin_{brakprzypisania,rozbiezneprzypisania,
rozbieznosci}view`` czytają z ``bpp_rekord_mat``/``bpp_autorzy_mat``.
Migracje ``bpp`` przebudowują te tabele przez ``DROP TABLE ... CASCADE``,
co po cichu kasuje widoki z tej aplikacji. Dotąd każdą taką przebudowę
łatała osobna migracja „recreate” — a 0018–0020 wczytały zły plik SQL,
przez co na bazach aktualizowanych od grudnia 2025 widoki zniknęły
(GlitchTip BPP-3N, błąd 500 na raporcie). Na świeżej bazie (baseline,
testy) Django wykonuje migracje w innej kolejności i widoki są, więc testy
tego nie widziały.

Dlatego definicje żyją w ``sql/widoki_rozbieznosci.sql`` i są odtwarzane
sygnałem ``post_migrate`` — tak jak denorm odtwarza swoje triggery.
Między migracją ``bpp``, która je skasuje, a końcem ``migrate`` widoków
nie ma, więc żadna migracja nie może z nich korzystać.
"""

from pathlib import Path

from django.db import connections, transaction
from django.db.migrations.recorder import MigrationRecorder

PLIK_SQL = Path(__file__).parent / "sql" / "widoki_rozbieznosci.sql"

# Od tej migracji widoki mają obecny kształt. Przed nią (np. ``migrate``
# budujący bazę od zera, który zatrzymał się wcześniej) tabele ``bpp`` mogą
# nie mieć kolumn, których widoki potrzebują — wtedy nic nie robimy.
WYMAGANA_MIGRACJA = ("rozbieznosci_dyscyplin", "0011_null_is_wrong")


def odtworz_widoki(using="default"):
    """Skasuj i utwórz od nowa widoki rozbieżności (w jednej transakcji)."""
    with transaction.atomic(using=using):
        with connections[using].cursor() as cur:
            cur.execute(PLIK_SQL.read_text(encoding="utf-8"))


def odtworz_widoki_po_migracji(sender, using="default", **kwargs):
    """Handler ``post_migrate`` (podpięty z ``sender`` = ta aplikacja)."""
    zastosowane = MigrationRecorder(connections[using]).applied_migrations()
    if WYMAGANA_MIGRACJA not in zastosowane:
        return
    odtworz_widoki(using=using)
