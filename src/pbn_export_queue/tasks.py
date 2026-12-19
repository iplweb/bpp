import logging
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery
from django.urls import reverse
from django.utils import timezone

from bpp.zglaszanie_bledow import capture_exception, capture_message
from django_bpp.celery_tasks import app
from long_running.util import wait_for_object

from .models import PBN_Export_Queue, RodzajBledu, SendStatus

logger = logging.getLogger(__name__)

# Konfiguracja locków
LOCK_TIMEOUT = 300  # 5 minut timeout dla locka
LOCK_PREFIX = "pbn_export_lock:"


@app.task
def task_sprobuj_wyslac_do_pbn(pk):
    # Spróbuj uzyskać lock dla tego rekordu
    lock_key = f"{LOCK_PREFIX}{pk}"

    # cache.add zwraca True jeśli klucz został dodany (lock uzyskany)
    # False jeśli klucz już istnieje (ktoś już przetwarza ten rekord)
    acquired = cache.add(lock_key, "locked", LOCK_TIMEOUT)

    if not acquired:
        # Ktoś już przetwarza ten rekord - pomiń
        return "ALREADY_PROCESSING"

    try:
        p = wait_for_object(PBN_Export_Queue, pk)

        # Dodatkowe sprawdzenie - może rekord został już wysłany
        # podczas oczekiwania na lock
        p.refresh_from_db()
        if p.wysylke_zakonczono is not None:
            return "ALREADY_COMPLETED"

        res = p.send_to_pbn()

        match res:
            case SendStatus.RETRY_LATER:
                p.refresh_from_db()
                task_sprobuj_wyslac_do_pbn.apply_async(
                    args=[pk], countdown=p.odstep_ponowienia(5 * 60)
                )

            case SendStatus.RETRY_SOON:
                # np. 423 Locked
                task_sprobuj_wyslac_do_pbn.apply_async(args=[pk], countdown=60)

            case SendStatus.RETRY_MUCH_LATER:
                # PraceSerwisoweException
                task_sprobuj_wyslac_do_pbn.apply_async(args=[pk], countdown=60 * 60 * 3)

            case SendStatus.FINISHED_OKAY:
                # After successful send, check for more items in queue
                check_and_send_next_in_queue()
                return

            case (
                SendStatus.FINISHED_ERROR
                | SendStatus.RETRY_AFTER_USER_AUTHORISED
                | SendStatus.WYKLUCZONE
                | SendStatus.LOCKED_ELSEWHERE
            ):
                return

            case _:
                raise NotImplementedError(
                    f"Return status for background send to PBN not supported {res=}"
                )

    finally:
        # Zawsze zwolnij lock po zakończeniu przetwarzania
        cache.delete(lock_key)


def check_and_send_next_in_queue():
    """Check if there are more items waiting to be sent and start sending them."""
    from .bezpiecznik import automaty_wstrzymane

    if automaty_wstrzymane():
        # Lokalna kopia produkcji: jedna ręczna wysyłka nie może pociągnąć
        # za sobą reszty kolejki.
        return 0

    # Find the next items that haven't been processed yet
    # Priority order:
    # 1. Items that were never attempted (wysylke_podjeto=None)
    # 2. Items that are waiting but not finished
    next_items = PBN_Export_Queue.objects.filter(
        wysylke_podjeto=None,
        wysylke_zakonczono=None,
    ).order_by("zamowiono")[:5]  # Process up to 5 items at once

    sent_count = 0
    for item in next_items:
        # Sprawdź czy nie ma już locka dla tego elementu
        lock_key = f"{LOCK_PREFIX}{item.pk}"
        if not cache.get(lock_key):
            # Brak locka - można wysyłać
            task_sprobuj_wyslac_do_pbn.delay(item.pk)
            sent_count += 1

    return sent_count


@app.task
def kolejka_wyczysc_wpisy_bez_rekordow():
    """Usuwa wpisy WYSYŁKI, których rekordu fizycznie nie ma w bazie.

    Historia wysyłek rekordów z kosza zostaje (rekord istnieje), zlecenia
    wycofania — zawsze (to historia, ``WycofanieZablokowane``).
    """
    from pbn_export_queue.models import WpisWTrakcieWysylki

    for elem in PBN_Export_Queue.objects.exclude(
        operacja=PBN_Export_Queue.Operacja.WYCOFANIE
    ):
        if elem.rekord_istnieje_w_bazie():
            continue
        try:
            elem.delete()
        except WpisWTrakcieWysylki:
            continue  # worker go właśnie obsługuje — następnym razem


