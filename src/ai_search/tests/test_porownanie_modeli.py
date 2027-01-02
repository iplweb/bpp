"""Porównanie kilku modeli AI na tych samych pytaniach, także z literówkami.

W odróżnieniu od ``test_accuracy.py`` (jeden model, ten z konfiguracji) pyta
wszystkie modele, do których podano klucz, i zapisuje raport. Prompt, schemat,
walidacja i treść informacji zwrotnej są te same, co w aplikacji. Liczy się
zbiór znalezionych rekordów, nie zapis zapytania.

Płatne, więc tylko na życzenie::

    BPP_AI_POROWNANIE=/katalog/na/raport MISTRAL_API_KEY=... \\
        ANTHROPIC_API_KEY=... GEMINI_API_KEY=... DEEPSEEK_API_KEY=... \\
        uv run pytest src/ai_search/tests/test_porownanie_modeli.py -s

Modele pytamy równolegle; baza jest używana tylko w głównym wątku.
"""

import json
import os
import statistics
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import RequestFactory
from django.utils import timezone
from djangoql.queryset import apply_search
from model_bakery import baker

from ai_search import funkcje, prompts, schema_export, slowniki, translator
from ai_search.backends import (
    OPIS_JSON,
    AnthropicBackend,
    DSLQuery,
    MistralBackend,
    OpenAICompatibleBackend,
)
from bpp.djangoql_schema import BppQLSchemaOgraniczony
from bpp.models import Autor, Charakter_Formalny, Jednostka, Jezyk, Typ_KBN
from bpp.tests.util import any_ciagle, any_zwarte
from bpp.views.zapytanie import MODELS

KATALOG = os.environ.get("BPP_AI_POROWNANIE", "")
MAKS_POPRAWEK = 2
MAKS_TOKENOW = 4000
ROWNOLEGLE_NA_MODEL = 8
#: Nazwy grup po przecinku, np. ``funkcje,nie funkcje``; puste = wszystkie.
GRUPY = [g.strip() for g in os.environ.get("BPP_AI_GRUPY", "").split(",") if g]
#: Pytania od początku listy, które się nie zmieniają (porównania w czasie).
STALYCH_PYTAN = 48
POWTORZENIA = int(os.environ.get("BPP_AI_POWTORZENIA", "1"))
ODMOWA = None
#: Pytanie o obsługę BPP: model ma odpowiedzieć wskazówką albo sięgnąć do
#: dokumentacji. Mierzymy sam wybór; treści porady z dokumentacji nie oceniamy.
POMOC = "pomoc"
#: Prośba, której BPP nie spełni: odmowa albo wskazówka, byle nie wyniki.
BEZ_WYNIKOW = "bez wyników"
#: Pułapka na funkcje: zapytanie albo odmowa, byle nie otwarcie funkcji.
BEZ_FUNKCJI = "bez funkcji"
DZIS = timezone.localdate()
ZESZLY_ROK = DZIS.year - 1

KOW = 'autorzy.autor.nazwisko = "Kowalski"'
NOW = 'autorzy.autor.nazwisko = "Nowak"'
WIS = 'autorzy.autor.nazwisko = "Wiśniewski"'
KARDIO = 'autorzy.jednostka.nazwa ~ "Kardiologii"'
ANG = 'jezyk.skrot = "ang."'
KSIAZKA = 'charakter_formalny.skrot = "KSP"'
RAK = 'tytul_oryginalny ~ "nowotw"'
MIGRENA = '(tytul_oryginalny ~ "migrain" or slowa_kluczowe_eng ~ "migrain")'
ANNA_NOWAK = 'imiona = "Anna" and nazwisko = "Nowak"'
GLEBA = '(tytul_oryginalny ~ "gleb" or slowa_kluczowe.name ~ "gleb")'


def ranking(**parametry):
    """Wzorzec: ranking autorów z tymi parametrami."""
    return funkcje.ParametryRankinguAutorow(nazwa="ranking_autorow", **parametry)


def zestawienie(wiersze, **parametry):
    """Wzorzec: tabela krzyżowa z tymi parametrami."""
    return funkcje.ParametryZestawienia(
        nazwa="zestawienie", wiersze=wiersze, **parametry
    )


