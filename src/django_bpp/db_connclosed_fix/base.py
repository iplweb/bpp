import logging

import django.db
from django.db.backends.postgresql.base import Database
from django.db.backends.postgresql.base import (
    DatabaseWrapper as BuiltinPostgresDatabaseWrapper,
)

logger = logging.getLogger(__name__)

# Kursor na zamkniętym połączeniu: psycopg2 rzuca InterfaceError, psycopg (3)
# OperationalError („the connection is closed”). ``Database`` to sterownik,
# który wybrał backend Django.
BLEDY_ZAMKNIETEGO_POLACZENIA = (Database.InterfaceError, Database.OperationalError)


def _polaczenie_zamkniete(polaczenie):
    # psycopg2: ``closed`` to liczba (0 = otwarte), psycopg (3): bool.
    return polaczenie is None or bool(polaczenie.closed)


class DatabaseWrapper(BuiltinPostgresDatabaseWrapper):
    def create_cursor(self, name=None):
        try:
            return super().create_cursor(name=name)
        except BLEDY_ZAMKNIETEGO_POLACZENIA:
            if not _polaczenie_zamkniete(self.connection):
                # Inny błąd niż zamknięte połączenie — nie maskujemy go.
                raise
            # Reconnect tworzy NOWĄ sesję PostgreSQL — cały stan sesyjny
            # (tabele tymczasowe, advisory locks, SET) przepada. Logujemy
            # z traceback-iem, bo cicha podmiana sesji maskuje błędy typu
            # "relacja ... nie istnieje" na tabelach tymczasowych.
            logger.warning(
                "Polaczenie DB (alias=%s) bylo zamkniete przy tworzeniu "
                "kursora; przezroczysty reconnect — stan sesji PostgreSQL "
                "(temp tables, advisory locks) zostal utracony.",
                self.alias,
                exc_info=True,
            )
            django.db.close_old_connections()
            django.db.connection.connect()
            return super().create_cursor(name=name)
