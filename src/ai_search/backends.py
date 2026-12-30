"""Backendy LLM dla tłumacza pytań PL -> DjangoQL.

Cztery backendy za wspólnym kontraktem
``call(system, messages, postep=None, format=DSLQuery) -> LLMResult``:

- ``MistralBackend`` — domyślny: płatny model firmy Mistral (Francja) przez
  jej API zgodne z OpenAI, domyślnie z serwera w Unii Europejskiej.
- ``DeepSeekBackend`` — najtańszy płatny model, serwery w Chinach.
- ``AnthropicBackend`` — natywny SDK ``anthropic``, ``messages.parse`` ze
  structured output (``DSLQuery``), prompt caching (bloki ``system`` z
  ``cache_control``), thinking wyłączony. Płatny.
- ``OpenAICompatibleBackend`` — SDK ``openai`` wskazany na dowolny serwer
  zgodny z OpenAI Chat Completions API: lokalny (Ollama, llama.cpp, vLLM,
  LM Studio, LocalAI) albo w chmurze. Spłaszcza bloki ``system`` do zwykłego
  stringa (te serwery nie znają ``cache_control``) i prosi o JSON zgodny ze
  schematem ``DSLQuery`` przez ``response_format={"type": "json_schema", ...}``.

O tym, czy backend kosztuje, decyduje ``ai_search.pricing``, nie jego nazwa.

``system`` w każdym przypadku to lista bloków anthropic
(``[{"type": "text", "text": ..., "cache_control": {...}}]``), a ``messages``
to ``[{"role": "user", "content": str}]`` — kontrakt ustalony przez
dotychczasowe wywołanie w ``translator.py``.

Gdy ktoś patrzy na postęp (``ai_search.postep.Postep``), odpowiedź jest
odbierana strumieniowo, żeby licznik tokenów rósł na żywo. Treść żądania i wynik
są takie same.

``format`` to klasa odpowiedzi: ``DSLQuery`` dla formularza,
``ai_search.czat.OdpowiedzCzatu`` dla czatu.
"""

import hashlib
import json
import logging
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Literal, Union

import anthropic
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from pydantic import BaseModel, ConfigDict, ValidationError

from ai_search import ustawienia
from ai_search.funkcje import FUNKCJE, wszystkie_pola_wymagane
from ai_search.slowniki import Sprawdzenie
from ai_search.wskazowki import ProsbaOPomoc, WskazowkaModelu
from bpp.views.zapytanie import MODELS

logger = logging.getLogger(__name__)


