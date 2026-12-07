"""Testy odporności komendy ``rebuild_autor_jednostka`` na wadliwe rekordy."""

from datetime import date, timedelta
from unittest import mock

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from model_bakery import baker

from bpp.management.commands import rebuild_autor_jednostka
from bpp.models import Autor, Autor_Jednostka


def _zrob_jednodniowe(aj):
    """Wprowadza do bazy rekord z początkiem równym końcowi.

    Odtwarza stan sprzed migracji 0469: CHECK ``poczatek_przed_koncem`` jest
    NOT VALID, więc stare wiersze zostały, ale każdy ich UPDATE jest odrzucany.
    """
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute(
            "ALTER TABLE bpp_autor_jednostka DROP CONSTRAINT poczatek_przed_koncem"
        )
        cur.execute(
            "UPDATE bpp_autor_jednostka SET rozpoczal_prace = '1999-01-01', "
            "zakonczyl_prace = '1999-01-01' WHERE id = %s",
            [aj.pk],
        )
        cur.execute(
            "ALTER TABLE bpp_autor_jednostka ADD CONSTRAINT poczatek_przed_koncem "
            "CHECK (rozpoczal_prace < zakonczyl_prace) NOT VALID"
        )


def _autor_z_nieaktualna_jednostka(nazwisko, jednostka):
    """Autor, którego zatrudnienie wygasło z upływem czasu (bez zapisu)."""
    autor = baker.make(Autor, nazwisko=nazwisko)
    Autor_Jednostka.objects.create(
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=date(2010, 1, 1),
        zakonczyl_prace=date.today() - timedelta(days=1),
    )
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=jednostka)
    return autor


@pytest.fixture
def zgloszenie():
    with mock.patch.object(rebuild_autor_jednostka, "capture_message") as m:
        yield m


@pytest.mark.django_db
def test_wadliwy_rekord_nie_blokuje_pozostalych(jednostka, zgloszenie):
    # Komenda idzie wg nazwiska: wadliwy rekord ma wypaść W ŚRODKU przebiegu.
    przed = _autor_z_nieaktualna_jednostka("Aaa", jednostka)
    wadliwy = Autor_Jednostka.objects.create(
        autor=baker.make(Autor, nazwisko="Mmm"), jednostka=jednostka
    )
    po = _autor_z_nieaktualna_jednostka("Zzz", jednostka)
    _zrob_jednodniowe(wadliwy)

    with pytest.raises(CommandError) as e:
        call_command("rebuild_autor_jednostka")

    for autor in (przed, po):
        autor.refresh_from_db()
        assert autor.aktualna_jednostka is None

    assert "1 z 3" in str(e.value)
    assert f"poczatek_przed_koncem: {wadliwy.pk}" in str(e.value)

    # Danych klienta nie poprawiamy.
    wadliwy.refresh_from_db()
    assert wadliwy.rozpoczal_prace == wadliwy.zakonczyl_prace == date(1999, 1, 1)


@pytest.mark.django_db
def test_wiele_wadliwych_rekordow_to_jedno_zgloszenie(jednostka, zgloszenie):
    wadliwe = [
        Autor_Jednostka.objects.create(
            autor=baker.make(Autor, nazwisko=nazwisko), jednostka=jednostka
        )
        for nazwisko in ("Aaa", "Bbb")
    ]
    for aj in wadliwe:
        _zrob_jednodniowe(aj)

    with pytest.raises(CommandError):
        call_command("rebuild_autor_jednostka")

    # Stała treść = jeden wpis w monitoringu; liczba i ID są w `extra`.
    zgloszenie.assert_called_once_with(
        rebuild_autor_jednostka.KOMUNIKAT,
        level="error",
        extra={
            "liczba_wadliwych": 2,
            "liczba_wszystkich": 2,
            "wadliwe": {
                "poczatek_przed_koncem": ", ".join(str(aj.pk) for aj in wadliwe)
            },
        },
    )


@pytest.mark.django_db
def test_bez_wadliwych_rekordow_nie_ma_zgloszenia(jednostka, zgloszenie):
    autor = _autor_z_nieaktualna_jednostka("Aaa", jednostka)

    call_command("rebuild_autor_jednostka")

    autor.refresh_from_db()
    assert autor.aktualna_jednostka is None
    zgloszenie.assert_not_called()


