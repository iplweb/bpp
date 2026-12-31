"""Funkcje BPP otwierane z wyszukiwania „własnymi słowami” (bez modelu)."""

import json
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.messages import get_messages
from django.db import OperationalError
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from pydantic import ValidationError

from ai_search import backends, czat, dokumentacja, funkcje, prompts, translator
from ai_search.models import AISearchQuery
from bpp import const
from bpp.models import (
    Charakter_Formalny,
    Jednostka,
    OpcjaWyswietlaniaField,
    Uczelnia,
)
from bpp.models.uczelnia import do_roku_default
from bpp.tests.util import any_autor, any_ciagle

RANKING = "ranking_autorow"


def ranking(**parametry):
    return funkcje.ParametryRankinguAutorow(nazwa=RANKING, **parametry)


@pytest.fixture
def request_admina(rf, admin_user, uczelnia):
    request = rf.get("/")
    request.user = admin_user
    return request


@pytest.fixture
def jednostki(uczelnia):
    """Wydział z dwiema klinikami i jednostką wyłączoną z rankingu."""
    Uczelnia.objects.filter(pk=uczelnia.pk).update(uzywaj_wydzialow=True)

    def jednostka(nazwa, **kw):
        return baker.make(
            Jednostka, nazwa=nazwa, skrot=nazwa[:12], uczelnia=uczelnia, **kw
        )

    wydzial = jednostka("Wydział Lekarski")
    for nazwa in ("Klinika Kardiologii", "II Klinika Kardiologii", "Zakład Onkologii"):
        jednostka(nazwa, parent=wydzial)
    jednostka("Zakład Ukryty", parent=wydzial, wchodzi_do_rankingu_autorow=False)
    return {j.nazwa: j.pk for j in Jednostka.objects.all()}


def _rozbij(adres):
    czesci = urlsplit(adres)
    return czesci.path, {k: v[0] for k, v in parse_qs(czesci.query).items()}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "parametry,od,do",
    [
        ({}, None, None),
        ({"od_roku": 2021, "do_roku": 2023}, 2021, 2023),
        ({"od_roku": 2022}, 2022, timezone.localdate().year),
    ],
)
def test_lata(request_admina, parametry, od, do):
    domyslny = do_roku_default(request=request_admina)
    sciezka, _ = _rozbij(funkcje.otworz(request_admina, ranking(**parametry)).adres)
    assert sciezka == reverse(
        "bpp:ranking-autorow", args=(od or domyslny, do or domyslny)
    )


@pytest.mark.django_db
def test_do_roku_zaczyna_od_najstarszej_pracy(request_admina, denorms):
    any_ciagle(rok=2015)
    denorms.flush()
    cel = funkcje.otworz(request_admina, ranking(do_roku=2020))
    assert "/2015/2020/" in cel.adres
    assert "2015–2020" in cel.opis


@pytest.mark.django_db
@pytest.mark.parametrize(
    "od,do", [(2024, 2020), (20, 2024), (2020, 99999), (3000, None), (-1, 2020)]
)
def test_lata_bez_sensu_to_blad(request_admina, od, do):
    cel = funkcje.otworz(request_admina, ranking(od_roku=od, do_roku=do))
    assert not cel.adres
    assert "Nie mogę otworzyć rankingu" in cel.blad


@pytest.mark.django_db
@pytest.mark.parametrize(
    "wedlug,kolumna,opis",
    [
        (None, "-punkty_kbn_sum", "suma punktów MNiSW"),
        ("impact_factor", "-impact_factor_sum", "suma Impact Factor"),
        ("cytowania", "-liczba_cytowan_sum", "liczba cytowań"),
    ],
)
def test_kolejnosc(request_admina, wedlug, kolumna, opis):
    cel = funkcje.otworz(request_admina, ranking(wedlug=wedlug))
    assert _rozbij(cel.adres)[1]["sort"] == kolumna
    assert opis in cel.opis


