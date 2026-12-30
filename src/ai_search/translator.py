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

from ai_search import (
    backends,
    dokumentacja,
    prompts,
    schema_export,
    slowniki,
    wskazowki,
)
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
    #: Tylko w czacie: pytanie modelu do użytkownika i podpowiedziane odpowiedzi.
    dopytanie: str = ""
    opcje: list = field(default_factory=list)
    #: Tylko w czacie: powód odmowy, gdy wiadomość jest wulgarna lub nie na temat.
    naduzycie: str = ""
    #: Tylko w czacie: treść zgłoszenia do pomocy BPP, do zatwierdzenia.
    zgloszenie: str = ""
    #: Tylko w czacie: osoba, której nie da się wskazać bez użytkownika
    #: (``ai_search.osoby.Wybor``).
    wybor_osoby: object | None = None
    #: Odpowiedź na pytanie o obsługę BPP (``ai_search.wskazowki.Wskazowka``).
    wskazowka: object | None = None
    #: Każda odpowiedź modelu z tokenami i powodem odrzucenia — do dziennika.
    odpowiedzi: list = field(default_factory=list)


class AwariaTlumaczenia(Exception):
    """Wyjątek w trakcie tłumaczenia. ``result`` niesie to, co zdążyło się
    wydarzyć — wcześniejsze, już opłacone próby muszą trafić do dziennika."""

    def __init__(self, result, przyczyna):
        super().__init__(type(przyczyna).__name__)
        self.result = result


#: Dopisek dla modelu, gdy w dokumentacji nie było odpowiedzi.
BEZ_DOKUMENTACJI = (
    "W dokumentacji BPP nie znaleziono odpowiedzi (pomoc=null). Odpowiedz "
    "w `wskazowka` tym, co wynika ze STRON BPP i SŁOWNICZKA, albo napisz w `error`, "
    "że tego nie wiesz."
)
BLAD_UCIETA = (
    "Model AI nie dokończył odpowiedzi. Zadaj pytanie krócej albo podziel je na części."
)
BLAD_POMOCY = "Nie znalazłem odpowiedzi na to pytanie w dokumentacji BPP."


def validate_query(query: str, model_key: str, uczelnia=None):
    """Weryfikuje zapytanie od modelu, zanim zobaczy je użytkownik.

    Parsuje je i sprawdza tym samym schematem, co edytor zapytań (nieznane
    pola, typy), a potem próbnie wykonuje z limitem czasu — część błędów
    wychodzi dopiero w bazie. Zwraca ``(None, None)`` albo
    ``(komunikat, {line, column, mark})``."""
    if len(query) > MAX_QUERY_LENGTH:
        return f"Zapytanie jest za długie (limit {MAX_QUERY_LENGTH} znaków).", None
    try:
        wynik = wykonaj_zapytanie(model_key, query, uczelnia)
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


def _call_model(
    system, messages, postep=None, format=backends.DSLQuery
) -> backends.LLMResult:
    """Pojedyncze wywołanie modelu (wydzielone dla testowalności).

    Deleguje do backendu wybranego przez ``settings.BPP_AI_BACKEND``."""
    return backends.get_backend().call(system, messages, postep, format)


def _accumulate(total: dict, part: dict):
    for k, v in part.items():
        total[k] = total.get(k, 0) + v


def do_sprawdzenia(parsed) -> tuple[str, str] | None:
    """(model danych, zapytanie) z odpowiedzi modelu: samo zapytanie, warunek
    w parametrach funkcji albo warunek wskazówki. ``None``, gdy żadnego nie ma.

    Pominięty model danych to rekord: gdy zapytanie jest o autorów, nie
    przejdzie kontroli pól i wróci do poprawy."""
    if (parsed.query or "").strip():
        return parsed.model or MODEL_REKORD, parsed.query
    if parsed.funkcja is not None:
        return parsed.funkcja.zapytanie()
    warunek = (getattr(parsed.wskazowka, "warunek", None) or "").strip()
    return (MODEL_REKORD, warunek) if warunek else None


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