@pytest.mark.django_db
def test_inny_blad_niz_integrity_error_przerywa_komende(jednostka, zgloszenie):
    _autor_z_nieaktualna_jednostka("Aaa", jednostka)

    with (
        mock.patch.object(Autor_Jednostka, "save", side_effect=RuntimeError("inny")),
        pytest.raises(RuntimeError, match="inny"),
    ):
        call_command("rebuild_autor_jednostka")


@pytest.mark.django_db(transaction=True)
def test_blad_odroczony_do_commita_nie_blokuje_pozostalych(
    jednostka, druga_jednostka, zgloszenie
):
    """Dwa podstawowe miejsca pracy: trigger DEFERRED zgłasza je przy COMMIT.

    Przy jednej transakcji na całość (nawet z savepointami) wycofałoby to
    przebudowę wszystkich rekordów — stąd osobna transakcja na rekord.
    """
    autor = baker.make(Autor, nazwisko="Mmm")
    wadliwe = [
        Autor_Jednostka.objects.create(autor=autor, jednostka=j)
        for j in (jednostka, druga_jednostka)
    ]
    zdrowy = _autor_z_nieaktualna_jednostka("Zzz", jednostka)

    trigger = "TRIGGER bpp_autor_jednostka_jedno_podstawowe_trig"
    with connection.cursor() as cur:
        cur.execute(f"ALTER TABLE bpp_autor_jednostka DISABLE {trigger}")
        try:
            Autor_Jednostka.objects.filter(autor=autor).update(
                podstawowe_miejsce_pracy=True
            )
        finally:
            cur.execute(f"ALTER TABLE bpp_autor_jednostka ENABLE {trigger}")

    with pytest.raises(CommandError):
        call_command("rebuild_autor_jednostka")

    zdrowy.refresh_from_db()
    assert zdrowy.aktualna_jednostka is None
    extra = zgloszenie.call_args.kwargs["extra"]
    assert extra["liczba_wadliwych"] == 2
    (ids,) = extra["wadliwe"].values()
    assert set(ids.split(", ")) == {str(aj.pk) for aj in wadliwe}


def _zaplanowane_uniewaznienia():
    """Ile unieważnień publicznego cache'a czeka na COMMIT tej transakcji."""
    from bpp.views.cache_publiczny import _to_bump

    polaczenie = connection
    return sum(1 for wpis in polaczenie.run_on_commit for el in wpis if _to_bump(el))


@pytest.mark.django_db
def test_bez_zmian_nie_uniewaznia_cache(jednostka, zgloszenie):
    """Pusty przebieg nie czyści publicznego cache'a stron.

    Na produkcji każdy z ~89 tys. zapisów robił osobne unieważnienie.
    """
    Autor_Jednostka.objects.create(
        autor=baker.make(Autor, nazwisko="Aaa"), jednostka=jednostka
    )
    # Fixture'y i zapis wyżej zaplanowały już swoje unieważnienia — test ma
    # startować jak świeża transakcja.
    connection.run_on_commit.clear()

    call_command("rebuild_autor_jednostka")

    assert _zaplanowane_uniewaznienia() == 0


@pytest.mark.django_db
def test_wygasle_zatrudnienie_uniewaznia_cache_raz(jednostka, zgloszenie):
    for nazwisko in ("Aaa", "Bbb", "Ccc"):
        _autor_z_nieaktualna_jednostka(nazwisko, jednostka)
    connection.run_on_commit.clear()

    call_command("rebuild_autor_jednostka")

    assert _zaplanowane_uniewaznienia() == 1


@pytest.mark.django_db
def test_przerwany_przebieg_tez_uniewaznia_cache(jednostka, zgloszenie):
    """Zapisy sprzed błędu są zatwierdzone — cache musi je zobaczyć."""
    _autor_z_nieaktualna_jednostka("Aaa", jednostka)
    Autor_Jednostka.objects.create(
        autor=baker.make(Autor, nazwisko="Zzz"), jednostka=jednostka
    )
    connection.run_on_commit.clear()
    oryginalny_save = Autor_Jednostka.save
    zapisy = []

    def drugi_zapis_przerywa(self, *args, **kwargs):
        # Komenda idzie wg nazwiska: pierwszy jest wygasły „Aaa”.
        zapisy.append(self.pk)
        if len(zapisy) > 1:
            raise RuntimeError("przerwane")
        oryginalny_save(self, *args, **kwargs)

    with (
        mock.patch.object(Autor_Jednostka, "save", drugi_zapis_przerywa),
        pytest.raises(RuntimeError, match="przerwane"),
    ):
        call_command("rebuild_autor_jednostka")

    assert _zaplanowane_uniewaznienia() == 1