@app.task
def kolejka_ponow_wysylke_prac_po_zalogowaniu(pk, uczelnia_pk=None):
    """Użytkownik ``pk`` zalogował się do PBN dla uczelni ``uczelnia_pk`` —
    ponów wysyłkę prac tej uczelni, które czekały na jego zalogowanie.

    ``uczelnia_pk=None`` to wiadomość sprzed wprowadzenia tokenów osobnych
    dla każdej uczelni (leżąca w brokerze w trakcie wdrożenia): wtedy, jak
    dawniej, ponawiamy tylko w instalacji jednouczelnianej — przy kilku
    uczelniach nie wiadomo, dla której jest nowy token.
    """
    from bpp.models import Uczelnia

    from .bezpiecznik import automaty_wstrzymane

    if automaty_wstrzymane():
        logger.info(
            "PBN: automaty wstrzymane (PBN_WSTRZYMAJ_AUTOMATY) — po zalogowaniu "
            "użytkownika pk=%s nie ponawiam wysyłki z kolejki.",
            pk,
        )
        return

    if uczelnia_pk is None:
        # 0 uczelni: ``dla_uczelni(None)`` = cała kolejka; 1: ta jedna.
        uczelnia = Uczelnia.objects.get_single_uczelnia_or_none()
        if uczelnia is None and Uczelnia.objects.exists():
            logger.info(
                "PBN: zalogowanie użytkownika pk=%s bez wskazania uczelni "
                "w instalacji z kilkoma uczelniami — nie ponawiam wysyłki.",
                pk,
            )
            return
    else:
        uczelnia = Uczelnia.objects.filter(pk=uczelnia_pk).first()
        if uczelnia is None:
            return

    # ``dla_uczelni`` przy jednej uczelni bierze też wpisy legacy (NULL).
    czekajace = PBN_Export_Queue.objects.dla_uczelni(uczelnia).filter(
        retry_after_user_authorised=True, wysylke_zakonczono=None
    )

    # Prace samego użytkownika…
    for elem in czekajace.filter(zamowil_id=pk):
        task_sprobuj_wyslac_do_pbn.delay(elem.pk)

    # … oraz prace użytkowników, którzy wysyłają do PBN z jego konta:
    for elem in czekajace.filter(zamowil__przedstawiaj_w_pbn_jako_id=pk):
        task_sprobuj_wyslac_do_pbn.delay(elem.pk)

    # … oraz wpisy tej uczelni, których zlecający NIE ma tokenu PBN dla niej
    # (np. praca współautorska zlecona z innej uczelni): czekały, aż ktoś się
    # tu zaloguje — przejmuje je ten użytkownik.
    if uczelnia is not None and PBN_Export_Queue._wiele_uczelni_w_systemie():
        _przejmij_czekajace_wpisy(czekajace, pk, uczelnia)


