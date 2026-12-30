"""Pytania o obsługę BPP: wskazówka albo odpowiedź z dokumentacji zamiast odmowy,
w czacie i w wyszukiwaniu własnymi słowami."""

from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from ai_search import backends, czat, dokumentacja, translator, zglaszanie
from ai_search.forms import MAKS_PYTANIE, MAKS_WIADOMOSC
from ai_search.models import AISearchQuery, Rozmowa
from bpp.const import GR_RAPORTY_WYSWIETLANIE, GR_WPROWADZANIE_DANYCH

SLOT = {"tekst": "Slot to udział autora w pracy.", "strony": ["raport_slotow_autor"]}
DUPLIKATY = {"strony": ["redaktor/duplikaty"], "hasla": "scalanie duplikatów autorów"}
# Pytania właściciela, od których zaczęła się ta funkcja, z parafrazami.
PROSTE_PYTANIA = [
    "co to jest slot",
    "co to sa sloty?",
    "gdzie jest ranking autorów",
    "gdzie znajde ranking autorow",
    "jak dodać publikację",
    "jak dodac nowa prace do bazy",
    "jak wyeksportować do Excela",
    "jak sciagnac wyniki do excela",
]


def _wynik(format, **pola):
    parsed = format(**pola)
    return backends.LLMResult(
        parsed=parsed, usage={"input_tokens": 1}, raw=parsed.model_dump_json()
    )


def _porada(tekst="Otwórz deduplikator autorów i kliknij „Scal”.", zrodla=(1,)):
    return _wynik(dokumentacja.Porada, tekst=tekst, zrodla=list(zrodla))


@pytest.fixture(autouse=True)
def _ai(settings, monkeypatch):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "atrapa"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    monkeypatch.setattr(translator.schema_export, "schema_for_llm", lambda: "SCHEMAT")


@pytest.fixture
def redaktor(client, django_user_model, uczelnia):
    osoba = django_user_model.objects.create_user("redaktor", is_staff=True)
    # Jak na prawdziwym serwerze: redaktor dostaje też grupę raportów
    # (``bpp.system.groups_auto_add``).
    for grupa in (GR_WPROWADZANIE_DANYCH, GR_RAPORTY_WYSWIETLANIE):
        osoba.groups.add(Group.objects.get_or_create(name=grupa)[0])
    client.force_login(osoba)
    client.post(reverse("ai_search:czat"), {"akceptuje": "1"})
    return client


@pytest.fixture
def zgloszenia(mocker):
    return mocker.patch.object(zglaszanie, "capture_message")


@pytest.fixture
def model(monkeypatch):
    """Podstawiony model: odpowiedzi po kolei; zwraca wywołania."""

    def ustaw(*odpowiedzi):
        wywolanie = mock.Mock(side_effect=odpowiedzi)
        monkeypatch.setattr(translator, "_call_model", wywolanie)
        return wywolanie

    return ustaw


@pytest.fixture(params=["formularz", "czat"])
def zapytaj(request, redaktor):
    """Zadaje pytanie w jednym z dwóch widoków; zwraca HTML odpowiedzi."""
    w_czacie = request.param == "czat"

    def _zapytaj(pytanie="co to jest slot"):
        adres = reverse("ai_search:czat" if w_czacie else "ai_search:index")
        r = redaktor.post(adres, {"pytanie": pytanie}, follow=True)
        assert r.status_code == 200
        return r.content.decode()

    _zapytaj.format = czat.OdpowiedzCzatu if w_czacie else backends.DSLQuery
    _zapytaj.w_czacie = w_czacie
    return _zapytaj


@pytest.mark.parametrize("pytanie", PROSTE_PYTANIA)
def test_proste_pytanie_dostaje_odpowiedz_a_nie_odmowe(
    zapytaj, model, zgloszenia, pytanie
):
    model(_wynik(zapytaj.format, wskazowka=SLOT))
    html = zapytaj(pytanie)
    assert "Slot to udział autora w pracy." in html
    # Drogę w menu i adres dopisuje BPP, nie model.
    assert "raport slotów - autor" in html
    assert reverse("raport_slotow:index") in html
    assert zgloszenia.call_args_list == []
    wpis = AISearchQuery.objects.get()
    assert wpis.success and wpis.funkcja == "wskazowka" and not wpis.error
    assert wpis.parametry_funkcji["strony"] == ["raport_slotow_autor"]
    if zapytaj.w_czacie:
        rozmowa = Rozmowa.objects.get()
        assert rozmowa.tury[0]["rodzaj"] == "wskazowka"
        assert not rozmowa.oznaczona


