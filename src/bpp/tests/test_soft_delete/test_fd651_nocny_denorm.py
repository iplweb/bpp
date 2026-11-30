"""FD#651: nocny ``denorm_rebuild`` nie rusza ``ostatnio_zmieniony``,
a nadpisane daty odtwarzamy z historii zmian."""

from datetime import datetime, timezone
from unittest import mock

import pytest
from denorm.models import DirtyInstance
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import OperationalError, connection
from easyaudit.models import CRUDEvent
from model_bakery import baker

from bpp import naprawa_ostatnio_zmieniony as naprawa
from bpp.models import (
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
    Rekord,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)

MODELE = [
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
]
STARA_DATA = datetime(2020, 1, 2, 3, 4, tzinfo=timezone.utc)
UTWORZONO = datetime(2019, 5, 6, 7, 8, tzinfo=timezone.utc)
EDYCJA = datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc)
# 28.11.2026 22:17 czasu polskiego — stempel nocnego przeliczenia.
STEMPEL = datetime(2026, 11, 28, 21, 17, 5, 123456, tzinfo=timezone.utc)
# 28.11.2026 14:00 czasu polskiego — zwykła edycja w ciągu dnia.
DZIENNA = datetime(2026, 11, 28, 13, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def bez_przerw(monkeypatch):
    monkeypatch.setattr(naprawa.time, "sleep", lambda s: None)


def _rekord(model=Wydawnictwo_Ciagle, stempel=STEMPEL, utworzono=UTWORZONO):
    obj = baker.make(model)
    model.objects.filter(pk=obj.pk).update(
        ostatnio_zmieniony=stempel, utworzono=utworzono
    )
    # easyaudit pamięta w wątku żądanie HTTP z wcześniejszych testów i mógłby
    # zapisać utworzenie rekordu z bieżącą datą.
    CRUDEvent.objects.all().delete()
    return obj


def _wpis(obj, user, kiedy):
    wpis = LogEntry.objects.create(
        user=user,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=str(obj.pk),
        object_repr="x",
        action_flag=CHANGE,
    )
    LogEntry.objects.filter(pk=wpis.pk).update(action_time=kiedy)


def _data(obj):
    return type(obj)._base_manager.get(pk=obj.pk).ostatnio_zmieniony


@pytest.mark.django_db
@pytest.mark.parametrize("model", MODELE)
def test_denorm_rebuild_nie_rusza_ostatnio_zmieniony(denorms, model):
    obj = baker.make(model)
    denorms.flush()
    model.objects.filter(pk=obj.pk).update(ostatnio_zmieniony=STARA_DATA)
    denorms.rebuildall(model_name=model.__name__, flush_=False)
    assert DirtyInstance.objects.filter(object_id=obj.pk, func_name=None).exists()
    denorms.flush()
    assert _data(obj) == STARA_DATA


@pytest.mark.django_db
def test_pelny_zapis_nadal_zmienia_date():
    obj = _rekord(stempel=STARA_DATA)
    Wydawnictwo_Ciagle.objects.get(pk=obj.pk).save()
    assert _data(obj) > STARA_DATA


@pytest.mark.django_db
@pytest.mark.parametrize("model", MODELE)
def test_naprawa_bez_historii_bierze_utworzono(model):
    obj = _rekord(model)
    assert naprawa.napraw_ostatnio_zmieniony() == 1
    assert _data(obj) == UTWORZONO


@pytest.mark.django_db
def test_naprawa_bierze_najpozniejszy_wpis_historii(admin_user, denorms):
    obj = _rekord()
    _wpis(obj, admin_user, STARA_DATA)
    _wpis(obj, admin_user, EDYCJA)
    denorms.flush()
    Wydawnictwo_Ciagle.objects.filter(pk=obj.pk).update(ostatnio_zmieniony=STEMPEL)
    DirtyInstance.objects.all().delete()

    assert naprawa.napraw_ostatnio_zmieniony() == 1

    assert _data(obj) == EDYCJA
    # Widok, z którego korzysta wyszukiwanie i eksport, widzi tę samą datę,
    # a naprawa nie dokłada pracy kolejce denorm.
    assert Rekord.objects.get_for_model(obj).ostatnio_zmieniony == EDYCJA
    assert not DirtyInstance.objects.exists()
    assert naprawa.napraw_ostatnio_zmieniony() == 0


@pytest.mark.django_db
def test_naprawa_uwzglednia_reversion():
    import reversion
    from reversion.models import Revision

    obj = _rekord()
    with reversion.create_revision():
        reversion.add_to_revision(Wydawnictwo_Ciagle.objects.get(pk=obj.pk))
    Revision.objects.update(date_created=EDYCJA)
    naprawa.napraw_ostatnio_zmieniony()
    assert _data(obj) == EDYCJA


@pytest.mark.django_db
def test_wersja_poczatkowa_to_nie_zmiana():
    from reversion.models import Revision

    from bpp.wersjonowanie import zapewnij_wersje_poczatkowa

    obj = _rekord()
    zapewnij_wersje_poczatkowa(obj)
    assert Revision.objects.exists()
    Revision.objects.update(date_created=EDYCJA)
    naprawa.napraw_ostatnio_zmieniony()
    assert _data(obj) == UTWORZONO


@pytest.mark.django_db
def test_naprawa_uwzglednia_easyaudit():
    obj = _rekord()
    zdarzenie = CRUDEvent.objects.create(
        event_type=CRUDEvent.UPDATE,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=str(obj.pk),
        object_repr="x",
        object_json_repr="[]",
    )
    CRUDEvent.objects.filter(pk=zdarzenie.pk).update(datetime=EDYCJA)
    naprawa.napraw_ostatnio_zmieniony()
    assert _data(obj) == EDYCJA


@pytest.mark.django_db
def test_naprawa_nie_cofa_daty_przed_przywrocenie_z_kosza():
    obj = _rekord()
    with connection.cursor() as cur:  # ``update(restored_at=…)`` jest zablokowane
        cur.execute(
            "UPDATE bpp_wydawnictwo_ciagle SET restored_at = %s WHERE id = %s",
            [EDYCJA, obj.pk],
        )
    naprawa.napraw_ostatnio_zmieniony()
    assert _data(obj) == EDYCJA


@pytest.mark.django_db
def test_naprawa_nie_cofa_daty_przed_nagrobek_oai(uczelnia):
    from cerif_export.models import OdpietaPrzynaleznosc

    obj = _rekord()
    OdpietaPrzynaleznosc.objects.create(
        content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.pk,
        uczelnia=uczelnia,
    )
    OdpietaPrzynaleznosc.objects.update(utworzono=EDYCJA)
    naprawa.napraw_ostatnio_zmieniony()
    assert _data(obj) == EDYCJA


@pytest.mark.django_db
def test_naprawa_nie_rusza_dat_spoza_nocnego_okna(admin_user):
    dzienna = _rekord(stempel=DZIENNA)
    dawna = _rekord(stempel=STARA_DATA)
    nocna_edycja = _rekord()
    _wpis(nocna_edycja, admin_user, STEMPEL)
    assert naprawa.napraw_ostatnio_zmieniony() == 0
    assert _data(dzienna) == DZIENNA
    assert _data(dawna) == STARA_DATA
    assert _data(nocna_edycja) == STEMPEL


@pytest.mark.django_db
def test_naprawa_pomija_kosz():
    obj = _rekord()
    Wydawnictwo_Ciagle.objects.get(pk=obj.pk).delete()
    assert _data(obj) != UTWORZONO
    assert naprawa.napraw_ostatnio_zmieniony() == 0


@pytest.mark.django_db
def test_rownolegla_edycja_wygrywa():
    obj = _rekord()
    poprawki = naprawa.wyznacz_poprawki(Wydawnictwo_Ciagle)
    Wydawnictwo_Ciagle.objects.filter(pk=obj.pk).update(ostatnio_zmieniony=DZIENNA)
    assert naprawa._zapisz_paczke(Wydawnictwo_Ciagle, poprawki) == (0, [])
    assert _data(obj) == DZIENNA


@pytest.mark.django_db
def test_zajete_rekordy_sa_ponawiane_a_potem_zgloszone():
    obj = _rekord()
    zajete = naprawa.wyznacz_poprawki(Wydawnictwo_Ciagle)
    with mock.patch.object(naprawa, "_zapisz_paczke", return_value=(0, zajete)) as m:
        assert naprawa.napraw_model(Wydawnictwo_Ciagle) == (0, 1)
        assert m.call_count == naprawa.PROBY
    assert naprawa.napraw_model(Wydawnictwo_Ciagle) == (1, 0)
    assert _data(obj) == UTWORZONO


@pytest.mark.django_db
def test_inny_blad_bazy_nie_jest_polykany():
    _rekord()
    with mock.patch.object(
        naprawa, "_zapisz_paczke", side_effect=OperationalError("awaria")
    ):
        with pytest.raises(OperationalError):
            naprawa.napraw_model(Wydawnictwo_Ciagle)


@pytest.mark.django_db(transaction=True)
def test_rekord_zajety_przez_redaktora_nie_wstrzymuje_naprawy():
    """Prawdziwa blokada z drugiego połączenia: naprawa pomija zajęty rekord
    od razu (``SKIP LOCKED``), wolny poprawia."""
    from django.db import connections

    zajety, wolny = _rekord(), _rekord()
    drugie = connections["default"].copy()
    try:
        drugie.set_autocommit(False)
        with drugie.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM bpp_wydawnictwo_ciagle WHERE id = %s FOR UPDATE",
                [zajety.pk],
            )
        with pytest.raises(RuntimeError, match="'Wydawnictwo_Ciagle': 1"):
            naprawa.napraw_ostatnio_zmieniony()
        assert _data(wolny) == UTWORZONO
        assert _data(zajety) == STEMPEL
        drugie.rollback()
    finally:
        drugie.close()
    assert naprawa.napraw_model(Wydawnictwo_Ciagle) == (1, 0)
    assert _data(zajety) == UTWORZONO


