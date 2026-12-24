"""Ustawienia AI osobne dla każdej uczelni oraz dziennik odpowiedzi."""

from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import pytest
from django.contrib import admin
from django.urls import reverse
from model_bakery import baker

from ai_search import backends, budget, config, pricing, translator, ustawienia
from ai_search.admin_inlines import UstawieniaAIForm
from ai_search.models import AISearchQuery, UstawieniaAI
from bpp.models import Uczelnia

KLUCZ_SERWERA = "klucz" + "-serwera"
KLUCZ_UCZELNI = "klucz" + "-uczelni"


@pytest.fixture(autouse=True)
def _serwer(settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = ""
    settings.BPP_AI_BASE_URL = "https://serwer.example/v1"
    settings.BPP_AI_API_KEY = KLUCZ_SERWERA
    settings.BPP_AI_PRICE_INPUT = "77"
    settings.BPP_AI_PRICE_OUTPUT = "77"
    settings.BPP_AI_DAILY_BUDGET_PLN = "10"
    settings.BPP_AI_MONTHLY_BUDGET_PLN = "100"


@pytest.fixture
def druga(db):
    return baker.make(Uczelnia, skrot="U2", nazwa="Druga")


def _wlasny(uczelnia, **kw):
    dane = {"tryb": "wlasny", "zestaw": "deepseek-flash", "klucz_api": KLUCZ_UCZELNI}
    return UstawieniaAI.objects.create(uczelnia=uczelnia, **(dane | kw))


def test_wlasny_klucz_nie_dziedziczy_po_serwerze(uczelnia, settings):
    """Klucz, adres i ceny serwera nie mogą się zmieszać z dostawcą uczelni."""
    _wlasny(uczelnia)
    with ustawienia.dla_uczelni(uczelnia), mock.patch("openai.OpenAI") as klient:
        backends.get_backend()._client()
        assert klient.call_args.kwargs["api_key"] == KLUCZ_UCZELNI
        assert klient.call_args.kwargs["base_url"] == "https://api.deepseek.com"
        ceny = settings.BPP_AI_PRICING["deepseek-flash"]
        assert pricing.active_prices() == ceny
        assert config.is_configured()
    assert ustawienia.biezace().api_key == KLUCZ_SERWERA


def test_wlasny_bez_klucza_nie_uzywa_klucza_z_serwera(uczelnia, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KLUCZ_SERWERA)
    _wlasny(uczelnia, zestaw="claude-haiku-5-5", klucz_api="")
    with ustawienia.dla_uczelni(uczelnia):
        assert not config.is_configured()


def test_wlasny_klucz_dziala_przy_wylaczonym_serwerze(uczelnia, druga, settings):
    settings.BPP_AI_SEARCH_ENABLED = False
    _wlasny(uczelnia)
    with ustawienia.dla_uczelni(uczelnia):
        assert config.is_configured()
    with ustawienia.dla_uczelni(druga):
        assert not config.is_configured()


def test_uczelnia_wylacza_u_siebie(uczelnia, druga, settings):
    settings.BPP_AI_PRICE_INPUT = settings.BPP_AI_PRICE_OUTPUT = ""
    UstawieniaAI.objects.create(uczelnia=uczelnia, tryb="wylaczone")
    with ustawienia.dla_uczelni(uczelnia):
        assert "ustawieniach uczelni" in config.configuration_state().reason
    with ustawienia.dla_uczelni(druga):
        assert config.is_configured()


def _budzet(uczelnia):
    with ustawienia.dla_uczelni(uczelnia):
        return budget.check_budget().ok


def test_wlasne_klucze_maja_osobne_limity(uczelnia, druga):
    _wlasny(uczelnia, limit_dzienny_pln=5)
    _wlasny(druga, limit_dzienny_pln=5)
    baker.make(AISearchQuery, uczelnia=uczelnia, wlasny_klucz=True, cost_pln=6)
    assert not _budzet(uczelnia)
    assert _budzet(druga)


def test_klucz_serwera_ma_wspolny_limit(uczelnia, druga):
    """Uczelnia nie może sama podnieść limitu na cudzym (serwera) kluczu."""
    UstawieniaAI.objects.create(uczelnia=uczelnia, limit_dzienny_pln=1000)
    baker.make(AISearchQuery, uczelnia=druga, cost_pln=11)
    assert not _budzet(uczelnia)


def test_koszt_wlasnego_klucza_nie_obciaza_serwera(uczelnia, druga):
    baker.make(AISearchQuery, uczelnia=uczelnia, wlasny_klucz=True, cost_pln=500)
    assert _budzet(druga)


def test_uczelnia_zaostrza_limit_serwera(uczelnia):
    UstawieniaAI.objects.create(uczelnia=uczelnia, limit_miesieczny_pln=2)
    baker.make(AISearchQuery, uczelnia=uczelnia, cost_pln=3)
    assert not _budzet(uczelnia)


def test_klucz_jest_szyfrowany_i_nie_wycieka_w_repr(uczelnia):
    from django.db import connection

    _wlasny(uczelnia)
    with connection.cursor() as cur:
        cur.execute("SELECT klucz_api FROM ai_search_ustawieniaai")
        assert KLUCZ_UCZELNI not in cur.fetchone()[0]
    assert KLUCZ_UCZELNI not in repr(ustawienia.oblicz(uczelnia))


def _formularz(instancja, **dane):
    domyslne = {
        "tryb": "wlasny",
        "zestaw": "mistral-5-flash",
        "rodzaj_api": "mistral",
    }
    return UstawieniaAIForm(domyslne | dane, instance=instancja)


def test_formularz_pusty_klucz_zostawia_zapisany(uczelnia):
    zapisane = _wlasny(uczelnia, zestaw="mistral-5-flash")
    form = _formularz(zapisane)
    assert form.is_valid(), form.errors
    assert form.save().klucz_api == KLUCZ_UCZELNI
    assert KLUCZ_UCZELNI not in form.as_p()


def test_formularz_zmiana_dostawcy_wymaga_nowego_klucza(uczelnia):
    form = _formularz(
        _wlasny(uczelnia, zestaw="mistral-5-flash"), zestaw="deepseek-flash"
    )
    assert "klucz_api" in form.errors


def test_formularz_zmiana_modelu_tego_samego_dostawcy_zostawia_klucz(uczelnia):
    zapisane = _wlasny(uczelnia, zestaw="mistral-5-flash")
    form = _formularz(zapisane, zestaw="mistral-5-nano")
    assert form.is_valid(), form.errors
    assert form.save().klucz_api == KLUCZ_UCZELNI


def test_formularz_nowy_adres_wymaga_nowego_klucza(uczelnia):
    """Podmiana adresu nie może wysłać zapisanego klucza na obcy serwer."""
    form = _formularz(
        _wlasny(uczelnia, zestaw="mistral-5-flash"),
        zestaw="inny",
        model="mistral-5-flash",
        adres_api="https://obcy.example/v1",
    )
    assert "klucz_api" in form.errors


@pytest.mark.parametrize(
    "dane,bledy",
    [
        ({"model": "mistral-small-2603", "klucz_api": "x"}, set()),
        ({"model": "", "klucz_api": "x"}, {"model", "cena_wejscia_usd"}),
        ({"model": "nieznany", "klucz_api": "x"}, {"cena_wejscia_usd"}),
        (
            {
                "model": "nieznany",
                "klucz_api": "x",
                "cena_wejscia_usd": "1",
                "cena_wyjscia_usd": "2",
            },
            set(),
        ),
        (
            {"rodzaj_api": "openai", "model": "q", "adres_api": "http://ollama:1/v1"},
            set(),
        ),
        (
            {
                "rodzaj_api": "openai",
                "model": "q",
                "cena_wejscia_usd": "0",
                "cena_wyjscia_usd": "0",
            },
            {"adres_api"},
        ),
    ],
)
def test_formularz_inny_model(uczelnia, dane, bledy):
    form = _formularz(UstawieniaAI(uczelnia=uczelnia), zestaw="inny", **dane)
    assert set(form.errors) == bledy
    if not bledy:
        form.save()
        with ustawienia.dla_uczelni(uczelnia):
            assert config.configuration_state().reason == ""


@pytest.mark.parametrize("zestaw", [z for z in UstawieniaAI.Zestaw if z != "inny"])
def test_kazdy_gotowy_zestaw_dziala_z_samym_kluczem(uczelnia, zestaw):
    _wlasny(uczelnia, zestaw=zestaw)
    with ustawienia.dla_uczelni(uczelnia):
        assert config.is_configured()
        assert backends.active_model() == zestaw


def test_zapis_na_stronie_uczelni(admin_client, uczelnia):
    adres = reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk])
    assert "ustawienia_ai-0-klucz_api" in admin_client.get(adres).content.decode()


