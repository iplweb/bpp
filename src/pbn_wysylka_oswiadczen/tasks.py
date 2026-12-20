import json
import logging
import time
import traceback

from celery import shared_task
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from queryset_sequence import QuerySetSequence

from bpp.models import Uczelnia
from bpp.util import zaloguj_polkniety_wyjatek
from pbn_api.adapters.wydawnictwo import WydawnictwoPBNAdapter
from pbn_api.adapters.wydawnictwo_autor import (
    autorstwa_uczelni,
    ostrzezenie_o_pominietych_oswiadczeniach,
    powiazania_bez_identyfikatora_osoby,
    uczelnia_oswiadczen,
)
from pbn_api.exceptions import (
    AutorBezIdentyfikatoraPBN,
    CannotDeleteStatementsException,
    DaneLokalneWymagajaAktualizacjiException,
    HttpException,
    PraceSerwisoweException,
)
from pbn_wysylka_oswiadczen.queries import get_publications_queryset

logger = logging.getLogger(__name__)


def get_pbn_client(user, uczelnia_id):
    """
    Zbuduj klienta PBN dla użytkownika i KONKRETNEJ uczelni.

    Klient powstaje przez kanoniczną metodę ``Uczelnia.pbn_client()`` (bez
    ręcznego sklejania transportu). Uczelnia rozwiązywana ściśle po id —
    multi-hosted nie robi get_default() po stronie zadania w tle.

    Args:
        user: Django user z tokenem PBN.
        uczelnia_id: ID konkretnej uczelni (wymagane).

    Returns:
        PBNClient: skonfigurowany klient PBN API.

    Raises:
        ValueError: brak/nieważny token lub brak uczelnia_id.
    """
    pbn_user = user.get_pbn_user()
    uczelnia = Uczelnia.objects.get_for_pbn_background(uczelnia_id)

    # Token konta dla aplikacji PBN tej uczelni (każda ma własną).
    if not pbn_user.pbn_token_dla(uczelnia):
        raise ValueError("Uzytkownik nie ma tokenu PBN. Zaloguj sie do PBN.")

    if not pbn_user.pbn_token_possibly_valid(uczelnia):
        raise ValueError("Token PBN wygasl. Zaloguj sie ponownie do PBN.")

    return uczelnia.pbn_client(pbn_user.pbn_token_dla(uczelnia))


def _delete_existing_statements(publication, pbn_client, log_entry):
    """
    Delete existing statements for a publication from PBN.

    Args:
        publication: Publication instance
        pbn_client: PBN API client
        log_entry: Log entry to update on error

    Returns:
        None (updates log_entry on error)
    """
    try:
        pbn_client.delete_all_publication_statements(publication.pbn_uid_id)
        time.sleep(0.3)  # Small delay after delete
    except CannotDeleteStatementsException:
        # OK - statements didn't exist
        pass
    except PraceSerwisoweException:
        raise  # Propagate to main handler
    except HttpException as e:
        # Log the delete error but continue
        log_entry.error_message = f"Blad usuwania oswiadczen: {str(e)}"
        # Don't fail here, try to send anyway


def _handle_http_400_error(e, log_entry):
    """Handle HTTP 400 Bad Request error."""
    try:
        error_json = json.loads(e.content)
        log_entry.json_response = error_json
    except json.JSONDecodeError:
        log_entry.json_response = {"raw_error": str(e.content)[:1000]}

    log_entry.error_message = f"HTTP 400: {str(e)}"
    log_entry.save()
    return "error", log_entry


def _send_statements_with_retry(pbn_client, json_data, log_entry):
    """
    Send statements to PBN with retry logic.

    Args:
        pbn_client: PBN API client
        json_data: JSON data to send
        log_entry: Log entry to update

    Returns:
        tuple: (status, log_entry)
    """
    max_retries = 5
    retry_count = 0
    last_error = None

    while retry_count < max_retries:
        try:
            response = pbn_client.post_discipline_statements({"data": [json_data]})
            log_entry.json_response = response if response else {}
            log_entry.status = "success"
            log_entry.retry_count = retry_count
            log_entry.save()
            return "success", log_entry

        except HttpException as e:
            last_error = e
            retry_count += 1
            log_entry.retry_count = retry_count

            if e.status_code == 500:
                # Server error - retry with backoff
                time.sleep(2**retry_count)  # Exponential backoff: 2, 4, 8, 16, 32
                continue
            elif e.status_code == 423:
                # Resource locked - retry with delay
                time.sleep(2)
                continue
            elif e.status_code == 400:
                return _handle_http_400_error(e, log_entry)
            else:
                # Other HTTP error
                log_entry.error_message = f"HTTP {e.status_code}: {str(e)}"
                log_entry.save()
                return "error", log_entry

        except PraceSerwisoweException:
            log_entry.error_message = "Prace serwisowe w PBN - spróbuj ponownie później"
            log_entry.status = "maintenance"
            log_entry.save()
            raise  # Propagate to main handler

        except Exception as e:
            zaloguj_polkniety_wyjatek(
                "Błąd podczas wysyłki oświadczeń do PBN "
                f"(próba {retry_count + 1}/{max_retries}, "
                f"PbnWysylkaLog pk={log_entry.pk})",
                logger=logger,
                do_monitoringu=True,
            )
            last_error = e
            retry_count += 1
            log_entry.retry_count = retry_count

            if retry_count < max_retries:
                time.sleep(2**retry_count)
                continue
            else:
                break

    # All retries exhausted
    log_entry.error_message = (
        f"Wszystkie proby nieudane ({max_retries}x): {str(last_error)}"
    )
    log_entry.save()
    return "error", log_entry