def _przejmij_czekajace_wpisy(czekajace, pk, uczelnia):
    from django.contrib.auth import get_user_model

    nowy = get_user_model().objects.filter(pk=pk).first()
    if nowy is None:
        return
    # Worker wyśle tokenem ``get_pbn_user()`` — przy „przedstawiaj w PBN jako”
    # innym kontem przejęcie nic by nie dało (wpis znów by czekał).
    if not nowy.get_pbn_user().pbn_token_dla(uczelnia):
        return
    # Przejmujemy wysyłki i wycofania (praca usunięta z BPP ma zniknąć
    # z PBN — decyzja właściciela); wycofanie anuluje przywrócenie pracy
    # z kosza, zanim dotrze do PBN.
    pozostale = czekajace.exclude(zamowil_id=pk).exclude(
        zamowil__przedstawiaj_w_pbn_jako_id=pk
    )
    for elem_pk in pozostale.values_list("pk", flat=True):
        with transaction.atomic():
            # Ponowny odczyt pod blokadą: równoległe logowanie mogło już
            # przejąć (i nawet wysłać) ten wpis.
            elem = (
                PBN_Export_Queue.objects.select_for_update()
                .select_related("zamowil")
                .filter(
                    pk=elem_pk,
                    wysylke_zakonczono=None,
                    retry_after_user_authorised=True,
                )
                .first()
            )
            if elem is None or elem.zamowil_id == pk:
                continue
            if elem.zamowil.get_pbn_user().pbn_token_dla(uczelnia):
                continue  # zlecający ma token — czeka na coś innego
            poprzedni = elem.zamowil
            elem.zamowil = nowy
            co = (
                "wycofania z PBN"
                if elem.operacja == PBN_Export_Queue.Operacja.WYCOFANIE
                else "wysyłki"
            )
            elem.dopisz_komunikat(
                f"Przejęte do {co} po zalogowaniu do PBN użytkownika {nowy} "
                f"(zlecił {poprzedni}, bez tokenu PBN dla uczelni {uczelnia}). "
            )
            elem.save(update_fields=["zamowil", "komunikat"])
            transaction.on_commit(
                lambda wpis_pk=elem.pk: task_sprobuj_wyslac_do_pbn.delay(wpis_pk)
            )


@app.task
def queue_pbn_export_batch(
    app_label, model_name, record_ids, user_id, uczelnia_id=None
):
    """
    Queue multiple records for PBN export in batch.

    Args:
        app_label: Django app label (e.g. 'bpp')
        model_name: Model name (e.g. 'wydawnictwo_ciagle')
        record_ids: List of record IDs to queue
        user_id: User ID who initiated the export
        uczelnia_id: ID uczelni z requestu (multi-hosted) — zapisywane na
            wpisie kolejki, żeby wysyłka użyła właściwej konfiguracji PBN.
    """
    from django.contrib.auth import get_user_model

    from bpp.models import Uczelnia
    from pbn_api.exceptions import AlreadyEnqueuedError

    User = get_user_model()

    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return

    uczelnia = None
    if not uczelnia_id and PBN_Export_Queue._wiele_uczelni_w_systemie():
        # Domena bez uczelni przy kilku uczelniach: wpisy bez uczelni i tak
        # skończyłyby się błędem przy wysyłce (nie wiadomo, na czyj profil).
        logger.warning(
            "PBN batch enqueue: brak uczelni przy kilku uczelniach — pomijam partię"
        )
        return
    if uczelnia_id:
        uczelnia = Uczelnia.objects.filter(pk=uczelnia_id).first()
        if uczelnia is None:
            # Uczelnia zlecająca zniknęła (kosz) przed startem zadania — wpis
            # bez uczelni poszedłby z konfiguracją i tokenem innej uczelni.
            logger.warning(
                "PBN batch enqueue: uczelnia pk=%s nie istnieje — pomijam partię",
                uczelnia_id,
            )
            return

    model = apps.get_model(app_label, model_name)

    for record_id in record_ids:
        try:
            record = model.objects.get(pk=record_id)
            try:
                # Praca współautorska kilku uczelni: wpis dla każdej z nich.
                for queue_entry in PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
                    user, record, uczelnia=uczelnia
                ):
                    task_sprobuj_wyslac_do_pbn.delay(queue_entry.pk)
            except AlreadyEnqueuedError:
                # Already in queue — to nie błąd, tylko idempotencja batcha.
                pass
        except model.DoesNotExist:
            # Rekord skasowany między enqueuem batcha a próbą wysłania.
            # To również nie błąd — po prostu pomijamy.
            logger.warning(
                "PBN batch enqueue: rekord %s.%s pk=%s znikł — pomijam",
                app_label,
                model_name,
                record_id,
            )
        except Exception:
            # Każdy inny wyjątek to realny problem (DB error, integrity,
            # programmer error). Logujemy, raportujemy do monitoringu,
            # kontynuujemy batch — pojedynczy zły rekord nie powinien
            # zatrzymać wysyłki dziesiątek innych.
            logger.exception(
                "PBN batch enqueue: błąd przy rekordzie %s.%s pk=%s",
                app_label,
                model_name,
                record_id,
            )
            capture_exception()


