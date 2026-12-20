import math
import os
import platform

import rollbar
from celery import Celery
from celery.signals import task_failure, task_prerun, worker_ready
from celery.worker import state as stan_workera
from celery.worker.control import inspect_command
from celery.worker.request import Request
from celery_singleton import Singleton, clear_locks
from celery_singleton import util as singleton_util
from django.apps import apps
from django.conf import settings

from bpp.zglaszanie_bledow import capture_exception, ustaw_uzytkownika

if platform.system() == "Darwin":
    os.environ.setdefault("OBJC_DISABLE_INITIALIZE_FORK_SAFETY", "YES")


class GlobalSingleton(Singleton):
    """Singleton z lockiem GLOBALNYM dla zadania — niezależnym od argumentów.

    Zwykły ``Singleton`` liczy klucz locka z argumentów wywołania (albo z
    podzbioru wskazanego przez ``unique_on``), więc dwa wywołania różniące
    się choćby jednym argumentem biegną RÓWNOLEGLE. Dla zadań, które
    przebudowują całą tabelę „replace mode" (kasują wszystko i budują od
    nowa), to jest dokładnie ten przypadek, którego nie wolno dopuścić:
    ``scan_for_duplicates(user_id=1)`` i ``scan_for_duplicates(user_id=2)``
    wzajemnie skasowałyby sobie wyniki.

    ``unique_on=[]`` NIE załatwia sprawy — pusta lista jest falsy, więc
    ``Singleton.generate_lock`` wpada w gałąź „bierz wszystkie argumenty".
    Stąd jawne nadpisanie: lock zależy WYŁĄCZNIE od nazwy zadania.
    """

    abstract = True

    def generate_lock(self, task_name, task_args=None, task_kwargs=None):
        return singleton_util.generate_lock(
            task_name,
            [],
            {},
            key_prefix=self.singleton_config.key_prefix,
        )


def resolve_worker_config(environ, system, cpu_count):
    """Wyznacz konfigurację workera Celery na podstawie zmiennych środowiskowych.

    Czysta funkcja (bez side-effectów) — wszystkie wejścia przez argumenty,
    żeby dało się ją testować bez startu workera i bez mutowania os.environ.

    Zwraca dict gotowy do `app.conf.update(...)`. Opcjonalne knoby (prefetch,
    max_tasks/max_memory_per_child) trafiają do wyniku tylko gdy env ustawiony.
    """
    use_prefork_on_darwin = environ.get("CELERY_USE_PREFORK") == "1"
    is_darwin = system == "Darwin"
    default_pool = "threads" if (is_darwin and not use_prefork_on_darwin) else "prefork"
    pool = environ.get("CELERY_WORKER_POOL", default_pool)

    explicit = environ.get("CELERY_WORKER_CONCURRENCY")
    if explicit:
        concurrency = int(explicit)
    elif pool == "threads":
        # Dotychczasowy default deva (macOS): prefork + C-ext segfaultuje po forku.
        concurrency = 10
    else:
        percent = int(environ.get("CELERY_WORKER_CONCURRENCY_PERCENT", "75"))
        concurrency = max(1, math.floor((cpu_count or 1) * percent / 100))

    config = {"worker_pool": pool, "worker_concurrency": concurrency}

    # Opcjonalne knoby — tylko gdy jawnie ustawione (puste = default Celery).
    optional = {
        "CELERY_WORKER_PREFETCH_MULTIPLIER": "worker_prefetch_multiplier",
        "CELERY_WORKER_MAX_TASKS_PER_CHILD": "worker_max_tasks_per_child",
        "CELERY_WORKER_MAX_MEMORY_PER_CHILD": "worker_max_memory_per_child",
    }
    for env_name, conf_key in optional.items():
        value = environ.get(env_name)
        if value:
            config[conf_key] = int(value)

    return config


app = Celery("django_bpp")
app.config_from_object("django.conf:settings")
app.autodiscover_tasks(lambda: settings.INSTALLED_APPS)
app.autodiscover_tasks(lambda: [n.name for n in apps.get_app_configs()])