def translate(
    pytanie: str, budget_check=None, postep=None, uczelnia=None, czat=None
) -> TranslationResult:
    """NL (polski) -> DjangoQL. Model językowy sam wybiera, czy szukać prac,
    czy autorów (``TranslationResult.model``). Waliduje i, przy błędzie
    składni, zwraca do modelu konkretny komunikat DjangoQL (linia/kolumna)
    i ponawia — bounded.

    Model może też najpierw poprosić o sprawdzenie nazw w słownikach BPP
    (``ai_search.slowniki``), w granicach ``uczelnia``.

    ``budget_check`` (opcjonalnie) to callable, który dostaje tokeny zużyte
    dotąd przez to pytanie (``result.usage``) i zwraca
    obiekt z atrybutami ``.ok``/``.reason`` (np. ``budget.check_budget``).
    Jest sprawdzany na POCZĄTKU każdej iteracji pętli — także przed każdym
    retry — żeby budżet wyczerpany W TRAKCIE bounded-retry przerwał dalsze
    (płatne) wywołania modelu.

    ``postep`` (``ai_search.postep.Postep``) dostaje kolejne etapy pracy.

    ``czat`` (``ai_search.czat.Kontekst``): ``pytanie`` jest częścią rozmowy, więc
    model może też dopytać i poprosić o wskazanie osoby.

    Wyjątek (sieć, SDK) wychodzi jako ``AwariaTlumaczenia``."""
    result = TranslationResult()
    try:
        _tlumacz(result, pytanie, budget_check, postep or Postep(), uczelnia, czat)
    except Exception as exc:
        raise AwariaTlumaczenia(result, exc) from exc
    return result


def _zapytaj(result, system, content, postep, format, powod=None):
    """Jedno wywołanie modelu, dopisane do dziennika i zużycia w ``result``."""
    result.attempts += 1
    postep.proba(powod=powod)
    odpowiedz = _call_model(
        system, [{"role": "user", "content": content}], postep, format
    )
    postep.koniec_odpowiedzi(odpowiedz.usage, odpowiedz.raw)
    _accumulate(result.usage, odpowiedz.usage)
    result.odpowiedzi.append({"odpowiedz": odpowiedz.raw, "tokeny": odpowiedz.usage})
    if odpowiedz.nieczytelna or odpowiedz.stop_reason in backends.UCIETA:
        # Dla ``zglaszanie``: to nie odmowa modelu, tylko zepsuta odpowiedź.
        result.odpowiedzi[-1]["nieczytelna"] = True
    return odpowiedz


def _brak_budzetu(result, budget_check) -> bool:
    """Limit kosztów sprawdzany przed każdym wywołaniem modelu."""
    status = budget_check(result.usage) if budget_check is not None else None
    if status is None or status.ok:
        return False
    result.budget_blocked = True
    result.error = status.reason
    # Ponowienie było zapowiedziane, ale to wywołanie się nie odbędzie.
    result.retried = False
    return True


def _sprawdz_nazwy(result, parsed, postep, uczelnia, czat) -> list[str] | None:
    """Szuka w BPP tego, o co prosi model; ``None``, gdy o nic nie prosi.

    Osobę, której nie da się wskazać jednoznacznie, zapisuje
    w ``result.wybor_osoby``."""
    if czat and parsed.osoby:
        postep.etap("osoby", tekst=czat.opis_osob(parsed.osoby))
        linie, result.wybor_osoby = czat.sprawdz_osoby(parsed.osoby, uczelnia)
    elif parsed.sprawdz:
        prosby = parsed.sprawdz[: slowniki.MAKS_NAZW]
        postep.etap("slowniki", tekst=slowniki.opis_prosby(prosby))
        linie = slowniki.sprawdz(prosby, uczelnia)
    else:
        return None
    result.odpowiedzi[-1]["sprawdzono"] = linie
    return linie


def _odpowiada_slowami(result, parsed, czat) -> bool:
    """Tylko w czacie model może odmówić z powodu nadużycia, przygotować
    zgłoszenie albo dopytać."""
    if not czat:
        return False
    if parsed.naduzycie:
        result.naduzycie = parsed.naduzycie
    elif (parsed.zgloszenie or "").strip():
        result.zgloszenie = parsed.zgloszenie.strip()
    elif (parsed.dopytaj or "").strip():
        result.dopytanie, result.opcje = parsed.dopytaj.strip(), parsed.opcje or []
    else:
        return False
    return True


