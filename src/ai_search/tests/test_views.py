from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from pytest_django.asserts import assertRedirects

from ai_search import translator
from ai_search.models import AISearchQuery
from bpp.const import GR_WPROWADZANIE_DANYCH


@pytest.fixture
def staff_client(client, django_user_model):
    u = django_user_model.objects.create_user(
        username="ed", password="x", is_staff=True, is_superuser=True
    )
    client.force_login(u)
    return client


@pytest.fixture(autouse=True)
def _ai_configured(settings):
    """Domyślnie środowisko SKONFIGUROWANE: klucz anthropic + adres backendu
    lokalnego. Testy poniżej ćwiczą ścieżkę działającego formularza (wymaga
    ``config.is_configured() == True``). Testy „nieskonfigurowane" jawnie
    nadpisują flagę/klucz."""
    settings.BPP_AI_BACKEND = "anthropic"
    settings.BPP_AI_API_KEY = "test-anthropic-key"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"


@pytest.mark.django_db
def test_anonymous_denied(client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    r = client.get(reverse("ai_search:index"))
    # po zalogowaniu wraca na formularz AI
    assertRedirects(
        r,
        f"{reverse('login_form')}?next={reverse('ai_search:index')}",
        fetch_redirect_response=False,
    )


@pytest.mark.django_db
def test_logged_in_without_rights_gets_403(client, settings, django_user_model):
    """Zalogowanego bez uprawnień nie odsyłamy na logowanie (pętla)."""
    settings.BPP_AI_SEARCH_ENABLED = True
    client.force_login(django_user_model.objects.create_user("bez-praw"))
    assert client.get(reverse("ai_search:index")).status_code == 403


@pytest.mark.django_db
def test_get_form_visible_for_staff(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    r = staff_client.get(reverse("ai_search:index"))
    assert r.status_code == 200
    # skonfigurowane -> widać formularz, nie ekran instrukcji
    assert "data-ai-search-form" in r.content.decode()


@pytest.mark.django_db
def test_not_configured_shows_instructions_for_staff(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = False
    r = staff_client.get(reverse("ai_search:index"))
    assert r.status_code == 200
    body = r.content.decode()
    assert "Ta funkcja nie jest włączona" in body
    assert "BPP_AI_SEARCH_ENABLED" in body
    # to instrukcja, nie formularz
    assert "data-ai-search-form" not in body


@pytest.mark.django_db
def test_not_configured_mowi_gdzie_wlaczyc(
    staff_client, client, settings, uczelnia, django_user_model
):
    """Superużytkownik dostaje link i powód, redaktor sam opis."""
    settings.BPP_AI_SEARCH_ENABLED = False
    link = reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]) + "#tab-ai"
    powod = "ustaw zmienną BPP_AI_SEARCH_ENABLED=1"

    tresc = staff_client.get(reverse("ai_search:index")).content.decode()
    assert link in tresc
    assert powod in tresc

    redaktor = django_user_model.objects.create_user("redaktor", is_staff=True)
    redaktor.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    client.force_login(redaktor)
    tresc = client.get(reverse("ai_search:index")).content.decode()
    assert "zakładka „AI”" in tresc
    assert link not in tresc
    assert powod not in tresc


@pytest.mark.django_db
def test_not_configured_missing_key_shows_instructions(
    staff_client, settings, monkeypatch
):
    # Flaga włączona, ale brak klucza -> nadal „nieskonfigurowane".
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "anthropic"
    settings.BPP_AI_API_KEY = ""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = staff_client.get(reverse("ai_search:index"))
    assert r.status_code == 200
    assert "Ta funkcja nie jest włączona" in r.content.decode()


@pytest.mark.django_db
def test_not_configured_denies_anonymous(client, settings):
    # Niezalogowany NIE widzi instrukcji — dostęp odcięty przez mixin.
    settings.BPP_AI_SEARCH_ENABLED = False
    r = client.get(reverse("ai_search:index"))
    assert r.status_code in (302, 403)
    assert "Ta funkcja nie jest włączona" not in r.content.decode()


@pytest.mark.django_db
def test_not_configured_post_does_not_process_form(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = False
    r = staff_client.post(
        reverse("ai_search:index"),
        {"model": "rekord", "pytanie": "cokolwiek"},
    )
    assert r.status_code == 200
    assert "Ta funkcja nie jest włączona" in r.content.decode()
    assert AISearchQuery.objects.count() == 0


@pytest.mark.django_db
def test_post_success_redirects_to_zapytanie(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    res = translator.TranslationResult(
        query="rok = 2024", usage={"input_tokens": 10, "output_tokens": 5}, attempts=1
    )
    with (
        mock.patch("ai_search.views.translator.translate", return_value=res),
        mock.patch("ai_search.views.fx.usd_to_pln_rate", return_value=Decimal("4.1")),
    ):
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "publikacje z 2024"},
        )
    assert r.status_code == 302
    assert reverse("bpp:zapytanie") in r.url
    assert "query=rok" in r.url.replace("%20", " ") or "rok" in r.url
    log = AISearchQuery.objects.get()
    assert log.success is True
    assert log.cost_pln > 0


@pytest.mark.django_db
def test_post_blocked_by_budget(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_DAILY_BUDGET_PLN = "0"
    r = staff_client.post(
        reverse("ai_search:index"),
        {"model": "rekord", "pytanie": "cokolwiek"},
    )
    assert r.status_code == 200
    assert b"limit" in r.content.lower()
    assert AISearchQuery.objects.count() == 0


@pytest.mark.django_db
def test_post_budget_blocked_mid_retry_logs_cost_and_renders_message(
    staff_client, settings
):
    """Blok budżetu W TRAKCIE retry (po >=1 płatnej próbie) — w odróżnieniu
    od pre-checku (test_post_blocked_by_budget) — loguje poniesiony koszt
    i renderuje komunikat budżetowy."""
    settings.BPP_AI_SEARCH_ENABLED = True
    res = translator.TranslationResult(
        query=None,
        error="Dzienny limit kosztów AI został osiągnięty.",
        usage={"input_tokens": 10, "output_tokens": 5},
        attempts=1,
        budget_blocked=True,
    )
    with (
        mock.patch("ai_search.views.translator.translate", return_value=res),
        mock.patch("ai_search.views.fx.usd_to_pln_rate", return_value=Decimal("4.1")),
    ):
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "cokolwiek"},
        )
    assert r.status_code == 200
    assert "limit" in r.content.decode().lower()
    log = AISearchQuery.objects.get()
    assert log.success is False
    assert log.cost_pln > 0