def process_single_publication(publication, pbn_client, task, log_model):
    """
    Process a single publication for sending statements to PBN.

    Args:
        publication: Publication instance to process
        pbn_client: PBN API client
        task: PbnWysylkaOswiadczenTask instance
        log_model: PbnWysylkaLog model class

    Returns:
        tuple: (status, log_entry)
    """
    content_type = ContentType.objects.get_for_model(publication)
    pbn_uid = str(publication.pbn_uid_id) if publication.pbn_uid_id else ""

    # Create log entry
    log_entry = log_model(
        task=task,
        content_type=content_type,
        object_id=publication.pk,
        pbn_uid=pbn_uid,
        status="error",  # Default to error, will update on success
    )

    # FD#509: gdy czyjegoś oświadczenia nie da się wysłać (autor bez
    # odpowiednika w PBN i bez ORCID), nie ruszamy tej pracy wcale — PRZED
    # kasowaniem, żeby nie zostawić w PBN niepełnego zestawu oświadczeń.
    uczelnia = getattr(pbn_client, "uczelnia", None)
    # Przy kilku uczelniach liczą się tylko autorzy uczelni wysyłającej —
    # oświadczeń pozostałych i tak nie wysyłamy na jej profil.
    autorstwa = autorstwa_uczelni(publication.autorzy_set, uczelnia)
    bez_identyfikatora = list(powiazania_bez_identyfikatora_osoby(autorstwa))
    wolno_bez_identyfikatora = (
        getattr(uczelnia, "pbn_wysylaj_bez_identyfikatora_autora", False) is True
    )
    if bez_identyfikatora and not wolno_bez_identyfikatora:
        log_entry.error_message = (
            f"Nie wysłano: {AutorBezIdentyfikatoraPBN(bez_identyfikatora)}"
        )
        log_entry.save()
        return "error", log_entry

    # Uczelnia pozwala wysyłać mimo braku identyfikatora: oświadczenia idą
    # niepełne, a ostrzeżenie „M z N” zostaje w logu tej pracy także po
    # udanej wysyłce.
    ostrzezenie = ""
    if bez_identyfikatora:
        ostrzezenie = "UWAGA: " + ostrzezenie_o_pominietych_oswiadczeniach(
            publication, bez_identyfikatora, uczelnia=uczelnia
        )

    # Step 1: Always delete existing statements
    _delete_existing_statements(publication, pbn_client, log_entry)

    # Step 2: Check if any autor has przypieta=True
    has_przypiete = autorstwa.filter(
        przypieta=True, dyscyplina_naukowa__isnull=False
    ).exists()

    if not has_przypiete:
        # Statements were deleted, mark as synchronized (not skipped)
        log_entry.status = "synchronized"
        log_entry.error_message = (
            "Brak autorow z przypieta dyscyplina - oswiadczenia skasowane"
        )
        log_entry.save()
        return "synchronized", log_entry

    # Step 3: Get statements data
    try:
        json_data = WydawnictwoPBNAdapter(
            publication, uczelnia=pbn_client.uczelnia
        ).pbn_get_api_statements()
    except DaneLokalneWymagajaAktualizacjiException as e:
        log_entry.error_message = f"Dane lokalne wymagaja aktualizacji: {str(e)}"
        log_entry.save()
        return "error", log_entry

    if not json_data or not json_data.get("statements"):
        # No data to send
        log_entry.status = "skipped"
        log_entry.error_message = "Brak danych do wyslania"
        log_entry.save()
        return "skipped", log_entry

    log_entry.json_sent = json_data

    # Step 4: Send statements with retry
    status, log_entry = _send_statements_with_retry(pbn_client, json_data, log_entry)
    if ostrzezenie and status == "success":
        log_entry.error_message = ostrzezenie
        log_entry.save()
    return status, log_entry


