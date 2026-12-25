from datetime import UTC, datetime

import pytest
import time_machine

from ai_search import prompts
from ai_search.prompts import FEW_SHOT, HARD_RULES, build_system
from bpp.tests.util import any_ciagle
from bpp.views.zapytanie import wykonaj_zapytanie

SCHEMA_TEXT = (
    "# DjangoQL schema\n"
    "# Negate with != / !~ / not in / not startswith / not endswith.\n"
    "start model: bpp.rekord\n\n"
    "bpp.rekord:\n  rok  int  e.g. rok = 2024\n"
)


def test_build_system_has_cache_control_on_last_block():
    blocks = build_system(SCHEMA_TEXT, "rekord")
    assert blocks[-1]["cache_control"] == {"type": "ephemeral"}
    assert blocks[-1]["type"] == "text"


def test_build_system_embeds_schema_verbatim_not_json_dumped():
    blocks = build_system(SCHEMA_TEXT, "rekord")
    text = blocks[-1]["text"]
    # schemat jest stringiem wklejonym wprost — nie ma otaczających cudzysłowów
    # jak przy json.dumps(schema_text).
    assert SCHEMA_TEXT in text
    assert f'"{SCHEMA_TEXT}"' not in text
    assert f"'{SCHEMA_TEXT}'" not in text


def test_build_system_has_negation_reminder():
    blocks = build_system(SCHEMA_TEXT, "rekord")
    text = blocks[-1]["text"]
    assert "not startswith" in text


def test_build_system_includes_few_shot_for_model_key():
    blocks = build_system(SCHEMA_TEXT, "autor")
    text = blocks[-1]["text"]
    pl, dsl = FEW_SHOT["autor"][0]
    assert pl in text
    assert dsl in text


def test_hard_rules_is_short_and_does_not_duplicate_grammar_legend():
    # HARD_RULES nie powinno duplikowac calej legendy operatorow (to robi
    # naglowek compact-schematu) - tylko framing zadania + krotkie
    # przypomnienie o negacji.
    assert len(HARD_RULES.splitlines()) <= 12
    assert "query" in HARD_RULES
    assert "error" in HARD_RULES


def test_few_shot_covers_both_models():
    assert FEW_SHOT["rekord"]
    assert FEW_SHOT["autor"]
    for examples in FEW_SHOT.values():
        for pl, dsl in examples:
            assert isinstance(pl, str) and pl
            assert isinstance(dsl, str) and dsl


@pytest.mark.parametrize("model_key", ["rekord", "autor"])
def test_prompt_podaje_dzisiejsza_date(model_key):
    """Bez niej model nie wie, co znaczy „w tym miesiącu”. Data warszawska:
    o 23:30 UTC w Polsce jest już następny dzień."""
    with time_machine.travel(datetime(2026, 3, 31, 23, 30, tzinfo=UTC), tick=False):
        tekst = prompts.build_system("SCHEMAT", model_key)[0]["text"]
    assert "Dzisiaj jest 2026-04-01." in tekst
    assert tekst.index("Dzisiaj jest") > tekst.index("PRZYKŁADY:")  # cache


@pytest.mark.django_db
def test_temat_z_podpowiedzi_dla_modelu_szuka_w_slowach_kluczowych(denorms):
    """Pola, które podpowiada prompt, działają; praca nie powtarza się mimo
    kilku pasujących słów."""
    ze_slowem = any_ciagle(tytul_oryginalny="Uprawa buraka")
    ze_slowem.slowa_kluczowe.add("gleba", "gleby lekkie")
    any_ciagle(tytul_oryginalny="Barwy gleby")
    any_ciagle(tytul_oryginalny="Teoria grafów")
    denorms.flush()

    wynik = wykonaj_zapytanie(
        "rekord", 'tytul_oryginalny ~ "gleb" or slowa_kluczowe.name ~ "gleb"'
    )
    assert wynik.error is None
    assert sorted(r.tytul_oryginalny for r in wynik.queryset) == [
        "Barwy gleby",
        "Uprawa buraka",
    ]
