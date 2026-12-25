"""Backendy LLM dla tłumacza pytań PL -> DjangoQL.

Cztery backendy za wspólnym kontraktem ``call(system, messages) -> LLMResult``:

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
"""

import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Literal, Union

import anthropic
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from pydantic import BaseModel, ConfigDict, ValidationError

from ai_search import ustawienia
from ai_search.funkcje import FUNKCJE, wszystkie_pola_wymagane
from bpp.views.zapytanie import MODELS

logger = logging.getLogger(__name__)


class DSLQuery(BaseModel):
    """Ustrukturyzowana odpowiedź modelu (``output_format`` / JSON schema)."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=wszystkie_pola_wymagane)
    # Pominięte pole = null: modele bez JSON schema opuszczają puste pola.
    #: Od czego zaczyna się ``query``: lista prac czy lista osób. Przed ``query``,
    #: bo model pisze pola po kolei i najpierw ma wybrać.
    model: Literal[tuple(MODELS)] | None = None
    query: str | None = None
    error: str | None = None
    #: Gotowa strona BPP zamiast zapytania.
    funkcja: Union[tuple(f.parametry for f in FUNKCJE.values())] | None = None  # noqa: UP007


#: Kształt odpowiedzi dla modeli, które nie przyjmują JSON schema. Przykład
#: wziął się z pomiaru: DeepSeek pomijał warunki, których funkcja nie zna.
OPIS_JSON = (
    'Odpowiedz obiektem JSON: {"model": "rekord"|"autor"|null, '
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

    def call(self, system, messages) -> LLMResult:
        model = active_model()
        # Sonnet 5.6 odrzuca jawne wyłączenie rozumowania; domyślnie nie rozumuje.
        params = (
            {}
            if model in BEZ_PARAMETRU_THINKING
            else {"thinking": {"type": "disabled"}}
        )
        resp = self._client().messages.parse(
            model=model,
            max_tokens=500,
            **params,
            system=system,
            messages=messages,
            output_format=DSLQuery,
        )
        return LLMResult(
            parsed=resp.parsed_output,
            usage=self._extract_usage(resp),
            stop_reason=getattr(resp, "stop_reason", None),
            raw=resp.parsed_output.model_dump_json() if resp.parsed_output else "",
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

    def _response_format(self) -> dict:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "dsl_query",
                "schema": DSLQuery.model_json_schema(),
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

    def call(self, system, messages) -> LLMResult:
        system_text = self._flatten_system(system)
        user_content = messages[-1]["content"]
        params = {
            "model": active_model(),
            "max_tokens": 500,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_content},
            ],
            "response_format": self._response_format(),
            **self._extra_params(system_text),
        }
        resp = self._client().chat.completions.create(**params)
        choice = resp.choices[0]
        raw = self._text(choice.message.content)
        try:
            data = json.loads(raw)
            parsed = DSLQuery(**data)
        except (json.JSONDecodeError, TypeError, ValidationError):
            logger.warning("Model AI zwrócił niepoprawny JSON: %r", raw)
            parsed = DSLQuery(query=None, error="Model AI zwrócił niepoprawny JSON.")
        return LLMResult(
            parsed=parsed,
            usage=self._extract_usage(resp.usage),
            stop_reason=choice.finish_reason,
            raw=raw or "",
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
            # Bez rozumowania: przy max_tokens=500 zjadłoby miejsce na odpowiedź.
            params["reasoning_effort"] = "none"
        return params


class DeepSeekBackend(CloudBackend):
    """API firmy DeepSeek (Chiny) — najtańsze, dane poza UE."""

    BASE_URL = "https://api.deepseek.com"

    def _response_format(self) -> dict:
        # Dokumentacja DeepSeeka zna tylko ``json_object``; kształt odpowiedzi
        # opisujemy w prompcie (niżej).
        return {"type": "json_object"}

    @staticmethod
    def _flatten_system(system) -> str:
        return OpenAICompatibleBackend._flatten_system(system) + "\n" + OPIS_JSON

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
