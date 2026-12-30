"""Wyszukiwanie w dokumentacji dla pytań o obsługę BPP: bez modelu językowego."""

import pytest

from ai_search import dokumentacja, indeks_pomocy, wskazowki

# Pytania użytkowników i strona, w której jest odpowiedź. Bez wskazania strony
# przez model: sprawdza samo dopasowanie słów (odmiana, brak polskich znaków,
# synonimy).
TRAFIENIA = [
    ("jak pobrać listę swoich publikacji", "uzytkownik/pobieranie-listy-publikacji"),
    ("jak pobrac liste moich publikacji", "uzytkownik/pobieranie-listy-publikacji"),
    ("jak wyeksportować wyniki do Excela", "uzytkownik/pobieranie-listy-publikacji"),
    ("gdzie jest ranking autorów", "uzytkownik/raporty-rankingi"),
    ("jak zgłosić publikację", "uzytkownik/zgloszenie-publikacji"),
    ("jak scalić dwóch autorów", "redaktor/duplikaty"),
    ("jak połączyć duplikaty autorów", "redaktor/duplikaty"),
    ("jak wysłać pracę do PBN", "redaktor/pbn-wysylka-i-synchronizacja"),
    ("jak zrobić tabelę krzyżową", "uzytkownik/tabela-krzyzowa"),
    ("jak zapisać wyszukiwanie", "uzytkownik/wyszukiwanie-precyzyjne-zapisane"),
    ("nie mogę się zalogować", "uzytkownik/logowanie"),
    ("jak zmienić hasło", "uzytkownik/logowanie"),
    ("jak uzupełnić impact factor czasopisma", "redaktor/impact-factor-i-punktacja"),
    ("jak wstawić listę publikacji na stronę www", "uzytkownik/widget-publikacji"),
    ("jak dodać zdjęcie do profilu autora", "redaktor/autorzy"),
    ("jak zaimportować publikację po DOI", "redaktor/importer-publikacji"),
    ("jak przypisać dyscyplinę autorowi", "redaktor/nowy-rok"),
]

# Model wskazuje stronę, BPP wybiera z niej fragment: (strony, hasła, co ma
# być we fragmencie).
ZE_WSKAZANEJ_STRONY = [
    (["uzytkownik/punkty-i-sloty"], "co to jest slot", "Slot"),
    (["redaktor/importer-publikacji"], "dodanie publikacji po DOI", "DOI"),
    (["uzytkownik/tabela-krzyzowa"], "pobieranie tabeli do Excela", "XLSX"),
]


@pytest.mark.parametrize("pytanie,strona", TRAFIENIA)
def test_pytanie_trafia_w_strone_dokumentacji(pytanie, strona):
    assert strona in [f.strona for f in dokumentacja.znajdz(pytanie)]


@pytest.mark.parametrize("strony,hasla,tresc", ZE_WSKAZANEJ_STRONY)
def test_wskazana_strona_zaweza_wyszukiwanie(strony, hasla, tresc):
    fragmenty = dokumentacja.fragmenty_dla_modelu(hasla, strony)
    assert fragmenty
    assert {f.strona for f in fragmenty} == set(strony)
    assert any(tresc in f.tresc for f in fragmenty)
    assert sum(len(f.tresc) for f in fragmenty) <= dokumentacja.MAKS_ZNAKOW


def test_nieznana_strona_nie_zaweza():
    """Zmyślony identyfikator nie może dać pustego wyniku ani wyjątku."""
    assert dokumentacja.znajdz("jak scalić autorów", ["redaktor/nie-ma-takiej"])


@pytest.mark.parametrize(
    "pytanie",
    [
        "jaka jest pogoda w Lublinie",
        "napisz wiersz o jesieni",
        "ile prac ma Kowalski",
        "publikacje z 2024 roku",
        "prace o cukrzycy po angielsku",
        # Bez „jak/gdzie” słowa pytania o dane pasowały do przypadkowych stron.
        "publikacje autora Nowak w czasopismach za 200 punktów",
        "prace z impact factor powyżej 5",
    ],
)
def test_pytanie_o_dane_lub_spoza_bpp_nie_dostaje_linkow(pytanie):
    assert dokumentacja.podpowiedzi(pytanie) == []


def test_podpowiedzi_to_linki_do_opublikowanej_dokumentacji():
    linki = dokumentacja.podpowiedzi("jak scalić duplikaty autorów")
    assert 0 < len(linki) <= dokumentacja.MAKS_PODPOWIEDZI
    assert all(
        link["adres"].startswith("https://iplweb.github.io/bpp/redaktor/duplikaty/")
        for link in linki
    )