# Konfiguracja workera (pula, concurrency=75% rdzeni dla prefork, prefetch,
# recykling procesów) — w pełni sterowalna przez zmienne środowiskowe.
# Patrz docs/superpowers/specs/2026-06-02-single-worker-design.md.
# macOS domyślnie threads (prefork + C-ext segfaultuje po forku).
app.conf.update(
    resolve_worker_config(
        environ=os.environ,
        system=platform.system(),
        cpu_count=os.cpu_count(),
    )
)


@worker_ready.connect
def unlock_all(**kwargs):
    clear_locks(app)


@worker_ready.connect
def zlec_przeliczenia_po_aktualizacji(**kwargs):
    """Po starcie workera (czyli także po wdrożeniu nowej wersji) zleć
    przeliczenia, których algorytm się zmienił — patrz ``bpp.przeliczenia``.
    Tylko ``delay()``: start workera nie czeka na przeliczenie."""
    from bpp.tasks import zlec_zalegle_przeliczenia

    zlec_zalegle_przeliczenia.delay()


@worker_ready.connect
def initialize_rollbar(**kwargs):
    """Initialize Rollbar after Django settings are configured."""
    from bpp.rollbar_config import configure_rollbar

    configure_rollbar()
    # Keep the Celery-specific base data hook for framework identification
    rollbar.BASE_DATA_HOOK = celery_base_data_hook


@task_failure.connect
def handle_task_failure(**kw):
    # Przekaz JAWNIE exc_info z sygnalu. Bez tego report_exc_info() siega po
    # sys.exc_info(), ktore Celery potrafi juz wyczyscic w momencie emisji
    # task_failure -> do Rollbara szedl pusty/smieciowy raport albo nic
    # (Freshdesk #344: 500 importera nie pojawial sie w Rollbarze).
    #
    # pomin_sentry: Sentry/GlitchTip dostaje błędy zadań z własnej
    # CeleryIntegration (bpp.sentry_config) — zgłoszenie stąd byłoby duplikatem.
    einfo = kw.get("einfo")
    exc_info = getattr(einfo, "exc_info", None)
    capture_exception(exc_info, extra=kw, pomin_sentry=True)


#: Zadanie, którym liveops uruchamia operacje (import pracowników itd.).
ZADANIE_LIVEOPS = "liveops.runner._celery_task"


@task_prerun.connect
def ustaw_uzytkownika_operacji_liveops(sender=None, args=None, **kw):
    """Błędy operacji liveops trafiają do GlitchTipa z jej właścicielem
    (osobą, która ją uruchomiła) — bez tego zdarzenie z workera nie mówi,
    komu się wysypało. Sygnał leci wewnątrz scope izolacji, który
    ``CeleryIntegration`` otwiera dla każdego zadania."""
    if getattr(sender, "name", None) != ZADANIE_LIVEOPS or not args:
        return
    app_label, model_name, pk = args[:3]
    try:
        model = apps.get_model(app_label, model_name)
    except LookupError:
        return  # nieznany model — zadanie samo zgłosi błąd
    operacja = model.objects.filter(pk=pk).select_related("owner").first()
    if operacja is not None:
        ustaw_uzytkownika(operacja.owner)


def celery_base_data_hook(request, data):
    """Add Celery framework identifier to Rollbar data.

    Note: DJANGO_BPP_HOSTNAME is now handled globally by the payload handler
    registered in bpp.rollbar_config.
    """
    data["framework"] = "celery"


@inspect_command()
def bpp_zadania_workera(state):
    """Zadania, które ten worker wykonuje, trzyma w rezerwie albo ma
    zaplanowane (ETA/ponowienie): lista par ``[id, nazwa]``.

    Odpowiednik ``inspect().active()/reserved()/scheduled()`` bez argumentów
    zadań — tamte odsyłają pełne ``args``/``kwargs``, czyli megabajty przy
    zadaniach-porcjach analiz. Używa strażnik przebiegów w tle
    (``ewaluacja_common.przebiegi``).
    """
    # ``reserved_requests`` obejmuje także zadania aktywne.
    zadania = {(r.id, r.name) for r in state.tset(stan_workera.reserved_requests)}
    for wpis in state.consumer.timer.schedule.queue:
        try:
            zaplanowane = wpis.entry.args[0]
        except (IndexError, TypeError):
            continue  # wpis timera inny niż zadanie
        if isinstance(zaplanowane, Request):
            zadania.add((zaplanowane.id, zaplanowane.name))
    return [list(para) for para in zadania]