@pytest.mark.django_db(transaction=True)
def test_blokada_doradcza_triggerow_nie_wstrzymuje_naprawy():
    """Transakcja zmieniająca same autorstwa trzyma blokadę doradczą bez
    blokady wiersza publikacji. Naprawa ma ją pominąć, nie czekać."""
    from django.db import connections

    zajety, wolny = _rekord(), _rekord()
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle).pk
    drugie = connections["default"].copy()
    try:
        drugie.set_autocommit(False)
        with drugie.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [ct, zajety.pk])
        paczka = naprawa.wyznacz_poprawki(Wydawnictwo_Ciagle)
        zapisane, zajete = naprawa._zapisz_paczke(Wydawnictwo_Ciagle, paczka)
        assert (zapisane, [z[0] for z in zajete]) == (1, [zajety.pk])
        assert _data(wolny) == UTWORZONO
        drugie.rollback()
    finally:
        drugie.close()
    assert naprawa.napraw_model(Wydawnictwo_Ciagle) == (1, 0)


@pytest.mark.django_db
def test_ponowienie_nie_rusza_dat_po_pierwszej_probie():
    from bpp.models import Wersja_Przeliczenia
    from bpp.przeliczenia import napraw_daty_zmian

    obj = _rekord()
    Wersja_Przeliczenia.objects.create(nazwa="ostatnio_zmieniony", zlecono=DZIENNA)
    assert napraw_daty_zmian() == 0
    assert _data(obj) == STEMPEL
    Wersja_Przeliczenia.objects.update(zlecono=None)
    assert napraw_daty_zmian() == 1
    assert Wersja_Przeliczenia.objects.get().zlecono is not None
