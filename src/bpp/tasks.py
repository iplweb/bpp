import smtplib
from datetime import timedelta
from pathlib import Path

from celery import shared_task
from celery.utils.log import get_task_logger
from celery_singleton import Singleton
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from bpp.models import (
    Praca_Doktorska,
    Praca_Habilitacyjna,
    Uczelnia,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from django_bpp.celery_tasks import app

logger = get_task_logger(__name__)


@app.task(ignore_result=True)
def remove_file(path):
    """Usuń plik raportu — wyłącznie z dedykowanego katalogu ``MEDIA_ROOT/report``.

    Hardening: ścieżkę rozwiązujemy przez ``Path.resolve()`` (łamie ``..`` oraz
    dowiązania symboliczne) i wymagamy, by leżała WEWNĄTRZ katalogu raportów.
    Poprzednie ``path.startswith(MEDIA_ROOT/report)`` przepuszczało zarówno
    rodzeństwo o wspólnym prefiksie (``…/report-evil/x``), jak i traversal
    (``…/report/../../etc/passwd``). Brak pliku nie jest błędem — task bywa
    ponawiany, a plik mógł już zostać usunięty (idempotencja).
    """
    report_dir = Path(settings.MEDIA_ROOT, "report").resolve()
    try:
        target = Path(path).resolve()
    except (OSError, ValueError, RuntimeError):
        # np. pętla symlinków (ELOOP) albo NUL w ścieżce
        logger.warning("remove_file: nie można rozwiązać ścieżki %r — pomijam", path)
        return

    if target == report_dir or not target.is_relative_to(report_dir):
        logger.warning(
            "remove_file: ścieżka %r poza katalogiem raportów %s — pomijam",
            path,
            report_dir,
        )
        return

    logger.warning("Removing %r", str(target))
    try:
        target.unlink()
    except FileNotFoundError:
        pass  # Plik już usunięty — idempotencja, nie błąd
    except IsADirectoryError:
        # Nie kasujemy katalogów — remove_file jest kontraktem na pojedyncze pliki
        logger.warning("remove_file: %r to katalog, nie plik — pomijam", str(target))


# Domyślna retencja logów LOGOWANIA (django-easy-audit LoginEvent) w
# miesiącach. Logi logowania zawierają dane osobowe (login, IP, czas) — RODO
# wymaga minimalizacji (art. 5), więc nie trzymamy ich bezterminowo. 24 mies.
# pokrywa benchmark PCI-DSS (>= 1 rok) z zapasem na forensykę incydentów.
# UWAGA: logi EDYCJI (CRUDEvent) to inna kategoria — tu NIE są ruszane
# (zostają bezterminowo, decyzja merytoryczna).
EASYAUDIT_LOGINEVENT_RETENTION_MONTHS = 24


@app.task(ignore_result=True)
def usun_stare_logi_logowania_easyaudit(
    months=EASYAUDIT_LOGINEVENT_RETENTION_MONTHS,
):
    """Usuwa wpisy LoginEvent starsze niż `months` miesięcy (retencja RODO).

    Usuwa wyłącznie LoginEvent (kto/kiedy/skąd się logował) — NIE dotyka
    CRUDEvent (historia zmian rekordów), który zostaje bezterminowo.
    """
    from dateutil.relativedelta import relativedelta
    from django.utils import timezone
    from easyaudit.models import LoginEvent

    cutoff = timezone.now() - relativedelta(months=months)
    deleted, _ = LoginEvent.objects.filter(datetime__lt=cutoff).delete()
    logger.info(
        "easyaudit LoginEvent: usunięto %d wpisów starszych niż %d mies. (cutoff=%s)",
        deleted,
        months,
        cutoff.date(),
    )
    return deleted


# Domyślna retencja nieudanych prób logowania (django-axes AccessAttempt) w
# dniach. AXES_RESET_ON_SUCCESS kasuje wpisy TYLKO po udanym logowaniu tego
# samego (login, IP) — wpisy generowane przez boty skanujące /admin/login/
# nigdy nie doczekają się „swojego" udanego logowania i zostawałyby w bazie
# bezterminowo. 90 dni: wielokrotnie powyżej AXES_COOLOFF_TIME (30 min), więc
# retencja nigdy nie skasuje wpisu wciąż uczestniczącego w lockoucie, a
# jednocześnie zostawia okno na forensykę kampanii brute-force.
AXES_ACCESSATTEMPT_RETENTION_DAYS = 90

# Ile wierszy kasujemy w jednej porcji. `.delete()` po całym queryssecie
# ściąga do pamięci Pythona PK WSZYSTKICH pasujących wierszy (Django rozwija
# kaskady po stronie ORM-a) — na instancji z wieloletnim backlogiem prób
# logowania pierwszy przebieg zjadłby sporo RAM-u i trzymał jedną długą
# transakcję. Partiami: stałe zużycie pamięci, krótkie transakcje.
AXES_ACCESSATTEMPT_DELETE_BATCH = 5000

# Limit czasu retencji axes — jako jedyne z zadań retencyjnych nie miało go
# wcześniej. Kasowanie partiami czyni zadanie przerywalnym bez szkody: każda
# partia to osobna transakcja, więc ubicie w połowie zostawia bazę spójną, a
# resztę dokasuje kolejny tygodniowy przebieg.
AXES_RETENCJA_TIME_LIMIT = 30 * 60


@app.task(
    ignore_result=True,
    time_limit=AXES_RETENCJA_TIME_LIMIT,
    soft_time_limit=int(0.95 * AXES_RETENCJA_TIME_LIMIT),
)
def usun_stare_proby_logowania_axes(days=AXES_ACCESSATTEMPT_RETENTION_DAYS):
    """Usuwa wpisy axes AccessAttempt starsze niż `days` dni.

    Dotyczy wyłącznie AccessAttempt (nieudane próby logowania — to ta tabela
    puchnie od skanerów). AccessLog (udane logowania/wylogowania) NIE jest
    ruszany.

    Kasuje partiami po AXES_ACCESSATTEMPT_DELETE_BATCH wierszy, żeby pierwszy
    przebieg na instancji z wieloletnim backlogiem nie materializował w
    pamięci PK całej tabeli.
    """
    from axes.models import AccessAttempt
    from django.utils import timezone

    cutoff = timezone.now() - timedelta(days=days)

    deleted = 0
    while True:
        # Partia PK — LIMIT po stronie bazy, bez ściągania całości.
        batch = list(
            AccessAttempt.objects.filter(attempt_time__lt=cutoff).values_list(
                "pk", flat=True
            )[:AXES_ACCESSATTEMPT_DELETE_BATCH]
        )
        if not batch:
            break
        usuniete, _ = AccessAttempt.objects.filter(pk__in=batch).delete()
        deleted += usuniete
        # Partia krótsza niż limit = to była ostatnia porcja.
        if len(batch) < AXES_ACCESSATTEMPT_DELETE_BATCH:
            break

    logger.info(
        "axes AccessAttempt: usunięto %d wpisów starszych niż %d dni (cutoff=%s)",
        deleted,
        days,
        cutoff.date(),
    )
    return deleted


# Mapowanie kluczy z odpowiedzi WoS API na atrybuty modelu publikacji.
# Każdy wpis: (klucz_w_odpowiedzi, atrybut_modelu).
_POLA_CYTOWAN = (
    ("timesCited", "liczba_cytowan"),
    ("pmid", "pubmed_id"),
    ("doi", "doi"),
)


#: Najdłuższy przyjmowany z WoS DOI (jak ``DOIField``).
_MAKS_DLUGOSC_DOI = 2048


def _liczba_z_wos(wartosc):
    """Nieujemna liczba całkowita z odpowiedzi WoS (tam: napis) albo None."""
    if isinstance(wartosc, bool):
        return None
    if isinstance(wartosc, int):
        return wartosc if wartosc >= 0 else None
    if isinstance(wartosc, str) and wartosc.strip().isascii():
        wartosc = wartosc.strip()
        if wartosc.isdigit():
            return int(wartosc)
    return None


def _doi_z_wos(wartosc):
    """DOI z odpowiedzi WoS albo None, gdy nie wygląda na DOI."""
    if not isinstance(wartosc, str):
        return None
    wartosc = wartosc.strip()
    if not wartosc.startswith("10.") or len(wartosc) > _MAKS_DLUGOSC_DOI:
        return None
    if any(znak.isspace() or not znak.isprintable() for znak in wartosc):
        return None
    return wartosc


#: Odpowiedź WoS przychodzi z sieci: każdą wartość sprawdzamy, zanim trafi
#: do bazy. Wartość, która nie przejdzie, jest pomijana (jak brak wartości).
_WALIDATORY_WOS = {
    "liczba_cytowan": _liczba_z_wos,
    "pubmed_id": _liczba_z_wos,
    "doi": _doi_z_wos,
}


def _zaktualizuj_pola_z_wos(obj, item):
    """Nadpisz pola `obj` wartościami z `item` (odpowiedź WoS).

    Pole jest aktualizowane tylko gdy nowa wartość przejdzie walidację, nie
    jest None ORAZ różni się od bieżącej. Zwraca True, jeśli cokolwiek się
    zmieniło.
    """
    changed = False
    if not isinstance(item, dict):
        return False
    for klucz, atrybut in _POLA_CYTOWAN:
        wartosc = _WALIDATORY_WOS[atrybut](item.get(klucz))
        if wartosc is not None and getattr(obj, atrybut) != wartosc:
            setattr(obj, atrybut, wartosc)
            changed = True
    return changed


# Pola aktualizowane z WoS — te same, które mapuje `_POLA_CYTOWAN`.
_POLA_DO_BULK_UPDATE = [atrybut for _, atrybut in _POLA_CYTOWAN]


def _pobierz_wyniki_wos(klass, clients):
    """Odpytaj WoS o korpus danego typu (rekordy z DOI+PMID); zwróć {id: pola}.

    Korpus pobieramy RAZ na typ i puszczamy przez wszystkie skonfigurowane
    klienty WoS, scalając wyniki (liczba cytowań to metryka globalna, nie
    per-uczelnia). Pusty korpus → pusty słownik (bez odpytywania WoS).

    Klucze odpowiedzi to identyfikatory, które sami wysłaliśmy (atrybut
    ``name`` mapy w XML), ale przychodzą z serwera: przyjmujemy wyłącznie
    te, które są w wysłanym korpusie. Inaczej zepsuty serwer (albo ktoś
    pośrodku) mógłby nadpisać DOI i PMID dowolnych rekordów.
    """
    filtered = list(
        klass.objects.exclude(doi=None)
        .exclude(pubmed_id=None)
        .values("id", "doi", "pubmed_id")
    )
    if not filtered:
        return {}

    wyslane = {str(rekord["id"]): rekord["id"] for rekord in filtered}
    wos_items = {}
    for client in clients:
        for grp in client.query_multiple(filtered):
            for klucz, pola in grp.items():
                pk = wyslane.get(str(klucz))
                if pk is None:
                    logger.warning(
                        "WoS AMR zwrócił nieznany identyfikator rekordu %r — pomijam",
                        str(klucz)[:100],
                    )
                    continue
                wos_items[pk] = pola
    return wos_items


def _zaktualizuj_klase_z_wos(klass, clients):
    """Zaktualizuj (hurtowo) pola WoS dla jednego typu publikacji.

    Rekordy doczytujemy jednym ``in_bulk`` zamiast ``get()`` per wynik, a
    zapis idzie jednym ``bulk_update`` zamiast ``save()`` per rekord.
    """
    wos_items = _pobierz_wyniki_wos(klass, clients)
    if not wos_items:
        return

    rekordy = klass.objects.in_bulk(list(wos_items.keys()))
    do_zapisu = []
    for pk, item in wos_items.items():
        obj = rekordy.get(pk)
        if obj is not None and _zaktualizuj_pola_z_wos(obj, item):
            do_zapisu.append(obj)

    if do_zapisu:
        klass.objects.bulk_update(do_zapisu, _POLA_DO_BULK_UPDATE, batch_size=500)


def _zaktualizuj_liczbe_cytowan(klasy=None):
    """Zaktualizuj liczbę cytowań (i pola WoS) hurtowo, jednym przebiegiem korpusu.

    Wcześniej: N uczelni × cały korpus × ``get()``+``save()`` na każdy wynik.
    Teraz: korpus raz na typ, wyniki wszystkich klientów WoS scalone,
    ``in_bulk`` + ``bulk_update``. ``bulk_update`` omija sygnały ``save()``
    (jak inne masowe update'y w tym kodzie) — dla pól cytowań to akceptowalne;
    odświeżenie mat-view/cache i tak następuje osobnym przebiegiem.
    """
    if klasy is None:
        klasy = (
            Wydawnictwo_Ciagle,
            Wydawnictwo_Zwarte,
            Praca_Doktorska,
            Praca_Habilitacyjna,
        )

    clients = []
    for uczelnia in Uczelnia.objects.all():
        try:
            clients.append(uczelnia.wosclient())
        except ImproperlyConfigured:
            continue

    if not clients:
        return

    for klass in klasy:
        _zaktualizuj_klase_z_wos(klass, clients)


@app.task(
    base=Singleton,
    # Lock przez 2h — task realnie potrzebuje tyle przy dużym korpusie
    # publikacji × kilkudziesięciu requestach do WoS API. Po 2h
    # uznajemy zombie-task i odblokowujemy, żeby nowe wywołania nie
    # zostały zablokowane przez zawieszony lock w Redisie.
    lock_expiry=2 * 60 * 60,
    # Hard time limit żeby zawieszony WoS request nie blokował workera
    # w nieskończoność.
    time_limit=2 * 60 * 60,
    soft_time_limit=int(1.9 * 60 * 60),
)
def zaktualizuj_liczbe_cytowan():
    """Update WoS citation counts. Singleton — dwa równoczesne uruchomienia
    odpytałyby WoS API zdublowanie. Lock w Redisie zapewnia że tylko jeden
    worker wykonuje task naraz (cluster-wide)."""
    _zaktualizuj_liczbe_cytowan()


#: Maksymalna liczba eksportowanych rekordów. Zabezpiecza przed OOM przy
#: autorach z gigantyczną liczbą prac (eksport materializuje instancje
#: konkretnych modeli, więc jest N+1 — twardy limit jest tańszy niż ryzyko).
MAKS_EKSPORT_AUTORA = 5000


#: Komunikat pokazywany publicznie, gdy generowanie eksportu się nie powiedzie.
#: Szczegóły wyjątku trafiają wyłącznie do logu i monitoringu błędów.
KOMUNIKAT_BLEDU_EKSPORTU_AUTORA = (
    "Nie udało się wygenerować pliku. Spróbuj ponownie później."
)


def _zbuduj_tresc_eksportu_autora(autor, format: str, ukryte_statusy=()) -> str:
    """Zbuduj treść eksportu (do ``MAKS_EKSPORT_AUTORA`` prac; BibTeX dostaje
    notkę o obcięciu).

    ``ukryte_statusy`` — statusy korekty wykluczane z eksportu (zakres
    widoczności ustalony przy starcie zadania, patrz ``AutorEksportTask``).
    """
    from bpp.export.bibtex import export_to_bibtex
    from bpp.export.ris import export_to_ris
    from bpp.models import Rekord

    # Pełny dorobek autora, bez zawężania do uczelni — celowo, spójnie
    # z profilem autora (zgłoszenie #930).
    qs = Rekord.objects.prace_autora(autor)
    if ukryte_statusy:
        qs = qs.exclude(status_korekty_id__in=list(ukryte_statusy))
    wszystkich = qs.count()
    oryginaly = [r.original for r in qs[:MAKS_EKSPORT_AUTORA]]

    if format == "ris":
        # RIS jest formatem czysto liniowym — brak miejsca na komentarz o
        # obcięciu, polegamy wyłącznie na samym limicie.
        return export_to_ris(oryginaly)

    tekst = export_to_bibtex(oryginaly)
    if wszystkich > MAKS_EKSPORT_AUTORA:
        tekst = (
            f"% Wyeksportowano pierwsze {len(oryginaly)} z {wszystkich} prac "
            f"(limit {MAKS_EKSPORT_AUTORA}).\n\n" + tekst
        )
    return tekst


@shared_task(bind=True)
def generuj_eksport_autora(self, task_id: str):
    """Zbuduj plik eksportu BibTeX/RIS/XLSX dla autora i zapisz go w zadaniu.

    Args:
        task_id: UUID rekordu ``AutorEksportTask`` (jako str).
    """
    from django.core.files.base import ContentFile
    from django.utils import timezone

    from bpp.models import AutorEksportTask

    task = AutorEksportTask.objects.get(pk=task_id)
    task.status = "running"
    task.started_at = timezone.now()
    task.celery_task_id = self.request.id or ""
    task.save()

    try:
        if task.format == "xlsx":
            from bpp.export.xlsx_autora import zbuduj_xlsx_autora

            tresc = zbuduj_xlsx_autora(
                task.autor,
                ukryte_statusy=task.ukryte_statusy,
                z_punktacja_autora=task.z_punktacja_autora,
                ukryte_statusy_slotow=task.ukryte_statusy_slotow,
                z_sumami_punktacji=task.z_sumami_punktacji,
                limit=MAKS_EKSPORT_AUTORA,
            )
        else:
            tresc = _zbuduj_tresc_eksportu_autora(
                task.autor, task.format, task.ukryte_statusy
            ).encode("utf-8")
        task.result_file.save(task.nazwa_pliku, ContentFile(tresc))
        task.status = "completed"
        task.completed_at = timezone.now()
        task.save()
        return {"status": "success", "task_id": str(task_id)}
    except Exception:
        # Status zadania jest publiczny (UUID) — nie pokazujemy treści wyjątku.
        # Szczegóły: log tutaj, monitoring przez sygnał ``task_failure``
        # (``django_bpp.celery_tasks``) po ponownym zgłoszeniu wyjątku niżej.
        logger.exception("Błąd generowania eksportu autora (zadanie %s)", task_id)
        task.status = "failed"
        task.error_message = KOMUNIKAT_BLEDU_EKSPORTU_AUTORA
        task.completed_at = timezone.now()
        task.save()
        raise


@shared_task
def usun_stare_eksporty_autora():
    """Usuń rekordy AutorEksportTask i ich pliki starsze niż 7 dni."""
    from bpp.models import AutorEksportTask
    from bpp.util import remove_old_objects

    return remove_old_objects(
        AutorEksportTask,
        file_field="result_file",
        field_name="created_at",
        days=7,
    )


@app.task(ignore_result=True)
def zlec_zalegle_przeliczenia():
    """Zleca w tle przeliczenia, których wersja w kodzie jest wyższa niż
    zapisana w bazie (``bpp.przeliczenia``). Wołane po starcie workera."""
    from bpp.przeliczenia import zlec_zalegle_przeliczenia as zlec

    zlec()


@app.task(ignore_result=True)
def odswiez_typowe_dyscypliny():
    """Przelicz „typowe dyscypliny uczelni" (podpowiedź, gdy autor nie ma
    dyscypliny na rok pracy — FD#620) i zapisz je w cache na dobę."""
    from bpp.util.typowe_dyscypliny import odswiez_typowe_dyscypliny as odswiez

    odswiez()


@app.task(
    ignore_result=True,
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=60,
    max_retries=3,
)
def wyslij_mail_resetu_hasla(user_pk, uczelnia_pk, kontekst, szablony, from_email):
    """Mail z linkiem resetu hasła, wysyłany z workera z pominięciem kolejki.

    Argumenty to wyłącznie identyfikatory i dane strony (domena, protokół,
    szablony) — token i treść maila powstają tutaj, więc nie widać ich
    w brokerze ani w monitoringu zadań (``django_bpp.reset_hasla``).
    """
    from django_bpp.reset_hasla import wyslij_mail_resetu_w_workerze

    wyslij_mail_resetu_w_workerze(user_pk, uczelnia_pk, kontekst, szablony, from_email)