@pytest.mark.django_db
def test_post_translate_raises_shows_friendly_error(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    with (
        mock.patch(
            "ai_search.views.translator.translate",
            side_effect=Exception("boom"),
        ),
        mock.patch("ai_search.views.rollbar.report_exc_info") as report,
    ):
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "cokolwiek"},
        )
    assert r.status_code == 200
    assert "chwilowo niedostępna" in r.content.decode()
    report.assert_called_once()
    log = AISearchQuery.objects.get()
    assert log.success is False
    assert "Awaria" in log.error


@pytest.mark.django_db
def test_post_unknown_price_does_not_call_model(staff_client, settings):
    """Model bez ceny: żadnego wywołania i żadnego wpisu „za darmo”."""
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_MODEL = "model-bez-ceny"
    with mock.patch("ai_search.views.translator.translate") as translate_mock:
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "publikacje z 2024"},
        )
    assert r.status_code == 200
    assert "BPP_AI_PRICE_INPUT" in r.content.decode()
    translate_mock.assert_not_called()
    assert AISearchQuery.objects.count() == 0


def _paid_cloud(settings, backend):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = backend
    settings.BPP_AI_BASE_URL = ""
    if backend == "openai":
        settings.BPP_AI_BASE_URL = "https://api.example.com/v1"
        settings.BPP_AI_MODEL = "jakis-model"
        settings.BPP_AI_PRICE_INPUT = "0.165"
        settings.BPP_AI_PRICE_OUTPUT = "0.66"


@pytest.mark.django_db
@pytest.mark.parametrize("backend", ["mistral", "openai"])
def test_paid_cloud_logs_cost_and_budget_blocks_next(staff_client, settings, backend):
    """Płatna chmura: koszt trafia do dziennika, a po przekroczeniu limitu
    kolejne pytanie nie dochodzi już do modelu."""
    _paid_cloud(settings, backend)
    if backend == "mistral":  # model o cenie, na której policzono wynik niżej
        settings.BPP_AI_MODEL = "mistral-small-2603"
    settings.BPP_AI_DAILY_BUDGET_PLN = "0.01"
    usage = {"input_tokens": 2_000, "output_tokens": 100, "cache_read_tokens": 20_000}
    res = translator.TranslationResult(query="rok = 2024", usage=usage, attempts=1)
    dane = {"model": "rekord", "pytanie": "publikacje z 2024"}
    with (
        mock.patch("ai_search.views.translator.translate", return_value=res) as tr,
        mock.patch("ai_search.views.fx.usd_to_pln_rate", return_value=Decimal("4")),
    ):
        r = staff_client.post(reverse("ai_search:index"), dane)
        assert r.status_code == 302
        assert tr.call_args.kwargs["budget_check"] is not None
        r = staff_client.post(reverse("ai_search:index"), dane)
    assert r.status_code == 200
    assert "limit" in r.content.decode().lower()
    assert tr.call_count == 1
    log = AISearchQuery.objects.get()
    # 22000 * 0,165/1M + 100 * 0,66/1M = 0,003696 USD
    assert log.cost_usd == Decimal("0.003696")
    assert log.cost_pln == Decimal("0.0148")
    assert log.cache_read_tokens == 20_000


