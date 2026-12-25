"""Informacja nad formularzem: jaki model odpowiada i dokąd trafia pytanie."""

import pytest
from django.urls import reverse

from ai_search.informacja import informacja


@pytest.mark.parametrize(
    "backend,adres,fragment,poza_ue",
    [
        ("mistral", "", "Mistral (Francja), na serwer w Unii", False),
        ("mistral", "https://api.eu.mistral.ai/v1", "w Unii Europejskiej", False),
        # Główny adres Mistrala nie gwarantuje przetwarzania w UE.
        ("mistral", "https://api.mistral.ai/v1", "serwer api.mistral.ai", True),
        ("deepseek", "", "DeepSeek (Chiny), poza Unię", True),
        ("deepseek", "https://posrednik.example", "posrednik.example", True),
        ("anthropic", "http://localhost:1/v1", "Anthropic (USA), poza Unię", True),
        ("openai", "http://ollama:11434/v1", "w sieci lokalnej", False),
        ("openai", "https://api.example.com/v1", "api.example.com", True),
    ],
)
def test_dokad_trafia_pytanie(settings, backend, adres, fragment, poza_ue):
    settings.BPP_AI_BACKEND = backend
    settings.BPP_AI_BASE_URL = adres
    wynik = informacja()
    assert fragment in wynik.dokad
    assert wynik.poza_ue is poza_ue


@pytest.mark.django_db
def test_informacja_przy_formularzu(admin_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = "mistral-5-nano"
    settings.BPP_AI_BASE_URL = ""
    settings.BPP_AI_API_KEY = "k"
    adres = reverse("ai_search:index")
    tresc = admin_client.get(adres).content.decode()
    assert "<strong>mistral-5-nano</strong>" in tresc
    assert "Mistral (Francja)" in tresc
    assert "Zapisujemy pytanie" in tresc
    # Także po odesłaniu formularza z błędem.
    tresc = admin_client.post(adres, {}).content.decode()
    assert "<strong>mistral-5-nano</strong>" in tresc