def test_pytanie_o_procedure_odpowiada_dokumentacja(zapytaj, model, zgloszenia):
    wywolania = model(_wynik(zapytaj.format, pomoc=DUPLIKATY), _porada())
    html = zapytaj("jak scalić zdublowanych autorów")
    assert "Otwórz deduplikator autorów" in html
    assert "https://iplweb.github.io/bpp/redaktor/duplikaty/" in html
    assert zgloszenia.call_args_list == []

    pierwsze, drugie = wywolania.call_args_list
    # Drugie pytanie jest małe: bez opisu bazy, tylko fragmenty dokumentacji.
    assert "SCHEMAT" in pierwsze.args[0][0]["text"]
    assert drugie.args[0] == [{"type": "text", "text": dokumentacja.INSTRUKCJA}]
    assert drugie.args[3] is dokumentacja.Porada
    assert "[1] Duplikaty autorów i źródeł" in drugie.args[1][0]["content"]
    wpis = AISearchQuery.objects.get()
    assert wpis.success and len(wpis.odpowiedzi) == 2
    assert wpis.input_tokens == 2  # koszt obu wywołań


def test_adres_zrodla_pochodzi_z_indeksu_nie_od_modelu(zapytaj, model):
    """Model podaje numer fragmentu; zmyślonego numeru nie da się zamienić w link."""
    model(_wynik(zapytaj.format, pomoc=DUPLIKATY), _porada(zrodla=[77]))
    html = zapytaj("jak scalić zdublowanych autorów")
    assert "https://iplweb.github.io/bpp/redaktor/duplikaty/" in html


def test_gdy_dokumentacja_nie_odpowiada_model_dostaje_druga_szanse(zapytaj, model):
    wywolania = model(
        _wynik(zapytaj.format, pomoc=DUPLIKATY),
        _porada(tekst=None, zrodla=()),
        _wynik(zapytaj.format, wskazowka=SLOT),
    )
    assert "Slot to udział autora" in zapytaj()
    assert (
        translator.BEZ_DOKUMENTACJI in wywolania.call_args_list[2].args[1][0]["content"]
    )


def test_w_dokumentacji_szukamy_raz(zapytaj, model, zgloszenia):
    wywolania = model(
        _wynik(zapytaj.format, pomoc=DUPLIKATY),
        _porada(tekst=None, zrodla=()),
        _wynik(zapytaj.format, pomoc=DUPLIKATY),
    )
    assert translator.BLAD_POMOCY in zapytaj("jak scalić autorów")
    assert wywolania.call_count == 3
    assert not AISearchQuery.objects.get().success


def test_nieznane_haslo_bez_wskazanej_strony_nie_kosztuje_drugiego_pytania(
    zapytaj, model
):
    wywolania = model(
        _wynik(zapytaj.format, pomoc={"strony": None, "hasla": "xyzzy qwerty"}),
        _wynik(zapytaj.format, error="Tego BPP nie umie."),
    )
    assert "Tego BPP nie umie." in zapytaj()
    assert wywolania.call_count == 2
    assert wywolania.call_args_list[1].args[3] is zapytaj.format


def test_sprawozdanie_dostaje_gotowe_tabele(zapytaj, model, zgloszenia):
    """BPP-6E: kilka liczb naraz o jednej jednostce."""
    model(
        _wynik(
            zapytaj.format,
            wskazowka={
                "tekst": "Te liczby są w dwóch tabelach.",
                "strony": None,
                "warunek": "rok >= 2021 and rok <= 2026",
            },
        )
    )
    html = zapytaj("suma IF, suma punktów i liczba prac za 100, 140 i 200 pkt")
    assert "Lista prac z sumą punktów i Impact Factor" in html
    assert "pivot_col=koszyk_pk" in html
    assert zgloszenia.call_args_list == []


def test_bledny_warunek_wskazowki_wraca_do_poprawy(zapytaj, model):
    wywolania = model(
        _wynik(zapytaj.format, wskazowka=SLOT | {"warunek": "nie_ma_pola = 1"}),
        _wynik(zapytaj.format, wskazowka=SLOT | {"warunek": "rok = 2024"}),
    )
    assert "postac=table" in zapytaj()
    assert "nie_ma_pola" in wywolania.call_args_list[1].args[1][0]["content"]


def test_zapytanie_wygrywa_ze_wskazowka(redaktor, model):
    """Wskazówka nie zastępuje wyników: pytanie o dane dostaje dane."""
    model(_wynik(backends.DSLQuery, model="rekord", query="rok = 2024", wskazowka=SLOT))
    r = redaktor.post(reverse("ai_search:index"), {"pytanie": "prace z 2024"})
    assert r.status_code == 302 and "query=rok" in r["Location"]


def test_strona_niedostepna_jest_opisana_bez_linku(zapytaj, model, uczelnia):
    uczelnia.pokazuj_raport_slotow_autor = "never"
    uczelnia.save()
    model(_wynik(zapytaj.format, wskazowka=SLOT))
    html = zapytaj()
    assert "Nie masz dostępu do tej strony" in html
    assert reverse("raport_slotow:index") not in html


