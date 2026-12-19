"""Tabela stages dla tasków importera + funkcja report_progress.

Wagi w tabelach FETCH_STAGES/CREATE_STAGES sumują się do 100 i są
używane do obliczenia overall percent z (stage, sub_current, sub_total).
Najwolniejszy etap dostaje największą wagę, żeby pasek postępu
faktycznie rósł podczas najdłuższej operacji.
"""

import re

from django.utils.translation import gettext, gettext_noop

# (stage_code, label_template, weight)
# label_template może zawierać {current}/{total} dla per-item counter.
# Etykiety zapisują się w meta zadania Celery po polsku (worker nie zna języka
# oglądającego); tłumaczy je ``przetlumacz_postep`` przy wyświetlaniu.
FETCH_STAGES = [
    ("provider_fetch", gettext_noop("Pobieram dane od dostawcy..."), 10),
    ("create_session", gettext_noop("Tworzę sesję importu..."), 5),
    ("match_type_lang", gettext_noop("Dopasowuję typ publikacji i język..."), 5),
    ("match_authors", gettext_noop("Dopasowuję autorów ({current}/{total})..."), 60),
    ("prefill_zgl", gettext_noop("Wyszukuję zgłoszenia dla dyscyplin..."), 20),
]

CREATE_STAGES = [
    ("prepare", gettext_noop("Przygotowuję dane do zapisu..."), 5),
    (
        "create_record",
        gettext_noop("Tworzę rekord publikacji (autorzy, źródło, streszczenia)..."),
        75,
    ),
    ("link_pbn", gettext_noop("Powiązanie z PBN..."), 20),
]

_LICZNIK = " ({current}/{total})"


def report_progress(task, stage_code, sub_current=0, sub_total=1, *, stages):
    """Raportuj postęp do Celery z mapowania (stage, sub_current/sub_total)
    na overall percent (0-100).

    Wywołuje task.update_state(state="PROGRESS", meta={...}). Meta zawiera:
        - stage_code: identyfikator etapu (str)
        - label: tekst do wyświetlenia (z interpolowanym {current}/{total})
        - current, total: sub_current/sub_total (0/0 gdy etap bez counter)
        - counter_display: "M/N" lub "" gdy total <= 1
        - progress: overall percent (0-100, int)
    """
    completed_weight = 0
    found = None
    for code, label_template, weight in stages:
        if code == stage_code:
            found = (code, label_template, weight)
            break
        completed_weight += weight

    if found is None:
        raise ValueError(f"Unknown stage: {stage_code}")

    _, label_template, weight = found

    if sub_total > 1:
        stage_fraction = sub_current / sub_total
        counter_display = f"{sub_current}/{sub_total}"
        label = label_template.format(current=sub_current, total=sub_total)
    else:
        stage_fraction = 0
        counter_display = ""
        label = label_template.replace(_LICZNIK, "")

    progress = int(completed_weight + weight * stage_fraction)

    task.update_state(
        state="PROGRESS",
        meta={
            "stage_code": stage_code,
            "label": label,
            "current": sub_current,
            "total": sub_total if sub_total > 1 else 0,
            "counter_display": counter_display,
            "progress": progress,
        },
    )


class ProviderReturnedNothing(Exception):
    """Provider zwrócił None - identyfikator nie został rozpoznany
    lub nie ma takiej publikacji w bazie dostawcy.
    """


# Komunikaty błędów zapisywane na sesji (``last_error_message``) po polsku —
# zadanie w tle nie zna języka oglądającego. Wzory są zarazem msgid-ami:
# ``przetlumacz_komunikat`` rozpoznaje zapisany tekst i tłumaczy go przy
# wyświetlaniu.
BLAD_PRZEKROCZONY_CZAS = gettext_noop(
    "Problem aplikacji: zadanie w tle trwało zbyt długo i zostało "
    "przerwane. Spróbuj ponownie; jeśli to się powtórzy, zgłoś problem."
)
BLAD_BRAK_DANYCH = gettext_noop(
    "Problem dostawcy: nie udało się pobrać danych. "
    "Sprawdź poprawność identyfikatora i spróbuj ponownie."
)
BLAD_TIMEOUT = gettext_noop(
    "Problem dostawcy: serwer nie odpowiada w wyznaczonym czasie. "
    "Spróbuj ponownie za chwilę."
)
BLAD_HTTP_STATUS = gettext_noop(
    "Problem dostawcy: serwer zwrócił błąd HTTP %(status)s. "
    "To problem po stronie dostawcy, nie aplikacji. "
    "Spróbuj ponownie później."
)
BLAD_HTTP = gettext_noop(
    "Problem dostawcy: serwer zwrócił błąd. Spróbuj ponownie za chwilę."
)
BLAD_POLACZENIE = gettext_noop(
    "Problem dostawcy: nie można połączyć się z serwerem. Spróbuj ponownie za chwilę."
)
BLAD_WALIDACJI = gettext_noop("Problem danych wejściowych: %(szczegoly)s")
BLAD_APLIKACJI_POBIERANIE = gettext_noop(
    "Problem aplikacji: wystąpił błąd podczas pobierania danych. "
    "Administrator został powiadomiony."
)
BLAD_APLIKACJI_TWORZENIE = gettext_noop(
    "Problem aplikacji: wystąpił błąd podczas tworzenia rekordu. "
    "Administrator został powiadomiony."
)
BLAD_DOSTAWCY = gettext_noop("Problem dostawcy: %(powod)s")
# Ten sam tekst zapisuje ``ImportSession.mark_stalled`` (models.py).
BLAD_ZAWIESZONA_SESJA = gettext_noop(
    "Problem: operacja trwała zbyt długo lub została przerwana. Spróbuj ponownie."
)


