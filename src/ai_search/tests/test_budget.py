from decimal import Decimal

import pytest
from model_bakery import baker

from ai_search import budget, ustawienia
from ai_search.models import AISearchQuery, UstawieniaAI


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
