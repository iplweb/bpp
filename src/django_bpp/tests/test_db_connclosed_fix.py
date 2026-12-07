"""Backend ``django_bpp.db_connclosed_fix``: kursor na zamkniętym połączeniu."""

import pytest
from django.db import connection
from django.db.backends.postgresql.base import Database


@pytest.mark.django_db(transaction=True)
def test_kursor_na_zamknietym_polaczeniu_laczy_ponownie(caplog):
    connection.ensure_connection()
    # Połączenie zamknięte pod spodem (np. restart bazy lub pgbouncera),
    # a Django dalej trzyma do niego referencję.
    connection.connection.close()

    with connection.cursor() as kursor:
        kursor.execute("SELECT 1")
        assert kursor.fetchone()[0] == 1

    assert "przezroczysty reconnect" in caplog.text


@pytest.mark.django_db
def test_inny_blad_sterownika_nie_jest_maskowany(monkeypatch):
    connection.ensure_connection()

    def zepsuty_kursor(*args, **kwargs):
        raise Database.OperationalError("inny problem")

    monkeypatch.setattr(connection.connection, "cursor", zepsuty_kursor)
    with pytest.raises(Database.OperationalError, match="inny problem"):
        connection.create_cursor()