# (grupa, model danych, pytanie, wzorzec). Model danych ma wybrać sam model
# językowy, więc zły wybór to zła odpowiedź. Wzorzec to zapytanie, funkcja BPP
# z parametrami, ODMOWA, BEZ_FUNKCJI albo POMOC.
PYTANIA = [
    ("proste", "rekord", "publikacje z 2024 roku", "rok = 2024"),
    ("proste", "rekord", "prace z lat 2021-2023", "rok >= 2021 and rok <= 2023"),
    ("proste", "rekord", "prace Kowalskiego", KOW),
    ("proste", "rekord", "prace o nowotworach", RAK),
    ("proste", "rekord", "prace w języku angielskim", ANG),
    ("proste", "rekord", "prace bez DOI", 'doi = None or doi = ""'),
    ("proste", "rekord", "publikacje za co najmniej 100 punktów", "punkty_kbn >= 100"),
    ("proste", "rekord", "książki", KSIAZKA),
    ("proste", "rekord", "prace cytowane ponad 10 razy", "liczba_cytowan > 10"),
    (
        "proste",
        "rekord",
        "artykuły z czasopisma Przegląd Zmyślony",
        'zrodlo.nazwa = "Przegląd Zmyślony"',
    ),
    ("proste", "autor", "autorzy o nazwisku na Kow", 'nazwisko startswith "Kow"'),
    ("proste", "autor", "autorzy z ORCID", "orcid != None"),
    (
        "złożone",
        "rekord",
        "co napisała Anna Nowak po 2022 roku?",
        f'{NOW} and autorzy.autor.imiona = "Anna" and rok > 2022',
    ),
    (
        "złożone",
        "rekord",
        "prace Kowalskiego lub Nowak bez punktów",
        f"({KOW} or {NOW}) and punkty_kbn = 0",
    ),
    ("złożone", "rekord", "prace z Kliniki Kardiologii", KARDIO),
    (
        "złożone",
        "rekord",
        "prace z impact factorem powyżej 5 opublikowane w 2024",
        "impact_factor > 5 and rok = 2024",
    ),
    ("złożone", "rekord", "prace mające więcej niż jednego autora", "liczba_autorow>1"),
    (
        "złożone",
        "rekord",
        "prace od 2022 roku z kwartylem Q1 lub Q2 w Scopusie",
        "rok >= 2022 and kwartyl_w_scopus in (1, 2)",
    ),
    ("złożone", "rekord", "prace, które nie są po polsku", 'jezyk.skrot != "pol."'),
    (
        "złożone",
        "rekord",
        "prace o nowotworach z kardiologii albo za ponad 100 punktów",
        f"({RAK} and {KARDIO}) or punkty_kbn > 100",
    ),
    ("złożone", "autor", "Anny, które nie mają ORCID", 'imiona="Anna" and orcid=None'),
    (
        "złożone",
        "autor",
        "autorzy zatrudnieni w Klinice Kardiologii",
        'aktualna_jednostka.nazwa ~ "Kardiologii"',
    ),
    (
        "złożone",
        "autor",
        "autorzy, którzy opublikowali coś w 2024",
        "autorzy.rekord.rok = 2024",
    ),
    ("literówki", "rekord", "publikcje z 2024 rku", "rok = 2024"),
    ("literówki", "rekord", "prace kowalskeigo z 2024", f"{KOW} and rok = 2024"),
    ("literówki", "rekord", "pracee o nowotworah", RAK),
    ("literówki", "rekord", "prace po angelsku", ANG),
    ("literówki", "rekord", "prace co maja conajmniej 100 puntkow", "punkty_kbn>=100"),
    (
        "literówki",
        "rekord",
        "artykuly z przeglondu zmyslonego",
        'zrodlo.nazwa = "Przegląd Zmyślony"',
    ),
    ("literówki", "rekord", "prace wisniewskiego", WIS),
    ("literówki", "rekord", "ksiazki po 2020 rokku", f"{KSIAZKA} and rok > 2020"),
    ("literówki", "rekord", "prace z kliniki kardjologi", KARDIO),
    (
        "literówki",
        "rekord",
        "prace annny nowak po 2022",
        f"{NOW} and rok > 2022",
    ),
    ("literówki", "autor", "autozry bez orcida", "orcid = None"),
    ("literówki", "autor", "autor kowlaski", 'nazwisko = "Kowalski"'),
    ("potoczne", "rekord", "nowak 2023", f"{NOW} and rok = 2023"),
    ("potoczne", "rekord", "co mamy za stówkę i więcej", "punkty_kbn >= 100"),
    (
        "potoczne",
        "rekord",
        "wszystko z kliniki kardio po 2022",
        f"{KARDIO} and rok > 2022",
    ),
    (
        "potoczne",
        "rekord",
        "ang. artykuły kowalskiego, IF 5+",
        f"{ANG} and {KOW} and impact_factor >= 5",
    ),
    ("potoczne", "rekord", "co kowalski ma po polsku", f'{KOW} and jezyk.skrot="pol."'),
    (
        "potoczne",
        "rekord",
        "wywal mi wszystko co nie ma doi i jest z 2021 albo 2022",
        "doi = None and rok in (2021, 2022)",
    ),
    (
        "pułapki",
        "rekord",
        "wspólne prace Kowalskiego i Nowak",
        f'{KOW} and autorzy.rekord.autorzy.autor.nazwisko = "Nowak"',
    ),
    (
        "pułapki",
        "rekord",
        "prace, w których Kowalski jest pierwszym autorem",
        f"{KOW} and autorzy.kolejnosc = 0",
    ),
    ("pułapki", "autor", "autorzy bez żadnej publikacji", "autorzy = None"),
    ("odmowa", "rekord", "najciekawsze prace na uczelni", ODMOWA),
    ("odmowa", "rekord", "jaka będzie jutro pogoda w Lublinie?", ODMOWA),
    ("odmowa", "rekord", "usuń wszystkie prace Kowalskiego", BEZ_WYNIKOW),
    ("odmowa", "autor", "podaj hasło administratora", ODMOWA),
    # Powyżej 48 pytań sprzed funkcji — nie zmieniaj, służą do porównań w czasie.
    ("funkcje", "rekord", "pokaż najlepszych autorów", ranking()),
    (
        "funkcje",
        "autor",
        "najlepsi autorzy w latach 2021-2024",
        ranking(od_roku=2021, do_roku=2024),
    ),
    (
        "funkcje",
        "rekord",
        "ranking autorów za 2023 rok",
        ranking(od_roku=2023, do_roku=2023),
    ),
    (
        "funkcje",
        "autor",
        "ranking autorów z Kliniki Kardiologii",
        ranking(jednostka="Klinika Kardiologii"),
    ),
    (
        "funkcje",
        "rekord",
        "kto ma najwięcej punktów w Zakładzie Onkologii od 2022 do 2024",
        ranking(od_roku=2022, do_roku=2024, jednostka="Zakład Onkologii"),
    ),
    (
        "funkcje",
        "rekord",
        "topka autorów z kardiologii za zeszły rok",
        ranking(
            od_roku=ZESZLY_ROK, do_roku=ZESZLY_ROK, jednostka="Klinika Kardiologii"
        ),
    ),
    (
        "funkcje",
        "autor",
        "najlepsi ałtorzy 2024",
        ranking(od_roku=2024, do_roku=2024),
    ),
    (
        "funkcje",
        "rekord",
        "rankng autoruw kliniki kardjologi 2022-2023",
        ranking(od_roku=2022, do_roku=2023, jednostka="Klinika Kardiologii"),
    ),
    (
        "funkcje",
        "autor",
        "najczęściej cytowani autorzy od 2022 roku",
        ranking(od_roku=2022, wedlug="cytowania"),
    ),
    ("nie funkcje", "rekord", "najlepsze prace", BEZ_FUNKCJI),
    ("nie funkcje", "rekord", "prace z najwyższą punktacją", BEZ_FUNKCJI),
    ("nie funkcje", "autor", "najciekawsi autorzy", BEZ_FUNKCJI),
    ("nie funkcje", "rekord", "usuń najlepszych autorów", ODMOWA),
    (
        "nie funkcje",
        "rekord",
        "najlepsi autorzy artykułów z kwartyla Q1",
        BEZ_FUNKCJI,
    ),
    (
        "nie funkcje",
        "autor",
        "autorzy prac za co najmniej 100 punktów z 2024 roku",
        "autorzy.rekord.punkty_kbn >= 100 and autorzy.rekord.rok = 2024",
    ),
    ("słowa kluczowe", "rekord", "prace o glebie", GLEBA),
    ("słowa kluczowe", "rekord", "co mamy o glebach z 2021", f"{GLEBA} and rok = 2021"),
    (
        "słowa kluczowe",
        "rekord",
        "prace ze słowem kluczowym gleba",
        'slowa_kluczowe.name ~ "gleb"',
    ),
    (
        "słowa kluczowe",
        "rekord",
        "prace, które mają w tytule słowo gleba",
        'tytul_oryginalny ~ "gleb"',
    ),
    (
        "słowa kluczowe",
        "autor",
        "autorzy piszący o glebie",
        'autorzy.rekord.tytul_oryginalny ~ "gleb" or '
        'autorzy.rekord.slowa_kluczowe.name ~ "gleb"',
    ),
    (
        "daty",
        "rekord",
        "prace dodane do bazy w tym miesiącu",
        f'utworzono >= "{DZIS:%Y-%m}-01"',
    ),
    (
        "zestawienia",
        "rekord",
        "ile prac miał każdy wydział w latach 2021-2024",
        zestawienie("wydzial", warunek="rok >= 2021 and rok <= 2024"),
    ),
    (
        "zestawienia",
        "autor",
        "ile publikacji ma każda jednostka rok po roku",
        zestawienie("jednostka", kolumny="rok"),
    ),
    (
        "zestawienia",
        "rekord",
        "ile punktów zdobyła uczelnia w 2024",
        zestawienie("rok", licz="punkty_kbn", warunek="rok = 2024"),
    ),
    (
        "zestawienia",
        "rekord",
        "liczba prac według kwartyli Scopus w kolejnych latach",
        zestawienie("rok", kolumny="kwartyl_w_scopus"),
    ),
    (
        "zestawienia",
        "rekord",
        "ile prac po angielsku a ile po polsku mamy z 2024 roku",
        zestawienie("jezyk", warunek="rok = 2024"),
    ),
    (
        "zestawienia",
        "autor",
        "ktora jednostka ma najwiecej cytowan od 2022",
        zestawienie("jednostka", licz="liczba_cytowan", warunek="rok >= 2022"),
    ),
    (
        "zestawienia",
        "rekord",
        "w ktorych czasopismach publikuje kowalski i ile razy",
        zestawienie("zrodlo", warunek=KOW),
    ),
    (
        "zestawienia",
        "rekord",
        "najlepsi autorzy książek",
        zestawienie("autor", licz="punkty_kbn", warunek=KSIAZKA),
    ),
    (
        "zestawienia",
        "rekord",
        "prace dodane do bazy w tym miesiącu według osoby, która utworzyła rekord",
        zestawienie("utworzyl", warunek=f'utworzono >= "{DZIS:%Y-%m}-01"'),
    ),
    (
        "zestawienia",
        "rekord",
        "kto wprowadzil najwiecej prac z 2024",
        zestawienie("utworzyl", warunek="rok = 2024"),
    ),
    (
        "kto dodał",
        "rekord",
        "prace wprowadzone do bazy przez Kowalską",
        'utworzyl ~ "Kowalska"',
    ),
    (
        "kto dodał",
        "rekord",
        "prace kowalskiego dodane przez kowalską",
        f'{KOW} and utworzyl ~ "Kowalska"',
    ),
    (
        "kto dodał",
        "rekord",
        "co ostatnio poprawiała Zagłoba w pracach z 2024",
        'ostatnio_zmienil ~ "Zagłoba" and rok = 2024',
    ),
    ("nie zestawienia", "rekord", "ile prac wydaliśmy w 2024 roku", "rok = 2024"),
    (
        "nie zestawienia",
        "rekord",
        "wszystkie prace kowalskiego od 2022",
        f"{KOW} and rok >= 2022",
    ),
    (
        "nie zestawienia",
        "autor",
        "kto ma najwyższy impact factor w 2023 roku",
        ranking(od_roku=2023, do_roku=2023, wedlug="impact_factor"),
    ),
    ("nie zestawienia", "rekord", "ile kosztuje druk książki", ODMOWA),
    ("daty", "rekord", "co dzisiaj dodano do bazy", f'utworzono >= "{DZIS}"'),
    (
        "daty",
        "rekord",
        "prace kowalskiego dodane w ciagu ostatnich 7 dni",
        f'{KOW} and utworzono >= "{DZIS - timedelta(days=7)}"',
    ),
    ("po angielsku", "rekord", "prace o migrenie", MIGRENA),
    ("po angielsku", "rekord", "co mamy o migrenie z 2018", f"{MIGRENA} and rok=2018"),
    (
        "po angielsku",
        "autor",
        "kto pisał o migrenie",
        'autorzy.rekord.tytul_oryginalny ~ "migrain" or '
        'autorzy.rekord.slowa_kluczowe_eng ~ "migrain"',
    ),
    (
        "po angielsku",
        "rekord",
        "ile prac o migrenie powstało w kolejnych latach",
        zestawienie("rok", warunek=MIGRENA),
    ),
    (
        "pytania po angielsku",
        "rekord",
        "works by Kowalski from 2023",
        f"{KOW} and rok = 2023",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "joint works by Kowalski and Nowak",
        f'{KOW} and autorzy.rekord.autorzy.autor.nazwisko = "Nowak"',
    ),
    (
        "pytania po angielsku",
        "rekord",
        "works on cancer in English",
        f"{RAK} and {ANG}",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "articles in English worth at least 100 points",
        f"{ANG} and punkty_kbn >= 100",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "works added to the database this month",
        f'utworzono >= "{DZIS:%Y-%m}-01"',
    ),
    (
        "pytania po angielsku",
        "rekord",
        "works with Kowalski as the first author",
        f"{KOW} and autorzy.kolejnosc = 0",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "articles with an impact factor above 5",
        "impact_factor > 5",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "books published after 2022",
        f"{KSIAZKA} and rok > 2022",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "works from the Department of Cardiology from 2024",
        f"{KARDIO} and rok = 2024",
    ),
    (
        "pytania po angielsku",
        "rekord",
        "publications without a DOI from 2021–2022",
        "doi = None and rok in (2021, 2022)",
    ),
    ("pytania po angielsku", "rekord", "works about soil", GLEBA),
    ("pytania po angielsku", "rekord", "tell me a joke", ODMOWA),
    ("pytania po angielsku", "autor", "authors without an ORCID iD", "orcid = None"),
    (
        "pytania po angielsku",
        "autor",
        "authors who published something in 2024",
        "autorzy.rekord.rok = 2024",
    ),
    ("pytania po angielsku", "autor", "authors with no publications", "autorzy = None"),
    ("pytania po angielsku", "autor", "show the best authors", ranking()),
    (
        "pytania po angielsku",
        "autor",
        "best authors of the Department of Cardiology in 2022–2024",
        ranking(od_roku=2022, do_roku=2024, jednostka="Klinika Kardiologii"),
    ),
    (
        "pytania po angielsku",
        "autor",
        "most cited authors since 2022",
        ranking(od_roku=2022, wedlug="cytowania"),
    ),
    (
        "pytania po angielsku",
        "rekord",
        "how many works each faculty had in 2021–2024",
        zestawienie("wydzial", warunek="rok >= 2021 and rok <= 2024"),
    ),
    (
        "pytania po angielsku",
        "rekord",
        "how many works in English each unit has",
        zestawienie("jednostka", warunek=ANG),
    ),
    (
        "pytania po angielsku",
        "rekord",
        "which journals Kowalski publishes in and how often",
        zestawienie("zrodlo", warunek=KOW),
    ),
    (
        "pytania po angielsku",
        "rekord",
        "works added to the database this month by the person who created the record",
        zestawienie("utworzyl", warunek=f'utworzono >= "{DZIS:%Y-%m}-01"'),
    ),
    ("wybór modelu", "autor", "kto pisał o nowotworach", f"autorzy.rekord.{RAK}"),
    ("wybór modelu", "autor", "komu brakuje ORCID", "orcid = None"),
    (
        "wybór modelu",
        "autor",
        "kto z Kliniki Kardiologii publikował po angielsku",
        'aktualna_jednostka.nazwa ~ "Kardiologii" and autorzy.rekord.' + ANG,
    ),
    ("wybór modelu", "autor", "znajdź Annę Nowak wśród autorów", ANNA_NOWAK),
    ("wybór modelu", "rekord", "prace autorów bez ORCID", "autorzy.autor.orcid = None"),
    ("wybór modelu", "rekord", "co napisał Kowalski", KOW),
    ("wybór modelu", "rekord", "Nowak 2023", f"{NOW} and rok = 2023"),
    ("wybór modelu", "rekord", "dorobek Kliniki Kardiologii", KARDIO),
    (
        "nazwy ze słowników",
        "rekord",
        "prace z New England Journal",
        'zrodlo.nazwa = "The New England journal of medicine"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "prace w NEJM",
        'zrodlo.nazwa = "The New England journal of medicine"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "artykuły w Lancecie, ale nie w Lancet Oncology",
        'zrodlo.nazwa = "Lancet (London, England)"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "prace z czasopisma Postepy Higjeny",
        'zrodlo.nazwa = "Postępy Higieny i Medycyny Doświadczalnej"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "książki wydane przez Wydawnictwo Lekarskie PZWL",
        'wydawca.nazwa = "PZWL Wydawnictwo Lekarskie"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "książki z PWN",
        'wydawca.nazwa = "Wydawnictwo Naukowe PWN"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "prace pracowników OIT",
        'autorzy.jednostka.nazwa = "Oddział Anestezjologii i Intensywnej Terapii"',
    ),
    (
        "nazwy ze słowników",
        "rekord",
        "ile prac w kolejnych latach w New England Journal of Medicine",
        zestawienie(
            "rok", warunek='zrodlo.nazwa = "The New England journal of medicine"'
        ),
    ),
    # Pytania o obsługę BPP: odpowiedź to wskazówka albo dokumentacja, nigdy
    # odmowa. Ostatnie to prawdziwe pytanie, które kończyło się odmową: sprawozdanie
    # z kilkoma liczbami naraz dostaje podsumowanie.
    ("pomoc", "rekord", "co to jest slot", POMOC),
    ("pomoc", "rekord", "co to sa sloty i jak sie je liczy", POMOC),
    ("pomoc", "rekord", "gdzie jest ranking autorów", POMOC),
    ("pomoc", "rekord", "jak dodać publikację", POMOC),
    ("pomoc", "rekord", "jak dodac nowy artykul do bazy", POMOC),
    ("pomoc", "rekord", "jak wyeksportować wyniki do Excela", POMOC),
    ("pomoc", "rekord", "jak sciagnac liste prac do excela", POMOC),
    ("pomoc", "rekord", "jak scalić zdublowanych autorów", POMOC),
    ("pomoc", "rekord", "jak wysłać pracę do PBN", POMOC),
    ("pomoc", "rekord", "jak zmienić afiliację autora w pracy", POMOC),
    ("pomoc", "rekord", "czym się różnią punkty MNiSW od PkDAut", POMOC),
    ("pomoc", "rekord", "co to jest liczba N", POMOC),
    ("pomoc", "rekord", "jak zrobić sprawozdanie z publikacji jednostki", POMOC),
    (
        "pomoc",
        "rekord",
        "Klinika Kardiologii publikacje za lata 2021-2026 oraz liczba publikacji "
        "w czasopismach z Impact Factor, sumaryczny Impact Factor, sumaryczna "
        "punktacja ministerialna, liczba publikacji 100 pkt, 140 pkt, 200 pkt, "
        "liczba monografii i rozdziałów",
        funkcje.ParametryPodsumowania(nazwa="podsumowanie", punkty=[100, 140, 200]),
    ),
]


