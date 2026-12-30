"""Postęp pytania do AI: etapy, licznik tokenów, kierunek odpowiedzi, kanał."""

import json
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import pytest
import redis
from django.urls import reverse

from ai_search import backends, postep, translator
from ai_search.models import AISearchQuery
from long_running.authorizers import authorize_operation_channel

pytestmark = pytest.mark.django_db
SYSTEM = [{"type": "text", "text": "REGULY"}]
PYTANIE = [{"role": "user", "content": "prace z 2024"}]


@pytest.fixture
def wyslane(monkeypatch):
    """Wiadomości wysłane na kanał strony."""
    lista = []
    monkeypatch.setattr(
        postep,
        "_send",
        lambda kanal, dane: lista.append(
            (kanal, {k: v for k, v in dane["ai_postep"].items() if k != "pytanie"})
        ),
    )
    monkeypatch.setattr(postep, "ODSTEP_LICZNIKA_S", 0)
    return lista


@pytest.mark.parametrize(
    "tresc,oczekiwane",
    [
        ("", {}),
        ("to nie JSON", {}),
        ("[1", {}),
        ('{"model": "autor", "query": null', {}),
        (
            '{"model": "rekord", "query": "rok = 20',
            {"kierunek": "rekord", "tekst": "rok = 20"},
        ),
        ('{"query": "rok', {"kierunek": "rekord", "tekst": "rok"}),
        (
            '{"wskazowka": {"tekst": "Slot to ud',
            {"kierunek": "pomoc", "tekst": "Slot to ud"},
        ),
        (
            '{"pomoc": {"strony": ["redaktor/duplikaty"], "hasla": "scalanie au',
            {"kierunek": "dokumentacja", "tekst": "scalanie au"},
        ),
        # Odpowiedź ułożona z dokumentacji (``dokumentacja.Porada``).
        ('{"tekst": "Otwórz dedu', {"kierunek": "pomoc", "tekst": "Otwórz dedu"}),
        # Zapytanie obok pustej wskazówki to nadal zapytanie.
        (
            '{"wskazowka": null, "query": "rok = 20',
            {"kierunek": "rekord", "tekst": "rok = 20"},
        ),
        (
            '{"model": "autor", "query": "orcid',
            {"kierunek": "autor", "tekst": "orcid"},
        ),
        (
            '{"osoby": null, "dopytaj": "Według cz',
            {"kierunek": "pytanie", "tekst": "Według cz"},
        ),
        (
            '{"model": null, "query": null, "error": "Nie um',
            {"kierunek": "odmowa", "tekst": "Nie um"},
        ),
        (
            '{"query": null, "error": null, "funkcja": {"nazwa": "zest',
            {"kierunek": "strona", "tekst": ""},
        ),
    ],
)
def test_kierunek_z_urwanej_odpowiedzi(tresc, oczekiwane):
    assert postep.kierunek(tresc) == oczekiwane


def test_kanalu_slucha_tylko_wlasciciel(django_user_model):
    ja = django_user_model.objects.create_user("ja")
    ktos = django_user_model.objects.create_user("ktos")
    kanal = postep.nazwa_kanalu(ja, uuid.uuid4())
    assert authorize_operation_channel(ja, kanal)
    assert not authorize_operation_channel(ktos, kanal)
    assert not authorize_operation_channel(None, kanal)


def test_awaria_redisa_nie_przerywa_pytania(monkeypatch):
    wysylka = mock.Mock(side_effect=redis.ConnectionError("brak"))
    monkeypatch.setattr(postep, "_send", wysylka)
    p = postep.Postep("ai_search.1.x")
    p.etap("czekanie")
    p.etap("sprawdzanie")
    assert wysylka.call_count == 1  # po awarii już nie próbuje
    assert p.ze_skryptu  # skrypt nadal czeka na JSON


def _kawalek(tresc=None, powod=None, usage=None, bez_wyboru=False):
    wybor = SimpleNamespace(delta=SimpleNamespace(content=tresc), finish_reason=powod)
    return SimpleNamespace(choices=[] if bez_wyboru else [wybor], usage=usage)


