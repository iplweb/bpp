from django.apps import apps
from django.conf import settings

from ai_search.backends import DEFAULT_MODELS


def test_app_registered():
    assert apps.is_installed("ai_search")


def test_ai_settings_present():
    assert settings.BPP_AI_SEARCH_ENABLED is False
    assert settings.BPP_AI_BACKEND == "mistral"
    for model in DEFAULT_MODELS.values():
        assert model in settings.BPP_AI_PRICING