def _wynik(query, raw):
    return backends.LLMResult(
        parsed=backends.DSLQuery(query=query, error=None),
        usage={"input_tokens": 1000, "output_tokens": 10},
        raw=raw,
    )


@pytest.mark.parametrize("awaria", [False, True])
def test_dziennik_zapisuje_kazda_odpowiedz(admin_client, uczelnia, awaria, settings):
    """Odrzucona próba i awaria też kosztują, więc też są w dzienniku."""
    settings.BPP_AI_PRICE_INPUT = settings.BPP_AI_PRICE_OUTPUT = ""
    settings.BPP_AI_MAX_RETRIES = 1
    druga_proba = RuntimeError("tajne") if awaria else _wynik("rok = 2024", "druga")
    with (
        mock.patch(
            "ai_search.translator._call_model",
            side_effect=[_wynik("nie_ma = 1", "pierwsza"), druga_proba],
        ),
        mock.patch("ai_search.views.fx.usd_to_pln_rate", return_value=Decimal("4")),
        mock.patch("ai_search.views.rollbar.report_exc_info"),
    ):
        admin_client.post(
            reverse("ai_search:index"), {"model": "rekord", "pytanie": "z 2024"}
        )
    log = AISearchQuery.objects.get()
    assert log.uczelnia == uczelnia
    assert log.dostawca == "mistral"
    assert log.odpowiedzi[0]["odpowiedz"] == "pierwsza"
    assert "nie_ma" in log.odpowiedzi[0]["odrzucono"]
    assert log.success is not awaria
    assert log.input_tokens == (1000 if awaria else 2000)
    assert log.cost_pln > 0
    if awaria:
        assert log.error == "Awaria usługi AI: RuntimeError"
    else:
        assert log.odpowiedzi[1]["odpowiedz"] == "druga"
    strona = admin_client.get(
        reverse("admin:ai_search_aisearchquery_change", args=[log.pk])
    )
    assert "pierwsza" in strona.content.decode()


