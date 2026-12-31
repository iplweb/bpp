import json
from unittest import mock

import pytest
from django.core.exceptions import ImproperlyConfigured

from ai_search import backends

KLUCZ = "zmyslony" + "-klucz"


def test_get_backend_default_is_anthropic(settings):
    settings.BPP_AI_BACKEND = "anthropic"
    assert isinstance(backends.get_backend(), backends.AnthropicBackend)


def test_get_backend_openai(settings):
    settings.BPP_AI_BACKEND = "openai"
    assert isinstance(backends.get_backend(), backends.OpenAICompatibleBackend)


def test_get_backend_mistral(settings):
    settings.BPP_AI_BACKEND = "mistral"
    assert isinstance(backends.get_backend(), backends.MistralBackend)


def test_get_backend_unknown_raises(settings):
    settings.BPP_AI_BACKEND = "cos-nieznanego"
    with pytest.raises(ImproperlyConfigured, match="cos-nieznanego"):
        backends.get_backend()


def test_active_backend_name_openai_exact(settings):
    settings.BPP_AI_BACKEND = "openai"
    assert backends.active_backend_name() == "openai"


@pytest.mark.parametrize(
    "value,expected",
    [
        ("Anthropic", "anthropic"),
        (" openai", "openai"),
        ("", "mistral"),
        ("claude", "claude"),
    ],
)
def test_active_backend_name_normalizes_but_does_not_guess(settings, value, expected):
    """Literówka nie może po cichu wybrać innego dostawcy — dostałby cudzy
    klucz API i pytania użytkowników."""
    settings.BPP_AI_BACKEND = value
    assert backends.active_backend_name() == expected


@pytest.mark.parametrize(
    "backend,model,expected",
    [
        ("mistral", "", "mistral-5-flash"),
        ("deepseek", "", "deepseek-flash"),
        ("anthropic", "", "claude-sonnet-5"),
        ("openai", "", ""),
        ("mistral", "mistral-large-latest", "mistral-large-latest"),
    ],
)
def test_active_model(settings, backend, model, expected):
    settings.BPP_AI_BACKEND = backend
    settings.BPP_AI_MODEL = model
    assert backends.active_model() == expected


def _system_blocks():
    return [{"type": "text", "text": "REGULY", "cache_control": {"type": "ephemeral"}}]


def test_anthropic_backend_call_maps_usage_and_stop_reason(settings):
    settings.BPP_AI_MODEL = "claude-sonnet-5"
    settings.BPP_AI_LLM_TIMEOUT = 30
    settings.BPP_AI_API_KEY = "test-anthropic-key"
    parsed = backends.DSLQuery(query="rok = 2024", error=None)
    fake_resp = mock.Mock()
    fake_resp.parsed_output = parsed
    fake_resp.stop_reason = "end_turn"
    fake_resp.usage = mock.Mock(
        input_tokens=100,
        output_tokens=20,
        cache_read_input_tokens=5,
        cache_creation_input_tokens=7,
    )
    fake_client = mock.Mock()
    fake_client.messages.parse.return_value = fake_resp
    with mock.patch("anthropic.Anthropic", return_value=fake_client) as ctor:
        result = backends.AnthropicBackend().call(
            _system_blocks(), [{"role": "user", "content": "pytanie"}]
        )
    ctor.assert_called_once_with(api_key="test-anthropic-key", timeout=30)
    assert result.parsed is parsed
    assert result.stop_reason == "end_turn"
    assert result.usage == {
        "input_tokens": 100,
        "output_tokens": 20,
        "cache_read_tokens": 5,
        "cache_write_tokens": 7,
    }
    call_kwargs = fake_client.messages.parse.call_args.kwargs
    assert call_kwargs["model"] == "claude-sonnet-5"
    assert call_kwargs["thinking"] == {"type": "disabled"}
    assert call_kwargs["max_tokens"] == backends.MAKS_TOKENOW
    assert call_kwargs["output_format"] is backends.DSLQuery


def _fake_openai_response(content: str, finish_reason="stop", cached=None):
    resp = mock.Mock()
    choice = mock.Mock()
    choice.message.content = content
    choice.finish_reason = finish_reason
    resp.choices = [choice]
    details = None if cached is None else mock.Mock(cached_tokens=cached)
    resp.usage = mock.Mock(
        prompt_tokens=50, completion_tokens=10, prompt_tokens_details=details
    )
    return resp