def test_tekst_modelu_nie_jest_htmlem(zapytaj, model):
    model(_wynik(zapytaj.format, wskazowka={"tekst": "<script>x</script>"}))
    html = zapytaj()
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html


def test_odmowa_dostaje_linki_do_dokumentacji_bez_modelu(zapytaj, model, zgloszenia):
    wywolania = model(_wynik(zapytaj.format, error="Nie umiem."))
    html = zapytaj("jak scalić duplikaty autorów")
    assert "Nie umiem." in html
    assert "Może pomoże dokumentacja:" in html
    assert "https://iplweb.github.io/bpp/redaktor/duplikaty/" in html
    assert wywolania.call_count == 1
    [zgloszenie] = zgloszenia.call_args_list
    assert zgloszenie.kwargs["tags"]["ai_kanal"] == (
        "czat" if zapytaj.w_czacie else "formularz"
    )


def test_wskazowka_w_rozmowie_nie_jest_porazka(redaktor, model):
    """W kolejnej turze model widzi własną wskazówkę, a nie „brak odpowiedzi”."""
    wywolania = model(
        _wynik(czat.OdpowiedzCzatu, wskazowka=SLOT),
        _wynik(czat.OdpowiedzCzatu, model="rekord", query="rok = 2024"),
    )
    r = redaktor.post(reverse("ai_search:czat"), {"pytanie": "co to jest slot"})
    redaktor.post(r["Location"].split("#")[0], {"pytanie": "a prace z 2024?"})
    druga = wywolania.call_args_list[1].args[1][0]["content"]
    assert "Odpowiedź: wskazówka: Slot to udział autora w pracy." in druga
    assert "brak odpowiedzi" not in druga


def test_transkrypt_w_adminie_pokazuje_wskazowke(redaktor, model, admin_client):
    model(_wynik(czat.OdpowiedzCzatu, wskazowka=SLOT))
    redaktor.post(reverse("ai_search:czat"), {"pytanie": "co to jest slot"})
    adres = reverse("admin:ai_search_rozmowa_change", args=[Rozmowa.objects.get().pk])
    html = admin_client.get(adres).content.decode()
    assert "Slot to udział autora w pracy." in html
    assert "Raport slotów - autor" in html


@pytest.mark.parametrize(
    "powod,komunikat",
    [("length", translator.BLAD_UCIETA), ("stop", backends.BLAD_FORMATU)],
)
def test_nieczytelna_odpowiedz_to_nie_odmowa(
    zapytaj, model, zgloszenia, powod, komunikat
):
    odpowiedz = backends.LLMResult(
        parsed=zapytaj.format.blad_formatu(),
        raw='{"wskazowka": {"tekst": "Slot to',
        stop_reason=powod,
        nieczytelna=True,
    )
    model(odpowiedz)
    assert komunikat in zapytaj()
    [zgloszenie] = zgloszenia.call_args_list
    assert zgloszenie.kwargs["tags"]["ai_search"] == zglaszanie.NIECZYTELNA
    assert zgloszenie.kwargs["fingerprint"] == ["ai-search", zglaszanie.NIECZYTELNA]


def test_odmowa_po_odrzuconym_zapytaniu_to_bledne_zapytanie(
    zapytaj, model, zgloszenia, settings
):
    settings.BPP_AI_MAX_RETRIES = 1
    model(
        _wynik(zapytaj.format, model="rekord", query="nie_ma_pola = 1"),
        _wynik(zapytaj.format, error="Nie da się."),
    )
    zapytaj("prace z polem, którego nie ma")
    [zgloszenie] = zgloszenia.call_args_list
    assert zgloszenie.kwargs["tags"]["ai_search"] == zglaszanie.BLEDNE_ZAPYTANIE


def test_wiadomosc_w_czacie_moze_byc_dluzsza_niz_pytanie_w_formularzu(redaktor, model):
    """BPP-6E urywało się na 500 znakach, w połowie listy liczb."""
    wywolania = model(_wynik(czat.OdpowiedzCzatu, wskazowka=SLOT))
    dluga = "liczba publikacji " * 60
    assert MAKS_PYTANIE < len(dluga) < MAKS_WIADOMOSC
    redaktor.post(reverse("ai_search:czat"), {"pytanie": dluga})
    assert dluga.strip() in wywolania.call_args.args[1][0]["content"]
    assert Rozmowa.objects.get().tury[0]["rodzaj"] == "wskazowka"


def test_prompt_nie_kaze_odmawiac_pytan_o_obsluge():
    [blok] = translator.prompts.build_system("SCHEMAT", czat.OPIS_DLA_MODELU)
    tekst = blok["text"]
    assert "POMOC — pytania o obsługę BPP" in tekst
    assert "charakter_formalny.streszczenie = False" in tekst
    # Dawna reguła, przez którą takie pytania kończyły się odmową.
    assert "Zwracasz tylko wyszukiwanie" not in tekst
    assert "pytanie o obsługę\n  BPP lub o pojęcie" in tekst
