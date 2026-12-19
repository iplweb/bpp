import logging

from celery import shared_task
from celery.result import AsyncResult
from django.core.cache import cache
from django.utils.translation import gettext, gettext_noop

from komparator_pbn_udzialy.utils import KomparatorDyscyplinPBN

logger = logging.getLogger(__name__)

# Komunikaty zadania trafiają do cache i wyniku Celery po polsku (zadanie nie
# zna języka oglądającego); tłumaczy je ``przetlumacz_komunikat`` w widoku API.
KOMUNIKAT_INICJALIZACJA = gettext_noop("Inicjalizacja...")
KOMUNIKAT_POSTEP = gettext_noop("Przetwarzanie oświadczeń... (%(current)s / %(total)s)")
KOMUNIKAT_ZAKONCZONE = gettext_noop("Porównywanie zakończone pomyślnie")
KOMUNIKAT_WYNIK = gettext_noop(
    "Zakończono porównywanie. Przetworzono: %(processed)s, "
    "znaleziono rozbieżności: %(discrepancies_found)s"
)
KOMUNIKAT_W_KOLEJCE = gettext_noop("Zadanie oczekuje w kolejce...")
KOMUNIKAT_PRZETWARZANIE = gettext_noop("Przetwarzanie...")
KOMUNIKAT_ZAKONCZONO = gettext_noop("Zakończono")
KOMUNIKAT_NIEZNANY_BLAD = gettext_noop("Nieznany błąd")

#: Komunikaty bez danych — tłumaczone wprost.
KOMUNIKATY_STALE = {
    KOMUNIKAT_INICJALIZACJA,
    KOMUNIKAT_ZAKONCZONE,
    KOMUNIKAT_W_KOLEJCE,
    KOMUNIKAT_PRZETWARZANIE,
    KOMUNIKAT_ZAKONCZONO,
    KOMUNIKAT_NIEZNANY_BLAD,
}


def _komunikat(wzor, argumenty):
    """Pola statusu z komunikatem po polsku i jego wzorem do tłumaczenia."""
    return {
        "message": wzor % argumenty,
        "message_id": wzor,
        "message_args": argumenty,
    }


def przetlumacz_komunikat(status):
    """Status zadania z komunikatem w bieżącym języku interfejsu.

    Komunikat ze wzorem (``message_id``) składa się na nowo z przetłumaczonego
    wzoru; stały komunikat tłumaczy się wprost; inne (np. treść wyjątku)
    zostają bez zmian.
    """
    status = dict(status)
    wzor = status.pop("message_id", None)
    argumenty = status.pop("message_args", None) or {}
    if wzor:
        status["message"] = gettext(wzor) % argumenty
    elif status.get("message") in KOMUNIKATY_STALE:
        status["message"] = gettext(status["message"])
    return status


@shared_task(bind=True)
def porownaj_dyscypliny_pbn_task(self, clear_existing=False):
    """
    Celery task do porównywania dyscyplin w tle.
    Śledzi postęp i zapisuje go w cache.
    """
    task_id = self.request.id
    cache_key = f"komparator_pbn_progress_{task_id}"

    try:
        # Zapisz początkowy status
        cache.set(
            cache_key,
            {
                "status": "PROGRESS",
                "current": 0,
                "total": 0,
                "message": KOMUNIKAT_INICJALIZACJA,
                "stats": {},
            },
            3600,
        )  # Cache na 1 godzinę

        # Uruchom komparator
        komparator = KomparatorDyscyplinPBN(
            clear_existing=clear_existing,
            show_progress=False,  # Nie pokazuj tqdm w tle
        )

        # Monkeypatching process_oswiadczenie aby raportować postęp
        original_process = komparator.process_oswiadczenie

        def process_with_progress(oswiadczenie):
            result = original_process(oswiadczenie)

            # Aktualizuj postęp co 10 rekordów
            if komparator.stats["processed"] % 10 == 0:
                cache.set(
                    cache_key,
                    {
                        "status": "PROGRESS",
                        "current": komparator.stats["processed"],
                        "total": getattr(komparator, "_total", 0),
                        **_komunikat(
                            KOMUNIKAT_POSTEP,
                            {
                                "current": komparator.stats["processed"],
                                "total": getattr(komparator, "_total", 0),
                            },
                        ),
                        "stats": komparator.stats,
                    },
                    3600,
                )

                # Aktualizuj meta Celery
                self.update_state(
                    state="PROGRESS",
                    meta={
                        "current": komparator.stats["processed"],
                        "total": getattr(komparator, "_total", 0),
                        "stats": komparator.stats,
                    },
                )

            return result

        komparator.process_oswiadczenie = process_with_progress

        # Zapisz łączną liczbę rekordów
        from pbn_api.models import OswiadczenieInstytucji

        total = OswiadczenieInstytucji.objects.count()
        komparator._total = total

        # Uruchom porównanie
        stats = komparator.run()

        # Zapisz końcowy wynik
        cache.set(
            cache_key,
            {
                "status": "SUCCESS",
                "current": stats["processed"],
                "total": stats["processed"],
                "message": KOMUNIKAT_ZAKONCZONE,
                "stats": stats,
            },
            3600,
        )

        return {
            "status": "SUCCESS",
            "stats": stats,
            **_komunikat(
                KOMUNIKAT_WYNIK,
                {
                    "processed": stats["processed"],
                    "discrepancies_found": stats["discrepancies_found"],
                },
            ),
        }

    except Exception as e:
        logger.exception("Błąd podczas porównywania dyscyplin")

        # Zapisz błąd w cache
        cache.set(
            cache_key,
            {
                "status": "FAILURE",
                # Bez przedrostka „Błąd:” — dokłada go (przetłumaczony) strona.
                "message": str(e),
                "stats": getattr(komparator, "stats", {}),
            },
            3600,
        )

        raise


def get_task_status(task_id):
    """
    Pobiera status zadania z cache lub Celery.
    """
    # Najpierw sprawdź cache
    cache_key = f"komparator_pbn_progress_{task_id}"
    cached_status = cache.get(cache_key)

    if cached_status:
        return cached_status

    # Jeśli nie ma w cache, sprawdź Celery
    result = AsyncResult(task_id)

    if result.state == "PENDING":
        return {
            "status": "PENDING",
            "message": KOMUNIKAT_W_KOLEJCE,
            "current": 0,
            "total": 0,
        }
    elif result.state == "PROGRESS":
        return {
            "status": "PROGRESS",
            "current": result.info.get("current", 0),
            "total": result.info.get("total", 0),
            "message": KOMUNIKAT_PRZETWARZANIE,
            "stats": result.info.get("stats", {}),
        }
    elif result.state == "SUCCESS":
        return {
            "status": "SUCCESS",
            "message": result.info.get("message", KOMUNIKAT_ZAKONCZONO),
            "message_id": result.info.get("message_id"),
            "message_args": result.info.get("message_args"),
            "stats": result.info.get("stats", {}),
        }
    else:  # FAILURE
        return {
            "status": "FAILURE",
            "message": str(result.info) if result.info else KOMUNIKAT_NIEZNANY_BLAD,
        }