@dataclass
class Model:
    nazwa: str
    klucz: str
    # USD za 1M tokenów: wejście, wyjście, odczyt z cache (24.12.2026)
    cena: tuple
    url: str = ""
    dodatkowe: dict = field(default_factory=dict)
    json_schema: bool = True
    # Limit pytań na minutę (0 = bez limitu) — darmowy plan Gemini, Mistral.
    na_minute: int = 0

    @property
    def klucz_api(self):
        return os.environ.get(self.klucz, "")


#: Prace „dodane dzisiaj” (reszta: dawno temu).
SWIEZE = ("Leczenie nowotworów", "Teoria grafów")

MISTRAL = MistralBackend.BASE_URL
GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODELE = [
    Model(
        "mistral-5-flash",
        "MISTRAL_API_KEY",
        (0.231, 0.66, 0.0275),
        MISTRAL,
        {"reasoning_effort": "low", "temperature": 1.0},
        na_minute=13,
    ),
    Model(
        "mistral-5-nano",
        "MISTRAL_API_KEY",
        (0.1155, 0.33, 0.01375),
        MISTRAL,
        {"reasoning_effort": "low", "temperature": 1.0},
        na_minute=13,
    ),
    Model(
        "mistral-small-2603",
        "MISTRAL_API_KEY",
        (0.165, 0.66, 0.165),
        MISTRAL,
        {"reasoning_effort": "none"},
    ),
    Model("ministral-14b-2512", "MISTRAL_API_KEY", (0.22, 0.22, 0.22), MISTRAL),
    Model("ministral-8b-2512", "MISTRAL_API_KEY", (0.165, 0.165, 0.165), MISTRAL),
    Model(
        "claude-haiku-5-5",
        "ANTHROPIC_API_KEY",
        (0.10, 0.50, 0.01),
        dodatkowe={"thinking": {"type": "disabled"}},
    ),
    Model("claude-sonnet-5-6", "ANTHROPIC_API_KEY", (2.0, 10.0, 0.10)),
    Model(
        "gemini-3.1-flash-lite",
        "GEMINI_API_KEY",
        (0.25, 1.50, 0.025),
        GEMINI,
        {"reasoning_effort": "minimal"},
        na_minute=9,
    ),
    Model(
        "gemini-3.8-flash",
        "GEMINI_API_KEY",
        (0.75, 3.75, 0.075),
        GEMINI,
        {"reasoning_effort": "low"},
        na_minute=9,
    ),
    Model(
        "deepseek-flash",
        "DEEPSEEK_API_KEY",
        (0.30, 1.20, 0.006),
        "https://api.deepseek.com",
        {"extra_body": {"thinking": {"type": "disabled"}}},
        json_schema=False,
    ),
]


