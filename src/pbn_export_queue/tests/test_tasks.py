from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle
from pbn_export_queue.models import PBN_Export_Queue, RodzajBledu, SendStatus
from pbn_export_queue.tasks import (
    kolejka_ponow_wysylke_prac_po_zalogowaniu,
    kolejka_wyczysc_wpisy_bez_rekordow,
    queue_pbn_export_batch,
    report_technical_errors_to_rollbar,
    task_sprobuj_wyslac_do_pbn,
)


@pytest.mark.django_db
def test_kolejka_wyczysc_wpisy_bez_rekordow():
    # Jeżeli NIE damy content_type i nie wpiszemy klasy, to losowo dostaniemy klase np bpp.cache.Autorzy
    # albo bpp.cache.Rekord, a tam klucz jest złożony i będzie, że nie może castnąć int do int[],
    # albo dostaniemy tabelę cache temporary (cpaq)
    baker.make(
        PBN_Export_Queue,
        object_id=0xBEEF,
        content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
    )
    assert PBN_Export_Queue.objects.count() == 1
    kolejka_wyczysc_wpisy_bez_rekordow()
    assert PBN_Export_Queue.objects.count() == 0


@pytest.mark.django_db
def test_kolejka_wyczysc_wpisy_bez_rekordow_missing_table():
    """Test that the function handles missing database tables gracefully."""
    from bpp.models.cache.punktacja import Cache_Punktacja_Autora_Sum

    # Use ContentType for Cache_Punktacja_Autora_Sum which uses temporary table
    content_type = ContentType.objects.get_for_model(Cache_Punktacja_Autora_Sum)

    # Create a PBN_Export_Queue entry pointing to the temporary table that doesn't exist
    baker.make(PBN_Export_Queue, object_id=0xBEEF, content_type=content_type)
    assert PBN_Export_Queue.objects.count() == 1

    # This should handle the missing table gracefully and delete the orphaned record
    kolejka_wyczysc_wpisy_bez_rekordow()
    assert PBN_Export_Queue.objects.count() == 0


@pytest.mark.django_db
def test_kolejka_ponow_wysylke_prac_po_zalogowaniu(wydawnictwo_ciagle, mocker):
    peq = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        retry_after_user_authorised=True,
        wysylke_zakonczono=None,
    )

    task_sprobuj_wyslac_do_pbn = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn"
    )

    kolejka_ponow_wysylke_prac_po_zalogowaniu(peq.zamowil.pk)

    task_sprobuj_wyslac_do_pbn.delay.assert_called_once()


@pytest.mark.parametrize(
    "send_status",
    [SendStatus.RETRY_MUCH_LATER, SendStatus.RETRY_SOON, SendStatus.RETRY_LATER],
)
def test_task_sprobuj_wyslac_do_pbn_retry_later(mocker, send_status):
    # Mock cache operations
    mock_cache_add = mocker.patch("pbn_export_queue.tasks.cache.add", return_value=True)
    mock_cache_delete = mocker.patch("pbn_export_queue.tasks.cache.delete")

    task_sprobuj_wyslac_do_pbn_apply_async = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.apply_async"
    )

    wait_for_object = mocker.patch("pbn_export_queue.tasks.wait_for_object")

    mock_peq = MagicMock()
    mock_peq.send_to_pbn.return_value = send_status
    mock_peq.wysylke_zakonczono = None

    wait_for_object.return_value = mock_peq

    # Wait_for_object pod spodem używa current_task.retry → wymaga
    # wywołania przez celery (tu eager). .delay() → .apply() → get().
    # Nie używamy .delay() bo niektóre testy mockują
    # task_sprobuj_wyslac_do_pbn.apply_async (żeby zweryfikować
    # re-schedulowanie w gałęzi RETRY_*). .delay() przeszłoby przez
    # tamten mock i body zadania nigdy by się nie uruchomiło.
    # .apply(args=...) idzie bezpośrednio do tracera eager mode.
    task_sprobuj_wyslac_do_pbn.apply(args=(5,)).get()

    # Check that lock was acquired and released
    mock_cache_add.assert_called_once()
    mock_cache_delete.assert_called_once()

    # Upewnij się, ze zadanie jest uruchamiane ponownie, ale ciut później
    task_sprobuj_wyslac_do_pbn_apply_async.assert_called_once()


