"""Backendy LLM dla tłumacza pytań PL -> DjangoQL.

Trzy backendy za wspólnym kontraktem ``call(system, messages) -> LLMResult``:

- ``MistralBackend`` — domyślny: płatny model firmy Mistral (Francja) przez
  jej API zgodne z OpenAI, domyślnie z serwera w Unii Europejskiej.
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

import anthropic
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from pydantic import BaseModel, ConfigDict, ValidationError

logger = logging.getLogger(__name__)


class DSLQuery(BaseModel):
    """Ustrukturyzowana odpowiedź modelu (``output_format`` / JSON schema)."""

    model_config = ConfigDict(extra="forbid")
    query: str | None
    error: str | None


@dataclass
class LLMResult:
    """Znormalizowany wynik wywołania modelu, niezależny od backendu."""

    parsed: DSLQuery
    usage: dict = field(default_factory=dict)
    stop_reason: str | None = None


class AnthropicBackend:
    """Natywny SDK ``anthropic`` — structured output, prompt caching."""

    def _client(self) -> anthropic.Anthropic:
        # ``BPP_AI_API_KEY`` jako jednolite ustawienie klucza (spójne z
        # OpenAICompatibleBackend i z ai_search.config); puste -> None ->
        # SDK sięga do zmiennej środowiskowej ANTHROPIC_API_KEY.
        return anthropic.Anthropic(
            api_key=settings.BPP_AI_API_KEY or None,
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
        resp = self._client().messages.parse(
            model=active_model(),
            max_tokens=500,
            thinking={"type": "disabled"},
            system=system,
            messages=messages,
            output_format=DSLQuery,
        )
        return LLMResult(
            parsed=resp.parsed_output,
            usage=self._extract_usage(resp),
            stop_reason=getattr(resp, "stop_reason", None),
        )


class OpenAICompatibleBackend:
    """Dowolny serwer zgodny z OpenAI Chat Completions API."""

    def _client(self):
        from openai import OpenAI

        if not settings.BPP_AI_BASE_URL:
            raise ImproperlyConfigured(
                "Backend AI ustawiony na 'openai' (BPP_AI_BACKEND), ale "
                "BPP_AI_BASE_URL jest puste — ustaw BPP_AI_BASE_URL na adres "
                "serwera zgodnego z OpenAI Chat Completions API "
                "(np. http://localhost:11434/v1 dla Ollama)."
            )
        return OpenAI(
            base_url=settings.BPP_AI_BASE_URL,
            api_key=settings.BPP_AI_API_KEY or "not-needed",
            timeout=settings.BPP_AI_LLM_TIMEOUT,
        )

    def _extra_params(self, system_text: str) -> dict:
        """Dodatkowe parametry żądania, właściwe dla danego dostawcy."""
        return {}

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
        resp = self._client().chat.completions.create(
            model=active_model(),
            max_tokens=500,
            temperature=0,
            messages=[
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_content},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "dsl_query",
                    "schema": DSLQuery.model_json_schema(),
                    "strict": True,
                },
            },
            **self._extra_params(system_text),
        )
        choice = resp.choices[0]
        raw = choice.message.content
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
        )


class MistralBackend(OpenAICompatibleBackend):
    """API firmy Mistral — do włączenia wystarczy klucz ``BPP_AI_API_KEY``."""

    # Adres europejski: tylko on gwarantuje przetwarzanie w UE. Główny
    # ``api.mistral.ai`` nie obiecuje miejsca przetwarzania.
    BASE_URL = "https://api.eu.mistral.ai/v1"

    def _client(self):
        from openai import OpenAI

        if not settings.BPP_AI_API_KEY:
            raise ImproperlyConfigured(
                "Backend AI 'mistral' wymaga klucza API — ustaw BPP_AI_API_KEY."
            )
        return OpenAI(
            base_url=settings.BPP_AI_BASE_URL or self.BASE_URL,
            api_key=settings.BPP_AI_API_KEY,
            timeout=settings.BPP_AI_LLM_TIMEOUT,
        )

    def _extra_params(self, system_text: str) -> dict:
        # Bez rozumowania: przy max_tokens=500 zjadłoby miejsce na odpowiedź.
        # Klucz cache zależy tylko od stałej części promptu (bez pytania).
        skrot = hashlib.sha256(system_text.encode()).hexdigest()[:16]
        return {
            "reasoning_effort": "none",
            "prompt_cache_key": f"bpp-ai-search-{skrot}",
        }


BACKENDS = {
    "mistral": MistralBackend,
    "anthropic": AnthropicBackend,
    "openai": OpenAICompatibleBackend,
}

# Backend "openai" nie ma modelu domyślnego — zależy od serwera.
DEFAULT_MODELS = {
    "mistral": "mistral-small-2603",
    "anthropic": "claude-sonnet-5",
}


def active_backend_name() -> str:
    """Nazwa backendu z ``BPP_AI_BACKEND`` (wielkość liter i spacje bez
    znaczenia, pusta = ``"mistral"``).

    To JEDYNE źródło prawdy o wyborze backendu. Nieznana wartość wraca bez
    zmian i NIE jest zastępowana innym dostawcą: ``config`` pokazuje ją jako
    błąd konfiguracji, a ``get_backend()`` podnosi wyjątek — inaczej literówka
    wysłałaby pytania i klucz API do niewłaściwej firmy."""
    return (settings.BPP_AI_BACKEND or "").strip().lower() or "mistral"


def active_model() -> str:
    """Model z ``BPP_AI_MODEL``, a gdy pusty — domyślny dla backendu."""
    return settings.BPP_AI_MODEL or DEFAULT_MODELS.get(active_backend_name(), "")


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