@app.task
def queue_watchdog():
    """
    Automatycznie budzi elementy kolejki PBN które utknęły.
    Uruchamiane przez Celery Beat co 10 minut.

    Obsługuje dwa scenariusze:
    1. Elementy nigdy nie podjęte (wysylke_podjeto=None)
    2. Elementy z utraconymi retry'ami (np. po PraceSerwisoweException)
       - wysylke_podjeto starsze niż 4 godziny
    """
    from .bezpiecznik import automaty_wstrzymane

    if automaty_wstrzymane():
        return 0

    woken = 0

    # Scenariusz 1: elementy nigdy nie podjęte
    #
    # ``retry_after_user_authorised`` przyjmuje tylko True (czeka na
    # zalogowanie do PBN) albo None (domyślnie, także po resecie) — nigdy
    # False. Filtr ``=False`` w SQL wyklucza NULL, więc nie budził niczego;
    # pomijamy wyłącznie wpisy czekające na autoryzację.
    never_started = (
        PBN_Export_Queue.objects.filter(
            wysylke_podjeto=None,
            wysylke_zakonczono=None,
            wykluczone=False,
        )
        .exclude(retry_after_user_authorised=True)
        .order_by("zamowiono")[:20]
    )

    for item in never_started:
        lock_key = f"{LOCK_PREFIX}{item.pk}"
        if not cache.get(lock_key):
            task_sprobuj_wyslac_do_pbn.delay(item.pk)
            woken += 1

    # Scenariusz 2: elementy z utraconymi retry'ami
    # Najdłuższy retry to 3h (PraceSerwisoweException), więc 4h to bezpieczny margines
    stale_threshold = timezone.now() - timedelta(hours=4)
    stuck_retries = (
        PBN_Export_Queue.objects.filter(
            wysylke_podjeto__lt=stale_threshold,
            wysylke_zakonczono=None,
            wykluczone=False,
        )
        .exclude(retry_after_user_authorised=True)
        .order_by("wysylke_podjeto")[:10]
    )

    for item in stuck_retries:
        lock_key = f"{LOCK_PREFIX}{item.pk}"
        if not cache.get(lock_key):
            task_sprobuj_wyslac_do_pbn.delay(item.pk)
            woken += 1

    return woken


#: Ile rekordów wyliczyć imiennie (jeden wpis na rekord); resztę sygnalizuje
#: ``wpisy_pominieto``.
LIMIT_WPISOW_W_ALARMIE = 10


def _fingerprint_alarmu_bledow_technicznych():
    """Stały klucz grupowania alarmu w GlitchTip/Sentry, osobny dla instalacji.

    Tytuł zawiera zmienne liczby: bez fingerprintu każda nowa liczba
    otwierałaby nowe zgłoszenie, a serwery z tą samą liczbą sklejały się
    w jedno (wszystkie instalacje BPP wysyłają do jednego projektu).
    ``DJANGO_BPP_HOSTNAME`` to ten sam identyfikator instalacji, którym
    zgłoszenia są tagowane (``sentry_config``, ``rollbar_config``).
    """
    return [
        "pbn-export-queue-technical-errors",
        getattr(settings, "DJANGO_BPP_HOSTNAME", "unknown"),
    ]


def _najnowsze_wpisy_rekordow(qset):
    """Najnowszy wpis każdego rekordu z ``qset`` + liczba wpisów tego rekordu.

    Ten sam rekord (``content_type`` + ``object_id``) bywa w kolejce wiele
    razy; alarm ma wskazywać rekordy, nie powtórzenia. Wszystko w bazie
    (``DISTINCT ON``), bez pętli po wszystkich wierszach. Przy wielu
    uczelniach rekord liczy się osobno dla każdej uczelni
    (``pola_klucza_rekordu``).
    """
    klucz = qset.pola_klucza_rekordu()
    najnowsze_pk = (
        qset.order_by(*klucz, "-wysylke_zakonczono", "-pk")
        .distinct(*klucz)
        .values("pk")
    )
    wpisy_rekordu = (
        qset.filter(
            content_type=OuterRef("content_type"), object_id=OuterRef("object_id")
        )
        .ta_sama_uczelnia_co_outer()
        .order_by()
        .values("content_type", "object_id")
        .annotate(ile=Count("pk"))
        .values("ile")
    )
    return (
        PBN_Export_Queue.objects.filter(pk__in=najnowsze_pk)
        .select_related("uczelnia")
        .annotate(wpisy_rekordu=Subquery(wpisy_rekordu))
        .order_by("-wysylke_zakonczono", "-pk")
    )


