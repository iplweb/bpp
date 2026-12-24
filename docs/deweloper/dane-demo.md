# Dane demo (`create_demo_data`)

Generator syntetycznych danych demo z wymiennymi motywami.

## Szybki start

```bash
uv run python src/manage.py create_demo_data \
    --motyw trylogia \
    --autorow 200 --ile-ciaglych 1000 --ile-zwartych 500 \
    --yes-i-am-sure --confirm-db <NAZWA_BAZY>
```

Z przeglądarki: kreator pierwszego uruchomienia (pusta baza) pyta
„Utworzyć dane demo?” i generuje je w tle w tej samej skali (bez metryk
ewaluacyjnych — polecenie konsolowe je liczy) — patrz
[Pierwsze uruchomienie](../administrator/pierwsze-uruchomienie.md)
i `src/bpp_setup_wizard/README.md`. Nowy motyw dopisz też do
`OPISY_MOTYWOW` w `src/bpp_setup_wizard/dane_demo.py` (pilnuje tego test),
a nowy pasek postępu (`desc=` w `make_progress`) — do `ETAPY_GENERATORA`
w tym samym pliku, żeby pasek kreatora nie stał w miejscu.

## Gotowa baza demo do pobrania (`make demo`)

Zamiast generować dane od nowa przy każdym uruchomieniu, pobierz gotową bazę:

```bash
make demo                           # pobierz (raz) i uruchom run-site
make demo ARGS="--no-browser"       # argumenty dla run-site
make pr PR=856 DUMP=demo            # PR na tej samej bazie demo
uv run python bin/demo-dump.py pobierz   # tylko ścieżka do pliku w cache
```

Baza to motyw **Trylogia** (`--bez-prefiksu --seed 42`, skala zrzutów
ekranu) w stanie „glowny” z `bin/zrzuty/docs-screenshots-wszystko.py`: dane ze
wszystkich skryptów `bin/zrzuty/dane/*.py` poza stanami osobnymi (import
POL-on, tabela krzyżowa), przeliczony `denorm`. `run-site` dokłada migracje
nowsze niż dump, więc starszy dump działa z nowszym kodem.

**Konta.** W opublikowanym dumpie **żadne konto nie działa** — wszystkie są
wyłączone i bez hasła (rekordy zostają, bo odwołuje się do nich historia
zmian i zgłoszenia). Lokalnie `make demo` / `make pr DUMP=demo` (czyli
`bin/demo-dump.py pobierz`) włącza konta demo z hasłem = login, a `run-site`
zakłada jak zawsze `admin`/`admin`:

| Konto | Rola | Grupy |
|---|---|---|
| `zagloba` | superużytkownik | — |
| `podbipieta` | panel admina | wprowadzanie danych, administracja |
| `skrzetuski` | panel admina | wprowadzanie danych, eksport do DSpace, zgłoszenia publikacji |
| `charlamp` | panel admina | wprowadzanie danych |
| `krystyna` | zwykłe konto | generowanie raportów |
| `olenka` | zwykłe konto, powiązane z autorką Aleksandrą Billewicz | — |
| `rzedzian` | zwykłe konto | — |

Lista włączanych kont jest w `meta.json` (`konta_demo`).

