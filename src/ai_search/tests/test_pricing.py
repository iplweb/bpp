from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings as django_settings

from ai_search import pricing
from ai_search.pricing import cost_usd_from_usage

CLAUDE = django_settings.BPP_AI_PRICING["claude-sonnet-5"]

USAGE = {
    "input_tokens": 1_000_000,
    "output_tokens": 100_000,
    "cache_read_tokens": 0,
    "cache_write_tokens": 0,
}


def test_intro_pricing_before_cutoff():
    # intro: input 2.0, output 10.0 -> 2 + 1 = 3.0 USD
    cost = cost_usd_from_usage(USAGE, CLAUDE, date(2026, 7, 1))
    assert cost == Decimal("3.000000")


def test_standard_pricing_after_cutoff():
    # standard: input 3.0, output 15.0 -> 3 + 1.5 = 4.5 USD
    cost = cost_usd_from_usage(USAGE, CLAUDE, date(2026, 9, 1))
    assert cost == Decimal("4.500000")


def test_cache_read_and_write_multipliers():
    usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 1_000_000,
        "cache_write_tokens": 1_000_000,
    }
    # standard input 3.0; read 0.1x=0.3, write 1.25x=3.75 -> 4.05
    cost = cost_usd_from_usage(usage, CLAUDE, date(2026, 9, 1))
    assert cost == Decimal("4.050000")


def _openai(settings, base_url):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "jakis-model"
    settings.BPP_AI_BASE_URL = base_url


def test_mistral_cost_includes_cached_tokens(settings):
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = ""
    assert pricing.is_free() is False
    usage = {
        "input_tokens": 400_000,
        "output_tokens": 100_000,
        "cache_read_tokens": 600_000,
    }
    # 0,4 * 0,231 + 0,6 * 0,231 * 0,12 + 0,1 * 0,66
    cost = cost_usd_from_usage(usage, pricing.active_prices(), date(2026, 12, 24))
    assert cost == Decimal("0.175032")


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434/v1",
        "http://127.0.0.1:8000/v1",
        "http://[::1]:8000/v1",
        "http://192.168.1.5:8000/v1",
        "http://ollama:11434/v1",
        "http://host.docker.internal:11434/v1",
    ],
)
def test_local_server_is_free(settings, url):
    _openai(settings, url)
    assert pricing.is_free() is True


@pytest.mark.parametrize(
    "url", ["https://api.example.com/v1", "https://8.8.8.8/v1", "http://[zly/v1", ""]
)
def test_unknown_price_is_an_error_not_free(settings, url):
    _openai(settings, url)
    with pytest.raises(pricing.UnknownPriceError, match="jakis-model"):
        pricing.active_prices()


def test_prices_from_settings(settings):
    _openai(settings, "https://api.example.com/v1")
    settings.BPP_AI_PRICE_INPUT = "0.5"
    settings.BPP_AI_PRICE_OUTPUT = "2"
    assert pricing.is_free() is False
    cost = cost_usd_from_usage(USAGE, pricing.active_prices(), date(2026, 12, 24))
    assert cost == Decimal("0.700000")


def test_zero_prices_mean_free(settings):
    _openai(settings, "https://llm.uczelnia.example.com/v1")
    settings.BPP_AI_PRICE_INPUT = "0"
    settings.BPP_AI_PRICE_OUTPUT = "0"
    assert pricing.is_free() is True


def test_prices_from_settings_apply_to_local_gateway(settings):
    """Lokalny pośrednik do płatnej chmury: podana cena wygrywa z „lokalny =
    darmowy”."""
    _openai(settings, "http://localhost:4000/v1")
    settings.BPP_AI_PRICE_INPUT = "0.5"
    settings.BPP_AI_PRICE_OUTPUT = "2"
    assert pricing.is_free() is False


@pytest.mark.parametrize(
    "price_in,price_out", [("0.5", ""), ("0,5", "2"), ("-1", "2"), ("NaN", "2")]
)
def test_invalid_prices_are_an_error(settings, price_in, price_out):
    _openai(settings, "http://localhost:11434/v1")
    settings.BPP_AI_PRICE_INPUT = price_in
    settings.BPP_AI_PRICE_OUTPUT = price_out
    with pytest.raises(pricing.UnknownPriceError):
        pricing.active_prices()