def _najnowszy_komunikat(komunikat):
    """Najświeższy powód zatrzymania wpisu, bez daty i separatora.

    ``dopisz_komunikat`` doszywa wpisy na początku pola, w formacie
    ``<data>\\n===…===\\n<treść>``; bez separatora bierzemy pierwszą
    niepustą linię.
    """
    linie = [linia.strip() for linia in (komunikat or "").splitlines()]
    po_separatorze = False
    for linia in linie:
        if linia.startswith("====="):
            po_separatorze = True
            continue
        if po_separatorze and linia:
            return linia[:200]

    for linia in linie:
        if linia:
            return linia[:200]
    return ""


@app.task
def report_technical_errors_to_rollbar():
    """
    Raportuje do monitoringu (Rollbar/Sentry) błędy techniczne w kolejce PBN.
    Uruchamiane przez Celery Beat raz dziennie.

    Raportuje jedynie jeśli liczba błędów jest większa niż 0. Zwraca liczbę
    rekordów z błędem — ten sam rekord bywa w kolejce wiele razy, więc
    liczba wpisów idzie osobno (``wpisy_count``).

    Poza licznikami wysyła listę rekordów (najnowszy błędny wpis rekordu:
    PK, rekord, liczba jego wpisów, powód, link do admina) — sam licznik nie
    pozwala dojść do konkretnego wiersza. ``rodzaj_bledu`` czyści wyłącznie
    ``ponow_wysylke()``, więc wpis alarmuje codziennie, aż ktoś go ręcznie ponowi albo rekord zostanie później wysłany pomyślnie
    (``bez_nieaktualnych``).
    """
    # Pomijamy wpisy wykluczone z eksportu (to nie błąd) i błędy, których
    # rekord wysłano później pomyślnie — inaczej alarm wisi na nich wiecznie.
    qset = PBN_Export_Queue.objects.filter(
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        wysylke_zakonczono__isnull=False,
        wykluczone=False,
    ).bez_nieaktualnych()
    wpisy_count = qset.count()

    if not wpisy_count:
        return 0

    # Ten sam rekord bywa w kolejce kilka razy — liczymy i wyliczamy rekordy.
    rekordy_count = qset.liczba_rekordow()

    wpisy = [
        {
            "pk": wpis.pk,
            # Rekordu może już nie być; sięganie po GenericFK bez tego
            # sprawdzenia wywala się na nieistniejącej tabeli (ProgrammingError)
            # i zabiłoby cały alarm.
            "rekord": (
                str(wpis.rekord_do_wysylki)
                if wpis.check_if_record_still_exists()
                else "<rekord usunięty>"
            ),
            "uczelnia": str(wpis.uczelnia) if wpis.uczelnia_id else None,
            "wpisy_rekordu": wpis.wpisy_rekordu,
            "zakonczono": wpis.wysylke_zakonczono.isoformat(),
            "komunikat": _najnowszy_komunikat(wpis.komunikat),
            "admin_url": reverse(
                "admin:pbn_export_queue_pbn_export_queue_change", args=[wpis.pk]
            ),
        }
        for wpis in _najnowsze_wpisy_rekordow(qset)[:LIMIT_WPISOW_W_ALARMIE]
    ]

    capture_message(
        (
            f"PBN Export Queue: {rekordy_count} records with TECHNICAL errors "
            f"({wpisy_count} queue entries) require investigation"
        ),
        level="warning",
        fingerprint=_fingerprint_alarmu_bledow_technicznych(),
        extra={
            "rekordy_count": rekordy_count,
            "wpisy_count": wpisy_count,
            "queue_name": "pbn_export_queue",
            "error_type": "TECHNICZNY",
            "wpisy": wpisy,
            "wpisy_pominieto": rekordy_count - len(wpisy),
        },
    )

    return rekordy_count