def _odpowiedz_z_dokumentacji(result, prosba, pytanie, budget_check, postep) -> bool:
    """Szuka w dokumentacji i pyta model o odpowiedź z samych fragmentów.

    Osobne, małe wywołanie: bez opisu bazy, a model może zwrócić tylko tekst
    porady i numery fragmentów. ``False``: dokumentacja nie odpowiada na pytanie
    (``True`` także wtedy, gdy skończył się limit kosztów)."""
    fragmenty = dokumentacja.fragmenty_dla_modelu(prosba.hasla, prosba.strony or ())
    if not fragmenty:
        return False
    postep.etap("pomoc", tekst=", ".join(dict.fromkeys(f.tytul for f in fragmenty)))
    poprawiano = result.retried
    if _brak_budzetu(result, budget_check):
        # To nie jest odwołana poprawka zapytania: jeśli była, to się odbyła.
        result.retried = poprawiano
        return True
    odpowiedz = _zapytaj(
        result,
        [{"type": "text", "text": dokumentacja.INSTRUKCJA}],
        dokumentacja.tresc_dla_modelu(pytanie, fragmenty),
        postep,
        dokumentacja.Porada,
    )
    result.odpowiedzi[-1]["dokumentacja"] = [f.adres for f in fragmenty]
    # Urwana albo nieczytelna porada to koniec, a nie „dokumentacja milczy”:
    # inaczej szłoby jeszcze jedno, pełne i płatne wywołanie.
    if blad := _bez_odpowiedzi(result, odpowiedz):
        result.error = blad
        return True
    porada = odpowiedz.parsed
    tekst = wskazowki.czysty_tekst(porada.tekst)
    if not tekst:
        return False
    result.wskazowka = wskazowki.Wskazowka(
        tekst=tekst, zrodla=dokumentacja.zrodla(fragmenty, porada.zrodla)
    )
    return True


def _przyjmij(result, parsed, uczelnia) -> tuple[str | None, dict | None]:
    """Zapisuje w ``result`` zapytanie, stronę BPP, wskazówkę albo odmowę.

    Zwraca błąd zapytania i jego miejsce, gdy model ma je poprawić. Zapytanie
    wygrywa ze wskazówką: wskazówka nie zastępuje wyników."""
    zapytanie = do_sprawdzenia(parsed)
    wskazowka = (
        wskazowki.z_modelu(parsed.wskazowka) if parsed.wskazowka is not None else None
    )
    # Sam warunek bez tekstu to nie wskazówka: nie byłoby czego pokazać.
    bez_wynikow = not (parsed.query or "").strip() and parsed.funkcja is None
    if bez_wynikow and wskazowka is None:
        result.error = parsed.error or "Nie można wyrazić pytania w DSL."
        return None, None
    if zapytanie is not None:
        model_zapytania, tresc = zapytanie
        err, loc = validate_query(tresc, model_zapytania, uczelnia)
        if err is not None:
            return err, loc
    if (parsed.query or "").strip():
        result.model, result.query = zapytanie
    elif parsed.funkcja is not None:
        result.funkcja = parsed.funkcja
    else:
        result.wskazowka = wskazowka
    return None, None


def _bez_odpowiedzi(result, odpowiedz) -> str | None:
    """Komunikat, gdy model odmówił albo odpowiedzi nie da się odczytać."""
    if odpowiedz.stop_reason == "refusal":
        return "Model odmówił odpowiedzi na to pytanie."
    if "nieczytelna" not in result.odpowiedzi[-1]:
        return None
    if odpowiedz.stop_reason in backends.UCIETA:
        return BLAD_UCIETA
    return backends.BLAD_FORMATU


@dataclass
class _Stan:
    """Co już ustalono w rozmowie z modelem i ile prób zostało."""

    pytanie: str
    poprawki: int
    #: Samo pytanie użytkownika, bez przebiegu rozmowy: tyle dostaje wywołanie
    #: z fragmentami dokumentacji.
    wiadomosc: str = ""
    sprawdzenia: int = slowniki.MAKS_RUND
    #: W dokumentacji szukamy raz na pytanie.
    pomoc: bool = True
    znalezione: list[str] = field(default_factory=list)
    dopisek: str = ""

    def tresc(self) -> str:
        """Pytanie z tym, co dotąd ustalono: nic nie ginie między próbami."""
        calosc = slowniki.dopisz_wyniki(
            self.pytanie, self.znalezione, ostatnia=not self.sprawdzenia
        )
        return f"{calosc}\n\n{self.dopisek}" if self.dopisek else calosc