def test_redaktor_widzi_tylko_dziennik_swojej_uczelni(uczelnia, druga, rf):
    baker.make(AISearchQuery, uczelnia=druga)
    swoje = baker.make(AISearchQuery, uczelnia=uczelnia)
    request = rf.get("/")
    request._uczelnia = uczelnia
    model_admin = admin.site._registry[AISearchQuery]
    request.user = SimpleNamespace(is_superuser=False)
    assert list(model_admin.get_queryset(request)) == [swoje]
    request.user = SimpleNamespace(is_superuser=True)
    assert model_admin.get_queryset(request).count() == 2


def test_awaria_tlumaczenia_niesie_wynik():
    with mock.patch("ai_search.translator.prompts.build_system", side_effect=OSError):
        with (
            mock.patch("ai_search.translator.schema_export.schema_for_llm"),
            pytest.raises(translator.AwariaTlumaczenia) as exc,
        ):
            translator.translate("x", "rekord")
    assert exc.value.result.odpowiedzi == []


@pytest.mark.parametrize(
    "zestaw,klasa", [("mistral-5-flash", "closed"), ("inny", "open")]
)
def test_inny_model_zwiniety_gdy_nieuzywany(admin_client, uczelnia, zestaw, klasa):
    _wlasny(uczelnia, zestaw=zestaw, model="mistral-small-2603")
    tresc = admin_client.get(
        reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk])
    ).content.decode()
    sekcja = tresc[: tresc.index(">Inny model<")].rsplit("<fieldset", 1)[1]
    assert f"grp-{klasa}" in sekcja


def test_limit_pokazuje_liczbe_pytan(uczelnia, settings):
    pomoc = (
        UstawieniaAIForm(
            instance=UstawieniaAI(uczelnia=uczelnia, limit_dzienny_pln=Decimal("20"))
        )
        .fields["limit_dzienny_pln"]
        .help_text
    )
    assert "Puste = 10 zł" in pomoc
    assert "Mistral 5 Flash: 20 zł wystarcza" in pomoc
    # Widać tylko wybrany model, pozostałe czekają ukryte na zmianę wyboru.
    assert '"mistral-5-flash"><br>' in pomoc
    assert pomoc.count(" hidden>") == len(UstawieniaAI.ZESTAWY) - 1


def test_opis_trybu_podaje_model_serwera(uczelnia, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_MODEL = "mistral-5-nano"
    settings.BPP_AI_API_KEY = "k"

    def opis():
        formularz = UstawieniaAIForm(instance=UstawieniaAI(uczelnia=uczelnia))
        return formularz.fields["tryb"].help_text

    assert "teraz model mistral-5-nano" in opis()
    settings.BPP_AI_SEARCH_ENABLED = False
    assert "nie ma skonfigurowanego AI" in opis()


def test_ile_pytan_zgadza_sie_ze_zmierzonym_kosztem():
    """Zmierzone: 0,0277 zł pierwsze pytanie, ok. 0,004 zł kolejne."""
    bez_cache, z_cache = pricing.ile_pytan(
        "mistral-5-flash", Decimal(10), Decimal("4.15")
    )
    assert 330 < bez_cache < 390
    assert 2000 < z_cache < 2700
