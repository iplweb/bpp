# Wyszukiwanie przez AI (`ai_search`)

Formularz „zapytaj po polsku" (`ai_search.views.ZapytanieAIView`) tłumaczy
pytanie w języku naturalnym (PL) na zapytanie [DjangoQL](https://github.com/ivelum/djangoql)
przy pomocy modelu językowego (domyślnie Mistral), a następnie przekierowuje do
istniejącego edytora zapytań (`bpp:zapytanie`) z gotowym DSL-em. Aplikacja
loguje każde zapytanie wraz z kosztem w `ai_search.models.AISearchQuery`
(admin: read-only, `/admin/ai_search/aisearchquery/`).

Funkcja jest domyślnie wyłączona.

## Czat z bazą (BETA)

`/ai-search/czat/` (`ai_search.views_czat.CzatView`) to rozmowa zamiast
jednego pytania. Korzysta z tej samej konfiguracji, limitów kosztów i dziennika.
Tłumaczy ten sam `translator.translate`, wołany z `czat=czat.Kontekst(…)`; bez
tego parametru formularz działa jak dotąd.

- **Akceptacja informacji** (`AkceptacjaCzatu`): bez niej nic nie idzie do
  modelu, także przy bezpośrednim POST. Pytamy ponownie po zmianie dostawcy AI
  albo po zwiększeniu `views_czat.WERSJA_INFORMACJI` (zrób to przy istotnej
  zmianie `_informacja.html`).
- **Historia**: 100 ostatnich własnych rozmów z bieżącej uczelni; tytułem jest
  pierwsze pytanie.
- **Zużycie** (`czat.zuzycie`): tokeny i koszt z dziennika, zapisane w turze.
  Na żywo licznik i podgląd odpowiedzi idą przez websocket (`Postep`).
- **Nadużycia**: model wypełnia `naduzycie` (wulgaryzmy, inny temat); czat
  odmawia, oznacza rozmowę i wysyła alert do GlitchTipa/Rollbara
  (`zglaszanie.zglos_naduzycie`), jeden na rozmowę.
- **Ocena i zgłoszenia** (`views_ocena.OcenaView`): łapka w dół trafia też do
  dziennika (`zla_ocena`), zgłoszenie idzie mailem na `BPP_AI_ZGLOSZENIA_EMAIL`
  (domyślnie `support@iplweb.pl`, puste wyłącza) z `Reply-To` użytkownika.
- **Admin → Rozmowy z AI**: wszystkie rozmowy, z wyszukiwaniem w treści, filtrem
  „co poszło źle” i pobieraniem JSON-a. Mówi o tym użytkownikom `_informacja.html`.
- **Koszt** widzi tylko superużytkownik (czat, licznik na żywo, admin, JSON);
  tokeny widzą wszyscy.
- **Wysokość**: przewija się rozmowa, nie strona; układ jest w samym CSS
  (`body:has(.ai-czat)`), bez pomiarów w skrypcie.
- **Format odpowiedzi modelu** (`czat.OdpowiedzCzatu`) ma dodatkowo `osoby`
  (kogo ustalić) i `dopytaj` z `opcje` (pytanie do użytkownika). Reguły są
  w `czat.OPIS_DLA_MODELU`, doklejane na końcu wspólnego promptu.
- **Osoby** (`osoby.py`) wyszukuje BPP. Jedna o dokładnie takim nazwisku trafia
  do modelu od razu; kilka albo tylko podobne wskazuje użytkownik. Model
  dostaje wyłącznie numer (`autorzy.autor.id = 12`), nigdy danych osób z bazy.
- **Kontekst** (`Kontekst.tresc`): ostatnie 8 tur jako tekst — wiadomość,
  zapytanie i liczba wyników — oraz ustalone osoby. Bez znalezionych prac.
- **Rozmowa** (`models.Rozmowa`) zapisuje tury i numery pierwszych pozycji;
  opisy są czytane z bazy przy każdym wyświetleniu. Otwiera ją tylko jej autor.
- Każde pytanie do modelu ma wpis w dzienniku z polem `rozmowa`.

## Włączenie krok po kroku (Mistral)

Zalecanym i domyślnym dostawcą jest [Mistral](https://mistral.ai/) — firma
z Francji, z tanim modelem i serwerem w Unii Europejskiej.

1. Załóż konto w panelu Mistrala i włącz **płatny plan** (rozliczenie za
   zużycie). Nie używaj planu darmowego: Mistral zastrzega sobie w nim prawo
   do trenowania modeli na pytaniach, a w pytaniach mogą być nazwiska.
2. W panelu administracyjnym (`admin.mistral.ai`) wejdź w **Privacy**
   i wyłącz **„Anonymous improvement data”**. Zrób to także na płatnym
   planie: dokumentacja Mistrala nie mówi, jakie jest tam ustawienie
   początkowe.
3. Utwórz klucz API.
4. Ustaw na serwerze BPP dwie zmienne i zrestartuj aplikację:

    ```bash
    BPP_AI_SEARCH_ENABLED=1
    BPP_AI_API_KEY=<klucz API>
    ```

5. Otwórz „szukaj → własnymi słowami”. Jeśli czegoś brakuje,
   strona napisze czego.

Model, adres i limity kosztów mają wartości domyślne. Klucz trzymaj wyłącznie
w konfiguracji serwera; nie trafia on do stron ani do dziennika zapytań.

Co warto wiedzieć o Mistralu (stan na 24.12.2026):

- Domyślny model to `mistral-5-flash` (Mistral 5 Flash). Mistral oznacza go
  jako „Public Preview”, więc nazwa i cena mogą się zmienić; poprzedni model
  przywraca `BPP_AI_MODEL=mistral-small-2603`.
- Domyślny adres `https://api.eu.mistral.ai/v1` przetwarza zapytania w UE
  i jest o 10% droższy. Główny adres `https://api.mistral.ai/v1` nie obiecuje
  miejsca przetwarzania. Na serwerze w UE działają tylko modele tam
  utrzymywane, a Mistral nie publikuje ich listy, więc dostępność modelu
  sprawdź własnym kluczem:

    ```bash
    curl -s https://api.eu.mistral.ai/v1/models \
        -H "Authorization: Bearer $BPP_AI_API_KEY" | grep -o '"mistral-5[^"]*"'
    ```

- Źródła: [cennik](https://docs.mistral.ai/inference/pricing),
  [serwery regionalne](https://docs.mistral.ai/inference/regional-inference),
  [dane a trenowanie](https://help.mistral.ai/en/articles/347617-do-you-use-my-user-data-to-train-your-artificial-intelligence-models),
  [wyłączenie](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training).

## Zmienne środowiskowe

| Zmienna | Domyślna | Znaczenie |
|---|---|---|
| `BPP_AI_SEARCH_ENABLED` | `False` | Włącza feature (link w menu + działający formularz). Gdy wyłączone **lub** brak poświadczeń aktywnego backendu, personel z dostępem do edytora zapytań widzi ekran instrukcji konfiguracji (zamiast 404), a pozycja w menu ma dopisek „(konfiguracja)". Niezalogowani/bez uprawnień: bez zmian (niewidoczne). |
| `ANTHROPIC_API_KEY` | — | Klucz używany tylko przez `BPP_AI_BACKEND=anthropic`, gdy `BPP_AI_API_KEY` jest pusty. |
| `BPP_AI_BACKEND` | `mistral` | `mistral`, `deepseek`, `anthropic` albo `openai` (dowolny serwer zgodny z API OpenAI, lokalny lub w chmurze). Nieznana wartość to błąd konfiguracji. |
| `BPP_AI_BASE_URL` | `""` | Adres API. Wymagany dla `openai` (np. `http://localhost:11434/v1` dla Ollamy); dla `mistral` pusty = serwer w UE. |
| `BPP_AI_API_KEY` | `""` | Klucz API wybranego dostawcy. Pusty dla serwerów bez uwierzytelniania, np. Ollamy. |
| `BPP_AI_MODEL` | `""` | Pusty = model domyślny: `mistral-5-flash`, `deepseek-flash` albo `claude-sonnet-5`. Dla `openai` wymagany (np. `qwen3:8b`). |
| `BPP_AI_PRICE_INPUT` / `BPP_AI_PRICE_OUTPUT` | `""` | Cena modelu w dolarach za milion tokenów wejścia i wyjścia. Potrzebna dla modeli spoza cennika `BPP_AI_PRICING`; `0` i `0` = model darmowy. |
| `BPP_AI_DAILY_BUDGET_PLN` / `BPP_AI_MONTHLY_BUDGET_PLN` | `10` / `50` | Twarde limity kosztu (PLN); po przekroczeniu `ai_search.budget.check_budget()` blokuje kolejne zapytania (widok zwraca 200 z komunikatem, nic nie loguje). |
| `BPP_AI_USER_DAILY_BUDGET_PLN` | `2` | Dzienny limit kosztu (PLN) jednej osoby w uczelni; uczelnia zmienia go w zakładce „AI”. |
| `BPP_AI_ZGLOSZENIA_EMAIL` | `support@iplweb.pl` | Dokąd idą zgłoszenia z czatu; puste wyłącza zgłoszenia. |
| `BPP_AI_MAX_RETRIES` | `1` | Ile razy `translator.translate` ponawia zapytanie do modelu po błędzie składni DjangoQL (z konkretnym komunikatem błędu, linia/kolumna). |
| `BPP_AI_LLM_TIMEOUT` | `30` | Limit czasu (s) odpowiedzi modelu. |
| `BPP_AI_SCHEMA_CACHE_TTL` | `86400` | TTL (s) cache'a compact-schematu (`ai_search.schema_export`) wysyłanego jako część system prompta. |
| `BPP_AI_FX_CACHE_TTL` | `86400` | TTL (s) cache'a kursu USD->PLN (NBP). |
| `BPP_AI_FX_FALLBACK` | `4.5` | Kurs awaryjny, gdy NBP i cache/Redis zawiodą (patrz też `ai_search.models.FxRate` — trwały fallback ostatniego znanego kursu). |
| `BPP_AI_MAX_FK_OPTIONS` | `100` | Powyżej tego progu `describe_schema_for_llm` nie wypisuje pojedynczych wartości `suggest_options` dla pola FK/wyboru (schemat rośnie liniowo z liczbą opcji). |

## Prace czy autorzy: wybiera model

Pytający nie wskazuje, czego szuka. Model językowy zwraca pole `model`
(`rekord` albo `autor`) razem z zapytaniem, a BPP otwiera „szukaj zapytaniem”
z tym wyborem; tam można go ręcznie zmienić. Do modelu trafia jeden opis bazy:
z prac i z autorów dochodzi się do tych samych tabel, więc dwa osobne opisy
różniły się tylko linią `start model` (pilnuje tego
`test_opisy_obu_modeli_roznia_sie_tylko_poczatkiem`). Gdy model pominie wybór,
BPP przyjmuje `rekord`; zapytanie z polami spoza wybranego modelu wraca do
poprawy. Wybór jest w dzienniku jako „wybrany model danych” (pusty, gdy
otwarto gotową stronę albo model odmówił).

## Funkcje: gotowe strony zamiast zapytania

DjangoQL nie sumuje i nie układa rankingów, więc na część pytań lepiej odpowiada
gotowa strona BPP. Model może wtedy zwrócić `funkcja` zamiast `query`. Na razie
jest jedna: **ranking autorów** („pokaż najlepszych autorów”, „kto ma najwięcej
cytowań w Klinice Kardiologii od 2021 do 2023”).

- Funkcje są w rejestrze `ai_search.funkcje.FUNKCJE`. Z niego powstają sekcja
  promptu, dozwolony format odpowiedzi i obsługa w widoku. Nowa funkcja to klasa
  parametrów, funkcja budująca adres i jeden wpis.
- Model podaje tylko nazwę funkcji i parametry (lata, nazwę jednostki,
  kolejność). Nieznana funkcja albo parametr to błąd. Lata sprawdza BPP,
  jednostkę też odszukuje samo: gdy pasuje kilka, użytkownik wybiera z listy, a
  gdy żadna, widzi komunikat.
- „Najlepsi” znaczy: największa suma punktów MNiSW. Bez podanych lat obowiązuje
  rok domyślny z formularza rankingu. Komunikat nad rankingiem mówi, według
  czego i za jakie lata go ułożono.
- Dostęp jest ten sam, co do strony (`Uczelnia.pokazuj_ranking_autorow`). Kto go
  nie ma, dostaje wyjaśnienie przy formularzu.
- Warunek, na który żadna funkcja nie ma parametru, kończy się odmową, a nie
  wynikiem bez tego warunku.
- `zestawienie` otwiera tabelę krzyżową na stronie „szukaj zapytaniem”. Podziały
  i liczone wartości biorą się z `bpp.pivot.rekord`, więc nowy wymiar tabeli jest
  od razu dostępny dla modelu. Podziały tylko dla redakcji („Utworzone
  przez”, „Ostatnio zmienione przez”) są w `bpp.pivot.rekord_redakcja`; w
  wyszukiwaniu precyzyjnym widzi je tylko zalogowana redakcja. Punktacji
  wewnętrznej model nie dostaje.
- Warunek zestawienia pisze model jako zapytanie DjangoQL zawsze o rekordy.
  Przechodzi tę samą kontrolę i poprawki, co zwykłe
  zapytanie (`Parametry.zapytanie()`).
- „Najlepsi autorzy” z dodatkowym warunkiem (np. „książek”) to zestawienie według
  autorów, bo ranking autorów takich warunków nie zna.

## Sprawdzanie nazw w słownikach

Nazw czasopism, jednostek, wydawców i konferencji jest za dużo, żeby zmieściły
się w opisie bazy, a w BPP bywają zapisane inaczej, niż pyta użytkownik
(„NEJM”, „OIT”). Zamiast odpowiedzi model może więc poprosić o sprawdzenie nazw:
pole `sprawdz`, np. `[{"slownik": "czasopismo", "nazwa": "Lancet"}]`.

- Szuka nasz serwer (`ai_search.slowniki`, podobieństwo trigramowe) i dosyła do
  10 podobnych nazw w kolejnym pytaniu. Model nie łączy się z BPP, nie ma tu
  API, MCP ani logowania.
- Model decyduje, czy i ile razy sprawdzać: najwyżej 8 rund po 3 nazwy
  (`MAKS_RUND`, `MAKS_NAZW`). Każda runda to płatne wywołanie, więc przed każdą
  sprawdzany jest limit kosztów. Poprawki składni mają osobny limit.
- To pole odpowiedzi, a nie „tools” dostawcy, dzięki czemu działa tak samo
  u każdego dostawcy i na serwerze lokalnym.
- Jednostki tylko widoczne, udostępnione w API i ze swojej uczelni. Osób i
  tytułów prac sprawdzić się nie da.
- Dziennik zapisuje, co znaleziono (`sprawdzono` w „odpowiedziach modelu”).

## Kto utworzył i kto ostatnio zmienił rekord

Pola `utworzyl` i `ostatnio_zmienil` modelu „rekord” nie są kolumnami:
`bpp.kto_zmienil` czyta je z historii admina (`django_admin_log`). Nazwisk
pracowników nie ma w opisie bazy wysyłanym do modelu.

## Postęp na żywo

Po kliknięciu „Szukaj” okienko pokazuje etapy pracy, ich czas, liczbę tokenów
i to, do czego zmierza odpowiedź.

- Każde wyświetlenie formularza ma losowy identyfikator i kanał gniazda
  `ai_search.<użytkownik>.<identyfikator>` (`extraChannels`). Słuchać go może tylko
  ten użytkownik (`ai_search.postep.authorize_ai_channel`).
- Pytanie wysyła `ai_search/js/postep.js` z nagłówkiem `X-BPP-AI-Strona`. Widok
  odpowiada wtedy JSON-em z adresem zamiast przekierowania. Bez JavaScriptu
  formularz działa po staremu, tylko bez postępu.
- Odpowiedź modelu jest odbierana strumieniowo. Licznik na żywo to przybliżenie
  (4 znaki na token, z rozumowaniem); dokładne liczby dostawca podaje na końcu
  i one trafiają do dziennika. Gdy serwer ich nie poda, koszt jest szacowany
  z długości tekstu, w górę.
- Kierunek („układa zapytanie o prace”, „nie umie odpowiedzieć”…) czyta
  `postep.kierunek` z niedokończonego JSON-a. To podgląd: o wyniku decyduje
  sprawdzenie całej odpowiedzi.
- „Anuluj” (albo Esc) zamyka okienko, ale serwer kończy pytanie i zapisuje jego
  koszt. `X-BPP-AI-Pytanie` odróżnia jego wiadomości od następnego pytania.
- Awaria gniazda lub Redisa nie przerywa pytania.

## Dane wysyłane do dostawcy modelu

Do modelu trafia (jako część system prompta, patrz `ai_search.prompts` +
`ai_search.schema_export`):

- **treść pytania użytkownika** (pole `pytanie`),
- **opis pól** prac, autorów i powiązanych tabel — nazwy, typy oraz wartości
  standardowych słowników (np. charaktery formalne, języki, dyscypliny),
  ograniczone przez `BPP_AI_MAX_FK_OPTIONS`. Nazwiska autorów i tytuły prac
  z bazy **nie** są wysyłane,
- **nazwy podobne do tych, o które prosi model**, gdy pytanie dotyczy
  czasopisma, jednostki, wydawcy albo konferencji (patrz „Sprawdzanie nazw
  w słownikach”).

Nazwiska trafiają do dostawcy tylko wtedy, gdy użytkownik wpisze je w pytaniu.

Schemat jest cache'owany (`django.core.cache`, klucz
`ai_search:schema`) i odświeżany:

- automatycznie po wygaśnięciu TTL (`BPP_AI_SCHEMA_CACHE_TTL`),
- raz na dobę przez Celery beat (`ai_search.tasks.regenerate_schemas`,
  wpis `ai-search-regenerate-schemas` w `CELERYBEAT_SCHEDULE`,
  `src/django_bpp/settings/base.py`, 3:45 w nocy) — żeby nowe wartości
  słownikowe (nowe źródła, dyscypliny itd.) pojawiły się w schemacie bez
  czekania na wygaśnięcie cache.

## Jak zmierzyć rozmiar / podejrzeć treść schematu

```bash
# Wypisz aktualny (cache'owany, budowany w razie braku) schemat na stdout:
uv run python src/manage.py ai_search_schema_dump

# Wymuś regenerację (pomija cache) i zmierz rozmiar w znakach:
uv run python src/manage.py ai_search_schema_dump --regenerate | wc -c
```

Polecenie drukuje też liczbę znaków na stderr (`# 1234 znaków`) —
przydatne przy dostrajaniu `BPP_AI_MAX_FK_OPTIONS`, żeby schemat (a więc i
koszt tokenów input) nie rósł niekontrolowanie wraz z bazą.

## Wiele uczelni

Uczelnia → zakładka „AI” (tylko superużytkownik) ma trzy tryby:

- **według konfiguracji serwera** (domyślny): zmienne `BPP_AI_*`;
- **własny klucz uczelni**: gotowy model z listy (Mistral 5 Flash, DeepSeek
  Flash, Mistral 5 Nano, Claude Haiku 5.5) albo „inny” z własnym rodzajem API,
  nazwą modelu, adresem i cenami, do tego klucz (szyfrowany w bazie,
  niewyświetlany). Działa także przy `BPP_AI_SEARCH_ENABLED=0`. Uczelnia nie
  dziedziczy wtedy po serwerze klucza, adresu ani cen — klucz jednego dostawcy
  nie może trafić do drugiego;
- **wyłączone**.

Osobno można wyłączyć samo szukanie własnymi słowami albo sam czat (pola
`wyszukiwanie` i `czat`). Wyłączonej funkcji nie ma w menu, a jej adres daje 404.

| Klucz | Limit serwera (`BPP_AI_*_BUDGET_PLN`) | Limit uczelni |
|---|---|---|
| serwera | wspólny dla wszystkich uczelni | może tylko zaostrzyć |
| własny | używany, gdy uczelnia nie poda swojego | zastępuje limit serwera |

Kod czyta ustawienia przez `ai_search.ustawienia.biezace()`; uczelnię ustala
widok (`ustawienia.dla_uczelni`).

## Dziennik

Admin → „zapytania AI”: uczelnia, użytkownik, pytanie, wynikowe zapytanie albo
wybrana funkcja z parametrami, dostawca i model, czyj klucz, tokeny, koszt w USD i PLN. Pole „odpowiedzi
modelu” ma dosłowne odpowiedzi ze wszystkich prób, także odrzucone przez BPP
(z powodem). Awaria usługi też zostawia wpis, z kosztem prób, które zdążyły się
udać; tokenów próby zakończonej błędem dostawca nie podaje. Pytanie zatrzymane
limitem, zanim wywołano model, nie zostawia wpisu. Bez uprawnień
superużytkownika widać tylko pytania swojej uczelni.

## Pytania bez odpowiedzi w GlitchTipie

Pytanie, które skończyło się niczym, trafia do monitoringu
(`ai_search.zglaszanie`) jako „Pytanie do AI bez odpowiedzi (…)”, poziom
`warning`. Można wtedy ocenić, czy źle zapytano, czy brakuje pola, funkcji albo
wskazówki w prompcie. Tag `ai_search` mówi, co się stało:

- `odmowa`: model uznał, że pytania nie da się wyrazić;
- `błędne zapytanie`: BPP odrzuciło zapytanie także po poprawkach;
- `nieotwarta strona`: model wybrał ranking lub tabelę, ale np. nie ma takiej
  jednostki albo pytający nie ma dostępu.

W zgłoszeniu są pytanie, powód, odpowiedzi modelu i link do dziennika. To samo
pytanie to jedno zgłoszenie. Awarie dostawcy zgłaszane są osobno jako wyjątki,
a wyczerpany limit kosztów wcale. Zapytanie poprawne, które nic nie znalazło,
nie jest błędem i nie jest zgłaszane. Pytający widzi przy formularzu, że
pytanie bez odpowiedzi trafia do twórców BPP (gdy monitoring jest włączony).

## Koszty

Każde pytanie wysyła ok. 22 tys. tokenów opisu bazy (przybliżenie, zmierzone
tokenizerem OpenAI na bazie testowej — Mistral liczy tokeny trochę inaczej).
Na `mistral-5-flash` w UE to ok. 0,001 USD (**poniżej grosza za pytanie**), gdy
opis bazy jest w pamięci podręcznej dostawcy; pierwsze pytanie po przerwie
kosztuje ok. 0,006 USD. Poprawka po błędzie składni to kolejne wywołanie.
Przy limitach w ustawieniach uczelni widać, na ile pytań wystarczą
(`pricing.ile_pytan`, zużycie zmierzone na bazie klienta 24.12.2026).

`ai_search.pricing` ustala cenę modelu w tej kolejności:

1. `BPP_AI_PRICE_INPUT` i `BPP_AI_PRICE_OUTPUT`, jeśli są ustawione;
2. backend `openai` na serwerze własnym (`localhost`, adres prywatny, nazwa
   bez kropki, końcówki `.local`, `.internal`, `.lan`) — darmowy;
3. cennik `BPP_AI_PRICING` w `settings/base.py`.

Gdy ceny nie da się ustalić, funkcja **nie działa** i pokazuje ekran
konfiguracji — nieznana cena nigdy nie oznacza „za darmo”. Jeśli na własnym
serwerze stoi pośrednik do płatnej chmury, podaj ceny ręcznie.

Dla każdego płatnego modelu koszt trafia do dziennika zapytań (w dolarach
i w złotych po kursie NBP), a limity `BPP_AI_DAILY_BUDGET_PLN`
i `BPP_AI_MONTHLY_BUDGET_PLN` są sprawdzane przed każdym wywołaniem,
razem z kosztem dotychczasowych wywołań tego samego pytania. Pytania jednej osoby
do płatnego modelu idą po kolei (`budget.jedno_pytanie_naraz`), bo koszt trafia do
dziennika dopiero po odpowiedzi. Pytania różnych osób mogą się nałożyć i nieznacznie
przekroczyć limit wspólny.

Tokeny odczytane z pamięci podręcznej dostawcy są zapisywane i wyceniane
osobno. Gdy cena ma warianty, w cenniku jest wyższy (`deepseek-flash`: stawka
szczytowa, `mistral-small-2603`: odczyt z cache po pełnej cenie), więc koszt
w dzienniku może być wyższy niż na fakturze, ale nie niższy.

## Pomiar jakości

`src/ai_search/tests/test_accuracy.py` zadaje modelowi 16 typowych pytań,
wykonuje otrzymane zapytania na zmyślonych publikacjach i sprawdza, czy
znalazły to, co powinny. Wywołania są płatne, więc pomiar trzeba włączyć:

```bash
BPP_AI_ACCURACY=1 BPP_AI_API_KEY=<klucz API> \
    uv run pytest src/ai_search/tests/test_accuracy.py -s
```

Szacowany koszt na Mistralu: 0,06–0,12 USD (25–50 groszy). Innego dostawcę
wybierają te same zmienne, co w aplikacji (`BPP_AI_BACKEND`, `BPP_AI_MODEL`,
`BPP_AI_BASE_URL`).

### Porównanie modeli

`src/ai_search/tests/test_porownanie_modeli.py` zadaje 122 pytania
(także z literówkami, potoczne i takie, na które model ma odmówić) wszystkim
modelom, do których podano klucz, i zapisuje raport:

```bash
BPP_AI_POROWNANIE=/katalog/na/raport BPP_AI_POWTORZENIA=3 \
    MISTRAL_API_KEY=... ANTHROPIC_API_KEY=... DEEPSEEK_API_KEY=... \
    uv run pytest src/ai_search/tests/test_porownanie_modeli.py -s
```

Wybrane modele: `BPP_AI_MODELE="deepseek-flash mistral-5-flash"`, wybrane grupy
pytań: `BPP_AI_GRUPY="funkcje,nie funkcje"`. Pierwszych 48 pytań się nie zmienia,
żeby wyniki dało się porównać w czasie. Kolejne 15 sprawdza funkcje: czy ranking
otwiera się z właściwymi parametrami i czy nie otwiera się bez potrzeby,
dalsze: temat w słowach kluczowych i po angielsku, daty liczone od dzisiaj oraz
zestawienia „ile”. Mistral przyjmuje ok. 13 pytań na minutę, więc 3 × 122 pytania
trwa ok. 28 minut.

Grupa `pytania po angielsku` (22 pytania) sprawdza angielskie tłumaczenia
przykładów z formularza; `mistral-5-flash` odpowiedział dobrze na wszystkie
(25.12.2026, 1 powtórzenie, prompt bez zmian). Wyjaśnienie odmowy model pisze
po polsku także przy pytaniu po angielsku.

Wynik z 24–25.12.2026 (3 powtórzenia, koszt wg cennika dostawcy):

| Model | 48 stałych pytań, przed funkcjami | po | 15 pytań o funkcje | USD za 1000 pytań |
|---|---|---|---|---|
| mistral-5-flash (serwer w UE) | 137/144 | 138/144 | 45/45 | 0,95 |
| deepseek-flash | 138/144 | 138/144 | 45/45 | 0,35 |
| mistral-5-nano (serwer w UE) | 133/144 | 136/144 | 45/45 | 0,50 |
| claude-haiku-5-5 | 133/144 | 132/144 | 44/45 | 0,63 |
| mistral-small-2603 (serwer w UE) | 126/144 | — | — | 4,79 |

Po dodaniu słów kluczowych i dzisiejszej daty (25.12.2026, 3 powtórzenia):

| Model | 8 nowych pytań, przed | po | 48 stałych pytań | 15 pytań o funkcje |
|---|---|---|---|---|
| mistral-5-flash | 6/24 | 24/24 | 137/144 | 45/45 |
| deepseek-flash | 12/24 | 23/24 | 138/144 | 45/45 |
| mistral-5-nano | 3/24 | 21/24 | 133/144 | 45/45 |
| claude-haiku-5-5 | 10/24 | 20/24 | 129/144 | 44/45 |

Po dodaniu zestawień i angielskiego odpowiednika tematu (25.12.2026):

| Model | 48 stałych pytań | 12 pytań o zestawienia | 4 pytania „po angielsku” |
|---|---|---|---|
| mistral-5-flash | 136/144 | 36/36 | 12/12 |
| deepseek-flash | 138/144 | 36/36 | 12/12 |
| mistral-5-nano | 134/144 | 36/36 | 12/12 |
| claude-haiku-5-5 | 132/144 | 33/36 | 12/12 |

Mistrala zmierzono tuż przed podniesieniem limitu odpowiedzi do 4000 tokenów
i dodaniem przykładu „osoby, które nic nie opublikowały”; potem powtórzono
pytania o autorów bez prac i o funkcje (54/54 w obu modelach).

Po dodaniu pól `utworzyl` i `ostatnio_zmienil` (25.12.2026): 3 pytania o osobę,
która dodała lub zmieniła rekord, po 2 powtórzenia: 6/6 na `mistral-5-flash`
i `deepseek-flash`. 48 stałych pytań na `mistral-5-flash`, 1 powtórzenie: 45/48.
Zestawienia na `deepseek-flash`, 8 powtórzeń: 77/80, a przed zmianą 62/64.

Różnice 1–3 odpowiedzi mieszczą się w losowości modeli.

Wskazówki w `ai_search.prompts` powstały z pomyłek na tych samych pytaniach,
więc na innych wynik może być trochę niższy.

## Weryfikacja zapytania od modelu

Odpowiedź modelu nigdy nie trafia do użytkownika bez sprawdzenia
(`ai_search.translator.validate_query`): parser DjangoQL, schemat edytora
zapytań (nieznane pola i typy), a na końcu próbne wykonanie z limitem 8 s.
Błąd wraca do modelu do poprawy; po wyczerpaniu prób użytkownik widzi
komunikat, a nie zapytanie. Pytanie może mieć 3–500 znaków. DjangoQL tylko
wyszukuje, więc nawet złośliwe pytanie nie zmieni danych.

## Inni dostawcy

- **`deepseek`** — najtańszy płatny model, w pomiarze równie trafny jak
  domyślny. Wystarczy `BPP_AI_BACKEND=deepseek` i klucz. Pytania
  (czasem z nazwiskami) trafiają na serwery w Chinach, dlatego nie jest
  domyślny; o jego użyciu decyduje uczelnia.
- **`anthropic`** — Claude przez natywny SDK, płatny. Wystarczy
  `BPP_AI_BACKEND=anthropic` i klucz.
- **`openai`** — dowolny serwer zgodny z OpenAI Chat Completions API
  i obsługujący odpowiedzi w formacie `json_schema`: lokalny
  ([Ollama](https://ollama.com/),
  [llama.cpp](https://github.com/ggml-org/llama.cpp),
  [vLLM](https://github.com/vllm-project/vllm),
  [LM Studio](https://lmstudio.ai/), [LocalAI](https://localai.io/)) albo
  w chmurze (wtedy podaj ceny).

## Modele lokalne

### Przykład: Ollama

```bash
ollama pull qwen3:8b
ollama serve
```

```bash
# .env / środowisko:
BPP_AI_SEARCH_ENABLED=1
BPP_AI_BACKEND=openai
BPP_AI_BASE_URL=http://localhost:11434/v1
BPP_AI_MODEL=qwen3:8b
# BPP_AI_API_KEY pozostaw puste — Ollama nie wymaga auth.
```

Dla llama.cpp/llama-server, vLLM, LM Studio czy LocalAI zmienia się
wyłącznie `BPP_AI_BASE_URL` (i ewentualnie `BPP_AI_API_KEY`) — sam backend
(`openai`) zostaje ten sam.

### Szacunek kontekstu (WAŻNE przy doborze modelu)

Rozmiar system prompta wysyłanego do modelu to głównie compact-schema
(`ai_search.schema_export`, patrz `ai_search_schema_dump` wyżej) + reguły
i few-shot z `ai_search.prompts` + samo pytanie i miejsce na wyjście:

- **Ze słownikowymi wartościami**
  (`BPP_AI_MAX_FK_OPTIONS=100`, domyślne): **~31k tokenów**.
- **Bez wartości słownikowych** (`BPP_AI_MAX_FK_OPTIONS=0`):
  **~22k tokenów** — chudszy schemat, ale gorsza trafność dla pytań
  odwołujących się do konkretnych wartości (np. nazw źródeł/dyscyplin),
  bo model ich po prostu nie widzi.
- Do tego reguły + few-shot (~1-2k tokenów) oraz pytanie + miejsce na
  wyjście (~0,5k).

**Zalecane okno kontekstu modelu lokalnego: ≥ 32k tokenów** — komfortowo
dla wariantu z wartościami słownikowymi (domyślny). Dla modeli z
kontekstem 8k/16k: ustaw `BPP_AI_MAX_FK_OPTIONS=0` (chudszy ~22k schemat)
i licz się z ciaśniejszym zapasem na resztę promptu; ewentualnie ogranicz
się do modeli o szerszym oknie.

### Zalecane modele OSS

Klasa: mały-średni model instruct, dobry w ustrukturyzowanym JSON,
kontekst ≥32k, rozumiejący polski (samo pytanie jest po polsku — DSL
wyjściowy jest już w tokenach angielskich/DjangoQL):

- **Qwen3** — rekomendacja główna (najlepszy stosunek JSON+PL wśród
  modeli tej klasy). **4B/8B** dla lekkich instalacji, **14B/32B** dla
  lepszej trafności na pytaniach dwuznacznych po polsku.
  **Uwaga:** Qwen3 domyślnie ma włączony tryb „thinking" — potrafi
  wygenerować blok rozumowania PRZED właściwym JSON-em, co przy stałym
  `max_tokens=500` (patrz `backends.py`) grozi ucięciem odpowiedzi zanim
  dojdzie do samego JSON-a. Wyłącz myślenie (np. prompt kończący się
  `/no_think` albo odpowiednia flaga serwera inferencji). Walidator
  DjangoQL + bounded-retry i tak wyłapią taki przypadek (zwrócony
  niepoprawny JSON), ale lepiej uniknąć strat tokenów/czasu i wyłączyć
  myślenie u źródła.
- **Llama 3.1 8B** (128k ctx), **Gemma 2 9B**, **Mistral** — alternatywy,
  jeśli Qwen3 nie jest dostępny lub preferowany.
- Dla twardej gwarancji poprawnej składni JSON: **llama.cpp z GBNF**
  (grammar-constrained decoding) — wymusza strukturę na poziomie
  dekodowania, niezależnie od jakości modelu.

**Uwaga kluczowa:** niezależnie od wybranego modelu lokalnego, gwarancją
poprawności końcowego zapytania jest walidator DjangoQL
(`translator.validate_query`, realny parser + `BppQLSchema`) w połączeniu
z bounded-retry (do `BPP_AI_MAX_RETRIES`, max. 2) — to jest mechanizm
**niezależny od backendu**. Słabszy model lokalny, który zwróci błędną
składnię, dostaje z powrotem dokładny komunikat błędu (linia/kolumna) i
ma szansę się poprawić, zupełnie tak samo jak przy backendzie
`anthropic`.