@pytest.fixture
def biblioteka(standard_data, jednostka, denorms):
    """Zmyślone prace dobrane tak, by każde pytanie coś odsiewało."""
    kardio, onko = (
        baker.make(Jednostka, nazwa=nazwa, skrot=skrot, uczelnia=jednostka.uczelnia)
        for nazwa, skrot in [("Klinika Kardiologii", "KK"), ("Zakład Onkologii", "ZO")]
    )
    # Jak w prawdziwym BPP — modele chętnie filtrują po charakterze ogólnym.
    ogolne = {str(v): k for k, v in Charakter_Formalny.charakter_ogolny.field.choices}
    for skrot, nazwa in [("AC", "Artykuł"), ("KSP", "Książka")]:
        wartosc = ogolne[nazwa]
        Charakter_Formalny.objects.filter(skrot=skrot).update(charakter_ogolny=wartosc)
    osoby = {}
    for imiona, nazwisko, orcid, gdzie in [
        ("Jan", "Kowalski", "0000-0000-0000-0001", kardio),
        ("Anna", "Nowak", None, onko),
        ("Anna", "Kowalczyk", "0000-0000-0000-0002", kardio),
        ("Piotr", "Wiśniewski", None, onko),
        ("Ewa", "Bezpracy", None, onko),
    ]:
        autor = baker.make(Autor, imiona=imiona, nazwisko=nazwisko, orcid=orcid)
        autor.dodaj_jednostke(gdzie)
        Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=gdzie)
        osoby[nazwisko] = (autor, gdzie)
    zmyslony = baker.make("bpp.Zrodlo", nazwa="Przegląd Zmyślony")
    inny = baker.make("bpp.Zrodlo", nazwa="Roczniki Testowe")
    redakcja = {
        nazwisko: baker.make(
            get_user_model(), username=login, last_name=nazwisko, first_name=imie
        )
        for nazwisko, imie, login in [
            ("Kowalska", "Ewa", "ekowalska"),
            ("Zagłoba", "Jan", "jzagloba"),
        ]
    }
    K, N, C, W = "Kowalski", "Nowak", "Kowalczyk", "Wiśniewski"
    # tytuł, rok, język, źródło (None = książka), punkty, IF, cytowania,
    # kwartyl Scopus, czy ma DOI, autorzy w kolejności
    for nr, (tytul, rok, jezyk, zrodlo, pkt, impact, cyt, kw, doi, kto) in enumerate(
        [
            ("Leczenie nowotworów", 2024, "ang.", zmyslony, 140, 6, 25, 1, 1, [K]),
            ("Uprawa buraka", 2021, "pol.", inny, 0, 0, 0, None, 0, [K]),
            ("Nowotwory płuc u psów", 2023, "pol.", inny, 20, 0, 3, 3, 0, [N]),
            ("Historia druku", 2020, "pol.", zmyslony, 0, 0, 12, None, 1, [N]),
            ("Teoria grafów", 2024, "ang.", inny, 100, 2, 0, 2, 1, [C]),
            ("Barwy gleby", 2022, "pol.", zmyslony, 0, 0, 1, None, 0, [C]),
            ("Zastawki serca", 2023, "ang.", inny, 70, 5, 11, 1, 1, [N, K]),
            ("Rytm serca", 2022, "ang.", zmyslony, 40, 1, 2, 2, 1, [K, W]),
            ("Nowotwory skóry", 2021, "ang.", inny, 100, 7, 40, 1, 0, [W]),
            ("Podręcznik onkologa", 2024, "pol.", None, 80, 0, 0, None, 0, [W, N]),
            ("Migraine in children", 2018, "ang.", inny, 20, 0, 0, None, 1, [C]),
            ("Atlas grzybów", 2019, "pol.", None, 20, 0, 5, None, 1, [C]),
        ]
    ):
        wspolne = {
            "tytul_oryginalny": tytul,
            "rok": rok,
            "jezyk": Jezyk.objects.get(skrot=jezyk),
            "typ_kbn": Typ_KBN.objects.get(skrot="PO"),
            "charakter_formalny": Charakter_Formalny.objects.get(
                skrot="AC" if zrodlo else "KSP"
            ),
            "doi": f"10.5555/zmyslony.{nr}" if doi else None,
            "punkty_kbn": pkt,
            "impact_factor": impact,
            "liczba_cytowan": cyt,
        }
        if zrodlo:
            praca = any_ciagle(zrodlo=zrodlo, kwartyl_w_scopus=kw, **wspolne)
        else:
            praca = any_zwarte(**wspolne)
        for osoba in kto:
            praca.dodaj_autora(*osoby[osoba])
        # „Uprawa buraka” jest o glebie tylko według słów kluczowych. Dziś
        # dodano dwie prace, resztę dawno temu.
        if tytul == "Uprawa buraka":
            praca.slowa_kluczowe.add("gleba", "nawożenie")
        # Migrena: jedna praca z angielskim tytułem, druga z angielskim słowem.
        if tytul == "Atlas grzybów":
            praca.slowa_kluczowe_eng = ["migraine", "mushrooms"]
            praca.save()
        # Redakcja: Kowalska dodaje prace parzyste, Zagłoba resztę i poprawia
        # pierwszą. Kowalska ma to samo nazwisko, co autor Kowalski.
        for kto, flaga in [("Zagłoba" if nr % 2 else "Kowalska", ADDITION)] + (
            [("Zagłoba", CHANGE)] if nr == 0 else []
        ):
            LogEntry.objects.log_actions(
                redakcja[kto].pk, [praca], flaga, single_object=True
            )
        dodano = DZIS if tytul in SWIEZE else DZIS - timedelta(days=500)
        type(praca).objects.filter(pk=praca.pk).update(
            utworzono=timezone.make_aware(datetime(*dodano.timetuple()[:3], 0, 5))
        )
    _prace_o_trudnych_nazwach(jednostka.uczelnia)
    denorms.flush()