def test_openai_backend_call_parses_valid_json(settings):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "qwen3:8b"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    settings.BPP_AI_API_KEY = ""
    settings.BPP_AI_LLM_TIMEOUT = 30

    fake_resp = _fake_openai_response(
        json.dumps({"query": "rok = 2024", "error": None})
    )
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = fake_resp

    with mock.patch("openai.OpenAI", return_value=fake_client) as ctor:
        result = backends.OpenAICompatibleBackend().call(
            _system_blocks(), [{"role": "user", "content": "publikacje z 2024"}]
        )

    ctor.assert_called_once_with(
        base_url="http://localhost:11434/v1", api_key="not-needed", timeout=30
    )
    assert result.parsed.query == "rok = 2024"
    assert result.parsed.error is None
    assert result.stop_reason == "stop"
    assert result.usage == {
        "input_tokens": 50,
        "output_tokens": 10,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
    }
    create_kwargs = fake_client.chat.completions.create.call_args.kwargs
    assert create_kwargs["model"] == "qwen3:8b"
    assert create_kwargs["temperature"] == 0
    assert create_kwargs["messages"][0] == {"role": "system", "content": "REGULY"}
    assert create_kwargs["messages"][1] == {
        "role": "user",
        "content": "publikacje z 2024",
    }
    assert create_kwargs["response_format"]["json_schema"]["strict"] is True


def test_openai_backend_call_flattens_multiple_system_blocks(settings):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    settings.BPP_AI_API_KEY = ""
    system = [
        {"type": "text", "text": "CZESC1"},
        {"type": "text", "text": "CZESC2", "cache_control": {"type": "ephemeral"}},
    ]
    fake_resp = _fake_openai_response(
        json.dumps({"query": "rok = 2024", "error": None})
    )
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = fake_resp

    with mock.patch("openai.OpenAI", return_value=fake_client):
        backends.OpenAICompatibleBackend().call(
            system, [{"role": "user", "content": "x"}]
        )

    create_kwargs = fake_client.chat.completions.create.call_args.kwargs
    assert create_kwargs["messages"][0]["content"] == "CZESC1\nCZESC2"


def test_openai_backend_empty_base_url_raises_clear_config_error(settings):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_BASE_URL = ""
    with pytest.raises(ImproperlyConfigured, match="BPP_AI_BASE_URL"):
        backends.OpenAICompatibleBackend().call(
            _system_blocks(), [{"role": "user", "content": "x"}]
        )


def test_openai_backend_uses_api_key_when_set(settings):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_BASE_URL = "http://localhost:8000/v1"
    settings.BPP_AI_API_KEY = KLUCZ
    fake_resp = _fake_openai_response(
        json.dumps({"query": "rok = 2024", "error": None})
    )
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = fake_resp

    with mock.patch("openai.OpenAI", return_value=fake_client) as ctor:
        backends.OpenAICompatibleBackend().call(
            _system_blocks(), [{"role": "user", "content": "x"}]
        )

    assert ctor.call_args.kwargs["api_key"] == KLUCZ


@pytest.mark.parametrize("bad_content", ["nie-json", "{niepoprawny json", "[]"])
def test_openai_backend_call_invalid_json_returns_meaningful_error(
    settings, bad_content
):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    settings.BPP_AI_API_KEY = ""
    fake_resp = _fake_openai_response(bad_content)
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = fake_resp

    with mock.patch("openai.OpenAI", return_value=fake_client):
        result = backends.OpenAICompatibleBackend().call(
            _system_blocks(), [{"role": "user", "content": "x"}]
        )

    assert result.parsed.query is None
    assert result.parsed.error == backends.BLAD_FORMATU
    assert result.nieczytelna


def _call_mistral(settings, **resp_kwargs):
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = ""
    settings.BPP_AI_API_KEY = KLUCZ
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = _fake_openai_response(
        json.dumps({"query": "rok = 2024", "error": None}), **resp_kwargs
    )
    with mock.patch("openai.OpenAI", return_value=fake_client) as ctor:
        result = backends.get_backend().call(
            _system_blocks(), [{"role": "user", "content": "x"}]
        )
    return result, ctor, fake_client.chat.completions.create.call_args.kwargs


def test_mistral_needs_only_api_key(settings):
    """Sam klucz wystarcza: adres w UE i model mają wartości domyślne."""
    settings.BPP_AI_BASE_URL = ""
    result, ctor, kwargs = _call_mistral(settings)
    assert result.parsed.query == "rok = 2024"
    assert ctor.call_args.kwargs["base_url"] == "https://api.eu.mistral.ai/v1"
    assert ctor.call_args.kwargs["api_key"] == KLUCZ
    assert kwargs["model"] == "mistral-5-flash"
    assert kwargs["response_format"]["type"] == "json_schema"
    assert kwargs["reasoning_effort"] == "low"
    assert kwargs["temperature"] == 1.0
    assert kwargs["max_tokens"] == 4000
    assert kwargs["prompt_cache_key"].startswith("bpp-ai-search-")