def _prosi_o_dokumentacje(parsed) -> bool:
    """Dokumentacja jest na końcu kolejki: zapytanie, strona BPP, sprawdzenie
    nazw i oznaczenie nadużycia z tej samej odpowiedzi mają pierwszeństwo."""
    return parsed.pomoc is not None and not (
        (parsed.query or "").strip()
        or parsed.funkcja is not None
        or parsed.sprawdz
        or getattr(parsed, "osoby", None)
        or getattr(parsed, "naduzycie", None)
    )


def _siega_do_dokumentacji(result, prosba, stan, budget_check, postep) -> bool:
    """Zwraca True, gdy to koniec: jest odpowiedź albo błąd."""
    if not stan.pomoc:
        result.error = BLAD_POMOCY
        return True
    stan.pomoc = False
    pytanie = stan.wiadomosc or stan.pytanie
    if _odpowiedz_z_dokumentacji(result, prosba, pytanie, budget_check, postep):
        return True
    stan.dopisek = BEZ_DOKUMENTACJI
    return False


def _dostaje_nazwy(result, parsed, stan, postep, uczelnia, czat) -> bool:
    """Zwraca True, gdy model dostał nazwy z bazy i ma odpowiedzieć jeszcze raz."""
    if not stan.sprawdzenia:
        return False
    linie = _sprawdz_nazwy(result, parsed, postep, uczelnia, czat)
    if linie is None:
        return False
    stan.sprawdzenia -= 1
    stan.znalezione += linie
    return result.wybor_osoby is None


def _do_poprawy(result, parsed, stan, err, loc) -> str | None:
    """Treść z informacją o błędzie zapytania albo None, gdy prób już nie ma."""
    result.odpowiedzi[-1]["odrzucono"] = err
    result.error = err
    if not stan.poprawki:
        return None
    stan.poprawki -= 1
    result.retried = True
    return tresc_poprawki(stan.tresc(), *do_sprawdzenia(parsed), err, loc)


def _tlumacz(result, pytanie, budget_check, postep, uczelnia, czat):
    """Rozmowa z modelem; uzupełnia ``result``.

    Każda odpowiedź to prośba o sprawdzenie nazw albo o dokumentację, zapytanie
    do kontroli, wskazówka albo odmowa. Sprawdzenia i poprawki mają osobne
    limity."""
    system = prompts.build_system(
        schema_export.schema_for_llm(), czat.opis_dla_modelu() if czat else ""
    )
    format = czat.format if czat else backends.DSLQuery
    # cap 2 per spec (domyślnie 1, ale niezależnie od ustawienia max. 2 retry)
    stan = _Stan(
        pytanie,
        poprawki=max(0, min(settings.BPP_AI_MAX_RETRIES, 2)),
        wiadomosc=czat.wiadomosc if czat else "",
    )
    content = pytanie

    while content is not None:
        if _brak_budzetu(result, budget_check):
            return
        odpowiedz = _zapytaj(result, system, content, postep, format, result.error)
        result.error = None
        parsed = odpowiedz.parsed

        if blad := _bez_odpowiedzi(result, odpowiedz):
            result.error = blad
            return

        if _prosi_o_dokumentacje(parsed):
            if _siega_do_dokumentacji(result, parsed.pomoc, stan, budget_check, postep):
                return
            content = stan.tresc()
            continue

        if _dostaje_nazwy(result, parsed, stan, postep, uczelnia, czat):
            content = stan.tresc()
            continue
        if result.wybor_osoby or _odpowiada_slowami(result, parsed, czat):
            return

        postep.etap("sprawdzanie")
        err, loc = _przyjmij(result, parsed, uczelnia)
        if err is None:
            return
        # Błąd składni — feedback do modelu i ponowienie, póki są próby.
        content = _do_poprawy(result, parsed, stan, err, loc)