def _update_task_counter(task, status):
    """Update task counter based on publication processing status."""
    if status == "success":
        task.success_count += 1
    elif status == "error":
        task.error_count += 1
    elif status == "synchronized":
        task.synchronized_count += 1
    else:  # skipped (only resume mode)
        task.skipped_count += 1


def juz_wyslane_pbn_uid(log_model, uczelnia):
    """PBN UID prac, które wznowienie pomija (udana wysyłka wcześniej).

    Przy kilku uczelniach — tylko prace wysłane z ``uczelnia``: praca wysłana
    z innej uczelni miała oświadczenia tamtych autorów, więc z tej trzeba ją
    wysłać osobno."""
    udane = log_model.objects.filter(status="success")
    uczelnia = uczelnia_oswiadczen(uczelnia)
    if uczelnia is not None:
        udane = udane.filter(task__uczelnia=uczelnia)
    return set(udane.values_list("pbn_uid", flat=True))


def _process_publications_loop(
    task, publications, pbn_client, already_processed, log_model
):
    """
    Process all publications in the list.

    Args:
        task: PbnWysylkaOswiadczenTask instance
        publications: List of publications to process
        pbn_client: PBN API client
        already_processed: Set of already processed PBN UIDs (for resume mode)
        log_model: PbnWysylkaLog model class
    """
    for idx, publication in enumerate(publications, 1):
        pbn_uid = str(publication.pbn_uid_id) if publication.pbn_uid_id else ""

        # Update progress
        title_short = (publication.tytul_oryginalny or "")[:50]
        task.current_publication = f"{publication.pk}: {title_short}"
        task.processed_publications = idx

        # Check if already processed in resume mode
        if task.resume_mode and pbn_uid in already_processed:
            task.skipped_count += 1
            task.save()
            continue

        # Process publication
        status, _log_entry = process_single_publication(
            publication, pbn_client, task, log_model
        )

        # Update counters
        _update_task_counter(task, status)

        # Save progress periodically (every 10 publications)
        if idx % 10 == 0:
            task.save()


@shared_task(bind=True)
def wysylka_oswiadczen_task(self, task_id: int, uczelnia_id: int = None):
    """
    Main Celery task for sending statements to PBN.

    Process:
    1. Get task record, mark as running
    2. Build publication list based on task parameters
    3. If resume_mode, skip publications already successfully processed
    4. For each publication: delete statements, send if przypiete, log result
    5. Mark task as completed
    """
    from pbn_wysylka_oswiadczen.models import PbnWysylkaLog, PbnWysylkaOswiadczenTask

    try:
        task = PbnWysylkaOswiadczenTask.objects.get(pk=task_id)
    except PbnWysylkaOswiadczenTask.DoesNotExist:
        return {"error": f"Task {task_id} not found"}

    # Mark as running
    task.status = "running"
    task.started_at = timezone.now()
    task.celery_task_id = self.request.id
    task.save()

    try:
        # Get PBN client — konkretna uczelnia z entrypointu (bez get_default)
        pbn_client = get_pbn_client(task.user, uczelnia_id)

        # Build publication list
        ciagle_qs, zwarte_qs = get_publications_queryset(
            task.rok_od, task.rok_do, task.tytul or None
        )
        combined_qs = QuerySetSequence(ciagle_qs, zwarte_qs)
        publications = list(combined_qs)

        task.total_publications = len(publications)
        task.save()

        # If resume mode, get already processed publications
        already_processed_pbn_uids = set()
        if task.resume_mode:
            # Get PBN UIDs from all successful logs (from all previous tasks)
            already_processed_pbn_uids = juz_wyslane_pbn_uid(
                PbnWysylkaLog, getattr(pbn_client, "uczelnia", None)
            )

        # Process all publications
        _process_publications_loop(
            task, publications, pbn_client, already_processed_pbn_uids, PbnWysylkaLog
        )

        # Mark as completed
        task.status = "completed"
        task.completed_at = timezone.now()
        task.current_publication = ""
        task.save()

        return {
            "success": True,
            "total": task.total_publications,
            "processed": task.processed_publications,
            "success_count": task.success_count,
            "error_count": task.error_count,
            "skipped_count": task.skipped_count,
            "synchronized_count": task.synchronized_count,
        }

    except PraceSerwisoweException:
        task.status = "maintenance"
        task.error_message = (
            "Prace serwisowe w PBN. Proszę spróbować ponownie za kilka godzin."
        )
        task.completed_at = timezone.now()
        task.save()
        return {"error": "prace_serwisowe", "message": task.error_message}

    except Exception as e:
        task.status = "failed"
        task.error_message = f"{str(e)}\n\n{traceback.format_exc()}"
        task.completed_at = timezone.now()
        task.save()

        return {"error": str(e)}