def user_safe_message(exc, *, task_kind):
    """Zamapuj wyjątek na user-friendly komunikat (po polsku).

    Każda wiadomość ma prefix mówiący CZYJ to problem — żeby user widział
    czy to my, dostawca czy jego dane. Prefiksy:
      - "Problem dostawcy" — błąd po stronie serwera zewnętrznego
        (HTTP 5xx, timeout, brak publikacji w bazie dostawcy).
      - "Problem danych wejściowych" — błąd walidacji (user podał coś
        niepoprawnego, np. niespełniający wymogi rekord).
      - "Problem aplikacji" — bug po naszej stronie. Admin powiadomiony
        przez monitoring błędów (globalny @task_failure.connect).

    task_kind: "fetch" lub "create" — wpływa na fallback message.

    Komunikat jest zawsze po polsku (zapisuje się w bazie); tłumaczy go
    przy wyświetlaniu ``przetlumacz_komunikat``.
    """
    import requests
    from celery.exceptions import SoftTimeLimitExceeded
    from django.core.exceptions import ValidationError

    if isinstance(exc, SoftTimeLimitExceeded):
        return BLAD_PRZEKROCZONY_CZAS

    if isinstance(exc, ProviderReturnedNothing):
        return BLAD_BRAK_DANYCH

    if isinstance(exc, requests.exceptions.Timeout):
        return BLAD_TIMEOUT

    if isinstance(exc, requests.exceptions.HTTPError):
        status = _http_status_from_exc(exc)
        if status:
            return BLAD_HTTP_STATUS % {"status": status}
        return BLAD_HTTP

    if isinstance(exc, requests.exceptions.ConnectionError):
        return BLAD_POLACZENIE

    if isinstance(exc, ValidationError):
        messages = getattr(exc, "messages", None) or [str(exc)]
        return BLAD_WALIDACJI % {"szczegoly": " ".join(messages)}

    if task_kind == "fetch":
        return BLAD_APLIKACJI_POBIERANIE
    return BLAD_APLIKACJI_TWORZENIE


def przetlumacz_postep(info):
    """Meta postępu zadania z etykietą w bieżącym języku interfejsu.

    Etykietę składamy na nowo z przetłumaczonego wzoru etapu
    (``stage_code``); nieznany etap zostawia etykietę bez zmian.
    """
    if not isinstance(info, dict):
        return info
    wzor = next(
        (
            etykieta
            for kod, etykieta, _waga in FETCH_STAGES + CREATE_STAGES
            if kod == info.get("stage_code")
        ),
        None,
    )
    if wzor is None:
        return info
    info = dict(info)
    przetlumaczony = gettext(wzor)
    if info.get("total"):
        info["label"] = przetlumaczony.format(
            current=info.get("current", 0), total=info["total"]
        )
    else:
        info["label"] = przetlumaczony.replace(_LICZNIK, "")
    return info


def _wzory_komunikatow():
    """Wszystkie wzory komunikatów, które ``przetlumacz_komunikat`` rozpoznaje.

    Kolejność ma znaczenie: wzory stałe i szczegółowe przed ogólnymi
    (``Problem dostawcy: %(powod)s`` pasuje do każdego problemu dostawcy).
    """
    from . import bledy_polaczenia, wiele_doi

    return (
        BLAD_PRZEKROCZONY_CZAS,
        BLAD_BRAK_DANYCH,
        BLAD_TIMEOUT,
        BLAD_HTTP_STATUS,
        BLAD_HTTP,
        BLAD_POLACZENIE,
        BLAD_APLIKACJI_POBIERANIE,
        BLAD_APLIKACJI_TWORZENIE,
        BLAD_ZAWIESZONA_SESJA,
        *bledy_polaczenia.WZORY,
        *wiele_doi.KOMUNIKATY,
        BLAD_WALIDACJI,
        BLAD_DOSTAWCY,
    )


_POLE_WZORU = re.compile(r"%\\\((\w+)\\\)s")


def _wyrazenie(wzor):
    """Wyrażenie regularne pasujące do tekstu złożonego ze wzoru."""
    return re.compile(
        _POLE_WZORU.sub(lambda m: f"(?P<{m.group(1)}>.+?)", re.escape(wzor)) + r"\Z",
        re.DOTALL,
    )


def przetlumacz_komunikat(tekst):
    """Zapisany po polsku komunikat (np. ``last_error_message``) w bieżącym
    języku interfejsu.

    Rozpoznaje teksty złożone z wzorów (``_wzory_komunikatow``) i składa je
    na nowo z przetłumaczonego wzoru; wartości wstawione do wzoru (nazwa
    źródła, treść z dostawcy) zostają bez zmian. Tekst nierozpoznany (np.
    przycięty do długości pola albo z innego miejsca) wraca bez zmian.
    """
    if not tekst:
        return tekst
    for wzor in _wzory_komunikatow():
        if "%(" not in wzor:
            if tekst == wzor:
                return gettext(wzor)
            continue
        dopasowanie = _wyrazenie(wzor).match(tekst)
        if dopasowanie:
            return gettext(wzor) % dopasowanie.groupdict()
    return tekst


def _http_status_from_exc(exc):
    """Wyciągnij status code z requests.HTTPError jeśli jest dostępny.

    raise_for_status() zachowuje response na exception; ręczny raise z
    inną sygnaturą może nie mieć. Bezpieczna ekstrakcja zwraca None gdy
    nie ma response albo nie ma status_code.
    """
    response = getattr(exc, "response", None)
    if response is None:
        return None
    return getattr(response, "status_code", None)