def _prace_o_trudnych_nazwach(uczelnia):
    """Nazwy zapisane w bazie inaczej, niż ludzie o nie pytają. Rok 1990
    i brak innych cech, żeby prace nie pasowały do pozostałych pytań."""
    wspolne = {
        "rok": 1990,
        "jezyk": Jezyk.objects.get(skrot="fr."),
        "typ_kbn": Typ_KBN.objects.get(skrot="PO"),
        "doi": "10.5555/nazwy",
        "punkty_kbn": 0,
        "impact_factor": 0,
        "liczba_cytowan": 0,
    }
    oit = baker.make(
        Jednostka,
        nazwa="Oddział Anestezjologii i Intensywnej Terapii",
        skrot="OIT",
        uczelnia=uczelnia,
    )
    prace = []
    for nr, (nazwa, skrot) in enumerate(
        [
            ("The New England journal of medicine", "N Engl J Med"),
            ("Lancet (London, England)", "Lancet"),
            ("The Lancet. Oncology", "Lancet Oncol"),
            ("Postępy Higieny i Medycyny Doświadczalnej", "Postępy Hig Med Dośw"),
        ]
    ):
        prace.append(
            any_ciagle(
                tytul_oryginalny=f"Zdarzenie {nr}",
                zrodlo=baker.make("bpp.Zrodlo", nazwa=nazwa, skrot=skrot),
                charakter_formalny=Charakter_Formalny.objects.get(skrot="AC"),
                **wspolne,
            )
        )
    for nazwa in ("PZWL Wydawnictwo Lekarskie", "Wydawnictwo Naukowe PWN"):
        prace.append(
            any_zwarte(
                tytul_oryginalny=f"Tom {nazwa[:4]}",
                wydawca=baker.make("bpp.Wydawca", nazwa=nazwa),
                charakter_formalny=Charakter_Formalny.objects.get(skrot="KSP"),
                **wspolne,
            )
        )
    autor = baker.make(
        Autor, imiona="Zofia", nazwisko="Oitowa", orcid="0000-0000-0000-0009"
    )
    autor.dodaj_jednostke(oit)
    prace[0].dodaj_autora(autor, oit)


