"""Tłumacz pytań w języku polskim na zapytania DjangoQL (LLM + walidacja).

Wywołuje model przez ``ai_search.backends.get_backend()`` (patrz
``backends.py``) — waliduje zwrócone zapytanie realnym parserem DjangoQL
(schemat edytora zapytań + próbne wykonanie) i — jeśli składnia jest zła — ponawia
próbę, przekazując modelowi dokładny komunikat błędu (linia/kolumna),
maksymalnie ``min(settings.BPP_AI_MAX_RETRIES, 2)`` razy — twardy limit 2
ponowień, niezależnie od ustawienia.
"""

import logging
from dataclasses import dataclass, field

from django.conf import settings
from django.core.exceptions import FieldDoesNotExist, FieldError, ValidationError
from django.db import DatabaseError, OperationalError

from ai_search import backends, prompts, schema_export
from ai_search.funkcje import Parametry
from ai_search.postep import Postep
from bpp.djangoql_errors import format_error_text
from bpp.util.statement_timeout import statement_timeout
from bpp.views.zapytanie import MODEL_REKORD, wykonaj_zapytanie

logger = logging.getLogger(__name__)

#: Dłuższe „zapytanie” to śmieci od modelu, nie wyszukiwanie.
MAX_QUERY_LENGTH = 2000
#: Limit próbnego wykonania; taki sam jak w ``/api/v1/zapytanie/``.
TRIAL_TIMEOUT_MS = 8000


@dataclass
class TranslationResult:
    query: str | None = None
    #: Model danych wybrany do ``query`` (klucz ``bpp.views.zapytanie.MODELS``).
    model: str = ""
    #: Wybrana strona BPP z parametrami (``ai_search.funkcje``), jeszcze
    #: niesprawdzonymi: nazwę jednostki i dostęp sprawdza ``funkcje.otworz``.
    funkcja: Parametry | None = None
    error: str | None = None
    usage: dict = field(default_factory=dict)
    attempts: int = 0
    retried: bool = False
    budget_blocked: bool = False
    #: Każda odpowiedź modelu z tokenami i powodem odrzucenia — do dziennika.
    odpowiedzi: list = field(default_factory=list)


class AwariaTlumaczenia(Exception):
    """Wyjątek w trakcie tłumaczenia. ``result`` niesie to, co zdążyło się
    wydarzyć — wcześniejsze, już opłacone próby muszą trafić do dziennika."""

    def __init__(self, result, przyczyna):
        super().__init__(type(przyczyna).__name__)
        self.result = result


def validate_query(query: str, model_key: str):
    """Weryfikuje zapytanie od modelu, zanim zobaczy je użytkownik.

    Parsuje je i sprawdza tym samym schematem, co edytor zapytań (nieznane
    pola, typy), a potem próbnie wykonuje z limitem czasu — część błędów
    wychodzi dopiero w bazie. Zwraca ``(None, None)`` albo
    ``(komunikat, {line, column, mark})``."""
    if len(query) > MAX_QUERY_LENGTH:
        return f"Zapytanie jest za długie (limit {MAX_QUERY_LENGTH} znaków).", None
    try:
        wynik = wykonaj_zapytanie(model_key, query)
        if wynik.error:
            return wynik.error, wynik.error_location
        with statement_timeout(TRIAL_TIMEOUT_MS):
            wynik.queryset.exists()
    except OperationalError:
        return "Zapytanie trwa za długo — uprość je.", None
    except (
        DatabaseError,
        FieldDoesNotExist,
        FieldError,
        ValidationError,
        ValueError,
    ) as exc:
        logger.warning("Zapytanie AI pada przy wykonaniu: %r", query, exc_info=True)
        return f"Zapytania nie da się wykonać: {format_error_text(exc)}", None
    return None, None


def _call_model(system, messages, postep=None) -> backends.LLMResult:
    """Pojedyncze wywołanie modelu (wydzielone dla testowalności).

    Deleguje do backendu wybranego przez ``settings.BPP_AI_BACKEND``."""
    return backends.get_backend().call(system, messages, postep)


def _accumulate(total: dict, part: dict):
    for k, v in part.items():
        total[k] = total.get(k, 0) + v