def _klient_ze_strumieniem(kawalki):
    klient = mock.Mock()
    strumien = mock.MagicMock()
    strumien.__enter__.return_value = iter(kawalki)
    strumien.__exit__.return_value = False
    klient.chat.completions.create.return_value = strumien
    return klient


def _strumien_openai(settings, kawalki):
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    klient = _klient_ze_strumieniem(kawalki)
    with mock.patch("openai.OpenAI", return_value=klient):
        wynik = backends.get_backend().call(SYSTEM, PYTANIE, postep.Postep("k"))
    return wynik, klient.chat.completions.create.call_args.kwargs


def test_strumien_sklada_odpowiedz_i_zuzycie(settings, wyslane):
    """Rozumowanie (lista części, Mistral 5) liczy się do tokenów, ale nie
    trafia do odpowiedzi; zużycie przychodzi w kawałku bez ``choices``."""
    usage = SimpleNamespace(
        prompt_tokens=50,
        completion_tokens=30,
        prompt_tokens_details=SimpleNamespace(cached_tokens=40),
    )
    mysl = {"type": "thinking", "thinking": [{"type": "text", "text": "x" * 40}]}
    wynik, parametry = _strumien_openai(
        settings,
        [
            _kawalek([mysl]),
            _kawalek('{"model": "rekord", "query": "rok '),
            _kawalek([{"type": "text", "text": '= 2024"}'}]),
            _kawalek(None, powod="stop"),
            _kawalek(usage=usage, bez_wyboru=True),
        ],
    )
    assert parametry["stream"] is True
    assert parametry["stream_options"] == {"include_usage": True}
    assert (wynik.parsed.model, wynik.parsed.query) == ("rekord", "rok = 2024")
    assert wynik.stop_reason == "stop"
    assert wynik.usage == {
        "input_tokens": 10,
        "output_tokens": 30,
        "cache_read_tokens": 40,
        "cache_write_tokens": 0,
    }
    dane = [d for _kanal, d in wyslane]
    assert dane[0] == {"etap": "odbieranie", "tokeny": 10}
    assert dane[-1]["tekst"] == "rok = 2024"


def test_strumien_bez_zuzycia_nie_jest_za_darmo(settings, wyslane):
    """Zerowe zużycie wyłączyłoby limity kosztów."""
    wynik, _ = _strumien_openai(settings, [_kawalek('{"query": "rok = 2024"}')])
    assert wynik.usage["input_tokens"] > 0
    assert wynik.usage["output_tokens"] > 0


def test_strumien_anthropic(settings, wyslane):
    settings.BPP_AI_BACKEND = "anthropic"
    settings.BPP_AI_API_KEY = "zmyslony" + "-klucz"
    odpowiedz = mock.Mock(
        parsed_output=backends.DSLQuery(query="rok = 2024"), stop_reason="end_turn"
    )
    odpowiedz.usage = mock.Mock(
        input_tokens=5,
        output_tokens=7,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
    )
    strumien = mock.MagicMock()
    strumien.__enter__.return_value = strumien
    strumien.__exit__.return_value = False
    strumien.__iter__.return_value = iter(
        [
            SimpleNamespace(type="message_start"),
            SimpleNamespace(type="text", text='{"query": "rok = 2024"}'),
        ]
    )
    strumien.get_final_message.return_value = odpowiedz
    klient = mock.Mock()
    klient.messages.stream.return_value = strumien
    with mock.patch("anthropic.Anthropic", return_value=klient):
        wynik = backends.get_backend().call(SYSTEM, PYTANIE, postep.Postep("k"))
    assert wynik.parsed.query == "rok = 2024"
    assert wynik.usage["output_tokens"] == 7
    assert wyslane[0][1]["kierunek"] == "rekord"