def test_mistral_custom_base_url(settings):
    settings.BPP_AI_BASE_URL = "https://api.mistral.ai/v1"
    _result, ctor, _kwargs = _call_mistral(settings)
    assert ctor.call_args.kwargs["base_url"] == "https://api.mistral.ai/v1"


def test_cached_tokens_are_separated_from_input(settings):
    settings.BPP_AI_BASE_URL = ""
    result, _ctor, _kwargs = _call_mistral(settings, cached=40)
    assert result.usage["input_tokens"] == 10
    assert result.usage["cache_read_tokens"] == 40


def test_mistral_without_key_raises(settings):
    settings.BPP_AI_API_KEY = ""
    with pytest.raises(ImproperlyConfigured, match="BPP_AI_API_KEY"):
        backends.MistralBackend().call(_system_blocks(), [{"content": "x"}])


def test_openai_backend_does_not_send_mistral_params(settings):
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = _fake_openai_response("{}")
    with mock.patch("openai.OpenAI", return_value=fake_client):
        backends.OpenAICompatibleBackend().call(
            _system_blocks(), [{"role": "user", "content": "x"}]
        )
    kwargs = fake_client.chat.completions.create.call_args.kwargs
    assert "reasoning_effort" not in kwargs
    assert "prompt_cache_key" not in kwargs


@pytest.mark.parametrize(
    "model,effort", [("mistral-small-2603", "none"), ("ministral-14b-2512", None)]
)
def test_mistral_starsze_modele(settings, model, effort):
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = model
    params = backends.MistralBackend()._extra_params("x")
    assert params.get("reasoning_effort") == effort
    assert "temperature" not in params


def test_mistral_odpowiedz_z_rozumowaniem(settings):
    """Mistral 5 zwraca listę części — rozumowanie nie może trafić do JSON-a."""
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_API_KEY = KLUCZ
    tresc = [
        {"type": "thinking", "thinking": [{"type": "text", "text": "hm"}]},
        {"type": "text", "text": '{"query": "rok = 2024", "error": null}'},
    ]
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = _fake_openai_response(tresc)
    with mock.patch("openai.OpenAI", return_value=fake_client):
        result = backends.get_backend().call(_system_blocks(), [{"content": "x"}])
    assert result.parsed.query == "rok = 2024"


def test_deepseek(settings):
    settings.BPP_AI_BACKEND = "deepseek"
    settings.BPP_AI_MODEL = ""
    settings.BPP_AI_BASE_URL = ""
    settings.BPP_AI_API_KEY = KLUCZ
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = _fake_openai_response(
        '{"query": "rok = 2024", "error": null}'
    )
    with mock.patch("openai.OpenAI", return_value=fake_client) as ctor:
        result = backends.get_backend().call(_system_blocks(), [{"content": "x"}])
    kwargs = fake_client.chat.completions.create.call_args.kwargs
    assert result.parsed.query == "rok = 2024"
    assert ctor.call_args.kwargs["base_url"] == "https://api.deepseek.com"
    assert kwargs["model"] == "deepseek-flash"
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["extra_body"] == {"thinking": {"type": "disabled"}}
    assert "JSON" in kwargs["messages"][0]["content"]


def _anthropic(settings, **odpowiedz):
    settings.BPP_AI_MODEL = "claude-haiku-5-5"
    settings.BPP_AI_API_KEY = "test-" + "anthropic-key"
    klient = mock.Mock()
    if "wyjatek" in odpowiedz:
        klient.messages.parse.side_effect = odpowiedz["wyjatek"]
    else:
        klient.messages.parse.return_value = mock.Mock(
            usage=mock.Mock(
                input_tokens=1,
                output_tokens=2,
                cache_read_input_tokens=0,
                cache_creation_input_tokens=0,
            ),
            **odpowiedz,
        )
    with mock.patch("anthropic.Anthropic", return_value=klient):
        return backends.AnthropicBackend().call(
            _system_blocks(), [{"role": "user", "content": "pytanie"}]
        )


def test_anthropic_ucieta_odpowiedz_to_nie_awaria(settings):
    """SDK sprawdza urwany JSON schematem i podnosi wyjątek: bez obsługi
    użytkownik widział „usługa AI niedostępna”."""
    with pytest.raises(backends.ValidationError) as urwana:
        backends.DSLQuery.model_validate_json('{"wskazowka": {"tekst": "Slot to')
    result = _anthropic(settings, wyjatek=urwana.value)
    assert result.nieczytelna
    assert result.stop_reason in backends.UCIETA
    assert result.parsed.error == backends.BLAD_FORMATU


def test_anthropic_odmowa_modelu_to_nie_blad_formatu(settings):
    result = _anthropic(settings, parsed_output=None, stop_reason="refusal")
    assert not result.nieczytelna
    assert result.stop_reason == "refusal"
