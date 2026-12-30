from decimal import Decimal

import psycopg
import pytest
from django.db import connection
from django.urls import reverse
from model_bakery import baker

from ai_search import budget, translator, ustawienia
from ai_search.models import AISearchQuery, Rozmowa, UstawieniaAI
from ai_search.tests.test_czat import _odpowiedz, model, redaktor  # noqa: F401
from django_bpp.db_locks import advisory_lock_id


@pytest.mark.django_db
def test_ok_when_under_budget(settings):
    settings.BPP_AI_DAILY_BUDGET_PLN = "10"
    settings.BPP_AI_MONTHLY_BUDGET_PLN = "100"
    baker.make(AISearchQuery, cost_pln=Decimal("2"))
    status = budget.check_budget()
    assert status.ok is True


@pytest.mark.django_db
def test_blocks_when_daily_exceeded(settings):
    settings.BPP_AI_DAILY_BUDGET_PLN = "5"
    settings.BPP_AI_MONTHLY_BUDGET_PLN = "100"
    baker.make(AISearchQuery, cost_pln=Decimal("6"))
    status = budget.check_budget()
    assert status.ok is False
    assert "dzien" in status.reason.lower() or "dzień" in status.reason.lower()


@pytest.mark.django_db
def test_blocks_when_monthly_exceeded(settings):
    settings.BPP_AI_DAILY_BUDGET_PLN = "1000"
    settings.BPP_AI_MONTHLY_BUDGET_PLN = "5"
    baker.make(AISearchQuery, cost_pln=Decimal("6"))
    status = budget.check_budget()
    assert status.ok is False
    assert "mies" in status.reason.lower()


@pytest.mark.django_db
def test_limit_osoby_blokuje_tylko_ja(settings, django_user_model):
    settings.BPP_AI_USER_DAILY_BUDGET_PLN = "2"
    pilna, inna = (
        django_user_model.objects.create_user(login) for login in ("pilna", "inna")
    )
    baker.make(AISearchQuery, user=pilna, cost_pln=Decimal("2"))
    status = budget.check_budget(pilna)
    assert not status.ok and "Twój dzienny limit" in status.reason
    assert budget.check_budget(inna).ok


@pytest.mark.django_db
def test_limit_osoby_uczelni_zamiast_serwera(settings, django_user_model, uczelnia):
    settings.BPP_AI_USER_DAILY_BUDGET_PLN = "2"
    osoba = django_user_model.objects.create_user("osoba")
    baker.make(AISearchQuery, user=osoba, uczelnia=uczelnia, cost_pln=Decimal("1"))
    UstawieniaAI.objects.create(uczelnia=uczelnia, limit_osoby_pln=Decimal("0.5"))
    with ustawienia.dla_uczelni(uczelnia):
        assert not budget.check_budget(osoba).ok


@pytest.fixture
def platny_model(settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "atrapa"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    settings.BPP_AI_PRICE_INPUT = "1000000"  # 1 token = 1 USD
    settings.BPP_AI_PRICE_OUTPUT = "0"
    settings.BPP_AI_FX_FALLBACK = "4"
    settings.BPP_AI_USER_DAILY_BUDGET_PLN = "6"
    settings.BPP_AI_DAILY_BUDGET_PLN = "1000"
    settings.BPP_AI_MONTHLY_BUDGET_PLN = "1000"


@pytest.fixture
def inne_pytanie_trwa(monkeypatch):
    """Blokada osoby trzymana przez inne połączenie, czyli inne żądanie."""
    monkeypatch.setattr(budget, "CZEKANIE_S", 0)
    parametry = connection.get_connection_params()
    parametry = {
        k: parametry[k] for k in ("dbname", "user", "password", "host", "port")
    }
    with psycopg.connect(**parametry, autocommit=True) as inne:
        yield lambda osoba: inne.execute(
            "SELECT pg_advisory_lock(%s)",
            [advisory_lock_id(f"ai_search.pytanie:{osoba.pk}")],
        )


@pytest.mark.django_db
def test_koszt_biezacego_pytania_liczy_sie_do_limitu(
    platny_model,
    model,  # noqa: F811
    monkeypatch,
    admin_user,
):
    """Limit 6 zł, wywołanie po 4 zł: trzeciego już nie ma."""
    monkeypatch.setattr(translator.schema_export, "schema_for_llm", lambda: "SCHEMAT")
    prosba = {"slownik": "wydawca", "nazwa": "PWN"}
    tresci = model(*[_odpowiedz(sprawdz=[prosba]) for _ in range(5)])
    wynik = translator.translate(
        "pytanie", budget_check=lambda usage: budget.check_budget(admin_user, usage)
    )
    assert wynik.budget_blocked and "Twój dzienny limit" in wynik.error
    assert len(tresci()) == 2


@pytest.mark.django_db
@pytest.mark.parametrize("adres", ["ai_search:index", "ai_search:czat"])
def test_drugie_pytanie_naraz_nie_trafia_do_modelu(
    adres,
    platny_model,
    redaktor,  # noqa: F811
    model,  # noqa: F811
    inne_pytanie_trwa,
    django_user_model,
):
    tresci = model()
    inne_pytanie_trwa(django_user_model.objects.get(username="redaktor"))
    r = redaktor.post(reverse(adres), {"pytanie": "prace z 2024"}, follow=True)
    assert "Poprzednie pytanie do AI jeszcze trwa" in r.content.decode()
    assert tresci() == []
    assert not AISearchQuery.objects.exists()


@pytest.mark.django_db
def test_blokada_jest_osobna_dla_osob_i_zwalniana(
    platny_model,
    redaktor,  # noqa: F811
    model,  # noqa: F811
    inne_pytanie_trwa,
    admin_user,
):
    inne_pytanie_trwa(admin_user)
    odpowiedz = {"model": "rekord", "query": "rok = 2024"}
    # Awaria w środku też zwalnia blokadę.
    model(OSError("sieć"), _odpowiedz(**odpowiedz))
    for _ in range(2):
        redaktor.post(reverse("ai_search:czat"), {"pytanie": "prace z 2024"})
    rodzaje = {r.tury[0]["rodzaj"] for r in Rozmowa.objects.all()}
    assert rodzaje == {"blad", "wynik"}
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM pg_locks "
            "WHERE locktype = 'advisory' AND pid = pg_backend_pid()"
        )
        assert cur.fetchone()[0] == 0