@pytest.mark.parametrize(
    "send_status",
    [
        SendStatus.FINISHED_ERROR,
        SendStatus.FINISHED_OKAY,
        SendStatus.RETRY_AFTER_USER_AUTHORISED,
    ],
)
@pytest.mark.django_db
def test_task_sprobuj_wyslac_do_pbn_finished(mocker, send_status):
    # Mock cache operations
    mock_cache_add = mocker.patch("pbn_export_queue.tasks.cache.add", return_value=True)
    mock_cache_delete = mocker.patch("pbn_export_queue.tasks.cache.delete")

    mocker.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.apply_async")

    wait_for_object = mocker.patch("pbn_export_queue.tasks.wait_for_object")

    mock_peq = MagicMock()
    mock_peq.send_to_pbn.return_value = send_status
    mock_peq.wysylke_zakonczono = None

    wait_for_object.return_value = mock_peq

    # Nie używamy .delay() bo niektóre testy mockują
    # task_sprobuj_wyslac_do_pbn.apply_async (żeby zweryfikować
    # re-schedulowanie w gałęzi RETRY_*). .delay() przeszłoby przez
    # tamten mock i body zadania nigdy by się nie uruchomiło.
    # .apply(args=...) idzie bezpośrednio do tracera eager mode.
    task_sprobuj_wyslac_do_pbn.apply(args=(5,)).get()

    # Check that lock was acquired and released
    mock_cache_add.assert_called_once()
    mock_cache_delete.assert_called_once()


def test_task_sprobuj_wyslac_do_pbn_raises(mocker):
    # Mock cache operations
    mock_cache_add = mocker.patch("pbn_export_queue.tasks.cache.add", return_value=True)
    mock_cache_delete = mocker.patch("pbn_export_queue.tasks.cache.delete")

    wait_for_object = mocker.patch("pbn_export_queue.tasks.wait_for_object")

    mock_peq = MagicMock()
    mock_peq.send_to_pbn.return_value = 0xBEEF  # Invalid status
    mock_peq.wysylke_zakonczono = None

    wait_for_object.return_value = mock_peq

    with pytest.raises(NotImplementedError):
        task_sprobuj_wyslac_do_pbn.apply(args=(5,)).get()

    # Lock should still be cleaned up even on error
    mock_cache_delete.assert_called_once()


def test_task_sprobuj_wyslac_do_pbn_lock_already_acquired(mocker):
    """Test that task skips processing when lock is already acquired"""
    # Mock cache.add to return False (lock already exists)
    mock_cache_add = mocker.patch(
        "pbn_export_queue.tasks.cache.add", return_value=False
    )
    mock_cache_delete = mocker.patch("pbn_export_queue.tasks.cache.delete")

    wait_for_object = mocker.patch("pbn_export_queue.tasks.wait_for_object")

    result = task_sprobuj_wyslac_do_pbn.apply(args=(5,)).get()

    # Should return immediately without processing
    assert result == "ALREADY_PROCESSING"
    wait_for_object.assert_not_called()
    mock_cache_delete.assert_not_called()


def test_task_sprobuj_wyslac_do_pbn_already_completed(mocker):
    """Test that task skips processing when record is already completed"""
    # Mock cache operations
    mock_cache_add = mocker.patch("pbn_export_queue.tasks.cache.add", return_value=True)
    mock_cache_delete = mocker.patch("pbn_export_queue.tasks.cache.delete")

    wait_for_object = mocker.patch("pbn_export_queue.tasks.wait_for_object")

    mock_peq = MagicMock()
    mock_peq.wysylke_zakonczono = "2024-01-01"  # Already completed

    wait_for_object.return_value = mock_peq

    result = task_sprobuj_wyslac_do_pbn.apply(args=(5,)).get()

    # Should return without calling send_to_pbn
    assert result == "ALREADY_COMPLETED"
    mock_peq.send_to_pbn.assert_not_called()
    mock_cache_delete.assert_called_once()