@pytest.mark.django_db
def test_api_key_never_in_html(staff_client, settings):
    settings.BPP_AI_API_KEY = "taj" + "ny-klucz"
    for enabled in (True, False):
        settings.BPP_AI_SEARCH_ENABLED = enabled
        r = staff_client.get(reverse("ai_search:index"))
        assert settings.BPP_AI_API_KEY not in r.content.decode()


@pytest.mark.django_db
def test_post_openai_backend_skips_budget_and_logs_zero_cost(staff_client, settings):
    """Backend lokalny (openai-compatible): brak pre-checku budżetu, brak
    `budget_check` przekazanego do translatora, koszt/kurs zawsze 0 — bez
    wołania pricing/fx (nieistotny cennik dla modelu lokalnego)."""
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "qwen3:8b"
    settings.BPP_AI_DAILY_BUDGET_PLN = "0"  # budżet "wyczerpany" — ma być ignorowany
    res = translator.TranslationResult(
        query="rok = 2024", usage={"input_tokens": 10, "output_tokens": 5}, attempts=1
    )
    with (
        mock.patch(
            "ai_search.views.translator.translate", return_value=res
        ) as translate_mock,
        mock.patch("ai_search.views.pricing.cost_usd_from_usage") as pricing_mock,
        mock.patch("ai_search.views.fx.usd_to_pln_rate") as fx_mock,
    ):
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "publikacje z 2024"},
        )
    assert r.status_code == 302
    assert reverse("bpp:zapytanie") in r.url
    assert translate_mock.call_args.kwargs["budget_check"] is None
    pricing_mock.assert_not_called()
    fx_mock.assert_not_called()
    log = AISearchQuery.objects.get()
    assert log.success is True
    assert log.cost_usd == Decimal("0")
    assert log.fx_rate == Decimal("0")
    assert log.cost_pln == Decimal("0")


@pytest.mark.django_db
def test_post_miscased_backend_is_treated_as_anthropic_budget_applies(
    staff_client, settings
):
    """Literówka w BPP_AI_BACKEND (np. 'Anthropic' zamiast 'anthropic') NIE
    MOŻE ominąć budżetu (patrz test_post_blocked_by_budget)."""
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "Anthropic"  # zła wielkość liter - literówka
    settings.BPP_AI_DAILY_BUDGET_PLN = "0"  # budżet "wyczerpany"
    r = staff_client.post(
        reverse("ai_search:index"),
        {"model": "rekord", "pytanie": "cokolwiek"},
    )
    assert r.status_code == 200
    assert "limit" in r.content.decode().lower()
    assert AISearchQuery.objects.count() == 0


@pytest.mark.django_db
def test_post_miscased_backend_logs_real_cost_not_zero(staff_client, settings):
    """Dla tej samej literówki, gdy budżet NIE jest wyczerpany: koszt/kurs
    muszą być liczone tak jak dla 'anthropic' (niezerowe), a nie potraktowane
    jak darmowy backend lokalny (por. test_post_openai_backend_skips_budget_
    and_logs_zero_cost, gdzie cost_pln == 0)."""
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "Anthropic"  # zła wielkość liter - literówka
    res = translator.TranslationResult(
        query="rok = 2024", usage={"input_tokens": 10, "output_tokens": 5}, attempts=1
    )
    with (
        mock.patch("ai_search.views.translator.translate", return_value=res) as tr,
        mock.patch("ai_search.views.fx.usd_to_pln_rate", return_value=Decimal("4.1")),
    ):
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "publikacje z 2024"},
        )
    assert r.status_code == 302
    assert tr.call_args.kwargs["budget_check"] is not None
    log = AISearchQuery.objects.get()
    assert log.success is True
    assert log.cost_pln > 0


@pytest.mark.django_db
def test_post_null_query_shows_error(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    res = translator.TranslationResult(
        query=None, error="pytanie nieostre", usage={"input_tokens": 5}, attempts=1
    )
    with (
        mock.patch("ai_search.views.translator.translate", return_value=res),
        mock.patch("ai_search.views.fx.usd_to_pln_rate", return_value=Decimal("4.1")),
    ):
        r = staff_client.post(
            reverse("ai_search:index"),
            {"model": "rekord", "pytanie": "najlepsze prace"},
        )
    assert r.status_code == 200
    assert "nieostre" in r.content.decode()
    assert AISearchQuery.objects.get().success is False


@pytest.mark.parametrize("pytanie", ["a", "x" * 501])
def test_formularz_odrzuca_za_krotkie_i_za_dlugie_pytanie(pytanie):
    from ai_search.forms import AISearchForm

    form = AISearchForm({"model": "rekord", "pytanie": pytanie})
    assert not form.is_valid()
    assert "pytanie" in form.errors
