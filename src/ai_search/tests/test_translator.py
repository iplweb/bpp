from unittest import mock

import pytest

from ai_search import backends, budget, translator


def _fake_response(query, error=None, usage=None, model="rekord"):
    parsed = backends.DSLQuery(model=model, query=query, error=error)
    u = usage or {}
    return backends.LLMResult(
        parsed=parsed,
        usage={
            "input_tokens": u.get("input_tokens", 10),
            "output_tokens": u.get("output_tokens", 5),
            "cache_read_tokens": u.get("cache_read_tokens", 0),
            "cache_write_tokens": u.get("cache_write_tokens", 0),
        },
        stop_reason="end_turn",
    )


@pytest.fixture(autouse=True)
def _schema(monkeypatch):
    monkeypatch.setattr(
        translator.schema_export,
        "schema_for_llm",
        lambda: "SCHEMAT-TESTOWY",
    )


@pytest.mark.django_db
def test_valid_query_first_try():
    with mock.patch.object(
        translator, "_call_model", return_value=_fake_response("rok = 2024")
    ) as call:
        res = translator.translate("publikacje z 2024")
    assert res.query == "rok = 2024"
    assert res.error is None
    assert res.attempts == 1
    assert call.call_count == 1


@pytest.mark.django_db
def test_null_query_passthrough():
    with mock.patch.object(
        translator,
        "_call_model",
        return_value=_fake_response(None, error="pytanie nieostre"),
    ):
        res = translator.translate("najlepsze prace")
    assert res.query is None
    assert "nieostre" in res.error


@pytest.mark.django_db
def test_invalid_query_retries_then_succeeds():
    responses = [_fake_response('rok = "x'), _fake_response("rok = 2024")]
    with mock.patch.object(translator, "_call_model", side_effect=responses):
        res = translator.translate("prace z 2024")
    assert res.query == "rok = 2024"
    assert res.retried is True
    assert res.attempts == 2


@pytest.mark.django_db
def test_invalid_after_retries_returns_error(settings):
    settings.BPP_AI_MAX_RETRIES = 1
    bad = _fake_response('rok = "x')
    with mock.patch.object(translator, "_call_model", return_value=bad) as call:
        res = translator.translate("prace z 2024")
    assert res.query is None
    assert res.error  # komunikat błędu DjangoQL
    assert call.call_count == 2  # 1 + 1 retry


@pytest.mark.django_db
def test_max_retries_capped_at_two(settings):
    """Spec: default 1, cap 2 — niezależnie od ustawienia, maks. 1 + 2."""
    settings.BPP_AI_MAX_RETRIES = 10
    bad = _fake_response('rok = "x')
    with mock.patch.object(translator, "_call_model", return_value=bad) as call:
        res = translator.translate("prace z 2024")
    assert res.query is None
    assert call.call_count == 3  # 1 + cap(2) retry, nie 1 + 10


@pytest.mark.django_db
def test_budget_check_blocks_retry_mid_loop():
    """budget_check zwraca ok=True przed 1. próbą, ok=False przed 2. —
    retry NIE może zostać wykonany, mimo że 1. próba dała niepoprawny query."""
    statuses = [
        budget.BudgetStatus(ok=True),
        budget.BudgetStatus(ok=False, reason="limit"),
    ]
    bad = _fake_response('rok = "x')
    with mock.patch.object(translator, "_call_model", return_value=bad) as call:
        res = translator.translate(
            "prace z 2024",
            budget_check=mock.Mock(side_effect=statuses),
        )
    assert call.call_count == 1
    assert res.budget_blocked is True
    assert res.error == "limit"
    assert res.query is None


@pytest.mark.django_db
def test_budget_check_blocks_before_first_call():
    """budget_check już zablokowany przy pierwszej iteracji — _call_model
    nigdy nie zostaje wywołany."""
    with mock.patch.object(translator, "_call_model") as call:
        res = translator.translate(
            "prace z 2024",
            budget_check=lambda usage: budget.BudgetStatus(ok=False, reason="limit"),
        )
    call.assert_not_called()
    assert res.budget_blocked is True
    assert res.error == "limit"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query",
    [
        "DROP TABLE bpp_autor",
        "Oto zapytanie: rok = 2024",
        "nie_ma_takiego_pola = 1",
        'rok = "dwa tysiące"',
        "rok = 2024 or " * 500 + "rok = 2024",
    ],
)
def test_validate_query_odrzuca_smieci(query):
    blad, _ = translator.validate_query(query, "rekord")
    assert blad


@pytest.mark.django_db
def test_validate_query_probnie_wykonuje(monkeypatch):
    """Zapytanie poprawne składniowo, które pada dopiero w bazie, też odpada."""
    qs = mock.Mock()
    qs.exists.side_effect = translator.OperationalError("statement timeout")
    monkeypatch.setattr(
        translator,
        "wykonaj_zapytanie",
        lambda *a: mock.Mock(queryset=qs, error=None),
    )
    blad, _ = translator.validate_query("rok = 2024", "rekord")
    assert "za długo" in blad


@pytest.mark.django_db
@pytest.mark.parametrize("puste", ["", "   "])
def test_puste_zapytanie_to_odmowa(puste):
    with mock.patch.object(
        translator, "_call_model", return_value=_fake_response(puste)
    ):
        res = translator.translate("prace")
    assert res.query is None
    assert res.error


@pytest.mark.django_db
def test_model_jezykowy_wybiera_autorow():
    with mock.patch.object(
        translator,
        "_call_model",
        return_value=_fake_response("orcid = None", model="autor"),
    ):
        res = translator.translate("kto nie ma ORCID")
    assert (res.model, res.query, res.error) == ("autor", "orcid = None", None)


@pytest.mark.django_db
def test_zly_wybor_modelu_wraca_do_poprawy():
    """``nazwisko`` jest polem autora, nie rekordu; pominięty model to rekord."""
    odpowiedzi = [
        _fake_response('nazwisko = "Lis"', model=None),
        _fake_response('nazwisko = "Lis"', model="autor"),
    ]
    with mock.patch.object(translator, "_call_model", side_effect=odpowiedzi) as call:
        res = translator.translate("osoby o nazwisku Lis")
    assert "(model=rekord)" in call.call_args_list[1].args[1][0]["content"]
    assert (res.model, res.retried) == ("autor", True)