@pytest.mark.django_db
def test_kolejka_ponow_wysylke_prac_po_zalogowaniu_with_other_users(
    wydawnictwo_ciagle, mocker
):
    """Test that task resends items for users with shared PBN account"""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    # Create two users - one is the PBN account owner
    pbn_user = baker.make(User, username="pbn_account_owner")
    delegated_user = baker.make(User, username="delegated_user")

    # Make delegated_user represent pbn_user in PBN
    delegated_user.przedstawiaj_w_pbn_jako = pbn_user
    delegated_user.save()

    # Create queue item for delegated user
    peq = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=delegated_user,
        retry_after_user_authorised=True,
        wysylke_zakonczono=None,
    )

    task_sprobuj_wyslac_do_pbn = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn"
    )

    # Call the task with pbn_user's ID
    kolejka_ponow_wysylke_prac_po_zalogowaniu(pbn_user.pk)

    # Check that task was called for delegated user's item
    task_sprobuj_wyslac_do_pbn.delay.assert_called()


@pytest.mark.django_db
def test_queue_pbn_export_batch(mocker):
    """Test batch queueing of PBN exports."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    # Create a test user
    user = User.objects.create_user(username="test_user", password="testpass")

    # Create multiple wydawnictwo_ciagle records
    record1 = baker.make(
        Wydawnictwo_Ciagle,
        tytul_oryginalny="Test Record 1",
    )
    record2 = baker.make(
        Wydawnictwo_Ciagle,
        tytul_oryginalny="Test Record 2",
    )
    record3 = baker.make(
        Wydawnictwo_Ciagle,
        tytul_oryginalny="Test Record 3",
    )

    # Mock the task_sprobuj_wyslac_do_pbn.delay to track calls
    mock_task_delay = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"
    )

    # Collect record IDs
    record_ids = [record1.id, record2.id, record3.id]

    # Call the batch export task
    queue_pbn_export_batch(
        app_label="bpp",
        model_name="wydawnictwo_ciagle",
        record_ids=record_ids,
        user_id=user.id,
    )

    # Verify that all records were added to queue
    assert PBN_Export_Queue.objects.count() == 3

    # Verify that all queue entries have correct user
    queue_entries = PBN_Export_Queue.objects.all()
    for entry in queue_entries:
        assert entry.zamowil == user

    # Verify that task_sprobuj_wyslac_do_pbn was called for each record
    assert mock_task_delay.call_count == 3


@pytest.mark.django_db
def test_queue_pbn_export_batch_skips_duplicates(mocker):
    """Test that batch queueing skips records already in queue."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    user = User.objects.create_user(username="test_user", password="testpass")

    # Create a record
    record = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Test Record")

    # Add it to queue once
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=record,
        zamowil=user,
        wysylke_zakonczono=None,
    )

    # Mock the task
    mock_task_delay = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"
    )

    # Try to add same record again
    queue_pbn_export_batch(
        app_label="bpp",
        model_name="wydawnictwo_ciagle",
        record_ids=[record.id],
        user_id=user.id,
    )

    # Should still be only 1 in queue (no duplicate added)
    assert PBN_Export_Queue.objects.count() == 1

    # task should not be called (AlreadyEnqueuedError)
    mock_task_delay.assert_not_called()


@pytest.mark.django_db
def test_queue_pbn_export_batch_invalid_user(mocker):
    """Test batch queueing with non-existent user."""
    # Mock the task
    mock_task_delay = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"
    )

    record = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Test Record")

    # Call with non-existent user ID
    queue_pbn_export_batch(
        app_label="bpp",
        model_name="wydawnictwo_ciagle",
        record_ids=[record.id],
        user_id=99999,  # Non-existent user
    )

    # Nothing should be added to queue
    assert PBN_Export_Queue.objects.count() == 0
    mock_task_delay.assert_not_called()