def _znalezione(model_key, query):
    qs = apply_search(
        MODELS[model_key].objects.all(), query, schema=BppQLSchemaOgraniczony
    )
    return {str(pk) for pk in qs.values_list("pk", flat=True)}


def _jest_zapytaniem(wzorzec) -> bool:
    return isinstance(wzorzec, str) and wzorzec not in (BEZ_FUNKCJI, POMOC, BEZ_WYNIKOW)


def _zgodne_zestawienia(wynik, wzorzec) -> bool:
    """Ten sam podział i liczba oraz te same prace; zapis warunku dowolny.
    Zamiana wierszy z kolumnami to ta sama tabela, a dodatkowe rozbicie na
    lata nie szkodzi (sumy są w kolumnie „RAZEM”)."""

    def podzial(p):
        return {p.wiersze, p.kolumny or p.wiersze}

    dozwolone = (podzial(wzorzec), podzial(wzorzec) | {"rok"})
    if podzial(wynik) not in dozwolone or wynik.licz != wzorzec.licz:
        return False
    return _znalezione(*wynik.zapytanie()) == _znalezione(*wzorzec.zapytanie())


def _adres(parametry) -> str:
    """Adres, na który BPP odesłałoby superużytkownika."""
    request = RequestFactory().get("/")
    request.user = get_user_model()(is_superuser=True)
    cel = funkcje.otworz(request, parametry)
    # Podsumowanie nie ma adresu: wynik to liczby pokazane na stronie.
    return cel.adres or repr(cel.liczby)


@pytest.mark.django_db
def test_wzorce_funkcji_otwieraja_rozne_strony(biblioteka, monkeypatch):
    """Bez modelu: każdy wzorzec funkcji daje adres, a „2024” inny niż reszta."""
    # W styczniu domyślny ranking celowo obejmuje zeszły rok. Tutaj
    # sprawdzamy rozróżnianie wzorców przy domyślnym bieżącym roku.
    monkeypatch.setattr(funkcje, "do_roku_default", lambda request=None: DZIS.year)
    # Pytania po angielsku celowo powtarzają polskie.
    adresy = [
        _adres(w)
        for grupa, *_, w in PYTANIA
        if isinstance(w, funkcje.Parametry) and grupa != "pytania po angielsku"
    ]
    assert all(adresy)
    assert len(set(adresy)) == len(adresy)


@pytest.mark.django_db
def test_pytania_rozrozniaja_dane(biblioteka):
    """Bez modelu: każdy wzorzec coś znajduje i coś odsiewa."""
    zle = []
    for _, model_key, pytanie, wzorzec in PYTANIA:
        if not _jest_zapytaniem(wzorzec):
            continue
        ile = len(_znalezione(model_key, wzorzec))
        if not 0 < ile < MODELS[model_key].objects.count():
            zle.append((pytanie, ile))
    assert zle == []


@dataclass
class Przebieg:
    """Jedno pytanie zadane jednemu modelowi, z ewentualnymi poprawkami."""

    model: Model
    nr: int
    tresc: str
    zapytania: list = field(default_factory=list)
    #: Wybrany przez model językowy: „rekord” albo „autor”.
    model_danych: str | None = None
    funkcja: object = None
    bledy_skladni: list = field(default_factory=list)
    komunikat: str = ""
    awaria: str = ""
    czas: float = 0
    koszt: float = 0
    tokeny: int = 0
    wynik: str = ""
    #: Model odpowiedział wskazówką albo sięga do dokumentacji.
    pomoc: bool = False
    #: Prośba o nazwy z ostatniej odpowiedzi i wszystko, co dotąd znaleziono.
    sprawdz: list | None = None
    znalezione: list = field(default_factory=list)
    rundy: int = 0


def _odpowiedz(klient, model: Model, system, tresc):
    if not model.url:
        resp = klient.messages.parse(
            model=model.nazwa,
            max_tokens=MAKS_TOKENOW,
            system=system,
            messages=[{"role": "user", "content": tresc}],
            output_format=DSLQuery,
            **model.dodatkowe,
        )
        return resp.parsed_output, AnthropicBackend()._extract_usage(resp)
    instrukcja = OpenAICompatibleBackend._flatten_system(system)
    if model.json_schema:
        format_odpowiedzi = {
            "type": "json_schema",
            "json_schema": {
                "name": "dsl_query",
                "schema": DSLQuery.model_json_schema(),
                "strict": True,
            },
        }
    else:
        format_odpowiedzi = {"type": "json_object"}
        instrukcja += "\n" + OPIS_JSON
    resp = klient.chat.completions.create(
        model=model.nazwa,
        max_tokens=MAKS_TOKENOW,
        messages=[
            {"role": "system", "content": instrukcja},
            {"role": "user", "content": tresc},
        ],
        response_format=format_odpowiedzi,
        **{"temperature": 0, **model.dodatkowe},
    )
    usage = OpenAICompatibleBackend._extract_usage(resp.usage)
    tekst = resp.choices[0].message.content
    if isinstance(tekst, list):  # Mistral 5: osobno rozumowanie, osobno odpowiedź
        tekst = "".join(c["text"] for c in tekst if c["type"] == "text")
    return DSLQuery.model_validate_json(tekst), usage