@pytest.mark.django_db
@pytest.mark.parametrize("wartosc", [True, False])
def test_rozbicie_na_jednostki_jak_w_formularzu(request_admina, uczelnia, wartosc):
    uczelnia.ranking_autorow_rozbij_domyslnie = wartosc
    uczelnia.save()
    cel = funkcje.otworz(request_admina, ranking())
    assert _rozbij(cel.adres)[1]["rozbij_na_jednostki"] == str(wartosc)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa,parametr,trafiona",
    [
        ("Klinika Kardiologii", "jednostka", "Klinika Kardiologii"),
        ("zakład onkologii", "jednostka", "Zakład Onkologii"),
        ("Onkologia", "jednostka", "Zakład Onkologii"),
        ("Wydział Lekarski", "wydzial", "Wydział Lekarski"),
    ],
)
def test_jednostka_po_nazwie(request_admina, jednostki, nazwa, parametr, trafiona):
    cel = funkcje.otworz(request_admina, ranking(jednostka=nazwa))
    parametry = _rozbij(cel.adres)[1]
    assert parametry[parametr] == str(jednostki[trafiona])
    assert not {"jednostka", "wydzial"} - {parametr} & set(parametry)
    assert trafiona in cel.opis


@pytest.mark.django_db
def test_kilka_jednostek_daje_wybor(request_admina, jednostki):
    cel = funkcje.otworz(request_admina, ranking(jednostka="Kardiologia"))
    assert not cel.adres
    assert [n for n, _ in cel.wybor] == [
        "II Klinika Kardiologii",
        "Klinika Kardiologii",
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", ["Zakład Astrologii", "Zakład Ukryty"])
def test_nieznana_jednostka_to_blad_a_nie_pelny_ranking(
    request_admina, jednostki, nazwa
):
    cel = funkcje.otworz(request_admina, ranking(jednostka=nazwa))
    assert not cel.adres and not cel.wybor
    assert nazwa in cel.blad


@pytest.mark.parametrize(
    "funkcja",
    [
        {"nazwa": "usun_autorow"},
        {"nazwa": RANKING, "wydzial_pk": 5},
        {"nazwa": RANKING, "wedlug": "uroda"},
        {"od_roku": 2020},
    ],
)
def test_nieznana_funkcja_lub_parametr_odrzucone(funkcja):
    with pytest.raises(ValidationError):
        backends.DSLQuery(query=None, error=None, funkcja=funkcja)


@pytest.mark.parametrize(
    "odpowiedz", ['{"query": "rok = 2024", "error": null}', '{"query": "rok = 2024"}']
)
def test_odpowiedz_bez_pustych_pol_dziala(odpowiedz):
    assert backends.DSLQuery.model_validate_json(odpowiedz) == backends.DSLQuery(
        query="rok = 2024", error=None, funkcja=None
    )


@pytest.mark.parametrize(
    "format", [backends.DSLQuery, czat.OdpowiedzCzatu, dokumentacja.Porada]
)
def test_schemat_odpowiedzi_jest_scisly(format):
    """Tryb ``strict``: każde pole wymagane, bez ``default`` i dodatków."""
    schemat = format.model_json_schema()
    for obiekt in (schemat, *schemat.get("$defs", {}).values()):
        assert obiekt["additionalProperties"] is False
        assert obiekt["required"] == list(obiekt["properties"])
        assert not any("default" in p for p in obiekt["properties"].values())


def test_prompt_opisuje_funkcje_w_stalej_czesci():
    [blok] = prompts.build_system("SCHEMAT")
    assert RANKING in blok["text"]
    assert blok["cache_control"]
    for funkcja in funkcje.FUNKCJE.values():
        for _, parametry in funkcja.przyklady:
            funkcja.parametry(nazwa=funkcja.nazwa, **parametry)


def _odpowiedz(query=None, error=None, funkcja=None):
    parsed = backends.DSLQuery(query=query, error=error, funkcja=funkcja)
    return backends.LLMResult(
        parsed=parsed, usage={"input_tokens": 10}, raw=parsed.model_dump_json()
    )


@pytest.fixture
def zapytaj(settings, uczelnia, monkeypatch):
    """Wysyła formularz AI z podstawioną odpowiedzią modelu."""
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_API_KEY = "k"
    monkeypatch.setattr(translator.schema_export, "schema_for_llm", lambda: "S")

    def _zapytaj(klient, odpowiedz):
        with mock.patch.object(translator, "_call_model", return_value=odpowiedz):
            return klient.post(
                reverse("ai_search:index"),
                {"pytanie": "pokaż najlepszych autorów"},
            )

    return _zapytaj


@pytest.mark.django_db
def test_widok_otwiera_ranking_i_mowi_wedlug_czego(admin_client, zapytaj):
    odp = _odpowiedz(funkcja={"nazwa": RANKING, "od_roku": 2021, "do_roku": 2022})
    r = zapytaj(admin_client, odp)
    assert r.status_code == 302
    assert urlsplit(r.url).path == reverse("bpp:ranking-autorow", args=(2021, 2022))
    [komunikat] = [str(m) for m in get_messages(r.wsgi_request)]
    assert "suma punktów MNiSW" in komunikat and "2021–2022" in komunikat

    wpis = AISearchQuery.objects.get()
    assert wpis.success and wpis.error is None
    assert wpis.funkcja == RANKING
    assert wpis.parametry_funkcji == {
        "od_roku": 2021,
        "do_roku": 2022,
        "jednostka": None,
        "wedlug": None,
    }
    assert json.loads(wpis.odpowiedzi[0]["odpowiedz"])["funkcja"]["nazwa"] == RANKING


@pytest.mark.django_db
def test_strona_rankingu_uklada_wedlug_punktow(
    admin_client, zapytaj, jednostka, denorms
):
    """Domyślne sortowanie strony to Impact Factor; tu mają decydować punkty."""
    for nazwisko, punkty, impact in [("Punktowy", 200, 1), ("Impaktowy", 20, 9)]:
        autor = any_autor(nazwisko, "Jan")
        autor.dodaj_jednostke(jednostka)
        any_ciagle(rok=2022, punkty_kbn=punkty, impact_factor=impact).dodaj_autora(
            autor, jednostka
        )
    denorms.flush()
    odp = _odpowiedz(funkcja={"nazwa": RANKING, "od_roku": 2022, "do_roku": 2022})
    r = zapytaj(admin_client, odp)
    tresc = admin_client.get(r.url).content.decode()
    assert 0 < tresc.index("Punktowy") < tresc.index("Impaktowy")


@pytest.mark.django_db
def test_widok_pokazuje_wybor_jednostek(admin_client, zapytaj, jednostki):
    Jednostka.objects.filter(nazwa="Klinika Kardiologii").update(
        nazwa="<b>Klinika</b> Kardiologii"
    )
    odp = _odpowiedz(funkcja={"nazwa": RANKING, "jednostka": "Kardiologia"})
    r = zapytaj(admin_client, odp)
    tresc = r.content.decode()
    assert r.status_code == 200
    assert "data-ai-wybor" in tresc and "II Klinika Kardiologii" in tresc
    assert "<b>Klinika</b>" not in tresc
    assert AISearchQuery.objects.get().success


@pytest.mark.django_db
def test_brak_dostepu_wyjasniony_przy_formularzu(
    client, zapytaj, uczelnia, wprowadzanie_danych_user
):
    uczelnia.pokazuj_ranking_autorow = OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM
    uczelnia.save()
    wprowadzanie_danych_user.is_staff = True
    wprowadzanie_danych_user.save()
    client.force_login(wprowadzanie_danych_user)
    r = zapytaj(client, _odpowiedz(funkcja={"nazwa": RANKING}))
    assert r.status_code == 200
    assert "nie masz do niej" in r.content.decode()
    # To samo powie strona docelowa.
    assert (
        client.get(reverse("bpp:ranking-autorow", args=(2020, 2021))).status_code == 403
    )
    wpis = AISearchQuery.objects.get()
    assert not wpis.success
    assert wpis.funkcja == RANKING and "nie masz" in wpis.error


@pytest.mark.django_db
def test_zapytanie_ma_pierwszenstwo_przed_funkcja(admin_client, zapytaj):
    odp = _odpowiedz(query="rok = 2024", funkcja={"nazwa": RANKING})
    r = zapytaj(admin_client, odp)
    assert urlsplit(r.url).path == reverse("bpp:zapytanie")
    assert AISearchQuery.objects.get().funkcja == ""


def zestawienie(wiersze, **parametry):
    return funkcje.ParametryZestawienia(
        nazwa="zestawienie", wiersze=wiersze, **parametry
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "parametry, oczekiwane",
    [
        (
            zestawienie("wydzial", kolumny="rok", warunek="rok >= 2021"),
            {
                "query": "rok >= 2021",
                "pivot_row": "wydzial",
                "pivot_col": "rok",
                "pivot_val": "liczba",
                "pivot_sort": "suma",
            },
        ),
        (
            # Lata po kolei, a nie od największej liczby; bez warunku: wszystko.
            zestawienie("rok", kolumny="rok", licz="punkty_kbn"),
            {"query": "rok > 0", "pivot_row": "rok", "pivot_val": "punkty_kbn"},
        ),
    ],
)
def test_zestawienie_otwiera_tabele(request_admina, parametry, oczekiwane):
    sciezka, wartosci = _rozbij(funkcje.otworz(request_admina, parametry).adres)
    assert sciezka == reverse("bpp:zapytanie")
    assert wartosci == {"model": "rekord", "postac": "pivot", **oczekiwane}


@pytest.mark.parametrize(
    "zle",
    [
        {"wiersze": "haslo"},
        {"wiersze": "rok", "kolumny": "autor"},
        {"wiersze": "rok", "licz": "punktacja_wewnetrzna"},
    ],
)
def test_zestawienie_tylko_ze_znanych_wymiarow(zle):
    with pytest.raises(ValidationError):
        funkcje.ParametryZestawienia(nazwa="zestawienie", **zle)


@pytest.mark.django_db
def test_widok_pokazuje_zestawienie(admin_client, zapytaj, jednostki, denorms):
    """Od pytania do gotowej tabeli, także gdy wybrano model „Autor”."""
    kardio = Jednostka.objects.get(nazwa="Klinika Kardiologii")
    praca = any_ciagle(rok=2022, punkty_kbn=70)
    praca.dodaj_autora(any_autor(), kardio)
    denorms.flush()

    odp = _odpowiedz(
        funkcja={
            "nazwa": "zestawienie",
            "wiersze": "jednostka",
            "licz": "punkty_kbn",
            "warunek": "rok = 2022",
        }
    )
    strona = admin_client.get(zapytaj(admin_client, odp).url)
    tresc = strona.content.decode()
    assert "W wierszach: Jednostka." in tresc
    assert strona.context["pivot"].row_totals == {kardio.pk: 70}
    wpis = AISearchQuery.objects.get()
    assert (wpis.funkcja, wpis.success) == ("zestawienie", True)


@pytest.mark.django_db
def test_zly_warunek_zestawienia_wraca_do_modelu():
    """Warunek przechodzi tę samą kontrolę i poprawki, co zwykłe zapytanie."""
    zly, dobry = (
        _odpowiedz(
            funkcja={"nazwa": "zestawienie", "wiersze": "rok", "warunek": warunek}
        )
        for warunek in ("nie_ma_pola = 1", "rok = 2024")
    )
    with (
        mock.patch.object(translator.schema_export, "schema_for_llm", lambda: "S"),
        mock.patch.object(translator, "_call_model", side_effect=[zly, dobry]) as m,
    ):
        wynik = translator.translate("ile prac rok po roku")
    assert "nie_ma_pola" in m.call_args_list[1].args[1][0]["content"]
    assert wynik.funkcja.warunek == "rok = 2024"
    assert wynik.error is None

    with (
        mock.patch.object(translator.schema_export, "schema_for_llm", lambda: "S"),
        mock.patch.object(translator, "_call_model", return_value=zly),
    ):
        wynik = translator.translate("ile prac rok po roku")
    assert wynik.funkcja is None
    assert wynik.error


@pytest.mark.django_db
def test_widok_otwiera_liste_autorow_gdy_wybral_ja_model(admin_client, zapytaj):
    autor = any_autor("Bezorcidowa", "Ewa")
    odp = backends.LLMResult(
        parsed=backends.DSLQuery(model="autor", query='nazwisko = "Bezorcidowa"')
    )
    r = zapytaj(admin_client, odp)
    strona = admin_client.get(r.url)
    assert strona.context["form"]["model"].value() == "autor"
    assert str(autor.nazwisko) in strona.content.decode()
    assert AISearchQuery.objects.get().wybrany_model_danych == "autor"


def podsumowanie(**parametry):
    return funkcje.ParametryPodsumowania(nazwa="podsumowanie", **parametry)


@pytest.fixture
def prace_kliniki(jednostki, denorms):
    """Trzy prace kliniki z 2022; pierwsza ma dwóch autorów z tej kliniki."""
    kardio = Jednostka.objects.get(nazwa="Klinika Kardiologii")
    wspolna = any_ciagle(rok=2022, punkty_kbn=140, impact_factor=3.5)
    wspolna.dodaj_autora(any_autor(), kardio)
    wspolna.dodaj_autora(any_autor(), kardio)
    any_ciagle(rok=2022, punkty_kbn=100, impact_factor=0).dodaj_autora(
        any_autor(), kardio
    )
    any_ciagle(rok=2022, punkty_kbn=20, impact_factor=1.25).dodaj_autora(
        any_autor(), kardio
    )
    any_ciagle(rok=2019, punkty_kbn=200, impact_factor=9).dodaj_autora(
        any_autor(), kardio
    )
    Charakter_Formalny.objects.filter(pk=wspolna.charakter_formalny_id).update(
        charakter_ogolny=const.CHARAKTER_OGOLNY_ARTYKUL
    )
    denorms.flush()
    return 'autorzy.jednostka.nazwa ~ "Kardiologii" and rok = 2022'


@pytest.mark.django_db
def test_podsumowanie_liczy_kazda_prace_raz(request_admina, prace_kliniki):
    cel = funkcje.otworz(
        request_admina, podsumowanie(warunek=prace_kliniki, punkty=[140, 100, 200])
    )
    assert cel.blad == "" and cel.adres == ""
    liczby = dict(cel.liczby)
    assert liczby["Liczba prac"] == "3"
    assert liczby["Suma punktów MNiSW"] == "260,00"
    assert liczby["Prace z Impact Factor"] == "2"
    assert liczby["Suma Impact Factor"] == "4,750"
    assert int(liczby["Artykuły"]) >= 1
    assert [liczby[f"Prace za {p} pkt"] for p in (100, 140, 200)] == ["1", "1", "0"]
    assert cel.warunek == prace_kliniki
    sciezka, parametry = _rozbij(cel.linki[0][1])
    assert sciezka == reverse("bpp:zapytanie")
    assert parametry == {"model": "rekord", "query": prace_kliniki, "postac": "list"}


@pytest.mark.django_db
def test_podsumowanie_bez_warunku_i_progow(request_admina, prace_kliniki):
    liczby = dict(funkcje.otworz(request_admina, podsumowanie()).liczby)
    assert liczby["Liczba prac"] == "4"
    assert not [nazwa for nazwa in liczby if nazwa.startswith("Prace za")]


@pytest.mark.django_db
def test_podsumowanie_za_wolne_to_blad(request_admina, monkeypatch):
    def za_wolno(self, **miary):
        raise OperationalError("statement timeout")

    monkeypatch.setattr("bpp.models.cache.rekord.RekordQuerySet.aggregate", za_wolno)
    cel = funkcje.otworz(request_admina, podsumowanie(warunek="rok = 2022"))
    assert "trwa zbyt długo" in cel.blad and cel.liczby == []


@pytest.mark.django_db
def test_widok_pokazuje_podsumowanie(admin_client, zapytaj, prace_kliniki):
    odp = _odpowiedz(
        funkcja={"nazwa": "podsumowanie", "warunek": prace_kliniki, "punkty": [140]}
    )
    odpowiedz = zapytaj(admin_client, odp)
    assert odpowiedz.status_code == 200
    tresc = odpowiedz.content.decode()
    assert "data-ai-podsumowanie" in tresc
    assert '<th scope="row">Prace za 140 pkt</th><td>1</td>' in tresc
    assert "Pokaż te prace" in tresc
    wpis = AISearchQuery.objects.get()
    assert (wpis.funkcja, wpis.success) == ("podsumowanie", True)
    assert wpis.parametry_funkcji == {"warunek": prace_kliniki, "punkty": [140]}


@pytest.mark.django_db
def test_podsumowanie_w_rozmowie(request_admina, uczelnia, prace_kliniki):
    result = translator.TranslationResult(funkcja=podsumowanie(warunek=prace_kliniki))
    tura = czat.tura_z_wyniku(request_admina, result, uczelnia)
    assert tura["rodzaj"] == "strona" and tura["adres"] == ""
    assert ["Liczba prac", "3"] in [list(para) for para in tura["liczby"]]
    # Tura idzie do JSON-a w ``Rozmowa.tury``.
    assert json.loads(json.dumps(tura))["warunek"] == prace_kliniki
    streszczenie = czat._streszczenie(tura | {"tresc": "sprawozdanie kliniki"})
    assert prace_kliniki in streszczenie


def test_prompt_kieruje_sprawozdanie_do_podsumowania():
    tresc = prompts.build_system("S")[0]["text"]
    assert "funkcja = podsumowanie" in tresc
    assert '"nazwa": "podsumowanie"' in tresc