def test_zrodla_tylko_z_dosłanych_fragmentow():
    fragmenty = dokumentacja.fragmenty_dla_modelu(
        "scalanie autorów", ["redaktor/duplikaty"]
    )
    # Numer spoza zakresu i śmieci od modelu: zostaje pierwszy fragment.
    assert dokumentacja.zrodla(fragmenty, [99, "x"]) == [fragmenty[0].zrodlo()]
    assert dokumentacja.zrodla(fragmenty, [1, 1]) == [fragmenty[0].zrodlo()]


@pytest.fixture
def bez_docs(monkeypatch, tmp_path):
    """Jak w obrazie produkcyjnym: ``docs/`` nie ma, jest najwyżej plik."""
    monkeypatch.setattr(indeks_pomocy, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(indeks_pomocy, "PLIK", tmp_path / "data" / "pomoc.json.gz")
    dokumentacja.indeks.cache_clear()
    yield
    dokumentacja.indeks.cache_clear()


def test_bez_dokumentacji_i_pliku_pomoc_jest_wylaczona(bez_docs):
    assert dokumentacja.znajdz("jak scalić autorów") == []
    assert dokumentacja.podpowiedzi("jak scalić autorów") == []
    assert dokumentacja.strony_dla_modelu() == ""


def test_obraz_bez_docs_czyta_plik_z_budowy(bez_docs, monkeypatch):
    """To robi ``bin/zbuduj-indeks-pomocy.py`` przy budowie obrazu."""
    fragmenty = indeks_pomocy.fragmenty_strony(
        "redaktor/duplikaty", "# Duplikaty\n\nOtwórz deduplikator autorów."
    )
    indeks_pomocy.zapisz(fragmenty)
    [znaleziony] = dokumentacja.znajdz("deduplikator", ["redaktor/duplikaty"])
    assert "Otwórz deduplikator autorów." in znaleziony.tresc
    assert znaleziony.strona == "redaktor/duplikaty"


def test_dluga_tabela_jest_dzielona_z_naglowkiem():
    """Model dostaje fragment w całości: wiersz z końca długiej tabeli nie może
    wypaść (tak ginął opis błędu HTTP 423 przy wysyłce do PBN)."""
    naglowek = "| Komunikat | Co zrobić |\n|---|---|"
    wiersze = [f"| błąd {n} | {'opis ' * 60}|" for n in range(30)]
    tekst = "# Strona\n\n" + naglowek + "\n" + "\n".join(wiersze)
    fragmenty = indeks_pomocy.fragmenty_strony("redaktor/x", tekst)
    assert len(fragmenty) > 1
    for fragment in fragmenty:
        assert len(fragment["tresc"]) <= indeks_pomocy.MAKS_ZNAKOW
        assert fragment["tresc"].startswith(naglowek)
    assert sum(f["tresc"].count("| błąd ") for f in fragmenty) == 30


def test_fragmenty_dokumentacji_mieszcza_sie_w_limicie():
    for fragment in dokumentacja.indeks().fragmenty:
        assert len(fragment.tresc) <= indeks_pomocy.MAKS_ZNAKOW, fragment.nazwa
    [tabela] = [
        f
        for f in dokumentacja.fragmenty_dla_modelu(
            "HTTP 423", ["redaktor/pbn-wysylka-i-synchronizacja"]
        )
        if "423" in f.tresc
    ][:1]
    assert "423" in tabela.tresc


def test_strony_dokumentacji_z_promptu_istnieja():
    """Przykłady w prompcie i katalog stron BPP wskazują istniejące strony."""
    znane = dokumentacja.indeks().strony
    for strona in wskazowki.STRONY.values():
        if strona.dokumentacja:
            assert strona.dokumentacja.split("/#")[0].rstrip("/") in znane, strona.klucz
    prompt = wskazowki.opis_dla_modelu()
    for identyfikator in ("redaktor/importer-publikacji", "redaktor/duplikaty"):
        assert f"- {identyfikator}: " in prompt


def test_wskazana_strona_zaczyna_sie_od_poczatku():
    """„Jak dodać publikację” pasowało słowami do ostatniego kroku importera,
    a odpowiedź ma zacząć od tego, gdzie wejść."""
    strony = ["redaktor/importer-publikacji", "redaktor/wydawnictwa"]
    fragmenty = dokumentacja.znajdz("dodanie nowej publikacji", strony)
    assert [f.strona for f in fragmenty[:2]] == strony
    pierwsze = {}
    for f in dokumentacja.indeks().fragmenty:
        pierwsze.setdefault(f.strona, f)
    assert fragmenty[:2] == [pierwsze[s] for s in strony]
    assert len(fragmenty) == dokumentacja.MAKS_FRAGMENTOW_STRONY
    assert len({(f.strona, f.naglowek, f.tresc) for f in fragmenty}) == len(fragmenty)