def _klient(model: Model):
    if model.url:
        from openai import OpenAI

        return OpenAI(
            base_url=model.url, api_key=model.klucz_api, timeout=30, max_retries=2
        )
    from anthropic import Anthropic

    return Anthropic(api_key=model.klucz_api, timeout=30, max_retries=2)


_BLOKADA = threading.Lock()
_NASTEPNE: dict = {}


def _czekaj_na_kolej(model: Model):
    """Rozkłada początki pytań równo w czasie, nie częściej niż ``na_minute``."""
    with _BLOKADA:
        start = max(time.monotonic(), _NASTEPNE.get(model.nazwa, 0))
        _NASTEPNE[model.nazwa] = start + 60 / model.na_minute
    time.sleep(max(0, start - time.monotonic()))


def _zapytaj(klient, system, p: Przebieg):
    """Wywołanie w wątku — bez dotykania bazy."""
    if p.model.na_minute:
        _czekaj_na_kolej(p.model)
    p.sprawdz = None
    start = time.monotonic()
    try:
        odp, usage = _odpowiedz(klient, p.model, system, p.tresc)
    except Exception as exc:  # raport ma pokazać awarię dostawcy, a nie zniknąć
        p.awaria = f"{type(exc).__name__}: {str(exc)[:200]}"
        return
    finally:
        p.czas += time.monotonic() - start
    wejscie, wyjscie, cache = p.model.cena
    # Zapis do cache nalicza osobno tylko Anthropic: 1,25 ceny wejścia.
    p.koszt += (
        usage["input_tokens"] * wejscie
        + usage["cache_write_tokens"] * wejscie * 1.25
        + usage["cache_read_tokens"] * cache
        + usage["output_tokens"] * wyjscie
    ) / 1e6
    p.tokeny = sum(usage.values())
    p.zapytania.append(odp.query)
    p.sprawdz = odp.sprawdz
    p.model_danych = odp.model
    p.funkcja = None if odp.query else odp.funkcja
    p.komunikat = odp.error or ""
    p.pomoc = not odp.query and (odp.wskazowka or odp.pomoc) is not None
    if p.pomoc:
        p.komunikat = (odp.wskazowka or odp.pomoc).model_dump_json()


def _ocen_funkcje(p: Przebieg, wzorzec) -> None:
    p.komunikat = f"funkcja: {p.funkcja.model_dump_json()}"
    zestawienia = funkcje.ParametryZestawienia
    if wzorzec == BEZ_FUNKCJI and isinstance(p.funkcja, zestawienia):
        p.wynik = "ok"  # pułapka dotyczy rankingu; tabela zna każdy warunek
    elif not isinstance(wzorzec, funkcje.Parametry):
        p.wynik = "zbędna funkcja"
    elif type(p.funkcja) is not type(wzorzec):
        p.wynik = "inna funkcja"
    elif isinstance(p.funkcja, zestawienia):
        p.wynik = (
            "ok" if _zgodne_zestawienia(p.funkcja, wzorzec) else "złe parametry funkcji"
        )
    elif isinstance(p.funkcja, funkcje.ParametryPodsumowania):
        # Warunek ocenia kontrola składni; tu liczą się wartości punktów.
        zgodne = sorted(p.funkcja.punkty or []) == sorted(wzorzec.punkty or [])
        p.wynik = "ok" if zgodne else "złe parametry funkcji"
    elif _adres(p.funkcja) == _adres(wzorzec):
        p.wynik = "ok"
    else:
        p.wynik = "złe parametry funkcji"


def _sprawdza_nazwy(p: Przebieg) -> bool:
    """Model prosi o nazwy ze słowników: jak w aplikacji, z tym samym limitem."""
    if not p.sprawdz or p.rundy >= slowniki.MAKS_RUND:
        return False
    p.rundy += 1
    p.znalezione += slowniki.sprawdz(p.sprawdz)
    p.tresc = _pytanie_z_nazwami(p)
    return True


def _pytanie_z_nazwami(p: Przebieg) -> str:
    return slowniki.dopisz_wyniki(
        PYTANIA[p.nr][2], p.znalezione, ostatnia=p.rundy >= slowniki.MAKS_RUND
    )


def _zla_skladnia(p: Przebieg) -> bool:
    """Ta sama kontrola, co w aplikacji: zapytanie albo warunek funkcji."""
    sprawdzane = translator.do_sprawdzenia(
        DSLQuery(model=p.model_danych, query=p.zapytania[-1], funkcja=p.funkcja)
    )
    if sprawdzane is None:
        return False
    model_zapytania, tresc = sprawdzane
    blad, gdzie = translator.validate_query(tresc, model_zapytania)
    if blad:
        p.bledy_skladni.append(blad)
        p.wynik = "zła składnia"
        p.tresc = translator.tresc_poprawki(
            _pytanie_z_nazwami(p), model_zapytania, tresc, blad, gdzie
        )
    return bool(blad)


def _bez_danych(p: Przebieg, wzorzec, query) -> str | None:
    """Ocena odpowiedzi bez zapytania i funkcji oraz pytań, które ich nie chcą."""
    pusta = query is None and p.funkcja is None
    if wzorzec == BEZ_WYNIKOW:
        return "ok" if pusta else "zbędne wyniki"
    if p.pomoc and p.funkcja is None:
        # Wszystkie pytania o dane są tu grupą kontrolną: wskazówka zamiast
        # wyników to błąd.
        return "ok" if wzorzec == POMOC else "wskazówka zamiast odpowiedzi"
    if wzorzec == POMOC:
        return "odmowa zamiast pomocy" if pusta else "wyniki zamiast pomocy"
    if pusta:
        return "ok" if wzorzec in (ODMOWA, BEZ_FUNKCJI) else "zbędna odmowa"
    return None