Pliki leżą w GitHub Release
[`demo-data`](https://github.com/iplweb/bpp-demo-data/releases/tag/demo-data)
osobnego, publicznego repozytorium `iplweb/bpp-demo-data` (żeby nie mieszać
się z wydaniami BPP). Release jest jeden i nadpisywany przy przebudowie —
nie powstaje przy każdym wydaniu BPP:
`bpp-demo-trylogia.sql.gz`, archiwum plików media (np. PDF zgłoszenia,
rozpakowywane do `src/media/`) i `meta.json` (data, commit). Cache:
`~/.cache/bpp-demo/` (`BPP_DEMO_CACHE`); skrypt pobiera ponownie tylko wtedy,
gdy na GitHubie jest nowsza wersja, a bez sieci używa cache.

**Przebudowa** — po zmianach generatora, skryptów `bin/zrzuty/dane/*.py` albo gdy
lista migracji do dociągnięcia zrobi się długa:

```bash
systemd-run --user --scope -q --slice=pytest.slice -p MemoryMax=12G -- \
    make demo-dump-opublikuj
```

Buduje z czystego drzewa roboczego (dump musi odpowiadać commitowi), trwa
kilkanaście minut i nadpisuje pliki w release. Sam dump bez wysyłania:
`uv run python bin/demo-dump.py zbuduj` (wynik w `demo-dump/`).

## Motywy (`--motyw`)

- `realistyczny` (domyślny) — polskie dane akademickie
- `mitologia` — mitologia grecka, rzymska, słowiańska i nordycka
- `trylogia` — Trylogia Sienkiewicza
- `lalka` — „Lalka” Bolesława Prusa
- `pan-tadeusz` — „Pan Tadeusz” Adama Mickiewicza
- `fredro` — komedie Aleksandra Fredry
- `legendy` — legendy polskie
- `andersen` — baśnie Hansa Christiana Andersena
- `dostojewski` — powieści Fiodora Dostojewskiego
- `guliwer` — „Podróże Guliwera” Jonathana Swifta (Wielka Akademia w Lagado)
- `verne` — powieści Juliusza Verne'a
- `alicja` — „Alicja w Krainie Czarów” i „Po drugiej stronie lustra”
  Lewisa Carrolla
- `miks` — wszystkie motywy fabularne naraz (bez `realistyczny`):
  największa różnorodność imion, nazwisk i tytułów

BPP jest produktem komercyjnym, więc motyw fabularny może powstać **tylko
z treści należących do domeny publicznej** — pilnuje tego test rejestru
(`test_tylko_domena_publiczna`). Z dzieł obcych bierzemy imiona, miejsca
i powszechnie znane tytuły; zdań ani neologizmów ze współczesnych przekładów
nie kopiujemy, elementów adaptacji filmowych nie używamy.

Motyw może mieć listę `imiona_zenskie` — przy tych imionach generator
odmienia nazwiska przymiotnikowe („Łęcki” → „Izabela Łęcka”).

Motyw może mieć „autorów obowiązkowych” (`autorzy_obowiazkowi`), tworzonych
zawsze jako pierwsi i nigdy nie losowanych drugi raz. `trylogia` (i `miks`)
ma ich kilku — Aleksandra Billewicz, Andrzej Kmicic, Roch Kowalski itd. —
bo skrypty zrzutów ekranu (`bin/zrzuty/dane/*.py`) szukają ich po nazwisku.

## Wybrane flagi

- `--bez-prefiksu` — pełny realizm (bez markera „Demo —")
- `--procent-ze-streszczeniem 70` — odsetek prac ze streszczeniem
- `--od-roku 2020 --do-roku 2026` — zakres lat prac
- `--seed 123` — deterministyczny wynik
- `--uzytkownik LOGIN` — komu przypisać wpisy „utworzono" w historii
  rekordów (domyślnie konto techniczne `bpp-system`)
- `--zgloszen 40` — liczba zgłoszeń publikacji (`zglos_publikacje`);
  `0` wyłącza ich generowanie

## Historia rekordów demo (`--uzytkownik`)

Generator zapisuje `bulk_create`, więc bez dodatkowego kroku rekordy demo
nie miałyby żadnego śladu na stronie „Historia" w adminie. Dlatego na koniec
generowania każdy utworzony rekord z własną stroną w adminie dostaje wpis
historii (`LogEntry`, akcja „dodano") o treści:

> Utworzono poleceniem create_demo_data (dane demonstracyjne, motyw: …, seed=…)

Dotyczy to: uczelni (tylko gdy stworzył ją generator), jednostek i wydziałów,
autorów, powiązań autor–dyscyplina, źródeł, wydawców, wydawnictw ciągłych
i zwartych oraz zgłoszeń publikacji. Pominięte są obiekty edytowane
w inline'ach (autorzy prac, streszczenia, punktacja źródeł, poziomy
wydawców) i dane wyliczane (liczba N, metryki ewaluacji).

Modele wersjonowane przez django-reversion (autor, uczelnia) dostają
dodatkowo wersję „utworzenia" z tym samym komentarzem — każdy rekord we
własnej rewizji, żeby przywrócenie wersji jednego autora nie cofało
pozostałych. Na stronie „Historia" autora wpis „Utworzono…" pojawia się
raz.

Wpisy są przypisane do konta technicznego `bpp-system` (to samo konto
podpisuje inne operacje systemowe); `--uzytkownik LOGIN` przypisuje je
wskazanemu użytkownikowi, np. superużytkownikowi uruchamiającemu komendę.

`cleanup_demo_data` usuwa razem z obiektami demo całą ich historię
(`LogEntry` i wersje reversion, także z późniejszych edycji) — nie zostaje
osierocona historia.

## Zgłoszenia publikacji (`--zgloszen`)

Generator tworzy zgłoszenia publikacji rozłożone po wszystkich statusach
obiegu (nowe, wymaga zmian, po zmianach, zaakceptowane, zaimportowane,
odrzucone, spam) — przy `--zgloszen` ≥ 7 każdy status występuje co
najmniej raz:

- zaakceptowane i zaimportowane są podpięte (`odpowiednik_w_bpp`) do
  wygenerowanych prac WC/WZ i przejmują ich tytuł, rok, DOI i autorów;
- pozostałe mają tytuły z wybranego motywu i 1–5 autorów demo
  z jednostkami i dyscyplinami;
- część ma DOI, adres „Dostępna w sieci pod adresem", formę dostępu
  i informację o opłatach; zwrócone mają przyczynę zwrotu i kod edycji;
- adresy e-mail zgłaszających są w domenie `demo.example.org`;
- pliki załączników nie są tworzone.

## Co jeszcze powstaje (dodatki)

Poza uczelnią, autorami, czasopismami i pracami generator dokłada kilka
rzeczy, dzięki którym na bazie demo nie są puste narzędzia redakcyjne
i porządkowe. Każdy dodatek ma własny generator losowy (`<seed>-<nazwa>`),
więc dla danego `--seed` rdzeń danych jest taki sam jak bez dodatków.
`--bez-dodatkow` wyłącza wszystkie naraz.

- **Dwudyscyplinowcy** (`--dwudyscyplinowcow 8`, `0` — wcale): autorzy
  z pseudonimem „dwudyscyplinowy” (widać go przy nazwisku w całym BPP),
  dyscyplina 60% + subdyscyplina 40% w każdym roku (rodzaj „N”), po 6
  artykułów — połowa przypisana do subdyscypliny i opublikowana
  w czasopiśmie, które ma tę dyscyplinę (praca „zgodna” w module
  dwudyscyplinowców). Ekran pokazuje okres wybrany na górnym pasku.
- **Rzadsze rodzaje rekordów** (`--bez-rzadkich-typow`): prace doktorskie
  (z promotorem) i habilitacyjne, patenty z autorami, konferencje (przy
  ~5% prac), serie wydawnicze (~10% książek, z numerem w serii), granty
  (~3% prac), nagrody (kilka książek).
- **Celowe „brudy”** (`--bez-brudow`):
  - zdublowani autorzy — to samo imię i nazwisko, inicjał zamiast imienia
    albo nazwisko dwuczłonowe; jedna praca oryginału przeniesiona na
    duplikat (duplikat nie ma dyscypliny, więc ta praca jest też
    rozbieżnością „brak przypisania”);
  - zdublowane czasopisma — ten sam ISSN, inna nazwa, bez odpowiednika
    w PBN, z jedną przeniesioną pracą;
  - zdublowane prace ciągłe — ten sam tytuł, rok, czasopismo i autorzy
    (co druga także z tym samym DOI);
  - rozbieżne dyscypliny autorów prac (dyscyplina spoza przypisań autora
    albo jej brak) i punkty pracy inne niż punktacja czasopisma.

  Generator ich nie wyszukuje — deduplikatory i porównania uruchamia
  użytkownik („Skanuj” na ekranie deduplikatora). Skan znajdzie też
  trochę „naturalnych” podobieństw: losowe nazwiska i tytuły czasem się
  powtarzają.
- **Lustro PBN** (`--bez-pbn`) — lokalne tabele PBN wypełnione tak, jakby
  BPP pobrało je z PBN; bez sieci i bez tokenu:
  - instytucja (uczelnia demo), czasopisma z punktami i dyscyplinami,
    wydawcy z punktami, naukowcy (autorzy z dyscypliną), publikacje
    (~70% prac), oświadczenia instytucji, historia wysyłki (~85% wysłane,
    ~10% błąd, ~5% w toku);
  - celowe różnice: inna punktacja (~10% czasopism, jeden rok) lub
    dodatkowa dyscyplina (~5%), literówka w tytule / brakujący autor /
    inny DOI (~5% publikacji), inna dyscyplina w oświadczeniu (~4%),
    oświadczenie autora spoza publikacji, 5 publikacji i 3 naukowców
    tylko w PBN, 2 czasopisma usunięte w PBN (z aktywnym następcą o tym
    samym ISSN — do przemapowania);
  - dane wyglądają na pobrane z PBN w chwili generowania: wpisy
    o pobraniu publikacji, osób z instytucji i czasopism mają tę datę
    i użytkownika „system” (na świeżej instalacji nie ma jeszcze kont).
    Jak po prawdziwym pobraniu, po 7 dniach ekrany PBN zaczną prosić
    o świeże dane.

  Porównań BPP↔PBN generator nie uruchamia — listy rozbieżności
  (dyscypliny z oświadczeń, czasopisma) wypełniają się po kliknięciu
  „Przebuduj”/„Przelicz” na ich ekranach. Przyciski wysyłki do PBN nadal
  wymagają prawdziwego PBN.
- **Konta demo** (`--konta-demo`, domyślnie WYŁĄCZONE): `admin`
  (superużytkownik), `redaktor` (wprowadzanie danych, zgłoszenia
  publikacji, indeks autorów), `raporty` (generowanie raportów), `user`
  (bez uprawnień, powiązany z autorem demo). Hasło = login. Istniejącego
  konta generator nie zmienia. Hasła są jawne, więc to opcja tylko dla
  instancji demonstracyjnych — i nie dla bpp-wsl, gdzie pierwsze konto
  zakłada kreator (kreator pomija ten krok, gdy w bazie jest już
  jakiekolwiek konto).

Kolejność ma znaczenie dla czasu: dodatki, które zmieniają prace (także
lustro PBN), idą **przed** przeliczeniem punktów i slotów. Punkty każdej
pracy generator liczy raz i kasuje przy tym jej znacznik denorm
`cached_punkty_dyscyplin`; zmiana dowolnej kolumny pracy po tym etapie
ustawia znacznik ponownie i `denorm_flush` liczy tę pracę jeszcze raz.

Na skali bpp-wsl (200 autorów, 1000 + 500 prac) dodatki wydłużają
generowanie o kilka sekund.

## Plik POL-on do importu (`--polon-plik`)

Generator potrafi zapisać fałszywy eksport POL-on „Rozszerzone zestawienie
pracowników podmiotu" dla uczelni demo — do przećwiczenia „integracje → import
dyscyplin z XLS" i „ewaluacja → liczba N" na bazie demo.

Przy tworzeniu danych (plik powstaje na samym końcu):

```bash
uv run python src/manage.py create_demo_data --motyw trylogia --seed 42 \
    --polon-plik /tmp/ \
    --yes-i-am-sure --confirm-db <NAZWA_BAZY>
```

Na istniejącej bazie demo (wygenerowanej albo odtworzonej z dumpa; baza
jest tylko czytana):

```bash
uv run python src/manage.py generuj_plik_polon_demo --out /tmp/
```

Podanie katalogu daje nazwę jak w prawdziwym eksporcie
(`rozszerzone_zestawienie_pracownikow_podmiotu_na_dzien_wygenerowania_raportu_<RRRR-MM-DD>.xlsx`).

Domyślnie plik zawiera cztery dyscypliny z celem FTE N na rok: filozofia (16),
nauki teologiczne (5), biotechnologia (15), archeologia (14) — po imporcie
liczba N wychodzi ≥ 12 w trzech z nich, a „nauki teologiczne" są
nieraportowane (< 12). Własne dyscypliny i cele:
`--dyscypliny filozofia=16 "nauki teologiczne=5"` (w `create_demo_data`:
`--polon-dyscypliny`); nazwy muszą być dokładnie takie jak w słowniku
dyscyplin.

Zawartość pliku:

- ok. 75% wierszy to osoby w liczbie N (kilka w dwóch dyscyplinach, 60/40),
  po ok. 10% pracowników badawczo-dydaktycznych spoza N (B) i dydaktycznych (Z);
- do pliku trafiają tylko autorzy uczelni o **unikalnym** imieniu i nazwisku
  (importer nie rozstrzygnie imienników); brakujący ORCID dostaje fałszywy,
  poprawny numer (wyłączenie w `generuj_plik_polon_demo`: `--bez-orcid`);
- cztery celowo błędne wiersze: zatrudnienie w innej uczelni (pominięty),
  osoba spoza BPP, dyscyplina spoza słownika („szermierka stosowana") i
  osoba w N bez wymiaru etatu. Wyłączenie: `--bez-blednych-wierszy`
  (w `create_demo_data`: `--polon-bez-blednych-wierszy`).

Plik nie ma roku — zaimportuj go cztery razy, z polem „Rok" 2022, 2023, 2024
i 2025 (z „Zapisz zmiany do bazy"), a potem „Oblicz liczbę N". Plik ma
własny generator losowy, więc `--polon-plik` nie zmienia pozostałych danych
dla danego `--seed`.

> Skrypt `bin/zrzuty/dane/sloty.py` oznacza **wszystkich** autorów jako „N" —
> po nim „nauki teologiczne" nie zejdą poniżej 12. Do pokazania dyscypliny
> nieraportowanej importuj plik na bazie bez tego skryptu.

## Sprzątanie

Manifest zapisany przy tworzeniu (np. `demo_data_manifest_*.json`):

```bash
uv run python src/manage.py cleanup_demo_data \
    --manifest <plik.json> --yes-i-am-sure --confirm-db <NAZWA_BAZY>
```

> Cleanup usuwa wyłącznie obiekty z manifestu (po PK) i ich historię —
> bezpieczny dla istniejących danych; razem z nimi znikają konta demo,
> lustro PBN i wpisy o pobraniu danych z PBN. Wyniki skanów i porównań
> uruchomionych przez użytkownika mogą potem wskazywać na usunięte
> rekordy — wystarczy uruchomić je ponownie. Po `create_demo_data` uruchom `denorm_flush`, by
> wypełnić cache opisów bibliograficznych.