@pytest.mark.django_db
def test_queue_pbn_export_batch_invalid_records(mocker):
    """Test batch queueing with non-existent records."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    user = User.objects.create_user(username="test_user2", password="testpass")

    # Mock the task
    mock_task_delay = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"
    )

    # Call with non-existent record IDs
    queue_pbn_export_batch(
        app_label="bpp",
        model_name="wydawnictwo_ciagle",
        record_ids=[99999, 88888],  # Non-existent records
        user_id=user.id,
    )

    # Nothing should be added to queue
    assert PBN_Export_Queue.objects.count() == 0
    mock_task_delay.assert_not_called()


@pytest.mark.django_db
def test_check_and_send_next_in_queue_with_locks(mocker):
    """Test that check_and_send_next_in_queue respects locks"""
    from pbn_export_queue.tasks import check_and_send_next_in_queue

    # Create test queue items
    items = []
    for i in range(3):
        items.append(
            baker.make(
                PBN_Export_Queue,
                wysylke_podjeto=None,
                wysylke_zakonczono=None,
                content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
            )
        )

    # Mock cache.get to return True for first item (locked), False for others
    def mock_cache_get(key):
        if f"{items[0].pk}" in key:
            return "locked"
        return None

    mock_cache = mocker.patch(
        "pbn_export_queue.tasks.cache.get", side_effect=mock_cache_get
    )
    mock_task_delay = mocker.patch(
        "pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"
    )

    result = check_and_send_next_in_queue()

    # Should send only 2 items (not the locked one)
    assert result == 2
    assert mock_task_delay.call_count == 2
    # Check that tasks were called for items 2 and 3, not item 1
    called_pks = [call[0][0] for call in mock_task_delay.call_args_list]
    assert items[0].pk not in called_pks
    assert items[1].pk in called_pks
    assert items[2].pk in called_pks


@pytest.mark.django_db
def test_report_technical_errors_to_rollbar_with_errors(mocker, admin_user):
    """Test that technical errors are reported to Rollbar when they exist."""
    # Create some technical errors (finished with errors)
    for _ in range(3):
        baker.make(
            PBN_Export_Queue,
            rodzaj_bledu=RodzajBledu.TECHNICZNY,
            wysylke_zakonczono=timezone.now(),  # Must be finished
            zamowil=admin_user,
            content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
        )

    # Create some MERYTORYCZNY errors (should not be counted)
    baker.make(
        PBN_Export_Queue,
        rodzaj_bledu=RodzajBledu.MERYTORYCZNY,
        wysylke_zakonczono=timezone.now(),
        zamowil=admin_user,
        content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
    )

    # Create an unfinished TECHNICZNY error (should not be counted)
    baker.make(
        PBN_Export_Queue,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        wysylke_zakonczono=None,
        zamowil=admin_user,
        content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
    )

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    result = report_technical_errors_to_rollbar()

    assert result == 3
    mock_zgloszenie.assert_called_once()
    call_args = mock_zgloszenie.call_args
    assert "3 records with TECHNICAL errors (3 queue entries)" in call_args[0][0]
    assert call_args[1]["level"] == "warning"
    assert call_args[1]["extra"]["rekordy_count"] == 3
    assert call_args[1]["extra"]["wpisy_count"] == 3


@pytest.mark.django_db
def test_report_technical_errors_wskazuje_konkretne_wpisy(
    mocker, admin_user, wydawnictwo_ciagle
):
    """Alarm niesie PK, rekord, powód i link do admina — nie sam licznik."""
    wpis = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        wysylke_zakonczono=timezone.now(),
        zamowil=admin_user,
    )
    wpis.dopisz_komunikat(
        "Wystąpił błąd HTTP z PBN, załączam traceback:\n"
        "Traceback (most recent call last):\n  File ..."
    )
    wpis.save()

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    report_technical_errors_to_rollbar()

    wpisy = mock_zgloszenie.call_args[1]["extra"]["wpisy"]
    assert [w["pk"] for w in wpisy] == [wpis.pk]
    assert wpisy[0]["rekord"] == str(wydawnictwo_ciagle)
    assert wpisy[0]["komunikat"].startswith("Wystąpił błąd HTTP z PBN")
    assert str(wpis.pk) in wpisy[0]["admin_url"]


@pytest.mark.django_db
def test_report_technical_errors_mowi_ile_wpisow_pominieto(mocker, admin_user):
    """Przycięcie listy jest widoczne w payloadzie, nie milczące."""
    for object_id in range(12):
        baker.make(
            PBN_Export_Queue,
            rodzaj_bledu=RodzajBledu.TECHNICZNY,
            wysylke_zakonczono=timezone.now(),
            zamowil=admin_user,
            # bez tego baker losuje content_type — trafia np. w tabelę
            # tymczasową cache, której nie ma w bazie
            content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
            object_id=0xBEEF + object_id,
        )

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    report_technical_errors_to_rollbar()

    extra = mock_zgloszenie.call_args[1]["extra"]
    assert extra["rekordy_count"] == 12
    assert len(extra["wpisy"]) == 10
    assert extra["wpisy_pominieto"] == 2


@pytest.mark.django_db
def test_report_technical_errors_to_rollbar_no_errors(mocker, admin_user):
    """Test that nothing is reported when there are no technical errors."""
    # Create only MERYTORYCZNY errors
    baker.make(
        PBN_Export_Queue,
        rodzaj_bledu=RodzajBledu.MERYTORYCZNY,
        wysylke_zakonczono=timezone.now(),
        zamowil=admin_user,
        content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
    )

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    result = report_technical_errors_to_rollbar()

    assert result == 0
    mock_zgloszenie.assert_not_called()


def _wpis_kolejki(admin_user, object_id, kiedy, **kwargs):
    return baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
        object_id=object_id,
        wysylke_zakonczono=kiedy,
        **kwargs,
    )


def _blad_techniczny(admin_user, object_id, kiedy):
    return _wpis_kolejki(
        admin_user,
        object_id,
        kiedy,
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
    )


def _sukces(admin_user, object_id, kiedy):
    return _wpis_kolejki(admin_user, object_id, kiedy, zakonczono_pomyslnie=True)


@pytest.mark.django_db
def test_report_technical_errors_pomija_blad_nieaktualny_po_pozniejszym_sukcesie(
    mocker, admin_user
):
    """Błąd techniczny rekordu, który wysłano później pomyślnie, nie alarmuje."""
    teraz = timezone.now()
    _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=60))
    _sukces(admin_user, 0xBEEF, teraz - timedelta(days=30))

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 0
    mock_zgloszenie.assert_not_called()


@pytest.mark.django_db
def test_report_technical_errors_liczy_blad_bez_pozniejszego_sukcesu(
    mocker, admin_user
):
    teraz = timezone.now()
    wpis = _blad_techniczny(admin_user, 0xBEEF, teraz)

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 1
    wpisy = mock_zgloszenie.call_args[1]["extra"]["wpisy"]
    assert [w["pk"] for w in wpisy] == [wpis.pk]


@pytest.mark.django_db
def test_report_technical_errors_liczy_blad_gdy_sukces_byl_wczesniej(
    mocker, admin_user
):
    """Sukces SPRZED błędu nie unieważnia błędu."""
    teraz = timezone.now()
    _sukces(admin_user, 0xBEEF, teraz - timedelta(days=30))
    wpis = _blad_techniczny(admin_user, 0xBEEF, teraz)

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 1
    wpisy = mock_zgloszenie.call_args[1]["extra"]["wpisy"]
    assert [w["pk"] for w in wpisy] == [wpis.pk]


@pytest.mark.django_db
def test_report_technical_errors_sukces_innego_rekordu_nie_ukrywa_bledu(
    mocker, admin_user
):
    teraz = timezone.now()
    wpis = _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=60))
    # inny object_id
    _sukces(admin_user, 0xCAFE, teraz)
    # ten sam object_id, ale inny typ rekordu
    baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        content_type=ContentType.objects.get_for_model(PBN_Export_Queue),
        object_id=0xBEEF,
        wysylke_zakonczono=teraz,
        zakonczono_pomyslnie=True,
    )

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 1
    wpisy = mock_zgloszenie.call_args[1]["extra"]["wpisy"]
    assert [w["pk"] for w in wpisy] == [wpis.pk]


@pytest.mark.django_db
def test_report_technical_errors_pomija_wykluczone(mocker, admin_user):
    """Wpis wykluczony z eksportu to nie błąd — nawet ze starym rodzajem błędu."""
    _wpis_kolejki(
        admin_user,
        0xBEEF,
        timezone.now(),
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        wykluczone=True,
    )

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 0
    mock_zgloszenie.assert_not_called()


@pytest.mark.django_db
def test_report_technical_errors_liczy_rekordy_nie_wpisy(mocker, admin_user):
    """Ten sam rekord trzy razy w kolejce z błędem to jeden rekord, trzy wpisy."""
    teraz = timezone.now()
    for dni in (3, 2, 1):
        _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=dni))

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 1
    komunikat = mock_zgloszenie.call_args[0][0]
    assert komunikat == (
        "PBN Export Queue: 1 records with TECHNICAL errors (3 queue entries) "
        "require investigation"
    )
    extra = mock_zgloszenie.call_args[1]["extra"]
    assert extra["rekordy_count"] == 1
    assert extra["wpisy_count"] == 3


@pytest.mark.django_db
def test_report_technical_errors_dwa_rekordy(mocker, admin_user):
    teraz = timezone.now()
    for dni in (3, 2, 1):
        _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=dni))
    _blad_techniczny(admin_user, 0xCAFE, teraz)

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    assert report_technical_errors_to_rollbar() == 2
    extra = mock_zgloszenie.call_args[1]["extra"]
    assert extra["rekordy_count"] == 2
    assert extra["wpisy_count"] == 4


@pytest.mark.django_db
def test_report_technical_errors_lista_jeden_wpis_na_rekord(mocker, admin_user):
    """Lista w alarmie: najnowszy błędny wpis rekordu + liczba jego wpisów."""
    teraz = timezone.now()
    _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=3))
    _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=2))
    najnowszy = _blad_techniczny(admin_user, 0xBEEF, teraz - timedelta(days=1))
    inny = _blad_techniczny(admin_user, 0xCAFE, teraz)

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    report_technical_errors_to_rollbar()

    extra = mock_zgloszenie.call_args[1]["extra"]
    assert [(w["pk"], w["wpisy_rekordu"]) for w in extra["wpisy"]] == [
        (inny.pk, 1),
        (najnowszy.pk, 3),
    ]
    assert extra["wpisy_pominieto"] == 0


@pytest.mark.django_db
def test_report_technical_errors_staly_fingerprint(mocker, admin_user, settings):
    """Zmienna liczba w tytule nie może otwierać codziennie nowego zgłoszenia,
    a różne instalacje (jeden projekt w GlitchTip) nie mogą się sklejać."""
    settings.DJANGO_BPP_HOSTNAME = "bpp.example.edu.pl"
    _blad_techniczny(admin_user, 0xBEEF, timezone.now())

    mock_zgloszenie = mocker.patch("pbn_export_queue.tasks.capture_message")

    report_technical_errors_to_rollbar()

    assert mock_zgloszenie.call_args[1]["fingerprint"] == [
        "pbn-export-queue-technical-errors",
        "bpp.example.edu.pl",
    ]


@pytest.fixture
def dwie_uczelnie_kolejki(uczelnia, db):
    from django.contrib.sites.models import Site

    from bpp.models import Uczelnia

    site, _ = Site.objects.get_or_create(
        domain="druga.testserver", defaults={"name": "druga"}
    )
    druga = Uczelnia.objects.create(skrot="DR", nazwa="Druga uczelnia", site=site)
    return uczelnia, druga


@pytest.mark.django_db
def test_kolejka_ponow_po_zalogowaniu_tylko_wpisy_tej_uczelni(
    wydawnictwo_ciagle, wydawnictwo_zwarte, dwie_uczelnie_kolejki, mocker
):
    """Token PBN jest osobny dla każdej uczelni: zalogowanie dla jednej nie
    ponawia wpisów drugiej (z jej punktu widzenia nadal nie ma tokenu)."""
    pierwsza, druga = dwie_uczelnie_kolejki
    user = baker.make("bpp.BppUser")
    wspolne = dict(
        zamowil=user, retry_after_user_authorised=True, wysylke_zakonczono=None
    )
    w_pierwszej = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        uczelnia=pierwsza,
        **wspolne,
    )
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_zwarte,
        uczelnia=druga,
        **wspolne,
    )
    task = mocker.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn")

    kolejka_ponow_wysylke_prac_po_zalogowaniu(user.pk, pierwsza.pk)

    task.delay.assert_called_once_with(w_pierwszej.pk)


@pytest.mark.django_db
def test_kolejka_ponow_po_zalogowaniu_stara_wiadomosc_przy_kilku_uczelniach(
    wydawnictwo_ciagle, dwie_uczelnie_kolejki, mocker
):
    """Wiadomość ze starą sygnaturą (bez uczelni) w trakcie wdrożenia: przy
    kilku uczelniach nie wiadomo, której dotyczy token — nic nie ponawiamy."""
    pierwsza, _ = dwie_uczelnie_kolejki
    user = baker.make("bpp.BppUser")
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=user,
        uczelnia=pierwsza,
        retry_after_user_authorised=True,
        wysylke_zakonczono=None,
    )
    task = mocker.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn")

    kolejka_ponow_wysylke_prac_po_zalogowaniu(user.pk)

    task.delay.assert_not_called()


@pytest.mark.django_db
def test_kolejka_ponow_po_zalogowaniu_jedna_uczelnia_bierze_wpisy_legacy(
    wydawnictwo_ciagle, uczelnia, mocker
):
    user = baker.make("bpp.BppUser")
    legacy = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=user,
        uczelnia=None,
        retry_after_user_authorised=True,
        wysylke_zakonczono=None,
    )
    task = mocker.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn")

    kolejka_ponow_wysylke_prac_po_zalogowaniu(user.pk, uczelnia.pk)

    task.delay.assert_called_once_with(legacy.pk)


@pytest.mark.django_db
def test_brak_tokenu_dla_uczelni_wpisu_czeka_na_logowanie(
    uczelnia, admin_user, wydawnictwo_ciagle
):
    """Konto ma token PBN innej uczelni, a nie tej z wpisu: wpis nie kończy
    się błędem, tylko czeka na zalogowanie do PBN na stronie tej uczelni
    (i rusza sam po nim — ``kolejka_ponow_wysylke_prac_po_zalogowaniu``)."""
    from django.contrib.sites.models import Site

    from bpp.models import Uczelnia

    druga = Uczelnia.objects.create(
        skrot="DR",
        nazwa="Druga",
        site=Site.objects.create(domain="druga.testserver", name="druga"),
    )
    admin_user.zapisz_pbn_token(druga, "token-" + "drugiej")
    wpis = baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        uczelnia=uczelnia,
        rekord_do_wysylki=wydawnictwo_ciagle,
    )

    cli = "bpp.admin.helpers.pbn_api.cli"
    with (
        patch(f"{cli}.sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego"),
        patch(
            f"{cli}.sprawdz_wysylke_do_pbn_w_parametrach_uczelni",
            return_value=uczelnia,
        ),
        patch.object(Uczelnia, "pbn_client") as pbn_client,
    ):
        status = wpis._wyslij_zajety()

    assert status == SendStatus.RETRY_AFTER_USER_AUTHORISED
    pbn_client.assert_not_called()
    wpis.refresh_from_db()
    assert wpis.retry_after_user_authorised is True
    assert wpis.zakonczono_pomyslnie is None