def test_etapy_z_poprawka(wyslane, monkeypatch):
    def odpowiedz(query):
        parsed = backends.DSLQuery(model="rekord", query=query)
        return backends.LLMResult(
            parsed=parsed,
            usage={"input_tokens": 3, "cache_read_tokens": 4, "output_tokens": 5},
            raw=parsed.model_dump_json(),
        )

    monkeypatch.setattr(translator.schema_export, "schema_for_llm", lambda: "SCHEMAT")
    odpowiedzi = [odpowiedz('rok = "x'), odpowiedz("rok = 2024")]
    with mock.patch.object(translator, "_call_model", side_effect=odpowiedzi):
        translator.translate("prace z 2024", postep=postep.Postep("k"))

    dane = [d for _kanal, d in wyslane]
    assert [d["etap"] for d in dane] == [
        "czekanie",
        "odbieranie",
        "sprawdzanie",
        "poprawianie",
        "odbieranie",
        "sprawdzanie",
    ]
    assert (dane[1]["tokeny"], dane[1]["wyslane"]) == (5, 7)
    assert dane[3]["tekst"]  # powód poprawki


@pytest.fixture
def ai_wlaczone(settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "atrapa"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"


def _zapytaj(client, strona):
    wynik = translator.TranslationResult(query="rok = 2024", model="rekord")
    with mock.patch("ai_search.views.translator.translate", return_value=wynik):
        return client.post(
            reverse("ai_search:index"),
            {"pytanie": "prace z 2024"},
            headers={"X-BPP-AI-Strona": strona},
        )


def test_widok_odpowiada_skryptowi_adresem(
    ai_wlaczone, admin_client, admin_user, wyslane
):
    strona = str(uuid.uuid4())
    r = _zapytaj(admin_client, strona)
    assert r.status_code == 200
    assert json.loads(r.content)["adres"].startswith(reverse("bpp:zapytanie"))
    assert wyslane == [
        (f"ai_search.{admin_user.pk}.{strona}", {"etap": "otwieranie", "tekst": ""})
    ]
    assert AISearchQuery.objects.get().success


def test_zly_identyfikator_strony_to_zwykle_wyslanie(
    ai_wlaczone, admin_client, wyslane
):
    assert _zapytaj(admin_client, "cudzy.kanal").status_code == 302
    assert wyslane == []


def test_kazde_wyswietlenie_ma_wlasny_kanal(ai_wlaczone, admin_client, admin_user):
    url = reverse("ai_search:index")
    kanaly = [admin_client.get(url).context["extraChannels"] for _ in range(2)]
    assert kanaly[0] != kanaly[1]
    assert authorize_operation_channel(admin_user, kanaly[0][0])


def test_wiadomosc_niesie_numer_pytania(rf, admin_user, monkeypatch):
    """Po „Anuluj” strona pomija wiadomości porzuconego pytania."""
    wysylka = mock.Mock()
    monkeypatch.setattr(postep, "_send", wysylka)
    request = rf.post(
        "/",
        headers={"X-BPP-AI-Strona": str(uuid.uuid4()), "X-BPP-AI-Pytanie": "7"},
    )
    request.user = admin_user
    postep.Postep.z_zadania(request).etap("czekanie")
    assert wysylka.call_args.args[1]["ai_postep"]["pytanie"] == "7"


def test_koncowy_licznik_ma_koszt(settings, wyslane, monkeypatch):
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = "mistral-5-flash"
    monkeypatch.setattr(postep.fx, "usd_to_pln_rate", lambda: Decimal("4"))
    monkeypatch.setattr(
        postep.pricing, "cost_usd_from_usage", lambda *a: Decimal("0.001")
    )
    zuzycie = {"input_tokens": 9, "output_tokens": 3}
    postep.Postep("k").koniec_odpowiedzi(zuzycie, "")
    assert "koszt" not in wyslane.pop()[1]  # tylko dla superużytkownika
    postep.Postep("k", pokaz_koszt=True).koniec_odpowiedzi(zuzycie, "")
    [(_kanal, dane)] = wyslane
    assert (dane["tokeny"], dane["wyslane"], dane["koszt"]) == (3, 9, "0.004")