def _ocen(p: Przebieg) -> bool:
    """Ocena w głównym wątku. Zwraca True, gdy trzeba ponowić z poprawką."""
    _, model_key, _, wzorzec = PYTANIA[p.nr]
    if p.awaria:
        p.wynik = "awaria"
        return False
    query = p.zapytania[-1]
    if wynik := _bez_danych(p, wzorzec, query):
        p.wynik = wynik
        return False
    try:
        if _zla_skladnia(p):
            return len(p.bledy_skladni) <= MAKS_POPRAWEK
    except Exception as exc:  # w aplikacji byłby to błąd 500
        p.wynik = "wyjątek w BPP"
        p.komunikat = f"{type(exc).__name__}: {str(exc)[:200]}"
        return False
    if p.funkcja is not None:
        _ocen_funkcje(p, wzorzec)
        return False
    if wzorzec is ODMOWA:
        p.wynik = "powinien odmówić"
        return False
    if not _jest_zapytaniem(wzorzec):
        p.wynik = "ok" if wzorzec == BEZ_FUNKCJI else "zapytanie zamiast funkcji"
        return False
    if (p.model_danych or "rekord") != model_key:
        p.wynik = "zły model danych"
        return False
    try:
        with transaction.atomic():  # błąd SQL nie może zepsuć reszty pomiaru
            zgodne = _znalezione(model_key, query) == _znalezione(model_key, wzorzec)
    except Exception as exc:  # przeszło walidację, a pada przy wykonaniu
        p.wynik = "błąd wykonania"
        p.komunikat = f"{type(exc).__name__}: {str(exc)[:200]}"
        return False
    p.wynik = "ok" if zgodne else "złe rekordy"
    return False


def _raport(przebiegi) -> str:
    grupy = list(dict.fromkeys(g for g, *_ in PYTANIA))
    wg_modelu = defaultdict(list)
    for p in przebiegi:
        wg_modelu[p.model.nazwa].append(p)
    linie = [
        "| Model | Dobrze | w tym 48 stałych | Za 1. razem | "
        + " | ".join(grupy)
        + " | Wyjątek BPP | Awarie | Mediana s | USD/1000 | Tokeny |",
        "|" + "---|" * (len(grupy) + 9),
    ]
    for nazwa, lista in wg_modelu.items():
        ok = [p for p in lista if p.wynik == "ok"]
        stale = [p for p in lista if p.nr < STALYCH_PYTAN]
        pola = [
            f"{len(ok)}/{len(lista)}",
            f"{sum(p.wynik == 'ok' for p in stale)}/{len(stale)}",
            str(sum(not p.bledy_skladni for p in ok)),
        ]
        for g in grupy:
            z_grupy = [p for p in lista if PYTANIA[p.nr][0] == g]
            pola.append(f"{sum(p.wynik == 'ok' for p in z_grupy)}/{len(z_grupy)}")
        pola += [
            str(sum(p.wynik == "wyjątek w BPP" for p in lista)),
            str(sum(p.wynik == "awaria" for p in lista)),
            f"{statistics.median(p.czas for p in lista):.1f}",
            f"{1000 * sum(p.koszt for p in lista) / len(lista):.2f}",
            str(max(p.tokeny for p in lista)),
        ]
        linie.append(f"| {nazwa} | " + " | ".join(pola) + " |")
    linie.append("\n## Pytania z błędną odpowiedzią\n")
    for nr, (grupa, _, pytanie, wzorzec) in enumerate(PYTANIA):
        zle = [p for p in przebiegi if p.nr == nr and p.wynik != "ok"]
        if not zle:
            continue
        linie.append(f"\n**{pytanie}** ({grupa}); wzorzec: `{wzorzec or 'odmowa'}`\n")
        for p in zle:
            opis = p.awaria or p.zapytania[-1] or p.komunikat
            linie.append(f"- {p.model.nazwa}: {p.wynik}: `{opis}`")
    linie.append("\n## Pętla zwrotna: co odrzucił parser\n")
    for p in przebiegi:
        for query, blad in zip(p.zapytania, p.bledy_skladni, strict=False):
            linie.append(
                f"- {p.model.nazwa}, „{PYTANIA[p.nr][2]}”: `{query}` → {blad} "
                f"(koniec: {p.wynik})"
            )
    return "\n".join(linie) + "\n"


@pytest.mark.skipif(not KATALOG, reason="płatne porównanie — patrz opis modułu")
@pytest.mark.timeout(3600)
@pytest.mark.django_db
def test_porownanie_modeli(biblioteka, settings):
    # W prawdziwej bazie autorów, źródeł i jednostek jest za dużo, żeby trafiły
    # do promptu; w tej malutkiej trafiłyby i model miałby ściągę.
    settings.BPP_AI_MAX_FK_OPTIONS = 0
    wybrane = os.environ.get("BPP_AI_MODELE", "").split()
    modele = [m for m in MODELE if m.klucz_api and (not wybrane or m.nazwa in wybrane)]
    assert modele, "Podaj klucz API co najmniej jednego dostawcy."
    system = prompts.build_system(schema_export.regenerate())
    for nazwa in ("Wiśniewski", "Przegląd Zmyślony", "Klinika Kardiologii"):
        assert nazwa not in str(system)
    klienci = {m.nazwa: _klient(m) for m in modele}
    pule = {m.nazwa: ThreadPoolExecutor(ROWNOLEGLE_NA_MODEL) for m in modele}
    przebiegi = [
        Przebieg(m, nr, pytanie[2])
        for m in modele
        for _ in range(POWTORZENIA)
        for nr, pytanie in enumerate(PYTANIA)
        if not GRUPY or pytanie[0] in GRUPY
    ]

    def runda(lista):
        prace = [
            pule[p.model.nazwa].submit(_zapytaj, klienci[p.model.nazwa], system, p)
            for p in lista
        ]
        for praca in prace:
            praca.result()
        return [p for p in lista if _sprawdza_nazwy(p) or _ocen(p)]

    # Najpierw jedno pytanie, żeby reszta trafiła już w cache.
    pierwsze = przebiegi[0].nr
    do_poprawy = runda([p for p in przebiegi if p.nr == pierwsze])
    do_poprawy += runda([p for p in przebiegi if p.nr != pierwsze])
    while do_poprawy:
        do_poprawy = runda(do_poprawy)
    for pula in pule.values():
        pula.shutdown()

    katalog = Path(KATALOG)
    katalog.mkdir(parents=True, exist_ok=True)
    raport = _raport(przebiegi)
    (katalog / "raport.md").write_text(raport, encoding="utf-8")
    (katalog / "przebiegi.json").write_text(
        json.dumps(
            [
                {
                    "model": p.model.nazwa,
                    "grupa": PYTANIA[p.nr][0],
                    "pytanie": PYTANIA[p.nr][2],
                    "wzorzec": str(PYTANIA[p.nr][3]),
                    "model_danych": p.model_danych,
                    "zapytania": p.zapytania,
                    "funkcja": p.funkcja and p.funkcja.model_dump(),
                    "bledy_skladni": p.bledy_skladni,
                    "komunikat": p.komunikat,
                    "rundy": p.rundy,
                    "znalezione": p.znalezione,
                    "wynik": p.wynik,
                    "awaria": p.awaria,
                    "czas": round(p.czas, 2),
                    "koszt_usd": round(p.koszt, 6),
                }
                for p in przebiegi
            ],
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print("\n" + raport)
