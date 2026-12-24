"""Wysyłka oświadczeń instytucji przy kilku uczelniach: każda uczelnia
wysyła oświadczenia (dyscypliny) tylko swoich autorów."""

from unittest.mock import MagicMock

import pytest
from model_bakery import baker

from bpp.models import Jednostka, Uczelnia
from pbn_wysylka_oswiadczen.models import PbnWysylkaLog, PbnWysylkaOswiadczenTask
from pbn_wysylka_oswiadczen.tasks import (
    juz_wyslane_pbn_uid,
    process_single_publication,
)


@pytest.fixture
def druga_uczelnia(uczelnia):
    return baker.make(Uczelnia, skrot="U2", nazwa="Druga uczelnia")


@pytest.fixture
def praca_dwoch_uczelni(zwarte_z_dyscyplinami, druga_uczelnia, monkeypatch):
    """Kowalski przechodzi do jednostki drugiej uczelni; Nowak zostaje."""
    monkeypatch.setattr(
        type(zwarte_z_dyscyplinami), "get_pbn_uuid", lambda self: "uuid-pracy"
    )
    jednostka_b = baker.make(
        Jednostka, uczelnia=druga_uczelnia, skupia_pracownikow=True, nazwa="JB"
    )
    kowalski = zwarte_z_dyscyplinami.autorzy_set.get(autor__nazwisko="Kowalski")
    kowalski.jednostka = jednostka_b
    kowalski.save()
    return zwarte_z_dyscyplinami


def _klient(uczelnia):
    klient = MagicMock()
    klient.uczelnia = uczelnia
    klient.post_discipline_statements.return_value = {"status": "ok"}
    return klient


@pytest.fixture
def zadanie(admin_user):
    return PbnWysylkaOswiadczenTask.objects.create(user=admin_user)


@pytest.mark.django_db
def test_autor_innej_uczelni_bez_identyfikatora_nie_blokuje_wysylki(
    praca_dwoch_uczelni, uczelnia, zadanie
):
    kowalski = praca_dwoch_uczelni.autorzy_set.get(autor__nazwisko="Kowalski").autor
    kowalski.pbn_uid = None
    kowalski.orcid = None
    kowalski.save()
    klient = _klient(uczelnia)

    status, log = process_single_publication(
        praca_dwoch_uczelni, klient, zadanie, PbnWysylkaLog
    )

    assert status == "success", log.error_message
    wyslane = klient.post_discipline_statements.call_args.args[0]["data"][0]
    nowak = praca_dwoch_uczelni.autorzy_set.get(autor__nazwisko="Nowak").autor
    assert {s["personObjectId"] for s in wyslane["statements"]} == {nowak.pbn_uid_id}


@pytest.mark.django_db
def test_wlasny_autor_bez_identyfikatora_nadal_blokuje(
    praca_dwoch_uczelni, druga_uczelnia, zadanie
):
    kowalski = praca_dwoch_uczelni.autorzy_set.get(autor__nazwisko="Kowalski").autor
    kowalski.pbn_uid = None
    kowalski.orcid = None
    kowalski.save()
    klient = _klient(druga_uczelnia)

    status, _log = process_single_publication(
        praca_dwoch_uczelni, klient, zadanie, PbnWysylkaLog
    )

    assert status == "error"
    klient.post_discipline_statements.assert_not_called()


@pytest.mark.django_db
def test_przypieci_tylko_autorzy_innej_uczelni_nic_nie_wysyla(
    praca_dwoch_uczelni, uczelnia, zadanie
):
    praca_dwoch_uczelni.autorzy_set.filter(autor__nazwisko="Nowak").update(
        przypieta=False
    )
    klient = _klient(uczelnia)

    status, _log = process_single_publication(
        praca_dwoch_uczelni, klient, zadanie, PbnWysylkaLog
    )

    assert status == "synchronized"
    klient.post_discipline_statements.assert_not_called()


@pytest.mark.django_db
def test_wznowienie_pomija_tylko_prace_wyslane_z_tej_uczelni(
    admin_user, uczelnia, druga_uczelnia, praca_dwoch_uczelni
):
    z_pierwszej = PbnWysylkaOswiadczenTask.objects.create(
        user=admin_user, uczelnia=uczelnia
    )
    baker.make(
        PbnWysylkaLog,
        task=z_pierwszej,
        status="success",
        pbn_uid="uid-wspolnej",
        publication=praca_dwoch_uczelni,
    )

    assert juz_wyslane_pbn_uid(PbnWysylkaLog, uczelnia) == {"uid-wspolnej"}
    assert juz_wyslane_pbn_uid(PbnWysylkaLog, druga_uczelnia) == set()


@pytest.mark.django_db
def test_wznowienie_przy_jednej_uczelni_bez_zmian(admin_user, uczelnia):
    stare = PbnWysylkaOswiadczenTask.objects.create(user=admin_user)
    praca = baker.make("bpp.Wydawnictwo_Ciagle")
    baker.make(
        PbnWysylkaLog,
        task=stare,
        status="success",
        pbn_uid="uid-1",
        publication=praca,
    )

    assert juz_wyslane_pbn_uid(PbnWysylkaLog, uczelnia) == {"uid-1"}
