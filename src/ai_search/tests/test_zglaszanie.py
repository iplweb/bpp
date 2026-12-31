"""Pytania bez odpowiedzi trafiają do monitoringu, udane nie."""

import pytest
from django.urls import reverse

from ai_search import backends, translator, zglaszanie
from ai_search.models import AISearchQuery

NOTATKA = "trafia też do twórców BPP"


def _odpowiedz(**pola):
    parsed = backends.DSLQuery(**pola)
    return backends.LLMResult(parsed=parsed, raw=parsed.model_dump_json())


@pytest.fixture
def zapytaj(settings, uczelnia, admin_client, mocker):
    """Zadaje pytanie z podstawioną odpowiedzią; zwraca zgłoszenia."""
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_API_KEY = "k"
    mocker.patch.object(translator.schema_export, "schema_for_llm", lambda: "S")
    zgloszenia = mocker.patch.object(zglaszanie, "capture_message")

    def _zapytaj(pytanie="Prace  Lisa", **pola):
        zgloszenia.reset_mock()
        mocker.patch.object(translator, "_call_model", return_value=_odpowiedz(**pola))
        r = admin_client.post(reverse("ai_search:index"), {"pytanie": pytanie})
        assert r.status_code in (200, 302)
        return zgloszenia.call_args_list

    return _zapytaj


@pytest.mark.django_db
@pytest.mark.parametrize(
    "rodzaj,pola,powod",
    [
        (zglaszanie.ODMOWA, {"error": "Nie ma takiego pola."}, "Nie ma takiego pola."),
        (zglaszanie.BLEDNE_ZAPYTANIE, {"query": "nie_ma_pola = 1"}, "nie_ma_pola"),
        (
            zglaszanie.STRONA,
            {"funkcja": {"nazwa": "ranking_autorow", "jednostka": "Zmyślona"}},
            "Zmyślona",
        ),
    ],
)
def test_pytanie_bez_odpowiedzi_jest_zglaszane(zapytaj, rodzaj, pola, powod):
    [zgloszenie] = zapytaj(**pola)
    # Pytanie jest w danych zdarzenia, nie w tytule: inaczej każde pytanie
    # otwierałoby w GlitchTipie osobne zgłoszenie.
    assert zgloszenie.args == (f"Pytanie do AI bez odpowiedzi ({rodzaj})",)
    assert zgloszenie.kwargs["tags"]["ai_search"] == rodzaj
    assert zgloszenie.kwargs["fingerprint"] == ["ai-search", rodzaj]
    extra = zgloszenie.kwargs["extra"]
    assert extra["pytanie"] == "Prace  Lisa"
    assert powod in extra["powod"]
    assert extra["dziennik"].endswith(f"/{AISearchQuery.objects.get().pk}/change/")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "pola",
    [
        {"model": "rekord", "query": "rok = 2024"},
        {"funkcja": {"nazwa": "ranking_autorow"}},
    ],
)
def test_udane_pytanie_nie_jest_zglaszane(zapytaj, pola):
    assert zapytaj(**pola) == []


@pytest.mark.django_db
@pytest.mark.parametrize("wlaczone", [True, False])
def test_notatka_mowi_o_zglaszaniu_tylko_gdy_dziala(
    zapytaj, admin_client, mocker, wlaczone
):
    mocker.patch.object(zglaszanie, "sentry_skonfigurowany", return_value=wlaczone)
    mocker.patch.object(zglaszanie, "rollbar_skonfigurowany", return_value=False)
    tresc = admin_client.get(reverse("ai_search:index")).content.decode()
    assert (NOTATKA in tresc) is wlaczone