def do_sprawdzenia(parsed) -> tuple[str, str] | None:
    """(model danych, zapytanie) z odpowiedzi modelu: samo zapytanie albo
    warunek w parametrach funkcji. ``None``, gdy żadnego nie ma.

    Pominięty model danych to rekord: gdy zapytanie jest o autorów, nie
    przejdzie kontroli pól i wróci do poprawy."""
    if (parsed.query or "").strip():
        return parsed.model or MODEL_REKORD, parsed.query
    return parsed.funkcja.zapytanie() if parsed.funkcja is not None else None


def tresc_poprawki(
    pytanie: str, model_key: str, query: str, err: str, loc: dict | None
) -> str:
    """Wiadomość zwrotna do modelu po błędzie składni jego zapytania."""
    where = ""
    if loc and loc.get("line"):
        where = f" (linia {loc['line']}, kolumna {loc['column']})"
    return (
        f"{pytanie}\n\nPoprzednie zapytanie `{query}` "
        f"(model={model_key}) zwróciło błąd DjangoQL: {err}{where}. "
        f"Skoryguj je i zwróć pełną, poprawną odpowiedź."
    )


def translate(pytanie: str, budget_check=None, postep=None) -> TranslationResult:
    """NL (polski) -> DjangoQL. Model językowy sam wybiera, czy szukać prac,
    czy autorów (``TranslationResult.model``). Waliduje i, przy błędzie
    składni, zwraca do modelu konkretny komunikat DjangoQL (linia/kolumna)
    i ponawia — bounded.

    ``budget_check`` (opcjonalnie) to callable bez argumentów zwracający
    obiekt z atrybutami ``.ok``/``.reason`` (np. ``budget.check_budget``).
    Jest sprawdzany na POCZĄTKU każdej iteracji pętli — także przed każdym
    retry — żeby budżet wyczerpany W TRAKCIE bounded-retry przerwał dalsze
    (płatne) wywołania modelu.

    ``postep`` (``ai_search.postep.Postep``) dostaje kolejne etapy pracy.

    Wyjątek (sieć, SDK) wychodzi jako ``AwariaTlumaczenia``."""
    result = TranslationResult()
    try:
        _tlumacz(result, pytanie, budget_check, postep or Postep())
    except Exception as exc:
        raise AwariaTlumaczenia(result, exc) from exc
    return result


def _tlumacz(result, pytanie, budget_check, postep):
    """Pętla prób; uzupełnia ``result``."""
    system = prompts.build_system(schema_export.schema_for_llm())
    # cap 2 per spec (domyślnie 1, ale niezależnie od ustawienia max. 2 retry)
    max_retries = min(settings.BPP_AI_MAX_RETRIES, 2)
    total_usage: dict = {}
    content = pytanie

    for attempt in range(max_retries + 1):
        if budget_check is not None:
            status = budget_check()
            if not status.ok:
                result.budget_blocked = True
                result.error = status.reason
                result.query = None
                # Blok następuje PRZED wykonaniem tej iteracji — jeśli został
                # ustawiony przez poprzednią (udaną) iterację, nie jest już
                # miarodajny: żadne wywołanie w TEJ iteracji się nie odbyło.
                result.retried = False
                return

        result.attempts = attempt + 1
        postep.proba(attempt, powod=result.error)
        result_obj = _call_model(system, [{"role": "user", "content": content}], postep)
        postep.koniec_odpowiedzi(result_obj.usage, result_obj.raw)
        postep.etap("sprawdzanie")
        _accumulate(total_usage, result_obj.usage)
        result.usage = total_usage
        wpis = {"odpowiedz": result_obj.raw, "tokeny": result_obj.usage}
        result.odpowiedzi.append(wpis)

        if result_obj.stop_reason == "refusal":
            result.query = None
            result.error = "Model odmówił odpowiedzi na to pytanie."
            return

        parsed = result_obj.parsed
        zapytanie = do_sprawdzenia(parsed)
        if zapytanie is None and parsed.funkcja is None:
            result.query = None
            result.error = parsed.error or "Nie można wyrazić pytania w DSL."
            return

        err = loc = None
        if zapytanie is not None:
            model_zapytania, tresc = zapytanie
            err, loc = validate_query(tresc, model_zapytania)
        if err is None:
            if (parsed.query or "").strip():
                result.model, result.query = zapytanie
            else:
                result.funkcja = parsed.funkcja
            result.error = None
            return

        wpis["odrzucono"] = err
        # Błąd składni — przygotuj feedback do modelu i ponów (jeśli
        # został budżet prób).
        result.query = None
        result.error = err
        if attempt < max_retries:
            result.retried = True
            content = tresc_poprawki(pytanie, model_zapytania, tresc, err, loc)