class DSLQuery(BaseModel):
    """Ustrukturyzowana odpowiedź modelu (``output_format`` / JSON schema)."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=wszystkie_pola_wymagane)
    # Pominięte pole = null: modele bez JSON schema opuszczają puste pola.
    #: Nazwy do sprawdzenia przed odpowiedzią. Pierwsze, bo model pisze pola po
    #: kolei i najpierw ma zdecydować, czy zna nazwę.
    sprawdz: list[Sprawdzenie] | None = None
    #: Pytanie o obsługę BPP: czego szukać w dokumentacji (``ai_search.dokumentacja``).
    pomoc: ProsbaOPomoc | None = None
    #: Pytanie o obsługę BPP: gotowa odpowiedź (``ai_search.wskazowki``).
    wskazowka: WskazowkaModelu | None = None
    #: Od czego zaczyna się ``query``: lista prac czy lista osób. Przed ``query``,
    #: bo model pisze pola po kolei i najpierw ma wybrać.
    model: Literal[tuple(MODELS)] | None = None
    query: str | None = None
    error: str | None = None
    #: Gotowa strona BPP zamiast zapytania.
    funkcja: Union[tuple(f.parametry for f in FUNKCJE.values())] | None = None  # noqa: UP007

    @classmethod
    def blad_formatu(cls) -> "DSLQuery":
        """Odpowiedź w miejsce takiej, której nie dało się odczytać."""
        return cls(error=BLAD_FORMATU)


#: Odpowiedź modelu nie była poprawnym JSON-em albo została ucięta.
BLAD_FORMATU = "Model AI zwrócił odpowiedź, której nie da się odczytać."
#: Powody zakończenia, które znaczą „zabrakło miejsca na odpowiedź”.
UCIETA = frozenset({"length", "max_tokens"})
#: Limit długości odpowiedzi. Wskazówka i kilka nazw do sprawdzenia mieszczą się
#: z zapasem; zapytanie zajmuje zwykle 100–200 tokenów.
MAKS_TOKENOW = 1000


#: Kształt odpowiedzi dla modeli, które nie przyjmują JSON schema. Przykład
#: wziął się z pomiaru: DeepSeek pomijał warunki, których funkcja nie zna.
OPIS_JSON = (
    'Odpowiedz obiektem JSON: {"sprawdz": [{"slownik": string, '
    '"nazwa": string}]|null, "pomoc": {"strony": [string]|null, '
    '"hasla": string}|null, "wskazowka": {"tekst": string, '
    '"strony": [string]|null, "warunek": string|null}|null, '
    '"model": "rekord"|"autor"|null, '
    '"query": string|null, "error": string|null, "funkcja": object|null}.\n'
    '"ranking autorów, którzy nie mają ORCID" -> {"model": null, '
    '"query": null, "error": '
    '"Ranking autorów nie umie wybrać tylko autorów bez ORCID.", '
    '"funkcja": null}'
)


@dataclass
class LLMResult:
    """Znormalizowany wynik wywołania modelu, niezależny od backendu."""

    parsed: DSLQuery
    usage: dict = field(default_factory=dict)
    stop_reason: str | None = None
    #: Dosłowna odpowiedź modelu — do dziennika.
    raw: str = ""
    #: Odpowiedzi nie dało się odczytać (zły JSON, ucięta); ``parsed`` to
    #: wtedy ``format.blad_formatu()``.
    nieczytelna: bool = False


BEZ_PARAMETRU_THINKING = frozenset({"claude-sonnet-5-6"})


class AnthropicBackend:
    """Natywny SDK ``anthropic`` — structured output, prompt caching."""

    def _client(self) -> anthropic.Anthropic:
        # ``BPP_AI_API_KEY`` jako jednolite ustawienie klucza (spójne z
        # OpenAICompatibleBackend i z ai_search.config); puste -> None ->
        # SDK sięga do zmiennej środowiskowej ANTHROPIC_API_KEY.
        return anthropic.Anthropic(
            api_key=ustawienia.biezace().api_key or None,
            timeout=settings.BPP_AI_LLM_TIMEOUT,
        )

    def _extract_usage(self, resp) -> dict:
        u = resp.usage
        return {
            "input_tokens": getattr(u, "input_tokens", 0) or 0,
            "output_tokens": getattr(u, "output_tokens", 0) or 0,
            "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        }

    def _wywolaj(self, params, postep):
        wiadomosci = self._client().messages
        if postep is None or not postep.ze_skryptu:
            return wiadomosci.parse(**params)
        with wiadomosci.stream(**params) as strumien:
            for zdarzenie in strumien:
                if zdarzenie.type == "text":
                    postep.odebrano(len(zdarzenie.text), zdarzenie.text)
                elif zdarzenie.type == "thinking":
                    postep.odebrano(len(zdarzenie.thinking))
            return strumien.get_final_message()

    def call(self, system, messages, postep=None, format=DSLQuery) -> LLMResult:
        model = active_model()
        # Sonnet 5.6 odrzuca jawne wyłączenie rozumowania; domyślnie nie rozumuje.
        params = (
            {}
            if model in BEZ_PARAMETRU_THINKING
            else {"thinking": {"type": "disabled"}}
        )
        params |= {
            "model": model,
            "max_tokens": MAKS_TOKENOW,
            "system": system,
            "messages": messages,
            "output_format": format,
        }
        try:
            resp = self._wywolaj(params, postep)
        except ValidationError:
            # Odpowiedź urwana na limicie tokenów nie jest poprawnym JSON-em,
            # a SDK sprawdza ją schematem i podnosi wyjątek zamiast oddać
            # odpowiedź. Razem z nią przepada licznik tokenów tego wywołania.
            logger.warning("Model AI zwrócił odpowiedź niezgodną ze schematem.")
            return LLMResult(
                parsed=format.blad_formatu(),
                stop_reason="max_tokens",
                nieczytelna=True,
            )
        parsed = resp.parsed_output
        stop_reason = getattr(resp, "stop_reason", None)
        return LLMResult(
            parsed=parsed or format.blad_formatu(),
            usage=self._extract_usage(resp),
            stop_reason=stop_reason,
            raw=parsed.model_dump_json() if parsed else "",
            # Odmowa modelu też nie ma treści, ale to nie błąd formatu.
            nieczytelna=parsed is None and stop_reason != "refusal",
        )


class OpenAICompatibleBackend:
    """Dowolny serwer zgodny z OpenAI Chat Completions API."""

    def _client(self):
        from openai import OpenAI

        if not ustawienia.biezace().base_url:
            raise ImproperlyConfigured(
                "Backend AI ustawiony na 'openai' (BPP_AI_BACKEND), ale "
                "BPP_AI_BASE_URL jest puste — ustaw BPP_AI_BASE_URL na adres "
                "serwera zgodnego z OpenAI Chat Completions API "
                "(np. http://localhost:11434/v1 dla Ollama)."
            )
        return OpenAI(
            base_url=ustawienia.biezace().base_url,
            api_key=ustawienia.biezace().api_key or "not-needed",
            timeout=settings.BPP_AI_LLM_TIMEOUT,
        )

    def _extra_params(self, system_text: str) -> dict:
        """Parametry żądania właściwe dla danego dostawcy (nadpisują domyślne)."""
        return {}

    def _response_format(self, format=DSLQuery) -> dict:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "dsl_query",
                "schema": format.model_json_schema(),
                "strict": True,
            },
        }

    @staticmethod
    def _text(content) -> str | None:
        """Sama odpowiedź: modele rozumujące Mistrala zwracają listę części
        (osobno rozumowanie, osobno tekst), pozostałe — zwykły tekst."""
        if isinstance(content, list):
            return "".join(c["text"] for c in content if c["type"] == "text")
        return content

    @classmethod
    def _dlugosc(cls, content) -> int:
        """Liczba znaków razem z rozumowaniem (też kosztuje i trwa)."""
        if isinstance(content, list):
            return sum(
                cls._dlugosc(c.get("thinking")) + cls._dlugosc(c.get("text"))
                for c in content
            )
        return len(content or "")

    @staticmethod
    def _extract_usage(usage) -> dict:
        """``prompt_tokens`` obejmuje tokeny z cache — rozdzielamy je, bo
        cennik liczy je osobno."""
        prompt = getattr(usage, "prompt_tokens", 0) or 0
        details = getattr(usage, "prompt_tokens_details", None)
        cached = min(getattr(details, "cached_tokens", 0) or 0, prompt)
        return {
            "input_tokens": prompt - cached,
            "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
            "cache_read_tokens": cached,
            "cache_write_tokens": 0,
        }

    @staticmethod
    def _flatten_system(system) -> str:
        return "\n".join(block["text"] for block in system)

    def _wywolaj(self, params, postep) -> tuple[str | None, object, str | None]:
        """(treść, zużycie, powód zakończenia) — naraz albo ze strumienia."""
        rozmowy = self._client().chat.completions
        if postep is None or not postep.ze_skryptu:
            resp = rozmowy.create(**params)
            choice = resp.choices[0]
            return self._text(choice.message.content), resp.usage, choice.finish_reason

        tresc, usage, powod, znaki = [], None, None, 0
        with rozmowy.create(
            **params, stream=True, stream_options={"include_usage": True}
        ) as strumien:
            for kawalek in strumien:
                usage = kawalek.usage or usage
                for choice in kawalek.choices:  # ostatni kawałek ma pustą listę
                    powod = choice.finish_reason or powod
                    content = choice.delta.content
                    dlugosc, tekst = self._dlugosc(content), self._text(content) or ""
                    znaki += dlugosc
                    tresc.append(tekst)
                    postep.odebrano(dlugosc, tekst)
        if usage is None:
            # Bez liczb od serwera koszt wyszedłby zerowy i limit przestałby
            # działać. Szacujemy w górę: token to zwykle 3–4 znaki.
            logger.warning("Serwer AI nie podał liczby tokenów — koszt szacunkowy")
            wejscie = sum(len(m["content"]) for m in params["messages"])
            usage = SimpleNamespace(
                prompt_tokens=wejscie // 3, completion_tokens=znaki // 3
            )
        return "".join(tresc), usage, powod

    def _instrukcja(self, system, format) -> str:
        return self._flatten_system(system)

    def call(self, system, messages, postep=None, format=DSLQuery) -> LLMResult:
        system_text = self._instrukcja(system, format)
        user_content = messages[-1]["content"]
        params = {
            "model": active_model(),
            "max_tokens": MAKS_TOKENOW,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_content},
            ],
            "response_format": self._response_format(format),
            **self._extra_params(system_text),
        }
        raw, usage, stop_reason = self._wywolaj(params, postep)
        nieczytelna = False
        try:
            data = json.loads(raw)
            parsed = format(**data)
        except (json.JSONDecodeError, TypeError, ValidationError):
            logger.warning("Model AI zwrócił niepoprawny JSON: %r", raw)
            parsed, nieczytelna = format.blad_formatu(), True
        return LLMResult(
            parsed=parsed,
            usage=self._extract_usage(usage),
            stop_reason=stop_reason,
            raw=raw or "",
            nieczytelna=nieczytelna,
        )


class CloudBackend(OpenAICompatibleBackend):
    """Znany dostawca w chmurze: adres jest stały, wystarczy klucz API."""

    BASE_URL = ""

    def _client(self):
        from openai import OpenAI

        if not ustawienia.biezace().api_key:
            raise ImproperlyConfigured(
                f"Backend AI {active_backend_name()!r} wymaga klucza API — "
                "ustaw BPP_AI_API_KEY."
            )
        return OpenAI(
            base_url=ustawienia.biezace().base_url or self.BASE_URL,
            api_key=ustawienia.biezace().api_key,
            timeout=settings.BPP_AI_LLM_TIMEOUT,
        )


class MistralBackend(CloudBackend):
    """API firmy Mistral — do włączenia wystarczy klucz ``BPP_AI_API_KEY``."""

    # Adres europejski: tylko on gwarantuje przetwarzanie w UE. Główny
    # ``api.mistral.ai`` nie obiecuje miejsca przetwarzania.
    BASE_URL = "https://api.eu.mistral.ai/v1"

    def _extra_params(self, system_text: str) -> dict:
        # Klucz cache zależy tylko od stałej części promptu (bez pytania).
        skrot = hashlib.sha256(system_text.encode()).hexdigest()[:16]
        params = {"prompt_cache_key": f"bpp-ai-search-{skrot}"}
        if active_model().startswith("mistral-5"):
            # Rozumowania nie da się tu wyłączyć, a temperatura inna niż 1
            # jest odrzucana. Rozumowanie też zużywa max_tokens: zmierzone do
            # ok. 1900, a po przekroczeniu limitu odpowiedź jest pusta.
            params |= {
                "reasoning_effort": "low",
                "temperature": 1.0,
                "max_tokens": 4000,
            }
        elif not active_model().startswith("ministral"):  # te nie znają parametru
            # Bez rozumowania: zjadłoby miejsce na odpowiedź (``MAKS_TOKENOW``).
            params["reasoning_effort"] = "none"
        return params


class DeepSeekBackend(CloudBackend):
    """API firmy DeepSeek (Chiny) — najtańsze, dane poza UE."""

    BASE_URL = "https://api.deepseek.com"

    def _response_format(self, format=DSLQuery) -> dict:
        # Dokumentacja DeepSeeka zna tylko ``json_object``; kształt odpowiedzi
        # opisujemy w prompcie (niżej).
        return {"type": "json_object"}

    def _instrukcja(self, system, format) -> str:
        instrukcja = self._flatten_system(system)
        # Inne formaty opisują swój kształt same, w prompcie.
        return f"{instrukcja}\n{OPIS_JSON}" if format is DSLQuery else instrukcja

    def _extra_params(self, system_text: str) -> dict:
        # Rozumowanie jest domyślnie włączone i zjadłoby max_tokens.
        return {"extra_body": {"thinking": {"type": "disabled"}}}


BACKENDS = {
    "mistral": MistralBackend,
    "deepseek": DeepSeekBackend,
    "anthropic": AnthropicBackend,
    "openai": OpenAICompatibleBackend,
}

# Backend "openai" nie ma modelu domyślnego — zależy od serwera.
DEFAULT_MODELS = {
    "mistral": "mistral-5-flash",
    "deepseek": "deepseek-flash",
    "anthropic": "claude-sonnet-5",
}


def active_backend_name() -> str:
    """Nazwa backendu z ``BPP_AI_BACKEND`` (wielkość liter i spacje bez
    znaczenia, pusta = ``"mistral"``).

    To JEDYNE źródło prawdy o wyborze backendu. Nieznana wartość wraca bez
    zmian i NIE jest zastępowana innym dostawcą: ``config`` pokazuje ją jako
    błąd konfiguracji, a ``get_backend()`` podnosi wyjątek — inaczej literówka
    wysłałaby pytania i klucz API do niewłaściwej firmy."""
    return (ustawienia.biezace().backend or "").strip().lower() or "mistral"


def active_model() -> str:
    """Model z ``BPP_AI_MODEL``, a gdy pusty — domyślny dla backendu."""
    return ustawienia.biezace().model or DEFAULT_MODELS.get(active_backend_name(), "")


def get_backend():
    """Backend wg ``active_backend_name()`` (domyślnie Mistral)."""
    name = active_backend_name()
    try:
        return BACKENDS[name]()
    except KeyError:
        raise ImproperlyConfigured(
            f"Nieznany backend AI {name!r} (BPP_AI_BACKEND) — dozwolone: "
            f"{', '.join(BACKENDS)}."
        ) from None
