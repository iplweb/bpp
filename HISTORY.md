# Historia zmian

<!-- towncrier release notes start -->

## bpp 202612.1441 (2026-12-31)

### Naprawione

- Importer publikacji: identyfikator, którego źródło nie zna, nie jest już
  pokazywany jak awaria. Wcześniej taki import miał na liście „Sesje
  importu” czerwoną etykietę „Błąd importu” i nagłówek „Import publikacji
  nie powiódł się”, choć importer zadziałał poprawnie, a zły był numer. Teraz
  ma szarą etykietę „Nie znaleziono w źródle” i nagłówek „Źródło nie zna tego
  identyfikatora” (CrossRef, DataCite, PubMed, PBN, EPO); na liście „Import
  wielu DOI” zamiast „Błąd pobierania” jest „Nie znaleziono w źródle”.
  Przyciski „Spróbuj ponownie” i „Popraw i pobierz ponownie” zostają. Błędy
  połączenia i inne awarie wyglądają jak dotąd; filtr „Tylko błędy importu”
  nadal pokazuje także importy nieznalezione w źródle.

  Gdy CrossRef nie zna numeru DOI, importer sprawdza go w rejestrze doi.org
  i nie każe szukać literówki tam, gdzie jej nie ma: dla numeru, którego
  wydawca nie zarejestrował (choć podaje go na stronie artykułu), pisze, że
  DOI nie jest zarejestrowany, i radzi import ze strony WWW albo z BibTeX-a;
  dla numeru nadanego przez DataCite wskazuje źródło DataCite, a dla innej
  agencji podaje jej nazwę. Gdy rejestr nie odpowiada, zostaje dotychczasowy
  komunikat. ([#importer-nieznany-identyfikator](https://github.com/iplweb/bpp/issues/importer-nieznany-identyfikator))
- Na stronie eksportu publikacji autora (BibTeX, RIS, XLSX) przycisk „Generuj plik” był u osób niezalogowanych widoczny od razu, choć miał się pojawiać dopiero po zakończeniu weryfikacji ALTCHA — kliknięty za wcześnie nic nie robił. Teraz pojawia się po zakończeniu weryfikacji. ([#przycisk-eksportu-przed-weryfikacja](https://github.com/iplweb/bpp/issues/przycisk-eksportu-przed-weryfikacja))

### Usprawnienie

- Wyszukiwanie „własnymi słowami” i czat z bazą odpowiadają gotowymi liczbami na pytanie o kilka liczb naraz, np. do sprawozdania jednostki: liczba prac, suma punktów, liczba prac z Impact Factor, suma Impact Factor, suma cytowań, liczba artykułów, monografii i rozdziałów oraz liczba prac za wskazane wartości punktów (np. 100, 140 i 200). Każda praca jest liczona raz, a pod liczbami są linki do listy tych prac i do tabeli krzyżowej. ([#ai-podsumowanie](https://github.com/iplweb/bpp/issues/ai-podsumowanie))
- Wyszukiwanie „własnymi słowami” i czat z bazą (AI) odpowiadają teraz także na pytania o obsługę BPP, zamiast odmawiać. Na pytanie „co to jest slot”, „gdzie jest ranking autorów” albo „jak wyeksportować wyniki do Excela” AI odpowiada krótką wskazówką, a BPP dopisuje do niej drogę w menu i link do właściwej strony (z informacją, gdy strona jest wyłączona albo wymaga uprawnień). Na pytanie o kolejne kroki, np. „jak scalić zdublowanych autorów”, odpowiedź powstaje z dokumentacji BPP i ma link „Więcej w dokumentacji”. Prośba o kilka liczb naraz (np. do sprawozdania jednostki: suma punktów, suma Impact Factor, liczba prac za 100, 140 i 200 punktów) dostaje gotowe linki do tabeli z sumami i do tabeli krzyżowej. „Publikacje bez streszczeń” są rozumiane jako prace niebędące streszczeniami zjazdowymi. Wiadomość w czacie może mieć do 1500 znaków (było 500). ([#ai-pomoc-zamiast-odmowy](https://github.com/iplweb/bpp/issues/ai-pomoc-zamiast-odmowy))
- Raporty z menu „raporty” dostępne dla wszystkich (np. „Raport autorów”) są teraz domyślnie chronione weryfikacją (captcha): osoba niezalogowana przed każdym wyświetleniem raportu i przed każdym pobraniem eksportu (Word, XLSX) przechodzi krótką weryfikację chroniącą przed automatami; serwer nie zapamiętuje jej wyniku, a jedno rozwiązanie działa tylko raz. Zalogowani nie przechodzą weryfikacji. **Zmiana przy aktualizacji:** wszystkie raporty z poziomem dostępu „Wszyscy” przechodzą na nowy poziom „Wszyscy — niezalogowani po weryfikacji (captcha)”. Dostęp bez weryfikacji przywraca się w module redagowania → Raporty → Raporty w menu strony → „Poziom dostępu” → „Wszyscy — niezalogowani bez weryfikacji”. Weryfikacja (ALTCHA) działa na serwerze BPP i w przeglądarce, bez usług firm trzecich; wymaga strony po https i klucza ``ALTCHA_HMAC_KEY`` na serwerze (bez klucza się nie wyświetla). ([#raport-captcha-niezalogowani](https://github.com/iplweb/bpp/issues/raport-captcha-niezalogowani))
- Formularz zgłoszenia publikacji: weryfikacja (captcha) przechodzona przez osobę niezalogowaną jest teraz ważna 30 minut (ustawienie ``ZGLOS_CAPTCHA_WAZNOSC_MIN``, od 1 do 60 minut) — wcześniej do końca wypełniania formularza, bez ograniczenia czasu. Gdy czas upłynie przed wysłaniem zgłoszenia, formularz wraca do pierwszego kroku i prosi o ponowną weryfikację; wpisane dane zostają zachowane. ([#zglos-captcha-waznosc](https://github.com/iplweb/bpp/issues/zglos-captcha-waznosc))


## bpp 202612.1440 (2026-12-30)

### Naprawione

- Limitu kosztów AI nie da się już przekroczyć, wysyłając wiele pytań naraz.
  Pytania jednej osoby do płatnego modelu idą po kolei, a gdy odpowiedź wymaga
  kilku wywołań modelu, BPP przed każdym kolejnym dolicza koszt poprzednich. ([#ai-limit-kosztow](https://github.com/iplweb/bpp/issues/ai-limit-kosztow))
- Importer publikacji znów sprawdza repozytorium DSpace uczelni w kroku
  „Sprawdź w innych źródłach”. Przez błąd w obliczaniu limitu czasu zapytanie
  o DOI nie było w ogóle wysyłane, a ramka „Źródła danych” pokazywała przy
  repozytorium „Nieoczekiwany błąd podczas sprawdzania tego źródła.” — praca
  powstawała bez odnośnika „Repozytorium DSpace”. Sam import na tym nie
  cierpiał; odpowiednik w repozytorium można było wskazać ręcznie w formularzu
  pracy. ([#importer-dspace-limit-czasu](https://github.com/iplweb/bpp/issues/importer-dspace-limit-czasu))
- Importer publikacji nie gubi już autora, któremu nie wskazano jednostki.
  Wcześniej autor dopasowany do osoby w BPP, ale z czerwonym znacznikiem
  „wybierz jednostkę” w kolumnie „Jednostka” kroku „Autorzy” (np. osoba bez
  żadnej jednostki w BPP), nie blokował przejścia dalej, a utworzona praca
  powstawała bez niego i bez żadnego ostrzeżenia. Teraz przycisk „Dalej”
  w kroku „Autorzy” i przycisk „Utwórz pracę” zatrzymują import z komunikatem,
  który wymienia takich autorów z numerem pozycji na liście; zakładka „Autorzy”
  dostaje czerwony znacznik „Autorzy bez jednostki”. Wystarczy wskazać
  jednostkę przyciskiem „Edytuj” (autorowi spoza uczelni — obcą jednostkę) albo
  usunąć pozycję z listy. Prace utworzone wcześniej nie są zmieniane —
  brakującego autora trzeba w nich dopisać ręcznie albo przyciskiem „Wzbogać z CrossRef”. ([#fd749](https://github.com/iplweb/bpp/issues/fd749))

### Usprawnienie

- Czat z bazą i wyszukiwanie AI zasłaniają dane osobowe, zanim pytanie trafi do
  dostawcy modelu: numery PESEL, numery kont i kart, adresy e-mail i adresy IP.
  W rozmowie widać wtedy np. ``[pesel]``, a oryginał nie jest zapisywany w BPP. ([#ai-dane-osobowe](https://github.com/iplweb/bpp/issues/ai-dane-osobowe))
- Uczelnia może osobno wyłączyć szukanie własnymi słowami (AI) i czat z bazą:
  Uczelnia → zakładka „AI” → „Wyszukiwanie AI”. Wyłączona funkcja znika z menu
  „szukaj”. Ustawienie „wyłączone” ukrywa teraz w menu obie. ([#ai-przelaczniki-uczelni](https://github.com/iplweb/bpp/issues/ai-przelaczniki-uczelni))


## bpp 202612.1439 (2026-12-26)

### Usprawnienie

- Nowa strona „Szukaj → czatem z bazą (BETA)”: rozmowa z bazą po polsku, dostępna dla osób wprowadzających dane, gdy uczelnia ma włączone wyszukiwanie AI. Gdy do nazwiska pasuje kilka osób, czat pokazuje je z jednostką i liczbą prac i pyta, o którą chodzi; przy niejasnym pytaniu prosi o doprecyzowanie. Odpowiedź to liczba wyników, pierwsze pozycje i linki do całej listy, a kolejną wiadomością można wyniki zawęzić. Pod każdą odpowiedzią widać liczbę tokenów (superużytkownik także koszt w złotych), a obok lista własnych rozmów, do których można wrócić. Przy pierwszym wejściu czat pokazuje, co wysyła do AI i co zapisuje, i prosi o akceptację. Złą odpowiedź można oznaczyć łapką w dół, a problem zgłosić mailem do pomocy BPP wprost z czatu (treść może przygotować AI, wysyła ją użytkownik). Na wulgaryzmy i pytania niezwiązane z BPP czat odmawia odpowiedzi i powiadamia administratorów. „Szukaj własnymi słowami” działa bez zmian. Nowy dzienny limit kosztu AI na osobę (domyślnie 2 zł, do zmiany w ustawieniach uczelni, zakładka „AI”) pilnuje, żeby jedna osoba nie wyczerpała wspólnego limitu. ([#ai-czat](https://github.com/iplweb/bpp/issues/ai-czat))


## bpp 202612.1438 (2026-12-26)

### Usprawnienie

- Szukaj własnymi słowami (AI): po kliknięciu „Szukaj” okienko pokazuje na żywo,
  co się dzieje — wysyłanie pytania, czekanie na AI, odbieranie odpowiedzi
  z licznikiem tokenów, sprawdzanie i otwieranie wyników — razem z czasem każdego
  etapu. Widać też układane przez AI zapytanie albo powód, dla którego AI nie umie
  odpowiedzieć. Pytanie można anulować. ([#ai-postep-na-zywo](https://github.com/iplweb/bpp/issues/ai-postep-na-zywo))
- „Szukaj własnymi słowami”: AI może przed odpowiedzią sprawdzić, jak w BPP zapisano nazwę czasopisma, jednostki, wydawcy lub konferencji. Dzięki temu rozumie skróty i niedokładne nazwy, np. „prace w NEJM” albo „prace pracowników OIT”. ([#ai-slowniki](https://github.com/iplweb/bpp/issues/ai-slowniki))
- „Szukaj zapytaniem”: gdy zapytanie ułożyła AI, nad wynikami jest ramka z przyciskiem „Skopiuj zapytanie”. Zachowane zapytanie można potem wkleić od razu, bez ponownego pytania AI. ([#ai-zachowaj-zapytanie](https://github.com/iplweb/bpp/issues/ai-zachowaj-zapytanie))


## bpp 202612.1437 (2026-12-25)

### Naprawione

- Strona główna pokazuje aktualności zawsze w wybranym języku. Dotąd po zmianie języka mogły się na niej pojawić aktualności zapamiętane dla innej wersji językowej. ([#aktualnosci-jezyk-strona-glowna](https://github.com/iplweb/bpp/issues/aktualnosci-jezyk-strona-glowna))
- Pole „Kod weryfikacyjny Google Search Console” w ustawieniach uczelni działa: po wpisaniu nazwy pliku od Google (albo samego kodu) BPP sam podaje plik weryfikacyjny w domenie uczelni. Dotąd pole nie miało żadnego skutku. Gdy kod jest ustawiony na serwerze, pole może zostać puste. ([#google-search-console-kod](https://github.com/iplweb/bpp/issues/google-search-console-kod))
- Szukanie prac bez wpisu w historii (``ostatnio_zmienil = None``) na dużych bazach
  trwa sekundy; wcześniej mogło trwać wiele minut i obciążać serwer. ([#kto-utworzyl-rekord-szybkosc](https://github.com/iplweb/bpp/issues/kto-utworzyl-rekord-szybkosc))
- Metadane strony publikacji (Google Scholar, Dublin Core, JSON-LD) nie podają już jako numeru ISBN lub ISSN wpisów w rodzaju „brak”; z pól z kilkoma numerami lub dopiskami wybierane są same numery. ([#seo-isbn-brak](https://github.com/iplweb/bpp/issues/seo-isbn-brak))
- Nazwa i skrót ukrytego wydziału nie pokazują się już niezalogowanym na stronie jego jednostki (tytuł, nagłówek, okruszki), na liście jednostek i na stronie głównej. Redakcja nadal widzi je na stronie jednostki. ([#ukryty-wydzial-publicznie](https://github.com/iplweb/bpp/issues/ukryty-wydzial-publicznie))
- Maile wysyłane przez BPP znów dochodzą: potwierdzenia i powiadomienia o zgłoszeniach
  publikacji oraz powiadomienia dla administratorów. W wersji 202612.1436 wysyłka
  kończyła się błędem. ([#maile-kolejka-django-61](https://github.com/iplweb/bpp/issues/maile-kolejka-django-61))

### Usprawnienie

- Szukaj własnymi słowami (AI): pytania, na które nie udało się odpowiedzieć,
  trafiają do twórców BPP, żeby mogli rozbudować wyszukiwanie. Informuje o tym
  notatka nad formularzem. ([#ai-search-pytania-bez-odpowiedzi](https://github.com/iplweb/bpp/issues/ai-search-pytania-bez-odpowiedzi))
- Szukaj własnymi słowami (AI): nie trzeba już zaznaczać „Rekord” albo „Autor”.
  Sztuczna inteligencja sama rozpoznaje z pytania, czy pokazać prace, czy
  autorów, tak jak wcześniej sama wybierała ranking autorów i tabelę krzyżową. ([#ai-search-wybor-modelu](https://github.com/iplweb/bpp/issues/ai-search-wybor-modelu))
- Zmienna ``EMAIL_REPLY_TO`` w konfiguracji serwera ustawia adres, na który trafiają
  odpowiedzi na maile z BPP, np. adres biblioteki. Bez niej odpowiedzi idą do nadawcy. ([#email-reply-to](https://github.com/iplweb/bpp/issues/email-reply-to))
- Redakcja może szukać prac po osobie, która utworzyła rekord albo ostatnio go
  zmieniła. W wyszukiwaniu precyzyjnym są pola „Utworzone przez” i „Ostatnio
  zmienione przez”, a w „szukaj zapytaniem” pola ``utworzyl`` i ``ostatnio_zmienil``
  (np. ``utworzyl = "Kowalska" and utworzono >= "2026-12-01"``). Tak samo można
  podzielić tabelę krzyżową. Wyszukiwanie „własnymi słowami” rozumie pytania „prace
  wprowadzone do bazy przez Kowalską” i „prace dodane do bazy w tym miesiącu według
  osoby, która utworzyła rekord”. Dane pochodzą z historii rekordów; bez uprawnień
  redakcji tych pól nie widać. ([#kto-utworzyl-rekord](https://github.com/iplweb/bpp/issues/kto-utworzyl-rekord))
- Wszystkie publiczne strony serwisu mają teraz własny tytuł i opis dla wyszukiwarek, link kanoniczny, dane do podglądu przy udostępnianiu (Open Graph) oraz dane strukturalne JSON-LD (schema.org). Dotyczy to strony głównej, aktualności, autorów, jednostek, źródeł, wydawców, lat, osiągnięć artystycznych i list alfabetycznych; dotąd pełny zestaw miały tylko strony publikacji. Autorzy publikacji są w tych danych powiązani ze swoimi stronami w BPP. ([#seo-metadane-stron](https://github.com/iplweb/bpp/issues/seo-metadane-stron))
- Mapa strony dla wyszukiwarek (``/sitemap.xml``) jest osobna dla każdej uczelni: gdy jeden serwer obsługuje kilka uczelni, mapa w domenie uczelni podaje tylko jej autorów, jednostki i publikacje, z adresami w tej domenie. Dotąd wszystkie domeny dostawały jedną, wspólną mapę z adresami jednej z nich. ([#sitemap-per-uczelnia](https://github.com/iplweb/bpp/issues/sitemap-per-uczelnia))


## bpp 202612.1436 (2026-12-25)

### Naprawione

- W angielskiej wersji serwisu przetłumaczono pozycję menu „szukaj → zapytaniem”
  oraz przykładowe pytania na stronie „Szukaj własnymi słowami (AI)”. Pytania do
  AI można zadawać także po angielsku. ([#ai-search-tlumaczenia](https://github.com/iplweb/bpp/issues/ai-search-tlumaczenia))
- Przerwanie ładowania strony przez przeglądarkę nie zawiesza już serwera (błąd
  biblioteki ``asgiref``, ujawniony po przejściu na Django 6.1). ([#asgi-rozlaczenie](https://github.com/iplweb/bpp/issues/asgi-rozlaczenie))
- Niezalogowany użytkownik, który otworzy „szukaj zapytaniem” albo „szukaj
  własnymi słowami” (np. z zakładki lub po wygaśnięciu sesji), trafia od razu
  na formularz logowania, a po zalogowaniu wraca na tę stronę. Wcześniej widział
  „Brak uprawnień”. Na pozostałych stronach komunikat „Brak uprawnień” ma teraz
  dla niezalogowanych przycisk „Zaloguj się”. ([#brak-uprawnien-logowanie](https://github.com/iplweb/bpp/issues/brak-uprawnien-logowanie))
- Wyszukiwanie zapytaniem (DjangoQL) po słowach kluczowych rekordu, np.
  ``slowa_kluczowe.name ~ "onkologia"``, działa — poprzednio kończyło się
  błędem serwera, zarówno na stronie „Szukaj zapytaniem”, jak i przez API. ([#djangoql-slowa-kluczowe](https://github.com/iplweb/bpp/issues/djangoql-slowa-kluczowe))
- Edycja autora: zmiana serwisu w kilku identyfikatorach naraz (np. zamiana
  dwóch miejscami albo zmiana jednego na serwis usuwanego w tym samym zapisie)
  zapisuje się poprawnie, zamiast kończyć się błędem 500. ([#identyfikatory-autora-zamiana](https://github.com/iplweb/bpp/issues/identyfikatory-autora-zamiana))
- W angielskiej wersji serwisu przetłumaczono pozostałe polskie teksty w menu
  (m.in. POL-on i osiągnięcia artystyczne) oraz stronę „Szukaj zapytaniem”:
  pomoc, przykłady, postacie wyniku, historię zapytań i nagłówki wyników. ([#menu-i-zapytania-po-angielsku](https://github.com/iplweb/bpp/issues/menu-i-zapytania-po-angielsku))
- OAI-PMH (``/oai/``): zapytanie z datą końcową (``until``) nie kończy się już
  błędem serwera, a daty są liczone w czasie UTC, zgodnie z protokołem. Uszkodzony
  ``resumptionToken`` lub identyfikator dostaje odpowiedź przewidzianą protokołem
  zamiast błędu serwera, a znak sterujący w opisie jednej pracy nie wywraca całej
  strony wyników. Publikacje zmienione w tej samej chwili mają stałą kolejność na
  kolejnych stronach. Działają też zapytania metodą POST.

  Tytuły i opisy źródła są zwykłym tekstem, bez znaczników i encji HTML
  (``<i>``, ``&amp;``), a odpowiedź ``Identify`` podaje wymagany protokołem adres
  administratora. Eksport CERIF (``/cerif-oai/``) nie pomija już pracy, która ma
  w tytule znak sterujący, i nie odpowiada błędem serwera na takie znaki
  w zapytaniu. ([#oai-daty-i-bledy](https://github.com/iplweb/bpp/issues/oai-daty-i-bledy))
- OAI-PMH (``/oai/``): publikacja z polskimi słowami kluczowymi nie kończy już
  odpowiedzi błędem serwera. Każde słowo jest osobnym elementem ``dc:subject``,
  zwracane są też angielskie słowa kluczowe. ([#oai-slowa-kluczowe](https://github.com/iplweb/bpp/issues/oai-slowa-kluczowe))
- W panelu redagowania pola wyboru z podpowiedziami w tabelkach (np. powiązania
  autora z jednostką) nie są już sztywno szerokie na 600 pikseli, więc formularz
  autora mniej się przewija w bok. ([#szerokosc-tabelek-w-panelu](https://github.com/iplweb/bpp/issues/szerokosc-tabelek-w-panelu))
- Poprawiono kontrast linków w pasku „Porady BPP” na stronie głównej uczelni
  w motywie zielonym (WCAG 1.4.3). ([#wcag-kontrast-porady-uczelni](https://github.com/iplweb/bpp/issues/wcag-kontrast-porady-uczelni))
- Link „Wyczyść” przy wyborze lat w wyszukiwarce prac (strona autora, jednostki
  i źródła) jest podkreślony, więc odróżnia się od tekstu nie tylko kolorem
  (WCAG 1.4.1). ([#wcag-link-wyczysc-lata](https://github.com/iplweb/bpp/issues/wcag-link-wyczysc-lata))
- Przypinanie i odpinanie dyscypliny w metrykach ewaluacji: gdy publikacja została w międzyczasie usunięta albo autor nie jest już do niej przypisany z tą dyscypliną, pojawia się strona „nie znaleziono” zamiast błędu serwera. ([#przypinanie-dyscyplin-404](https://github.com/iplweb/bpp/issues/przypinanie-dyscyplin-404))
- Podniesiono zależności, dla których opublikowano poprawki
  bezpieczeństwa: ``certifi`` (usunięte zaufanie do root CA emSign),
  ``Pillow`` 13, ``pypdf``, ``virtualenv``, ``Werkzeug`` i ``js-yaml``.
  Obrazy Dockera używają teraz ``uv`` 0.13.5 oraz zaktualizowanego
  systemowego ``pip``.

### Dokumentacja

- Dodano harness do mierzenia wydajności ORM-a na kopii bazy produkcyjnej
  (``bench/``) wraz z dokumentacją (``docs/deweloper/benchmark-orm.md``):
  liczy zapytania i czas dla prawdziwych requestów, wykrywa N+1 przez
  *fetch modes* z Django 6.1 i weryfikuje, że optymalizacja nie zmieniła
  wyniku strony. ([#benchmark-orm](https://github.com/iplweb/bpp/issues/benchmark-orm))

### Usprawnienie

- Wyszukiwanie „własnymi słowami” szuka tematu także po angielsku: „prace
  o nowotworach” znajdą również prace z „cancer” w tytule albo w angielskich
  słowach kluczowych. Pytanie o konkretne słowo w tytule („mają w tytule słowo
  gleba”) dalej szuka tylko tego słowa. ([#ai-search-angielski-odpowiednik](https://github.com/iplweb/bpp/issues/ai-search-angielski-odpowiednik))
- Gdy wyszukiwanie „własnymi słowami” (przez AI) nie jest jeszcze
  skonfigurowane (wyłączona flaga ``BPP_AI_SEARCH_ENABLED`` lub brak klucza
  API / adresu backendu), personel z dostępem do edytora zapytań widzi teraz
  krótki opis funkcji i miejsce, w którym włącza ją administrator, zamiast błędu 404, a pozycja w menu jest
  widoczna z dopiskiem „(konfiguracja)". Dla użytkowników niezalogowanych i bez
  uprawnień nic się nie zmienia — funkcja pozostaje dla nich niewidoczna. ([#ai-search-instrukcja-konfiguracji](https://github.com/iplweb/bpp/issues/ai-search-instrukcja-konfiguracji))
- Nowe wyszukiwanie „własnymi słowami”, przez AI (menu „szukaj”, dla osób
  z dostępem do „szukaj zapytaniem”): pytanie wpisane po polsku jest zamieniane
  na zapytanie i od razu pokazuje wyniki. Domyślnie wyłączone. Aby je włączyć,
  administrator podaje klucz API francuskiej firmy Mistral — pytania są
  przetwarzane w Unii Europejskiej, a jedno kosztuje poniżej grosza. Koszty
  ogranicza limit dzienny i miesięczny, który działa u każdego płatnego
  dostawcy. Każda uczelnia
  może mieć własnego dostawcę, klucz i limity (redagowanie: Uczelnia → zakładka
  „AI”, razem z wyłącznikiem serwera MCP dla asystentów AI), a dziennik
  (Administracja → Dziennik zapytań AI) zapisuje pytania, odpowiedzi modelu i ich
  koszt.
  Można też użyć modelu DeepSeek, Claude albo modelu na własnym serwerze.
  Nad formularzem widać, jaki model odpowiada, czy pytanie trafia na serwer w Unii
  Europejskiej, czy poza nią, i że pytania są zapisywane. ([#ai-search-mistral](https://github.com/iplweb/bpp/issues/ai-search-mistral))
- Wyszukiwanie „własnymi słowami” umie otworzyć ranking autorów: na pytanie „pokaż
  najlepszych autorów” albo „kto ma najwięcej cytowań w Klinice Kardiologii od 2021
  do 2023” BPP otwiera gotowy ranking z podanymi latami, jednostką i kolejnością.
  „Najlepsi” to najwyższa suma punktów MNiSW, a bez podanych lat obowiązuje rok
  domyślny z formularza rankingu; komunikat na stronie mówi, według czego i za jakie
  lata ułożono ranking. Gdy do nazwy pasuje kilka jednostek, można wybrać jedną
  z listy. Dziennik zapytań AI zapisuje także wybraną funkcję i jej parametry.
  Nad formularzem są przykładowe pytania; kliknięcie wstawia je do formularza.
  Ikony w rozwijanym menu mają teraz równy rozmiar (żarówka przy „własnymi słowami”
  była mniejsza). ([#ai-search-ranking-autorow](https://github.com/iplweb/bpp/issues/ai-search-ranking-autorow))
- Wyszukiwanie „własnymi słowami” szuka tematu pracy także w polskich słowach
  kluczowych, a nie tylko w tytule: „prace o cukrzycy” znajdą też pracę, która ma
  cukrzycę tylko wśród słów kluczowych. Kto chce szukać w jednym miejscu, pisze
  „w tytule” albo „ze słowem kluczowym”. Rozumie też określenia liczone od dzisiaj:
  „prace dodane do bazy w tym miesiącu”, „co dzisiaj dodano”, „dodane w ciągu
  ostatnich 7 dni”. ([#ai-search-slowa-kluczowe-data](https://github.com/iplweb/bpp/issues/ai-search-slowa-kluczowe-data))
- Wyszukiwanie „własnymi słowami” odpowiada na pytania „ile”: na „ile prac miał każdy
  wydział w latach 2021–2024” albo „w jakich czasopismach publikuje Kowalski i ile
  razy” BPP otwiera gotową tabelę krzyżową, którą można dalej zmieniać i pobrać do
  Excela. Tabela krzyżowa ma nowe podziały: wydział (z pracami wszystkich jego
  jednostek) oraz kwartyl w Scopus i w WoS.
  Rzadziej też pojawia się komunikat o niedostępnej usłudze AI: model Mistral dostał
  więcej miejsca na odpowiedź. ([#ai-search-zestawienia](https://github.com/iplweb/bpp/issues/ai-search-zestawienia))
- API ``/api/v1/`` zwraca angielskie słowa kluczowe publikacji, patentów, prac
  doktorskich i habilitacyjnych w nowym polu ``slowa_kluczowe_eng``. Pole
  ``slowa_kluczowe`` pozostaje bez zmian. ([#api-slowa-kluczowe-eng](https://github.com/iplweb/bpp/issues/api-slowa-kluczowe-eng))
- Strona potwierdzenia kasowania w module redagowania nie wypisuje już
  wszystkich obiektów, które zostaną usunięte kaskadą — pokazuje pierwszych 100
  i informację, ile pozycji ukryto. Pełne liczniki (ile obiektów każdego rodzaju
  zniknie) nadal są widoczne w sekcji „Podsumowanie". Wcześniej kasowanie autora,
  źródła albo masowe kasowanie z listy potrafiło wygenerować wielomegabajtową
  stronę, której przeglądarka nie była w stanie wyświetlić. ([#delete-confirmation-max-display](https://github.com/iplweb/bpp/issues/delete-confirmation-max-display))
- Listy w panelu administracyjnym korzystają z nowego trybu pobierania relacji
  z Django 6.1 (``FETCH_PEERS``): powiązane obiekty potrzebne do wyświetlenia
  wiersza dociągane są hurtem dla całej strony, a nie osobno dla każdego
  wiersza. Na dużej bazie skraca to czas otwarcia list o kilkanaście do
  kilkudziesięciu procent, zależnie od listy. ([#fetch-peers-admin](https://github.com/iplweb/bpp/issues/fetch-peers-admin))
- Pole „Słowa kluczowe -- język angielski” w formularzach publikacji i projektów
  podpowiada słowa użyte już w innych rekordach. ([#podpowiedzi-slow-eng](https://github.com/iplweb/bpp/issues/podpowiedzi-slow-eng))
- Formularz projektu ma od razu pustą osobę i puste źródło finansowania, a ich pola
  stoją jedno pod drugim zamiast w jednej, bardzo szerokiej linii. ([#projekt-formularz](https://github.com/iplweb/bpp/issues/projekt-formularz))
- W panelu redagowania „Projekty” są w menu „Wprowadzanie danych”, a „Instytucje
  finansujące” (słownik grantodawców) w menu „Dane systemowe”. Dotąd można było
  do nich trafić tylko z listy na stronie głównej panelu. Rodzaje i typy osiągnięć
  artystycznych przeniesiono do „Danych systemowych”, obok zasięgów i krajów;
  grupa „dane systemowe” dostała do nich uprawnienia.
  „Dane systemowe” są teraz w trzech kolumnach, a „Wprowadzanie danych” w dwóch
  równej długości. ([#projekty-w-menu](https://github.com/iplweb/bpp/issues/projekty-w-menu))
- Angielskie słowa kluczowe: pole formularza dzieli wklejoną listę także po
  średnikach (dotąd tylko po przecinkach, więc lista ze średnikami zapisywała się
  jako jedno słowo i tak trafiała do PBN). Wyszukiwanie zapytaniem (DjangoQL)
  obsługuje pole ``slowa_kluczowe_eng``, np. ``slowa_kluczowe_eng ~ "cancer"``. ([#slowa-kluczowe-eng](https://github.com/iplweb/bpp/issues/slowa-kluczowe-eng))
- Strona autora, strona uczelni i graf powiązań autorów są teraz automatycznie
  sprawdzane pod kątem zgodności z WCAG 2.2 AA testem axe-core z progiem zero
  naruszeń. Przy okazji przyciemniono dwa odcienie szarości oraz kolor linków
  w breadcrumbs (motyw app-green) do progu kontrastu 4.5:1 (WCAG 1.4.3). ([#wcag-bramka-axe](https://github.com/iplweb/bpp/issues/wcag-bramka-axe))
- Skrót klawiszowy ``/`` otwierający wyszukiwarkę można teraz wyłączyć —
  przełącznik „Skróty klawiszowe" znajduje się w stopce strony. Ma to
  znaczenie dla osób korzystających ze sterowania głosem, którym pojedyncze
  znaki mimowolnie uruchamiały wyszukiwarkę (kryterium WCAG 2.2 AA 2.1.4).
  Przy okazji naprawiono zdublowany obsługiwacz tego skrótu.

  Graf powiązań autorów da się teraz przesuwać i przybliżać przyciskami oraz
  klawiaturą (strzałki, plus, minus, Home), a nie wyłącznie przeciąganiem
  myszą — kryteria 2.5.7 i 2.1.1. ([#wcag-skrot-i-graf](https://github.com/iplweb/bpp/issues/wcag-skrot-i-graf))
- Strona „Szukaj zapytaniem” nie jest już oznaczona jako „beta” / „podgląd
  technologiczny” i ma spokojniejszy wygląd: jeden kolor akcentu z motywu
  instalacji, wypełniony tylko przycisk „Szukaj”, a pozostałe przyciski
  obrysowane. Poprawiono też czytelność numeru strony wyników i kolorów
  składni zapytania w trybie ciemnym. ([#zapytanie-wyglad](https://github.com/iplweb/bpp/issues/zapytanie-wyglad))
- Aktualizacja do Django 6.1. Minimalna wersja Pythona to teraz 3.12
  (wymaganie Django 6.1). Backend cache'u wrócił z forku
  ``django-redis-iplweb`` na upstreamowy ``django-redis`` — nazwa modułu
  w konfiguracji (``django_redis.cache.RedisCache``) się nie zmienia,
  więc wdrożenia nie wymagają zmian. ([#django-61](https://github.com/iplweb/bpp/issues/django-61))

### Usunięto

- Usunięto opcjonalną integrację ze statystykami Prometheus (pakiet
  ``django-prometheus`` oraz zmienna środowiskowa
  ``DJANGO_BPP_ENABLE_PROMETHEUS``). Integracja była domyślnie wyłączona,
  a pakiet blokował aktualizację do Django 6.1. ([#django-prometheus](https://github.com/iplweb/bpp/issues/django-prometheus))


## bpp 202612.1435 (2026-12-24)

### Naprawione

- „Anuluj” w pytaniu o potwierdzenie naprawdę wstrzymuje akcję. Dotąd w imporcie
  dyscyplin z pliku XLS przycisk „zintegruj dane” zapisywał dane do bazy także po
  wybraniu „Anuluj”, a „Wyczyść formularz” w wyszukiwarce mimo to czyścił
  formularz. ([#anuluj-zatrzymuje-akcje](https://github.com/iplweb/bpp/issues/anuluj-zatrzymuje-akcje))
- Zgłoszenia błędów z przeglądarki nie obejmują już błędu „Maximum call stack
  size exceeded” ze skryptu Tłumacza Google, który Chrome na iPhonie i iPadzie
  sam dokłada do strony. Błędy skryptów BPP są zgłaszane jak dotąd. ([#glitchtip-rekurencja-chrome-ios](https://github.com/iplweb/bpp/issues/glitchtip-rekurencja-chrome-ios))
- Import dyscyplin z pliku XLS: wysłany plik jest od razu przetwarzany (strona
  potrafiła zatrzymać się na stanie „nowy”), a po zakończeniu każdego etapu (odczytanie
  kolumn, analiza pliku, integracja danych) sama przechodzi dalej. Dotąd trzeba
  było ją samemu odświeżać. Gdy etapu nie uda się wykonać, strona mówi o tym
  wprost i pozwala spróbować ponownie. ([#import-dyscyplin-przejscie](https://github.com/iplweb/bpp/issues/import-dyscyplin-przejscie))
- Zmiana języka na stronie logowania działa także wtedy, gdy logowanie
  otworzyło się samo przy wejściu na stronę wymagającą zalogowania (np. formularz
  zgłaszania publikacji). Dotąd kliknięcie przełącznika języka kończyło się tam
  pustą stroną. Teraz strona logowania pokazuje się w wybranym języku, a po
  zalogowaniu użytkownik trafia tam, dokąd zmierzał. ([#jezyk-na-stronie-logowania](https://github.com/iplweb/bpp/issues/jezyk-na-stronie-logowania))
- Liczba N obejmuje osoby, które odeszły z uczelni, za lata, w których pracowały. Wcześniej po wpisaniu daty zakończenia zatrudnienia osoba wypadała z liczby N za cały okres ewaluacji. Rok odejścia też się liczy, jeśli osoba ma za ten rok dyscyplinę i rodzaj autora N — ale tylko do średniej; liczba N na koniec okresu i próg 12 obejmują osoby zatrudnione 31 grudnia. Tak samo liczy strona „Weryfikuj bazę danych”, a w metrykach taka osoba ma swoją ostatnią jednostkę. Wyniki zmienią się dopiero po kliknięciu „Oblicz liczbę N”, także dla okresu 2022–2025. ([#liczba-n-osoby-ktore-odeszly](https://github.com/iplweb/bpp/issues/liczba-n-osoby-ktore-odeszly))
- Odnośniki logowania w menu „zaloguj” (logowanie, logowanie ORCID, redagowanie
  i inne) działają także na stronie logowania, która otworzyła się przy wejściu
  na stronę wymagającą zalogowania. Dotąd kliknięcie kończyło się pustą stroną;
  teraz po zalogowaniu użytkownik trafia tam, dokąd zmierzał. ([#menu-zaloguj-na-stronie-logowania](https://github.com/iplweb/bpp/issues/menu-zaloguj-na-stronie-logowania))
- Strona główna modułu redagowania: gdy pobieranie wykresu zostanie przerwane (np. przejście na inną stronę i powrót, restart serwera), wykres sam próbuje wczytać się jeszcze dwa razy, zanim pokaże błąd. Przycisk „Spróbuj ponownie” ma cały napis, a nie tylko pierwsze litery. ([#pulpit-wykresy-ponowienie](https://github.com/iplweb/bpp/issues/pulpit-wykresy-ponowienie))
- Import dyscyplin z API POL-on nie usuwa już dyscypliny autora, gdy pobranie danych z POL-on było niepełne. Wcześniej, jeśli nie udało się odczytać oświadczeń pracownika (np. z braku uprawnień konta w POL-on), BPP uznawało, że oświadczeń nie ma, i przy zapisie do bazy usuwało przypisanie dyscypliny za dany rok albo zmieniało rodzaj autora z N na Z. Teraz taka osoba ma na liście wyników komunikat „Niepełne dane z POL-on (nie pobrano: …)” i nic się u niej nie zmienia, także przy zapisie; nie trafia też na listę autorów, których nie ma w POL-on. Gdy dane są kompletne, a oświadczenia rzeczywiście brak, import działa jak dotychczas. ([#fd695](https://github.com/iplweb/bpp/issues/fd695))
- Klucz sprzętowy (YubiKey) działa też na serwerach produkcyjnych: przycisk „Dodaj klucz” i „Użyj klucza sprzętowego” nie reagował, bo skrócony kod strony nie zawierał atrybutu, po którym skrypt szukał przycisku. Z tego samego powodu na innych formularzach (m.in. profil, konfigurator wyglądu) nie działało blokowanie przycisku na czas zapisu. ([#logowanie-2fa-klucz](https://github.com/iplweb/bpp/issues/logowanie-2fa-klucz))

### Dokumentacja

- Zrzuty ekranu w dokumentacji pokazują nowy układ menu „redagowanie”: „Rekordy” w środkowej kolumnie. ([#zrzuty-menu-srodek](https://github.com/iplweb/bpp/issues/zrzuty-menu-srodek))

### Usprawnienie

- Otwarcie zwykłej strony nie obciąża już bazy danych przy podłączaniu
  powiadomień na żywo. Strony czekające na wynik operacji (np. importu) działają
  jak dotąd: wynik dochodzi także wtedy, gdy operacja skończyła się, zanim
  przeglądarka zdążyła się podłączyć. ([#gniazdo-bez-bazy](https://github.com/iplweb/bpp/issues/gniazdo-bez-bazy))
- Menu „redagowanie” na górnym pasku: kolumna „Rekordy” (panel redagowania, autorzy, wydawnictwa, źródła) jest teraz w środku, prosto pod kursorem, a „Importy” po lewej stronie. Na telefonie „Rekordy” są nadal pierwsze. ([#menu-redagowanie-srodek](https://github.com/iplweb/bpp/issues/menu-redagowanie-srodek))
- Strony publiczne na telefonie: pasek menu chowa się przy przewijaniu w dół i wraca przy pierwszym ruchu w górę — tak samo pionowo i poziomo. W poziomie okruszki nie są już przyklejone do góry ekranu, więc na treść zostaje więcej miejsca. Na komputerze i tablecie bez zmian. ([#pasek-menu-chowany-telefon](https://github.com/iplweb/bpp/issues/pasek-menu-chowany-telefon))
- Serwer aplikacji mierzy, jak długo żądania czekają na wolne połączenie z bazą.
  Minuta z czekaniem zostawia jedną linię w logu, a czekanie powtarzające się
  przez kilka minut z rzędu — ostrzeżenie w monitoringu błędów, zanim
  odwiedzający zaczną dostawać stronę „serwer chwilowo przeciążony”. ([#pomiar-puli-polaczen](https://github.com/iplweb/bpp/issues/pomiar-puli-polaczen))
- Strona główna: przycisk „Ustawienia dla uczelni” pod nazwą uczelni prowadzi od razu do edycji bieżącej uczelni w panelu redagowania. Widzą go osoby, które mogą zmieniać dane uczelni. ([#skrot-ustawienia-uczelni](https://github.com/iplweb/bpp/issues/skrot-ustawienia-uczelni))
- Wyniki importu dyscyplin z POL-on (z API i z pliku XLSX) są podzielone na zakładki z liczbą osób: „Zmiany”, „Do sprawdzenia”, „Pominięci”, „Bez zmian”, „Wszystkie” oraz osobna lista osób z dyscypliną w BPP, których nie ma w POL-on. Przy każdej zmianie widać wartość w BPP przed importem i po nim, a zmiany można filtrować według rodzaju (nowy wpis, dyscyplina, procent dyscypliny, wymiar etatu, rodzaj autora N/B/Z, usunięcie wpisu, ORCID). Filtr dyscypliny obejmuje teraz także osoby spoza liczby N. W imporcie z API wyniki podają dzień stanu i datę pobrania danych z POL-on, a przy osobach spoza POL-on — co wiadomo o ich zatrudnieniu. Osoba z oświadczeniem o dyscyplinach, której zatrudnienie trwa, ale warunki zatrudnienia w POL-on się skończyły (np. delegowanie), nie jest już błędem „Pole Wymiar etatu nie może być puste”: trafia do „Pominiętych” i nic się u niej nie zmienia. W imporcie z API można zapisać tylko wybrane osoby: zaznacza się je w zakładce „Zmiany” i zapisuje przyciskiem „Zapisz zaznaczone” pod tabelą, po potwierdzeniu listy osób i zmian. Pozostałe osoby można zapisać później, a każdy zapis cofnąć osobno („Cofnij ten zapis”). Jeśli dane osoby w BPP zmieniły się od przygotowania podglądu, BPP pomija ją i podaje powód. „Zaznacz wszystkie widoczne” nie obejmuje usunięć wpisu ani zmian rodzaju autora z N na inny. Import z pliku XLSX nadal zapisuje się w całości. Import dyscyplin, którego zmiany można jeszcze cofnąć, nie znika już z listy 10 ostatnich importów. Pusty procent subdyscypliny i 0 nie są już pokazywane jako zmiana, gdy osoba ma tylko jedną dyscyplinę. Importy dyscyplin i autorów z API domyślnie pomijają osoby, które mają w POL-on tylko uproszczone warunki zatrudnienia (np. inne osoby prowadzące zajęcia); opcję „Pomiń osoby z uproszczonymi warunkami zatrudnienia” można wyłączyć. W imporcie dyscyplin są one w zakładce „Pominięci”, a gdy mają dyscyplinę w POL-on albo w BPP — w „Do sprawdzenia”. Na liście osób z dyscypliną w BPP, których nie ma w POL-on, można zaznaczyć osoby i kliknąć „Sprawdzone, zostaw bez zmian” (osoba znika z listy także w następnych importach za ten rok, jej dane się nie zmieniają) albo „Zakończ zatrudnienie” (BPP wpisuje ostatni dzień pracy; można to cofnąć). ([#fd695](https://github.com/iplweb/bpp/issues/fd695))
- Logowanie dwuskładnikowe (2FA). Na stronie „Mój profil” użytkownik może sparować aplikację w telefonie (kod QR), dodać klucz sprzętowy FIDO2, np. YubiKey, i dostaje 10 jednorazowych kodów zapasowych. Po włączeniu samo hasło nie wystarcza do zalogowania: dotyczy to formularza BPP, LDAP, modułu redagowania, ORCID i narzędzi administracyjnych (Grafana itd.), a API nie przyjmuje dla takiego konta loginu i hasła (HTTP Basic). Przy logowaniu przez Microsoft i Keycloak drugi składnik nadal ustawia uczelnia u dostawcy. Administrator może wyłączyć 2FA użytkownikowi, który stracił telefon, polem w formularzu użytkownika albo akcją na liście użytkowników. ([#logowanie-2fa](https://github.com/iplweb/bpp/issues/logowanie-2fa))
- Logowanie dwuskładnikowe wymaga mniej klikania: na koncie z kluczem sprzętowym
  przeglądarka prosi o klucz od razu po podaniu hasła (kod z aplikacji lub kod
  zapasowy jest pod linkiem poniżej), a kod z aplikacji wpisuje się w sześć
  kratek i wysyła się sam po szóstej cyfrze. ([#logowanie-2fa-jeden-krok](https://github.com/iplweb/bpp/issues/logowanie-2fa-jeden-krok))
- Do jednego konta można dodać najwyżej 20 kluczy sprzętowych (logowanie
  dwuskładnikowe). ([#logowanie-2fa-limit-kluczy](https://github.com/iplweb/bpp/issues/logowanie-2fa-limit-kluczy))
- Administrator może wymagać logowania dwuskładnikowego (2FA). Dla całej instalacji: Administracja ➡ „Wymóg logowania dwuskładnikowego” (nikt, superużytkownicy, wszyscy z dostępem do modułu redagowania albo wszyscy użytkownicy; ustawia superużytkownik). Dla pojedynczych kont: pole „Wymagaj logowania dwuskładnikowego” w formularzu użytkownika i akcje na liście użytkowników. Kto nie ma jeszcze drugiego składnika, po podaniu hasła musi dodać aplikację w telefonie albo klucz sprzętowy, zanim przejdzie dalej. Wymóg działa od najbliższego logowania i nie dotyczy logowania przez Microsoft i Keycloak; API nie przyjmuje od takich kont loginu i hasła (HTTP Basic). ([#logowanie-2fa-wymog](https://github.com/iplweb/bpp/issues/logowanie-2fa-wymog))


## bpp 202612.1434 (2026-12-22)

### Naprawione

- Moduł redagowania: napisy „Dodaj …” i „Zmień …” mają poprawną formę gramatyczną — „Dodaj wydawcę”, „Dodaj jednostkę”, „Dodaj dyscyplinę naukową” zamiast „Dodaj wydawca”, „Dodaj jednostka”, „Dodaj dyscyplina naukowa”. Dotyczy przycisku nad listą, tytułu listy na karcie przeglądarki, tytułu formularza dodawania i edycji („Zmień wydawcę”), dymka przy ikonie plusa obok pola oraz przycisku pod wierszami w formularzu, na którym zamiast „Dodaj kolejne(go)(-ną)(-ny) nagroda” jest teraz „Dodaj nagrodę”. ([#admin-dodaj-biernik](https://github.com/iplweb/bpp/issues/admin-dodaj-biernik))
- Moduł redagowania: komunikaty po zapisaniu i usunięciu mają końcówki dobrane do nazwy — „wydawca „…” został dodany pomyślnie”, „jednostka „…” została pomyślnie zmieniona”, „Można dodać kolejnego wydawcę poniżej” zamiast „został(a)(-ło) dodany(-na)(-ne)”. Dla nazw, których rodzaju program nie rozpoznaje (głównie angielskich), komunikat jest taki jak dotąd. ([#admin-komunikaty-rodzaj](https://github.com/iplweb/bpp/issues/admin-komunikaty-rodzaj))
- Podpowiedzi w polu zapytania DjangoQL („Szukaj zapytaniem”, wyszukiwarka na listach w module redagowania, edytor źródła danych raportu) pojawiają się także wtedy, gdy ktoś zacznie pisać, zanim strona wczyta opis pól, np. na wolnym łączu. Dotąd lista zostawała pusta do naciśnięcia kolejnego klawisza. ([#djangoql-podpowiedzi-przed-opisem-pol](https://github.com/iplweb/bpp/issues/djangoql-podpowiedzi-przed-opisem-pol))
- Lista sesji importu w importerze publikacji: na niskim ekranie lista statusów otwarta w górę nie chowa się już pod górnym menu — wszystkie pozycje da się kliknąć. ([#importer-lista-statusow-pod-menu](https://github.com/iplweb/bpp/issues/importer-lista-statusow-pod-menu))
- Oświadczenia pobierane w formacie PDF (pojedyncze w paczce ZIP i zbiorczy plik) znów mają polskie litery — od wersji 202610.1403 (3 listopada 2026) zamiast „ą”, „ę”, „ś”, „ż” itd. pojawiały się czarne kwadraty. PDF-y pobrane w tym czasie trzeba wygenerować ponownie. ([#oswiadczenia-pdf-polskie-litery](https://github.com/iplweb/bpp/issues/oswiadczenia-pdf-polskie-litery))
- Dodawanie źródła z listy podpowiedzi („Utwórz…”) oraz import źródeł i publikacji z PBN działają także wtedy, gdy uczelnia zmieniła w słowniku „Rodzaje źródeł” nazwę „periodyk” (np. na „czasopismo”) albo „źródło nieindeksowane”. Wcześniej dodawanie źródła kończyło się błędem serwera. ([#rodzaj-zrodla-periodyk](https://github.com/iplweb/bpp/issues/rodzaj-zrodla-periodyk))
- Eksport do XLSX (m.in. raport autora) nie kończy się już błędem, gdy opis publikacji zawiera niewidoczny znak sterujący, np. wklejony razem z tekstem. Takie znaki są pomijane w pliku. ([#xlsx-znaki-sterujace](https://github.com/iplweb/bpp/issues/xlsx-znaki-sterujace))

### Usprawnienie

- Formularze edycji publikacji w module redagowania: zakładka „Identyfikatory i linki” ma osobne sekcje „Identyfikatory” (DOI, odpowiednik w PBN, PubMed ID, PMC ID, ISSN), „Adresy WWW” i „OpenAccess”. Pole „Odpowiednik w PBN” z przyciskiem „Pobierz z PBN” wróciło tu z zakładki „Punktacja i ewaluacja” i jest zaraz pod DOI. Liczba cytowań jest teraz w zakładce „Punktacja i ewaluacja”, a numer odbitki w zakładce „Adnotacje”. ([#identyfikatory-i-linki](https://github.com/iplweb/bpp/issues/identyfikatory-i-linki))
- BPP zlicza odsłony stron publicznych (strona główna, publikacje, autorzy, jednostki, źródła…) programem Umami działającym na tym samym serwerze. Licznik jest domyślnie włączony, gdy instalacja ma Umami (bpp-deploy). Nie używa ciasteczek, nie zapisuje adresów IP i pomija osoby zalogowane, logowanie, zgłoszenia oraz wyszukiwane frazy. Uczelnia może go wyłączyć polem „Licz odsłony stron publicznych” w edycji uczelni, w zakładce „Integracje”. Statystyki ogląda superużytkownik: menu „Administracja” → „Statystyki odwiedzin (Umami)”, bez osobnego hasła. ([#licznik-odslon](https://github.com/iplweb/bpp/issues/licznik-odslon))
- Konfigurator wyglądu ma nowy krok „Okoliczności”: żałoba (strona czarno-biała, kir i komunikat), Boże Narodzenie, Nowy Rok, Wielkanoc oraz własne okazje z grafiką i komunikatem. Święta wystarczy włączyć raz — pojawiają się i znikają same co roku; żałoba i własne okazje znikają po podanym dniu. Domyślnie wszystko jest wyłączone. ([#okolicznosci-w-wygladzie](https://github.com/iplweb/bpp/issues/okolicznosci-w-wygladzie))


## bpp 202612.1433 (2026-12-22)

### Naprawione

- Komunikaty w przeglądarce nie każą już uruchamiać poleceń serwera (``manage.py``). Na stronie „Import z PBN” brak obcej jednostki naprawia przycisk „Utwórz obcą jednostkę” (a gdy ustawiona obca jednostka skupia pracowników — odnośnik do jej edycji); w optymalizacji ewaluacji zostały odnośnik do modułu Liczba N i przycisk „Policz cala ewaluacje”, a polecenie usunięcia niepełnych danych demo z kreatora instalacji trafia tylko do logu workera. ([#bez-polecen-serwera-w-komunikatach](https://github.com/iplweb/bpp/issues/bez-polecen-serwera-w-komunikatach))
- Łączny limit czasu pobierania danych z zewnętrznych serwerów (import WWW, DSpace, CrossRef i inne) działa także dla połączeń HTTPS: serwer wysyłający dane bardzo powoli jest rozłączany po 30 sekundach, a nie dopiero po kilkunastu minutach. ([#bezpieczny-http-straznik-tls](https://github.com/iplweb/bpp/issues/bezpieczny-http-straznik-tls))
- „Szukaj zapytaniem” (historia zapytań i klikalne przykłady), edycja własnego profilu (podgląd biogramu na żywo), wyróżnione publikacje w profilu i krok „dane demo” kreatora konfiguracji działają z plików skryptów zamiast skryptów wpisanych w stronę, także przy ostrzejszej polityce bezpieczeństwa treści (CSP). ([#csp-bpp-zalogowani](https://github.com/iplweb/bpp/issues/csp-bpp-zalogowani))
- Strona deduplikatora autorów nie ma już skryptów wpisanych w stronę: scalanie, oznaczanie nie-duplikatów, usuwanie autora, podpowiedzi nazwisk, scalanie hurtowe i podgląd postępu skanowania działają z plików skryptów, także przy ostrzejszej polityce bezpieczeństwa treści (CSP). ([#csp-deduplikator-autorow](https://github.com/iplweb/bpp/issues/csp-deduplikator-autorow))
- Metryki ewaluacyjne, liczba N i optymalizacja publikacji działają pod ostrą polityką bezpieczeństwa treści (CSP): skrypty stron (wykresy, kółka wykorzystania slotów, filtry, odświeżanie statusu generowania) przeniesiono z szablonów do plików JavaScript. ([#csp-ewaluacja-metryki](https://github.com/iplweb/bpp/issues/csp-ewaluacja-metryki))
- Strony modułu „Optymalizacja ewaluacji” (strona główna, przeglądarka ewaluacji, porównanie dyscyplin, wyniki optymalizacji, zamiany dyscyplin, możliwości odpięć, status optymalizacji z odpinaniem) oraz strona rozbieżności działają bez skryptów inline — skrypty przeniesiono do plików, więc strony działają także pod ścisłą polityką bezpieczeństwa treści (CSP). ([#csp-ewaluacja-optymalizacja](https://github.com/iplweb/bpp/issues/csp-ewaluacja-optymalizacja))
- Kreator importu publikacji (wszystkie kroki i lista sesji), import pracowników, import dyscyplin, import POLON, import list ministerialnych i importer autorów z PBN działają pod ścisłą polityką bezpieczeństwa treści (CSP) — skrypty tych stron przeniesiono z kodu HTML do plików, więc przeglądarka ich nie blokuje. ([#csp-importy](https://github.com/iplweb/bpp/issues/csp-importy))
- Narzędzia dla zalogowanych redaktorów mają mniej skryptów wpisanych w strony, a to warunek zaostrzenia polityki bezpieczeństwa treści (CSP). Pusta lista importów (pracowników, list IF i ministerialnych, POLON, absencji) i raportów slotów uczelni przekierowuje teraz na formularz nowego importu po stronie serwera. Potwierdzenia w deduplikatorze źródeł i przy cofaniu przemapowania prac oraz automatyczne drukowanie oświadczeń działają z plików skryptów. Starsze przeglądarki Safari nie blokują już kanału powiadomień (WebSocket) na stronach BPP. ([#csp-moduly-zalogowanych](https://github.com/iplweb/bpp/issues/csp-moduly-zalogowanych))
- Moduły PBN (pobieranie z PBN, import z PBN, kolejka eksportu, wysyłka oświadczeń, komparatory publikacji, udziałów i źródeł) oraz strona generowania oświadczeń nie mają już skryptów inline — kod przeniesiono do plików .js, dzięki czemu strony działają pod ostrą polityką CSP; przy okazji pierwsze kliknięcie „Pokaż szczegóły” w logach sesji importu z PBN od razu rozwija szczegóły błędu. ([#csp-pbn](https://github.com/iplweb/bpp/issues/csp-pbn))
- Formularz raportu slotów autora nie ma już skryptu wpisanego w stronę: zaznaczanie „zbierz najlepsze prace do zadanej wielkości slotu” po wpisaniu wielkości slotu działa z pliku skryptu i bez jQuery, także przy ostrzejszej polityce bezpieczeństwa treści (CSP). ([#csp-raport-slotow-autora](https://github.com/iplweb/bpp/issues/csp-raport-slotow-autora))
- Deduplikator publikacji: postęp trwającego skanowania odświeża się także przy ostrzejszej polityce bezpieczeństwa treści (CSP) — skrypt przeniesiony do pliku. Przegląd importu pracowników: pytanie przed zapisem (wiersze bez dopasowania zostaną pominięte, daty zatrudnienia nadpisane) działa bez skryptu wpisanego w stronę. ([#csp-straznik](https://github.com/iplweb/bpp/issues/csp-straznik))
- Eksport do repozytorium DSpace: wszystkie zapytania (także kolejne strony list i przekierowania) idą wyłącznie do serwera DSpace ustawionego dla uczelni, więc token logowania nie może zostać wysłany pod inny adres. Zapytania mają limit czasu, a przeglądanie wielostronicowych list kończy się błędem zamiast zapętlić się, gdy serwer w kółko odsyła kolejne strony. ([#dspace-eksport-tylko-serwer-uczelni](https://github.com/iplweb/bpp/issues/dspace-eksport-tylko-serwer-uczelni))
- Import dyscyplin z POL-on: komunikaty mówią o danych z POL-on zamiast o „pliku Excel” i „XLSX” — także przy imporcie wprost z API POL-on, gdzie żadnego pliku nie ma (np. „W BPP jest identycznie jak w POL-on”). Strona wyników ma szerszą tabelę: do 1600 px, a gdy i to za mało — na całą szerokość okna. ([#import-dyscyplin-pol-on-teksty](https://github.com/iplweb/bpp/issues/import-dyscyplin-pol-on-teksty))
- Import POLON (z pliku i z POL-on) nie zgłasza już błędu „Pole Wymiar etatu nie może być puste” dla osób bez oświadczeń o dyscyplinach — np. z uproszczonymi warunkami zatrudnienia, które w POL-on nie mają etatu; dla nich nie ma czego importować. Błąd zostaje dla osób z oświadczeniem, z wyjaśnieniem, że wymiar trzeba uzupełnić w POL-on. Przyciski „Anuluj”, które niczego nie anulowały (formularze importu i logowania do POL-on), usunięto; na ekranach potwierdzenia zapisu przycisk nazywa się „Wróć do podglądu (bez zapisu)”. ([#import-polon-wymiar-etatu](https://github.com/iplweb/bpp/issues/import-polon-wymiar-etatu))
- Logowanie przez ORCID, OIDC (Keycloak) i Microsoft ma limit czasu połączenia z dostawcą tożsamości: zawieszony lub nieosiągalny serwer dostawcy nie blokuje już procesów serwera BPP. ([#logowanie-sso-limit-czasu](https://github.com/iplweb/bpp/issues/logowanie-sso-limit-czasu))
- Rejestracja klienta MCP (asystent AI) przyjmuje jako adres powrotu dla Claude tylko jego oficjalny adres `https://claude.ai/api/mcp/auth_callback` (oraz odpowiednik na `claude.com`), a nie dowolną stronę w tych domenach. ([#mcp-redirect-uri-claude](https://github.com/iplweb/bpp/issues/mcp-redirect-uri-claude))
- Formularz rekordu w module redagowania: rozwijane menu „🧩 Wzbogać” i „PBN” otwierają się teraz wyśrodkowane pod przyciskiem, zamiast wysuwać się w lewo (przy krawędzi okna menu przesuwa się, żeby było całe widoczne). Pozycje menu, np. „z PBN”, podświetlają się na całą szerokość menu i cała ta szerokość jest klikalna — wcześniej aktywny był tylko sam napis. ([#menu-narzedzi-rekordu](https://github.com/iplweb/bpp/issues/menu-narzedzi-rekordu))
- Zwężenie okna przeglądarki do szerokości telefonu nie otwiera już samo zwiniętego menu górnego — menu otwiera się dopiero po stuknięciu w ikonę „Menu”. ([#menu-telefon-samo-sie-otwiera](https://github.com/iplweb/bpp/issues/menu-telefon-samo-sie-otwiera))
- Połączenia z PBN są bezpieczniejsze i nie zawieszają BPP przy awarii PBN. Klient nie podąża za przekierowaniami, więc tokeny PBN nie trafią pod inny adres ani nie zostaną wysłane bez szyfrowania. Odpowiedzi PBN mają limit rozmiaru i czasu. Token użytkownika nie trafia do komunikatów błędów ani do logów. Gdy PBN nie odpowiada, wyszukiwanie i pobieranie rekordów z PBN w formularzach kończy się błędem najpóźniej po minucie, zamiast blokować serwer na kilka minut. Przy nieważnym tokenie BPP prosi o ponowne zalogowanie do PBN, a nie zgłasza braku uprawnień. ([#pbn-client-utwardzenie](https://github.com/iplweb/bpp/issues/pbn-client-utwardzenie))
- Kolejka eksportu do PBN: przy automatycznym odświeżaniu liczba na przyciskach „Wyślij ponownie błędy techniczne (N)” i „Wyślij oczekujące (N)” znów się aktualizuje (razem z liczbą w pytaniu o potwierdzenie), a przycisk znika, gdy liczba spadnie do zera — dotąd liczba zostawała taka jak przy wczytaniu strony. Link „Kliknij tutaj, aby autoryzować się w PBN” w komunikacie o rekordach czekających w kolejce działa bez skryptu wpisanego w stronę (zgodnie z ostrzejszą polityką bezpieczeństwa treści, CSP). ([#pbn-licznik-ponow](https://github.com/iplweb/bpp/issues/pbn-licznik-ponow))
- Strona „Pełny rekord” pod dawnym adresem ukrytej publikacji zwraca odmowę dostępu bez przekierowania, więc nie ujawnia już tytułu rekordu niezalogowanym użytkownikom. ([#pelny-rekord-ukryty-przekierowanie](https://github.com/iplweb/bpp/issues/pelny-rekord-ukryty-przekierowanie))
- Komunikaty z MCL OPI i POL-on (np. powód odrzucenia logowania, błędy pobierania, nazwa instytucji) są przed wyświetleniem i zapisem czyszczone ze znaków sterujących i przycinane do rozsądnej długości, a ORCID z POL-on trafia do autora tylko w poprawnym formacie. Nowe pozycje słowników z importu autorów są przycinane do długości pól. ([#polon-api-teksty-z-zewnatrz](https://github.com/iplweb/bpp/issues/polon-api-teksty-z-zewnatrz))
- Raport slotów (autor, uczelnia, ewaluacja): tytuł publikacji w tabeli raportu, także w wersji PDF, jest wyświetlany tak jak w pozostałych widokach — z formatowaniem (kursywa, indeksy), ale bez innego kodu HTML, który mógł trafić do tytułu z importu. Nazwisko autora w raporcie uczelni jest wyświetlane jako zwykły tekst. ([#raport-slotow-tytul-sanityzacja](https://github.com/iplweb/bpp/issues/raport-slotow-tytul-sanityzacja))
- Po restarcie serwera (aktualizacja systemu, zanik zasilania, restart samego Dockera) usługi BPP nie zależą już od kolejności, w jakiej Docker podniesie kontenery. Wcześniej serwer aplikacji, worker, harmonogram zadań i kolejka denormalizacji, uruchomione przed bazą danych albo Redisem, kończyły się błędem i były restartowane w kółko, zostawiając błędy w logach i w monitoringu. Teraz każda z tych usług przy starcie czeka po cichu, aż baza i Redis zaczną odpowiadać (także wtedy, gdy nazwy kontenerów jeszcze się nie rozwiązują), a worker i kolejka denormalizacji dodatkowo czekają, aż serwer aplikacji zastosuje migracje. Bazę i Redisa usługa sprawdza co sekundę (migracje co 5 sekund), więc rusza najwyżej sekundę po tym, jak zaczną odpowiadać; w logu jest wtedy jedna linia ``[czekaj] …`` co 30 sekund. Zmienne ``BPP_CZEKAJ_TIMEOUT`` (limit czekania w sekundach, domyślnie bez limitu), ``BPP_CZEKAJ_LOG_CO`` i ``BPP_CZEKAJ_WYLACZ=1`` (stare zachowanie) pozwalają to dostroić. ([#start-bez-kolejnosci-kontenerow](https://github.com/iplweb/bpp/issues/start-bez-kolejnosci-kontenerow))
- Pobieranie liczby cytowań z Web of Science (Clarivate WoS AMR): zapytanie ma limit czasu i rozmiaru odpowiedzi i nie idzie za przekierowaniem, więc zawieszony serwer nie blokuje już zadania w tle, a login i hasło nie trafią na inny serwer. Odpowiedź jest sprawdzana przed zapisem: aktualizowane są tylko rekordy, o które BPP pytało, a liczba cytowań, PubMed ID i DOI tylko wtedy, gdy mają poprawny format. ([#wos-amr-bezpieczny-transport](https://github.com/iplweb/bpp/issues/wos-amr-bezpieczny-transport))
- Automatyczne wylogowanie po bezczynności działa teraz także na stronie wyświetlonej po wysłaniu formularza (np. z błędami), zarówno w module redagowania, jak i w części publicznej, a w module redagowania również na stronie, która pyta przed wyjściem o niezapisane zmiany. Dotąd przeglądarka mogła w takiej sytuacji pokazać pytanie „Opuścić stronę?” albo „Wysłać formularz ponownie?” i zostawić stronę z danymi na ekranie. W module redagowania strona jest na czas wylogowania zasłaniana. ([#wylogowanie-mimo-niezapisanych-zmian](https://github.com/iplweb/bpp/issues/wylogowanie-mimo-niezapisanych-zmian))
- Formularz zgłaszania publikacji ogranicza pliki tymczasowe: porzucony kreator nie pozwala już zapełnić dysku serwera. Pliki przesłane na kroku „Dane” liczą się do limitu na adres IP (lub konto) na godzinę (`ZGLOS_LIMIT_PLIKOW_MB_NA_GODZINE`, domyślnie 250 MB), przyjmowanie plików wstrzymuje się, gdy katalog plików tymczasowych przekroczy `ZGLOS_TMP_MAX_MB` (domyślnie 2048 MB), a porzucone pliki są usuwane po 6 godzinach zamiast po dobie. ([#zglos-limit-plikow-tmp](https://github.com/iplweb/bpp/issues/zglos-limit-plikow-tmp))
- Wysyłka do PBN i „Wzbogać z PBN”: dwie poprawki. (1) Słowa kluczowe nie
  trafiały do PBN, gdy praca była wysyłana bez oświadczeń (uczelnia ma
  włączone „Wysyłaj prace bez oświadczeń”, a w pracy żaden autor nie ma
  dyscypliny) — PBN dostawał tytuł, autorów, streszczenie i dane otwartego
  dostępu, ale bez „Słów kluczowych” i „Słów kluczowych -- język angielski”.
  Teraz słowa kluczowe idą do PBN także tą drogą; żeby pojawiły się w PBN przy
  pracy wysłanej wcześniej, wystarczy wysłać ją ponownie. (2) Data
  udostępnienia w otwartym dostępie pobrana z PBN wychodziła o dzień
  wcześniej: rekord, który w PBN ma „20 gru 2025”, na ekranie „Wzbogać z PBN”
  w kolumnie „Źródło: PBN” pokazywał 19.12.2025 (i tak też zapisywał się przy
  przeniesieniu oraz przy imporcie pracy z PBN). Teraz BPP pokazuje
  i zapisuje ten sam dzień, który widać na stronie PBN. Daty wysyłane z BPP
  do PBN były poprawne i się nie zmieniają. ([#fd741](https://github.com/iplweb/bpp/issues/fd741))
- Połączenie z POL-on i MCL OPI jest odporniejsze na zepsuty albo wrogi serwer (polon2-client 0.3.1): przekierowania nie są wykonywane, więc hasło, kod OTP i token nie trafią pod inny adres; odczyt odpowiedzi ma limit czasu, więc zawieszony serwer nie blokuje panelu ani pobierania; odpowiedź o nieoczekiwanej budowie kończy się czytelnym komunikatem błędu zamiast błędu serwera. ([#polon2-client-odpornosc](https://github.com/iplweb/bpp/issues/polon2-client-odpornosc))

### Dokumentacja

- Opis przełącznika języka w dokumentacji (Wersja angielska strony, Przeglądanie i wyszukiwanie) pokazuje obecny domyślny wygląd — flagę z kodem języka „EN”/„PL” pod nią — i odsyła do sekcji „Przełącznik języka” konfiguratora wyglądu, gdzie wybiera się inny wygląd i flagę angielską. ([#przelacznik-jezyka-dokumentacja](https://github.com/iplweb/bpp/issues/przelacznik-jezyka-dokumentacja))
- Dokumentacja wskazuje teraz nowe menu „redagowanie” i „integracje” zamiast dawnych „operacje” i „PBN” (importy, deduplikatory, rozbieżności, PBN, POL-on), „Pierwszy miesiąc z BPP” opisuje import dyscyplin przez API POL-on, a zrzuty ekranu pokazują nowe menu. ([#zrzuty-menu-operacje](https://github.com/iplweb/bpp/issues/zrzuty-menu-operacje))

### Usprawnienie

- Menu modułu redagowania: „Wprowadzanie danych” ma dwie kolumny (od „Autorów” do „Patentów” i od „Osiągnięć artystycznych” do „Importera publikacji”); „POL-on API” stoi zaraz za „PBN API”; „PBN API”, „POL-on API” i „DSpace” mają własne ikony (📡, 🎓, 📦) zamiast wspólnej 🔗 — przy zwiniętym menu, gdy widać same ikony, nie dało się ich odróżnić; w „Moim profilu” motywy są w lewej kolumnie, a czcionki w prawej, i menu nie wystaje już za prawą krawędź okna. ([#admin-menu-ikony-kolumny](https://github.com/iplweb/bpp/issues/admin-menu-ikony-kolumny))
- Moduł redagowania na telefonie i w bardzo wąskim oknie: ikony górnego menu stoją w jednym rzędzie przewijanym palcem w bok, a podmenu otwiera się pod paskiem na całą szerokość ekranu, w jednej kolumnie (wcześniej otwierało się przy swojej ikonie i wychodziło poza ekran); zakładki formularza publikacji to jeden rząd przewijany palcem, a wybrana zakładka sama się na nim pokazuje; przyciski nad formularzem („PBN”, „Wzbogać”, „Autorzy”, „Historia”, „Pokaż na stronie”) mają swoją zwykłą szerokość i stoją obok siebie, a menu „PBN”, „Wzbogać” i „Dodaj … ▾” (importer publikacji na liście rekordów) otwiera się zaraz pod przyciskiem na całą szerokość, nie poza ekranem; dolny pasek pokazuje tylko „Zapisz” i „Więcej” — pozostałe przyciski („Zapisz i kontynuuj edycję”, „Zapisz i wyślij do PBN”, „Tamże”, „Toż”…) wysuwają się po kliknięciu „Więcej”; przycisk klawiatury znaków specjalnych (🌐) stoi zawsze z prawej strony pola, a nie pod nim. ([#admin-telefon-przyciski](https://github.com/iplweb/bpp/issues/admin-telefon-przyciski))
- Raporty ostrej polityki bezpieczeństwa treści (CSP) sprawdzają też, dokąd formularze wysyłają dane (`form-action 'self'`): tylko do BPP, z wyjątkiem logowania do PBN ze strony pośredniej i łączenia konta z ORCID. Przeglądarka niczego nie blokuje, tylko zgłasza naruszenia. ([#csp-form-action](https://github.com/iplweb/bpp/issues/csp-form-action))
- Panel administracyjny (moduł redagowania, ``/admin/``) jest zgodny z ostrzejszą polityką bezpieczeństwa treści (CSP): nie ma już skryptów osadzonych w stronach — kod przeniesiono do plików .js, a szablony panelu korzystają z wersji grappelli bez skryptów inline. Wygląd i działanie panelu (zakładki, autorzy, podpowiedzi, kalendarz, przyciski „Uzupełnij”, „Pobierz z PBN”, „Tamże”/„Toż”, ostrzeżenie o wygasającej sesji, wylogowanie) się nie zmieniają.
  Ostra polityka raportująca dopisuje ``'inline-speculation-rules'`` tylko do stron z regułami pobierania z wyprzedzeniem, więc Firefox nie ostrzega już w konsoli panelu o „nieprawidłowym hoście”.
  Ostrą politykę raportującą dostaje teraz domyślnie 25% stron panelu (było 1%), żeby przed jej wymuszeniem zebrać raporty także z rzadko otwieranych formularzy (``DJANGO_BPP_CSP_RAPORT_PROCENT_ADMIN``). ([#csp-panel-administracyjny](https://github.com/iplweb/bpp/issues/csp-panel-administracyjny))
- Raporty ostrej polityki bezpieczeństwa treści (CSP) obejmują teraz także panel administracyjny — dla 1% jego stron (ustawienie `DJANGO_BPP_CSP_RAPORT_PROCENT_ADMIN`, `0` wyłącza). Pozostałe strony bez zmian (5%). Przeglądarka niczego nie blokuje, tylko zgłasza miejsca do poprawy. ([#csp-raporty-admin](https://github.com/iplweb/bpp/issues/csp-raporty-admin))
- Liczniki na stronie głównej: „Publikacje”, „Artykuły”, „Książki i rozdziały”, „Prace doktorskie” i „Prace habilitacyjne” są teraz klikalne i otwierają wyszukiwanie precyzyjne z ustawionym rodzajem wydawnictwa (nowe pole wyszukiwarki „Rodzaj wydawnictwa”), więc liczba wyników zgadza się z liczbą na liczniku. W konfiguratorze wyglądu doszła opcja „Animuj liczniki” — liczby odliczają od zera, gdy licznik pojawi się na ekranie. ([#liczniki-animacja-linki](https://github.com/iplweb/bpp/issues/liczniki-animacja-linki))
- Menu górne zwija się do ikony „Menu” (jak na telefonie), gdy jego pozycje nie mieszczą się w jednym wierszu — np. przy dużej czcionce, powiększeniu strony, szerokim kroju z motywu albo wielu pozycjach redaktora. Wcześniej pasek zawijał się do dwóch, a nawet trzech wierszy, dopóki okno nie zwęziło się do szerokości telefonu. Po poszerzeniu okna menu samo wraca na pasek.

  Szerokie, wielokolumnowe podmenu („ewaluacja”, „integracje”, „redagowanie”) otwiera się wyśrodkowane pod swoją pozycją (przy krawędzi okna — dosunięte do niej), a nie przyklejone lewą albo prawą krawędzią, więc do każdej kolumny jest blisko.

  Otwarcie podmenu zdejmuje fokus z pola formularza, więc okienko menedżera haseł (np. Bitwarden), które przeglądarka rysuje nad całą stroną, chowa się i nie zasłania podmenu. ([#menu-zwijanie](https://github.com/iplweb/bpp/issues/menu-zwijanie))
- Połączenie z Redisem może być chronione hasłem: zmienna ``DJANGO_BPP_REDIS_PASSWORD`` trafia do kolejki Celery, cache, sesji, kanałów websocket i cacheops. Bez niej BPP łączy się z Redisem tak jak dotąd, bez hasła. ([#redis-haslo](https://github.com/iplweb/bpp/issues/redis-haslo))
- W zbyt starej przeglądarce (sprzed ok. 2020 roku: Chrome/Edge 86, Firefox 78, Safari 14) na górze strony pojawia się komunikat, że część funkcji nie zadziała i warto przeglądarkę zaktualizować. Błędy z takich przeglądarek nie są już zgłaszane do systemu monitorowania błędów. ([#stara-przegladarka](https://github.com/iplweb/bpp/issues/stara-przegladarka))
- Strona autora: zamiast dwóch osobnych przycisków „Otwórz do edycji” i „Edytuj profil autora (biogram etc.)” jest jeden przycisk „Edycja danych autora” (moduł redagowania). Superużytkownik ma przy nim strzałkę z menu „Edycja profilu autora (jako administrator)”. Menu działa myszą, dotykiem i klawiaturą. ([#strona-autora-przycisk-edycji](https://github.com/iplweb/bpp/issues/strona-autora-przycisk-edycji))
- „Wzbogać z PBN / z CrossRef” (formularz rekordu, menu „🧩 Wzbogać”): tabela autorów ma kolumnę „Akcja”. Przy autorze, którego brakuje w BPP, jest przycisk „➕ Dodaj” (otwiera krok „Autorzy” importera z tą jedną osobą; przy kilku brakujących nad tabelą i pod nią jest też „➕ Dodaj wszystkich brakujących”). Autorów, którzy są w rekordzie BPP, a nie ma ich w źródle („tylko w BPP”), można zaznaczyć i usunąć przyciskiem „🗑️ Usuń zaznaczonych autorów z rekordu” nad tabelą albo pod nią („☑️ Zaznacz wszystkich nadmiarowych” zaznacza ich naraz; przycisk usuwania jest nieaktywny, dopóki nikogo nie zaznaczono; z potwierdzeniem). Usunięcie trafia do historii rekordu i stamtąd można je cofnąć. Komunikaty o dodawaniu i usuwaniu autorów pojawiają się nad tabelą autorów, a nie na górze strony. W nagłówkach tabeli porównania są przyciski „🔗 Otwórz w PBN” (z CrossRef: „🔗 Otwórz stronę DOI”) i „🔗 Otwórz w BPP”. ([#wzbogac-usun-nadmiarowych-autorow](https://github.com/iplweb/bpp/issues/wzbogac-usun-nadmiarowych-autorow))
- Formularze edycji wydawnictw ciągłych i zwartych, patentów oraz prac doktorskich i habilitacyjnych w module redagowania są podzielone na zakładki (Opis, Autorzy, Punktacja i ewaluacja, Identyfikatory i linki, Tytuły i streszczenia, Granty i nagrody, Repozytorium, Adnotacje), zamiast jednej bardzo długiej strony; „Odpowiednik w PBN” jest pierwszym polem zakładki „Punktacja i ewaluacja”, sekcja „Ekstra informacje” nazywa się teraz „Identyfikatory i adresy WWW”, a w pracy doktorskiej autor, jego jednostka i promotor mają własną zakładkę „Autorzy”; sekcje w zakładkach są rozwinięte, a zakładka z błędem otwiera się sama i ma znak „!”. Kto woli dawny wygląd, przestawi go w swoim profilu (konto → mój profil → „Wygląd formularzy edycji publikacji” → „Wszystkie sekcje na jednej stronie”); domyślny wygląd dla całej uczelni ustawia administrator w ustawieniach uczelni (zakładka „Redakcja”, „Opcje edycji”). ([#zakladki-formularzy-publikacji](https://github.com/iplweb/bpp/issues/zakladki-formularzy-publikacji))
- Nowa funkcja **„uzgodnij z PBN”** (menu „PBN” → „uzgodnij z PBN”, dla osób z grupy „wprowadzanie danych”) — raport różnic między pracami na profilu instytucji w PBN a rekordami w BPP. Strona prowadzi przez trzy kroki, jeden pod drugim: 1. wybór lat (np. od ``2026`` do ``2026``), 2. „Pobierz dane z PBN” dla tych lat (z datą ostatniego pobrania i postępem w tym samym miejscu; lista prac z profilu instytucji jest pobierana za każdym razem), 3. „Pokaż różnice” — raport różnic między PBN a BPP, bez żadnych zmian w BPP ani w PBN. Kolejny krok jest dostępny dopiero po poprzednim. Operacje działają w tle, pokazują postęp, można je anulować, a ich wynik zostaje na liście „Ostatnie przebiegi”.

  Z kiedy są dane: uzgadnianie samo nie pobiera danych z PBN — pracuje na tych, które pobrano przyciskiem „Pobierz dane z PBN” (profil instytucji, aktualne dane prac z wybranych lat — także tych pobranych wcześniej — i oświadczenia z dyscyplinami). Krok „Dane z PBN” podaje datę pobrania każdego z tych trzech źródeł, np. „pobrane wczoraj, 22.11.2026 14:10”; te same daty są w raporcie przebiegu i w pliku XLSX. Gdy dane są starsze niż 24 godziny, krok ostrzega i wskazuje, żeby je odświeżyć — policzyć różnice nadal można. Gdy danych nie ma (albo nie obejmują wybranych lat), zamiast pustego raportu pojawia się komunikat, dla jakich lat trzeba je pobrać.

  Co system robi sam: tworzy w BPP rekordy prac, które są na profilu instytucji w PBN, a których w BPP nie ma — z wersji przypiętej na profilu instytucji, a nie z wersji, którą ktoś mógł później zmienić w repozytorium PBN; nowo utworzonym rekordom od razu przypisuje dyscypliny autorów z oświadczeń złożonych na profilu instytucji w PBN — ale tylko wtedy, gdy autor ma tę dyscyplinę przypisaną w BPP na rok pracy; w przeciwnym razie autor zostaje bez dyscypliny, a raport podaje powód (np. „Brak oświadczenia tej osoby na profilu instytucji w PBN” albo „Autor nie ma w BPP przypisanej dyscypliny … na rok …”); jeśli praca jest już w BPP bez identyfikatora PBN i zgadza się DOI (albo ISBN książki), wiąże istniejący rekord z pracą w PBN zamiast tworzyć duplikat.

  Czego system NIE robi: nie zmienia i nie kasuje istniejących rekordów BPP (ręczne poprawki redaktora zostają), nie zmienia autorów, dyscyplin ani oświadczeń w istniejących rekordach (różnice dyscyplin między rekordem a oświadczeniami w PBN pokazuje w raporcie jako „Dyscyplina (autor)”), nie dopisuje sam autorowi dyscypliny na dany rok, niczego nie wysyła do PBN, nie przywraca rekordów z kosza i nie importuje prac spoza profilu instytucji. Nie tworzy też rekordu, gdy w BPP jest tylko podobny rekord bez zgodnego DOI/ISBN, gdy praca w PBN nie ma autorów ani redaktorów albo gdy po imporcie liczba autorów i redaktorów nie zgadzałaby się z PBN — takie prace trafiają do raportu z podanym powodem.

  Jak czytać raport: „Jest w PBN, nie ma w BPP” to prace z profilu instytucji bez rekordu w BPP (z dyscyplinami z oświadczeń w PBN), „Jest w PBN i w BPP (ten sam DOI lub ISBN), ale rekord BPP nie jest powiązany z PBN” — rekordy do powiązania. Pozostałe sekcje to lista spraw dla redaktora. W sekcji „Praca jest po obu stronach, dane się różnią” każda różnica jest w osobnym wierszu tabelki „pole | w BPP | w PBN” (tytuł, rok, DOI, ISBN, adres WWW, liczba autorów i redaktorów, dyscyplina autora względem oświadczenia), w długich tekstach podświetlone są tylko różniące się słowa, a pusta wartość jest nazwana słowami (np. „brak oświadczenia w PBN”); w pliku XLSX te wiersze są w arkuszu „Różnice”. Rekordy BPP bez powiązania z PBN są podzielone na cztery grupy: „prawdopodobny duplikat rekordu powiązanego z PBN” (pokazane oba rekordy i kryterium dopasowania, z odnośnikiem do deduplikatora publikacji — nic nie jest scalane automatycznie), „praca jest w PBN, ale nie jest powiązana z rekordem” (z identyfikatorem PBN, informacją, czy praca jest na profilu instytucji, i propozycją powiązania — bez automatu), „nie ma go w PBN (kandydat do wysłania)” (z historią wysyłki z BPP: nigdy nie wysyłany albo wysyłka nieudana z datą i powodem) oraz „nie da się sprawdzić automatycznie (brak DOI/ISBN)”. Żeby to ustalić, „Pobierz dane z PBN” pyta PBN o prace po DOI (książki także po ISBN) — raz na identyfikator, a świeże wyniki nie są pobierane ponownie. Rekordy powiązane z pracą spoza profilu są rozdzielone na „na profilu innej uczelni tej instalacji” (ze skrótem uczelni) i „na żadnym znanym profilu”. Pobieranie pokazuje licznik postępu,. Raport można pobrać jako plik XLSX. „Import z PBN” (narzędzie administratora do pierwszego zasilenia pustej bazy) i „pobieranie danych z PBN” (dane dla deduplikatorów i komparatorów) działają jak dotąd — nie służą do synchronizacji prac i uzgadnianie z nich nie korzysta. Administrator może uruchomić uzgadnianie poleceniem ``pbn_uzgodnij`` (``--pobierz`` pobiera najpierw dane z PBN, ``--dry-run`` to podgląd); bez ``--pobierz`` polecenie pracuje na danych pobranych wcześniej i wypisuje, z kiedy są. ([#fd477](https://github.com/iplweb/bpp/issues/fd477))
- „Import z PBN” (menu „PBN” → „Import z PBN”, krok importu publikacji) tworzy teraz rekordy z **wersji przypiętej na profilu instytucji** w PBN, a nie z wersji bieżącej w repozytorium PBN. Dotąd, jeśli ktoś spoza uczelni zmienił pracę w repozytorium PBN (tytuł, autorów, strony), do BPP trafiały jego dane zamiast wersji zatwierdzonej przez uczelnię.

  Jeśli profil instytucji nie wskazuje wersji albo wskazanej wersji nie ma w pobranych danych, import bierze — jak dotąd — wersję bieżącą i zapisuje w logu sesji importu ostrzeżenie „Prace z profilu instytucji: … wzięto z wersji przypiętej na profilu, … z wersji bieżącej” z listą identyfikatorów takich prac, żeby można je było sprawdzić. Prace spoza profilu instytucji (np. książki nadrzędne rozdziałów) importują się bez zmian, z wersji bieżącej. Zmiana dotyczy tylko rekordów tworzonych od teraz — rekordów już zaimportowanych import nie zmienia. Import pojedynczej pracy importerem publikacji działa jak dotąd. ([#fd511](https://github.com/iplweb/bpp/issues/fd511))
- Nowy moduł „POL-on API”: BPP łączy się z API POL-on 2 (OPI), pobiera dane instytucji (pracownicy ze szczegółami — zatrudnienia, warunki zatrudnienia, oświadczenia o dyscyplinach i o liczbie N, stopnie i tytuły, funkcje, nieobecności — oraz projekty, patenty, osiągnięcia artystyczne i struktura uczelni) i wykorzystuje je w dwóch importach z podglądem zmian przed zapisem (górne menu „integracje” → „POL-on”, tylko superużytkownik; pobrane dane ogląda się w panelu redagowania, menu „POL-on API”, na osobnych listach pracowników, projektów, patentów, osiągnięć artystycznych i jednostek, z wyszukiwaniem DjangoQL). Do POL-on **każdy użytkownik BPP loguje się sam**, własnym kontem MCL z kodem OTP (strona „POL-on”: przed połączeniem zaczyna się od logowania, po połączeniu pokazuje jedną linijkę stanu, pasek postępu pobierania odświeżany na bieżąco i importy; stany: „Połączono z POL-on …”, „zaloguj się ponownie”); pobieranie, które zleca, idzie jego tokenem. Do wyboru są tylko instytucje POL-on odpowiadające uczelni w BPP (identyfikator POL-on z PBN, a gdy PBN go nie zna — nazwa uczelni), więc z konta z rolami w kilku uczelniach nie da się pobrać danych innej instytucji. Uczelnię paruje się z jedną instytucją POL-on przy pierwszym połączeniu (parę widać i usuwa się na stronie uczelni w panelu redagowania, zakładka „POL-on”) — wybór innej instytucji przez kolejnego użytkownika blokuje pobieranie z ostrzeżeniem. Pobrane rekordy mają **historię zmian**: nowa wersja powstaje tylko wtedy, gdy dane rekordu z POL-on faktycznie się zmieniły (z numerem pobrania i nazwiskiem użytkownika), a wersje można porównywać. **Import dyscyplin** robi to samo co import z pliku XLSX z POL-on — dyscypliny i subdyscypliny autorów, udziały procentowe, wymiar etatu, rodzaj autora N/B/Z — tylko bez pliku, na tych samych ekranach („integracje → import dyscyplin z POL-on”). **Import autorów** dopasowuje pracowników POL-on do autorów i uzupełnia puste pola: nowe pole autora „Identyfikator pracownika w POL-on”, ORCID, tytuł oraz grupę pracowniczą, wymiar etatu, stanowisko i funkcję w bieżącym zatrudnieniu; niczego wpisanego ręcznie nie nadpisuje i nie tworzy nowych autorów. BPP zapisuje wyłącznie zaszyfrowany token odświeżania każdego użytkownika (bez hasła), odświeża go pod blokadą (MCL unieważnia sesję przy ponownym użyciu starego tokena), pozwala na jedno pobieranie naraz dla uczelni, a z danych usuwa numery PESEL i dokumentów tożsamości. Komunikację z API obsługuje pakiet ``polon2-client`` (https://github.com/iplweb/polon2-client). Pobieranie wysyła do POL-on do 8 zapytań naraz i zwalnia, gdy POL-on odpowiada „przeciążony” (HTTP 429/503); pobieranie bez postępu przez 5 minut zostaje przerwane automatycznie, można je też anulować przyciskiem. Strukturę uczelni POL-on udostępnia tylko kontu z rolą w module „Instytucje” — bez niej pobieranie struktury kończy się czytelnym komunikatem. Import autorów dopasowuje grupę pracowniczą z POL-on także do słownika z kodami („Pracownik badawczo-dydaktyczny” → „bd”), a brakujące pozycje słowników (wymiar etatu, stanowisko, funkcja, grupa) przy zapisie dopisuje — tak jak import pracowników z pliku; podgląd oznacza je „nowa pozycja słownika”, a stanowisko „Inne” pomija. Import dyscyplin z POL-on pozwala wybrać tylko lata, za które POL-on ma dane: najwyżej bieżący (dla przyszłego zapisałby dzisiejszy stan pod przyszły rok) i nie wcześniej niż najstarsze pobrane oświadczenie (dla wcześniejszych nie utworzyłby wpisów, a usunąłby istniejące w BPP), a „Aktualizuj tytuły” w imporcie autorów jest domyślnie zaznaczone. Tabele wyników mają wspólne nagłówki nad kolumnami ze źródła („POL-on” albo „XLSX z POL-on”) i z BPP. W trakcie pobierania pasek „Ogółem” i paski rodzajów danych są w jednej tabeli i kończą się w jednej linii. Kod OTP przy logowaniu do POL-on jest opcjonalny — logowanie dwuetapowe w MCL OPI nie jest obowiązkowe, więc konta bez niego też mogą się połączyć. Gdy uczelnia jest sparowana z inną instytucją albo innym środowiskiem POL-on (np. demo zamiast produkcji), użytkownik z uprawnieniem do zmiany „Uczelni w POL-on” dostaje ekran przepięcia: widzi obie instytucje i liczbę pobranych rekordów do usunięcia, a po potwierdzeniu uczelnia zostaje przepięta, a pobrane dane usunięte. Lista zmian importu autorów jest szeroka, stronicowana (25–250 wierszy) i daje się pobrać jako XLSX z bieżącymi filtrami. Projekty, patenty i osiągnięcia na razie są tylko pobierane do podglądu. Nowy ekran **POL-on → Struktura uczelni**: jednostki organizacyjne pobrane z POL-on zestawione z jednostkami BPP (powiązane, o tej samej nazwie, tylko w POL-on, tylko w BPP) wraz z różnicami nazwy, jednostki nadrzędnej i aktywności. Po podglądzie i potwierdzeniu można powiązać jednostkę BPP z jednostką POL-on (nowe pole *UUID jednostki w POL-on*) albo dopisać do BPP jednostki, których brakuje; każda zmiana trafia do historii jednostki. Ekran wymaga pobrania struktury z POL-on, a do tego konto w POL-on potrzebuje roli w module „Instytucje”. ([#fd695](https://github.com/iplweb/bpp/issues/fd695))
- Osiągnięcia artystyczne. BPP przechowuje teraz osiągnięcia artystyczne pracowników (filmy, spektakle, koncerty, nagrania, wystawy, dzieła plastyczne, realizacje konserwatorskie) opisane polami formularza POL-on: dyscyplina, rodzaj i typ osiągnięcia ze słownika POL-on, tytuł, rok i kraj realizacji oraz pierwszego upublicznienia, charakterystyka, zasięg, wydawca, autorzy (pracownik / doktorant, dyscyplina autora), nagrody i wyróżnienia oraz prestiżowe kolekcje i miejsca o szczególnym znaczeniu dla kultury. Do każdego osiągnięcia można dodać kilka linków do materiałów dodatkowych, np. do rekordu w repozytorium eRIKA (pełny adres albo sam handle). Redaktor wpisuje osiągnięcia w module redagowania (**Wprowadzanie danych → Osiągnięcia artystyczne**). Pracownik może zgłosić osiągnięcie sam — formularzem **Zgłoś osiągnięcie artystyczne** (przycisk na stronie głównej i menu **konto**; włącza go administrator opcją ``Pokazuj opcję 'Zgłoś osiągnięcie artystyczne'`` w ustawieniach uczelni, domyślnie wyłączoną). Zgłoszenie czeka na akceptację redaktora, który może je przyjąć, zwrócić do poprawy albo odrzucić; zgłaszający dostaje o tym e-mail, a swoje zgłoszenia widzi w **konto → moje osiągnięcia artystyczne**. Przyjęte osiągnięcia pokazują się w nowej sekcji **„Osiągnięcia artystyczne”** w profilu autora (tylko te oznaczone jako widoczne publicznie) i pod raportem autora, także w plikach MS Word i XLSX. Osiągnięcia artystyczne nie są wysyłane do POL-on ani do PBN i nie wchodzą do ewaluacji naukowej. Słowniki rodzajów i typów, zasięgów i krajów pochodzą z publicznych słowników POL-on; redaktor może dopisywać własne rodzaje i typy. ([#fd697](https://github.com/iplweb/bpp/issues/fd697))
- Logo uczelni, grafika w tle i ikona strony (favicon) ustawia się teraz w danych uczelni, a nie w konfiguratorze wyglądu. Dotąd konfigurator trzymał obrazki w ustawieniach motywu i wysyłał je przy każdym „Zastosuj”, „Zapisz” i przymiarce — duże żądania (np. 150 KB z logo SVG) mogły zostać zablokowane przez zaporę serwera i kończyły się błędem sieci. Teraz żądania konfiguratora nie wiozą żadnych obrazków: w kroku „Szczegóły” są tylko przełączniki „Logo uczelni na pasku menu” i „Grafika w tle stron”, miniatury i odnośniki do edycji uczelni (sekcja „Ikona strony (favicon)” ma podgląd i odnośnik). Pliki ustawia się w Redagowanie → Struktura → Uczelnia: ikonę w polu „Ikona ulubionych (favicon)” (działa od razu, bez „Zastosuj”), a na zakładce „Wygląd”, w sekcji „Logo i nawigacja”, logo i grafikę w tle („Grafika w tle stron”; strona pobiera ją jako osobny plik zamiast wkompilowanej w CSS). Na pasku menu jest „Logo wektorowe (SVG)”, a bez niego „Logo na stronę WWW”; można wybrać kadr (myszą, suwakami albo przyciskiem „Obetnij puste marginesy”; SVG zostaje wektorowy — zawężany jest jego obszar widoku), usunąć białe tło, wybrać kształt (zaokrąglone rogi, koło) oraz wygląd na ciemnym pasku i w trybie ciemnym (biała sylwetka albo odwrócone kolory), z podglądem na jasnym i ciemnym pasku. Osobne „Logo na ciemny pasek menu” ma takie same ustawienia (kadr, usuwanie białego tła, kształt) i własny podgląd. Logo i grafikę w tle zapisane dotąd w zastosowanym motywie aktualizacja przenosi do danych uczelni, o ile uczelnia nie miała tam własnych plików.

  Przy polu „Grafika w tle stron” w danych uczelni jest podgląd na uproszczonej makiecie strony (pasek menu z logo uczelni, nagłówek, kafle, treść, stopka), w wersji jasnej i w trybie ciemnym: nowy plik widać od razu po wybraniu, przed zapisem, z położeniem, wielkością i widocznością z zastosowanego motywu. Konfigurator wyglądu otwarty w innej karcie sam odświeża miniatury logo, grafiki w tle i ikony oraz podgląd stron po zapisaniu uczelni i po powrocie na swoją kartę, bez przeładowania strony; jest też przycisk „Odśwież obrazki z danych uczelni”. ([#fd746](https://github.com/iplweb/bpp/issues/fd746))
- Zapisany import można cofnąć przyciskiem „Cofnij ten import” — dotyczy importu dyscyplin (z pliku XLSX i z API POL-on), nieobecności (z pliku i z API) oraz importu autorów z API POL-on. Ekran potwierdzenia pokazuje dla każdej zmiany, co jest w BPP teraz i co będzie po cofnięciu (wpis utworzony przez import zostanie usunięty, usunięty — odtworzony, zmienione pola wrócą do poprzednich wartości). Zmiany zrobione po imporcie ręcznie albo innym importem nie są nadpisywane: takie rekordy są oznaczone jako konflikt i pominięte. Cofnięcie trafia do historii zmian autora. ([#fd695-cofanie-importu](https://github.com/iplweb/bpp/issues/fd695-cofanie-importu))
- Import nieobecności z API POL-on (menu „integracje” → „import nieobecności” albo przycisk na stronie „POL-on”): liczba dni nieobecności pracowników w instytucji uczelni w kolejnych latach trafia do absencji autorów w BPP bez wgrywania pliku XLSX — z podglądem zmian i osobnym zapisem, na tych samych ekranach co import nieobecności z pliku XLS. Lista wyników importu nieobecności (z pliku i z API) ma teraz kolumny „POL-on” (pracownik, rok, dni; przy API także nieobecności w innych instytucjach — tylko do wglądu, nie są importowane) i „BPP” (autor, liczba dni w BPP przed importem), przełącznik „Pokaż tylko zmiany” i liczniki zmian na wyniku importu. Import nieobecności z pliku XLS dopasowuje autorów tak samo jak import dyscyplin (także po identyfikatorze PBN, drugim imieniu i tytule). W menu „integracje” kolumna POL-on ma nowy układ: najpierw operacje na API POL-on, po kresce pobrane rekordy, a pod nagłówkiem „Import POL-on XLSX (przestarzałe)” importy z plików XLSX; „import absencji” nazywa się teraz „import nieobecności z pliku XLS”. ([#fd695-nieobecnosci](https://github.com/iplweb/bpp/issues/fd695-nieobecnosci))


## bpp 202612.1432 (2026-12-19)

### Naprawione

- Tuż po uruchomieniu serwera (np. po aktualizacji systemu albo restarcie) pierwsze jednoczesne wejścia na stronę mogły kończyć się błędem 500, mimo że Redis już działał: wątki świeżo uruchomionego procesu zrywały sobie nawzajem połączenia z pamięcią podręczną. Połączenie z pamięcią podręczną jest teraz przygotowywane przy starcie procesu. ([#cacheops-start-workera](https://github.com/iplweb/bpp/issues/cacheops-start-workera))
- Importer publikacji pobiera dane z sieci bezpieczniej. Adres strony z odwrotnym ukośnikiem (`\`) mógł skierować pobieranie do innego serwera niż sprawdzony, w tym do serwera w sieci wewnętrznej; teraz taki adres jest odrzucany, a połączenie idzie wyłącznie do sprawdzonego serwera. Odrzucane są też adresy z nazwą użytkownika lub hasłem, z adresem IP zamiast nazwy serwera i serwery dostępne tylko przez IPv6. Zapytania do CrossRef, DataCite, PubMed, EPO, PBN, GROBID i repozytorium DSpace uczelni mają limit rozmiaru odpowiedzi i czasu, nie korzystają z proxy ze zmiennych środowiskowych, a DOI i PBN UID są sprawdzane przed wstawieniem do adresu. Strona albo plik BibTeX spreparowane tak, by importer liczył je bardzo długo (zagnieżdżone streszczenia, długie ciągi spacji, głęboko zagnieżdżone klamry lub JSON), nie blokują już pracy serwera. ([#importer-utwardzenie-sieci](https://github.com/iplweb/bpp/issues/importer-utwardzenie-sieci))
- Konfigurator wyglądu: komunikaty (np. „Motyw zbudowano w wersji BPP …, kliknij …”, „Nowa ikona zapisze się po kliknięciu …”, opis pola ikony karty) odsyłały do przycisku „Zastosuj dla wszystkich”, którego w konfiguratorze nie ma — przycisk nazywa się „Zastosuj”. Teraz komunikaty podają właściwą nazwę. ([#konfigurator-zastosuj-komunikaty](https://github.com/iplweb/bpp/issues/konfigurator-zastosuj-komunikaty))
- W wąskim oknie przeglądarki obsługiwanym myszą (bez ekranu dotykowego) kliknięcie w pozycję menu z podmenu, np. „przeglądaj” albo „zaloguj”, nic nie rozwijało. Teraz rozwija, a drugie kliknięcie zwija. Na telefonach dotykowych i na szerokim ekranie działało i działa jak dotąd. ([#mobile-menu-mysz](https://github.com/iplweb/bpp/issues/mobile-menu-mysz))
- Streszczenia z CrossRef przy wzbogacaniu rekordu. Wcześniej streszczenie pobrane z CrossRef trafiało do PBN razem ze znacznikami w rodzaju ``<jats:title>Abstract</jats:title> <jats:p>…</jats:p>``, a przycisk „Skopiuj wartość do rekordu” w porównaniu z CrossRef zapisywał je bez języka. Przy „Wzbogać z PBN” takie streszczenie pojawiało się jako osobny wiersz „Streszczenie — brak w źródle” obok „Streszczenie (angielski) — brak w BPP”, a przeniesienie dokładało drugie streszczenie, więc stare trzeba było usuwać ręcznie w formularzu rekordu. Teraz przy wysyłce do PBN znaczniki JATS są usuwane (zostaje czysty tekst, bez nagłówka „Abstract”; nagłówki części streszczenia strukturalnego, np. „Background”, zostają), a w BPP streszczenie zostaje takie, jak w CrossRef — porównanie z CrossRef nie pokazuje więc różnic. Streszczenia bez znaczników JATS (np. pobrane z PBN) są wysyłane bez zmian. Na ekranie „Wzbogać z …” znaczniki nie mają znaczenia przy porównaniu tekstu, a streszczenie rekordu bez określonego języka jest odpowiednikiem streszczenia ze źródła: gdy tekst jest ten sam, wiersz jest „zgodny”, ale ma pole wyboru — przeniesienie ustawia mu język, tekst się nie zmienia; gdy tekst jest inny, ale napisany w tym samym języku, wiersz jest „różne”, a przeniesienie zastępuje stare streszczenie wersją ze źródła z językiem, zamiast dokładać drugie. Streszczenia z określonym językiem i streszczenia bez języka w innym języku (np. polskie, gdy PBN ma angielskie) zostają, a przeniesienie dodaje nowe obok; tak samo bardzo krótkie streszczenia bez języka (poniżej ok. 100 znaków), których języka nie da się wiarygodnie rozpoznać. Przy „Wzbogać z CrossRef” odpowiednik streszczenia szukany jest w języku wykrytym z treści, także gdy rekord ma już kilka streszczeń. Jeśli rekord zmieni się między podglądem a zatwierdzeniem tak, że przeniesienie zastąpiłoby inne streszczenie niż pokazane, pole jest pomijane. Indeks górny jest przy wysyłce do PBN zapisywany znakami w indeksie górnym (``10<jats:sup>3</jats:sup>`` → „10³”, nie „103”), a nagłówek „Abstract” jest usuwany także wtedy, gdy stoi w sekcji albo jest pogrubiony. Potęgi i ułamki we wzorach MathML są zapisywane tak samo („10³”, „1/2”), a wersja TeX wzoru nie jest dublowana. Streszczenie bez języka jest zastępowane tylko wtedy, gdy tekst ze źródła jest do niego bardzo podobny (np. ta sama praca z CrossRef i z PBN) — krótki opis, inne streszczenie albo streszczenie dwujęzyczne zostają, a przeniesienie dodaje nowe obok; z kilku streszczeń bez języka wybierane jest najbardziej podobne. Pole „ustaw język” nie pojawia się, gdy treść jest wyraźnie w innym języku niż podany przez PBN. Przy porównaniu streszczeń granice akapitów nie mają znaczenia (odstępy w treści — tak), a streszczenia o identycznym tekście łączą się w pary przed parowaniem po języku. Język wykryty z treści dopasowywany jest ściśle po kodzie (wcześniej np. rumuński mógł zostać uznany za rosyjski). Streszczenie ze źródła puste po usunięciu znaczników nie jest pokazywane i niczego nie zastępuje. Kolumna „Rekord w BPP” pokazuje tekst z rekordu także w wierszu zgodnym. Strzałka „← ustaw” w komparatorze publikacji PBN nie zastępuje streszczenia bez języka — informuje, że można to zrobić na ekranie „Wzbogać z PBN”. Przy wysyłce do PBN streszczenie puste po usunięciu znaczników jest pomijane, a streszczenie w języku bez odpowiednika w PBN jest wysyłane z językiem publikacji. Język wykrywany jest z całej treści — pojedyncze polskie słowo (np. „Kraków”) w angielskim streszczeniu nie czyni go polskim. Przycisk „Zaznacz wszystkie różnice” nie zaznacza takich pól ustawiających sam język, a komparator publikacji PBN nie pokazuje ich jako różnic i nie przenosi ich strzałką „ustaw jak w PBN”. ([#fd739](https://github.com/iplweb/bpp/issues/fd739))
- Wysyłka artykułu do PBN wypełnia teraz w PBN „Numer czasopisma” w sekcji „Źródło”. Wcześniej BPP przekazywał numer zeszytu tylko jako zwykłe pole rekordu, więc w PBN przy „Numer czasopisma” zostawał przycisk „DODAJ” i redaktor musiał uzupełniać numer ręcznie. Teraz, gdy praca ma wypełnione pole „Nr zeszytu”, BPP wysyła w sekcji „Źródło” numer, tom i rok. Numeru odczytanego z pola „Informacje” BPP tu nie bierze, bo ten odczyt bywa niecelny (np. z „2023 vol. 12 100234” wychodzi numer artykułu) i założyłby w PBN zły zeszyt; numer z „Informacji” idzie do PBN jak dotąd tylko jako zwykłe pole rekordu. Artykuły bez numeru zeszytu (np. z czasopism publikujących w trybie ciągłym, z samym tomem i numerem artykułu) wysyłają się bez zmian: tom trafia do PBN jak dotąd, a „Numer czasopisma” zostaje pusty. Prace już wysłane trzeba wysłać ponownie, żeby PBN uzupełnił „Numer czasopisma”.

  Numer artykułu wpisany w polu „Szczegóły” (np. ``e01726178``, tak wpisuje go importer publikacji z Crossrefu) trafia teraz do PBN jako „Strony od–do” w całości. Wcześniej BPP gubił literę na początku i wysyłał ``01726178``. Ta sama wartość trafia do eksportu RIS. Przycisk „Uzupełnij strony, tom, nr zeszytu” w formularzu pracy nie wpisuje natomiast numeru artykułu do pola „Strony” (wcześniej wpisywał tam same cyfry), bo to nie są strony — pole zostaje puste. Za numer artykułu BPP uznaje tylko pojedynczą wartość „e” + cyfry. Zakresy stron z literami (np. ``e79-e82``, ``S12-S19``) idą teraz do PBN w całości (wcześniej BPP wysyłał tylko ``79`` czy ``12``), a przycisk „Uzupełnij” wpisuje je do pola „Strony”. Zapisy stron typu ``s. 12-15``, ``s12`` lub ``123-130`` działają jak dotąd. Prace już wysłane trzeba wysłać ponownie, żeby poprawić strony w PBN.

  Numer zeszytu „0” nie jest już wpisywany ani wysyłany. Crossref oznacza nim artykuły publikowane w trybie ciągłym (bez zeszytów), a importer publikacji, import z PBN, przycisk „Uzupełnij strony, tom, nr zeszytu” i polecenie ``ustaw_tom_strony_zeszyt`` przepisywały go do pola „Nr zeszytu”. Teraz to pole zostaje puste, a w pracach, które już mają „0”, BPP nie wysyła go do PBN: nie trafia ani do numeru zeszytu, ani do „Numer czasopisma”. Takie „0” w istniejących pracach można też po prostu skasować.

  Praca z numerem zeszytu „0” nie ma już „nr 0” w opisie bibliograficznym, w metadanych cytowań (Google Scholar) i w eksporcie RIS. Na stronie publikacji przy źródle pojawia się dopisek „(publikacja w trybie ciągłym)”, a w formularzu edycji wydawnictwa ciągłego pod polem „Nr zeszytu” — podpowiedź, że „0” oznacza zwykle tryb ciągły i pole można zostawić puste. Opis bibliograficzny pracy, która już ma „0”, odświeży się po jej zapisaniu. ([#fd742](https://github.com/iplweb/bpp/issues/fd742))
- Import wielu DOI i Import wielu prac (BibTeX): kliknięcie „Pomiń” albo „Przywróć” na liście paczki (ekrany „Import wielu DOI — paczka nr …” i „Import wielu prac”) nie przewija już strony na samą górę. Wcześniej każde kliknięcie przeładowywało całą stronę i przy dłuższej liście trzeba było za każdym razem przewijać z powrotem do miejsca, w którym się skończyło. Teraz zmienia się tylko status danego wiersza (przycisk „Przywróć” albo „Pomiń”) i licznik „(+N pominiętych)” w nagłówku, a widok zostaje tam, gdzie był — następna praca na liście jest tuż pod spodem. Szybkie podwójne kliknięcie nie cofa już pominięcia. ([#fd743](https://github.com/iplweb/bpp/issues/fd743))
- Komparator publikacji PBN: strzałka „← ustaw” zapisuje teraz dokładnie to, co
  widać w tabeli różnic. Wcześniej tabela pokazywała stan z ostatniego
  przeliczenia porównania, a strzałka brała wartości z aktualnego rekordu
  i z wersji publikacji wybieranej domyślnie w „Wzbogać z PBN” (np. przypiętej
  na profilu instytucji) — mogła więc nadpisać ręczną poprawkę zrobioną po
  przeliczeniu albo zapisać wartość z innej wersji niż pokazana. Teraz strzałka
  zapisuje wartość z tej samej (bieżącej) wersji z PBN, którą porównano, a gdy
  rekord albo lokalna kopia PBN zmieniły się od przeliczenia, lista nie pokazuje
  już nieaktualnych wartości tej pracy — zamiast tabeli różnic jest napis
  „Rekord zmieniony po przeliczeniu, sprawdź porównanie.”. Strzałka przy różnicy pola o kilku wierszach
  przenosi już tylko ten wiersz: np. strzałka przy ISSN ustawia sam ISSN,
  a e-ISSN ma własną strzałkę (dotąd przenosiła oba, z dopiskiem „Strzałka
  ustawi: …”, który zniknął). Zapis nadal idzie przez „Wzbogać z PBN” — z tymi
  samymi uprawnieniami i wpisem w historii rekordu. Po kliknięciu strzałki
  kolumna „Wartość w BPP” pokazuje przekreśloną wartość sprzed zmiany i obok
  nową (dotąd przekreślona była sama stara wartość, co wyglądało jak usunięcie),
  a znak „✓ ustawiono” mieści się w swojej kolumnie. Kliknięcie strzałki na
  liście otwartej przed aktualizacją systemu niczego nie zmienia — pojawia się
  prośba o odświeżenie strony.
  Nowość: gdy zwykłe pole (np. e-ISSN, DOI, strony, adres WWW) jest puste w PBN,
  a wypełnione w BPP, zamiast strzałki jest przycisk „usuń w BPP” — czyści pole
  w rekordzie (z wpisem w historii rekordu), a przy różnicy zostaje
  „✓ usunięto”. Dotąd przy takiej różnicy był mylący komunikat „Różni się tylko
  zapis…”. Słowa kluczowe, streszczenia i pola słownikowe (np. język) nadal
  usuwa się w rekordzie; wtedy przy różnicy jest „W PBN to pole jest puste.
  Jeżeli wartości ma nie być, usuń ją ręcznie.”. ([#fd744](https://github.com/iplweb/bpp/issues/fd744))
- Lista „Sesje importu” w importerze publikacji (przycisk „Importy w toku / ostatnie”) mieści się w oknie przeglądarki. Wcześniej przy węższym oknie, większym tekście albo szerszej czcionce wybranej w konfiguratorze wyglądu tabela wychodziła poza prawą krawędź ekranu i kolumny „Zmodyfikował” oraz przycisk „Kontynuuj” były ucięte. Teraz tabela, która się nie mieści, przewija się w poziomie we własnym obszarze (wybór liczby pozycji i stronicowanie zostają na swoim miejscu), a długie identyfikatory — DOI czy wpis BibTeX — zawijają się w kolumnie „DOI / Identyfikator” zamiast ją rozpychać. Filtry, sortowanie i zapamiętany widok listy działają jak dotąd. ([#fd635-tabela-importu](https://github.com/iplweb/bpp/issues/fd635-tabela-importu))
- Raporty o niewczytanej paczce skryptów strony trafiają do GlitchTipa pod czytelnym tytułem („Paczka skryptów strony nie zadziałała (brak jQuery)”, „Nie wczytano zasobu strony”) jako osobne błędy, a nie zbiorczo pod zminifikowaną nazwą funkcji „Ft”. Roboty podszywające się pod Chrome na telefonie (wersja ``CriOS/…0.0.0`` albo model telefonu przy obciętej wersji Chrome na Androidzie) nie wysyłają już raportów błędów przeglądarki — to one dawały setki zgłoszeń „brak jQuery” oraz „django/grp/jQuery is not defined” na stronie logowania do panelu. ([#fe38-raportowanie-bledow](https://github.com/iplweb/bpp/issues/fe38-raportowanie-bledow))
- Importer publikacji: kolejne poprawki bezpieczeństwa połączeń. Serwer PBN, EPO albo inny dostawca nie może już przekierować zapytania z tokenem na obcy serwer (token nie wycieknie), a usługi z adresem z ustawień (PBN, GROBID) — przekierować zapytania do innej usługi w sieci wewnętrznej. Wyszukiwarka repozytorium DSpace uczelni łączy się wyłącznie przez HTTPS na porcie 443, sprawdza adres serwera przy każdym zapytaniu i ma twardy limit czasu, także gdy serwer odpowiada bardzo powoli. Limit czasu obejmuje też zawieszony serwer DNS. XML z deklaracją DTD w kodowaniu UTF-16 jest odrzucany tak samo jak w UTF-8. ([#importer-utwardzenie-2](https://github.com/iplweb/bpp/issues/importer-utwardzenie-2))
- Importer publikacji: odporność na spreparowane dane ze źródła. Strona WWW z milionami znaczników HTML nie zajmie już workera na minuty i gigabajty pamięci (limit 5 MB i 200 000 znaczników), praca z ponad 5000 autorów jest odrzucana z komunikatem, a zbyt długie lub błędnego typu pola (tytuł, DOI, ISSN, tom, numer, ORCID autora, wartości z JSON-LD) są przycinane albo pomijane, zamiast kończyć import błędem aplikacji. Odpowiedź CrossRef, która nie jest rekordem pracy, nie trafia do pamięci podręcznej. ([#importer-utwardzenie-3](https://github.com/iplweb/bpp/issues/importer-utwardzenie-3))

### Dokumentacja

- Dokumentacja metod logowania ma instrukcję krok po kroku dla działu IT uczelni: jak zarejestrować aplikację BPP w Microsoft Entra ID (adres zwrotny, sekret, uprawnienia ze zgodą administratora, adres e-mail w tokenie) i co przekazać administratorowi BPP. ([#entra-id-krok-po-kroku](https://github.com/iplweb/bpp/issues/entra-id-krok-po-kroku))
- Dokumentacja deweloperska: jak przed scaleniem sprawdzić poprawkę wysyłki do PBN na serwerze testowym PBN (PBN Alpha) — lokalny BPP z gałęzi, logowanie kodem OTT, wysyłka bez i z oświadczeniami, odczyt wyniku. ([#pbn-alpha-testy](https://github.com/iplweb/bpp/issues/pbn-alpha-testy))

### Usprawnienie

- Przycisk „Dodaj wydawnictwo ciągłe” / „Dodaj wydawnictwo zwarte” nad listą wydawnictw w module redagowania ma z prawej strzałkę ▾. Kliknięcie w napis otwiera pusty formularz, jak dotąd; kliknięcie w strzałkę rozwija menu ze wszystkimi źródłami importera publikacji (te same co kafelki na stronie importera: CrossRef po numerze DOI, PBN, BibTeX i kolejne, na końcu import wielu DOI) i otwiera importer od razu na wybranym źródle. Osobny przycisk „Dodaj z CrossRef API” zniknął — CrossRef jest pierwszą pozycją tego menu. ([#menu-importera-przy-dodaj](https://github.com/iplweb/bpp/issues/menu-importera-przy-dodaj))
- Na telefonie (wąski ekran) przełącznik trybu jasnego/ciemnego i przycisk ułatwień dostępu są teraz po prawej stronie paska, a ikona menu z napisem „Menu” po lewej; dotąd wszystko było ściśnięte z lewej strony. Menu otwiera też stuknięcie w sam napis „Menu”, nie tylko w ikonę z trzema kreskami. Na szerokim ekranie bez zmian. ([#mobile-naglowek-przyciski](https://github.com/iplweb/bpp/issues/mobile-naglowek-przyciski))
- Własny panel „Ułatwienia dostępu” zastąpił widget dostępności UserWay: przycisk z ludzikiem na pasku menu (obok przełącznika ☀ | ☾) i strona z linkiem w stopce. Panel ma tryb jasny/ciemny, wysoki kontrast (AAA, w wersji jasnej i ciemnej, przy każdym motywie), wielkość tekstu do 150%, większe odstępy, czytelną czcionkę, tekst do lewej, podkreślone linki, wyraźne zaznaczenie przy obsłudze klawiaturą i wyłączenie animacji, a na dole link do deklaracji dostępności uczelni. Ustawienia pamięta przeglądarka, bez skryptów z zewnętrznych serwerów. Z konfiguratora wyglądu zniknęły opcje przycisku UserWay. ([#panel-dostepnosci](https://github.com/iplweb/bpp/issues/panel-dostepnosci))
- Angielska wersja publicznej części serwisu. Język przełącza przycisk na pasku górnym, obok przełącznika jasnego/ciemnego trybu (także w menu na telefonie): domyślnie flaga z kodem języka pod nią (na stronie polskiej flaga brytyjska i „EN”, na angielskiej polska i „PL”), więc nie myli się z przełącznikiem trybu ani z ikoną ułatwień dostępu. W konfiguratorze wyglądu (krok „Szczegóły”, sekcja „Przełącznik języka”) można wybrać jeden z dziesięciu wyglądów przełącznika (m.in. sam kod w ramce, globus z kodem, „PL | EN”, nazwa języka słownie, lista rozwijana) oraz flagę języka angielskiego: brytyjską (domyślnie), amerykańską albo pół brytyjską, pół amerykańską. Wybór zapamiętuje przeglądarka odwiedzającego (na rok), a po przełączeniu wraca on na tę samą stronę; bez wyboru strona jest, jak dotąd, po polsku — także dla przeglądarek ustawionych na angielski. W wersji angielskiej system nazywa się „Bibliography of Staff Publications (BPP)”. Po angielsku są: menu górne, stopka, porady na stronie głównej, szybkie wyszukiwanie i jego wyniki, pasek zgody na ciasteczka, teksty w skryptach przeglądarki, strona główna uczelni, strony i indeksy autorów, jednostek, źródeł i wydawców (z wykresami „w latach”), strona publikacji (angielskie streszczenie, jeśli jest, wyświetla się jako pierwsze), przeglądanie według lat, wyszukiwarka precyzyjna (nazwy pól, operatory i wyniki; zapisane wcześniej zapytania działają dalej), ranking autorów, strona raportów i formularze raportów, strony błędów, panel i strona ułatwień dostępu, strona licencji (same teksty licencji zostają w oryginale), strona /mcp i ekran zgody przy logowaniu asystenta AI. Po zalogowaniu (poza panelem redagowania) po angielsku są menu górne z narzędziami, profil, zmiana hasła, raporty slotów, zgłaszanie publikacji, liczba N, kolejka eksportu do PBN, wydruk oświadczeń, rozbieżności i importy list; duże narzędzia redakcyjne (komparatory PBN, deduplikator autorów, metryki i optymalizacja ewaluacji, importy) mają na razie po angielsku tylko menu, okruszki i podpowiedzi w polach wyszukiwania. Liczba N to po angielsku „N number”. Angielskie nazwy uczelni, wydziałów, jednostek oraz słowników widocznych na stronie (charaktery formalne, typy MNiSW, języki, tytuły, funkcje w jednostce, typy odpowiedzialności, dyscypliny, rodzaje jednostek, słowniki Open Access) wpisuje się w panelu w nowej, drugiej zakładce **„EN”** formularza; puste pole = nazwa polska. Migracja uzupełnia puste angielskie nazwy słowników systemowych (nie zmienia niczego, co wpisano; własne pozycje uczelni zostają puste). Tytuł naukowy ma po angielsku dwa skróty — przed nazwiskiem i po nim — więc autor wygląda na stronie angielskiej np. tak: „Prof. Jan Kowalski, PhD, DSc”; bez skrótów angielskich: „Jan Kowalski, <polski skrót>”. Strona polska i opisy bibliograficzne bez zmian. W zakładce „EN” uczelni są też: nazwa angielska w dopełniaczu (np. „Medical Institute's”, do nagłówka strony głównej; puste = utworzona z nazwy angielskiej), tytuł i komunikat strony głównej po angielsku; jednostka ma opis po angielsku. Nowy słownik **WWW → Tłumaczenia (wersja angielska)** pozwala samemu dopisać lub poprawić tłumaczenie dowolnego napisu interfejsu (z listą napisów jeszcze nieprzetłumaczonych); wpis z panelu ma pierwszeństwo przed tłumaczeniem wbudowanym. Panel redagowania zostaje po polsku, a pozostałe dane z bazy (tytuły prac, nazwy źródeł i wydawców, aktualności, treści raportów zdefiniowanych w panelu) pokazują się tak, jak je wpisano. Formularz **„Zgłoś publikację”** jest w wersji angielskiej w całości po angielsku (kroki, etykiety i podpowiedzi pól, komunikaty błędów, odczyt danych z pliku PDF), a zgłaszający dostaje maile (potwierdzenie odbioru, prośbę o poprawki wysłaną z panelu, informację o dodaniu pracy do bazy) w języku, w którym złożył zgłoszenie; mail do redakcji o nowym zgłoszeniu zostaje po polsku. Po przeglądzie serwera testowego doszły: etykiety, komunikaty walidacji, przyciski i nagłówki tabel wszystkich raportów slotów (m.in. „Od roku”/„Do roku” w raporcie ewaluacji), strony sieci powiązań autora (2D i 3D, z napisami w skryptach), poziom wydawcy z wykazu („poziom I”), odnośnik „Profil w PBN” na stronie autora, nazwa formatu na stronie eksportu publikacji autora oraz podpowiedzi przy punktacji autorów na stronie publikacji. Aktualności mają wersję angielską: w formularzu wpisu doszły pola **„Język”** i **„Pokazuj w innych językach, gdy brak tłumaczenia”** oraz sekcja **„Tłumaczenia artykułu”** (tytuł, własny adres i treść po angielsku), dzięki czemu wpis może się pokazywać w obu wersjach strony, tylko w polskiej albo tylko w angielskiej; adres wpisu w innym języku przekierowuje na adres w języku strony. Po angielsku są też strony logowania i haseł: komunikat „Konto zalogowane do systemu” dla zalogowanego użytkownika, odnośnik „Zapomniałem/am hasła”, strona po wylogowaniu, potwierdzenie zmiany hasła, strona dla kont logowanych przez Microsoft, ORCID lub system logowania uczelni oraz komunikat o zbyt wielu próbach resetu hasła. Mail z linkiem do ustawienia nowego hasła przychodzi w języku strony, z której wysłano formularz, a jego wersja tekstowa (bez HTML) zawiera teraz link i treść, nie tylko sam tytuł „Reset hasła”. Angielskie nazwy dostały też typy odpowiedzialności i funkcje autorów dopisane przez uczelnie (np. „redaktor naukowy”, „profesor uczelni”, „specjalista techniczny”) oraz obce jednostki („Obca jednostka UAFM” to po angielsku „External unit UAFM”); nazwy wpisane wcześniej w panelu nie są nadpisywane. Funkcja autora jest po angielsku także w podpowiedziach wyszukiwarki, w raportach slotów i w metrykach ewaluacyjnych, a menu „redagowanie” nazywa się w wersji angielskiej „admin”. Okno pomocy (zakładka „Pomoc”, formularz zgłoszenia Freshdesk) otwiera się w języku strony: w wersji angielskiej formularz jest po angielsku, podobnie komunikaty o błędzie ładowania okna. Kolejka eksportu do PBN (lista, filtry, szczegóły wpisu, komunikaty przycisków) jest przetłumaczona, podobnie przypomnienie „W kolejce na wysłanie do PBN czeka … rekordów” (z poprawną odmianą liczby); w wersji polskiej filtry mają teraz polskie znaki („Zakończone pomyślnie”, „Błędy merytoryczne”, „Błędy techniczne”). Treść zgłoszenia do helpdesku PBN i komunikaty zwracane przez PBN zostają po polsku. ([#fd669](https://github.com/iplweb/bpp/issues/fd669))
- Import wielu DOI i Import wielu prac (BibTeX): nowy przycisk „Importuj następną pracę” nad tabelą paczki oraz na ekranie końcowym kreatora (obok „Wróć do paczki”). Otwiera w kreatorze pierwszą od góry pracę, która czeka na redaktora — wcześniej po utworzeniu każdego rekordu trzeba było wrócić do listy i odszukać kolejną pozycję. Przycisk pomija prace już zaimportowane, pominięte, uszkodzone, z błędem (te mają własny przycisk „Ponów”), anulowane w kreatorze przyciskiem „Anuluj” (można je nadal zaimportować przyciskiem w wierszu) oraz te, które właśnie się pobierają; pracę zaczętą wcześniej w kreatorze otwiera w miejscu, w którym redaktor skończył. Gdy w paczce nie ma już nic do zrobienia, przycisku nie ma. ([#fd743](https://github.com/iplweb/bpp/issues/fd743))
- Komparator PBN po angielsku. Po przełączeniu strony na angielski przetłumaczone są: strona główna „Komparator PBN” (statystyki, opisy kafelków, przyciski) i listy oświadczeń BPP/PBN, komparator publikacji PBN (filtry, nazwy porównywanych pól, stan przeliczenia, liczba znalezionych prac, nagłówki tabeli, strzałka „← ustaw” i „✓ ustawiono”, wyjaśnienia przy różnicach bez strzałki, „Edytuj w BPP”, „Zobacz w PBN”, strona postępu przeliczania, komunikaty i nagłówki eksportu XLSX), komparator udziałów (rozbieżności dyscyplin, także komunikaty postępu przebudowy), przemapowanie skasowanych źródeł, importer autorów PBN, deduplikator autorów oraz ostrzeżenie „Dane … PBN są nieaktualne (N dni)”. Strzałka „← ustaw” działa tak samo w obu wersjach językowych, a wpis w historii rekordu jest zawsze po polsku. Wersja polska wygląda jak dotąd; poprawiono tylko odmianę liczby, np. „Znaleziono: 1 praca z różnicami” zamiast „1 prac”. Po polsku zostają dane z bazy (tytuły, nazwy, komunikaty błędów z PBN), wpisy w historii rekordów i panel redagowania. Na tych stronach po angielsku są też nazwy dyscyplin, jednostek, charakterów formalnych i uczelni (z zakładki „EN”; puste pole = nazwa polska) oraz etykieta paska „Okres ewaluacji” nad narzędziami ewaluacyjnymi. Migracja uzupełnia pustą angielską nazwę dyscypliny „ochrona dziedzictwa i konserwacja zabytków” (2.11): „heritage protection and conservation of monuments”. Po angielsku jest też importer publikacji: strona startowa z kafelkami źródeł, lista sesji i paczek DOI, wszystkie kroki kreatora (źródło, pobranie, sprawdzenie w innych źródłach, autorzy z oknem edycji i kandydatami, przegląd, weryfikacja, klasyfikacja, punktacja, zakończenie), komunikaty błędów i postępu pobierania oraz okienko „Źródła danych”. Nazwy źródeł, komunikaty postępu i błędy zapisane wcześniej po polsku tłumaczą się przy wyświetleniu; po polsku zostają uwagi PBN przy autorach i inne teksty zapisane w bazie, a panel redagowania importera jak dotąd jest po polsku. W wersji polskiej poprawiono odmianę liczby przy jednym elemencie (np. „1 autor ogółem”, „1 pozycja z listy nie ma…”). ([#fd745](https://github.com/iplweb/bpp/issues/fd745))
- Strona główna może pokazywać liczniki — „baza w liczbach”. Które liczniki pokazać, administrator wybiera w Redagowanie ➡ Struktura ➡ Uczelnia, zakładka „Wygląd”, sekcja „Strona główna”, pole „Liczniki na stronie głównej”: publikacje, artykuły (wydawnictwa ciągłe), książki i rozdziały (wydawnictwa zwarte), prace doktorskie, prace habilitacyjne, autorzy z uczelni, jednostki, czasopisma i wydawcy z pracami uczelni oraz zakres lat. Jak wyglądają, ustawia się w konfiguratorze wyglądu (krok „Kształt”, sekcja „Liczniki na stronie głównej”) — do wyboru: karty (domyślnie), liczby w kafelkach „Przeglądaj bazę publikacji”, pasek w kolorze głównym, jedno zdanie, duża liczba publikacji z podziałem na artykuły i książki oraz pigułki. Napisy są odmieniane („1 publikacja”, „3 publikacje”, „12 publikacji”), liczniki z wartością 0 nie są pokazywane, a liczniki autorów, jednostek, czasopism, wydawców i lat prowadzą do odpowiednich stron przeglądania. Na angielskiej wersji strony liczniki i zdania są po angielsku. Liczby dotyczą tylko danej uczelni, pomijają rekordy o statusach korekty ukrytych w podglądzie i odświeżają się najpóźniej po godzinie. Domyślnie żaden licznik nie jest zaznaczony, więc wygląd strony głównej się nie zmienia, dopóki administrator ich nie włączy. ([#fd635-liczniki](https://github.com/iplweb/bpp/issues/fd635-liczniki))
- Konfigurator wyglądu: w kroku „Układ” jest nowa opcja „Szerokość treści” — „Standardowa (1200 px)” albo „Szeroka (1600 px)”. Przy szerokiej treść na oknach węższych niż 1600 px zachowuje boczny margines około 2,5% szerokości okna, więc nie dochodzi do krawędzi ekranu. Dotąd treść stron była zawsze ograniczona do 1200 px, więc na szerokich monitorach po bokach zostawało dużo pustego miejsca. Domyślnie wygląd się nie zmienia (standardowa, także w motywach zapisanych wcześniej); wybrana szerokość obowiązuje na stronie po kliknięciu „Zastosuj”. Okna dialogowe zostają w szerokości standardowej. ([#fd635-szerokosc-tresci](https://github.com/iplweb/bpp/issues/fd635-szerokosc-tresci))

### Usunięto

- Usunięto dawny ekran „Pobierz z CrossRef” w module redagowania (porównanie danych CrossRef z rekordem, przyciski „Skopiuj wartość do rekordu”, wariant „Pobierz z CrossRef ORAZ PBN” i formularz „Dodaj” wypełniany po numerze DOI w adresie). Publikację z CrossRef dodaje się teraz importerem publikacji (menu przy przycisku „Dodaj”, patrz niżej), a stare adresy ekranu (np. z zakładek) przekierowują do importera z wpisanym numerem DOI. Uzupełnianie istniejącego rekordu danymi z CrossRef zapewnia przycisk „Wzbogać z CrossRef” w formularzu rekordu. ([#usun-stary-ekran-pobierz-z-crossref](https://github.com/iplweb/bpp/issues/usun-stary-ekran-pobierz-z-crossref))


## bpp 202612.1431 (2026-12-17)

### Naprawione

- W instalacjach z kilkoma uczelniami API powiązań autor–jednostka (``/api/v1/autor_jednostka/``) pokazuje na domenie uczelni tylko zatrudnienia w jej jednostkach — etaty tego samego autora w innej uczelni nie są już widoczne. ([#api-autor-jednostka-po-uczelni-jednostki](https://github.com/iplweb/bpp/issues/api-autor-jednostka-po-uczelni-jednostki))
- W instalacjach z kilkoma uczelniami REST API (``/api/v1/``) zwracało autorów, powiązania autorów z jednostkami, jednostki i uczelnie wszystkich uczelni w bazie. Teraz te endpointy pokazują tylko dane uczelni, pod której adresem wywołano API. Odnośnik z publikacji do współautora albo jednostki innej uczelni prowadzi do błędu 404. ([#api-autorzy-jednostki-izolacja-uczelni](https://github.com/iplweb/bpp/issues/api-autorzy-jednostki-izolacja-uczelni))
- Instalacje z kilkoma uczelniami: praca z autorami kilku uczelni trafia do PBN na profil każdej z nich. Jedno zlecenie wysyłki zakłada wpis w kolejce eksportu dla każdej uczelni współautorów (z włączoną integracją z PBN), a każda uczelnia wysyła oświadczenia (dyscypliny) wyłącznie swoich autorów — pozostali idą jako autorzy, bez dyscyplin, bo PBN odrzuca oświadczenia autorów innej instytucji; gdy dyscypliny mają wyłącznie autorzy innych uczelni, praca idzie z tej uczelni do samego repozytorium PBN, bez oświadczeń. Dotąd kolejka przyjmowała jeden aktywny wpis na pracę (druga uczelnia dostawała „rekord jest już w kolejce”), a wysyłka niosła oświadczenia wszystkich autorów. Wpis uczelni, w której zlecający nie jest zalogowany do PBN, czeka, aż ktoś zaloguje się do PBN na stronie tej uczelni, i wtedy się wysyła. Strona wpisu kolejki i lista w module redagowania pokazują uczelnię wpisu (której nie da się już zmienić w gotowym wpisie). Gdy uczelnia współautorów ma wyłączoną wysyłkę do PBN, praca nie idzie na jej profil, a wysyłający dostaje o tym ostrzeżenie (dotąd taka uczelnia była pomijana bez słowa). ([#kolejka-pbn-wielouczelniana](https://github.com/iplweb/bpp/issues/kolejka-pbn-wielouczelniana))
- W instalacjach z kilkoma uczelniami multiwyszukiwarka pokazywała (także w eksporcie do CSV, XLSX, HTML, DOCX i BibTeX oraz na liście „usunięte ręcznie”) publikacje wszystkich uczelni w bazie. Teraz wyniki i eksporty obejmują tylko publikacje uczelni, na której stronie się szuka. ([#multiwyszukiwarka-izolacja-uczelni](https://github.com/iplweb/bpp/issues/multiwyszukiwarka-izolacja-uczelni))
- Publikacje ze statusem korekty ukrytym w multiwyszukiwarce widział każdy zalogowany użytkownik, także zwykłe konto bez uprawnień redaktorskich. Teraz widzą je tylko redaktorzy (grupa „wprowadzanie danych”) i superużytkownicy; pozostali zalogowani mają je ukryte tak jak goście. To samo dotyczy liczby prac na przyciskach „Pokaż wszystkie publikacje” na stronach autora, jednostki, źródła i wydawcy. ([#multiwyszukiwarka-ukryte-statusy-redaktor](https://github.com/iplweb/bpp/issues/multiwyszukiwarka-ukryte-statusy-redaktor))
- W instalacjach z kilkoma uczelniami ekran „Pobieranie danych z PBN” pokazywał i blokował zadania pobierania publikacji oraz osób z instytucji wspólnie dla wszystkich uczelni: pobieranie trwające w jednej uczelni nie pozwalało uruchomić go w drugiej, a „Anuluj” mógł zatrzymać zadanie innej uczelni. Teraz te zadania są osobne dla każdej uczelni (status, blokada, sprzątanie zawieszonych i anulowanie). Pobieranie źródeł (czasopism) pozostaje wspólne dla całej instalacji. Dotychczasowe zadania w instalacji z jedną uczelnią są przypisane do niej automatycznie. ([#pbn-pobieranie-per-uczelnia](https://github.com/iplweb/bpp/issues/pbn-pobieranie-per-uczelnia))
- Instalacje z kilkoma uczelniami: token PBN użytkownika jest teraz zapisywany osobno dla każdej uczelni. Dotąd konto miało jeden token, więc zalogowanie do PBN na stronie drugiej uczelni nadpisywało token pierwszej, a wysyłka i pobieranie dla pierwszej kończyły się błędem 403 („token … w ramach aplikacji … nie istnieje”). Teraz logowanie do PBN zapisuje token dla uczelni, na której stronie się odbyło (każda domena uczelni loguje się osobno), a wysyłka, kolejka eksportu, pobieranie i import używają tokenu właściwej uczelni. **Po aktualizacji trzeba się zalogować do PBN ponownie** (menu PBN → autoryzuj PBN API) — także na koncie do wgrywania danych z ustawień uczelni; stare tokeny nie są przenoszone. Na stronie konta w module redagowania widać, dla których uczelni konto ma token PBN i od kiedy (bez wartości tokenu). ([#pbn-token-per-uczelnia](https://github.com/iplweb/bpp/issues/pbn-token-per-uczelnia))
- Raport jednostki i raport wydziału (moduł „Raporty”, także eksport do DOCX i XLSX) dawało się wygenerować dla jednostki ukrytej albo — w instalacjach z kilkoma uczelniami — dla jednostki innej uczelni, podając jej numer w adresie. Teraz formularz i adres raportu przyjmują tylko widoczne jednostki uczelni, na której stronie się jest, a wszystkie raporty (także autora) obejmują tylko prace tej uczelni. ([#raporty-jednostek-izolacja-uczelni](https://github.com/iplweb/bpp/issues/raporty-jednostek-izolacja-uczelni))
- Strona jednostki (``/bpp/jednostka/…``) otwierała się także dla jednostki innej uczelni niż ta, na której stronie się jest, oraz dla jednostki ukrytej (bez zaznaczonego pola „Widoczna”), a listy jednostek podrzędnych pokazywały jednostki ukryte. Teraz jednostka innej uczelni daje błąd 404, a stary adres jednostki ukrytej prowadzi gościa i zwykłego zalogowanego do najbliższej widocznej jednostki nadrzędnej (albo do listy jednostek); redaktorzy nadal widzą stronę ukrytej jednostki. Listy jednostek podrzędnych nie pokazują jednostek ukrytych nikomu poza redaktorami. ([#strona-jednostki-ukrytej-i-obcej](https://github.com/iplweb/bpp/issues/strona-jednostki-ukrytej-i-obcej))
- W instalacjach z kilkoma uczelniami ekran „Szukaj zapytaniem” (``/bpp/zapytanie/``), jego eksport do CSV i XLSX oraz „Wyjaśnij liczby” obejmowały publikacje i autorów wszystkich uczelni w bazie. Teraz zapytanie działa tylko na publikacjach i autorach uczelni, na której stronie się jest. ([#zapytania-djangoql-izolacja-uczelni](https://github.com/iplweb/bpp/issues/zapytania-djangoql-izolacja-uczelni))

### Dokumentacja

- Uzupełniono stronę „Duplikaty autorów i źródeł”: powód „PBN potwierdza” nie pojawia się, gdy płeć obu osób jest na pewno różna, a w opisie problemów doszły komunikaty „Autor … został już scalony z autorem …” i „… jest w koszu” oraz informacja, że po scaleniu lub usunięciu autora znikają z listy jego pozostałe pary. ([#deduplikator-docs-po-1429](https://github.com/iplweb/bpp/issues/deduplikator-docs-po-1429))

### Usprawnienie

- Przywrócenie pracy z kosza, zanim jej wycofanie dotarło do PBN, anuluje to wycofanie (wpis w kolejce eksportu kończy się z adnotacją „Anulowano: praca została przywrócona z kosza…”) i zleca ponowną wysyłkę pracy. Dotąd czekające wycofanie blokowało przywrócenie, aż kolejka je wyśle. Odmowa zostaje tylko na chwilę, gdy wycofanie jest właśnie wysyłane. Czekające wycofanie przejmuje do wysłania każdy, kto zaloguje się do PBN na stronie tej uczelni. ([#przywrocenie-anuluje-wycofanie-pbn](https://github.com/iplweb/bpp/issues/przywrocenie-anuluje-wycofanie-pbn))
- „📋 Kopiuj na kolejny rok” (Wprowadzanie danych → Powiązania autorów z dyscyplinami) pozwala teraz wybrać, kogo kopiować. Dotąd kopiowane były wszystkie powiązania z roku źródłowego, także doktorantów, którzy skończyli kształcenie, a lista „Zostaną utworzone” w podglądzie urywała się po 200 osobach („…i jeszcze N (lista skrócona)”) i nie dało się z niej nikogo wykluczyć. Teraz w formularzu jest pole **„Rodzaje autora do skopiowania”** z polami wyboru N, B, D i Z (na start zaznaczone wszystkie): np. samo N kopiuje tylko pracowników w liczbie N, bez doktorantów. Gdy zaznaczone są wszystkie rodzaje, kopiowane są też wiersze bez rodzaju autora; przy zawężeniu — nie. W podglądzie lista „Zostaną utworzone” jest pełna: pierwsze 200 osób widać od razu, kolejne doczytują się same po przewinięciu listy w dół. Przy każdej osobie jest pole wyboru — odznaczone osoby nie zostaną skopiowane, a liczba na przycisku **„Zastosuj”** zmienia się na bieżąco; podsumowanie po zapisie podaje, ile osób pominięto jako odznaczone. Nie zmienia się reszta zasad: wpisy istniejące w roku docelowym nadal nie są nadpisywane, a akcja „📋 Kopiuj zaznaczone na kolejny rok” działa jak dotąd (z tym samym wyborem rodzajów i podglądem). ([#fd719](https://github.com/iplweb/bpp/issues/fd719))


## bpp 202612.1430 (2026-12-17)

### Naprawione

- Lista sesji importera publikacji, wybór „Pomiń” / „Utwórz nowego autora” w podglądzie importu pracowników, przyciski wysyłki oświadczeń do PBN i panel „Ostatnie logowania” w panelu administracyjnym nie używają już kodu, który przeglądarka musi wykonywać przez ``eval``. Działają tak samo, ale nie zgłaszają naruszeń polityki bezpieczeństwa treści (CSP) i będą działać także po włączeniu polityki bez ``'unsafe-eval'``. ([#htmx-bez-eval](https://github.com/iplweb/bpp/issues/htmx-bez-eval))
- Komunikaty (np. o nieudanym logowaniu) mają odstęp od paska okruszków (na telefonie — od menu górnego) i nie wyglądają już na doklejone do paska. ([#komunikaty-odstep-od-okruszkow](https://github.com/iplweb/bpp/issues/komunikaty-odstep-od-okruszkow))
- Gdy logowanie kontem Microsoft 365 się nie uda, BPP nie pokazuje już gołej strony z jednym zdaniem tekstu. Użytkownik wraca na stronę logowania BPP i widzi tam komunikat z konkretnym powodem — np. że konto Microsoft nie jest powiązane z kontem w BPP albo że konto Microsoft nie ma adresu e-mail, więc trzeba poprosić administratora o powiązanie — oraz przycisk „Zaloguj się kontem Microsoft”, żeby spróbować ponownie. ([#microsoft-komunikat-bledu](https://github.com/iplweb/bpp/issues/microsoft-komunikat-bledu))
- Streszczenia pobrane z PBN, w których HTML (np. wklejony z Worda w panelu wydawcy) był zapisany jako tekst, wyświetlały się na stronie publikacji jako dosłowne znaczniki („<p style=…><span …>”). Teraz taki HTML jest przy wyświetlaniu rozkodowywany i oczyszczany jak każde inne streszczenie; metadane strony dla Google Scholar dostają czysty tekst. Treść streszczenia w bazie pozostaje bez zmian, więc porównanie z PBN nie pokazuje fałszywej zmiany. ([#streszczenia-zakodowany-html](https://github.com/iplweb/bpp/issues/streszczenia-zakodowany-html))

### Usprawnienie

- Logowanie kontem Microsoft 365: nowe ustawienie ``MICROSOFT_AUTH_UPN_JAKO_EMAIL`` w pliku ``.env`` (domyślnie wyłączone). Po włączeniu konto Microsoft bez skrzynki pocztowej — którego token nie ma adresu e-mail i które dotąd trzeba było wiązać z kontem BPP ręcznie — jest dopasowywane po nazwie logowania (UPN, np. ``jan.kowalski@uczelnia.edu.pl``), o ile ma ona postać adresu e-mail. Działa tylko przy skonfigurowanym konkretnym katalogu uczelni (``MICROSOFT_AUTH_TENANT_ID``) i według tych samych zasad co dopasowanie po e-mailu: konta z uprawnieniami lub z hasłem BPP nadal nie są wiązane automatycznie. ([#microsoft-upn-jako-email](https://github.com/iplweb/bpp/issues/microsoft-upn-jako-email))
- W instalacji wielouczelnianej (kilka uczelni pod różnymi domenami) redaktor przechodzi na inną uczelnię bez ponownego logowania: w menu „konto” na stronie i w menu użytkownika w module redagowania są pozycje „przejdź na <uczelnia>” dla uczelni, do których konto ma dostęp. Druga uczelnia pyta „Zalogować jako <login>?” i po kliknięciu „Przejdź” otwiera tę samą stronę. Odnośnik działa tylko w przeglądarce, która rozpoczęła przejście, raz i przez krótki czas. ([#przejscie-miedzy-uczelniami](https://github.com/iplweb/bpp/issues/przejscie-miedzy-uczelniami))
- Błędy ze skryptów uruchamianych przez ``manage.py shell`` nie trafiają już do GlitchTipa (nie wywołują alertów produkcyjnych). Autor skryptu i tak widzi traceback, a do tego dostaje ostrzeżenie, że zgłoszenie pominięto. Wysyłkę z shella włącza zmienna ``BPP_SENTRY_WYSYLAJ_Z_SHELLA=1``. Zgłoszenia z pozostałych poleceń ``manage.py`` mają tag ``polecenie`` z nazwą polecenia. ([#sentry-manage-shell](https://github.com/iplweb/bpp/issues/sentry-manage-shell))


## bpp 202612.1429 (2026-12-17)

### Naprawione

- Deduplikator autorów: potwierdzenie w PBN („PBN potwierdza”) nie podnosi już pewności, gdy płeć głównego autora i duplikatu jest na pewno różna (np. Maria i Marian o tym samym nazwisku). Wcześniej praca błędnie przypięta w PBN krewnemu dawała takiej parze nawet 100% i pozwalała scalić dwie różne osoby przyciskiem „Scal wszystkie automatycznie”; teraz para dostaje ocenę jak przed wprowadzeniem premii PBN. ([#dedup-plec-premia-pbn](https://github.com/iplweb/bpp/issues/dedup-plec-premia-pbn))
- Deduplikator autorów: po scaleniu albo usunięciu autora (przycisk „Usuń autora”, kosz) znikają z listy także jego pozostałe pary z innymi autorami, a „Scal wszystkie” oznacza scalone pary jako scalone. Wcześniej takie pary zostawały na liście (scalony duplikat wracał po odświeżeniu strony), a próba ich scalenia kończyła się komunikatem „Nie znaleziono autora.”. Teraz komunikat mówi, z kim, kiedy i przez kogo autor został już scalony (albo że jest w koszu), i podpowiada odświeżenie strony lub uruchomienie nowego skanowania. Pary, które zostały na liście po wcześniejszych scaleniach, usuwa aktualizacja. ([#deduplikator-nieaktualne-pary](https://github.com/iplweb/bpp/issues/deduplikator-nieaktualne-pary))
- Eksport do DSpace: tytuł lub streszczenie ze znakiem sterującym (np. wklejone z PDF-a) nie powoduje już fałszywego konfliktu przy każdej kolejnej aktualizacji pracy. DSpace zamienia takie znaki na spacje; BPP wysyła teraz tekst oczyszczony w ten sam sposób i tak samo porównuje wcześniej wysłane dane, więc prace, które dotąd stały w konflikcie z tego powodu, znów aktualizują się automatycznie. ([#dspace-konflikty-znaki-sterujace](https://github.com/iplweb/bpp/issues/dspace-konflikty-znaki-sterujace))
- Eksport do DSpace nie tworzy już zdublowanych rekordów w repozytorium, gdy rekord powstał w DSpace, ale późniejszy krok wysyłki się nie udał (np. wgrywanie pliku albo przypięcie do kolekcji z reguły). BPP zapamiętuje wtedy identyfikator i handle rekordu w DSpace, a kolejna próba — ręczna albo automatyczna — aktualizuje ten sam rekord, dogrywa brakujące pliki i przypina kolekcje. Wcześniej każda ponowna próba zakładała w repozytorium nowy rekord.

  Plik usunięty albo ukryty w BPP jest teraz faktycznie usuwany z DSpace. Wcześniej żądanie usunięcia nie było wysyłane, plik zostawał publicznie dostępny w repozytorium, a BPP uznawało go za usunięty. Gdy DSpace odrzuci wgrywany plik, eksport kończy się błędem i kolejna próba dogrywa plik — wcześniej BPP uznawało taki plik za wgrany i już go nie wysyłało.

  Wysyłka plików do DSpace działa: wcześniej każda próba wgrania pliku kończyła się błędem, a przy aktualizacji rekordu powstawał w DSpace kolejny pakiet plików ORIGINAL. Teraz BPP używa istniejącego pakietu, a pliki z dawnych nieudanych prób są dogrywane przy następnym eksporcie. ([#dspace-uuid-po-bledzie](https://github.com/iplweb/bpp/issues/dspace-uuid-po-bledzie))
- Profile autora w innych serwisach (tabela „Profile w innych serwisach” w formularzu autora, w „Profilu autora” w module redagowania i w „Mój profil”): identyfikator z zakodowanym znakiem sterującym, np. ``abc%00``, powodował błąd serwera przy zapisie. Teraz formularz pokazuje komunikat „identyfikator zawiera niedozwolone znaki sterujące”. Identyfikator z zakodowanymi bajtami, które nie są tekstem UTF-8 (np. ``ABC%FF`` albo ``%B3`` z polskiego kodowania Latin-2), zapisuje się bez zmian — wcześniej te znaki zamieniały się nieodwracalnie na „�”. ([#identyfikatory-znaki-sterujace](https://github.com/iplweb/bpp/issues/identyfikatory-znaki-sterujace))
- Import pracowników: zapis importu nie kończy się już błędem, gdy autor przeniesiony do kosza z otwartym zatrudnieniem jest na liście „osoby spoza pliku” albo został w pliku dopasowany do wiersza i trafił do kosza przed zapisem. Autorzy z kosza nie są proponowani do odpięcia, a rekordów z kosza import nie zmienia. Pominięcie widać w wyniku importu (żółty panel „Import zakończony częściowo”) i w logu zmian: odpięcia w tabeli „Pominięte odpięcia” z powodem „Pominięto autora w koszu”, wiersze pliku z tym samym powodem, a autor z kosza jest oznaczony etykietą „w koszu”. Pominięte odpięcie nie zostanie wykonane także po przywróceniu autora z kosza. ([#import-pracownikow-autor-w-koszu](https://github.com/iplweb/bpp/issues/import-pracownikow-autor-w-koszu))
- Kolejka eksportu do PBN w instalacji z kilkoma uczelniami: błąd techniczny wysyłki pracy wspólnej na jednej uczelni nie znika już z licznika błędów technicznych, filtra „TECH", codziennego alarmu i przycisku „Ponów błędy techniczne" tylko dlatego, że tę samą pracę wysłała później pomyślnie inna uczelnia — rekord trafiał przez to do PBN tylko jednej z nich. Codzienny alarm liczy też taką pracę osobno dla każdej uczelni i podaje, której uczelni dotyczy wpis. Instalacji z jedną uczelnią zmiana nie dotyczy. ([#kolejka-pbn-bledy-per-uczelnia](https://github.com/iplweb/bpp/issues/kolejka-pbn-bledy-per-uczelnia))
- Zmiana ustawień uczelni zapisana poza panelem administracyjnym (polecenie ``manage.py``, skrypt, zadanie w tle) od razu odświeża strony, np. etykietę i kolejność linków zewnętrznych na stronie pracy. Wcześniej strony mogły pokazywać stare ustawienia jeszcze do godziny. ([#sygnaly-uczelni](https://github.com/iplweb/bpp/issues/sygnaly-uczelni))
- Edycja autora lub jednostki w panelu administracyjnym: kilka zmian w „Powiązaniach autor-jednostka” zapisywanych naraz kończyło się czasem stroną błędu i utratą całej edycji, mimo że wynik był poprawny. Dotyczyło to m.in. przestawienia wiersza na jednostkę, z której autor właśnie był przenoszony gdzie indziej, albo przesunięcia jednocześnie końca jednego okresu pracy i początku następnego. Teraz takie zmiany zapisują się normalnie. Gdy wynik naprawdę jest niepoprawny (np. drugi wiersz bez daty rozpoczęcia w tej samej jednostce, jak przy przestawieniu wiersza na „Obcą jednostkę”, w której autor już jest), formularz pokazuje komunikat, który wiersz się powtarza, i podpowiada, co poprawić. ([#bpp57-autor-jednostka-bez-daty](https://github.com/iplweb/bpp/issues/bpp57-autor-jednostka-bez-daty))
- Importer autorów PBN: gdy podpowiedziany autor BPP jest już powiązany z innym profilem w PBN (np. w PBN powstał drugi, zdublowany profil tej samej osoby albo to inna osoba o tym samym nazwisku), importer pokazuje to od razu żółtą ramką „Możliwe dopasowanie: … — ten autor ma już przypisany inny profil PBN” z numerem tego profilu i wskazówką, co zrobić (ta sama osoba: zgłosić w PBN scalenie profili i pominąć nowy przyciskiem „Ignoruj”; inna osoba: „Utwórz w BPP”). Wcześniej takie dopasowanie wyglądało jak każde inne, z zielonym przyciskiem „Powiąż”, który kończył się angielskim komunikatem „Autor already linked to different PBN UID”. Takie przypadki nie są już liczone w przyciskach „Powiąż wszystkich z dopasowaniem” i „Utwórz wszystkich bez dopasowania” — w statystykach widać je osobno — a komunikaty błędów importera są po polsku. Gdy kilka profili PBN jest dopasowanych do tego samego autora, „Powiąż wszystkich z dopasowaniem” nie wiąże żadnego z nich i wypisuje je w podsumowaniu — wcześniej autor po cichu dostawał profil, który przyszedł ostatni; właściwy profil wybiera się przyciskiem „Powiąż” przy jednym z nich. Naprawiono też akcje zbiorcze przy wyszukiwaniu: po wpisaniu nazwiska w „Szukaj” (albo przy włączonym „Pokaż naukowców ze wszystkich instytucji”) przyciski „Powiąż wszystkich z dopasowaniem” i „Utwórz wszystkich bez dopasowania” działają tylko na widocznej liście — wcześniej okienko pokazywało liczbę z wyszukiwania, a operacja obejmowała wszystkich naukowców z importera. Samo wiązanie działa jak dotąd: autora z innym profilem PBN importer nadal nie przepina. ([#fd716](https://github.com/iplweb/bpp/issues/fd716))
- Autor zatrudniony na dwóch uczelniach jednego serwera (federacja, np. Uniwersytet VIZJA i UAFM) nie trafia już po imporcie z PBN do jednostki uczelni, w której ma podstawowe miejsce pracy, gdy praca jest afiliowana do drugiej uczelni. Wcześniej ostatni krok importu („Przypisywanie rekordów do jednostek”) przepisywał we wszystkich pracach całej bazy autora na jego aktualną jednostkę — np. prace dr. Kluza afiliowane w PBN wyłącznie do UAFM wyświetlały się jako prace Uniwersytetu VIZJA. Teraz ten krok zamienia tylko jednostki tymczasowe z importu: „Jednostka Domyślna …” na jednostkę autora na tej samej uczelni, a obcą jednostkę na jednostkę autora tylko wtedy, gdy pracuje on na jednej uczelni. Jednostek wpisanych w pracach (przez redaktora albo wcześniejszy import) już nie zmienia — także na serwerach z jedną uczelnią, gdzie wcześniej prace osoby, która zmieniła jednostkę, przechodziły po imporcie do nowej jednostki. Podobnie przy dopisywaniu autora do pracy i w importerze publikacji BPP podpowiada jednostkę autora na uczelni, dla której wprowadzana jest praca. Prac już błędnie przypisanych poprawka sama nie zmienia. ([#fd721](https://github.com/iplweb/bpp/issues/fd721))
- Dane otwartego dostępu (Open Access) z PBN nie są już gubione. Wcześniej
  zarówno ekran „Wzbogać z PBN” w rekordzie, jak i importer publikacji brały
  z sekcji „Otwarty dostęp” w PBN wyłącznie licencję — sposób udostępnienia
  (np. „Otwarte czasopismo”), wersja tekstu, czas udostępnienia, liczba
  miesięcy i data udostępnienia były pomijane, nawet gdy w PBN były
  wypełnione. Teraz „Wzbogać z PBN” pokazuje dla nich osobne wiersze
  („OpenAccess: tryb dostępu”, „…: wersja tekstu”, „…: czas udostępnienia”,
  „…: ilość miesięcy”, „…: data udostępnienia”) i pozwala przenieść je do
  rekordu jak każde inne pole — także w rekordach wzbogaconych wcześniej.
  Importer publikacji zapisuje te dane w nowym rekordzie od razu (również gdy
  PBN jest drugim źródłem przy imporcie po DOI), a przegląd końcowy je
  pokazuje. Data udostępnienia trafia jako pełna data albo jako miesiąc i rok
  — tak, jak podaje PBN. Wartości, której nie ma w słownikach BPP, system nie
  przenosi i oznacza ją jako „nie rozpoznano”. Wzbogacanie z CrossRef bez
  zmian (CrossRef podaje tylko licencję). ([#fd722](https://github.com/iplweb/bpp/issues/fd722))
- „Wzbogać z PBN”: oznaczenie „przypięta na profilu instytucji” przy liście wersji publikacji jest teraz aktualne. Wcześniej BPP brało je wyłącznie z danych profilu instytucji pobieranych przy pełnej synchronizacji z PBN, więc praca wysłana do PBN później (albo poprawiona w PBN) nie miała oznaczenia przy żadnej wersji, mimo że w PBN wersja była przypięta — a porównanie domyślnie pokazywało wtedy najnowszą wersję zamiast przypiętej. Teraz oznaczenie i domyślnie porównywana wersja biorą się z informacji zapisywanej przy każdej wysyłce rekordu do PBN, a przycisk „Odśwież z PBN” odświeża je od razu, jeśli redaktor jest zalogowany do PBN (bez logowania pokazuje komunikat, a publikację odświeża jak dotąd). Dla prac, których jeszcze nie wysyłano z BPP, zostają dane z synchronizacji. Nie zmieniło się, dokąd prowadzą przyciski w opisie rekordu: numer PBN otwiera publikację w repozytorium PBN w najnowszej wersji, a „Profil instytucji” — wpis na profilu instytucji. ([#fd723](https://github.com/iplweb/bpp/issues/fd723))
- Opis bibliograficzny artykułu nie zawierał roku, tomu, numeru zeszytu ani stron, gdy pole „Informacje” było puste — tak wyglądała większość rekordów zaimportowanych z PBN i przez importer publikacji. Opis kończył się wtedy na nazwie źródła, np. „*Państwo i Społeczeństwo*. DOI: …”, choć rok i tom były w rekordzie. Teraz, gdy „Informacje” są puste, opis (na stronie rekordu, w polu „Opis bibliograficzny” do skopiowania, na listach i w raportach) jest uzupełniany z pól „Rok”, „Tom”, „Nr zeszytu” i „Strony”, np. „*Państwo i Społeczeństwo* 2026, t. 26, nr 3, s. 12-34. DOI: …”. Puste pole nie zostawia śladu; strony z pola „Strony” są pomijane, gdy wpisano „Szczegóły”. Rekordy z ręcznie wypełnionym polem „Informacje” mają opis bez zmian, a własne szablony opisu uczelni nie są ruszane. Opisy istniejących artykułów przeliczają się same po aktualizacji systemu. ([#fd724](https://github.com/iplweb/bpp/issues/fd724))
- Import pracowników w instalacji obsługującej kilka uczelni nie dopasowuje już jednostek z innej uczelni. Wcześniej, gdy w pliku pracowników jednej uczelni była jednostka, której ta uczelnia jeszcze nie miała (np. „Wydział Nauk Społecznych”), import mógł ją automatycznie, bez pokazania na ekranie weryfikacji, dopasować do jednostki innej uczelni o podobnej nazwie (np. „Wydział Nauk Społecznych i Filologii”). Pracownicy dostawali wtedy w „Historii zatrudnienia” wydział cudzej uczelni. Teraz wszystkie dopasowania jednostek (po nazwie, po skrócie, przybliżone) dotyczą wyłącznie jednostek uczelni, dla której robiony jest import, a jednostka, której w niej nie ma, trafia na listę „do utworzenia”. Jeśli jednostka o dokładnie tej samej nazwie istnieje już w innej uczelni, import jej nie podpina i nie tworzy nowej (nazwa jednostki musi być unikalna w całej bazie) — w dzienniku importu pojawia się komunikat, a jednostkę można wskazać ręcznie polem „Mapuj na”. W instalacjach z jedną uczelnią nic się nie zmienia. ([#fd725](https://github.com/iplweb/bpp/issues/fd725))
- Autor utworzony z profilu PBN dostaje teraz przypisanie do jednostki domyślnej uczelni, w której PBN podaje jego bieżące zatrudnienie. Wcześniej krok „Import autorów” w imporcie z PBN oraz przyciski „Utwórz w BPP” i „Utwórz wszystkich bez dopasowania” w importerze autorów PBN tworzyły autora bez żadnej jednostki, bo PBN nie podaje wydziału. Autor bez prac był wtedy pokazywany jako „Autor spoza uczelni”, choć w PBN i POL-on był pracownikiem, a w deduplikatorze autorów zarówno rekord główny, jak i duplikaty wyglądały na obcych. Przypisanie dostaje daty rozpoczęcia i zakończenia pracy z PBN; importer autorów PBN przenosi teraz też daty zatrudnienia, które wcześniej gubił. Już istniejące takie rekordy uzupełnia polecenie ``przypisz_autorow_pbn_do_jednostki_domyslnej`` (bez ``--wykonaj`` tylko pokazuje listę, także autorów, którym zmieni się aktualna jednostka). Autorzy z jakimkolwiek przypisaniem do jednostki uczelni, także zakończonym, nie są ruszani. Właściwy wydział nadal ustala import kadrowy albo redaktor. ([#fd728](https://github.com/iplweb/bpp/issues/fd728))
- Import pracowników w instalacji z kilkoma uczelniami (jedna baza dla kilku uczelni z osobnymi adresami): lista **Ludzie spoza XLS** proponowała do odpięcia także zatrudnienia w jednostkach innych uczelni — np. import pracowników jednej uczelni pokazywał do odpięcia kilkudziesięciu pracowników jednostki drugiej uczelni, a zaznaczenie ich (np. **Zaznacz do odpięcia (wszystkie z bieżącego wyboru)**) i zapis osób zakończyłyby im zatrudnienie. Teraz lista obejmuje tylko powiązania z jednostkami uczelni, dla której wykonywany jest import, a zapis osób nie kończy zatrudnienia w jednostce innej uczelni. Aktualizacja usuwa takie pozycje także z list w importach przeanalizowanych wcześniej, również zaznaczone, ale jeszcze niewykonane; wykonanych wcześniej odpięć nie cofa. Pozostałe zasady listy się nie zmieniają (tylko aktywne powiązania z jednostkami „Zarządzaj automatycznie”, bez obcej jednostki). Instalacji z jedną uczelnią zmiana nie dotyczy; nie dotyczy też starych importów, które nie mają przypisanej uczelni. ([#fd729](https://github.com/iplweb/bpp/issues/fd729))
- Import pracowników w instalacji obsługującej kilka uczelni w jednej bazie: opcja „Przepnij prace” nie przenosi już afiliacji z jednostek innej uczelni. Wcześniej, gdy osoba pracowała w dwóch uczelniach (np. UAFM i Vizja) i jej aktualna jednostka należała do UAFM, import pracowników Vizji z zaznaczonym przepięciem przenosił jej publikacje afiliowane w UAFM do jednostki Vizji. Teraz prace są przepinane tylko z jednostek uczelni, dla której robi się import: na liście osób w kolumnie przepięcia zamiast pola wyboru widać informację „bez przepięcia — aktualna jednostka … należy do innej uczelni”, przycisk „Zaznacz przepięcie prac dla wszystkich” pomija takie wiersze, a w logu zmian po imporcie zostaje wpis „Przepięcie pominięte”. Przepinanie w obrębie jednej uczelni i w instalacjach z jedną uczelnią działa jak dotąd; ręczne przemapowanie prac autora (poza importem) nie jest zmienione. ([#fd730](https://github.com/iplweb/bpp/issues/fd730))
- Profile autora w innych serwisach (tabela „Profile w innych serwisach” w formularzu autora i w „Mój profil”): wklejony adres profilu OpenAlex, np. ``https://openalex.org/authors/A5088850408``, zapisywał się jako samo słowo „authors”, a link na stronie autora prowadził do ogólnej listy autorów OpenAlex. Teraz zapisuje się identyfikator ``A5088850408`` (z adresu w obu postaciach: z ``/authors/`` i bez), a link prowadzi do profilu autora. Naprawiony też link do Ludzi Nauki dla identyfikatorów z polskimi literami: adres był kodowany dwa razy i portal Ludzie Nauki zamiast profilu pokazywał stronę „Sesja wygasła” (wylogowania). Identyfikatory zapisane wcześniej poprawiają się same przy aktualizacji, a w słowniku „Typy identyfikatorów autorów” szablon OpenAlex zmienia się na ``https://openalex.org/authors/{id}`` (tylko jeśli administrator go nie zmieniał). Wpisy OpenAlex zapisane jako „authors” zostają usunięte — prawdziwego identyfikatora nie da się z nich odtworzyć, trzeba go wpisać jeszcze raz. ([#fd708-linki](https://github.com/iplweb/bpp/issues/fd708-linki))
- Adres w kształcie ``/bpp/<słowo>/<liczba>/`` z nieistniejącym typem rekordu (np. ``/bpp/wydawcy/5709/`` zamiast ``/bpp/wydawca/5709/``) oraz adres rekordu z bardzo dużą liczbą (np. ``/bpp/rekord/1,99999999999999999999/``) pokazują stronę „nie znaleziono” (404) zamiast błędu serwera (500). ([#stary-adres-nieznany-model-404](https://github.com/iplweb/bpp/issues/stary-adres-nieznany-model-404))

### Dokumentacja

- Poprawiono stronę „Nowy rok w BPP”: import z POL-on nie przelicza prac od razu.
  Sloty i punkty przeliczają się przy nocnym przeliczaniu albo po ponownym zapisie
  rekordu. ([#fd719-docs-polon](https://github.com/iplweb/bpp/issues/fd719-docs-polon))
- Doprecyzowano stronę „Nowy rok w BPP”: kiedy po imporcie z POL-on przeliczają się
  prace. Przy nowych przypisaniach na dany rok oraz przy zmianie samego procentu
  albo wymiaru etatu prace przeliczają się w nocy albo po ponownym zapisie
  rekordu. Przy zmianie rodzaju autora, zmianie dyscypliny albo usunięciu
  przypisania przeliczają się same, w tle. Po akcji „Ustaw pierwszą dyscyplinę
  autora jako dyscyplinę rekordu” rekordów nie trzeba już ponownie zapisywać. ([#fd719-docs-polon-doprecyzowanie](https://github.com/iplweb/bpp/issues/fd719-docs-polon-doprecyzowanie))

### Usprawnienie

- Zgłoszenia błędów w GlitchTipie wskazują zalogowanego użytkownika (identyfikator i login, bez adresu e-mail), także dla błędów operacji w tle (import pracowników itp.) — wtedy jest to osoba, która operację uruchomiła. ([#glitchtip-uzytkownik](https://github.com/iplweb/bpp/issues/glitchtip-uzytkownik))
- Nowa opcja uczelni **„Ukryj w indeksie autorów byłych pracowników”** (Redagowanie ➡ Struktura ➡ Uczelnia, zakładka „Wygląd”, sekcja „Autorzy i przeglądanie danych”, domyślnie wyłączona). Po jej włączeniu indeks autorów (Przeglądanie ➡ Autorzy) pokazuje jako pracowników tylko osoby z aktualną jednostką uczelni albo z trwającym przypisaniem do jej jednostki; osoby, których wszystkie przypisania do jednostek uczelni są zakończone (np. po zakończeniu pracy), nie są pokazywane. Przed wersją 202612.1422 takie osoby z jednym zakończonym przypisaniem były ukrywane razem z autorami obcymi (przy wyłączonym pokazywaniu autorów obcych); od tej wersji były widoczne — opcja pozwala wrócić do ich ukrywania. Osób bez żadnego przypisania i autorów z jednostek obcych opcja nie dotyczy. ([#indeks-autorow-byli-pracownicy](https://github.com/iplweb/bpp/issues/indeks-autorow-byli-pracownicy))
- Karta „Linki zewnętrzne” na stronie pracy ma nowy, spójny wygląd. Wszystkie linki wyglądają tak samo: ikona w kafelku o stałej szerokości (nazwy linków zaczynają się w jednej linii), kolory z koloru głównego motywu zamiast kolorowych pasków z lewej, a wyróżniony jest tylko link do repozytorium uczelni, z ikoną domku. PBN i Profil instytucji w PBN mają osobne ikony (wcześniej oba miały domek), a link do repozytorium i „Surowe dane badawcze” nie wyglądają już na wyłączone. Karta korzysta z koloru głównego i zaokrąglenia rogów z konfiguratora wyglądu i działa w trybie ciemnym; przycisk kopiowania jest czytelny. Nazwa linku i przycisk „Otwórz” to zwykłe linki, więc można je otworzyć w nowej karcie albo skopiować adres z menu przeglądarki. ([#linki-zewnetrzne-wyglad](https://github.com/iplweb/bpp/issues/linki-zewnetrzne-wyglad))
- Poziomy wydawców można skopiować z roku na rok samodzielnie. Dotąd poziomy na nowy rok trzeba było wpisywać ręcznie przy każdym wydawcy albo prosić administratora systemu o uruchomienie polecenia serwisowego. Teraz na liście **Wprowadzanie danych → Wydawcy** jest przycisk **„📋 Kopiuj na kolejny rok”**: wybiera się rok źródłowy (domyślnie bieżący) i docelowy (domyślnie następny), a podgląd pokazuje, ile poziomów zostanie utworzonych, ile pominiętych, bo taki sam poziom już jest, oraz listę rozbieżności — wydawców, którzy w roku docelowym mają już inny poziom (z linkami do ich formularzy). Dopiero **„📋 Zastosuj”** zapisuje zmiany, wszystkie naraz, i wyświetla podsumowanie. Poziomy już wpisane na rok docelowy nigdy nie są nadpisywane, aliasy wydawców i wydawcy z kosza są pomijani, a ten sam rok jako źródłowy i docelowy jest odrzucany. Funkcja jest dostępna dla administratora i członków grupy „wprowadzanie danych”. ([#fd718](https://github.com/iplweb/bpp/issues/fd718))
- Dyscypliny autorów można przepisać z poprzedniego roku jednym przyciskiem. Dotąd na nowy rok trzeba było każdemu pracownikowi dodać wiersz ręcznie (przy autorze), wczytać plik albo czekać na eksport z POL-on. Teraz w module redagowania, w **Wprowadzanie danych → Powiązania autorów z dyscyplinami**, jest przycisk **„📋 Kopiuj na kolejny rok”**: wybierasz rok źródłowy (domyślnie bieżący) i docelowy (domyślnie następny), klikasz **„Pokaż podgląd”** i widzisz, ile wpisów powstanie, ile zostanie pominiętych, bo w roku docelowym już są identyczne, oraz listę rozbieżności z linkami do autorów; dopiero **„Zastosuj”** zapisuje kopię. Kopiowany jest cały wiersz: rodzaj autora, wymiar etatu, dyscyplina z procentem i subdyscyplina z procentem (bez dat zatrudnienia z POL-on). Żeby skopiować tylko wybrane osoby, zaznacz ich wiersze na liście i wybierz akcję **„📋 Kopiuj zaznaczone na kolejny rok”**. Wpisy, które już istnieją w roku docelowym, nigdy nie są nadpisywane, a autorzy w koszu są pomijani. Prace z roku docelowego, w których skopiowany autor ma już wybraną dyscyplinę, przeliczają się w tle; w pracach wpisanych wcześniej bez dyscypliny przy autorze trzeba ją nadal uzupełnić (menu **operacje → rozbieżności dyscyplin autorów**). Funkcja jest dostępna dla grupy „wprowadzanie danych”. Po kopii warto sprawdzić zmiany w oświadczeniach pracowników albo wykonać import z POL-on za nowy rok, który poprawi różnice. ([#fd719](https://github.com/iplweb/bpp/issues/fd719))
- Instalacja obsługująca kilka uczelni: **komparator PBN** i **komparator publikacji PBN** pokazują tylko rekordy uczelni, pod której adresem się pracuje. Wcześniej liczniki na pulpicie komparatora PBN (m.in. „Nigdy nie wysłane do PBN”, „Publikacje PBN nieistniejące w BPP”, „Publikacje skasowane w PBN, a istniejące w BPP”, „Autorzy w PBN bez odpowiednika w BPP”, „Autorzy skasowani w PBN”, rozbieżności dyscyplin) oraz lista komparatora publikacji obejmowały prace i dane PBN wszystkich uczelni, więc trzeba było otwierać każdy rekord, żeby sprawdzić, czyj jest. Teraz praca BPP należy do uczelni, gdy ma co najmniej jednego autora z jej jednostki (prace wspólne widać u obu uczelni), a publikacja lub naukowiec z PBN — gdy PBN wiąże je z instytucją uczelni albo ich odpowiednik w BPP należy do uczelni. Nad listą widać napis „Pokazuję tylko rekordy uczelni …”, a kafelki prowadzą do list w module redagowania z nowym filtrem „uczelnia: tylko …”, który pokazuje te same rekordy co licznik. Źródła skasowane w PBN, zduplikowani autorzy i komparator źródeł pozostają wspólne. W instalacji z jedną uczelnią nic się nie zmienia. ([#fd720](https://github.com/iplweb/bpp/issues/fd720))
- Deduplikator autorów korzysta z przypisania autorów w PBN. Wcześniej, gdy PBN przy zgłoszeniu publikacji nie rozpoznał autora i założył dla niego pusty rekord osoby (samo imię i nazwisko), import z PBN tworzył w BPP osobnego autora, a deduplikator pokazywał go jako możliwy duplikat z niepełną pewnością (np. 67%) — choć w PBN ta publikacja jest już przypisana do właściwej osoby z POL-on. Teraz w części PBN deduplikatora (główny autor jest na pobranej z PBN liście osób z instytucji), gdy aktualna wersja publikacji kandydata w PBN wymienia osobę głównego autora, karta kandydata pokazuje powód „PBN potwierdza: praca duplikatu przypisana w PBN do głównego autora” i pewność 100%, więc taką parę można scalić od razu (także przyciskiem „Scal wszystkie automatycznie”). Powodu nie ma, gdy kandydat nie ma w BPP własnego identyfikatora osoby w PBN, gdy oba rekordy mają różne ORCID, gdy któraś praca kandydata w PBN wciąż wskazuje jego własną osobę albo gdy główny autor jest osobno autorem tej samej pracy; ocena działa po nowym skanowaniu i na aktualnej kopii danych z PBN. Przy okazji w „Wzbogać z PBN” wiersz autora „do sprawdzenia” z innym identyfikatorem osoby w PBN wskazuje teraz rekord autora w BPP, który ma identyfikator podany przez PBN, z linkiem do deduplikatora autorów. ([#fd727](https://github.com/iplweb/bpp/issues/fd727))


## bpp 202612.1428 (2026-12-16)

### Usprawnienie

- Lista propozycji odpowiedników w repozytorium DSpace ma link „Eksport”: pobiera plik XLSX z porównaniem pracy w BPP (tytuł, rok, DOI, adres) i rekordu w repozytorium (tytuł, rok, DOI, handle, adres), z pewnością dopasowania i decyzją — dla wszystkich propozycji pasujących do bieżących filtrów, np. do przekazania bibliotece do sprawdzenia. ([#dspace-eksport-propozycji-xlsx](https://github.com/iplweb/bpp/issues/dspace-eksport-propozycji-xlsx))
- Wyszukiwanie odpowiedników w DSpace samo wybiera sposób szukania: gdy repozytorium jest małe w porównaniu z BPP (np. 100 pozycji w repozytorium wobec 3000 prac w BPP), pobiera je w całości po 100 pozycji na zapytanie i porównuje z pracami w BPP na miejscu, zamiast pytać repozytorium o każdą pracę osobno. Reguły dopasowania (DOI, tytuł i rok) się nie zmieniają, a przebieg trwa sekundy zamiast godzin. Sposób wyszukiwania i liczba pozycji repozytorium są widoczne na stronie przebiegu. ([#dspace-odpowiedniki-od-repozytorium](https://github.com/iplweb/bpp/issues/dspace-odpowiedniki-od-repozytorium))


## bpp 202612.1427 (2026-12-16)

### Naprawione

- Praca wysłana z BPP do DSpace, dla której repozytorium nie zwróciło handle, ma teraz link „Repozytorium DSpace” zbudowany z UUID rekordu; wyszukiwanie odpowiedników nie proponuje już dla niej jej własnego rekordu w repozytorium. ([#dspace-link-z-uuid](https://github.com/iplweb/bpp/issues/dspace-link-z-uuid))
- Panel administracyjny: na listach słowników „Typy MNiSW”, „Zewnętrzne bazy danych”, „Rzeczowniki” i „Typy identyfikatorów autorów” przy filtrach (np. „ukryty”) znów pokazuje się liczba pasujących pozycji. Dotąd liczby się nie pojawiały, a każde otwarcie takiej listy zapisywało w dzienniku błędów ``NoReverseMatch``. ([#liczniki-filtrow-slownikow](https://github.com/iplweb/bpp/issues/liczniki-filtrow-slownikow))
- Podbito django-grappelli do 5.0.2 z oficjalną poprawką luki GHSA-3647-fpv3-v4gj (lookupy pól powiązanych i autouzupełniania w panelu administracyjnym omijały uprawnienia). Własna łatka BPP na tę lukę została usunięta; testy bezpieczeństwa sprawdzają teraz poprawkę w grappelli. ([#grappelli-502](https://github.com/iplweb/bpp/issues/grappelli-502))

### Dokumentacja

- Dokumentacja słownika „Typy identyfikatorów autorów” (docs/redaktor/autorzy.md) opisuje dokładniej usuwanie: typu, którego używa choć jeden autor, nie da się usunąć ani pojedynczo, ani akcją „Usuń zaznaczone” — system pokazuje listę blokujących identyfikatorów, a dane autorów zostają. Opisuje też, jak schować serwis ze stron autorów bez usuwania go. ([#typy-identyfikatorow-usuwanie](https://github.com/iplweb/bpp/issues/typy-identyfikatorow-usuwanie))

### Usprawnienie

- Nowe ustawienie uczelni „Adres IP serwera repozytorium (połączenie bezpośrednie)” w sekcji DSpace. Gdy serwer BPP nie może połączyć się z repozytorium DSpace pod jego nazwą (np. nazwa wskazuje na adres publiczny, a sieć uczelni nie przepuszcza połączeń na własny adres publiczny), wystarczy wpisać wewnętrzny adres IP serwera DSpace: BPP łączy się z nim bezpośrednio, nadal sprawdzając certyfikat TLS wystawiony na nazwę repozytorium. Linki do repozytorium na stronach prac nie zmieniają się. ([#dspace-adres-ip](https://github.com/iplweb/bpp/issues/dspace-adres-ip))
- Nowe ustawienie uczelni „Repozytorium używa handle” (domyślnie zaznaczone). Gdy repozytorium DSpace nie korzysta z handle (np. ma zaślepkowy prefiks 123456789), BPP nie zapisuje ani nie pokazuje handle rekordów, a link „Repozytorium DSpace” na stronie pracy prowadzi przez UUID rekordu (adres repozytorium/items/UUID). ([#dspace-uzywa-handle](https://github.com/iplweb/bpp/issues/dspace-uzywa-handle))


## bpp 202612.1426 (2026-12-14)

### Naprawione

- Baner zapowiedzi przerwy technicznej nie ma już skryptu inline — licznik działa z pliku statycznego, więc strony autora, źródła, uczelni, logowania i raportu autorów (i każda inna) nie wywołują raportów ostrej polityki CSP także w czasie zapowiedzianej przerwy. Testy sprawdzają te strony w przeglądarce pod wymuszaną ostrą polityką CSP, a formularz i wynik raportu autorów dołączyły do testu stron bez skryptów inline. ([#csp-skrypty-inline](https://github.com/iplweb/bpp/issues/csp-skrypty-inline))
- Eksport do DSpace: aktualizacja rekordu nie kasuje już w DSpace pól, których BPP dla tej pracy nigdy nie wysłało (np. wydawcy dopisanego w repozytorium do artykułu, gdy pole wydawcy jest zmapowane dla książek). Przed aktualizacją BPP porównuje rekord w DSpace z ostatnią udaną wysyłką: gdy ktoś zmienił w repozytorium pole zarządzane przez BPP, rekord nie jest wysyłany, a na liście „Wysyłki do DSpace” pojawia się konflikt (kolumna i filtr „Konflikt z DSpace”) z podglądem różnic i przyciskiem „Wyślij mimo zmian w DSpace (nadpisz)”. Skasowanie np. streszczenia w BPP nadal usuwa je z DSpace. ([#dspace-konflikty](https://github.com/iplweb/bpp/issues/dspace-konflikty))
- Eksport do DSpace nie wysyła prac o statusie korekty ukrytym na stronach BPP (ustawienie „podgląd” w „Ukryj status korekty”) — ani nowych, ani aktualizacji. Wynik wysyłki ma status „wstrzymano” z wyjaśnieniem (a gdy praca jest już w repozytorium — z informacją, że nie została stamtąd wycofana), a w logu serwera pojawia się ostrzeżenie. ([#dspace-ukryte-statusy](https://github.com/iplweb/bpp/issues/dspace-ukryte-statusy))
- Raportowanie błędów z przeglądarki: gdy paczka skryptów strony się nie wczyta, do GlitchTipa trafia jedno zgłoszenie „Paczka skryptów strony nie zadziałała (brak jQuery)” z adresem i statusem HTTP, bez dziesiątek wtórnych „$ is not defined” / „jQuery is not defined”, które wcześniej tworzyły osobny błąd dla każdej strony. ([#glitchtip-skutki-braku-paczki](https://github.com/iplweb/bpp/issues/glitchtip-skutki-braku-paczki))
- Poprawiono metadane dla Google Scholar i menedżerów bibliografii na stronie publikacji. Dotąd: link z pola „WWW” (np. do Scopusa albo sklepu) był podawany jako plik PDF pracy, redaktorzy byli podawani jako autorzy, numer zeszytu nie trafiał do metadanych, strony zapisane z półpauzą, „s.”/„p.” albo numerem artykułu rozbijały się błędnie, a objętość książki była podawana jako numer strony, język był podawany polskim skrótem („ang.”, „pol.”), rozdział nie wskazywał tytułu książki, referat — nazwy konferencji, a zamiast źródła potrafił pojawić się napis „Brak źródła po stronie PBN”; tytuły ze znakami specjalnymi (np. „&”, „ç”) były zapisane z uszkodzonymi encjami. Teraz: PDF jest wskazywany tylko wtedy, gdy plik leży w tej samej witrynie co strona publikacji (linki zewnętrzne są podawane jako powiązane strony), redaktorzy są osobno (praca zbiorowa jest cytowana po redaktorach), podawane są numer zeszytu, poprawne strony albo numer artykułu, liczba stron książki, kod języka wg BCP 47 (np. „en”), tytuł książki dla rozdziału, nazwa konferencji, uczelnia dla doktoratów i habilitacji oraz ORCID autorów, a tytuły i streszczenia są czystym tekstem. ([#google-scholar-metadane](https://github.com/iplweb/bpp/issues/google-scholar-metadane))
- Importer publikacji: gdy serwer głównego źródła (CrossRef, PBN, DSpace) nie odpowiada albo nie da się z nim połączyć, redaktor widzi komunikat z nazwą tego źródła i rodzajem błędu (np. „Nie udało się połączyć z CrossRef (ConnectionError)”), zamiast ogólnego „Problem dostawcy”. Ekran błędu podpowiada wtedy, że źródło chwilowo nie odpowiada, i nie proponuje już „Popraw i pobierz ponownie”, bo identyfikator jest dobry — wystarczy „Spróbuj ponownie”. Błąd trafia do monitoringu jako ostrzeżenie, a nie jako awaria zadania. ([#importer-blad-polaczenia-dostawcy](https://github.com/iplweb/bpp/issues/importer-blad-polaczenia-dostawcy))
- Importer publikacji nie ufa już ślepo numerom ORCID i identyfikatorom osób z PBN podanym w danych źródła. Gdy taki identyfikator wskazuje w BPP autora o wyraźnie innym nazwisku lub imieniu (np. wydawca podał w CrossRef zamienione ORCID-y współautorów albo odczyt PDF przypisał ORCID jednej osoby także następnej), pozycja nie jest dopasowywana automatycznie do tamtego autora, nad tabelą w kroku „Autorzy” pojawia się ostrzeżenie z listą takich pozycji, a „Utwórz nowego autora” tworzy nowy rekord bez błędnego ORCID-u zamiast z powrotem podpinać cudzy. Zbiorcze „Ustaw ORCID” pomija numery powtórzone przy różnych osobach albo należące w BPP do kogoś innego.
  Numery ORCID są porównywane bez względu na wielkość liter (końcowe „x” i „X”), więc importer nie utworzy drugiego autora z tym samym ORCID-em.
  Przycisk „ORCID” przy pojedynczej pozycji listy autorów podlega tym samym warunkom co zbiorcze „Ustaw ORCID”.
  Komunikat o błędnym ORCID-zie mówi, skąd ORCID pochodzi (Crossref, plik PDF odczytany przez GROBID, praca w PBN) i czy w BPP ma go już jakiś autor; przycisk zbiorczy nazywa się „Ustaw ORCIDy na podstawie danych z … osobom bez ORCIDów w bazie BPP”.
  Import z pliku PDF z numerem DOI porównuje numery ORCID odczytane z PDF-a z Crossrefem. Rozbieżności widać w tabeli na kroku „Sprawdź w innych źródłach”, przed dopasowaniem autorów. Gdy Crossref podaje ORCID z PDF-a przy innej osobie (GROBID potrafi przypisać ORCID sąsiedniego autora), importer bierze ORCID z Crossrefu.
  Przy odczycie PDF-a ten sam ORCID przypisany przez GROBID kilku osobom zostaje tylko przy pierwszej z nich. ([#importer-bledny-orcid](https://github.com/iplweb/bpp/issues/importer-bledny-orcid))
- Importer publikacji nie wywraca się już, gdy ta sama osoba jest dopasowana do dwóch pozycji listy autorów z tym samym typem odpowiedzialności (np. autor zdublowany w metadanych źródła albo ręcznie przypisany dwa razy). Dotąd tworzenie pracy kończyło się błędem „Ten autor z tym typem odpowiedzialności jest już przypisany do rekordu” i publikacja nie powstawała. Teraz krok „Autorzy” (i przycisk „Utwórz”) nie pozwala przejść dalej, wskazuje osobę oraz numery pozycji do poprawy i oznacza te wiersze w tabeli autorów czerwoną ramką (poprawka: dopasować pozycję do właściwej osoby, zmienić jej typ na redaktora albo ją usunąć), a gdy taka lista mimo to trafi do tworzenia rekordu, powtórzona pozycja jest pomijana i na ekranie „Publikacja utworzona” pojawia się ostrzeżenie. ([#importer-duplikat-autora](https://github.com/iplweb/bpp/issues/importer-duplikat-autora))
- Zadania w tle importera publikacji mają limit czasu: pobieranie i tworzenie pracy po 10 minutach, import wielu DOI po 4 godzinach zostaje przerwany, a sesja dostaje status „Błąd importu” z komunikatem, że zadanie trwało zbyt długo — zamiast wisieć bez końca. ([#importer-limit-czasu](https://github.com/iplweb/bpp/issues/importer-limit-czasu))
- Importer publikacji: przycisk „Utwórz brakujących autorów” nie przypisuje już dwóch różnych osób do jednego autora tylko dlatego, że źródło podało im ten sam (błędny) ORCID. Tak jak przy tworzeniu pojedynczego autora, autor utworzony dla jednej pozycji jest użyty ponownie tylko dla pozycji o zgodnym imieniu i nazwisku; pozostałe osoby dostają własnych autorów bez cudzego ORCID-u. ([#importer-orcid-zbiorczo](https://github.com/iplweb/bpp/issues/importer-orcid-zbiorczo))
- Importer publikacji: ponowne utworzenie pracy z sesji, która już ją utworzyła, wymaga teraz wyraźnego potwierdzenia. „Spróbuj ponownie” po błędzie w etapie po utworzeniu rekordu (np. przy dodawaniu do kolejki eksportu PBN) nie tworzy już po cichu drugiego rekordu, tylko pokazuje stronę „Ta sesja utworzyła już pracę” z odnośnikiem do niej (albo informacją, że jest w koszu lub już nie istnieje) i przyciskiem „Utwórz pracę ponownie”; ten sam przycisk jest na stronie zakończonego importu — przydaje się, gdy pracę skasowano w BPP i trzeba ją wprowadzić drugi raz. Zapis kroku kreatora wysłany ze starej karty w trakcie tworzenia pracy albo po jego zakończeniu nie cofa już statusu sesji. ([#importer-ponowne-utworzenie](https://github.com/iplweb/bpp/issues/importer-ponowne-utworzenie))
- Menu przycisku „Pokaż wszystkie publikacje” na stronie wydawcy liczy książki i rozdziały tak samo jak wyszukiwarka, do której prowadzi — przy statusach ukrytych tylko w wyszukiwarce menu nie pokazuje już np. „Książki (1)”, po których kliknięciu nie ma wyników. ([#menu-wydawcy-liczby](https://github.com/iplweb/bpp/issues/menu-wydawcy-liczby))
- Strona publikacji nie kończy się już błędem serwera, gdy praca ma uszkodzony adres WWW (np. z niedomkniętym nawiasem w nazwie hosta, jaki potrafi przyjść z importu) — taki adres jest pomijany przy wyznaczaniu ``citation_pdf_url``. ([#metadane-uszkodzony-adres](https://github.com/iplweb/bpp/issues/metadane-uszkodzony-adres))
- Na serwerze z kilkoma uczelniami autor przypisany do jednostki obcej innej uczelni dostaje w importerze publikacji (i w podpowiedzi jednostki w module redagowania) jednostkę obcą uczelni, w której powstaje praca. Wcześniej importer brał cudzą jednostkę obcą i odmawiał utworzenia pracy niezrozumiałym komunikatem o jednostce, która nie przyjmuje afiliacji. ([#obca-jednostka-innej-uczelni](https://github.com/iplweb/bpp/issues/obca-jednostka-innej-uczelni))
- Podpowiedzi autorów (lista rozwijana przy wyborze autora w module redagowania i w importerze publikacji) pokazują autorów w kolejności: najpierw z naszej uczelni, potem z innych uczelni federacji (na serwerze z kilkoma uczelniami), potem dawnych pracowników, na końcu autorów spoza uczelni. Przypisanie do jednostki obcej nie zalicza już autora do pracowników uczelni. Przy przewijaniu długiej listy nagłówek grupy nie powtarza się, a w importerze lista nie dociąga w kółko tych samych pierwszych wyników. ([#podpowiedzi-autorow-grupy](https://github.com/iplweb/bpp/issues/podpowiedzi-autorow-grupy))
- Strona autora nie pokazuje już osobom bez uprawnień redakcyjnych informacji pochodzących wyłącznie z prac o statusie korekty ukrytym na podglądzie: ranking najczęstszych współautorów liczy wspólne prace tylko spośród widocznych, filtry „Lata” i „Jednostki” w wyszukiwarce na profilu nie podsuwają lat i jednostek z ukrytych prac, a sekcje „Cytowania” i „Stopnie naukowe” pomijają ukryte prace. Redakcja nadal widzi wszystko. ([#profil-autora-ukryte-statusy](https://github.com/iplweb/bpp/issues/profil-autora-ukryte-statusy))
- Szkic artykułu z Aktualności (albo artykuł z datą publikacji w przyszłości) nie jest już widoczny pod swoim adresem dla osób, które znają jego slug — odwiedzający dostają stronę „nie znaleziono”. Użytkownik z uprawnieniem do edycji artykułów nadal widzi taki artykuł, z oznaczeniem, że to podgląd niewidoczny publicznie. Artykuły z przyszłą datą publikacji nie pojawiają się też na liście aktualności przed tą datą. ([#artykul-szkic-404](https://github.com/iplweb/bpp/issues/artykul-szkic-404))
- Strona autora: sekcja „Osiągnięcia naukowe” (dane pobierane z RAD-on) jest
  teraz w ramce, tak jak pozostałe sekcje profilu (afiliacja, cytowania,
  statystyki itd.). Wcześniej była to jedyna sekcja wyświetlana bez ramki i tła.
  Gdy RAD-on nie zwraca dla autora żadnych osiągnięć, sekcja nadal znika
  w całości — nie zostaje po niej pusta ramka. Bez zmian pozostaje sposób
  pobierania danych, warunek wyświetlania (sekcja tylko dla autorów z ORCID)
  oraz to, że sekcja zajmuje całą szerokość strony. ([#fd712](https://github.com/iplweb/bpp/issues/fd712))
- Przycisk „Pokaż na stronie” przy artykule (Aktualności) w module redagowania kończył się błędem serwera; teraz otwiera artykuł na stronie uczelni — tej, pod której adresem pracuje redaktor, a gdy artykuł nie jest na niej widoczny, na stronie uczelni, do której jest przypisany. ([#glitchtip-bpp-44](https://github.com/iplweb/bpp/issues/glitchtip-bpp-44))
- Gdy serwer jest zalewany zapytaniami (np. przez automat pobierający strony) i brakuje wolnych połączeń z bazą danych, odwiedzający dostaje teraz stronę „Serwer jest chwilowo przeciążony, spróbuj za chwilę” (kod HTTP 503 z nagłówkiem ``Retry-After``, domyślnie 30 sekund) zamiast strony błędu 500. Taka sytuacja nie jest już zgłaszana jako błąd do systemu zgłoszeń błędów (GlitchTip, Rollbar) — trafia tylko jako ostrzeżenie do logu. Czas w ``Retry-After`` ustawia zmienna ``DJANGO_BPP_DB_POOL_RETRY_AFTER``. Pozostałe błędy bazy danych są zgłaszane jak dotąd. ([#pula-polaczen-503](https://github.com/iplweb/bpp/issues/pula-polaczen-503))
- Przy wyczerpanej puli połączeń z bazą strona odpowiada „Serwer chwilowo przeciążony” (HTTP 503 z ``Retry-After``) także wtedy, gdy pula wyczerpie się jeszcze przed widokiem (np. przy rozpoznawaniu domeny uczelni) — wcześniej w takim przypadku był błąd 500. O przeciążeniu (wyczerpanej puli połączeń) GlitchTip dostaje teraz ostrzeżenie — najwyżej jedno na 15 minut, żeby nie zalewać alertami. ([#pula-polaczen-503-przed-widokiem](https://github.com/iplweb/bpp/issues/pula-polaczen-503-przed-widokiem))

### Dokumentacja

- ``make pr PR=<N>`` uruchamia serwer PR-a na porcie równym numerowi PR-a (np. http://localhost:1388/), a gdy jest zajęty — na tej samej liczbie z „1” z przodu (np. 11388) — łatwiej rozpoznać, który stack jest którym. ([#make-pr-port](https://github.com/iplweb/bpp/issues/make-pr-port))

### Usprawnienie

- Moduł redagowania na telefonie i w wąskim oknie: formularze nie wychodzą już poza ekran. Poniżej 768 px etykieta pola stoi nad polem, a pole zajmuje całą szerokość; pasek zakładek (np. w formularzu uczelni) zawija się do kolejnych wierszy; tabelki powiązań przewijają się poziomo w swojej ramce zamiast rozpychać stronę; przyciski zapisu zawijają się bez zmniejszania. Na liście rekordów wyszukiwarka i filtr stoją jedno pod drugim. Na szerokim ekranie (od 1024 px) wygląd się nie zmienia. ([#admin-waskie-ekrany](https://github.com/iplweb/bpp/issues/admin-waskie-ekrany))
- Nowy publiczny adres ``/bpp/autor/orcid/<ORCID>/`` przekierowuje na stronę autora o tym ORCID (wielkość liter bez znaczenia, przyjmuje też pełny adres https://orcid.org/…); gdy takiego autora nie ma albo jego strona jest schowana — 404. Eksport do DSpace może wysyłać przy każdym autorze identyfikator z BPP i ORCID w polu authority (``bpp:<id>|orcid:<ORCID>``), dzięki czemu repozytorium linkuje do strony autora w BPP. Przełącznik „Wysyłaj identyfikatory autorów (authority)” jest w ustawieniach uczelni, w części „Repozytorium DSpace”, domyślnie wyłączony — włącz go dopiero, gdy pole autora jest w DSpace kontrolowane słownikiem. ([#dspace-authority-autorow](https://github.com/iplweb/bpp/issues/dspace-authority-autorow))
- Eksport do DSpace wysyła dyscypliny autorów pracy w ``dc.subject`` w formacie słownika „dyscypliny” repozytoriów IPLWeb (pełna ścieżka, np. „Dziedzina nauk inżynieryjno-technicznych::inżynieria bezpieczeństwa”), dzięki czemu prace z BPP widać w DSpace w przeglądaniu po dziedzinach i dyscyplinach. Dyscypliny są rozpoznawane po kodzie, nie po nazwie; dyscypliny spoza klasyfikacji 2022 są pomijane. Można to wyłączyć w „Mapowanie pól BPP → DSpace” (pozycja „Dyscypliny”). Prace wysłane wcześniej dostaną dyscypliny przy następnej wysyłce. ([#dspace-dyscypliny](https://github.com/iplweb/bpp/issues/dspace-dyscypliny))
- Eksport do DSpace wysyła adres strony pracy w BPP (absolutny, z domeną uczelni), dzięki czemu w repozytorium widać odnośnik zwrotny do BPP. Domyślnie trafia do pola ``dc.identifier.bpp`` — tylko wtedy, gdy to pole jest w zapisanym rejestrze pól DSpace uczelni (mają je repozytoria wdrażane przez IPLWeb; standardowy DSpace go nie ma i wtedy adres nie jest wysyłany). Można go też skierować do innego pola w „Mapowanie pól BPP → DSpace” (pozycja „Adres pracy w BPP (strona rekordu)”). Ponieważ zmieniają się wysyłane metadane, prace wysłane wcześniej zostaną zaktualizowane w DSpace przy najbliższej wysyłce. ([#dspace-link-do-bpp](https://github.com/iplweb/bpp/issues/dspace-link-do-bpp))
- Sekcja „Repozytorium DSpace” w formularzu edycji pracy to teraz jedna lista par uczelnia — link do pracy w repozytorium, ze wszystkimi znanymi linkami niezależnie od źródła: praca wysłana z BPP ma w wierszu uczelni klikalny link z dopiskiem „wysłano z BPP” (zamiast pustego pola i osobnego „Zobacz w repozytorium” pod spodem), link wpisany ręcznie albo znaleziony automatycznie można zmienić lub usunąć, a gdy linku nie ma — wpisać. Wyszukiwanie linków dla wszystkich prac uruchamia się teraz przyciskiem „Znajdź linki do prac w repozytorium” na zakładce „DSpace” formularza uczelni (gdy uczelnia ma zapisany adres API DSpace), a nie z formularza pracy. ([#dspace-linki-pracy](https://github.com/iplweb/bpp/issues/dspace-linki-pracy))
- Eksport do DSpace: mapowanie pól BPP na pola metadanych DSpace można zmienić w ustawieniach uczelni (nowa zakładka „DSpace”, tabela „Mapowanie pól BPP → DSpace”) — wskazać inne pole (np. ze schematu ``local``), wyłączyć wysyłanie pola albo włączyć pola dodatkowe (e-ISSN, e-ISBN, adresy WWW, PubMed ID, tom, strony i inne). Nazwy pól są sprawdzane w rejestrze metadanych DSpace i podpowiadane przy wpisywaniu. Bez konfiguracji eksport działa jak dotąd. Listę pól z rejestru DSpace BPP pobiera po zmianie adresu, loginu lub hasła DSpace (sprawdzając przy tym logowanie) albo przyciskiem „Autoryzuj ponownie” i trzyma w bazie, więc formularz uczelni zapisuje się szybko; próbne połączenie z PBN przy zapisie idzie tylko po zmianie konfiguracji PBN. ([#dspace-mapowanie-pol](https://github.com/iplweb/bpp/issues/dspace-mapowanie-pol))
- Eksport do DSpace wysyła redaktorów (typ odpowiedzialności „redaktor” i „redaktor tłumaczenia”) do osobnego pola ``dc.contributor.editor`` zamiast razem z autorami do ``dc.contributor.author``. W mapowaniu pól uczelni jest nowe pole źródłowe „Redaktorzy”; uczelnia z wyłączonym wysyłaniem autorów ma po aktualizacji wyłączonych także redaktorów. Przy włączonym przełączniku „Wysyłaj identyfikatory autorów (authority)” redaktorzy też dostają identyfikator BPP i ORCID. ([#dspace-redaktorzy-editor](https://github.com/iplweb/bpp/issues/dspace-redaktorzy-editor))
- Eksport do DSpace: rekord może trafić do kilku kolekcji naraz. Nowe „Reguły kolekcji DSpace” (Dane systemowe; grupa „eksport do DSpace” — menu DSpace) wskazują dodatkową kolekcję dla rekordów spełniających zapytanie w składni „Szukaj zapytaniem” (np. ``jezyk.skrot = "en"`` → kolekcja prac anglojęzycznych); strona reguły pokazuje, ile rekordów pasuje. Przy wysyłce BPP mapuje item do tych kolekcji w DSpace i odmapowuje z tych, które sam dodał, gdy reguła przestaje pasować — mapowań zrobionych ręcznie w DSpace nie rusza. Kolekcja właścicielska nadal wynika z mapowania charakteru formalnego. Przycisk „Zastosuj do wysłanych rekordów” (na stronie reguły, akcja na liście reguł oraz „Przelicz wszystkie wysłane rekordy uczelni”) uzgadnia przypięcia już wysłanych prac w tle, bez ponownej wysyłki metadanych, po potwierdzeniu na stronie z liczbą rekordów; wynik (dodane, usunięte, błędy) widać na liście przebiegów przeliczeń. Reguły uczelni są też wymienione w formularzu uczelni, na zakładce „DSpace”, z przyciskami „Przejdź”. Mapowania i reguły zapamiętują nazwę kolekcji DSpace (tabelki pokazują ją bez odpytywania DSpace), a komunikat po „Wyślij do DSpace” podaje, ile prac trafiło do której kolekcji, np. „Artykuły — 2 prace; English publications — 1 praca”. Naprawiono aktualizację prac już wysłanych do DSpace: zmiany nie docierały do repozytorium (BPP zgłaszał „zaktualizowano”, a DSpace dostawał nic) — teraz trafiają, a pola skasowane w BPP są w DSpace czyszczone (tylko te z mapowania pól; wpisane ręcznie w DSpace zostają). ([#dspace-reguly-kolekcji](https://github.com/iplweb/bpp/issues/dspace-reguly-kolekcji))
- Eksport do DSpace: przeniesienie do kosza pracy wysłanej z BPP wycofuje jej rekord w repozytorium DSpace (withdraw — handle zostaje, rekord znika z wyszukiwania), a przywrócenie z kosza przywraca go (reinstate). Operacja idzie w tle i jest ponawiana, gdy DSpace nie odpowiada; usunięcie w BPP przechodzi zawsze. Stan i ostatni błąd widać na liście „Wysyłki do DSpace” (kolumna i filtr „Wycofany z repozytorium”), a pracy w koszu nie da się wysłać ponownie. Odpowiedniki prac niewysłanych z BPP nie są ruszane. ([#dspace-wycofanie-z-kosza](https://github.com/iplweb/bpp/issues/dspace-wycofanie-z-kosza))
- Czytelniejsze kafelki wyboru źródła danych w importerze publikacji: większe kafle (trzy w rzędzie dopiero na szerokim ekranie), duża ikona, pod nią tytuł, pod nim opis zwykłą czcionką i bez urwanych linii; po najechaniu kafel nie jest już cały pogrubiony i podkreślony. ([#importer-kafelki](https://github.com/iplweb/bpp/issues/importer-kafelki))
- Importer publikacji: na górze każdego kroku importu są zakładki kroków (Pobranie, Inne źródła, Dane pracy, Klasyfikacja, Źródło/Wydawca, Autorzy, Punktacja, Przegląd) — kroki zrobione można kliknąć, bieżący jest wyróżniony, dalsze są wyszarzone, a krok z problemem blokującym (np. niedopasowani albo zdublowani autorzy) ma czerwony znacznik. Zakładki zastąpiły nagłówki „Krok 1/2/3/4” i są też na ekranach pobierania, tworzenia pracy i błędu importu. Dawna „Weryfikacja” jest podzielona na dwa kroki: „Dane pracy” pokazują pobrane pola, a „Klasyfikacja” to formularz (rodzaj rekordu, rok, charakter formalny, typ MNiSW, język). Na dole każdego kroku jest ten sam pasek: „Wstecz” po lewej, „Dalej” (na końcu „Utwórz pracę”) po prawej, a pod nim linki „Powrót do listy” i „Porzuć import”; akcje pomocnicze kroku „Autorzy” (tworzenie niedopasowanych autorów, ustawianie ORCID-ów, „Sprawdź ponownie”) są pod tabelą, przy komunikacie o blokadzie. Panele z polami formularzy mają jednakowy wewnętrzny margines. Po utworzeniu pracy kroki importu można przejrzeć w trybie tylko do odczytu, z odnośnikiem do utworzonego rekordu — pola (także listy z wyszukiwaniem) są wyłączone, wiersze autorów nie otwierają okna edycji, a kroki nie proponują pobierania danych z CrossRef ani z PBN.
  Sesji importu, z której utworzono już pracę, nie da się zmienić także po stronie serwera — wcześniej formularz kroku wysłany ze starej karty przeglądarki mógł cofnąć jej stan i doprowadzić do utworzenia drugiego rekordu. Strona nieudanego importu ma nagłówek „Import publikacji nie powiódł się” zamiast „Trwa import publikacji”, a przycisk „Edytuj w module redagowania” po imporcie patentu prowadzi do właściwego rekordu. ([#importer-zakladki](https://github.com/iplweb/bpp/issues/importer-zakladki))
- Krótsze adresy stron publikacji: zamiast całego tytułu, nazwy źródła i nazwisk autorów wielkimi literami adres zawiera początek tytułu (do 70 znaków, ucięty na granicy słowa) małymi literami i numer rekordu, np. ``/bpp/rekord/differential-expression-of-tgf-b1-tgf-b2-and-tgf-b3-across-who-grades-6-9340/``. Adres nie zmienia się już po zmianie autorów czy źródła. Wszystkie dotychczasowe adresy działają dalej — przekierowują (301) na nowy, także adresy ``/bpp/rekord/<typ>,<id>/``. Po aktualizacji BPP przelicza adresy istniejących rekordów sam, w tle. Wejścia na dawne adresy są liczone: w module redagowania „Dawne adresy stron” (Administracja) widać liczbę wejść i datę ostatniego, więc łatwo sprawdzić, czy stare linki są jeszcze używane. Mapa strony podaje nowe adresy. ([#krotkie-slugi-rekordow](https://github.com/iplweb/bpp/issues/krotkie-slugi-rekordow))
- Na stronie publikacji, w karcie „Szczegóły publikacji”, jest link „Pokaż pełny rekord (Dublin Core)”: otwiera osobną stronę z tabelą metadanych pracy w formacie Dublin Core (pole DC i wartość), tak jak „Pokaż pełny rekord” w repozytorium DSpace; link „Pokaż prosty rekord” wraca do strony publikacji. Tabela zawiera te same pola, które BPP wysyła do DSpace, z uwzględnieniem mapowania pól ustawionego dla uczelni. Stary adres pełnego rekordu (sprzed zmiany tytułu) przekierowuje na bieżący, jak zwykła strona publikacji. ([#pelny-rekord-dublin-core](https://github.com/iplweb/bpp/issues/pelny-rekord-dublin-core))
- Strona autora nie pokazuje już elementów, które przy małym dorobku nic nie wnoszą: autor bez prac nie ma wyszukiwarki, raportu ani eksportu, a autor z jedną pracą — wyszukiwarki (wystarcza przycisk „Pokaż wszystkie prace”); w wyszukiwarce znika filtr lat przy jednym roku i filtr jednostek przy jednej jednostce. Kafle „łączny Impact Factor” i „łącznie punktów MNiSW” z wartością 0 znikają, a pozostałe się rozciągają. Wykres w latach z jednym niezerowym rokiem nie jest pokazywany. „Najczęstsi współautorzy” znikają, gdy autor ma jedną pracę albo każdy współautor ma z nim tylko jedną wspólną pracę. Autor bez innych identyfikatorów niż BPP ID nie ma osobnej sekcji „Identyfikatory” — BPP ID zostaje drobnym tekstem. Przycisk „Raport za rok” dotyczy ostatniego roku, w którym autor ma prace, a nie zawsze bieżącego. ([#profil-puste-sekcje](https://github.com/iplweb/bpp/issues/profil-puste-sekcje))
- Strona autora nie pokazuje już sekcji „Statystyki wg charakteru”, gdy wszystkie prace autora mają ten sam charakter formalny — tabelka z jednym wierszem („Artykuł w czasopiśmie — 1”) powtarzała tylko liczbę prac z podsumowania. Sąsiednia sekcja zajmuje wtedy zwolnione miejsce, tak jak przy innych pustych sekcjach. ([#profil-statystyki-jeden-charakter](https://github.com/iplweb/bpp/issues/profil-statystyki-jeden-charakter))
- Strony źródła i wydawcy mają ten sam przycisk „Pokaż wszystkie publikacje” co strony autora i jednostki: duży, w kolorze głównym, z liczbą prac i rozwijanym menu (prace z lat, według typu i charakteru, przejście do wyszukiwarki z filtrami). U wydawcy książki i rozdziały są teraz pozycjami tego menu zamiast osobnych przycisków obok. Na stronie wydziału przycisk ma ten sam wygląd co na stronie jednostki. ([#przycisk-prac-zrodlo-wydawca](https://github.com/iplweb/bpp/issues/przycisk-prac-zrodlo-wydawca))
- Numery telefonów na stronie autora i na stronie jednostki są klikalne: na telefonie kliknięcie od razu dzwoni, a na komputerze otwiera aplikację do dzwonienia ustawioną w systemie (np. Teams). Numer wewnętrzny zapisany po numerze głównym („wew. 12”) przekazywany jest jako numer wewnętrzny. ([#telefon-klikalny](https://github.com/iplweb/bpp/issues/telefon-klikalny))
- Formularz uczelni w module redagowania (Dane systemowe → Uczelnie) jest podzielony
  na zakładki: Ogólne, Wygląd, Rekord, Profil, Druk, Redakcja, Ewaluacja,
  PBN, Udostępnianie danych, Integracje i Adnotacje. Długą sekcję „Strona wizualna”
  rozbito na mniejsze (logo i nawigacja, strona główna, jednostki i wydziały,
  autorzy i przeglądanie danych, rankingi i raporty slotów, wyszukiwanie).
  Po zapisie z błędem otwiera się zakładka z błędem, a „Zapisz i kontynuuj edycję”
  wraca na tę samą zakładkę. ([#uczelnia-zakladki](https://github.com/iplweb/bpp/issues/uczelnia-zakladki))
- Formularz uczelni w adminie: w zakładkach wszystkie sekcje są rozwinięte — także „Adnotacje” i tabele liczb N, które dotąd trzeba było rozwijać kliknięciem. ([#uczelnia-zakladki-rozwiniete](https://github.com/iplweb/bpp/issues/uczelnia-zakladki-rozwiniete))
- Na publicznej stronie publikacji z DOI można wyświetlać — obok znaczka Altmetric — znaczki metryk Dimensions (cytowania), PlumX (Plum Print) i scite (Smart Citations); każdy włącza się osobno w module redagowania: Uczelnia → zakładka „Rekord” → sekcja „Strona rekordu” (domyślnie wyłączone; przed włączeniem warto sprawdzić warunki serwisów opisane w dokumentacji „Znaczki metryk”). Znaczki (razem z Altmetric) stoją w osobnej karcie „Cytowania i wzmianki” na stronie rekordu, która się nie pokazuje, gdy żaden serwis nie ma danych. W ustawieniach strony rekordu można wybrać wygląd znaczka PlumX (kwiatek, mały znaczek, podsumowanie, pełna lista) oraz wszystkie kształty znaczka Altmetric udostępniane przez Altmetric (pączki, znaczki z wynikiem, paski, sam tekst). Pod obiema listami wyglądu widać podgląd wybranego znaczka, zmieniający się od razu po wybraniu innej opcji. ([#znaczki-metryk-dimensions-plumx-scite](https://github.com/iplweb/bpp/issues/znaczki-metryk-dimensions-plumx-scite))
- Kolejność linków w karcie „Linki zewnętrzne” na stronie pracy można teraz ustawić samodzielnie. Wcześniej była stała: PBN i profil instytucji na górze, potem DOI, PubMed, PMC, strona WWW, a link do repozytorium uczelni zawsze na samym dole. Teraz w ustawieniach uczelni (nowa zakładka „Rekord”, pole „Kolejność linków zewnętrznych”) administrator przeciąga kafelki, aby ustalić kolejność, i odznacza „pokazuj”, aby ukryć dany rodzaj linku (np. „Profil instytucji w PBN”). Na tej samej zakładce można zmienić napis linku do repozytorium („Etykieta linku do repozytorium”, np. „Repozytorium eRIKA” zamiast „Repozytorium DSpace”) oraz tekst pod nim („Podpis pod etykietą linku do repozytorium”, domyślnie nazwa uczelni). Zmiany widać od razu po zapisaniu. Uczelnie korzystające już z BPP zachowują dotychczasową kolejność, dopóki jej nie zmienią; w nowych instalacjach domyślnie jest: repozytorium uczelni, DOI, strona WWW, surowe dane badawcze, PubMed, PMC, profil instytucji, PBN.

  Nowe pole „Surowe dane badawcze” w wydawnictwach ciągłych i zwartych oraz w pracach doktorskich i habilitacyjnych (sekcja „Ekstra informacje” formularza rekordu): link albo sam DOI zbioru danych, na których oparto pracę, np. zbioru w repozytorium RepOD (``10.18150/ABCDEF`` albo ``https://doi.org/10.18150/ABCDEF``). Na stronie pracy pojawia się w karcie „Linki zewnętrzne” jako osobny link „Surowe dane badawcze”, którego miejsce i widoczność ustawia się tak jak pozostałych linków (u uczelni korzystających już z BPP trafia na koniec listy). Link jest też w REST API (pole ``dane_badawcze``), w metadanych strony pracy i w eksporcie do DSpace (``dc.relation.uri``). Do PBN nie jest wysyłany, bo PBN nie ma takiego pola. Patenty tego pola nie mają. ([#fd707](https://github.com/iplweb/bpp/issues/fd707))
- Profile autora w dowolnych serwisach zewnętrznych, definiowanych przez administratora, i ustawiana przez uczelnię kolejność identyfikatorów na stronie autora. Dotąd przy autorze dało się wpisać tylko identyfikatory z zamkniętej listy pól (Web of Science, Scopus, Google Scholar, profil w portalu uczelni), a każdy kolejny serwis wymagał aktualizacji systemu. Teraz w menu „Dane systemowe” jest słownik „Typy identyfikatorów autorów”: każdy typ ma nazwę, szablon adresu profilu ze znacznikiem ``{id}`` (np. ``https://mostwiedzy.pl/pl/{id}`` albo ``https://scholar.google.com/citations?user={id}``), opcjonalny wzorzec sprawdzający format identyfikatora i podpowiedź. Na start słownik zawiera Web of Science ResearcherID, Scopus Author ID, Google Scholar, Profil w portalu uczelni, Ludzi Nauki, Most Wiedzy, OpenAlex i ResearchGate — kolejne serwisy administrator dodaje sam. Wartości wpisane wcześniej w polach Web of Science, Scopus, Google Scholar i „Adres profilu w portalu uczelni” zostały przeniesione do słownika automatycznie, a etykieta linku do portalu uczelni z konfiguracji uczelni stała się nazwą typu „Profil w portalu uczelni” (zmienia się ją teraz w słowniku). Identyfikatory wpisuje się w tabeli „Profile w innych serwisach” w formularzu autora („Autorzy” i „Profile autorów”), a autor może je wpisać sam na stronie „Mój profil”. Można wkleić cały adres profilu: gdy pasuje do szablonu, zapisuje się sam identyfikator — także z adresów z dodatkowymi parametrami, np. z ``https://scholar.google.com/citations?user=qc6CJjYAAAAJ&hl=pl`` zapisze się ``qc6CJjYAAAAJ``; gdy nie pasuje — zapisuje się cały adres, do którego prowadzi wtedy odnośnik. Kolejność kafli w sekcji „Identyfikatory” na stronie autora — razem z ORCID, PBN, numerem w systemie kadrowym i BPP ID — ustawia się przeciąganiem na liście słownika, a uczelnia może ustawić własną w „Struktura → Uczelnia”, zakładka „Profil”, pole „Kolejność identyfikatorów na stronie autora” (w instalacji z kilkoma uczelniami — każda swoją). Tam też, odznaczając „pokazuj” przy kafelku, uczelnia może schować dowolny identyfikator (także ORCID, PBN, numer kadrowy czy BPP ID) ze stron autorów; gdy autorowi nie zostanie żaden widoczny identyfikator, sekcja „Identyfikatory” znika. Typu używanego przez choćby jednego autora nie da się usunąć ze słownika, a wpisów ORCID, PBN, system kadrowy i BPP ID — w ogóle (można zmienić ich nazwę wyświetlaną na stronie autora). ([#fd708](https://github.com/iplweb/bpp/issues/fd708))
- Układ podstrony autora: nowe szerokości sekcji „⅓” i „⅔”. Dotąd w edytorze
  układu (Redagowanie ➡ Struktura ➡ Uczelnia, zakładka „Profil”) każda
  sekcja mogła mieć tylko „cała szerokość” albo „½ — obok sąsiada”, więc np.
  krótka karta afiliacji i identyfikatorów zajmowała pół ekranu, a obok
  zostawało dużo pustego miejsca. Teraz w polu szerokości przy każdym kafelku
  są też opcje „⅓ — obok sąsiadów” i „⅔ — obok sąsiada”. Kolejne sekcje węższe
  od całej stają obok siebie, dopóki mieszczą się w pasie: „⅓” + „⅔”, „⅔” +
  „⅓”, „⅓” + „⅓” + „⅓” albo jak dotąd „½” + „½”; sekcja, która już się nie
  mieści (np. „½” po „⅔”), zaczyna następny pas. Gdy sąsiednia sekcja jest
  pusta i nie pokazuje się, pozostałe sekcje pasa rozciągają się
  proporcjonalnie na całą szerokość (samotna „⅔” zajmuje cały pas, dwie „⅓” —
  po połowie). Na telefonie i wąskich ekranach każda sekcja zajmuje, jak
  dotąd, całą szerokość, jedna pod drugą. Zapisane dotąd układy wyglądają tak
  samo jak przed zmianą. ([#fd712](https://github.com/iplweb/bpp/issues/fd712))


## bpp 202612.1425 (2026-12-11)

### Naprawione

- Wysyłka do PBN monografii i rozdziałów z wypełnionymi polami Open Access, wysyłanych bez oświadczeń (np. monografia pod redakcją bez autorów z dyscypliną), kończyła się komunikatem „Nie można zsynchronizować obiektu … Kod błędu: (400, '/api/v1/repositorium/publications', '')” — bez żadnego opisu, także przy „Zapisz i wyślij do PBN w tle”. Przyczyną był tryb dostępu Open Access przekazywany do PBN pod nazwą pola, której ta ścieżka PBN nie przyjmuje. Teraz takie rekordy przechodzą razem z danymi Open Access (tryb dostępu, licencja, wersja tekstu, czas i data udostępnienia), a jeśli PBN odrzuci rekord z innego powodu (np. niezarejestrowany DOI), redaktor zobaczy w komunikacie opis błędu z PBN. Artykułów i prac wysyłanych z oświadczeniami zmiana nie dotyczy. ([#fd715](https://github.com/iplweb/bpp/issues/fd715))


## bpp 202612.1424 (2026-12-10)

### Naprawione

- Akcje panelu administracyjnego wysyłające rekordy do PBN („Wyślij do PBN”, „Wyślij do PBN w tle”, „Wyślij ponownie” w kolejce eksportu i w wysłanych danych) są dostępne tylko dla grupy „wprowadzanie danych” i superużytkowników; samo prawo podglądu lub edycji rekordów już nie wystarcza. ([#akcje-pbn-tylko-wprowadzanie-danych](https://github.com/iplweb/bpp/issues/akcje-pbn-tylko-wprowadzanie-danych))
- Serwer autoryzacji (authserver) uwzględnia ustawienie ``DJANGO_BPP_TRUSTED_PROXY_COUNT`` tak samo jak główna aplikacja, więc adres klienta przy blokowaniu nieudanych logowań jest wyznaczany w obu miejscach jednakowo. ([#authserver-zaufane-proxy](https://github.com/iplweb/bpp/issues/authserver-zaufane-proxy))
- Adres strony autora jest nadawany od nowa także wtedy, gdy pokazywanie poprzednich nazwisk wyłączono w tym samym zapisie, w którym poprzednie nazwisko usunięto lub zmieniono — wcześniej adres mógł nadal zawierać dotychczasowe poprzednie nazwisko. ([#autor-slug-zmiana-poprzednich-nazwisk](https://github.com/iplweb/bpp/issues/autor-slug-zmiana-poprzednich-nazwisk))
- Poprzednie nazwiska autora, których pokazywanie wyłączono (pole „Pokazuj poprzednie nazwiska”), nie pojawiają się już w publicznym indeksie autorów ani w adresie strony autora. Adres strony autora (slug) powstaje teraz wyłącznie z imion i nazwiska; autorzy, których dotychczasowy adres zawierał ukryte poprzednie nazwisko, dostają nowy adres (przy aktualizacji oraz przy wyłączeniu pokazywania poprzednich nazwisk). Wyszukiwanie po poprzednich nazwiskach działa jak dotąd. ([#autor-ukryte-poprzednie-nazwiska](https://github.com/iplweb/bpp/issues/autor-ukryte-poprzednie-nazwiska))
- Sekcja „Osiągnięcia (RAD-on)” na stronie autora działa także przy wymuszanej polityce CSP: domena RAD-on jest dopuszczona do połączeń na stronach autorów z ORCID (wcześniej wymuszona polityka blokowała pobieranie danych i sekcja znikała). ([#csp-radon-strona-autora](https://github.com/iplweb/bpp/issues/csp-radon-strona-autora))
- Nowa strona autora, jednostki, źródła, wydawcy lub uczelni nie przejmuje już dawnego adresu innej strony tego samego rodzaju (np. autora po zmianie nazwiska): dostaje kolejny wolny wariant adresu, a dawne linki dalej prowadzą do właściwej strony. ([#dawne-slugi-zarezerwowane](https://github.com/iplweb/bpp/issues/dawne-slugi-zarezerwowane))
- Deduplikator autorów: próba scalenia autora z nim samym kończy się komunikatem błędu i nie zmienia danych. ([#deduplikator-scalanie-z-samym-soba](https://github.com/iplweb/bpp/issues/deduplikator-scalanie-z-samym-soba))
- Ustawienie „Przedstawiaj w PBN jako” nie pozwala już kontu bez uprawnień superużytkownika korzystać z tokenu PBN superużytkownika; nowa komenda ``delegacje_pbn_na_superuzytkownika`` wypisuje takie ustawienia, a z opcją ``--napraw`` je czyści. ([#delegacje-pbn-superuzytkownik](https://github.com/iplweb/bpp/issues/delegacje-pbn-superuzytkownik))
- Wzmocniono kontrolę formularza wyszukiwania przekazywanego do edytora zapytań DjangoQL (limity rozmiaru formularza i jego elementów, ograniczona lista ostrzeżeń). ([#djangoql-limit-dlugosci](https://github.com/iplweb/bpp/issues/djangoql-limit-dlugosci))
- Ujednolicono sprawdzanie formularza wyszukiwarki przy pokazywaniu go jako zapytania DjangoQL: obowiązuje ten sam limit liczby warunków i zagnieżdżenia grup co przy wczytywaniu formularza, a za duży formularz kończy się czytelnym komunikatem. ([#djangoql-limit-warunkow](https://github.com/iplweb/bpp/issues/djangoql-limit-warunkow))
- Podpowiedzi i podgląd liczby wyników w wyszukiwarce DjangoQL w module redagowania są dostępne tylko dla osób z prawem podglądu danej listy rekordów. ([#djangoql-uprawnienia](https://github.com/iplweb/bpp/issues/djangoql-uprawnienia))
- Komenda ``dopasuj_autorow_do_uzytkownikow`` nie wiąże już z autorami kont logujących się przez OpenID Connect — te dopasowuje wyłącznie mechanizm logowania. ([#dopasuj-autorow-oidc](https://github.com/iplweb/bpp/issues/dopasuj-autorow-oidc))
- Wzmocniono kontrolę uprawnień przy edycji funkcji pracowników w jednostkach. ([#funkcja-kierownika-uprawnienia](https://github.com/iplweb/bpp/issues/funkcja-kierownika-uprawnienia))
- Grupy użytkowników są zarządzane przez system — w panelu administracyjnym są tylko do podglądu (bez dodawania, usuwania i zmiany nazwy czy uprawnień). Przypisywanie grup kontom w edycji użytkownika działa bez zmian. ([#grupy-tylko-do-podgladu](https://github.com/iplweb/bpp/issues/grupy-tylko-do-podgladu))
- Import z PBN: opcję usunięcia istniejących publikacji może uruchomić wyłącznie superużytkownik. ([#import-pbn-usuwanie-istniejacych](https://github.com/iplweb/bpp/issues/import-pbn-usuwanie-istniejacych))
- Importer publikacji korzysta ze zgłoszeń publikacji (powiązanie ze zgłoszeniem, dane zgłoszenia, podpowiedzi dyscyplin) tylko u osób z uprawnieniami do zgłoszeń publikacji; oznaczenie zgłoszenia jako zaimportowanego i dołączenie jego plików do rekordu wymaga prawa do zmiany zgłoszeń — tak samo jak przy dodawaniu publikacji ze zgłoszenia w redagowaniu. ([#importer-zgloszenia-uprawnienia](https://github.com/iplweb/bpp/issues/importer-zgloszenia-uprawnienia))
- Zalogowani użytkownicy znów widzą w indeksie autorów poprzednie nazwiska także tych autorów, którzy nie pokazują ich publicznie (zgodnie z opisem pola „Pokazuj poprzednie nazwiska”); niezalogowani ich nie widzą. ([#indeks-autorow-poprzednie-nazwiska-zalogowani](https://github.com/iplweb/bpp/issues/indeks-autorow-poprzednie-nazwiska-zalogowani))
- Kolejka eksportu do PBN w instalacji z wieloma uczelniami pokazuje wpisy i pozwala ponawiać wysyłkę tylko użytkownikom, którzy mają dostęp do uczelni z adresu strony (pole „Dostęp do uczelni” w koncie; puste pole oznacza wszystkie uczelnie). W instalacji z jedną uczelnią nic się nie zmienia. ([#kolejka-pbn-dostep-do-uczelni](https://github.com/iplweb/bpp/issues/kolejka-pbn-dostep-do-uczelni))
- Ponowienie wysyłki pojedynczego wpisu kolejki eksportu do PBN z formularza wpisu wymaga uprawnień do wprowadzania danych, tak samo jak akcja „Wyślij ponownie” na liście kolejki. ([#kolejka-pbn-wyslij-ponownie-uprawnienia](https://github.com/iplweb/bpp/issues/kolejka-pbn-wyslij-ponownie-uprawnienia))
- Edycja konta z dostępem do wszystkich uczelni przez osobę z dostępem tylko do części uczelni nie wymaga już wyboru uczelni i nie zawęża zakresu konta — pole „Dostępne uczelnie” jest wtedy tylko do odczytu. ([#konto-wszystkie-uczelnie-zakres](https://github.com/iplweb/bpp/issues/konto-wszystkie-uczelnie-zakres))
- Logowanie przez LDAP nie włącza już ponownie konta, które administrator wyłączył w BPP (pole „Aktywny”). Dane z katalogu (imię, nazwisko, e-mail) są nadal uzupełniane przy każdym logowaniu, ale stan „Aktywny” ustawiany jest tylko przy zakładaniu nowego konta; logowanie na konto wyłączone się nie udaje. ([#ldap-konto-wylaczone](https://github.com/iplweb/bpp/issues/ldap-konto-wylaczone))
- Logowanie kontem Microsoft: rozpoczęte pod inną nazwą strony niż główna (np. z ``www`` albo starej domeny) nie kończy się już błędem — przeglądarka najpierw przechodzi na adres główny. Komunikaty o nieudanym logowaniu są po polsku, a strona logowania przyjmuje ponownie także wywołania metodą POST. ([#logowanie-microsoft-callback](https://github.com/iplweb/bpp/issues/logowanie-microsoft-callback))
- Na instalacji z kilkoma uczelniami pasek postępu generowania metryk ewaluacyjnych nie odmawia już dostępu autorowi z niepotwierdzonym powiązaniem konta, gdy jego uczelnia nie wymaga potwierdzenia (a wymaga go inna uczelnia w tej samej instalacji). ([#metryki-status-uczelnia-zadania](https://github.com/iplweb/bpp/issues/metryki-status-uczelnia-zadania))
- Wyszukiwarka zaawansowana odrzuca formularz z bardzo dużą liczbą warunków (powyżej 500) — chroni to serwer przed zapytaniami generowanymi automatycznie. ([#multiseek-limit-warunkow](https://github.com/iplweb/bpp/issues/multiseek-limit-warunkow))
- Limit liczby warunków w formularzu wyszukiwarki obowiązuje teraz także dla formularza zapamiętanego w sesji i dla wczytywanego zapisanego formularza (np. utworzonego przed wprowadzeniem limitu): taki formularz nie jest używany, a użytkownik widzi komunikat i może ustawić kryteria ponownie. ([#multiseek-limit-warunkow-sesja](https://github.com/iplweb/bpp/issues/multiseek-limit-warunkow-sesja))
- Wyszukiwanie zaawansowane: odpowiedź na wyrzucenie rekordu z wyników (i jego przywrócenie) jest tworzona osobno dla każdego żądania. ([#multiseek-odpowiedz-per-zadanie](https://github.com/iplweb/bpp/issues/multiseek-odpowiedz-per-zadanie))
- Wyszukiwarka: formularz o nieprawidłowej strukturze (także poprawny składniowo JSON) oraz nieprawidłowe wpisy na liście ręcznie usuniętych rekordów nie powodują już błędu serwera — formularz jest czyszczony z komunikatem, a błędne wpisy pomijane. ([#multiseek-struktura-formularza](https://github.com/iplweb/bpp/issues/multiseek-struktura-formularza))
- Wyszukiwarka: lista ręcznie usuniętych rekordów obejmuje tylko rekordy widoczne dla oglądającego. ([#multiseek-usuniete-recznie-widocznosc](https://github.com/iplweb/bpp/issues/multiseek-usuniete-recznie-widocznosc))
- Wyszukiwarka: uszkodzony formularz wyszukiwania nie powoduje już błędu serwera — formularz jest czyszczony, a użytkownik widzi komunikat. ([#multiseek-uszkodzony-formularz](https://github.com/iplweb/bpp/issues/multiseek-uszkodzony-formularz))
- Strona rozdziału nie pokazuje opisu ani odnośnika do wydawnictwa nadrzędnego o statusie ukrytym przed oglądającym, a publiczna podpowiedź wydawnictw nadrzędnych uwzględnia tylko widoczne rozdziały. ([#nadrzedne-ukryty-status](https://github.com/iplweb/bpp/issues/nadrzedne-ukryty-status))
- Wyszukiwarka nawigacji w module redagowania podpowiada rekordy (publikacje, autorów, użytkowników i inne) tylko z tych list, które użytkownik ma prawo oglądać. ([#nawigacja-admina-uprawnienia](https://github.com/iplweb/bpp/issues/nawigacja-admina-uprawnienia))
- Formularz dodawania publikacji otwarty z numerem zgłoszenia wypełnia się danymi zgłoszenia tylko dla osób z uprawnieniami do zgłoszeń publikacji; oznaczenie zgłoszenia jako przyjętego wymaga prawa do zmiany zgłoszeń. ([#numer-zgloszenia-uprawnienia](https://github.com/iplweb/bpp/issues/numer-zgloszenia-uprawnienia))
- Analiza możliwości odpinania przelicza metryki wyłącznie bieżącej uczelni (instalacje wielouczelniane). ([#odpinanie-metryki-jednej-uczelni](https://github.com/iplweb/bpp/issues/odpinanie-metryki-jednej-uczelni))
- Filtrowanie i podświetlanie wyników w wyszukiwarce rekordów powiązanych i w globalnej wyszukiwarce traktuje grecką sigmę (Σ, σ, końcowe ς) jak jedną literę — np. wpisanie „λογος” znajduje i podświetla „ΛΟΓΟΣ”. ([#podswietlanie-sigma](https://github.com/iplweb/bpp/issues/podswietlanie-sigma))
- Szybka wyszukiwarka (klawisz ``/``) i wyszukiwarka rekordów powiązanych na stronie publikacji podświetlają frazę wyłącznie w treści. Wcześniej szybka wyszukiwarka potrafiła podświetlić fragment zapisu znaku ``&`` (widać było dosłowne „&amp;”), a podświetlenie w rekordach powiązanych przesuwało się o znak przy niektórych literach, np. „İ” w „İzmir”. ([#podswietlanie-wyszukiwarek](https://github.com/iplweb/bpp/issues/podswietlanie-wyszukiwarek))
- Wymóg potwierdzenia powiązania konta z autorem (instalacje z kilkoma uczelniami) uwzględnia teraz także aktualną jednostkę autora, a nie tylko jego historię zatrudnienia: autor, którego z uczelnią wymagającą potwierdzenia łączy wyłącznie aktualna jednostka, nie uzyska praw autora przez domenę innej uczelni. ([#potwierdzenie-autora-aktualna-jednostka](https://github.com/iplweb/bpp/issues/potwierdzenie-autora-aktualna-jednostka))
- Zamknięcie powiadomienia (oznaczenie go jako przeczytanego) wymaga teraz żądania POST z tokenem CSRF. Wcześniej wystarczało wejście w odnośnik, więc obca strona mogła oznaczyć powiadomienia zalogowanego użytkownika jako przeczytane; po zamknięciu bez JavaScriptu powrót następuje tylko na stronę tego samego serwisu. ([#powiadomienia-zamykanie-post](https://github.com/iplweb/bpp/issues/powiadomienia-zamykanie-post))
- Wzmocniono ochronę formularzy wyszukiwania na stronach autora, jednostki, źródła, wydawcy i uczelni. ([#przegladanie-wyszukiwanie-csrf](https://github.com/iplweb/bpp/issues/przegladanie-wyszukiwanie-csrf))
- Raporty błędów wysyłane do systemu monitorowania nie zawierają wartości wpisanych w formularzach zmiany i resetu hasła. ([#raporty-bledow-formularze-hasel](https://github.com/iplweb/bpp/issues/raporty-bledow-formularze-hasel))
- Link w wiadomości z resetem hasła prowadzi na adres strony, z której wysłano prośbę o reset (w instalacjach z kilkoma uczelniami — na stronę właściwej uczelni), a nie zawsze na domenę główną. Numer portu trafia do linku tylko wtedy, gdy jest częścią skonfigurowanego adresu strony. ([#reset-hasla-domena-linku](https://github.com/iplweb/bpp/issues/reset-hasla-domena-linku))
- Link do ustawienia nowego hasła działa dokładnie raz, także przy kilku jednoczesnych próbach jego użycia. ([#reset-hasla-jednorazowy-link](https://github.com/iplweb/bpp/issues/reset-hasla-jednorazowy-link))
- Wysyłka wiadomości z resetem hasła i strona ustawiania nowego hasła zostały uporządkowane: po otwarciu linku z wiadomości przeglądarka przechodzi na stronę ustawiania hasła pod adresem bez danych z linku. Otwarcie linku rozpoczyna też nową sesję w przeglądarce. ([#reset-hasla-wysylka](https://github.com/iplweb/bpp/issues/reset-hasla-wysylka))
- Strona książki pokazuje w rekordach powiązanych tylko rozdziały widoczne dla oglądającego (z pominięciem rozdziałów o ukrytym statusie korekty). ([#rozdzialy-ukryty-status](https://github.com/iplweb/bpp/issues/rozdzialy-ukryty-status))
- Mapa strony (sitemap) nie wymienia już publikacji o statusach korekty ukrytych w podglądzie. ([#sitemap-ukryte-statusy](https://github.com/iplweb/bpp/issues/sitemap-ukryte-statusy))
- Wzmocniono ochronę zmiany tytułu raportu w wyszukiwarce zaawansowanej. ([#tytul-raportu-wyszukiwarki-csrf](https://github.com/iplweb/bpp/issues/tytul-raportu-wyszukiwarki-csrf))
- Edycja kont w panelu administracyjnym: osoba bez statusu superużytkownika nadaje innym i sobie tylko te grupy i uczelnie, które sama ma, a statusu „w zespole”, statusu superużytkownika i uprawnień bezpośrednich (także uprawnień grup) nie zmienia. Grupy i uczelnie konta, których edytujący nie ma, pozostają bez zmian. ([#uprawnienia-edycji-kont](https://github.com/iplweb/bpp/issues/uprawnienia-edycji-kont))
- Ujednolicono ochronę formularzy w wyszukiwarce zaawansowanej: wyniki, podgląd wyników na żywo i eksport wyników przyjmują wysłany formularz tylko razem z tokenem bezpieczeństwa, który strona wyszukiwarki dołącza automatycznie. ([#wyszukiwarka-csrf](https://github.com/iplweb/bpp/issues/wyszukiwarka-csrf))
- Przyciski „Zapisz i wyślij do PBN” w formularzach publikacji są dostępne tylko dla osób z uprawnieniami do wprowadzania danych (tak samo jak akcje wysyłki do PBN na liście rekordów); bez nich rekord zostaje zapisany, ale nie trafia do PBN. ([#zapisz-i-wyslij-do-pbn-uprawnienia](https://github.com/iplweb/bpp/issues/zapisz-i-wyslij-do-pbn-uprawnienia))
- Zgłaszanie publikacji z pliku PDF: dla autora ukrytego w wyszukiwarce kreator nie wpisuje już dyscypliny, jeśli zgłasza osoba bez uprawnień redaktorskich — wiersz przechodzi bez poprawek, dyscyplinę uzupełnia redakcja. ([#zglos-pdf-ukryty-autor-dyscyplina](https://github.com/iplweb/bpp/issues/zglos-pdf-ukryty-autor-dyscyplina))
- Zgłaszanie publikacji: autora ukrytego w wyszukiwarce można zgłosić bez podawania dyscypliny — uzupełni ją redakcja przy przyjmowaniu zgłoszenia. ([#zglos-ukryty-autor-dyscyplina](https://github.com/iplweb/bpp/issues/zglos-ukryty-autor-dyscyplina))
- Poprawiono wczytywanie zapisanych formularzy wyszukiwarki: formularz niedostępny dla użytkownika daje teraz tę samą odpowiedź co formularz, który nie istnieje. ([#wczytywanie-formularza-404](https://github.com/iplweb/bpp/issues/wczytywanie-formularza-404))

### Usprawnienie

- Strony publiczne (strona główna, przeglądanie uczelni, jednostek, autorów, źródeł, wydawców i lat, strona rekordu, ranking autorów, wyszukiwarka, logowanie, zgłaszanie publikacji) nie mają już skryptów osadzonych w HTML-u ani atrybutów ``onclick``/``onchange`` — kod przeniesiono do plików statycznych. To przygotowanie do włączenia ostrej polityki Content-Security-Policy, która blokuje wstrzyknięte skrypty; pozostałe wyjątki opisuje dokumentacja (sekcja o CSP w ustawieniach zaawansowanych). ([#csp-bez-inline](https://github.com/iplweb/bpp/issues/csp-bez-inline))
- Dawny adres strony autora, jednostki, źródła, wydawcy lub uczelni po zmianie jej identyfikatora w adresie (np. po przebudowie adresów albo usunięciu z adresu autora ukrytego poprzedniego nazwiska) przekierowuje teraz na aktualny adres strony zamiast kończyć się błędem 404. Strony ukryte lub przeniesione do kosza pod dawnym adresem nadal odpowiadają 404. ([#dawne-slugi-przekierowanie](https://github.com/iplweb/bpp/issues/dawne-slugi-przekierowanie))
- Nowe ustawienie uczelni „Wymagaj potwierdzenia powiązania konta z autorem” (formularz uczelni, zakładka „Profil autora”, sekcja „Konta powiązane z autorami”; domyślnie wyłączone). Gdy jest włączone, konto dopasowane do autora automatycznie (po adresie e-mail albo imieniu i nazwisku) może edytować stronę autora, zarządzać jego wyróżnionymi pracami, pobierać oryginał jego zdjęcia i oglądać jego metryki dopiero po potwierdzeniu powiązania przez administratora kont; do tego czasu „Mój profil” informuje, że powiązanie czeka na potwierdzenie. Gdy jest wyłączone, powiązanie dobrane automatycznie działa jak dotychczas. Wgląd kierownika jednostki w „Metryki jednostek” zawsze wymaga potwierdzonego powiązania. ([#wymagaj-potwierdzenia-powiazania-z-autorem](https://github.com/iplweb/bpp/issues/wymagaj-potwierdzenia-powiazania-z-autorem))
- Porządki w wyszukiwarce zaawansowanej (django-multiseek 0.11.2): wyczyszczenie formularza, wczytanie zapisanego formularza oraz usuwanie rekordów z wyników i ich przywracanie działają przez żądania POST, strona formularza nie zawiera już skryptów osadzonych w treści, a niepoprawny lub nieaktualny formularz wyszukiwania kończy się czytelnym komunikatem zamiast błędu serwera. ([#multiseek-0110](https://github.com/iplweb/bpp/issues/multiseek-0110))


## bpp 202612.1423 (2026-12-09)

### Naprawione

- Podpowiedzi prac ciągłych i zwartych przeznaczone dla modułu redakcyjnego są dostępne wyłącznie dla osób z grupy „wprowadzanie danych” i superużytkowników oraz pomijają rekordy o statusach korekty ukrytych na stronie rekordu. ([#admin-autocomplete-prac-dostep](https://github.com/iplweb/bpp/issues/admin-autocomplete-prac-dostep))
- Liczniki przy filtrach na listach w module redakcyjnym są dostępne tylko dla osób z uprawnieniem do oglądania danej listy i są zapamiętywane osobno dla każdego użytkownika, zgodnie z zakresem danych, które ten użytkownik widzi. ([#admin-licznik-filtrow-uprawnienia](https://github.com/iplweb/bpp/issues/admin-licznik-filtrow-uprawnienia))
- Deduplikator autorów pokazuje komunikat błędu scalania jako zwykły tekst, niezależnie od treści nazw, które się w nim pojawiają. ([#deduplikator-komunikat-bledu-jako-tekst](https://github.com/iplweb/bpp/issues/deduplikator-komunikat-bledu-jako-tekst))
- Wzmocniono ochronę operacji w deduplikatorze autorów: scalanie autorów i „Zacznij od początku” wykonują się wyłącznie po kliknięciu przycisku na stronie deduplikatora (żądanie POST z tokenem CSRF), a nie przez otwarcie adresu. ([#deduplikator-scalanie-tylko-post](https://github.com/iplweb/bpp/issues/deduplikator-scalanie-tylko-post))
- Deduplikator autorów: gdy nie było głównego autora do pokazania (np. w trakcie skanowania albo bez kandydatów), skrypt strony zawierał błąd składni (``SyntaxError: Unexpected token ';'``) i nie działał w ogóle — m.in. komunikaty nie trafiały na swoje miejsce. Teraz strona działa poprawnie także w tym stanie. ([#deduplikator-skrypt](https://github.com/iplweb/bpp/issues/deduplikator-skrypt))
- Dziennik zmian (easy-audit) nie zapisuje już wartości sekretów integracji uczelni
  (token aplikacji PBN, sekret ORCID, hasła Clarivate i DSpace) — w zapisach zmian
  i w zapisanych kopiach obiektu widać tylko informację, że pole zmieniono.
  Migracja ukrywa te wartości także we wpisach zapisanych wcześniej. Zalecamy
  administratorom, by rozważyli zmianę tokenu aplikacji PBN, sekretu ORCID oraz
  haseł Clarivate i DSpace, jeżeli były zmieniane w BPP w czasie, gdy działał
  dziennik zmian. ([#easyaudit-sekrety-maskowane](https://github.com/iplweb/bpp/issues/easyaudit-sekrety-maskowane))
- Wzmocniono ochronę operacji masowych w module optymalizacji ewaluacji: reset
  przypięć (dla dyscypliny i dla wszystkich), odpinanie sensownych możliwości,
  optymalizacja z odpinaniem, „Policz całą ewaluację”, analizy możliwości
  odpinania i zamiany dyscyplin oraz ręczne wznowienie przeliczania wykonują się
  wyłącznie po kliknięciu przycisku na stronie (żądanie POST z tokenem CSRF),
  a nie przez samo otwarcie adresu. Przyciski wyglądają i działają jak dotąd. ([#ewaluacja-operacje-tylko-post](https://github.com/iplweb/bpp/issues/ewaluacja-operacje-tylko-post))
- Okno „Moje wartości domyślne” / „Systemowe wartości domyślne” przy formularzach (raporty, importy i inne) informuje teraz o wyniku zapisu. Wcześniej po kliknięciu „Zapisz” okno po prostu znikało i nie było wiadomo, czy wartości się zapisały, a przy błędzie serwera pokazywało w oknie surową stronę błędu. Teraz na czas zapisu przycisk jest zablokowany i ma napis „Zapisywanie…”, po zapisie pod przyciskiem pojawia się zielony komunikat „Zapisano wartości domyślne”, a przy problemie (błędy w polach, brak uprawnień, wygasła sesja, błąd serwera, brak połączenia) — czerwony komunikat z opisem, co się stało. ([#formdefaults-informacja-o-zapisie](https://github.com/iplweb/bpp/issues/formdefaults-informacja-o-zapisie))
- Wzmocniono kontrolę dostępu do okna „Moje wartości domyślne”: działa ono tylko dla zalogowanych i tylko dla formularzy znanych systemowi; dla nieznanej nazwy formularza zwraca stronę „nie znaleziono”. ([#formdefaults-tylko-znane-formularze](https://github.com/iplweb/bpp/issues/formdefaults-tylko-znane-formularze))
- Raportowanie błędów przeglądarki do GlitchTipa nie startuje u robotów indeksujących (Baiduspider-render, Bytespider, meta-webindexer, Googlebot i inne) — znikają z niego zgłoszenia „$ is not defined”, „jQuery is not defined” i „Paczka skryptów strony nie zadziałała (brak jQuery)” powodowane przez roboty, które nie pobierają wszystkich skryptów strony. ([#glitchtip-boty](https://github.com/iplweb/bpp/issues/glitchtip-boty))
- Globalna wyszukiwarka nie pokazuje już rekordów o statusie korekty ukrytym przed podglądem także wtedy, gdy wyszukiwana fraza jest numerem rekordu. Redaktorzy (grupa „wprowadzanie danych”) nadal widzą te rekordy. ([#global-search-ukryte-statusy-numer](https://github.com/iplweb/bpp/issues/global-search-ukryte-statusy-numer))
- Importer autorów PBN (lista naukowców, powiązywanie z autorami, tworzenie nowych autorów, ignorowanie i przebudowa dopasowań) jest dostępny wyłącznie dla grup „wprowadzanie danych” i „indeks autorów” oraz superużytkowników. W instalacji z kilkoma uczelniami redaktor może powiązać z naukowcem PBN tylko autora związanego z bieżącą uczelnią. ([#importer-autorow-pbn-dostep](https://github.com/iplweb/bpp/issues/importer-autorow-pbn-dostep))
- Liczba N, „Udziały za cały okres”: nazwy dyscyplin i lata w opisie wiersza są wyświetlane jako zwykły tekst. ([#liczba-n-etykiety-jako-tekst](https://github.com/iplweb/bpp/issues/liczba-n-etykiety-jako-tekst))
- Wzmocniono kontrolę przekierowania po logowaniu przez Microsoft: po zalogowaniu system wraca wyłącznie na strony tej samej instalacji BPP; inny adres docelowy jest pomijany i użytkownik trafia na stronę główną. ([#logowanie-microsoft-next](https://github.com/iplweb/bpp/issues/logowanie-microsoft-next))
- Logowanie przez Microsoft przyjmuje odpowiedź tylko w tej przeglądarce, w której zaczęto logowanie. ([#microsoft-state-przegladarka](https://github.com/iplweb/bpp/issues/microsoft-state-przegladarka))
- Konta logujące się przez OpenID Connect są wiązane z autorem wyłącznie przy logowaniu i tylko po zweryfikowanym adresie e-mail; wejście na profil lub do ewaluacji nie wiąże już takiego konta, a imię i nazwisko z dostawcy tożsamości nie wystarczają do powiązania. ([#oidc-dopasowanie-autora](https://github.com/iplweb/bpp/issues/oidc-dopasowanie-autora))
- Podpowiedź jednostki i dyscypliny autora w formularzu zgłaszania publikacji działa tylko tam, gdzie uczelnia udostępnia ten formularz, i — poza redakcją — tylko dla autorów widocznych w wyszukiwaniu; dla pozostałych pola jednostki i dyscypliny wypełnia się ręcznie. ([#ostatnia-jednostka-widocznosc-autorow](https://github.com/iplweb/bpp/issues/ostatnia-jednostka-widocznosc-autorow))
- Import publikacji z PBN do BPP z listy publikacji PBN w module redagowania wymaga uprawnień do dodawania wydawnictw ciągłych i zwartych, a przycisk „Zaimportuj do BPP” wysyła formularz zamiast otwierać link. ([#pbn-import-publikacji-uprawnienia](https://github.com/iplweb/bpp/issues/pbn-import-publikacji-uprawnienia))
- Kolejka eksportu do PBN (lista, szczegóły i operacje: ponowna wysyłka, usuwanie wpisów, budzenie kolejki) jest dostępna wyłącznie dla grupy „wprowadzanie danych” i superużytkowników, zgodnie z menu PBN. ([#pbn-kolejka-eksportu-uprawnienia](https://github.com/iplweb/bpp/issues/pbn-kolejka-eksportu-uprawnienia))
- W edycji użytkownika osoba bez statusu superużytkownika może w polu „Przedstawiaj w PBN jako” wybrać tylko konta, które nie są kontami superużytkowników. ([#pbn-tozsamosc-bez-superuzytkownika](https://github.com/iplweb/bpp/issues/pbn-tozsamosc-bez-superuzytkownika))
- Usuwanie oświadczeń instytucji, przesłanych danych PBN, niepożądanych odpowiedzi PBN i niespójności importu z PBN oraz edycja przesłanych danych w module redagowania wymagają uprawnień do danego modelu (grupa „dane systemowe” lub superużytkownik). Dziennik niepożądanych odpowiedzi PBN jest tylko do podglądu. ([#pbn-usuwanie-wpisow-uprawnienia](https://github.com/iplweb/bpp/issues/pbn-usuwanie-wpisow-uprawnienia))
- Wgląd kierownika jednostki w „Metryki jednostek” wymaga potwierdzonego powiązania konta z autorem. Powiązanie dobrane automatycznie (po e-mailu albo imieniu i nazwisku) potwierdza administrator kont, wybierając autora w formularzu użytkownika albo zaznaczając pole „Powiązanie z autorem potwierdzone”. Powiązania istniejące przed aktualizacją pozostają potwierdzone. ([#potwierdzenie-powiazania-z-autorem](https://github.com/iplweb/bpp/issues/potwierdzenie-powiazania-z-autorem))
- Formatowanie w streszczeniach i polach szczegółów rekordu ograniczono do właściwości dotyczących tekstu (wyrównanie, kolor, krój, rozmiar i styl czcionki, podkreślenie, wcięcie); pozostałe właściwości stylu są usuwane. Istniejące rekordy porządkuje polecenie ``manage.py sanityzuj_szczegoly --napraw``. ([#safe-html-style-tylko-tekst](https://github.com/iplweb/bpp/issues/safe-html-style-tylko-tekst))
- Zablokowanie konta (odznaczenie „aktywny”) kończy jego bieżące sesje przy każdym sposobie logowania, także przez ORCID, OpenID Connect i LDAP; zablokowane konto traci też dostęp do narzędzi wprowadzania danych. ([#sesja-konta-zablokowanego](https://github.com/iplweb/bpp/issues/sesja-konta-zablokowanego))
- Limit zapytań wyszukiwania w API (`/api/v1/szukaj/`, `/api/v1/autor/`) liczy adres klienta tak samo jak blokada logowania. Nowa zmienna `DJANGO_BPP_TRUSTED_PROXY_COUNT` (domyślnie 1) określa, ile reverse proxy stoi przed BPP. ([#throttling-api-ip-klienta](https://github.com/iplweb/bpp/issues/throttling-api-ip-klienta))
- Wyszukiwarka zaawansowana pokazuje nazwy autorów, jednostek, źródeł, wydawców, słów kluczowych i pozycji list wyboru zawsze jako zwykły tekst — zarówno na liście podpowiedzi, jak i po wczytaniu zapisanego formularza. ([#wyszukiwarka-etykiety-jako-tekst](https://github.com/iplweb/bpp/issues/wyszukiwarka-etykiety-jako-tekst))
- Uporządkowano wyświetlanie danych w kilku widokach (tytuły prac w sekcji stopni naukowych autora i w kompletności POLON, adres WWW źródła w imporcie list ministerialnych, komunikaty zadań w tle, wiadomość z linkiem do resetu hasła, filtry tabel w importerze publikacji) — wartości z bazy są teraz zawsze pokazywane jako tekst. ([#xss-baseline-przeglad](https://github.com/iplweb/bpp/issues/xss-baseline-przeglad))
- Podpowiedzi pola „zapisany jako” (warianty zapisu nazwiska autora, w tym poprzednie nazwiska) są dostępne wyłącznie dla osób z grupy „wprowadzanie danych” i superużytkowników — tylko oni korzystają z nich w formularzach autorów rekordu w module redakcyjnym. ([#zapisany-jako-autocomplete-dostep](https://github.com/iplweb/bpp/issues/zapisany-jako-autocomplete-dostep))

### Usprawnienie

- Na części odsłon stron publicznych (domyślnie 5%) BPP wysyła drugą, ostrą politykę Content-Security-Policy w trybie tylko raportowania: skrypty bez ``'unsafe-inline'`` i ``'unsafe-eval'``. Niczego nie blokuje, a raporty o naruszeniach trafiają do GlitchTip (adres wyliczany z ``SENTRY_CLIENT_DSN``) albo pod ``DJANGO_BPP_CSP_REPORT_URI``. Procent ustawia ``DJANGO_BPP_CSP_RAPORT_PROCENT``, wyłącza ``DJANGO_BPP_CSP_OSTRA_RAPORTUJ=false``; szczegóły w dokumentacji administratora (sekcja „Content-Security-Policy”). ([#csp-raporty-ostrej-polityki](https://github.com/iplweb/bpp/issues/csp-raporty-ostrej-polityki))

### Usunięto

- Usunięto własną kopię skryptu wyszukiwarki zaawansowanej (``multiseek.js``) i dodatkowe zabezpieczenie danych formularza; poprawka wstawiania etykiet jako tekstu jest teraz w ``django-multiseek`` 0.10.5. ([#multiseek-0105](https://github.com/iplweb/bpp/issues/multiseek-0105))


## bpp 202612.1422 (2026-12-09)

### Naprawione

- Codzienny alarm o błędach technicznych kolejki eksportu PBN oraz licznik „Błędy techniczne” na stronie kolejki liczą teraz rekordy, a nie wpisy kolejki (ten sam rekord bywa w kolejce kilka razy), podając liczbę wpisów obok; alarm wymienia każdy rekord raz (z najnowszym błędnym wpisem) i ma stały klucz grupowania, więc zmiana liczby nie otwiera nowego zgłoszenia w GlitchTip. ([#pbn-alarm-liczy-rekordy](https://github.com/iplweb/bpp/issues/pbn-alarm-liczy-rekordy))
- Codzienny alarm o błędach technicznych kolejki eksportu PBN nie liczy już wpisów, których rekord wysłano później pomyślnie (ani wpisów wykluczonych z eksportu); te same nieaktualne błędy znikają też z licznika i filtra „błędy techniczne” na stronie kolejki oraz z masowej ponownej wysyłki błędów technicznych. ([#pbn-alarm-nieaktualne-bledy](https://github.com/iplweb/bpp/issues/pbn-alarm-nieaktualne-bledy))
- Poprawka bezpieczeństwa resetu hasła dla kont logowanych przez Microsoft: konta zakładane przy logowaniu Microsoft nie mają już hasła lokalnego (istniejące konta zostają poprawione migracją), nie otrzymują linków resetu hasła, a link resetu jest teraz jednorazowy, ważny dobę i działa wyłącznie dla konta, dla którego został wysłany. ([#ghsa-mg27](https://github.com/iplweb/bpp/issues/ghsa-mg27))
- Naprawiono błąd bezpieczeństwa: nazwy jednostek i nazwiska autorów są teraz zawsze wyświetlane jako zwykły tekst w kroku dopasowania autorów i w przeglądzie importera publikacji (filtry kolumn, okno edycji autora, lista kandydatów), w panelu filtrów list w module redagowania oraz w tabelach importu dyscyplin. Wcześniej odpowiednio przygotowana nazwa mogła zostać zinterpretowana przez przeglądarkę jako kod strony. ([#ghsa-27vf](https://github.com/iplweb/bpp/issues/ghsa-27vf))

### Usprawnienie

- Indeks autorów (Przeglądanie ➡ Autorzy) można zawęzić wprost do pracowników
  wybranych uczelni. Wcześniej rekord uczelni miał tylko pole „Pokazuj autorów
  obcych w przeglądaniu danych”, które na serwerze z kilkoma uczelniami (np.
  federacja uczelni na jednej bazie) ukrywało wyłącznie autorów z jednostki obcej
  uczelni oglądanej strony: autorzy obcy pozostałych uczelni, ich pracownicy oraz
  osoby bez żadnej jednostki nadal były widoczne. Teraz w rekordzie uczelni
  (Redagowanie ➡ Struktura ➡ Uczelnia, sekcja „Strona wizualna”) są pola
  „W indeksie autorów pokazuj pracowników jednostek uczelni” (lista uczelni do
  zaznaczenia, np. sama uczelnia albo cała federacja), „W indeksie autorów
  pokazuj autorów z jednostek obcych uczelni” oraz „Pokazuj w indeksie autorów
  osoby bez przypisania do żadnej jednostki”. Pracownik, któremu przy zapisie
  pracy dopięto też jednostkę obcą, nadal jest widoczny. Dotychczasowe ustawienie
  przeniesiono tak: odznaczone pole oznacza teraz „własna uczelnia, bez jednostek
  obcych, z osobami bez jednostki”, zaznaczone — „wszystko”. Jedna różnica przy
  odznaczonym polu: byli pracownicy, którzy mieli tylko jedno, zakończone
  przypisanie do jednostki uczelni, byli dotąd ukryci, a teraz są widoczni
  w indeksie (jak pozostali byli pracownicy). Nowe pole „Pokazuj skrót uczelni przy autorach” dopisuje skrót
  uczelni aktualnej jednostki autora, np. „Kowalski Jan (UAFM)”, w indeksie
  autorów i w podpowiedziach wyszukiwarki w górnym pasku. Zakres wyszukiwarki,
  rankingu i stron jednostek się nie zmienia. ([#fd706](https://github.com/iplweb/bpp/issues/fd706))


## bpp 202612.1421 (2026-12-07)

### Naprawione

- Wyszukiwarka zaawansowana odtwarza zapamiętany formularz także wtedy, gdy wybrana w nim pozycja (np. czasopismo lub autor) ma w nazwie cudzysłów albo apostrof. Wcześniej warunek z taką pozycją psuł odtwarzanie formularza po powrocie na stronę wyszukiwarki (django-multiseek 0.10.4). ([#multiseek-cudzyslow-w-nazwie](https://github.com/iplweb/bpp/issues/multiseek-cudzyslow-w-nazwie))
- Wyszukiwarka zaawansowana nie przestaje działać, gdy zapamiętany formularz (np. wczytany zapisany formularz innego użytkownika) zawiera pole niedostępne dla tego użytkownika, na przykład niepubliczne dla niezalogowanych. Warunki na takich polach są usuwane z formularza z komunikatem, zamiast psuć odtworzenie formularza i przycisk „Szukaj”; wyniki nie szukają też po polach, których użytkownik nie widzi. ([#multiseek-niedostepne-pola](https://github.com/iplweb/bpp/issues/multiseek-niedostepne-pola))


## bpp 202612.1420 (2026-12-07)

### Naprawione

- Analiza PDF dla asystenta AI znowu podaje konkretny powód błędu („to nie jest plik PDF”, „GROBID nie jest włączony”, „GROBID jest zajęty, spróbuj za chwilę”) zamiast ogólnego „Nie udało się przeanalizować pliku PDF”, więc asystent wie, czy poprawić plik, ponowić próbę, czy przepisać dane samodzielnie. ([#analiza-pdf-konkretny-blad](https://github.com/iplweb/bpp/issues/analiza-pdf-konkretny-blad))
- Nocne przeliczanie aktualnych jednostek autorów (``rebuild_autor_jednostka``) nie czyści już publicznego cache'a stron po każdym z kilkudziesięciu tysięcy zapisów — unieważnia go raz, na końcu, i tylko wtedy, gdy komuś faktycznie zmieniła się aktualna jednostka lub funkcja. ([#cache-publiczny-rebuild-autor-jednostka](https://github.com/iplweb/bpp/issues/cache-publiczny-rebuild-autor-jednostka))
- Przywrócono zależność ``django-pbn-client``, którą automatyczna aktualizacja Django omyłkowo usunęła z ``pyproject.toml``; bez niej obraz BPP nie budował się (``ModuleNotFoundError: django_pbn_client``). ([#django-pbn-client-zaleznosc](https://github.com/iplweb/bpp/issues/django-pbn-client-zaleznosc))
- Podczas planowanej przerwy technicznej (blokada odliczania) adres ``/health/`` zwracał 503 jak każda inna strona, przez co kontener serwera aplikacji nie stawał się „zdrowy”, a wdrożenie czekało na to w nieskończoność, zanim zdjęło blokadę. Teraz ``/health/`` odpowiada normalnie także w trakcie przerwy; pozostałe strony nadal pokazują komunikat o przerwie. ([#health-mimo-blokady-countdown](https://github.com/iplweb/bpp/issues/health-mimo-blokady-countdown))
- Pula połączeń z bazą (``DJANGO_BPP_DB_POOL=1``) sprawdza połączenie przed jego użyciem. Połączenie, które baza zamknęła po okresie bezczynności, pula wymienia na nowe, zamiast zwrócić stronie błąd bazy. ([#pula-polaczen-sprawdzanie](https://github.com/iplweb/bpp/issues/pula-polaczen-sprawdzanie))
- Po zwężeniu okna przeglądarki strona główna (i inne strony z górnym menu) nie ma już poziomego paska przewijania i pustego marginesu po prawej — powodowały je zamknięte, niewidoczne podmenu (np. „konto”, „ewaluacja”, „operacje”) wystające poza prawą krawędź okna. ([#strona-glowna-poziomy-scroll](https://github.com/iplweb/bpp/issues/strona-glowna-poziomy-scroll))

### Usprawnienie

- Formularz jednostki w module redagowania otwiera się szybciej i jest kilkukrotnie lżejszy. Jednostkę nadrzędną (w formularzu i w „Powiązaniach jednostka-rodzic”) wybiera się przez wyszukiwarkę z podpowiedziami zamiast z listy wszystkich jednostek. W „Powiązaniach autor-jednostka” domyślnie widać tylko bieżące zatrudnienia (bez daty zakończenia albo kończące się dziś lub później); link nad tabelą „Pokaż wszystkie, także zakończone” pokazuje pełną listę, którą można edytować jak dotąd. ([#admin-jednostka-lzejszy-formularz](https://github.com/iplweb/bpp/issues/admin-jednostka-lzejszy-formularz))
- Moduł redagowania: formularze publikacji i autora otwierają się szybciej — wybrani autorzy, jednostki i dyscypliny w wierszach autorów (oraz jednostki i dyscypliny w formularzu autora) są wczytywane jednym zapytaniem do bazy na cały formularz zamiast osobnym zapytaniem w każdym wierszu. Wygląd i działanie pól bez zmian. ([#admin-widzety-autocomplete](https://github.com/iplweb/bpp/issues/admin-widzety-autocomplete))
- Szybsze wyszukiwanie w module redagowania: wpisanie tekstu w pole wyszukiwania na listach wydawnictw ciągłych, wydawnictw zwartych i autorów nie przegląda już całej tabeli, tylko korzysta z nowych indeksów trygramowych. Wyszukanie nazwiska, słowa z tytułu, roku czy numeru ID trwa kilka–kilkanaście razy krócej (np. w bazie z ok. 67 tys. artykułów lista z liczbą wyników zamiast ok. 0,45 s ładuje się w ok. 0,1 s). Wyniki wyszukiwania i ich kolejność się nie zmieniają; wyszukiwanie samych jedno- i dwuznakowych słów (np. „a”, „19”) działa jak dotąd. ([#admin-wyszukiwanie-trygramy](https://github.com/iplweb/bpp/issues/admin-wyszukiwanie-trygramy))
- Opcjonalny znaczek Altmetric na stronie publikacji: po włączeniu w ustawieniach uczelni („Strona wizualna” → „Pokazuj znaczek Altmetric na stronie rekordu”, domyślnie wyłączone) rekordy z DOI lub identyfikatorem PubMed pokazują w karcie „Linki zewnętrzne” wynik uwagi Altmetric (media, blogi, Wikipedia, sieci społecznościowe). Skrypt Altmetric ładuje się tylko na stronach ze znaczkiem; można wybrać jeden z trzech wyglądów znaczka. ([#altmetric](https://github.com/iplweb/bpp/issues/altmetric))
- Podpowiadanie autora (pole „Autor” w redagowaniu rekordów, wybór autora w wyszukiwarce, raportach, formularzu zgłaszania publikacji i imporcie pracowników) działa wyraźnie szybciej: przy wpisanym nazwisku odpowiedź przychodzi kilka razy szybciej, a publiczne warianty nie przeglądają już całej historii zatrudnienia. Wyniki i ich kolejność się nie zmieniły. ([#autocomplete-autora-szybciej](https://github.com/iplweb/bpp/issues/autocomplete-autora-szybciej))
- Szybsze generowanie stron publicznych dla niezalogowanych odwiedzających: sprawdzanie uprawnień redaktora w szablonach nie odpytuje już bazy danych dla anonimowego użytkownika. ([#has-group-anonim](https://github.com/iplweb/bpp/issues/has-group-anonim))
- Importer publikacji ma nowe źródło danych **DataCite**: pobiera rekordy, których DOI nadała agencja DataCite, a nie CrossRef — przede wszystkim preprinty z arXiv (wystarczy wkleić numer, np. ``2401.12345``, ``hep-th/9901001``, ``arXiv:2401.12345v2``, albo adres ``https://arxiv.org/abs/…``), a także rekordy Zenodo, RepOD i Figshare. Importer rozpoznaje autorów z ORCID, typ, streszczenie, licencję i słowa kluczowe; gdy preprint ma wersję wydawniczą w czasopiśmie, krok weryfikacji pokazuje jej DOI, a dla zbiorów danych i oprogramowania ostrzega, że nie są publikacją. Źródło CrossRef, zapytane o numer arXiv albo DOI z Zenodo/arXiv/RepOD, podpowiada teraz wybór źródła DataCite. ([#import-datacite](https://github.com/iplweb/bpp/issues/import-datacite))
- Importer publikacji pobiera patenty z bazy Europejskiego Urzędu Patentowego (EPO Open Patent Services): po wpisaniu numeru publikacji (np. ``PL123456B1``, ``EP 1 234 567 B1``, ``WO2020123456``) kafelek „EPO — patent po numerze publikacji” wypełnia tytuł (polski, a gdy go brak — angielski), twórców, numer i datę zgłoszenia, numer prawa wyłącznego, datę decyzji, rodzaj prawa, zgłaszających i kraj, a sesja od razu dostaje rodzaj rekordu „Patent”. Kafelek jest widoczny po ustawieniu przez administratora zmiennych ``DJANGO_BPP_EPO_OPS_KEY`` i ``DJANGO_BPP_EPO_OPS_SECRET`` (darmowe konto na developers.epo.org). ([#import-epo](https://github.com/iplweb/bpp/issues/import-epo))
- Importer publikacji ma nowe źródło danych **PubMed**: redaktor wpisuje PMID, PMCID albo DOI i dostaje opis pracy z bazy PubMed (tytuł, autorzy z ORCID i afiliacjami, czasopismo z ISSN, tom, numer, strony, język, streszczenie, słowa kluczowe lub deskryptory MeSH). Tworzony rekord dostaje od razu wypełnione pola „PubMed ID” i „PubMed Central ID”, a brakujące dane uzupełniają jak dotąd CrossRef i PBN. ([#import-pubmed](https://github.com/iplweb/bpp/issues/import-pubmed))
- Asystent AI (serwer MCP) potrafi odczytać metadane wklejonego PDF-a usługą GROBID: nowe narzędzie ``analizuj_pdf`` zwraca tytuł, autorów z ORCID i afiliacjami, DOI, czasopismo, rok, tom, strony, streszczenie i słowa kluczowe, a od razu także dopasowanie autorów, czasopisma i możliwych duplikatów z bazą. Dzięki temu przy „wrzuć ten PDF do bazy” asystent nie przepisuje danych z pliku samodzielnie. Narzędzie jest widoczne tylko na instalacjach z włączonym odczytem PDF (GROBID) i tylko dla redaktorów z włączonym zapisem przez API (endpoint ``POST /api/v1/redakcja/pdf/``). Wymaga bpp-mcp 0.5.0. ([#mcp-analizuj-pdf](https://github.com/iplweb/bpp/issues/mcp-analizuj-pdf))
- Szybsze strony publiczne i listy w module redagowania. Strona zapisana w pamięci podręcznej trafia do odwiedzającego w ok. 1,5 ms zamiast 4–7 ms, bo jest zmniejszana raz, przed zapisem, a nie przy każdym wyświetleniu. Strona główna przy pierwszym wyświetleniu powstaje w ok. 7 ms zamiast 11 ms dzięki mniejszej liczbie powtarzanych odczytów danych uczelni, grup i odliczania. Listy publikacji w module redagowania ładują się ok. 15 ms szybciej dzięki nowemu indeksowi dla filtrów „Utworzone przez” i „Ostatnio zmienione przez” (pomiary na kopii bazy dużej uczelni). ([#przyspieszenie-cache-i-admina](https://github.com/iplweb/bpp/issues/przyspieszenie-cache-i-admina))
- Szybszy moduł redagowania: formularz jednostki otwiera się ok. 4 razy szybciej (z ponad sekundy do ok. 0,3 s przy kilkuset jednostkach w bazie), formularz publikacji z wieloma autorami — o ok. 40% szybciej i z kilkukrotnie mniejszą liczbą zapytań do bazy, formularz autora — szybciej przy wielu miejscach pracy. Wyszukiwanie na listach wydawnictw zwartych jest do 2 razy szybsze, a wyszukiwanie autorów i wydawnictw po nazwisku czy słowie z tytułu nie sprawdza już pól liczbowych (ID, rok), które takiego tekstu nie mogą zawierać. Wyniki wyszukiwania i zawartość formularzy się nie zmieniają. ([#przyspieszenie-modulu-redagowania](https://github.com/iplweb/bpp/issues/przyspieszenie-modulu-redagowania))
- Szybsze strony publiczne przy pierwszym wejściu po zmianie danych: lista autorów, lista źródeł, strona autora i strona jednostki. Na kopii bazy dużej uczelni (124 tys. rekordów, 70 tys. autorów) lista autorów ładuje się w 101 ms zamiast 465 ms, lista źródeł w 22 ms zamiast 126 ms, strona autora z 1447 pracami w 53 ms zamiast 346 ms, a strona jednostki w 88 ms zamiast 189 ms. Wyświetlane dane się nie zmieniają; na listach profilu autora (np. „Najnowsze artykuły”) prace z tego samego roku mają teraz zawsze tę samą kolejność. ([#przyspieszenie-stron-publicznych](https://github.com/iplweb/bpp/issues/przyspieszenie-stron-publicznych))
- Roboty wyszukiwarek nie pobierają już raportów, eksportów (BibTeX, RIS, XLSX) i adresów API: ``robots.txt`` wyklucza ``/nowe_raporty/``, ``/bpp/api/`` oraz adresy eksportu, a linki do raportów i eksportów mają ``rel="nofollow"``. To strony generowane na żądanie, bez treści do indeksowania; strony publikacji i autorów pozostają dostępne dla wyszukiwarek i Google Scholar. ([#robots-raporty-eksporty](https://github.com/iplweb/bpp/issues/robots-raporty-eksporty))
- Szybsze otwieranie strony publikacji: lista autorów nie dociąga już danych uczelni osobno przy każdym autorze — uczelnia i dyscypliny są pobierane raz dla całej listy. Najbardziej zyskują prace z setkami autorów (lokalnie ok. 20% krótszy czas generowania strony). ([#strona-rekordu-autorzy-bez-uczelni](https://github.com/iplweb/bpp/issues/strona-rekordu-autorzy-bez-uczelni))
- Szybsze otwieranie strony publikacji: sprawdzanie, czy rekord ma odpowiednik w repozytorium DSpace, nie dociąga już przy tym pełnych danych uczelni. ([#strona-rekordu-dspace-lzej](https://github.com/iplweb/bpp/issues/strona-rekordu-dspace-lzej))
- Szybsze otwieranie strony publikacji: informacje o udziale procentowym autorów i o „odpiętych” dyscyplinach są ustalane z już pobranej listy autorów, bez dwóch dodatkowych zapytań do bazy danych. ([#strona-rekordu-mniej-zapytan-o-autorow](https://github.com/iplweb/bpp/issues/strona-rekordu-mniej-zapytan-o-autorow))
- Szybsze generowanie strony publikacji: szablon strony nie traci już czasu na sprawdzanie pól, których dany typ publikacji nie ma (np. wydawcy w artykule czy źródła w książce). ([#strona-rekordu-szablon-pola](https://github.com/iplweb/bpp/issues/strona-rekordu-szablon-pola))
- Szybsze otwieranie strony publikacji z tabelami „Punkty i sloty”: dane tabel są pobierane jednym, mniejszym zapytaniem na tabelę (wcześniej lista punktów autorów była pobierana dwa razy, razem z pełnymi danymi uczelni). ([#strona-rekordu-tabele-slotow](https://github.com/iplweb/bpp/issues/strona-rekordu-tabele-slotow))
- Szybsze otwieranie strony publikacji z listą zewnętrznych baz danych: lista jest pobierana jednym zapytaniem razem z nazwami baz, zamiast osobnego zapytania o każdą bazę. ([#strona-rekordu-zewnetrzne-bazy](https://github.com/iplweb/bpp/issues/strona-rekordu-zewnetrzne-bazy))
- Szybsze otwieranie strony publikacji i innych stron publicznych: sprawdzenie, czy w systemie jest jedna uczelnia, jest tańsze i na stronie publikacji wykonywane raz zamiast dwóch razy. ([#tylko-jedna-uczelnia-szybciej](https://github.com/iplweb/bpp/issues/tylko-jedna-uczelnia-szybciej))
- BPP używa sterownika bazy danych psycopg 3 (zamiast psycopg2) i potrafi trzymać otwarte połączenia z bazą w puli wewnątrz procesu serwera WWW. Pulę włącza zmienna ``DJANGO_BPP_DB_POOL=1`` (rozmiar: ``DJANGO_BPP_DB_POOL_MIN_SIZE``, ``DJANGO_BPP_DB_POOL_MAX_SIZE``); domyślnie jest wyłączona. Z pulą żądanie nie łączy się z bazą od nowa — na produkcji oszczędza to ok. 9 ms na każdej stronie. ([#psycopg3-pula-polaczen](https://github.com/iplweb/bpp/issues/psycopg3-pula-polaczen))


## bpp 202612.1419 (2026-12-07)

### Naprawione

- Importer publikacji: krok „Utwórz rekord” znowu działa. Po aktualizacji z 6 grudnia
  2026 r. utworzenie rekordu kończyło się komunikatem „Problem aplikacji: wystąpił błąd
  podczas tworzenia rekordu.”, mimo że praca zapisywała się w bazie — często tylko
  z częścią autorów — a przycisk „Spróbuj ponownie” dokładał kolejny, niekompletny duplikat. Przyczyną
  było zapisywanie rekordu i każdego autora osobno: proces przeliczający w tle opisy
  bibliograficzne zaczynał pracę nad rekordem, zanim importer skończył dopisywać autorów,
  i oba procesy wzajemnie się blokowały. Teraz rekord ze wszystkimi autorami, słowami
  kluczowymi, streszczeniami i plikami zapisuje się w całości albo wcale: przy błędzie
  w bazie nie zostaje żaden fragment pracy, a „Spróbuj ponownie” tworzy jeden kompletny rekord. ([#fd700](https://github.com/iplweb/bpp/issues/fd700))

### Dokumentacja

- Dokumentacja dla deweloperów: dlaczego baza BPP działa bez JIT PostgreSQL, kiedy wrócić do tego tematu i jak to zmierzyć nową komendą ``manage.py pomiar_jit``, która porównuje czas stron i raportów z JIT i bez niego. ([#pomiar-jit](https://github.com/iplweb/bpp/issues/pomiar-jit))

### Usprawnienie

- Szybsze przechodzenie między stronami publicznej części BPP: gdy odwiedzający zatrzyma kursor na linku do strony autora, publikacji, jednostki czy źródła, przeglądarka (Chrome, Edge, Opera) pobiera ją z wyprzedzeniem, więc po kliknięciu otwiera się niemal od razu. Eksporty, pliki do pobrania, raporty, wyszukiwarka i moduł redagowania nie są pobierane z wyprzedzeniem. Funkcję można wyłączyć polem „Przyspieszaj przechodzenie między stronami (pobieranie z wyprzedzeniem)” w sekcji „Strona wizualna” rekordu uczelni — np. na słabym serwerze. ([#speculation-rules](https://github.com/iplweb/bpp/issues/speculation-rules))
- Wyszukiwanie globalne w module redagowania znajduje teraz także ustawienia uczelni: po wpisaniu np. „pokazuj raport autora” w grupie „Ustawienia uczelni” pojawiają się pasujące pola formularza uczelni. Kliknięcie otwiera formularz uczelni z rozwiniętą sekcją, przewija do wybranego pola i na chwilę je podświetla. ([#wyszukiwanie-ustawien-uczelni](https://github.com/iplweb/bpp/issues/wyszukiwanie-ustawien-uczelni))


## bpp 202612.1418 (2026-12-06)

### Usprawnienie

- Wysyłanie pliku PDF do odczytu danych pokazuje postęp: w „Zgłoś publikację” (ekran „Masz plik PDF pracy?” i krok „Dane”) oraz w importerze publikacji (kafelek „Plik PDF” i plik przeciągnięty na okno) widać pasek z procentem wysłanej części pliku, a po wysłaniu komunikat „Plik wysłany — analizuję dane z pliku…” aż do odczytania danych. Wcześniej przy wolnym łączu przez dłuższą chwilę nic nie wskazywało, że plik jest wysyłany. ([#pdf-postep-wysylania](https://github.com/iplweb/bpp/issues/pdf-postep-wysylania))


## bpp 202612.1417 (2026-12-06)

### Usprawnienie

- Strona autora: wykresy w latach mają linię bazową (oś X), więc słupki o wartości zero i niskie nie wiszą już w powietrzu; rok stoi poziomo, z odstępem pod słupkiem (w bardzo wąskich słupkach jako skrót „’24”). Autor z bardzo małym dorobkiem (mniej niż 10 prac albo prace z mniej niż 3 różnych lat) nie dostaje wykresów — ich miejsce zajmuje kolejna sekcja profilu, a karta afiliacji i identyfikatorów stojąca na całą szerokość układa treść w kolumny zamiast zostawiać pustą prawą połowę. ([#wykresy-autora-linia-bazowa-prog](https://github.com/iplweb/bpp/issues/wykresy-autora-linia-bazowa-prog))


## bpp 202612.1416 (2026-12-06)

### Naprawione

- Strona pracy: dymek z danymi autora nie zostaje już na stałe po kliknięciu w nazwisko i powrocie przyciskiem „wstecz” (wcześniej wisiał, a najechanie na kolejnych autorów dokładało ich dymki). Dymek pokazuje się po najechaniu myszą i znika po jej odjechaniu; przy obsłudze klawiaturą pokazuje się po przejściu Tabem na nazwisko. ([#dymek-autora-po-powrocie](https://github.com/iplweb/bpp/issues/dymek-autora-po-powrocie))

### Dokumentacja

- Dokumentacja: w „Instrukcji administratora” (Konfiguracja ogólna) doszła instrukcja „Aktualności na stronie głównej” — jak dodać, edytować, ukryć i usunąć wpis, kto ma do tego uprawnienia i czym aktualności różnią się od komunikatu na stronie głównej. ([#fd698-aktualnosci](https://github.com/iplweb/bpp/issues/fd698-aktualnosci))

### Usprawnienie

- „Zgłoś publikację”: niezalogowany zgłaszający widzi pod weryfikacją, że po zalogowaniu może pominąć weryfikację i zacząć zgłoszenie od pliku PDF, z którego system odczyta dane publikacji (tylko na serwerach z włączonym odczytem PDF). ([#zglos-podpowiedz-pdf-po-zalogowaniu](https://github.com/iplweb/bpp/issues/zglos-podpowiedz-pdf-po-zalogowaniu))


## bpp 202612.1415 (2026-12-06)

### Naprawione

- Moduł redagowania, formularz uczelni: opis pola „Linki do repozytorium przez hdl.handle.net” zawierał znaczniki w nawiasach ostrych, przez co przeglądarka ucinała tekst, a kolejna sekcja („Deklaracja dostępności”) wyświetlała się wcięta. Opis jest teraz zwykłym tekstem. ([#admin-uczelnia-opis-hdl](https://github.com/iplweb/bpp/issues/admin-uczelnia-opis-hdl))
- Moduł redagowania, zgłoszenia publikacji — „Dopasuj autorów spoza BPP”: wskazanie istniejącego autora, który ma przypisaną dyscyplinę na rok zgłoszenia, kończyło się błędem serwera. Teraz jedyna dyscyplina autora ustawia się automatycznie, a gdy autor ma w tym roku dwie (dyscyplinę i subdyscyplinę), formularz dopasowania prosi o wybór jednej w nowym polu „Dyscyplina”. Pozostałe problemy z danymi wiersza wyświetlają się jako błąd przy wierszu zamiast błędu serwera. ([#dopasowanie-autora-dyscyplina](https://github.com/iplweb/bpp/issues/dopasowanie-autora-dyscyplina))
- Moduł redagowania, formularz rekordu: sekcja „pliki repozytorium w koszu” pokazywała się przy każdym rekordzie, także gdy żaden jego plik nie był usunięty, co wyglądało, jakby coś trafiło do kosza. Teraz sekcja pojawia się tylko wtedy, gdy rekord ma pliki w koszu. ([#kosz-plikow-tylko-gdy-sa](https://github.com/iplweb/bpp/issues/kosz-plikow-tylko-gdy-sa))
- Moduł redagowania, formularz uczelni: tabele „Liczby N dla uczelni” rzeczywiście są zwinięte przy otwarciu. Dotąd skrypt rozwijający sekcje z wpisanymi danymi otwierał je z powrotem. ([#liczby-n-zwiniete-skrypt](https://github.com/iplweb/bpp/issues/liczby-n-zwiniete-skrypt))
- Moduł redagowania: przycisk „Pokaż na stronie” prowadzi teraz na stronę rekordu na tym samym serwerze, na którym jesteś zalogowany. Dotąd adres brał domenę z ustawień witryny, więc na serwerze testowym z kopią bazy produkcyjnej przycisk otwierał stronę na serwerze produkcyjnym. ([#pokaz-na-stronie-wzglednie](https://github.com/iplweb/bpp/issues/pokaz-na-stronie-wzglednie))
- Wykresy „Publikacje w latach”, „Punkty MNiSW w latach” i „Impact Factor w latach” (strona autora, jednostki, źródła i wydawcy) nie zlewają się już w jeden wykres: każdy stoi w osobnej karcie z obramowaniem i kolorowym paskiem u góry, a kolejne wykresy mają różne kolory słupków i linii (wyprowadzone z koloru wykresów motywu, czytelne w trybie jasnym i ciemnym). Rozdzielenie widać zarówno wtedy, gdy wykresy stoją obok siebie, jak i na węższych ekranach, gdzie układają się jeden pod drugim. ([#wykresy-lat-osobne-karty](https://github.com/iplweb/bpp/issues/wykresy-lat-osobne-karty))
- Przycisk „×” czyszczący pole wyboru z podpowiedziami (np. dyscyplinę autora w module redagowania, jednostkę w rankingu autorów, pola w imporcie publikacji) nie zachodzi już na strzałkę rozwijania: jest odsunięty w lewo, ma większe pole kliknięcia, zmienia kolor po najechaniu myszą, a tekst wybranej wartości nie wchodzi pod niego. Dotąd kliknięcie w „×” często rozwijało listę zamiast wyczyścić pole. ([#select2-x-odstep](https://github.com/iplweb/bpp/issues/select2-x-odstep))

### Usprawnienie

- Moduł redagowania, formularz uczelni: liczby N są pogrupowane po okresach ewaluacji (osobna tabela na okres, od najnowszego). Rozwinięty jest tylko bieżący okres, starsze (np. 2022–2025) są zwinięte. ([#admin-uczelnia-liczby-n-okresy](https://github.com/iplweb/bpp/issues/admin-uczelnia-liczby-n-okresy))
- Moduł redagowania: „Wyszukiwanie odpowiedników w DSpace” i „Odpowiedniki w DSpace” są w menu „Wprowadzanie danych” (dotąd w „Danych systemowych”), a grupa „wprowadzanie danych” ma do nich uprawnienia. W „Danych systemowych” zostały mapowania i wysyłki do DSpace. Opis na liście wyszukiwań nie nachodzi już na przycisk „Dodaj”. ([#dspace-odpowiedniki-menu-wprowadzanie](https://github.com/iplweb/bpp/issues/dspace-odpowiedniki-menu-wprowadzanie))
- Link pracy do repozytorium DSpace uczelni można teraz wpisać ręcznie: w formularzu edycji pracy (wydawnictwo ciągłe i zwarte, patent, praca doktorska i habilitacyjna) na dole jest zawsze sekcja „Repozytorium DSpace” z polem „Link do pracy w repozytorium” — wystarczy wkleić adres pracy z repozytorium (``…/items/<UUID>``, ``…/handle/11315/31255``, ``https://hdl.handle.net/11315/31255``) albo sam handle i zapisać; link od razu pojawia się na publicznej stronie pracy, a wyczyszczenie pola go usuwa. Nie wymaga to konfiguracji API DSpace — wystarczy prawo do edycji rekordu. W tej samej sekcji jest odnośnik „Znajdź automatycznie dla wszystkich prac →” do automatycznego wyszukiwania odpowiedników. ([#dspace-reczny-link-i-adres-repozytorium](https://github.com/iplweb/bpp/issues/dspace-reczny-link-i-adres-repozytorium))
- Wyszukiwanie odpowiedników w DSpace jest łatwiejsze do znalezienia i uruchomienia: formularz „Wyszukiwanie odpowiedników w DSpace” ma pole „Adres repozytorium DSpace”, w które wystarczy wpisać adres strony repozytorium (np. ``https://repozytorium.uczelnia.pl``) — BPP sam ustala adres API (``…/server/api``), sprawdza, czy odpowiada tam DSpace 7 lub nowszy, i zapamiętuje adres w ustawieniach uczelni. Gdy uczelnia ma zapisane hasło API DSpace (eksport), adres zmienia tylko superużytkownik. Na liście wyszukiwań jest opis działania automatu (szuka po DOI, potem po tytule i roku, tylko czyta repozytorium, link pojawia się po zatwierdzeniu propozycji), a sekcja „DSpace” w ustawieniach uczelni nazywa się teraz „Repozytorium DSpace (eksport i linki)” i odsyła do tego formularza. ([#dspace-wyszukiwanie-adres-w-formularzu](https://github.com/iplweb/bpp/issues/dspace-wyszukiwanie-adres-w-formularzu))
- Wyszukiwanie odpowiedników w DSpace (Dane systemowe → Wyszukiwanie odpowiedników w DSpace): dla jednej uczelni naraz może trwać tylko jeden przebieg — próba uruchomienia kolejnego kończy się komunikatem z linkiem do trwającego, a lista pokazuje u góry „trwa wyszukiwanie z … — poczekaj na koniec”; przebieg, który nie zakończył się w ciągu doby (np. po awarii procesu w tle), nie blokuje nowego i zostaje oznaczony jako przerwany. W formularzu jest nowa opcja „Od razu zastosuj pewne dopasowania (zgodny DOI)” — po zakończeniu przebiegu pewne propozycje są zapisywane jako linki bez ręcznego zatwierdzania (prawdopodobne nadal czekają na przejrzenie); kolumna „Pewne od razu” pokazuje, czy opcja była włączona i ile dopasowań zastosowano. ([#dspace-wyszukiwanie-jeden-przebieg-i-pewne-od-razu](https://github.com/iplweb/bpp/issues/dspace-wyszukiwanie-jeden-przebieg-i-pewne-od-razu))
- Importer publikacji, kroki „Autorzy” i podsumowanie: gdy autorów jest najwyżej 10, tabela nie pokazuje już wyboru „Pokaż 10 pozycji”, przycisków „Poprzednia/Następna” ani licznika — wszystko mieści się na jednej stronie. Filtry kolumn zostają. ([#importer-autorzy-bez-stronicowania](https://github.com/iplweb/bpp/issues/importer-autorzy-bez-stronicowania))
- Importer publikacji: gdy praca ma DOI, a uczelnia ma ustawiony adres API DSpace, importer szuka jej także w repozytorium DSpace uczelni (wysyła tylko DOI). Znaleziony jednoznacznie rekord repozytorium widać w ramce „Źródła danych” (link „pokaż w repozytorium”), a utworzona praca od razu ma odpowiednik w repozytorium — link „Repozytorium DSpace” na stronie pracy. Niedostępne repozytorium nie przerywa importu. ([#importer-odpowiednik-dspace](https://github.com/iplweb/bpp/issues/importer-odpowiednik-dspace))
- Importer publikacji: na pasku „Masz N importów w toku” pod kafelkami jest link „Przejdź do ostatniego otwartego, nieukończonego importu” — prowadzi do kroku, na którym stoi ostatnio zmieniany, niedokończony import zalogowanego użytkownika (obok w nawiasie tytuł pracy). Ikona zegarka na tym pasku już się nie obraca. ([#importer-ostatni-otwarty-import](https://github.com/iplweb/bpp/issues/importer-ostatni-otwarty-import))
- Importer publikacji: na stronie startowej, pod nagłówkiem, pojawia się zdanie „Masz plik PDF pracy? Przeciągnij go na to okno albo wybierz kafelek »Plik PDF«” (gdy odczyt PDF jest włączony). Kafelek nazywa się teraz krótko „Plik PDF” i nie zawiera już instrukcji przeciągania. ([#importer-podpowiedz-pdf](https://github.com/iplweb/bpp/issues/importer-podpowiedz-pdf))
- Importer publikacji: przyciski kreatora nie są już kolorowe (zielone, pomarańczowe, czerwone) — domyślnie mają spokojny, neutralny obrys, a akcja główna jest wyróżniona mocniejszym obrysem i pogrubionym napisem; ikony na kaflach wyboru źródła danych są w kolorze tekstu. W konfiguratorze wyglądu (krok „Kształt”, sekcja „Importer publikacji”) można wybrać obrys w kolorze głównym, akcję główną wypełnioną kolorem głównym albo dotychczasowe kolorowe przyciski. Przyciski usuwania zostają czerwone; wygląd działa także w trybie ciemnym. ([#importer-przyciski-obrys](https://github.com/iplweb/bpp/issues/importer-przyciski-obrys))
- Moduł redagowania, formularz uczelni: tabele „Liczby N dla uczelni” są przy otwarciu zwinięte we wszystkich okresach ewaluacji, także bieżącym — rozwija się je kliknięciem w nagłówek. ([#liczby-n-zawsze-zwiniete](https://github.com/iplweb/bpp/issues/liczby-n-zawsze-zwiniete))
- Odczyt danych z plików PDF (GROBID) zapisuje w logach serwera czas każdego odczytu: ile trwało zapytanie do GROBID-a (z nazwą i rozmiarem pliku), dociąganie danych z CrossRef i PBN oraz dopasowanie autorów — w importerze publikacji i w „Zgłoś publikację”. Wpisy mają nazwę ``odczyt_pdf``, a zapytanie, na które GROBID nie odpowiedział, jest odnotowane z czasem oczekiwania. ([#odczyt-pdf-czasy-w-logach](https://github.com/iplweb/bpp/issues/odczyt-pdf-czasy-w-logach))
- Plik PDF, z którego importer publikacji odczytał dane, oraz plik i załączniki zgłoszenia publikacji są kopiowane do utworzonego rekordu jako elementy repozytorium (rodzaj „pełny tekst”, tryb dostępu niejawny — o udostępnieniu decyduje redaktor). Dotyczy importu z pliku PDF, importu zgłoszenia importerem i ręcznego dodania pracy przyciskiem „Dodaj wyd. ciągłe / zwarte” na zgłoszeniu. Pliki zostają też przy zgłoszeniu, ponowny zapis ich nie dubluje, a gdy pliku nie ma już na serwerze, rekord powstaje bez niego z komunikatem dla redaktora. ([#pliki-pracy-w-repozytorium](https://github.com/iplweb/bpp/issues/pliki-pracy-w-repozytorium))
- „Zgłoś publikację”: do zgłoszenia można wpisać autora, którego nie ma w BPP. Dotąd w kroku „Autorzy” dało się wybrać tylko osobę z bazy, a po odczycie pliku PDF trafiali tam wyłącznie rozpoznani autorzy uczelni — pozostałe osoby z pliku znikały ze zgłoszenia. Krok „Autorzy” to teraz numerowana lista: każdy wiersz to jedna osoba z plakietką „w bazie BPP” albo „spoza bazy” (szary wiersz z imionami, nazwiskiem, ORCID i afiliacją); rodzaj wiersza zmienia się linkiem „Zmień na autora spoza bazy” / „Wyszukaj w bazie”, a nowe osoby dodają przyciski „Dodaj autora z bazy” i „Dodaj autora spoza bazy”. Po odczycie PDF do kroku trafia cała lista autorów z pliku, w kolejności z pliku, i jest tylko do odczytu — autorom z bazy wybiera się wyłącznie dyscyplinę; przycisk „Zacznij listę od nowa ręcznie” porzuca listę z pliku. Zgłoszenie musi mieć co najmniej jednego autora z uczelni wybranego z bazy (komunikat nad listą, także przy poprawce zwróconego zgłoszenia). W module redagowania kliknięcie autora spoza BPP pozwala dodać go jako nowego autora (formularz autora w nowym oknie, z danymi ze zgłoszenia — wiersz od razu wskazuje nowego autora) albo wskazać istniejącego (podpowiedź kandydatów, wyszukiwarka); zmiana trafia do historii zgłoszenia. Do „Dodaj wyd. ciągłe/zwarte” trafiają tylko autorzy z BPP; niedopasowanych wymienia komunikat. ([#zglos-autorzy-spoza-bpp](https://github.com/iplweb/bpp/issues/zglos-autorzy-spoza-bpp))
- „Zgłoś publikację”: zalogowany zgłaszający (gdy uczelnia ma włączony odczyt PDF) zaczyna od pliku PDF pracy — formularz odczytuje z niego tytuł, rok, DOI i autorów, a gdy DOI w pliku nie ma, szuka go po tytule w danych PBN w BPP i w CrossRef (tylko pewne trafienie: ten sam tytuł i rok). Na ekranie „Sprawdź dane” rodzaj publikacji (z typu pracy w CrossRef/PBN albo z czasopisma/ISSN w pliku) i forma dostępu (licencja Creative Commons → otwarty dostęp) są zaznaczone do potwierdzenia, a plik od razu jest załącznikiem zgłoszenia. Link „Nie mam pliku PDF — wypełnię ręcznie” prowadzi do dotychczasowego formularza; anonimowi zgłaszający i serwery bez GROBID-a mają formularz bez zmian. ([#zglos-najpierw-pdf](https://github.com/iplweb/bpp/issues/zglos-najpierw-pdf))
- „Zgłoś publikację” przy otwartym dostępie: w kroku „Dane” jest nieobowiązkowe pole „Plik PDF”, a plik wczytany do odczytu danych (przeciągnięty albo wskazany przyciskiem „Wskaż plik PDF”) dołącza się do zgłoszenia sam — redakcja dostaje oryginalny plik pracy. Dotąd przy otwartym dostępie plik służył tylko do odczytu danych i do zgłoszenia nie trafiał. ([#zglos-otwarty-dostep-plik-pdf](https://github.com/iplweb/bpp/issues/zglos-otwarty-dostep-plik-pdf))
- „Zgłoś publikację”, krok „Autorzy” po odczycie pliku PDF: gdy w pliku nie rozpoznano żadnego autora z uczelni, nie trzeba już wpisywać listy od nowa. Lista z pliku zostaje, a zgłaszający dopisuje pod nią autora przyciskiem „Dodaj autora z bazy BPP” albo przy osobie z pliku klika „To autor z uczelni — wskaż w bazie” i wybiera ją w wyszukiwarce (osoba zostaje na swoim miejscu listy). Komunikat brzmi teraz „Dodaj co najmniej jednego autora z uczelni (z bazy BPP). Kolejność autorów sprawdzi redaktor.”; przycisk „Zacznij listę od nowa ręcznie” usunięto. Przyciski i plakietki w kroku nazywają się spójnie: „Dodaj autora z bazy BPP”, „Dodaj autora spoza bazy BPP” (osoba, której jeszcze nie ma w BPP), „w bazie BPP” / „spoza bazy BPP”. ([#zglos-pdf-dodaj-autora-uczelni](https://github.com/iplweb/bpp/issues/zglos-pdf-dodaj-autora-uczelni))
- „Zgłoś publikację”: w podpowiedzi o pliku PDF w kroku „Dane” jest przycisk „Wskaż plik PDF”. Dotąd plik dało się tylko przeciągnąć na okno albo wybrać w polu „Pliki PDF”, którego przy otwartym dostępie nie ma — więc przy pracy w otwartym dostępie bez przeciągania nie było jak wczytać PDF-a. ([#zglos-pdf-przycisk-wskaz-plik](https://github.com/iplweb/bpp/issues/zglos-pdf-przycisk-wskaz-plik))


## bpp 202612.1414 (2026-12-06)

### Naprawione

- „Zgłoś publikację”: odczyt danych z pliku PDF (przeciągnięcie PDF-a na okno albo wybór w polu „Pliki PDF” uzupełniający tytuł, rok, DOI i autorów) jest dostępny tylko dla zalogowanych. Dotąd, gdy uczelnia przyjmuje zgłoszenia bez logowania, z odczytu korzystał także niezalogowany użytkownik. Niezalogowany zgłaszający nadal może dołączyć plik PDF do zgłoszenia, ale dane wpisuje ręcznie. ([#zglos-pdf-tylko-zalogowani](https://github.com/iplweb/bpp/issues/zglos-pdf-tylko-zalogowani))

### Dokumentacja

- Dokumentacja: wysyłka do DSpace opisana jako wspierana dla wersji 7–10, a w polityce bezpieczeństwa tabela „SLA” przemianowana na „Czasy docelowe (bez zobowiązania umownego)” z dopiskiem, że wiążące terminy określa umowa serwisowa. ([#docs-dspace10-sla](https://github.com/iplweb/bpp/issues/docs-dspace10-sla))

### Usprawnienie

- Formularz „Zgłoś publikację” odczytuje z upuszczonego pliku PDF więcej danych. Dotąd wpisywał tylko tytuł, rok i link DOI. Teraz, gdy w pliku jest DOI, brakujące dane pobiera po tym numerze z PBN i CrossRef (wysyłany jest tylko DOI, nie plik); przy rozdziale wpisuje tytuł książki w pole wydawnictwa nadrzędnego; a autorów z uczelni rozpoznanych jednoznacznie w BPP wpisuje od razu w kroku „Autorzy” — z aktualną jednostką i, gdy autor ma na rok publikacji jedną dyscyplinę, z dyscypliną. Formularz nadal wypełnia tylko puste pola, a zgłaszający widzi i może poprawić wszystko przed wysłaniem. Funkcja działa, gdy włączony jest odczyt PDF (GROBID). ([#zgloszenie-pdf-wiecej-pol](https://github.com/iplweb/bpp/issues/zgloszenie-pdf-wiecej-pol))


## bpp 202612.1413 (2026-12-06)

### Naprawione

- Moduł redagowania: na węższych ekranach (poniżej ok. 1200 px) pole wyszukiwania w górnym pasku zawsze spadało do osobnego wiersza, choć obok ikon menu zostawało sporo miejsca. Teraz stoi zaraz za ostatnią ikoną i sięga do prawej krawędzi, a do nowego wiersza przechodzi dopiero, gdy brakuje mu miejsca. Przy bardzo wąskim oknie tytuł strony nie chowa się już pod paskiem nawigacji. ([#admin-pasek-wyszukiwarka](https://github.com/iplweb/bpp/issues/admin-pasek-wyszukiwarka))
- Liczba wyników i sumy punktów w wyszukiwarce odświeżają się od razu po zapisaniu albo usunięciu rekordu w module redagowania. Wcześniej mogły pokazywać stan sprzed zmiany jeszcze przez 30 minut. ([#multiseek-liczniki-od-razu](https://github.com/iplweb/bpp/issues/multiseek-liczniki-od-razu))
- Komunikat „Serwer przyjmuje połączenia” (i pozostałe zdarzenia startu/zatrzymania serwera) po aktualizacji sentry-sdk do 3.x tworzył w GlitchTipie nowy wpis zamiast trafiać do dotychczasowego, przez co alert „nowy błąd” z produkcji odpalał się przy zwykłym starcie serwera; zdarzenia mają teraz stałą grupę. ([#zdarzenia-serwera-grupa](https://github.com/iplweb/bpp/issues/zdarzenia-serwera-grupa))
- Komparator publikacji PBN i komparator udziałów PBN („Problemy PBN”) nie
  pokazują już domyślnie lat 2022–2025 wpisanych na sztywno. Oba mają teraz
  pod ścieżką nawigacji ten sam pasek „Okres ewaluacji” co komparator PBN
  i komparator źródeł PBN (2022–2025 albo 2026–2030, domyślnie okres bieżący),
  a pola „Rok od” / „Rok do” są domyślnie wypełnione latami wybranego okresu;
  własny zakres lat nadal można wpisać ręcznie. Wybrany zakres lat widać
  w nagłówku strony. W komparatorze publikacji zakres lat zapamiętany w jednym
  okresie nie przenosi się już do drugiego, a link „Eksportuj do XLSX” działa
  także wtedy, gdy wyszukiwana fraza zawiera znak „&”. W „Problemach PBN”
  kafelki „Statystyki” liczą teraz te same lata co tabela poniżej (dotąd
  liczyły wszystkie lata, więc liczby nie zgadzały się z listą), a pole
  „Szukaj” przestało kończyć się błędem serwera — każde wyszukiwanie dawało
  dotąd stronę błędu.
  Przełączenie okresu na pasku „Okres ewaluacji” w komparatorze publikacji,
  komparatorze źródeł i „Problemach PBN” nie przenosi już ręcznie wpisanych lat
  „Rok od” / „Rok do” — po kliknięciu drugiego okresu strona pokazuje lata tego
  okresu, więc pasek nie wskazuje innego okresu niż dane (pozostałe filtry,
  np. wyszukiwana fraza, zostają). W komparatorze źródeł PBN puste albo
  błędne pole „Minimalny rok” na stronie „Przebuduj” nie kończy się już
  błędem serwera, a błędna wartość daje komunikat. „Minimalny rok” jest
  domyślnie pierwszym rokiem okresu wybranego na pasku (dla 2026–2030 — 2026,
  dotąd zawsze 2022); puste pole oznacza ten sam rok. Strona postępu
  przebudowy nie zostaje już na „Inicjalizacja…”, gdy automatyczne
  odświeżanie nie ruszy — przeładowuje się sama i po zakończeniu przechodzi
  do listy. W „Problemach PBN” szczegóły problemu mają panel „Działania”:
  przy pracy z PBN, której nie ma w BPP — „Zaimportuj pracę z PBN do BPP”
  (importer publikacji z wpisanym identyfikatorem PBN), przy autorze, którego
  nie ma w BPP — „Utwórz autora w BPP” (formularz z imieniem, nazwiskiem,
  ORCID i identyfikatorem PBN), a przy każdym problemie — „Otwórz pracę
  w PBN”.
  Na wszystkich stronach z paskiem „Okres ewaluacji” (także liczba N,
  optymalizacja ewaluacji, metryki) przełączenie okresu wraca teraz na pierwszą
  stronę listy i kasuje filtr pojedynczego roku, żeby nie zostawał rok spoza
  wybranego okresu. Lista „Problemy PBN” jest stronicowana (po 50 pozycji,
  od najnowszych) i otwiera się szybko także przy tysiącach pozycji; kafelki
  „Statystyki” i pole „Szukaj” nadal obejmują cały wybrany zakres lat, a nie
  jedną stronę.
  W „Problemach PBN” pole „Szukaj” znajduje teraz rozbieżności dyscyplin także
  po nazwisku lub imieniu autora z BPP (tego, który jest widoczny w wierszu).
  W instalacjach obsługujących więcej niż jedną uczelnię lista „Problemy PBN”,
  jej statystyki i strony szczegółów pokazują wyłącznie oświadczenia
  instytucji bieżącej uczelni (dotąd wszystkie uczelnie widziały wspólną
  listę); w instalacjach z jedną uczelnią nic się nie zmienia.
  Jeśli w takiej instalacji uczelnia nie ma ustawionego identyfikatora PBN
  (moduł redagowania → Uczelnia → pole „Odpowiednik w PBN”), „Problemy PBN”
  i strony szczegółów pokazują o tym wyraźny komunikat zamiast listy — bez
  identyfikatora nie da się ustalić, które oświadczenia dotyczą tej uczelni. ([#fd514](https://github.com/iplweb/bpp/issues/fd514))
- Komparator publikacji PBN (menu PBN) porównuje pola tą samą regułą co „🧩 Wzbogać z PBN” w formularzu rekordu i przestał pokazywać fałszywe różnice. Co było źle: „Strony” wychodziły jako różne prawie w każdej pracy z zakresem stron (komparator czytał z danych PBN niewłaściwe pole), „Język” — prawie zawsze (nazwa języka z BPP była porównywana z kodem z PBN), DOI zapisany w PBN jako adres ``https://doi.org/…`` był „innym” DOI, a tytuł różniący się tylko podwójną spacją albo znacznikami HTML — innym tytułem; pole „Streszczenie” nie porównywało niczego, a włączenie pola „Słowa kluczowe” kończyło się błędem strony. Co jest teraz: strony są porównywane z zakresem stron z PBN (półpauza i łącznik to to samo), język — po kodzie z PBN zamienionym na język ze słownika BPP, DOI — po samym numerze, tytuł — bez znaczników, nadmiarowych odstępów i kropki na końcu („Tytuł.” i „Tytuł” to ten sam tytuł; także w „Wzbogać z PBN”), adres WWW jest zgodny, gdy adres z PBN jest w którymkolwiek z dwóch pól adresu rekordu; streszczenia i słowa kluczowe są rzeczywiście porównywane. Komparator zgłasza też braki, które wcześniej pomijał: rok, tom albo ISSN wpisany tylko po jednej stronie (ISSN i e-ISSN oraz ISBN i e-ISBN osobno), tom także w wydawnictwach zwartych. Po aktualizacji lista różnic w komparatorze publikacji PBN będzie więc inna niż dotąd — krótsza o fałszywe różnice, dłuższa o rzeczywiste braki. Zasady porównywania pól są opisane w dokumentacji („PBN: wysyłanie prac, kolejka i porównanie” → „Komparator publikacji PBN — jak porównywane są pola”). ([#fd517](https://github.com/iplweb/bpp/issues/fd517))
- Importer publikacji podpowiada punktację książek, redakcji i rozdziałów z uwzględnieniem zwiększenia dla dyscyplin HST (nauki humanistyczne, społeczne, teologiczne, o rodzinie). Dotąd w kroku „Punktacja” importer proponował zawsze punktację bazową — np. 20 pkt za redakcję monografii u wydawcy z poziomu I — a gdy wszyscy redaktorzy mieli dyscypliny HST, po zapisaniu rekordu pojawiał się komunikat „Nie można obliczyć punktów dla dyscyplin”, bo dla takiej pracy wymagane jest 40 pkt. Teraz, gdy wszystkie dyscypliny autorów są HST, sugestia od razu zawiera wartość zwiększoną zgodnie z rozporządzeniem (monografia 300/120 zamiast 200/80, redakcja 150/40/10 zamiast 100/20/5, rozdział 75 zamiast 50), a pod nią widać informację „dyscypliny HST — zwiększenie z … pkt do … pkt”. Gdy autorzy mają dyscypliny HST i inne, importer proponuje punktację bazową, a żółty komunikat przypomina, żeby jej nie zwiększać (zwiększenie dla autorów HST system liczy sam). Sugestia i sprawdzanie punktów przy zapisie korzystają teraz z jednej tabeli progów, więc nie mogą się już rozjechać. Zmiana nie dotyczy artykułów w czasopismach ani rekordów już zapisanych — ich punktów nie zmieniamy automatycznie. ([#fd637](https://github.com/iplweb/bpp/issues/fd637))
- Praca z 0 punktów MNiSW (np. podręcznik do ćwiczeń, który nie jest monografią naukową) nie daje już czerwonego błędu po zapisie. Wcześniej przy zapisie takiej książki w module redagowania pojawiał się komunikat „Nie można obliczyć punktów dla dyscyplin dla …: Rekordu nie można dopasować do żadnej z grup monografii. poziom_wydawcy=1, ksiazka=True, …”, przez co wyglądało to na błąd w danych. Teraz po zapisie wydawnictwa zwartego lub ciągłego z wartością 0 w polu „Punkty MNiSW” pojawia się żółte ostrzeżenie „Praca … ma 0 punktów MNiSW, więc nie jest punktowana — punkty dla dyscyplin nie będą liczone”, z przypomnieniem, żeby uzupełnić punkty, jeżeli praca powinna je mieć. Zapis rekordu, wysyłka do PBN i oświadczenia działają jak dotąd, a praca z 0 punktów jak wcześniej nie wlicza się do slotów ani raportów ewaluacyjnych. Praca z punktami większymi od zera, która nie pasuje do żadnej grupy (np. monografia za 7 punktów), nadal dostaje czerwony komunikat o błędzie. ([#fd645](https://github.com/iplweb/bpp/issues/fd645))
- Biogram autora na stronie autora jest teraz wyjustowany (z dzieleniem wyrazów), a nagłówki wstawione w edytorze („Nagłówek 2”, „Nagłówek 3”, „Nagłówek 4”) są pogrubione i wyraźnie odróżniają się od tekstu — wcześniej tekst był wyrównany do lewej i nie dało się go wyjustować, a „Nagłówek 2” był zwykłą, niepogrubioną czcionką, większą nawet od nagłówka sekcji „Biogram”, przez co biogram wyglądał na niesformatowany. Tak samo wygląda podgląd na żywo na stronie „Mój profil” i sam edytor biogramu. Pod edytorem biogramu (strona „Mój profil” oraz formularz autora i „Profile autorów” w module redagowania) jest podpowiedź: oprócz przycisków na pasku działają skróty jak w Markdownie wpisywane w edytorze, np. ``**tekst**`` pogrubia, ``##`` i spacja na początku wiersza robi nagłówek, ``-`` i spacja zaczyna listę. Zmiana dotyczy tylko wyglądu — treść zapisanych biogramów się nie zmienia. ([#fd659](https://github.com/iplweb/bpp/issues/fd659))
- Raport „Rozbieżności rekordów i dyscyplin” (moduł redagowania) zwracał błąd 500 na instalacjach aktualizowanych od grudnia 2025 — aktualizacja bazy kasowała widoki, z których raport czyta, i nie odtwarzała ich. Widoki są teraz odtwarzane przy każdej aktualizacji, a system sam zgłasza administratorom, gdyby po aktualizacji brakowało w bazie jakiejkolwiek tabeli lub widoku. ([#raport-rozbieznosci-dyscyplin-500](https://github.com/iplweb/bpp/issues/raport-rozbieznosci-dyscyplin-500))

### Dokumentacja

- Nowa strona dokumentacji „Pierwszy miesiąc z BPP” — lista kolejnych kroków dla biblioteki po wdrożeniu BPP (konta, importy z kadr, POL-on i PBN, duplikaty, zgłoszenia, oświadczenia, wysyłka do PBN, raporty) z odnośnikami do szczegółowych instrukcji. ([#pierwszy-miesiac](https://github.com/iplweb/bpp/issues/pierwszy-miesiac))

### Usprawnienie

- Szybsza strona główna i formularz wyszukiwania dla niezalogowanych. Strona główna jest teraz podawana z gotowej kopii, tak jak pozostałe strony przeglądania. Kopia odświeża się od razu po zmianie artykułu (także po zdjęciu go z publikacji lub usunięciu), odliczania do przerwy technicznej albo szablonu edytowanego w module redagowania. Formularz wyszukiwania odczytuje ustawienia widoczności pól jednym zapytaniem zamiast kilkuset. Nowe polecenie `manage.py cache_publiczny_statystyki` pokazuje, jak często strony są podawane z gotowej kopii i co ją unieważnia. ([#cache-anonim-strona-glowna](https://github.com/iplweb/bpp/issues/cache-anonim-strona-glowna))
- Dla deweloperów: gotowa baza demo (motyw Trylogia, stan po skryptach zrzutów ekranu) do pobrania z GitHub Release — ``make demo`` uruchamia na niej ``run-site``, ``make pr PR=N DUMP=demo`` testuje na niej PR, a ``make demo-dump-opublikuj`` ją przebudowuje. ([#demo-dump](https://github.com/iplweb/bpp/issues/demo-dump))
- Odczyt danych publikacji z pliku PDF (opcja, wymaga kontenera GROBID): w importerze publikacji nowy kafelek „Plik PDF”, a plik PDF można upuścić w dowolnym miejscu strony importera — tytuł, autorzy, DOI, czasopismo i streszczenie odczytują się z pliku, a gdy jest w nim DOI, resztę uzupełniają CrossRef i PBN. W formularzu „Zgłoś publikację” przeciągnięty albo wybrany PDF wypełnia tytuł, rok i link DOI, a przy dostępie ograniczonym od razu dołącza się do zgłoszenia.
  Pliki PDF przesłane do importera widać w module redagowania (Sesje importu → „Pliki PDF”): można je pobrać i skasować — zaznaczone, starsze niż N dni albo te, których import się zakończył. ([#grobid-odczyt-pdf](https://github.com/iplweb/bpp/issues/grobid-odczyt-pdf))
- Komparator publikacji PBN: przy różnicy w tytule, roku, DOI, ISBN, ISSN, adresie WWW, tomie, stronach, numerze zeszytu, języku, słowach kluczowych i streszczeniu jest przycisk „← ustaw”, który jednym kliknięciem przenosi wartość z PBN do rekordu BPP. Zmiana trafia do historii rekordu jako „Wzbogacono z PBN…” (można ją cofnąć), a różnica zostaje na liście oznaczona „✓ ustawiono” do następnego przeliczenia; po kliknięciu strona wraca do tej samej pracy. Adres WWW z PBN trafia do pola „Adres WWW (wolny dostęp)” (także w „Wzbogać z PBN”). Gdy strzałki nie ma, pod wartością z PBN jest krótkie wyjaśnienie dlaczego — np. BPP nie przyjmuje adresu doi.org (tworzy go sam z pola DOI), różni się tylko zapis albo wartość pochodzi z książki nadrzędnej. Wartości (tytuły, adresy, wydawcy, konferencje, słowa kluczowe, serie) nie są już obcinane — widać je w całości. Tabele różnic zajmują całą szerokość okna, mają równe kolumny i wczytują własne style, które dotąd nie trafiały na stronę. ([#komparator-ustaw-w-bpp](https://github.com/iplweb/bpp/issues/komparator-ustaw-w-bpp))
- Asystent AI (serwer MCP) i REST API mogą dodawać i poprawiać prace (wydawnictwa ciągłe i zwarte): dopasowanie autorów, czasopisma i duplikatów, zmiana pól i listy autorów, dołączenie pliku (np. PDF), podgląd historii zmian i przywrócenie wcześniejszej wersji — np. „wklejam PDF, wrzuć to do bazy”. Każdy zapis wymaga wcześniejszego podglądu i potwierdzenia, trafia do historii zmian rekordu z nazwiskiem użytkownika i nazwą programu i da się go cofnąć. Funkcja jest domyślnie wyłączona — włącza się ją w ustawieniach uczelni („Pozwól redagować rekordy przez API i asystentów AI (zapis)”); zapisywać mogą tylko redaktorzy, którzy na ekranie zgody zezwolili asystentowi na odczyt i zapis. Ekran zgody pokazuje, na jakie konto jesteś zalogowany i czy program prosi o dostęp tylko do odczytu (nie może wtedy niczego zmienić), czy także o zapis; zgoda na zapis wymaga zaznaczenia potwierdzenia, że asystent AI może popełniać błędy i zmiany trzeba sprawdzać. ([#redakcja-przez-api-i-mcp](https://github.com/iplweb/bpp/issues/redakcja-przez-api-i-mcp))
- Szybsza strona główna, przeglądanie po latach, podpowiedzi wyszukiwania, OAI i API na serwerach obsługujących kilka uczelni. Zawężanie publikacji do uczelni nie porównuje już całych rekordów (z opisem, streszczeniami i indeksem wyszukiwania), żeby usunąć powtórzenia, tylko wybiera je po identyfikatorze. ([#scope-rekord-bez-distinct](https://github.com/iplweb/bpp/issues/scope-rekord-bez-distinct))
- Komparator publikacji PBN porównuje teraz wszystkie prace powiązane z PBN,
  a nie — jak dotąd — tylko pierwszych 100 wydawnictw ciągłych i 100 zwartych
  z wybranych lat. Porównanie liczy się w tle po kliknięciu „Przelicz
  porównanie”: strona postępu pokazuje pasek z liczbą porównanych prac, a po
  zakończeniu wraca do listy. Lista pokazuje gotowe wyniki z informacją „Stan
  na …” (data ostatniego przeliczenia), jest stronicowana po 20 prac i otwiera
  się szybko także przy dużej bazie; filtry (lata, typ publikacji, wyszukiwana
  fraza, wybór porównywanych pól) oraz „Eksportuj do XLSX” obejmują wszystkie
  prace z wybranego zakresu lat. Do zakończenia przeliczania widać poprzednie
  wyniki. Przeliczenie korzysta wyłącznie z lokalnej kopii danych pobranych
  z PBN — niczego do PBN nie wysyła — i wymaga aktualnych danych (strona
  „Pobieranie z PBN”). Zaznaczenie pola „Słowa kluczowe” nie kończy się już
  błędem serwera.
  Prace, których dane w PBN mają nietypową postać, nie przerywają przeliczania:
  pozostałe pola i prace są porównywane, a nad listą pojawia się informacja
  „Nie udało się porównać: N” z przykładem. Naraz działa jedno przeliczanie;
  jeśli zostanie przerwane (np. przez restart serwera), po kilku minutach bez
  postępu strona pokazuje „Ostatnie przeliczanie zostało przerwane” i przycisk
  „Przelicz porównanie” wraca — dotychczasowe wyniki zostają. ([#fd514](https://github.com/iplweb/bpp/issues/fd514))
- Moduł redagowania: jeden przycisk „Pobierz z PBN” przy polu „Odpowiednik w PBN”. Wcześniej w formularzu wydawnictwa ciągłego i zwartego trzeba było wybrać, według czego szukać odpowiednika („Pobierz po DOI”, a w zwartym także „Pobierz po ISBN”), po adresie WWW nie dało się szukać wcale, a komunikaty wyskakiwały w osobnych okienkach. Teraz jest jeden przycisk „Pobierz z PBN”, a BPP samo próbuje kolejno: DOI, „Adres WWW”, „Publiczny adres WWW”, ISBN i E-ISBN — najpierw w danych z PBN pobranych do BPP, potem (DOI, ISBN) na serwerze PBN. Rekord wskazany jednoznacznie — tego samego rodzaju co praca (artykuł, książka, rozdział) i znaleziony jako jedyny po DOI albo po adresie WWW / ISBN przy zgodnym tytule — jest od razu wstawiany w pole, z informacją, po czym go znaleziono; gdy pasuje kilka rekordów, tytuł lub rodzaj jest inny (np. rozdział z ISBN-em albo DOI książki) albo rodzaju nie da się ustalić, pod przyciskiem pojawia się lista z przyciskami „Wybierz”. Gdy jedyną przeszkodą jest nieustalony rodzaj pracy, pod listą jest podpowiedź („Wybierz »Charakter formalny«, żeby BPP mogło samo wstawić pasujący rekord”). Rekordy usunięte w PBN są pomijane, a przy niedostępnym serwerze PBN wynik powstaje z danych już pobranych. Przy braku wyniku BPP wypisuje, co sprawdziło („Nie udało się znaleźć odpowiednika w PBN (sprawdzono: …)”), a przy pustych polach podpowiada, co uzupełnić. Na liście do wyboru pierwsze są rekordy z rokiem zgodnym z formularzem. Wszystkie komunikaty są pod przyciskiem, bez wyskakujących okienek. Przycisk jest widoczny tylko wtedy, gdy rekord nie ma jeszcze odpowiednika. Ten sam przycisk doszedł w formularzu autora, źródła (szuka po ISSN, E-ISSN i nazwie) oraz wydawcy (po nazwie). Przycisk niczego nie zapisuje sam — odpowiednik zostaje zachowany po zapisaniu rekordu. Opis: dokumentacja redaktora, „PBN: wysyłanie prac, kolejka i porównanie” → „Praca jest już w PBN — przycisk »Pobierz z PBN«”. ([#fd515](https://github.com/iplweb/bpp/issues/fd515))
- Moduł redagowania: akcja grupowa „Pobierz odpowiedniki z PBN (w tle)” na listach wydawnictw ciągłych i zwartych. Wcześniej odpowiednik w PBN dało się ustalić tylko pojedynczo, w formularzu każdej pracy. Teraz można zaznaczyć na liście wiele prac (do 500 bez odpowiednika w jednym zleceniu) i zlecić wyszukanie odpowiedników w tle — tą samą metodą co przycisk „Pobierz z PBN” (DOI, adresy WWW, ISBN). To wyłącznie pobieranie: do PBN nic nie jest wysyłane. Po zleceniu pojawia się komunikat z odnośnikiem do strony postępu i raportu (także: menu „Wprowadzanie danych” → „Pobieranie odpowiedników z PBN”), a po zakończeniu — powiadomienie. Raport podaje dla każdej pracy wynik: znaleziono i ustawiono odpowiednik (po czym), do ręcznego wyboru (kilku kandydatów albo dopasowanie niepewne), odpowiednik przypisany już do innego rekordu (możliwy duplikat), nie znaleziono, brak danych do wyszukania (bez DOI, adresu WWW i ISBN), błąd połączenia z PBN. Odpowiednik jest ustawiany tylko przy wskazaniu jednoznacznym, z wpisem w historii rekordu („PBN UID ustawiony automatycznie (grupowo) po: …”); pozostałe prace zostają nietknięte. Prace, które mają już odpowiednik, są pomijane. Zlecenie przerwane (np. restartem serwera) można ponowić ze strony raportu — dotychczasowe wyniki zostają. Opis: dokumentacja redaktora, „PBN: wysyłanie prac, kolejka i porównanie” → „Odpowiedniki dla wielu prac naraz”. ([#fd516](https://github.com/iplweb/bpp/issues/fd516))
- Wzbogacanie istniejącego rekordu danymi z CrossRef i PBN. Dotąd, gdy praca była już w BPP, nie dało się sprawdzić, czy w CrossRef albo w PBN są nowe lub inne dane, bez ponownego importu. Teraz w formularzu wydawnictwa ciągłego i zwartego (moduł redagowania, obok „Historia”) są przyciski „🧩 Wzbogać z CrossRef” (gdy rekord ma DOI) i „🧩 Wzbogać z PBN” (gdy ma „Odpowiednik w PBN”). Otwierają listę różnic dla tego rekordu: pole po polu wartość w źródle i w BPP, ze statusem (zgodne / różne / brak w BPP / brak w źródle) i różnicami w tekstach zaznaczonymi na poziomie słów, a na górze podsumowanie „Wszystko się zgadza” albo „Różni się N pól: …”. Redaktor zaznacza pola i przyciskiem „⬇️ Przenieś zaznaczone pola do BPP” przenosi tylko je — nic nie jest nadpisywane bez zaznaczenia. Porównywane są: tytuły, rok, DOI, tom, nr zeszytu, strony, ISSN, e-ISSN, ISBN, e-ISBN, adres WWW, język, licencja otwartego dostępu, słowa kluczowe i streszczenie. Słowa kluczowe są dopisywane (wpisane ręcznie zostają), a dane z PBN trafiają osobno do pola słów polskich i angielskich. Porównanie nie łączy się ze źródłem przy każdym otwarciu: nad tabelą widać, z kiedy są dane, a przyciski „🔄 Odśwież z CrossRef” / „🔄 Odśwież z PBN” pobierają je na nowo. Pole zmienione w międzyczasie przez innego redaktora nie jest nadpisywane. Przeniesienie zostawia wpis w historii rekordu („Wzbogacono z CrossRef: pola Strony, Nr zeszytu”), skąd można je cofnąć. Porównywane są też listy autorów (kogo brakuje w BPP, kto jest tylko w BPP, inna kolejność); brakujących dodaje się przyciskiem „👥 Dodaj brakujących autorów w importerze”, który otwiera krok „Autorzy” importera publikacji z samymi brakującymi osobami — po dopasowaniu autora, jednostki i dyscypliny trafiają one do tego samego, istniejącego rekordu (na koniec listy autorów), z wpisem w historii. Przy PBN widać ostrzeżenie, gdy wersja przypięta na profilu instytucji jest inna niż najnowsza w repozytorium. ([#fd517](https://github.com/iplweb/bpp/issues/fd517))
- Odtwarzanie danych rekordu z wcześniejszej wersji publikacji w PBN. W porównaniu „🧩 Wzbogać z PBN” (formularz wydawnictwa ciągłego i zwartego w module redagowania) jest lista „Wersje tej publikacji w PBN” — data każdej wersji z oznaczeniami „najnowsza w PBN” i „przypięta na profilu instytucji”. „Porównaj z tą wersją” przy dowolnej wcześniejszej wersji pokazuje różnice między nią a obecnym rekordem BPP; zaznaczone pola można przywrócić przyciskiem „⬇️ Przenieś zaznaczone pola do BPP”. Dzięki temu rekord zepsuty ręczną edycją, złym importem albo scaleniem da się naprawić z poprawnej wersji zapisanej w PBN. W historii rekordu zostaje wpis „Odtworzono z PBN, wersja z dnia …: pola …”. Z PBN dane są wyłącznie odczytywane — nic nie jest tam wysyłane. ([#fd518](https://github.com/iplweb/bpp/issues/fd518))
- Moduł redagowania: ustalanie odpowiednika PBN autora przyciskiem „Pobierz z PBN” i akcją grupową. Wcześniej odpowiednik autora w PBN trzeba było wyszukać ręcznie w polu „Odpowiednik w PBN” albo uruchamiać dopasowanie z linii poleceń. Teraz w formularzu autora bez odpowiednika jest przycisk „Pobierz z PBN”: jeżeli autor ma ORCID (także dopiero wpisany w formularzu), BPP szuka osoby z tym ORCID w danych pobranych z PBN, a gdy jej tam nie ma — pyta serwer PBN i pobiera ją; jeżeli ORCID brak, szuka po imieniu i nazwisku oraz po autorach prac powiązanych z PBN. Wskazanie jednoznaczne (zgodny ORCID albo imię i nazwisko potwierdzone publikacjami) jest od razu wstawiane w pole. Gdy kandydatów jest więcej albo wskazanie opiera się na samym imieniu i nazwisku, pod przyciskiem pojawia się lista do wyboru — na górze osoba ze zgodnym ORCID, potem, z gwiazdką, osoby z profilu instytucji w PBN, na końcu pozostałe; przy każdej widać, co za nią przemawia. Kilka profili PBN z tym samym ORCID albo inny ORCID wskazanej osoby zawsze oznaczają ręczny wybór (dotyczy też komendy ``dopasuj_autorow_do_pbn``). Osoba będąca już odpowiednikiem innego autora jest oznaczona jako prawdopodobny duplikat i nie da się jej wybrać. Na liście autorów doszła akcja „Pobierz odpowiedniki z PBN (w tle)”: dla zaznaczonych autorów (do 500 bez odpowiednika) ustawia odpowiednik tylko przy wskazaniach jednoznacznych, z wpisem w historii autora, a pozostałych wymienia w raporcie z powodem (do ręcznego wyboru, możliwy duplikat, nie znaleziono). Istniejący odpowiednik nigdy nie jest nadpisywany. Opis: dokumentacja redaktora, „Autorzy” → „Odpowiednik autora w PBN — przycisk »Pobierz z PBN«”. ([#fd519](https://github.com/iplweb/bpp/issues/fd519))
- Raporty: pole zapytania w formularzu źródła danych (moduł redagowania →
  **Raporty** → **Źródła danych**) jest teraz edytorem. Zapytanie jest
  kolorowane (nazwy pól, operatory, wartości, parametry w klamrach), a przycisk
  **„Formatuj”** rozbija długie zapytanie na wiersze według ``and``/``or``
  i nawiasów — zmienia wyłącznie układ, treść zapytania zostaje ta sama. Dla
  języka DjangoQL edytor podpowiada w trakcie pisania pola wybranego modelu
  (po wpisaniu np. ``charakter_formalny.`` — pola charakteru formalnego) oraz
  wartości; zmiana **„Podstawowego modelu”** od razu zmienia podpowiedzi. Dla
  języka django-dsl pod polem jest rozwijana lista **„Dostępne pola”**
  i **„Skróty”** — kliknięcie nazwy wstawia ją do zapytania. Wcześniej było to
  zwykłe pole tekstowe, a literówkę w nazwie pola widać było dopiero po zapisie. ([#fd521](https://github.com/iplweb/bpp/issues/fd521))
- Raporty: lista **„Podstawowy model”** w formularzu źródła danych (moduł
  redagowania → **Raporty** → **Źródła danych**) zawiera teraz tylko model, z którego
  faktycznie buduje się raporty — **rekord** (wszystkie publikacje) — zamiast
  kilkuset pozycji ze wszystkimi tabelami systemu; przy dodawaniu nowego źródła
  danych jest on od razu wybrany. Po autorze, jednostce czy charakterze
  formalnym filtruje się w zapytaniu, w ramach rekordu. Źródła danych zapisane wcześniej z innym
  modelem działają bez zmian: ich model nadal jest widoczny w formularzu i można
  je edytować. ([#fd522](https://github.com/iplweb/bpp/issues/fd522))
- Raporty: model wybiera się teraz tylko raz — w źródle danych. Z formularza
  tabeli (moduł redagowania → **Raporty** → **Tabele**) oraz ze składowych
  raportu (**Raporty** → **Raporty** → „Składowe raportu”) zniknęło pole
  **„Podstawowy model”**, które powtarzało wybór ze źródła danych i mogło się
  z nim rozjechać. Nazwy atrybutów kolumn tabeli są sprawdzane względem modelu
  źródła danych, z którym tabela jest użyta w raporcie. Sekcja typu „wszystkie
  rekordy oprócz pasujących do źródeł danych raportu” (w domyślnych raportach
  „4.3. Inne”) nie wymaga już wskazania modelu. Istniejące tabele i raporty
  działają bez zmian. ([#fd524](https://github.com/iplweb/bpp/issues/fd524))
- Punkty i typ MNiSW mają teraz w zapytaniach drugą, nową nazwę: ``punkty_mnisw`` i ``typ_mnisw``. Działają one tak samo jak dotychczasowe ``punkty_kbn`` i ``typ_kbn`` — w „Szukaj zapytaniem”, w wyszukiwarkach DjangoQL modułu redagowania, w zapytaniach źródeł danych raportów („Raporty” → „Źródła danych”, oba języki zapytań) oraz w API. Dotychczasowe nazwy działają bez zmian, więc zapisanych zapytań i źródeł danych nie trzeba poprawiać. Nowe nazwy pokazują też przykłady w pomocy „Szukaj zapytaniem” oraz zapytanie tworzone z formularza wyszukiwarki (przycisk tłumaczący wyszukiwanie na DjangoQL); w źródłach danych raportów można je łączyć ze ścieżką (``typ_mnisw__nazwa``, ``punkty_mnisw__gte``). Nowych nazw można też użyć w tabelach raportów („Raporty” → „Tabele” → sekcja „Kolumny”): w polu „Atrybut” kolumny (``punkty_mnisw``, ``typ_mnisw``, ``typ_mnisw.nazwa`` — z wyświetlaniem, sortowaniem po kliknięciu w nagłówek i eksportem) oraz w polu „Szablon” (``{{ record.punkty_mnisw }}``, ``{{ record.typ_mnisw.nazwa }}``), a także w szablonach opisu bibliograficznego. W API (``/api/v1/``) rekordy publikacji mają dodatkowe klucze ``punkty_mnisw`` i ``typ_mnisw`` obok dotychczasowych ``punkty_kbn`` i ``typ_kbn``.

  **Uwaga — zmiana nagłówków w plikach eksportu.** W plikach pobieranych przyciskiem „Eksport” z list modułu redagowania (wydawnictwa ciągłe, wydawnictwa zwarte, patenty, prace doktorskie i habilitacyjne) kolumny ``typ_kbn`` i ``punkty_kbn`` nazywają się teraz ``typ_mnisw`` i ``punkty_mnisw``; w eksporcie z listy „Rozbieżności dyscyplin źródeł” kolumna ``punkty_kbn`` to ``punkty_mnisw``. Kolejność kolumn i zawartość się nie zmieniły. Jeżeli korzystasz z własnych arkuszy, makr lub skryptów, które odwołują się do tych kolumn po nazwie nagłówka, trzeba w nich poprawić nazwy. Pliki te nie są wczytywane z powrotem do BPP. Nazwy pól w bazie danych pozostają bez zmian. ([#fd527](https://github.com/iplweb/bpp/issues/fd527))
- Importer publikacji przejmuje z CrossRef więcej danych. Dotąd na ekranie weryfikacji, w ramce „Kategoryzacja pól z API”, 17 pól odpowiedzi CrossRef trafiało do grupy „Ignorowane” — m.in. data utworzenia rekordu (``created``), DOI książki nadrzędnej rozdziału (``relation``), daty wydania (``issued``, ``published-online``) i podtytuł — co wyglądało na utratę danych. Teraz: data utworzenia rekordu w CrossRef trafia do pola „Dostęp dnia (wolny dostęp)”, gdy praca ma licencję Creative Commons, a w pozostałych przypadkach do „Dostęp dnia (płatny dostęp)” (na ekranie weryfikacji widać ją w wierszu „Dostęp dnia”); przy rozdziale krok „Dopasowanie źródła” sam wybiera wydawnictwo nadrzędne o DOI podanym przez CrossRef (najpierw z BPP, potem z PBN), a gdy go nie ma — mówi o tym; rok publikacji, gdy brak daty ``published``, jest brany z ``issued``, ``published-online`` albo ``published-print`` (wcześniej import takiej pracy kończył się komunikatem o braku roku); podtytuł jest dopisywany do tytułu po dwukropku. Pola opisujące sam wpis w rejestrze CrossRef (m.in. ``indexed``, ``deposited``, ``member``, ``prefix``, ``score``, liczba cytowań w CrossRef, lista cytowanej literatury) są pokazywane w nowej grupie „Pominięte celowo — metadane techniczne Crossref”, z powodem pominięcia przy każdym polu. Zmiana nie dotyczy rekordów już zaimportowanych ani adresu WWW pracy, który jak dotąd trafia do pola „Adres WWW (płatny dostęp)”. ([#fd638](https://github.com/iplweb/bpp/issues/fd638))
- W „Mapowaniach typów CrossRef na BPP” (Dane systemowe) każdy typ CrossRef ma nowe pole „Typ MNiSW”. Dotąd mapowanie podpowiadało przy imporcie tylko charakter formalny i rodzaj rekordu, a „Typ MNiSW” trzeba było wybierać ręcznie przy każdej pracy. Teraz, gdy administrator przypisze typ MNiSW (np. `journal-article` → „PO”), importer publikacji ustawia go sam w kroku „Weryfikacja” (zielony komunikat „Na podstawie typu … ustawiono: … typ MNiSW …”), a przycisk „Pobierz z CrossRef” wpisuje go w formularz nowego rekordu. Redaktor może podpowiedź zmienić; puste pole w mapowaniu działa jak dotąd. Nowa kolumna i filtr „Typ MNiSW” są też na liście mapowań. ([#fd639](https://github.com/iplweb/bpp/issues/fd639))
- Link „Repozytorium DSpace” na stronie pracy także dla prac, które trafiły do repozytorium uczelnianego inną drogą niż wysyłka z BPP. Dotąd link do rekordu w repozytorium (karta „Linki zewnętrzne” na publicznej stronie pracy i sekcja „Repozytorium DSpace” na stronie edycji rekordu) miały tylko prace wysłane do repozytorium z BPP. Teraz w menu DSpace (albo Dane systemowe) jest „Wyszukiwanie odpowiedników w DSpace”: po wybraniu uczelni BPP w tle przeszukuje jej repozytorium DSpace 7+ przez publiczne REST API, najpierw po DOI (propozycje pewne), potem po tytule i roku (propozycje prawdopodobne). Redaktor przegląda propozycje, stosuje hurtem wszystkie pewne („Zastosuj wszystkie pewne dopasowania (zgodny DOI)”), a prawdopodobne zatwierdza pojedynczo („Zastosuj zaznaczone propozycje”) albo odrzuca. Zapisane powiązania widać na liście „Odpowiedniki w DSpace”, gdzie można poprawić handle lub adres albo usunąć powiązanie. W ustawieniach uczelni (sekcja „DSpace”) doszła opcja „Linki do repozytorium przez hdl.handle.net” — domyślnie wyłączona, link prowadzi wtedy jak dotąd przez adres repozytorium (…/handle/<handle>). Wyszukiwanie niczego nie wysyła do repozytorium ani nie zmienia w nim; nie zmienia się też eksport do DSpace ani link prac wysłanych z BPP. ([#fd658](https://github.com/iplweb/bpp/issues/fd658))
- Zdjęcie autora może mieć kadr portretowy. Dotąd edytor zdjęcia na stronie „Mój profil autora” i w module redagowania (Profile autorów) pozwalał wybrać tylko kwadrat, więc pionowe zdjęcie legitymacyjne trzeba było mocno przyciąć. Teraz nad ramką edytora są przyciski „Kwadrat” i „Portret (3:4)” — kształt wybiera się osobno dla każdego zdjęcia (także przy „Popraw kadr zapisanego zdjęcia”), a podgląd na żywo, strona autora i miniatura w tabeli Profile autorów pokazują zdjęcie w wybranym kształcie (portret zapisuje się jako 400 × 533 pikseli). Zdjęcia zapisane wcześniej i „Kadruj automatycznie” pozostają kwadratowe; przesuwanie, powiększanie i obrót działają jak dotąd. ([#fd660](https://github.com/iplweb/bpp/issues/fd660))
- Nagłówek sekcji „Biogram” na stronie autora można zmienić. Do tej pory nad notą o autorze zawsze był napis „Biogram”. Teraz autor na stronie „Mój profil autora” (w części „Biogram”, pole „Tytuł sekcji”), a redaktor w module redagowania („Profile autorów”) i w formularzu autora (sekcja „Profil na podstronie autora”, pole „Tytuł sekcji biogramu”) wybiera gotowy nagłówek z listy podpowiedzi — „Biogram”, „O mnie”, „Nota biograficzna”, „Zainteresowania naukowe” — albo wpisuje własny. Puste pole oznacza „Biogram”, więc u autorów, którzy nic nie zmienią, strona wygląda jak dotąd. Zmiana nie dotyczy treści biogramu ani sposobu jej edycji. ([#fd664](https://github.com/iplweb/bpp/issues/fd664))
- Podstrona autora: sekcja „Historia zatrudnienia” nie pokazuje się już, gdy autor ma tylko jedno miejsce zatrudnienia i jest nim jego aktualna jednostka. Dotąd przy jednej jednostce sekcja powtarzała to samo, co widać tuż nad nią w polu „Aktualna jednostka” (np. „Katedra Chemii” w obu miejscach). Sekcja nadal się pokazuje, gdy miejsc zatrudnienia jest co najmniej dwa albo gdy jedyny wpis w historii to inna jednostka niż aktualna (np. zakończone zatrudnienie). ([#fd666](https://github.com/iplweb/bpp/issues/fd666))
- Numery telefonów w BPP. Dotąd nie było gdzie wpisać telefonu ani autora, ani jednostki. Teraz są trzy pola: **„Telefon”** autora (jego własny numer) — w formularzu autora (Redagowanie ➡ Autorzy oraz Profile autorów) i na stronie „Mój profil” ➡ „Edytuj swój profil”, gdzie autor może wpisać go sam; **„Telefon w jednostce”** — nowa kolumna w tabeli powiązań autora z jednostkami (w formularzu autora i w formularzu jednostki), np. numer do pokoju lub katedry, osobny dla każdej jednostki; **„Telefon”** jednostki (ogólny, np. sekretariatu) — w formularzu jednostki. Na stronie autora numery pojawiają się w nowej sekcji „Kontakt” (przy telefonach z jednostek widać nazwę jednostki; telefony z zakończonych zatrudnień nie są pokazywane), a telefon jednostki — na stronie jednostki, pod jej nazwą. Telefony autorów to dane osobowe, dlatego ich widoczność ustawia nowa opcja uczelni „Pokazuj numery telefonów autorów” (Struktura ➡ Uczelnia, sekcja „Strona wizualna”); domyślnie widzą je tylko zalogowani użytkownicy, a niezalogowani ich nie widzą. Telefon jednostki widać zawsze. W API telefon autora dostają, tak jak e-mail, tylko osoby z uprawnieniem do wprowadzania danych. Zmiana nie dodaje automatycznego pobierania numerów z systemu kadrowego. ([#fd667](https://github.com/iplweb/bpp/issues/fd667))
- Strona publikacji: po najechaniu myszą na nazwisko autora na liście autorów pod tytułem pracy pojawia się dymek z pełnym imieniem i nazwiskiem autora z tytułem naukowym (przydatne, gdy na liście autor jest zapisany z inicjałem, np. „KOWALSKI J.” → „dr hab. Jan Kowalski”), afiliacją autora w tej pracy — jednostką i uczelnią (np. „Afiliacja: Katedra Chirurgii, Uczelnia Medyczna”) — dyscypliną, jeśli przypisano ją autorowi w tej pracy (np. „Dyscyplina: nauki medyczne”), oraz numerem ORCID, jeśli autor go ma (np. „ORCID: 0000-0002-1825-0097”). Dane pochodzą z przypisania autora do tej konkretnej pracy, a nie z jego bieżącego zatrudnienia; autor podany w jednostce bez afiliowania na uczelnię ma dopisek „(bez afiliacji)”, dyscyplina odpięta — „(odpięta)”, a przy autorach z obcej jednostki dymek pokazuje samą nazwę jednostki. Dymek działa także z klawiatury (Tab na nazwisku, Esc zamyka), na telefonie (pierwsze stuknięcie pokazuje dymek, drugie przechodzi na stronę autora) i jest odczytywany przez czytniki ekranu. Zmiana nie dotyczy nazwisk w opisie bibliograficznym ani list współautorów na stronie autora. Przy okazji lista autorów na stronie publikacji wczytuje się szybciej przy pracach wieloautorskich (dane jednostek pobierane są jednym zapytaniem zamiast osobno dla każdego autora). ([#fd671](https://github.com/iplweb/bpp/issues/fd671))
- Nowe ustawienia w rekordzie uczelni (Redagowanie → Struktura → Uczelnia) dla uczelni, których dane z poprzednich lat są niepełne. W sekcji „Profil autora (podstrona)” można teraz wybrać, komu (zawsze / tylko dla zalogowanych / tylko dla zespołu / nigdy) pokazywać na podstronie autora: sekcję „Historia zatrudnienia” („Pokazuj historię zatrudnienia na podstronie autora”), sekcję „Metryki ewaluacyjne” („Pokazuj metryki ewaluacyjne na podstronie autora” — metryki i tak widzą tylko osoby uprawnione i sam autor, opcja może je dodatkowo ukryć, np. ustawieniem „nigdy”) oraz przycisk „Raport za ostatnie 4 lata” w sekcji „Raport autora” (przyciski „Raport za rok …” i „Raport szczegółowy…” zostają). Nowe pole „Komunikat na stronie głównej” (pod „Tytuł strony głównej”) pokazuje wpisany tekst w wyróżnionej ramce na górze strony głównej, np. „Baza jest uzupełniana — dane sprzed 2026 r. nie są kompletne”; puste pole = brak ramki. Domyślnie wszystkie opcje mają wartość „zawsze”, a komunikat jest pusty, więc strony uczelni, które niczego nie zmienią, wyglądają jak dotychczas. Metryki ewaluacyjne w menu „ewaluacja” i raporty autorów w module raportów działają bez zmian. ([#fd698](https://github.com/iplweb/bpp/issues/fd698))
- Szybsze pola z podpowiedziami (lista rozwijana z wyszukiwaniem, np. autor, źródło, rekord w PBN) w module redagowania i formularzach. Lista podpowiedzi nie liczy już przy każdym kliknięciu i każdej wpisanej literze wszystkich pasujących rekordów, tylko pobiera kolejne 10. Najbardziej odczuwalne jest to w polach przeszukujących duże tabele, np. publikacje z PBN: przy milionie rekordów podpowiedzi pojawiają się w kilka milisekund zamiast ok. 0,3 s. ([#select2-bez-count](https://github.com/iplweb/bpp/issues/select2-bez-count))
- Lista źródeł w przeglądaniu danych pobiera status źródeł w PBN jednym zapytaniem zamiast osobnego zapytania dla każdego źródła na stronie. ([#zrodla-lista-bez-n1](https://github.com/iplweb/bpp/issues/zrodla-lista-bez-n1))


## bpp 202612.1412 (2026-12-05)

### Usprawnienie

- Metryki jednostek: jednostka, która ma podjednostki (np. wydział z katedrami i zakładami), ma na liście drugi wiersz „z podjednostkami” — zestawienie PDF i podgląd obejmują wtedy osoby z całej jednostki i wszystkich jej podjednostek, z tabelą „Jednostki składowe”. Działa także na uczelniach bez ustawienia „Używaj wydziałów”, więc wydział dostaje swoje metryki obok instytutów (FD#699). ([#fd699](https://github.com/iplweb/bpp/issues/fd699))


## bpp 202611.1411 (2026-12-05)

### Naprawione

- Moduł redagowania: na listach bez panelu filtrów (np. rodzaje jednostek) skrypt strony nie kończy się już błędem przerywającym dalszą inicjalizację listy. ([#admin-lista-bez-filtrow](https://github.com/iplweb/bpp/issues/admin-lista-bez-filtrow))
- Autorzy i inne rekordy bez odpowiednika w PBN nie mają już linku do PBN
  (wcześniej prowadził pod nieistniejący adres „…/None/current”). ([#autor-link-pbn-none](https://github.com/iplweb/bpp/issues/autor-link-pbn-none))
- Błędy pól w publicznych formularzach są czerwone, także w trybie ciemnym. ([#bledy-pol-formularzy](https://github.com/iplweb/bpp/issues/bledy-pol-formularzy))
- Wydawnictwo ciągłe lub zwarte dodawane w module redagowania ze stron „Pobierz z CrossRef API” i „Pobierz z CrossRef ORAZ PBN” (adres formularza z parametrem ``identyfikator_doi``) znów daje się zapisać. Od wersji 202611.1410 zapis kończył się komunikatem o brakujących danych formularza (ManagementForm) i rekord nie powstawał. Importera publikacji, do którego prowadzi przycisk „Dodaj z CrossRef API”, błąd nie dotyczył. ([#crossref-zapis-rekordu](https://github.com/iplweb/bpp/issues/crossref-zapis-rekordu))
- Generowanie danych demo trwa krócej: punkty i sloty każdej pracy są liczone raz (dotąd 3–4 razy: w generatorze i ponownie przy przeliczaniu opisów bibliograficznych). Kreator pierwszego uruchomienia nie liczy już metryk ewaluacyjnych autorów — można je wygenerować później przyciskiem „Uruchom generowanie” na ekranie metryk; polecenie ``create_demo_data`` liczy je nadal. Kreator, panel administracyjny i historia rekordów pokazują nazwę motywu danych demo („Pan Tadeusz”) zamiast jego klucza („pan-tadeusz”). ([#demo-bez-podwojnych-slotow](https://github.com/iplweb/bpp/issues/demo-bez-podwojnych-slotow))
- Wylogowanie z modułu redagowania znów działa: pozycja „Wyloguj” w menu
  kończyła się błędem 405, a teraz wylogowuje tak samo jak na stronie głównej
  (także z serwera logowania uczelni lub Microsoft). Po każdym wylogowaniu
  pojawia się komunikat „Prawidłowo wylogowano z systemu.”. ([#flash-wylogowanie](https://github.com/iplweb/bpp/issues/flash-wylogowanie))
- Importer publikacji: gdy PBN albo CrossRef nie odpowiada, ramka „Źródła danych”
  pokazuje zdanie po polsku z nazwą błędu w nawiasie, np. „Nie udało się połączyć
  z CrossRef (ProxyError). Spróbuj ponownie później…”, zamiast długiego
  technicznego tekstu w rodzaju „HTTPSConnectionPool(host=…): Max retries
  exceeded…”. Szczegóły błędu trafiają do systemu zgłaszania błędów jako
  ostrzeżenie. ([#importer-blad-polaczenia](https://github.com/iplweb/bpp/issues/importer-blad-polaczenia))
- Importer publikacji mówi wprost, gdy CrossRef albo PBN nie zna podanego
  identyfikatora (np. „CrossRef nie zna numeru DOI …. Sprawdź, czy jest wpisany
  w całości”). Wcześniej pokazywał „Problem dostawcy: nie udało się pobrać danych”,
  co sugerowało awarię serwera, choć zwykle była to literówka. ([#importer-nieznany-identyfikator](https://github.com/iplweb/bpp/issues/importer-nieznany-identyfikator))
- Importer publikacji zapisuje w utworzonym rekordzie słowa kluczowe i licencję.
  Wcześniej pokazywał je w kroku „Przegląd”, ale nie trafiały do rekordu. Słowa
  angielskie idą do pola „Słowa kluczowe -- język angielski”, pozostałe do pola
  „Słowa kluczowe -- język polski” (język podaje PBN, a gdy źródło go nie zna —
  decyduje język pracy). Gdy licencji nie ma w słowniku BPP, przegląd mówi, że nie
  zostanie zapisana. Spośród licencji podanych przez CrossRef importer wybiera
  Creative Commons przed warunkami eksploracji tekstu wydawcy. ([#importer-slowa-licencja](https://github.com/iplweb/bpp/issues/importer-slowa-licencja))
- Konfigurator wyglądu: w trybie ciemnym strzałki przy „szukaj”, „przeglądaj” i „raporty” nie przysuwają się już do napisu; podgląd komputera nie pokazuje czasem menu telefonu; strona „Komunikaty i przyciski” w podglądzie „Anonim” nie wisi na „Buduję podgląd…”; widżet UserWay wczytuje się tylko w pierwszej ramce podglądu zamiast w każdej. ([#konfigurator-podglad-bledy](https://github.com/iplweb/bpp/issues/konfigurator-podglad-bledy))
- Kreator pierwszej konfiguracji: przycisk „Nie, skonfiguruję własną uczelnię” w pytaniu o dane demo jest czytelny po najechaniu myszą i po zaznaczeniu klawiaturą (wcześniej biały tekst na białym tle). ([#kreator-hover-przycisk](https://github.com/iplweb/bpp/issues/kreator-hover-przycisk))
- Kreator pierwszej konfiguracji: podczas tworzenia danych demo pasek nie stoi już na 86% — przeliczanie opisów bibliograficznych ma drugi pasek, który pokazuje, ile z ilu obiektów zostało, a pasek generowania rośnie także podczas liczenia slotów książek i metryk ewaluacyjnych. ([#kreator-postep-opisow](https://github.com/iplweb/bpp/issues/kreator-postep-opisow))
- Zgłaszanie publikacji: wysłanie kroku formularza, który nie pasuje do danych zapamiętanych w sesji (np. po „wstecz” lub odświeżeniu po zakończonym zgłoszeniu, po otwarciu formularza w drugiej karcie albo po wygaśnięciu sesji), nie kończy się już błędem serwera ani pustym formularzem bez wyjaśnienia — formularz wraca na początek z komunikatem, że dane z tego kroku nie zostały zapisane, a zgłoszenia już wysłanego i potwierdzonego nie trzeba wysyłać drugi raz. Przy nieaktualnym już linku do poprawy zgłoszenia komunikat pojawia się na stronie głównej. ([#kreator-zgloszenia-powrot](https://github.com/iplweb/bpp/issues/kreator-zgloszenia-powrot))
- Kreator wyglądu, opcja „Menu: na środku”: menu na komputerze stało wyraźnie na lewo od środka paska (o ok. 160–250 px, zależnie od szerokości ekranu), bo przełącznik trybu jasny/ciemny po prawej zabierał część wolnego miejsca. Teraz menu stoi dokładnie na środku paska; na wąskich ekranach ustępuje w lewo, nie nachodząc na przełącznik. ([#menu-srodek-idealnie](https://github.com/iplweb/bpp/issues/menu-srodek-idealnie))
- Wyszukiwarka globalna i formularz wyszukiwania precyzyjnego działają także w starszych przeglądarkach (m.in. Chrome sprzed wersji 85 i Safari sprzed wersji 14): skracanie kodu strony na serwerze przepisywało skrypty na składnię, której te przeglądarki nie rozumieją, przez co skrypt przestawał działać. ([#minifikacja-starsze-przegladarki](https://github.com/iplweb/bpp/issues/minifikacja-starsze-przegladarki))
- Wysyłka do PBN obejmuje „Słowa kluczowe -- język angielski” (jako słowa
  w języku angielskim). Wcześniej to pole było pomijane. Gdy praca ma słowa
  w obu polach, „Słowa kluczowe -- język polski” idą do PBN jako polskie; bez
  słów angielskich — jak dotąd — w języku pracy. ([#pbn-slowa-kluczowe-angielskie](https://github.com/iplweb/bpp/issues/pbn-slowa-kluczowe-angielskie))
- Przełącznik trybu jasny/ciemny (słońce i księżyc na pasku menu) działa jak
  jeden przycisk: każde kliknięcie, w słońce albo w księżyc, przełącza wygląd na
  drugi (dotąd kolejne kliknięcia w podświetlone słońce nic nie robiły). Po
  najechaniu myszą podświetla się cały przełącznik, a jego ramka nie zmienia
  koloru. ([#pigulka-trybu-jeden-przycisk](https://github.com/iplweb/bpp/issues/pigulka-trybu-jeden-przycisk))
- Moduł redagowania, podwójne kliknięcie: „Utwórz «…»” na listach wyboru (autor, wydawca, źródło, konferencja itd.) wysyła teraz jedno żądanie, a dwa równoczesne utworzenia tego samego autora nie kończą się błędem serwera — użytkownik dostaje tego samego autora, a gdy w tej samej chwili dodał go ktoś inny, czytelny komunikat. Celowe dodanie drugiej osoby o tym samym nazwisku działa jak dotąd. Blokada drugiego kliknięcia przycisków zapisu formularza obejmuje też „Zapisz” na listach z edycją w wierszach i nie zostawia już zablokowanego formularza po przerwanym wysłaniu ani po powrocie przyciskiem „wstecz”. ([#podwojne-klikniecie](https://github.com/iplweb/bpp/issues/podwojne-klikniecie))
- Podwójne kliknięcie: blokada drugiego wysłania obejmuje teraz domyślnie wszystkie formularze zapisujące dane — strony publiczne (zgłaszanie publikacji, zmiana hasła, importery, deduplikatory, wysyłki do PBN) i moduł redagowania (potwierdzenia usunięcia, zmiana hasła, import plików, „Toż”, „Wyślij ponownie”, akcje na listach). Eksport z listy redagowania (akcje i przycisk „Eksport”), strona eksportu, raporty i inne pliki generowane na serwerze pobierają się bez opuszczania strony: przycisk pokazuje „Przygotowuję…” do końca pobierania, a gdy serwer zawiedzie albo połączenie się zerwie, strona i zaznaczenia zostają, a przy przycisku pojawia się „Błąd, pliku nie pobrano”. Wyszukiwarki działają jak dotąd. „Utwórz «…»” wydawcy, źródła i serii kliknięte dwa razy (albo przez dwie osoby naraz) oddaje ten sam rekord zamiast błędu serwera, a dwa równoczesne wysłania ostatniego kroku zgłoszenia publikacji zapisują jedno zgłoszenie i wysyłają jedno powiadomienie. ([#podwojne-klikniecie-wszedzie](https://github.com/iplweb/bpp/issues/podwojne-klikniecie-wszedzie))
- Edycja własnego profilu autora: zdjęcie, biogram i profile w innych serwisach są
  jednym formularzem — każdy przycisk „Zapisz zmiany” zapisuje wszystko, bez pytania
  o opuszczenie strony. Błąd w jednym polu nie gubi wybranego zdjęcia. „Podgląd
  strony” otwiera się w okienku na tej samej stronie, a nie w nowym oknie
  przeglądarki. ([#profil-jeden-formularz](https://github.com/iplweb/bpp/issues/profil-jeden-formularz))
- Motyw z zaokrągleniem „pigułka” z kreatora wyglądu: przycisk „Pokaż wszystkie prace/publikacje” na stronie autora, jednostki i wydziału wyglądał jak dwa osobne kółka (przycisk i strzałka menu). Teraz jest to jeden zaokrąglony przycisk ze strzałką jako jego częścią. ([#przycisk-prac-pigulka](https://github.com/iplweb/bpp/issues/przycisk-prac-pigulka))
- Nocne przeliczanie aktualnej jednostki i funkcji autorów (``rebuild_autor_jednostka``): jedno powiązanie autora z jednostką z błędnymi danymi (np. data rozpoczęcia pracy równa dacie zakończenia) nie wycofuje już przeliczenia wszystkich pozostałych. Wadliwe powiązania są pomijane i zgłaszane zbiorczo do monitoringu, z liczbą i identyfikatorami rekordów do ręcznej poprawy. ([#rebuild-autor-jednostka-wadliwy-rekord](https://github.com/iplweb/bpp/issues/rebuild-autor-jednostka-wadliwy-rekord))
- Mapa strony dla wyszukiwarek (``/sitemap.xml`` i pliki
  ``/static/sitemap-*.xml.gz``) znowu odświeża się co noc. Na serwerach, gdzie
  katalog plików statycznych leży poza katalogiem programu, komenda
  ``refresh_sitemap`` kończyła się błędem „Detected path traversal attempt”,
  a wyszukiwarki dostawały starą mapę. Odnośniki w indeksie mapy prowadzą teraz
  przez ``https://``. ([#sitemapy-zapis](https://github.com/iplweb/bpp/issues/sitemapy-zapis))
- Moduł redagowania, listy z przeciąganiem wierszy (autorzy rekordu, rodzaje jednostek, widoczność pól wyszukiwania precyzyjnego): licznik zaznaczonych pozycji pokazuje właściwą liczbę, a zaznaczone wiersze są podświetlane. Wcześniej licznik stał na „Wybrano 0”, bo skrypt akcji kończył się błędem. ([#sortable-akcje-grappelli](https://github.com/iplweb/bpp/issues/sortable-akcje-grappelli))
- Strona wydawcy: przycisk pokazujący książki wydawcy z jedną książką miał
  napis „Pokaż 1 książka”, teraz „Pokaż 1 książkę” (odmiana przez słownik
  polish-inflection zamiast form wpisanych na sztywno). ([#wydawca-pokaz-biernik](https://github.com/iplweb/bpp/issues/wydawca-pokaz-biernik))
- Przeglądanie wydawców: indeks wydawców A–Z wczytuje się szybko także
  w dużych bazach. Wcześniej liczenie publikacji każdego wydawcy wymagało
  czytania całej tabeli rekordów i strona potrafiła nie wczytać się wcale. ([#wydawcy-indeks-szybkosc](https://github.com/iplweb/bpp/issues/wydawcy-indeks-szybkosc))
- Przemapowanie źródeł zostawia pełny i czytelny ślad. (1) Wpis na stronie „Historia” przemapowanej publikacji podaje teraz przy nazwie każdego źródła jego identyfikator w BPP, a przy źródłach skasowanych w PBN (menu PBN → „źródła skasowane w PBN”) także UID skasowanego czasopisma i numer operacji, np. „Przemapowano źródło skasowane w PBN „Gazeta” (ID 120, PBN UID …) → „Gazeta” (ID 45) (przemapowanie źródeł PBN nr 7)”. Wcześniej przy dwóch źródłach o tej samej nazwie wpis brzmiał „Gazeta → Gazeta”, a wpis dla źródeł PBN nie miał numeru operacji. (2) Logi przemapowań są dostępne dla grupy „wprowadzanie danych” w module redagowania, w menu Wprowadzanie danych: „Przemapowania źródeł” i „Przemapowania źródeł PBN”. Są tylko do odczytu: wpisów nie można dodać, zmienić ani usunąć (wcześniej superużytkownik mógł je usuwać). Wcześniej redaktor, który przemapowywał źródła, nie miał do nich wejścia z menu, a log źródeł PBN odmawiał mu dostępu. (3) Strona operacji pokazuje zamiast surowych danych technicznych listę przemapowanych publikacji z linkami „edytuj” i „historia” oraz link „Pokaż w module redagowania” do listy wydawnictw ciągłych zawężonej do tej operacji; publikacje w koszu i usunięte trwale są na niej oznaczone. (4) Przycisk „Cofnij” jest teraz także na stronie operacji, nie tylko na liście „Przemapowania źródeł”, i działa także wtedy, gdy nazwa źródła zawiera apostrof lub cudzysłów — wcześniej w takim przypadku cofnięcie się nie wykonywało. (5) Gdy dwie osoby jednocześnie przenoszą publikacje tego samego źródła, log i historia obejmują dokładnie te publikacje, które operacja faktycznie przeniosła. (6) Niezalogowana osoba, która otworzy adres przemapowania źródła, trafia na stronę logowania, a zalogowana bez uprawnień widzi zwykłą stronę odmowy dostępu. Wcześniej obie dostawały komunikat z nazwą wymaganej grupy. (7) Cofnięcie przemapowania dodaje do kolejki eksportu PBN te publikacje, które po przemapowaniu wysłano do PBN, żeby wróciło tam także poprzednie źródło. Wcześniej w PBN zostawało źródło sprzed cofnięcia. (8) Pole „Źródło docelowe” po kliknięciu podpowiada do 10 podobnych źródeł, a po wpisaniu tekstu pokazuje wszystkie pasujące. Przemapowywanego źródła nie ma już na liście. (9) Gdy w ustawieniach uczelni integracja z PBN albo aktualizacja przy edycji jest wyłączona, przemapowanie nie proponuje wysyłki do PBN i nie dodaje publikacji do kolejki eksportu. Wcześniej robiło to zawsze. (10) Przemapowanie źródła skasowanego w PBN na czasopismo z listy „Źródła z PBN” tworzy źródło rodzaju „periodyk”. Wcześniej kończyło się błędem 500, bo program szukał rodzaju „czasopismo”, którego nie ma w słowniku. (11) Strona „Przemapowanie źródła” dla źródeł skasowanych w PBN: przy każdym źródle docelowym jest przycisk „Wybierz”, dopasowania idą od najlepszych (wcześniej najlepsze czasopisma z PBN były na końcu), każda grupa ma objaśnienie, a „Akceptowalne dopasowania” się rozwijają. (12) Gdy któraś z publikacji jest właśnie wysyłana do PBN, przemapowanie (z wysyłką) i cofnięcie odmawiają i proszą o powtórzenie za chwilę, żeby w PBN nie zostało poprzednie źródło. Gdy publikację wysłano do PBN kilku uczelni, cofnięcie dodaje ją do kolejki jednej z nich i wymienia pozostałe. (13) Powtórzone „Potwierdź” przy wyborze czasopisma z PBN nie tworzy drugiego źródła, a gdy nie ma podobnych źródeł, strona odsyła do zwykłego przemapowania. ([#fd508](https://github.com/iplweb/bpp/issues/fd508))
- Import pracowników i jednostek: poprawione opisy dwóch ustawień, działanie importu
  się nie zmienia. Na ekranie „Zweryfikuj kolumny” dodano objaśnienie pola „Podstawowe
  miejsce pracy” — wcześniej nie było widać, dlaczego wybór „pomiń” niczego nie zmienia.
  Teraz ekran mówi wprost, że import uznaje jednostkę z każdego wiersza za podstawowe
  miejsce pracy, a wynik zmienia tylko wartość ``NIE`` (``TAK`` i puste komórki działają
  tak samo jak „pomiń”). W przeglądzie importu, w Kroku 1, niejasny komunikat
  o „odkładaniu słowników” zastąpiono krótkim opisem obu przycisków: „Zapisz jednostki +
  słowniki” od razu zapisuje też tytuły, stopnie i stanowiska z pliku, a po „Zapisz tylko
  jednostki” zapisuje się je w Kroku 2, przed zapisaniem osób. ([#fd597](https://github.com/iplweb/bpp/issues/fd597))
- Na stronie autora identyfikatory są wyświetlane w jednej liście, z osobnym
  wierszem i przyciskiem kopiowania dla każdego identyfikatora.
  Wartości identyfikatorów nie są już pisane czcionką o stałej szerokości.
  Kopiowanie identyfikatora działa też na serwerach bez HTTPS. ([#fd663](https://github.com/iplweb/bpp/issues/fd663))
- Importer publikacji (także import wielu DOI) i porównanie z CrossRef: wyszukiwanie pracy w PBN po DOI znowu działa — PBN przestał przyjmować dotychczasowy adres zapytania i program pokazywał „nie znaleziono” dla każdej pracy. Gdy PBN nie rozpozna zapytania, importer pokazuje teraz „nie sprawdzono” z powodem; „nie ma w PBN” pojawia się tylko wtedy, gdy PBN odpowie, że nie zna tej pracy. ([#pbn-doi-404](https://github.com/iplweb/bpp/issues/pbn-doi-404))

### Dokumentacja

- Dokumentacja: nowa strona „Dodawanie i blokowanie użytkowników” — zakładanie konta krok po kroku ze zrzutami ekranu, wybór grup, ustawienie hasła i blokowanie konta. ([#dodawanie-uzytkownika](https://github.com/iplweb/bpp/issues/dodawanie-uzytkownika))
- Nowa strona dokumentacji administratora „Powiadomienia o zgłoszeniach publikacji”: kto dostaje e-mail o nowym zgłoszeniu (obsługujący wydziału, grupa „zgłoszenia publikacji”, grupa „wprowadzanie danych”) i jak ustawić powiadomienia osobno dla każdej uczelni we wspólnej instalacji. Poprawiony opis w „Zgłaszaniu publikacji”, który błędnie podawał tylko grupę „wprowadzanie danych”. ([#powiadomienia-o-zgloszeniach](https://github.com/iplweb/bpp/issues/powiadomienia-o-zgloszeniach))
- Dokumentacja: w instrukcji redaktora, na stronie „Wyszukiwanie i redagowanie”, nowa odpowiedź na pytanie „Ile rekordów w danym miesiącu wprowadził dany użytkownik?” — jak połączyć filtr „Utworzone przez” z zapytaniem o datę utworzenia na listach wydawnictw ciągłych, zwartych, patentów, prac doktorskich i habilitacyjnych oraz czego taka liczba nie obejmuje (rekordy w koszu, rekordy bez zapisanego autora wpisu). Program działa bez zmian. ([#fd694](https://github.com/iplweb/bpp/issues/fd694))

### Usprawnienie

- Biogram autora edytuje się w tym samym edytorze wizualnym na stronie „Mój
  profil” i w module redagowania; wyboru formatu Markdown / HTML już nie ma.
  Dotychczasowe biogramy w Markdownie zostały zamienione na HTML bez zmiany
  wyglądu. ([#biogram-tinymce](https://github.com/iplweb/bpp/issues/biogram-tinymce))
- Dwa nowe ustawienia uczelni (domyślnie włączone): „Importer prac: dopisuj autorom brakujące dyscypliny” i „Formularz zgłaszania prac: podpowiadaj dyscypliny autorom bez przypisania”. Po odznaczeniu odpowiednio importer publikacji albo formularz zgłoszeń nie podpowiada dyscyplin autorowi bez przypisania na rok pracy (a importer nie przypisuje mu ich przy tworzeniu rekordu) — można wybrać tylko dyscyplinę przypisaną autorowi na ten rok. ([#blokada-dopisywania-dyscyplin](https://github.com/iplweb/bpp/issues/blokada-dopisywania-dyscyplin))
- Importer publikacji sprawdza pracę w PBN w kroku 2 („Sprawdź w innych
  źródłach”), zaraz po pobraniu danych, a nie przed przeglądem końcowym. Gdy praca
  jest w PBN, krok zestawia dane z wybranego źródła z danymi z PBN i daje wybór:
  „Weź dane z PBN” (praca pobierana od nowa z PBN, wybrane źródło uzupełnia tylko
  braki) albo „Zostaw … i uzupełnij z PBN”. Gdy importer nie powiązał pracy z PBN,
  ten sam krok pokazuje listę rekordów z PBN do wyboru; pracę, której wyszukiwanie
  nie znalazło, można wskazać, wpisując jej PBN UID albo wklejając link do niej
  w PBN. Przy imporcie z PBN krok 2
  pokazuje wynik sprawdzenia w CrossRef. Odpowiednik w PBN można zmienić
  z przeglądu końcowego (odnośnik „zmień”). Importy rozpoczęte przed aktualizacją
  dokończy się bez zmian. ([#importer-krok-zrodel](https://github.com/iplweb/bpp/issues/importer-krok-zrodel))
- Autor edytujący własny profil („Mój profil” → „Edytuj swoją stronę”) może
  wybrać kadr wgrywanego zdjęcia: przesunąć je, powiększyć i obrócić w kwadratowej
  ramce przed zapisem. Wybór kadru jest opcjonalny — bez niego zdjęcie jest, jak
  dotąd, przycinane do środka. Zdjęcie,
  biogram i profile w innych serwisach mają osobne przyciski zapisu i wspólny
  podgląd na żywo, a „Podgląd strony” otwiera w nowym oknie stronę autora
  z niezapisanymi zmianami. Błędy są widoczne na czerwono nad formularzem
  i przy polach. ([#kadrowanie-zdjecia-autora](https://github.com/iplweb/bpp/issues/kadrowanie-zdjecia-autora))
- Kreator wyglądu: czcionek o stałej szerokości (np. „Fira Code”, „Roboto Mono”) nie można już wybrać jako „Inna z Google Fonts” — to czcionki do kodu, w których długie tytuły i listy autorów czyta się gorzej, a na telefonie napisy się nie mieszczą. Motyw, który już ma taką czcionkę, ją zachowuje. Na liście czcionek doszły cztery zaprojektowane z myślą o czytelności (także dla osób słabowidzących i z dysleksją): Atkinson Hyperlegible Next, Lexend, Andika i Inclusive Sans. ([#konfigurator-bez-czcionek-stalej-szerokosci](https://github.com/iplweb/bpp/issues/konfigurator-bez-czcionek-stalej-szerokosci))
- Konfigurator wyglądu jest teraz kreatorem w krokach (Start, Układ, Kolory, Czcionki, Kształt, Szczegóły) z wyszukiwarką opcji. Krok „Start” pokazuje gotowe motywy jako kafelki ze zrzutem strony — kliknięcie od razu wczytuje motyw — a pod nimi samą kolorystykę do wyboru. Podgląd pokazuje domyślnie jedną stronę (do wyboru 4 albo wszystkie) w wersji jasnej, ciemnej albo obu; strony wczytują się po kolei, żeby nie obciążać serwera. Źle ustawiona opcja wyświetla na rozmytym podglądzie czerwoną kartę z informacją, co i gdzie poprawić. Nowe opcje: pasek ścieżki (okruszki) osobny albo połączony z menu (z linią ciągłą, przerywaną lub kropkowaną w wybranym kolorze), wspólny cień menu i okruszków, menu bez strzałek, kafle na stronie głównej z gradientem, fakturą, cieniem albo blaskiem i efektem pod kursorem (światło albo przechył 3D), nowe style przycisków (gradient, trójwymiarowe, miękkie, wielkie litery, pogrubione) oraz możliwość wyłączenia przycisku dostępności UserWay. ([#konfigurator-kreator](https://github.com/iplweb/bpp/issues/konfigurator-kreator))
- Menu główne na telefonie działa jak akordeon: po stuknięciu „Menu” pozycje
  stoją jedna pod drugą na całą szerokość ekranu, a stuknięcie pozycji rozwija
  jej podmenu bezpośrednio pod nią (ponowne stuknięcie je zwija). Rozwijanie
  i zwijanie — całego menu i podmenu — jest płynnie animowane, a strzałka przy
  pozycji obraca się, więc widać, co się skąd rozwija (przy włączonym w systemie
  ograniczeniu ruchu menu zmienia się bez animacji). Po stuknięciu pozycji
  prowadzącej do strony menu zostaje otwarte, a wybrana pozycja jest
  podświetlona z paskiem postępu aż do wczytania nowej strony. Wcześniej
  pozycje układały się obok siebie w kratkę, a podmenu otwierało się jako panel
  przykrywający resztę menu. Na komputerze i tablecie menu się nie zmieniło. ([#menu-telefon-akordeon](https://github.com/iplweb/bpp/issues/menu-telefon-akordeon))
- Monitoring błędów (GlitchTip/Rollbar): serwer zgłasza komunikaty informacyjne „Serwer startuje”, „Serwer przyjmuje połączenia” i „Serwer wyłącza się” z numerem wersji, a przeglądarka zgłasza nieudane pobranie skryptów strony (adres pliku, kod odpowiedzi, rozmiar). Pomijane są zgłoszenia bez treści pochodzące z widgetu dostępności UserWay. ([#monitoring-serwer-online](https://github.com/iplweb/bpp/issues/monitoring-serwer-online))
- Dane demonstracyjne (kreator pierwszego uruchomienia i polecenie
  ``create_demo_data``) mają dziewięć nowych motywów z domeny publicznej: Lalka
  Prusa, Pan Tadeusz, komedie Fredry, legendy polskie, baśnie Andersena, powieści
  Dostojewskiego, Podróże Guliwera, Juliusz Verne i Alicja w Krainie Czarów.
  Nazwiska autorek w motywach z polskimi i rosyjskimi
  nazwiskami są odmieniane („Izabela Łęcka”). ([#motywy-demo-domena-publiczna](https://github.com/iplweb/bpp/issues/motywy-demo-domena-publiczna))
- Kadr zdjęcia autora można poprawić w każdej chwili bez ponownego wgrywania pliku
  („Popraw kadr zapisanego zdjęcia” — na stronie edycji własnego profilu i w module
  redagowania). System przechowuje w tym celu niepubliczny oryginał, bez metadanych;
  usuwa go wyczyszczenie lub podmiana zdjęcia. ([#oryginal-zdjecia-autora](https://github.com/iplweb/bpp/issues/oryginal-zdjecia-autora))
- Strona główna: po najechaniu na kafel w sekcji „Przeglądaj bazę publikacji” (autorzy, jednostki lub wydziały, źródła, wydawcy, lata) przeglądarka pobiera jego stronę z wyprzedzeniem, dzięki czemu po kliknięciu otwiera się szybciej. Działa w przeglądarkach obsługujących Speculation Rules (Chrome, Edge); w pozostałych nic się nie zmienia. ([#prefetch-kafle](https://github.com/iplweb/bpp/issues/prefetch-kafle))
- Administrator ma na stronie autora przycisk „Edytuj profil autora (biogram
  etc.)”, który otwiera formularz autora z tabeli „Profile autorów”. Podgląd
  własnej strony otwiera się w oknie na prawie cały ekran. ([#profil-edycja-administrator](https://github.com/iplweb/bpp/issues/profil-edycja-administrator))
- Moduł redagowania: nowa tabela „Profile autorów” (Wprowadzanie danych) pokazuje,
  którzy autorzy mają zdjęcie, biogram i linki do profili zewnętrznych, i pozwala
  je edytować. Biogram — tu oraz w formularzu autora — edytuje się w edytorze
  wizualnym zamiast wpisywać Markdown lub HTML, a kadr zdjęcia (także już
  zapisanego) wybiera się w edytorze kadru. ([#profile-autorow-admin](https://github.com/iplweb/bpp/issues/profile-autorow-admin))
- Na stronie publikacji (na górze prawej kolumny, na telefonie tuż pod autorami) i na stronie autora jest przycisk „Udostępnij”. Na stronie publikacji otwiera menu z pozycjami „Kopiuj link”, „Wyślij link mailem” (na telefonie także „Udostępnij…” z systemowym menu) oraz „Kopiuj opis bibliograficzny”, „Kopiuj BibTeX” i „Pobierz plik BibTeX (.bib)”; na stronie autora na telefonie od razu otwiera systemowe menu udostępniania, a na komputerze menu z „Kopiuj link” i „Wyślij link mailem”. Po skopiowaniu dymek mówi, co trafiło do schowka; udostępniany jest stały adres strony, bez parametrów śledzących. Karta „Eksport cytowania” na stronie publikacji zmieniła się w krótką „Menedżery bibliografii” (zapis do Zotero, Mendeley i EndNote przez rozszerzenie przeglądarki) — BibTeX jest teraz w menu „Udostępnij”. ([#przycisk-udostepnij](https://github.com/iplweb/bpp/issues/przycisk-udostepnij))
- Strona „Licencje” (odnośnik w stopce): nowa część „Znaki towarowe” o nazwach Scopus, CiteScore, Web of Science, Journal Citation Reports i Journal Impact Factor. Na formularzach importu Impact Factor (JCR) i CiteScore (Scopus) oraz przy danych dostępowych do API Clarivate (formularz uczelni) jest przypomnienie, żeby sprawdzić, czy licencja instytucji pozwala te wartości pobierać, przechowywać i publikować. ([#znaki-towarowe](https://github.com/iplweb/bpp/issues/znaki-towarowe))
- Formularz źródła (moduł redagowania → „Źródło”), tabela „Punktacja źródła”: dwie nowe, opcjonalne kolumny na wskaźniki z serwisu Scopus — „CiteScore” (liczba nieujemna z jednym miejscem po przecinku, np. ``7,3``; przecinek i kropka działają tak samo) oraz „CiteScore (najwyższy percentyl)” (liczba całkowita od ``0`` do ``100``). Wartości spoza zakresu nie dają się zapisać. Na podstawie percentyla system podpowiada kwartyl: jeśli w wierszu danego roku „Kwartyl w SCOPUS” jest ustawiony na „brak”, przy zapisie zostaje wypełniony — ``Q1`` dla percentyla 75–100, ``Q2`` dla 50–74, ``Q3`` dla 25–49, ``Q4`` dla 0–24. Kwartyl wybrany ręcznie ma pierwszeństwo i nie jest nadpisywany, także po późniejszej zmianie percentyla; żeby przeliczyć go ponownie, trzeba ustawić „brak” i zapisać źródło. Istniejące wiersze punktacji pozostają bez zmian (nowe kolumny są w nich puste, kwartyle nietknięte).

  Nowe wartości można też wczytać z pliku: menu „operacje” → „import punktacji źródeł” → przycisk „Nowy import CiteScore (Scopus)”. Import jest domyślnie wyłączony: włącza go administrator (superużytkownik) w formularzu uczelni, sekcja „Scopus”, polem „Uczelnia ma licencję pozwalającą na import z pliku Scopus”, po sprawdzeniu licencji uczelni. Ręczne wpisywanie działa bez tego ustawienia. Import przyjmuje plik XLSX wyeksportowany z listy źródeł Scopus (kolumny ``Source title``, ``CiteScore``, ``Highest percentile``; opcjonalnie ``SNIP`` — pole „Importuj SNIP”, domyślnie odznaczone). Plik nie zawiera roku, więc „Rok” podaje się w formularzu. Źródła są dopasowywane najpierw po ISSN/E-ISSN (jeśli plik ma takie kolumny), a potem po tytule — identycznym z nazwą albo skrótem źródła, bez względu na wielkość liter i znaki diakrytyczne; podobne, ale nie identyczne tytuły nie są dopasowywane. Najpierw pokazywany jest podgląd z wartością obecną i nową, a zapis następuje dopiero po kliknięciu „Zatwierdź i zapisz do bazy”. Gdy wiersz pliku pasuje do kilku źródeł albo kilka wierszy pasuje do jednego źródła, system niczego nie wybiera sam: pokazuje kandydatów (nazwa, ISSN, E-ISSN, wydawca, liczba prac, odnośnik do źródła) i czeka na wskazanie właściwego albo na „pomiń ten wiersz” — wiersz bez decyzji nie jest zapisywany. Czasopisma, których nie ma w BPP, trafiają na osobną listę do pobrania („Pobierz listę niedopasowanych”); nowe źródła nie są tworzone. Wartość już wpisana przy źródle za dany rok zostaje, chyba że zaznaczono „Nadpisz istniejące”; kwartyl Scopus wpisany wcześniej nie jest zmieniany nigdy. Każde zmienione źródło dostaje wpis w historii zmian.

  Czego zmiana nie rusza: dotychczasowy import z pliku JCR nadal zmienia tylko Impact Factor i kwartyl WoS. CiteScore jest zapisywany wyłącznie przy źródle — przyciski „Uzupełnij punktację” i „Dodaj punktację do źródła” w formularzu publikacji oraz strona „rozbieżności punktacji/kwartyli” go nie przenoszą (na publikacje trafia, jak dotąd, sam kwartyl Scopus). ([#fd370](https://github.com/iplweb/bpp/issues/fd370))
- Patenty: w formularzu patentu (Redagowanie → Patenty) doszło pole
  „Pierwszeństwo z polskiego patentu o nr zgłoszenia” — numer zgłoszenia
  polskiego patentu, z którego patent zagraniczny wywodzi pierwszeństwo (FD#449).
  Numer wpisuje się ręcznie, bez odnośnika do rekordu, nawet gdy polski patent
  jest w bazie. Pole, podobnie jak „Kraj”, pokazuje się i jest przyjmowane tylko
  przy typie patentu ``zagraniczny``. W opisie bibliograficznym numer pojawia się
  po numerze zgłoszenia, a przed datą zgłoszenia, np. ``Pierwszeństwo z polskiego
  patentu o nr zgłoszenia: P.123456``; puste pole nie zostawia śladu. Numer widać
  też na stronie rekordu (ramka „Patent” w karcie „Informacje dodatkowe”), w API
  (``/api/v1/patent/``), w eksporcie BibTeX i w wyszukiwaniu na liście patentów
  w module redagowania. Uczelnie z własnym szablonem opisu przypisanym do patentów
  zachowują swój szablon. ([#fd449](https://github.com/iplweb/bpp/issues/fd449))
- Importer publikacji: nowy ekran **„Import wielu DOI”** — zamiast wklejać numery DOI pojedynczo, można wkleić całą listę. Kafelek „Import wielu DOI” jest na stronie głównej importera (menu „redagowanie” → „Import publikacji”), a odnośnik „Zaimportuj wiele DOI naraz” — na ekranie importu po DOI.

  Jak to działa: w pole „Lista numerów DOI” wkleja się numery po jednym w linii (sam numer, np. ``10.1234/abcd.2025.17``, albo adres ``https://doi.org/…``; puste linie i powtórzenia są pomijane) i klika „Pobierz dane”. Otwiera się ekran „Import wielu DOI — paczka nr …” z tabelą, w której każde DOI ma własny wiersz. Dane pobierają się w tle z bazy CrossRef, a tabela odświeża się sama. Dla każdego DOI widać: stan pobierania („W kolejce”, „Pobrano”, „Błąd pobierania” z opisem), informację „już jest w BPP” z odnośnikiem do istniejącego rekordu (to samo DOI albo identyczny tytuł) oraz informację „jest w PBN” z odnośnikami „pokaż w PBN” i „importuj z PBN”.

  System nie tworzy żadnego rekordu sam. Każdą pracę otwiera się przyciskiem „Otwórz w kreatorze” w dotychczasowym kreatorze importu, sprawdza i poprawia (typ, źródło, autorzy, dyscypliny, punktacja, krok „Sprawdź w PBN”) i dopiero wtedy klika „Utwórz publikację”; przycisk „Wróć do paczki” prowadzi z powrotem do tabeli. Prace, których nie trzeba importować, można oznaczyć przyciskiem „Pomiń”, a nieudane pobranie powtórzyć przyciskiem „Ponów”. Błąd pobierania jednego DOI nie zatrzymuje pozostałych.

  Na liście „Sesje importu” doszedł filtr „Nr paczki” — pokazuje importy z jednej paczki (także z wklejonego wielo-wpisowego BibTeX-a); pod tytułem pracy widać odnośnik „paczka nr …”.

  Ograniczenia: jedno zlecenie może zawierać najwyżej 50 różnych numerów DOI (dłuższą listę trzeba podzielić); dane pochodzą wyłącznie z CrossRef, więc DOI zarejestrowane w innych agencjach kończą się „Błędem pobierania”; kolumny „W BPP” i „W PBN” pokazują stan z chwili pobrania danych; sprawdzenie w PBN wymaga skonfigurowanego dostępu uczelni do PBN (bez niego w kolumnie jest „nie sprawdzono”). Import pojedynczej pracy po DOI działa jak dotąd. ([#fd483](https://github.com/iplweb/bpp/issues/fd483))
- Importer publikacji łączy teraz dane z kilku źródeł. Dotąd import po DOI
  (CrossRef), z BibTeX-a, ze strony WWW lub z repozytorium nie wiedział, że
  praca jest już w PBN — odpowiednik trzeba było wyszukać ręcznie dopiero
  w kroku „Sprawdź w PBN”, a autorzy byli dopasowywani wyłącznie po ORCID
  i nazwisku. Teraz zaraz po pobraniu danych importer sam szuka pracy w PBN
  (po DOI, a książki także po ISBN): wiąże rekord z odpowiednikiem w PBN,
  uzupełnia brakujące pola i dopisuje autorom identyfikatory osób z PBN, po
  których rozpoznaje ich w BPP. Przy imporcie z PBN, z BibTeX-a, ze strony
  WWW i z repozytorium importer sam pobiera brakujące dane z CrossRef po
  numerze DOI (np. tytuł czasopisma, streszczenie, strony, licencję, numery
  ORCID) — bez zastępowania danych źródła; przycisk „Pobierz z CrossRef”
  zostaje na wypadek błędnych danych źródła i znika, gdy CrossRef nie zna
  numeru DOI. Rekord utworzony z PBN jest od razu powiązany z pracą w PBN.
  Gdy praca jest w PBN, dyscypliny autorów są podpowiadane z oświadczeń
  w profilu instytucji (źródło dyscypliny: „Z oświadczenia w profilu
  instytucji w PBN”); gdy oświadczenie w PBN różni się od przypisania
  dyscyplin autora na rok pracy albo od zgłoszenia publikacji, przy autorze
  w kroku „Dopasowanie autorów” pojawia się ostrzeżenie lub informacja: co
  jest w PBN, co w drugim źródle i co przyjęto. Skąd pochodzi która informacja, widać w ramce „Źródła
  danych” w krokach „Weryfikacja danych publikacji” i „Dopasowanie autorów”;
  przy każdym automatycznie dopasowanym autorze importer podaje, czy
  rozpoznał go po identyfikatorze PBN, po ORCID, czy po imieniu i nazwisku.
  Pod numerem ORCID autora widać też jego PBN UID.
  Jeśli praca znaleziona w PBN jest już powiązana z innym rekordem w BPP,
  kreator pokazuje ostrzeżenie „Odpowiednik w PBN jest już zajęty”
  z odnośnikiem do tego rekordu. Niedostępność PBN lub CrossRef nie
  wstrzymuje importu — dodatkowe źródło dostaje jedną krótką próbę, a ramka
  podaje, że go nie sprawdzono. Krok „Sprawdź w PBN” wyszukuje też po ISBN
  i nie pozwala wybrać pracy usuniętej w PBN. Po zmianie albo usunięciu
  odpowiednika w tym kroku importer wycofuje dane wzięte z poprzedniej pracy
  w PBN (pola publikacji, identyfikatory osób, numery ORCID, dyscypliny
  z oświadczeń), pobiera dane nowo wskazanej pracy i — jeśli trzeba — wraca
  do kroku „Dopasowanie autorów”; ręczne decyzje redaktora zostają.
  Gdy po połączeniu list autorów zostaje bez pary dokładnie jeden autor ze
  źródła i dokładnie jedna osoba z PBN (np. CrossRef podał samo imię),
  importer pokazuje przy autorze dane tej osoby z przyciskiem „Użyj”.
  Krok „Sprawdź w PBN” pokazuje wyniki wyszukiwania tylko wtedy, gdy odpowiednik
  nie jest jeszcze wybrany; po „Wyczyść wybór” można poszukać innego.
  Wyniki wyszukiwania w PBN mają PBN UID, każdy rekord jest na liście raz,
  a potencjalne duplikaty w PBN (ten sam DOI albo tytuł i rok) są wcięte pod
  rekordem głównym; „Przegląd końcowy” pokazuje
  PBN UID wybranego odpowiednika.
  Autor tworzony w importerze dostaje odpowiednik w PBN także wtedy, gdy tej
  osoby nie było jeszcze w lokalnej kopii danych PBN, a dopasowanemu autorowi bez
  odpowiednika można go ustawić przyciskiem „PBN UID”.
  Importer nie dopasowuje już autora, który ma w BPP inny PBN UID niż osoba
  w danych pracy (wcześniej wystarczało to samo imię i nazwisko albo ORCID). Można
  go wybrać tylko ręcznie, zaznaczając „Tak, wybieram osobę z innym PBN UID”; bez
  tego nie da się przejść dalej ani utworzyć rekordu.
  Ramka „Źródła danych” pokazuje tytuł pracy w PBN i CrossRef i ostrzega, gdy
  różni się od tytułu importowanej pracy.
  Gdy kolejny krok importera ładuje się dłużej, widać kręcące się kółko. ([#fd512](https://github.com/iplweb/bpp/issues/fd512))
- Słownik języków („Dane systemowe” → „Języki”): nieużywane języki można ukryć jednym ruchem, z podglądem. Nowa akcja „Ukryj wszystkie nieużywane (bez zaznaczania)…” oraz dotychczasowa „Ukryj nieużywane spośród zaznaczonych…” najpierw pokazują listę języków, które zostaną ukryte, i tych, które pozostaną widoczne, bo są używane — zmiana następuje dopiero po potwierdzeniu, dotyczy dokładnie listy z podglądu i cofa się ją akcją „Pokaż zaznaczone”. Lista języków ma nowe kolumny „Liczba publikacji” i „Używane” (z sortowaniem) oraz filtr „dwuliterowy kod dla CrossRef: jest / brak”. Te same akcje i kolumna „Używane” działają w słownikach „Charaktery formalne”, „Typy KBN” i „Charakter PBN”. Naprawiono edycję rekordu z ukrytą pozycją słownika: dotąd rekord z ukrytym językiem, typem MNiSW/MEiN lub charakterem formalnym pokazywał puste pole albo nie dawał się zapisać („Wybierz poprawną wartość”) — teraz rekord dalej pokazuje swoją wartość i daje się zapisać, a ukryte pozycje nie pojawiają się na listach wyboru także w polach „Język alternatywny”, „Język oryginalny”, „Charakter formalny”, w języku streszczenia, dodatkowego tytułu i źródła. Import z CrossRef rozpoznaje język pracy w dowolnym języku ze słownika (dotąd formularz wypełniany danymi z CrossRef rozpoznawał tylko angielski, hiszpański i polski, a języki założone z PBN — z kodem trzyliterowym, np. „ukr” — nie dopasowywały się wcale). Pole „Skrót nazwy języka wg API CrossRef” przyjmuje teraz dowolny kod (np. „de”, „uk”) i przy aktualizacji zostało wypełnione dwuliterowym kodem z powiązanego języka PBN (zapasowo z polskiej nazwy języka); tę operację można powtórzyć akcją „Uzupełnij kody CrossRef z PBN (bez zaznaczania)…”, która pokazuje podgląd zmian przed zapisem. Uwaga: przy tej okazji „Kod języka wg BCP 47” języków z kodem trzyliterowym wpisanym automatycznie (np. „ukr”) zmienia się na dwuliterowy („uk”) — ten kod jest używany także w atrybucie ``lang`` tytułów obcojęzycznych na stronach publicznych i w ``xml:lang`` eksportu CERIF/OpenAIRE; kody wpisane ręcznie pozostają bez zmian. Gdy CrossRef wskazuje język, który jest ukryty, formularz wypełniany danymi z CrossRef i krok weryfikacji importera wybierają go i uprzedzają, że po zapisaniu rekordu język zostanie z powrotem pokazany na listach wyboru (z wpisem w „Historii” języka); wybranie innego języka pozostawia go ukrytym. Pokazywanie można wyłączyć w danych uczelni, w sekcji „Opcje edycji”, polem „Ustawiaj status „widoczny” językom ukrytym, gdy tworzony jest rekord z nimi” (domyślnie włączone) — rekord dostaje wtedy język ze źródła, ale język pozostaje ukryty. ([#fd513](https://github.com/iplweb/bpp/issues/fd513))
- W całym interfejsie obowiązuje jedna nazwa: „MNiSW”. Zniknęła nazwa „KBN” (nieistniejącego od lat Komitetu Badań Naukowych) oraz dotychczasowa forma „MNiSW/MEiN” — jest „Typ MNiSW”, „Typy MNiSW”, „Punkty MNiSW”. W module redagowania pozycja menu „Dane systemowe” → „Typy KBN” nazywa się „Typy MNiSW” (tak samo nagłówek listy i formularza tego słownika), pola w formularzach publikacji to „Typ MNiSW” i „Punkty MNiSW”, a na liście „Charakter PBN” kolumna „Typy kbn” to teraz „Typy MNiSW”. Nową nazwę mają też pola wyszukiwarki („Punkty MNiSW”, „Typ MNiSW” — zapisane formularze wyszukiwania oraz formularz, który użytkownik miał akurat otwarty w wyszukiwarce, działają dalej — dawne nazwy pól są rozpoznawane; gdyby zapamiętanego formularza mimo to nie dało się odtworzyć, wyszukiwarka czyści go i pokazuje komunikat, zamiast kończyć się błędem), strona pracy, ranking autorów, raporty slotów oraz nagłówki kolumn w plikach pobieranych z wyszukiwarki i ze strony autora. W raportach kolumna „Typ KBN” nosi nagłówek „Typ MNiSW” — na ekranie oraz w plikach MS Word i XLSX. Aktualizacja sama poprawia etykiety kolumn raportów zapisane w bazie („Raporty” → „Tabele” → sekcja „Kolumny”): słowo „KBN” w etykiecie zostaje zastąpione przez „MNiSW”, a frazy „Typ MNiSW/MEiN”, „Punkty MNiSW/MEiN” i „Pkt. MNiSW/MEiN” (także z dopiskiem, np. „Punkty MNiSW/MEiN (suma)”) tracą końcówkę „/MEiN”; pozostałe etykiety zostają bez zmian. Wyjątek: jeżeli po zmianie dwie kolumny tej samej tabeli miałyby identyczną etykietę (np. tabela ma już i „Typ KBN”, i „Typ MNiSW”), dawna etykieta zostaje — trzeba ją wtedy poprawić ręcznie, bo dwie kolumny o tej samej nazwie nie mogą wystąpić w jednej tabeli. W kaflu „najczęściej używane” w panelu administracyjnym dawne „Typy KBN” to teraz „Typy MNiSW”. W pliku CSV pobieranym z wyszukiwarki (wariant z danymi) kolumna ``typ_mnisw_mein`` nazywa się teraz ``typ_mnisw``. Poprawiono też podpowiedź przy polu „Rok” w formularzach publikacji oraz dokumentację. Zmiana dotyczy wyłącznie napisów: dane, zapisane zapytania, adresy stron i nazwy pól w API (``typ_kbn``, ``punkty_kbn``) pozostają takie same. ([#fd527](https://github.com/iplweb/bpp/issues/fd527))
- Instalacje obsługujące kilka uczelni (np. jedna baza BPP dla kilku stron) mogą wysyłać maile każdej uczelni z jej własnego adresu i przez jej własny serwer pocztowy. Wcześniej wszystkie maile — potwierdzenia i powiadomienia o zgłoszeniach publikacji, zwroty zgłoszeń do poprawy, resety haseł — wychodziły z jednego wspólnego adresu, więc np. użytkownik strony jednej uczelni dostawał mail z adresu w domenie innej uczelni albo firmy obsługującej serwer. Administrator serwera ustawia w pliku ``.env`` zmienne ``DEFAULT_FROM_EMAIL_<SKRÓT>``, ``SERVER_EMAIL_<SKRÓT>`` i ``EMAIL_URL_<SKRÓT>``, gdzie ``<SKRÓT>`` to skrót uczelni z formularza uczelni, wielkimi literami (np. ``DEFAULT_FROM_EMAIL_ABC``). Uczelnia bez tych zmiennych nadal korzysta z ustawień ogólnych (``DEFAULT_FROM_EMAIL``, ``SERVER_EMAIL``, ``EMAIL_URL``), więc instalacje z jedną uczelnią nie wymagają żadnych zmian. Mail testowy w imieniu wybranej uczelni wysyła polecenie ``sendtesttemplatedemail --uczelnia <SKRÓT>``. ([#fd672](https://github.com/iplweb/bpp/issues/fd672))
- Zestawienie metryk jednostek (podgląd na stronie i PDF, także metryki wydziałów) pokazuje przy nazwisku osoby jej funkcję, np. „Rektor-Komendant” albo „Prorektor”. Wcześniej przy osobie było tylko imię i nazwisko, więc nie było widać, że w metrykach instytutu liczy się np. rektor. Funkcja jest w kartach osób, w liście efektywności i w tabeli „Gdzie leży potencjał” (pod nazwiskiem), a w zaleceniach — w nawiasie po nazwisku. Tę samą funkcję widać też pod nazwiskiem w tabeli metryk ewaluacyjnych autorów. Funkcja pochodzi z podstawowego miejsca pracy autora i pojawia się tylko wtedy, gdy w słowniku „Funkcje w jednostce” (menu „Dane systemowe”) ma zaznaczone „Pokazuj za nazwiskiem” — tak samo jak na stronie autora. Zmiana nie wpływa na to, w której jednostce osoba jest liczona, ani na eksport tabeli metryk do Excela. ([#fd699](https://github.com/iplweb/bpp/issues/fd699))
- Aktualizacja sentry-sdk do 3.x (zgłaszanie błędów do GlitchTipa). Czyszczenie haseł, tokenów i ciasteczek po nazwie pola przeniesione z usuniętego w SDK ``EventScrubber`` do własnej warstwy w ``before_send`` (obejmuje też treść żądań POST); kanał „Sentry Logs” wyłączony, bo omija czyszczenie danych osobowych.
  Nowe polecenie ``manage.py test_sentry`` wysyła do GlitchTipa testowe zgłoszenie z fałszywymi danymi osobowymi (PESEL, e-mail, hasło, IBAN, karta, IP, tokeny), żeby sprawdzić, że dochodzą zamazane. ([#sentry-sdk-3](https://github.com/iplweb/bpp/issues/sentry-sdk-3))

### Usunięto

- Z generatora danych demonstracyjnych usunięto motywy oparte na chronionych
  światach i markach (Stanisław Lem, Wiedźmin, Harry Potter, Disney). Dane demo
  utworzone wcześniej pozostają w bazie bez zmian. ([#motywy-demo-domena-publiczna](https://github.com/iplweb/bpp/issues/motywy-demo-domena-publiczna))


## bpp 202611.1410 (2026-11-29)

### Naprawione

- Na stronie logowania do modułu redagowania kursor znów sam ustawia się w polu nazwy użytkownika, a wejście na tę stronę nie powoduje już błędu JavaScriptu. ([#admin-login-fokus](https://github.com/iplweb/bpp/issues/admin-login-fokus))
- Bezpieczeństwo: lista podpowiedzi przy wpisywaniu zapytania DjangoQL (pole
  wyszukiwania na listach w module redagowania oraz strona „Szukaj zapytaniem”)
  pokazuje teraz podpowiadane nazwy — np. charakteru formalnego, źródła czy
  jednostki — zawsze jako zwykły tekst. Wcześniej nazwa zawierająca znaczniki
  HTML była w tej liście interpretowana przez przeglądarkę jako HTML. ([#djangoql-podpowiedzi-html](https://github.com/iplweb/bpp/issues/djangoql-podpowiedzi-html))
- Import danych z POL-on i import absencji: wgranie pliku Excel zabezpieczonego hasłem kończy się teraz zrozumiałym komunikatem „Plik jest zabezpieczony hasłem. Wpisz hasło w polu „Hasło do pliku” albo otwórz plik w Excelu, usuń hasło (…) i wgraj go ponownie.” zamiast niezrozumiałego „Błąd podczas odczytu nagłówków: Can't find workbook in OLE2 compound document”, a taki przypadek nie jest już zgłaszany jako błąd aplikacji. Pozostałe importy z plików Excel (m.in. import pracowników, import dyscyplin, import punktacji źródeł, list ministerialnych) również rozpoznają plik z hasłem i pokazują komunikat z instrukcją, jak zdjąć hasło w Excelu — import pracowników nie próbuje już czytać takiego pliku jako CSV. ([#import-plik-z-haslem](https://github.com/iplweb/bpp/issues/import-plik-z-haslem))
- Import danych z POL-on i import absencji: usunięcie importu (także automatyczne — lista przechowuje 10 ostatnich importów, starsze kasuje) usuwa teraz z serwera również wgrany plik. Wcześniej pliki starych importów zostawały na dysku na zawsze. ([#import-polon-pliki-usuwane](https://github.com/iplweb/bpp/issues/import-polon-pliki-usuwane))
- Kreator pierwszego uruchomienia: krok „Integracja z PBN” można pominąć. Przyciski „Pomiń i zakończ konfigurację” (po odpowiedzi „Jeszcze nie, uzupełnię to później”) oraz „Rozumiem, pomiń na razie” (po „Nie wiem, o co chodzi”) wracały do tego samego pytania — nawet przez godzinę — i kreator dało się skończyć tylko przez wpisanie w formularzu jakichkolwiek danych PBN. Teraz pominięcie od razu kończy kreator i niczego nie zapisuje w danych PBN. ([#kreator-pbn-pomin](https://github.com/iplweb/bpp/issues/kreator-pbn-pomin))
- Formularz raportu (np. „Raport autorów”) otwarty z nieprawidłowym parametrem ``?obiekt=`` w adresie (litery, znaki typu „²”, cyfry spoza alfabetu łacińskiego, bardzo długa liczba) nie kończy się już błędem serwera (500) — wyświetla się zwykły formularz bez wstępnie wybranego obiektu. Podobnie adres generowania raportu z takim identyfikatorem obiektu albo rokiem zwraca teraz „Nie znaleziono” (404) zamiast błędu serwera. ([#raport-obiekt-nienumeryczny](https://github.com/iplweb/bpp/issues/raport-obiekt-nienumeryczny))
- Ostrzeżenie o niemożności odszyfrowania sekretu integracji (np. gdy baza została skopiowana z innej instancji, która miała inny klucz ``DJANGO_BPP_FIELD_ENCRYPTION_KEY``) nie zalewa już logów: dla danej wartości jest zapisywane raz na proces, a powtórki trafiają na poziom DEBUG. Wcześniej ten sam komunikat pojawiał się przy każdym odczycie rekordu — w workerach nawet dziesiątki tysięcy razy na godzinę. ([#szyfrowanie-log-spam](https://github.com/iplweb/bpp/issues/szyfrowanie-log-spam))
- Zadania w tle odroczone na dłużej niż godzinę nie są już wykonywane w kilku kopiach. Limit czasu, po którym kolejka zadań uznaje pobrane zadanie za zgubione i wystawia je ponownie, był w konfiguracji ustawiony na 6 godzin, ale pod nazwą, której system kolejkowy nie odczytywał — faktycznie obowiązywała 1 godzina. Zadanie czekające dłużej (np. ponowienie wysyłki albo wycofania pracy z PBN, odraczane o 3–6 godzin podczas prac serwisowych PBN, albo zadanie stojące w kolejce za długim przeliczeniem) mogło przez to uruchomić się 2–3 razy, co skutkowało m.in. nadmiarowymi żądaniami do PBN i zawyżonym licznikiem prób w kolejce eksportu. Limit faktycznie obowiązuje teraz i wynosi 8 godzin. Zadań, które już się wykonują, to nie dotyczy — te nigdy nie były uruchamiane ponownie, niezależnie od czasu trwania. ([#visibility-timeout-brokera](https://github.com/iplweb/bpp/issues/visibility-timeout-brokera))
- Raporty: zmiana etykiety kolumny w module redagowania („Raporty” → „Tabele” → sekcja „Kolumny”, pole „Etykieta”) jest widoczna w raporcie od razu. Wcześniej, np. po zmianie etykiety z „Typ KBN” na „Typ MNiSW”, raport dalej pokazywał stary nagłówek — zarówno na ekranie, jak i w plikach pobieranych przyciskami „pobierz jako MS Word” i „pobierz jako XLSX” — aż do restartu serwera; podobnie nie znikała z raportu usunięta kolumna. Poprawka pochodzi z biblioteki raportów (django-flexible-reports 0.4.0 i nowsze, w BPP od wersji 202608.1399); teraz to zachowanie jest dodatkowo sprawdzane testami BPP dla ekranu, Worda i Excela oraz opisane w dokumentacji redaktora. Zmiana etykiety nie rusza danych w kolumnie ani domyślnego sortowania tabeli, a kolumna z zaznaczonym „Wyłączaj z eksportu” nadal nie trafia do plików. Uwaga: jedna tabela bywa użyta w wielu raportach — nowa etykieta pojawi się we wszystkich. ([#fd446](https://github.com/iplweb/bpp/issues/fd446))
- Wysyłka do PBN: praca nie trafia już do PBN bez oświadczenia autora, który
  nie ma ani odpowiednika w PBN, ani ORCID. Wcześniej, gdy autor miał w pracy
  przypiętą dyscyplinę i afiliował, ale w jego formularzu puste były zarówno
  pole „Odpowiednik w PBN”, jak i „Identyfikator ORCID”, praca była wysyłana,
  a oświadczenie tej osoby po cichu znikało; jedynym śladem było żółte
  ostrzeżenie „… nie zostanie oświadczona w PBN, gdyż autor nie posiada
  odpowiednika w PBN”, łatwe do przeoczenia (a w wysyłce w tle widoczne tylko
  w szczegółach wpisu zakończonego sukcesem). Gdy dotyczyło to wszystkich
  autorów, a uczelnia miała włączone „Wysyłaj prace bez oświadczeń”, praca
  szła do PBN zupełnie bez oświadczeń.

  Teraz wysyłka takiej pracy jest zatrzymywana i nic nie trafia do PBN. Nad
  formularzem pojawia się czerwony komunikat „Rekord … NIE został wysłany do
  PBN” z listą autorów (każdy z odnośnikiem do swojego formularza). W kolejce
  eksportu do PBN wpis kończy się błędem merytorycznym, a na stronie wpisu
  jest ta sama lista autorów. Dotyczy to wszystkich dróg wysyłki: przycisków
  „Zapisz i wyślij do PBN” i „Zapisz i wyślij do PBN w tle”, akcji „Wyślij do
  PBN” na liście prac, wysyłki samych oświadczeń oraz wysyłek uruchamianych
  przez administratora.

  Co zrobić: ustaw autorowi „Odpowiednik w PBN” albo wpisz „Identyfikator
  ORCID” i wyślij pracę ponownie. Jeżeli ta osoba nie powinna być oświadczana
  w tej pracy, odepnij jej dyscyplinę albo popraw afiliację w pracy.

  Czego zmiana nie rusza: autor, który ma ORCID, a nie ma odpowiednika w PBN,
  jest oświadczany jak dotąd (z ORCID-em) — zamiast mylącego ostrzeżenia
  pojawia się tylko niebieska informacja. Prace, w których nikt nie ma
  przypiętej dyscypliny, są wysyłane jak dotąd (zgodnie z ustawieniem
  „Wysyłaj prace bez oświadczeń”). Lista autorów pracy w PBN się nie zmienia.
  Prace wysłane wcześniej nie są ruszane, ale przy następnej wysyłce również
  zostaną zatrzymane, dopóki autor nie zostanie uzupełniony. Skalę (liczbę
  prac i autorów) administrator sprawdzi poleceniem
  ``pbn_oswiadczenia_bez_identyfikatora`` (opcje ``--rok-od``, ``--rok-do``,
  ``--szczegoly``), które niczego nie zmienia.

  Dla uczelni, które mimo to chcą wysyłać takie prace, w ustawieniach uczelni
  (sekcja PBN) jest nowe pole „Wysyłaj prace, gdy autor nie ma identyfikatora
  w PBN” — domyślnie wyłączone. Po jego zaznaczeniu praca jest wysyłana bez
  oświadczeń autorów bez odpowiednika w PBN i bez ORCID, ale już nie po cichu:
  obok komunikatu o sukcesie pojawia się żółte ostrzeżenie „UWAGA:
  oświadczenia rekordu … w PBN są NIEPEŁNE” z liczbami (np. „Z 10 autorów
  z przypiętą dyscypliną do PBN trafiło 5 oświadczeń, pominięto 5”) i listą
  pominiętych autorów z odnośnikami do ich formularzy. To samo ostrzeżenie
  widać na stronie wpisu w kolejce eksportu do PBN oraz w logu wysyłki samych
  oświadczeń.

  Dodatkowo po każdej udanej wysyłce pracy BPP porównuje listę autorów, którą
  wysłał, z tą, którą PBN faktycznie zapisał (BPP zawsze wysyła wszystkich
  autorów pracy, także tych bez odpowiednika w PBN). Jeżeli PBN zapisał ich
  mniej, obok komunikatu o sukcesie pojawia się żółte ostrzeżenie, np. „UWAGA:
  PBN zapisał 4 z 6 wysłanych autorów — w PBN brakuje 2. Prawdopodobnie
  brakuje: …”. Ostrzeżenie widać nad formularzem rekordu, po akcji „Wyślij do
  PBN” na liście prac oraz w komunikacie wpisu w kolejce eksportu do PBN. ([#fd509](https://github.com/iplweb/bpp/issues/fd509))
- Importer publikacji: nowo tworzony autor dostaje odpowiednik w PBN. Wcześniej każdy autor utworzony w kroku „Autorzy” („Utwórz nowego autora”, „Utwórz N niedopasowanych autorów”) powstawał bez odpowiednika w PBN (puste pole „PBN UID”), nawet gdy był pracownikiem uczelni obecnym w danych pobranych z PBN i nawet przy imporcie z PBN, który podaje identyfikator osoby — a oświadczenia autora bez odpowiednika i bez ORCID nie trafiają do PBN. Teraz importer przed utworzeniem autora szuka tej osoby w danych pobranych z PBN: po identyfikatorze osoby (import z PBN), po numerze ORCID, a na końcu po imieniu i nazwisku wśród osób zatrudnionych w uczelni; jednoznaczne wskazanie ustawia odpowiednik i zostawia wpis w historii autora. Jeśli wskazana identyfikatorem lub ORCID osoba ma już autora w BPP, wiersz jest przypisywany do niego zamiast tworzenia duplikatu, a przy imporcie z PBN identyfikator osoby jest też najmocniejszym kluczem dopasowania do autorów BPP (przed ORCID i nazwiskiem). Gdy pasującej osoby nie ma albo pasuje ich kilka, importer nie zgaduje: autor powstaje bez odpowiednika, a w kolumnie „Autor w BPP” widać etykietę „bez odpowiednika w PBN” z powodem. Żółta ramka nad tabelą i okno potwierdzenia mówią przed utworzeniem, ilu autorów nie będzie miało odpowiednika (np. „Bez odpowiednika w PBN: 2 z 5”). Dla autorów, którzy już są w bazie bez odpowiednika, doszła komenda ``dopasuj_autorow_do_pbn``: domyślnie działa w trybie podglądu i zapisuje tylko raport (``--raport plik.xlsx`` albo ``.csv``), a zmiany wprowadza dopiero z opcją ``--zapisz``. Szuka osoby dwiema drogami — po autorze (ORCID, imię i nazwisko z poprzednimi nazwiskami wśród osób z uczelni) i po publikacjach (lista autorów z kopii publikacji PBN dla prac, które mają odpowiednik w PBN) — i ocenia każde wskazanie: „pewne” (ORCID albo zgodność obu dróg), „prawdopodobne” (jedna droga), „sprzeczne” (drogi wskazują różne osoby), „możliwy duplikat autora” (osoba jest już przypisana do innego autora) albo „brak”. Zapisywane są wyłącznie wskazania „pewne”, każde z wpisem w historii autora; istniejący odpowiednik nigdy nie jest nadpisywany, a resztę raportu rozstrzyga się ręcznie. Opcje ``--uczelnia``, ``--rok-od``, ``--rok-do`` i ``--limit`` zawężają listę badanych autorów. Opis: dokumentacja administratora, „Integracja z PBN” → „Dopasowanie autorów do osób z PBN”. ([#fd510](https://github.com/iplweb/bpp/issues/fd510))
- Importer publikacji: książka nie jest już domyślnie traktowana jak artykuł,
  gdy jej typ nie ma przypisanego charakteru formalnego. Wcześniej import
  książki — np. wpisu BibTeX ``@book`` — na instalacji, w której w mapowaniu
  typów CrossRef na BPP typ ``book`` nie miał wybranego charakteru formalnego,
  zaznaczał w kroku „Weryfikacja danych publikacji” rodzaj rekordu
  „Wydawnictwo ciągłe (artykuł)”. Jeśli redaktor tego nie przełączył, „Krok 3:
  Dopasowanie źródła” żądał pola „Źródło (czasopismo)” zamiast wydawcy. Teraz
  pole „Rodzaj rekordu” jest podpowiadane z samego typu publikacji (dla książki,
  rozdziału, monografii, rozprawy: „Wydawnictwo zwarte (książka/rozdział)”),
  a krok „Dopasowanie źródła” od razu pyta o wydawcę; szary komunikat w kroku
  weryfikacji informuje, że rodzaj rekordu zaznaczono automatycznie, a charakter
  formalny trzeba wybrać ręcznie. Dotyczy wszystkich źródeł danych (BibTeX,
  CrossRef, PBN, DSpace, strony WWW), także importów rozpoczętych przed
  aktualizacją, w których krok weryfikacji nie został jeszcze zatwierdzony.
  Bez zmian: artykuły nadal trafiają na ścieżkę czasopisma; typy z przypisanym
  charakterem formalnym działają jak dotąd; ustawienie „Jest wydawnictwem
  zwartym” w mapowaniu typów ma pierwszeństwo; rodzaj rekordu wybrany przez
  redaktora nie jest nadpisywany; charakter formalny nie jest zgadywany.
  Aby importer wypełniał także charakter formalny, administrator może przypisać
  go typowi ``book`` w mapowaniu typów CrossRef na BPP (FD#624). ([#fd624](https://github.com/iplweb/bpp/issues/fd624))
- Strona publiczna na telefonie i tablecie: menu górne działa na dotyku. Wcześniej rozwijane menu otwierało się wyłącznie po najechaniu kursorem, którego na ekranie dotykowym nie ma — menu wielokolumnowe („ewaluacja”, „PBN”, „operacje”) potrafiło otworzyć się i od razu schować, nie dało się go zamknąć ponownym stuknięciem, a po jego użyciu pozostałe menu („redagowanie”, „konto”) otwierały się puste. Na telefonie menu wielokolumnowe wystawało poza ekran (druga kolumna była ucięta), a dolnych pozycji długiego menu nie dało się dosięgnąć. Teraz stuknięcie pozycji z podmenu otwiera je, stuknięcie pozycji w środku przenosi na wybraną stronę, a stuknięcie obok albo ponownie w tę samą pozycję — zamyka. Na telefonie menu wielokolumnowe zajmuje całą szerokość ekranu (kolumny jedna pod drugą), a długie menu przewija się w środku. Stuknięcie pozycji menu nie przewija już strony na samą górę. To samo dotyczy menu w module redagowania: stuknięcie otwiera i zamyka podmenu, stuknięcie w treść strony je zamyka. Na komputerze menu działa jak dotąd (po najechaniu myszą). Strona publikacji na telefonie ma zbity układ: mniejsze marginesy i odstępy kart, treść na niemal całą szerokość ekranu, streszczenia wyrównane do lewej zamiast wyjustowanych. Na telefonie każde podmenu (nie tylko wielokolumnowe) otwiera się na całą szerokość ekranu, w jednej kolumnie. W telefonie trzymanym poziomo i na tablecie trzymanym pionowo podmenu „ewaluacja” nie jest już ucinane prawą krawędzią ekranu — blok jest przesuwany tak, żeby cały się mieścił. W oknie szybkiego wyszukiwania podpowiedź „Naciśnij / aby szukać” nie jest pokazywana na telefonach (na tabletach zostaje, bo bywają z klawiaturą). ([#fd626](https://github.com/iplweb/bpp/issues/fd626))
- Metryki ewaluacyjne autorów: generowanie, które nigdy się nie rozpoczęło, nie blokuje już strony. Wcześniej po kliknięciu „Uruchom generowanie” ramka statusu mogła bez końca pokazywać „Oczekiwanie na rozpoczęcie przetwarzania...” z paskiem 0%, a przycisk pozostawał zablokowany („Generowanie w trakcie”) — działo się tak, gdy usługa przetwarzania zadań w tle nie działała albo zadanie przepadło, również wtedy, gdy przeliczenie uruchomiła sama strona „Metryki jednostek” lub „Metryki wydziałów” w okresie bez metryk. Teraz, jeśli zadanie nie rozpocznie pracy w ciągu 5 minut od uruchomienia, jest automatycznie anulowane: ramka statusu robi się czerwona („Generowanie metryk zostało anulowane”), a przycisk „Uruchom generowanie” znów działa. Komunikat mówi przy tym wprost, czy usługa przetwarzania zadań w tle w ogóle działa: jeśli nie — że trzeba to zgłosić administratorowi systemu (ponowne klikanie nic nie da), jeśli tak — że wystarczy uruchomić generowanie ponownie. Ten sam komunikat widać na stronach „Metryki jednostek” i „Metryki wydziałów”, które po anulowaniu nie zlecają już przeliczenia same przy każdym wejściu. Przeliczanie, które faktycznie ruszyło, nie jest anulowane, nawet gdy trwa długo — w ramce widać wtedy „Przeliczanie liczby N i przygotowanie danych...” albo licznik przetworzonych autorów. Zadanie, które wystartuje z opóźnieniem już po anulowaniu, kończy się bez żadnych zmian i nie zakłóca ponownie uruchomionego generowania. Administrator może zmienić 5-minutowy limit ustawieniem ``EWALUACJA_METRYKI_LIMIT_STARTU_SEKUNDY``. ([#fd630](https://github.com/iplweb/bpp/issues/fd630))
- Zadania w tle modułów „Metryki ewaluacyjne” i „Optymalizacja ewaluacji”, które zostały przerwane w trakcie pracy, nie blokują już stron. Wcześniej, gdy zadanie przepadło — najczęściej przez restart usługi zadań w tle podczas aktualizacji systemu — strona postępu odświeżała się bez końca (np. „Oczekiwanie na rozpoczęcie przetwarzania...” albo stojący pasek postępu), a próba ponownego uruchomienia przekierowywała z powrotem na tę samą stronę; pomagało dopiero ręczne anulowanie albo interwencja administratora. Teraz BPP sprawdza, czy ktokolwiek jeszcze pracuje nad zadaniem. Jeśli nie, po około dwóch minutach zadanie jest automatycznie anulowane: strona postępu przestaje się odświeżać i pokazuje czerwoną ramkę z komunikatem „… zadanie zostało przerwane przed zakończeniem (np. przez restart usługi przetwarzania zadań w tle podczas aktualizacji systemu) i nie zostanie dokończone. Uruchom je ponownie.”, a przycisk uruchamiający znów działa. Jeśli usługa zadań w tle nie działa w ogóle dłużej niż 5 minut, komunikat mówi o tym wprost i każe zgłosić sprawę administratorowi systemu (ponowne uruchamianie nic wtedy nie da). Dotyczy to: generowania metryk (ramka statusu na stronie „Metryki ewaluacyjne autorów” — dotąd anulowane było tylko generowanie, które w ogóle nie ruszyło), „Policz całą ewaluację”, optymalizacji z odpinaniem, analizy możliwości odpinania, analizy zamiany dyscyplin, przeliczania w przeglądarce ewaluacji oraz odpinania sensownych możliwości. Zadanie, które pracuje — choćby bardzo długo — albo czeka w kolejce za innymi zadaniami, nie jest anulowane. Zadanie anulowane z powodu niedziałającej usługi nie wykona się też później, gdy usługa wróci — w szczególności „Optymalizuj, odpinając sloty” nie odepnie wtedy niczego bez ponownego uruchomienia. Komunikat o przerwaniu widać również na stronie głównej modułu „Optymalizacja ewaluacji”. Administrator może zmienić 5-minutowy limit dla niedziałającej usługi ustawieniem ``PRZEBIEGI_LIMIT_BEZ_WORKERA_SEKUNDY``. „Odepnij wszystkie sensowne” jest teraz chronione także wtedy, gdy zadanie w ogóle nie wystartowało (wcześniej strona postępu mogła wtedy odświeżać się bez końca), a ponowne kliknięcie w trakcie trwającego odpinania przenosi na jego stronę postępu zamiast pokazywać błąd. Po automatycznym anulowaniu zadanie można uruchomić od razu — nie trzeba czekać, aż wygaśnie blokada chroniąca przed podwójnym uruchomieniem. ([#fd633](https://github.com/iplweb/bpp/issues/fd633))
- Formularz zgłaszania publikacji nie zmienia już danych autorów — ani przy wysłaniu zgłoszenia, ani przy jego poprawce po zwrocie. Dotąd w kroku „Autorzy” pole „Dyscyplina naukowa” pokazywało się także przy autorze obcym i podpowiadało mu dyscypliny; wybrana dyscyplina była po wysłaniu zgłoszenia od razu dopisywana autorowi na rok pracy i pojawiała się w jego profilu (np. „Dyscypliny naukowe: weterynaria” u autora z innej instytucji), a wybranie przy takim autorze jednostki uczelni dopisywało go do niej — w profilu pojawiała się ona jako „Aktualna jednostka”. Teraz dyscyplina wybrana w zgłoszeniu jest tylko propozycją dla redakcji: autorowi zostaje przypisana dopiero, gdy redakcja zatwierdzi zgłoszenie w importerze publikacji (przy „Utwórz publikację”). Dyscyplinę i jednostkę uczelni podaje się wyłącznie dla autorów uczelni — osób, które są lub były przypisane do którejś z jednostek uczelni (także doktorantów, studentów, emerytów). Autor spoza uczelni może mieć w zgłoszeniu wyłącznie obcą jednostkę uczelni: po jego wybraniu pole „Dyscyplina naukowa” znika, a jednostka ustawia się na obcą (lista podpowiada tylko ją); zgłoszenie z dyscypliną albo inną jednostką (także z pustym polem „Jednostka”) przy takim autorze nie zostanie przyjęte (komunikat przy polu wyjaśnia, jaką jednostkę wybrać). Zmiana autora w wierszu czyści dyscyplinę poprzedniego autora, jeśli dla nowego nie ma jednej podpowiedzi. Jeśli uczelnia nie ma ustawionej obcej jednostki (Uczelnia → „Obca jednostka”), autora spoza uczelni nie da się zgłosić — lista zgłoszeń w module redagowania pokazuje wtedy ostrzeżenie, a obcą jednostkę trzeba ustawić ręcznie. Przy dopisywaniu pracy ze zgłoszenia (importer, „Dodaj wyd. ciągłe/zwarte”) autor spoza uczelni nie dostaje ze zgłoszenia dyscypliny ani żadnej jednostki poza obcą jednostką uczelni (także jednostki innej uczelni w tej samej bazie), a przy jednostce obcej pole „Afiliuje” jest odznaczone; importer nie zakłada przypisania do dyscypliny ze zgłoszenia autorowi, który w chwili tworzenia pracy nie jest autorem uczelni (komunikat przy „Utwórz publikację”), a autora bez jednostki oznacza w kroku „Autorzy” etykietą „wybierz jednostkę”; w formularzu autora rekordu wybór jednostki obcej sam odznacza „Afiliuje”. Poprawka zwróconego zgłoszenia usuwa teraz wiersz autora oznaczony „Usuń” także wtedy, gdy ten wiersz nie przechodził już walidacji (dotąd zostawał w zgłoszeniu). Zmiana nie usuwa dyscyplin ani jednostek, które dopisały się wcześniej — można je zdjąć w module redagowania, w edycji autora („Powiązania autor-dyscyplina” i „Powiązania autor-jednostka”, pole „Usunąć?”); pomaga w tym raport `manage.py fd640_dyscypliny_obcych_ze_zgloszen` (tylko odczyt). Przy okazji: dodanie w edycji autora nowego okresu pracy w jednostce, w której poprzedni okres nie ma daty zakończenia, kończyło się błędem serwera i nie zapisywało żadnej zmiany (także usunięcia dyscypliny); teraz formularz pokazuje komunikat, że okresy się nakładają, i prosi o uzupełnienie pola „Zakończył pracę” w poprzednim okresie. ([#fd640](https://github.com/iplweb/bpp/issues/fd640))
- Data „ostatnio zmieniony” publikacji nie zmienia się już co noc (FD#651).
  Wcześniej (od wersji 202611.1409) nocne przeliczenie o 22:00 ustawiało bieżącą
  datę wszystkim wydawnictwom ciągłym i zwartym, patentom oraz doktoratom
  i habilitacjom, także takim, których nikt nie edytował. Skutek: filtr
  ``ostatnio_zmieniony_after`` w API (``/api/v1/``) zwracał praktycznie całą bazę,
  więc systemy zewnętrzne nie mogły pobierać samych zmian. Teraz przeliczenie
  techniczne nie rusza tej daty; zmieniają ją edycja i zapis rekordu oraz
  przeniesienie do kosza i przywrócenie. Daty już nadpisane BPP odtwarza sam,
  w tle, po aktualizacji (pomija rekordy zajęte w danej chwili przez redaktora
  i wraca do nich później): bierze ostatni wpis
  z historii zmian rekordu, a gdy historii brak — datę utworzenia. Dotyczy dat z godzin
  22:00–23:59, czyli z czasu nocnego przeliczenia. Rekordy zmienione
  w międzyczasie i rekordy w koszu pozostają bez zmian. Jeżeli rekord zmienił import
  albo skrypt, którego historia zmian nie zapisała, odtworzona data może być
  wcześniejsza od rzeczywistej. ([#fd651](https://github.com/iplweb/bpp/issues/fd651))
- Na stronach autorów, jednostek i wydziałów przycisk wyświetlania wszystkich
  prac i jego menu nie zasłaniają paska okruszków podczas przewijania. ([#fd661](https://github.com/iplweb/bpp/issues/fd661))
- Przywracanie wcześniejszej wersji rekordu (Historia → wersja → „♻️ Przywróć tę wersję”) nie wyjmuje już po cichu z kosza plików repozytorium usuniętych po tej wersji — podgląd wersji i komunikat po przywróceniu wymieniają je jako pozycje w koszu, które przywraca się w formularzu rekordu. Wersję publikacji, z której usunięto autora i dodano go ponownie, da się teraz przywrócić (wcześniej kończyło się to błędem serwera). Błąd przy przeliczaniu punktacji cofa całe przywrócenie, zamiast zostawiać rekord z niepełną punktacją. Nie da się też przywrócić wersji jednostki, której dawna jednostka nadrzędna jest dziś jej podjednostką — podgląd wyjaśnia, co najpierw przenieść. ([#fd587-przywracanie-wersji](https://github.com/iplweb/bpp/issues/fd587-przywracanie-wersji))
- Wyszukiwanie globalne („Wpisz, aby wyszukać”) nie pokazuje już przy nazwisku autora funkcji, która w słowniku funkcji ma odznaczone „Pokazuj za nazwiskiem” — tak jak strona autora i strona jednostki. ([#mantis1311](https://github.com/iplweb/bpp/issues/mantis1311))

### Usprawnienie

- Formularze importu danych z POL-on i importu absencji mają nowe, opcjonalne pole „Hasło do pliku”. Jeśli plik Excel jest zabezpieczony hasłem, wystarczy je tu wpisać — BPP odszyfruje plik przy wgrywaniu i przeprowadzi import jak zwykle. Ze względów bezpieczeństwa danych hasło nie jest nigdzie zapisywane (ani w bazie, ani w logach), a plik zabezpieczony hasłem jest usuwany z serwera zaraz po przetworzeniu importu — także po podglądzie i po błędzie. Dlatego przy pliku z hasłem podgląd i zapis do bazy to dwa osobne importy: przy podglądzie zamiast przycisku „Zapisz ten import do bazy danych” pojawia się wyjaśnienie, że ze względów bezpieczeństwa plik usunięto, a hasła nie zapisano, więc aby zapisać zmiany, trzeba utworzyć nowy import z zaznaczonym „Zapisz zmiany do bazy” i ponownie wpisać hasło; takiego importu nie da się też uruchomić ponownie, a na liście importów zamiast nazwy pliku widać „(plik zabezpieczony hasłem — usunięty po przetworzeniu)”. Jeśli import z takim plikiem nie wystartuje (np. zostanie anulowany przed rozpoczęciem), plik usuwa zadanie porządkowe uruchamiane co 15 minut. Plik niezakończonego importu usuwa, gdy od utworzenia importu minęła ponad doba oraz import jeszcze się nie rozpoczął lub od jego rozpoczęcia również minęła ponad doba. Plik zabezpieczony hasłem może mieć najwyżej 10 MB (odszyfrowanie odbywa się w pamięci serwera); uszkodzony plik z hasłem kończy się komunikatem, że nie udało się go odszyfrować. Przy złym haśle formularz pokazuje „Nieprawidłowe hasło do pliku.”, a hasło wpisane do pliku bez zabezpieczenia jest po prostu pomijane. ([#import-plik-z-haslem](https://github.com/iplweb/bpp/issues/import-plik-z-haslem))
- Kreator pierwszego uruchomienia pyta po utworzeniu konta administratora, czy utworzyć dane demonstracyjne. Po wybraniu „Tak” i motywu (realistyczny, Lem, Wiedźmin, Harry Potter, Disney, mitologia, Trylogia albo miks) BPP generuje w tle przykładową uczelnię z autorami i publikacjami, a kreator pokazuje postęp na żywo i po zakończeniu przechodzi do BPP — bez kroków „Dane uczelni” i „Integracja z PBN”. Odpowiedź „Nie” prowadzi do dotychczasowych kroków. Dane demo są fikcyjne i przeznaczone wyłącznie do testów i pokazów; kreator generuje je tylko na pustej bazie i nie proponuje ich, gdy dane demo utworzono wcześniej z konsoli. ([#kreator-dane-demo](https://github.com/iplweb/bpp/issues/kreator-dane-demo))
- Obrazy Dockera BPP zawierają licencję BPP (``/app/LICENSE``) oraz plik ``/app/THIRD_PARTY_LICENSES.txt`` z notami o prawach autorskich i pełnymi tekstami licencji wszystkich dołączonych składników zewnętrznych (pakiety Pythona i npm, fonty, ikony, pandoc). Plik generuje ``bin/third-party-licenses.py`` przy budowaniu obrazu, a w dokumentacji pojawiła się strona „Licencje oprogramowania zewnętrznego”. Obrazy zachowują też pliki ``/usr/share/doc/*/copyright`` pakietów Debiana. Wygląd i działanie BPP się nie zmieniają. ([#licencje-zewnetrzne](https://github.com/iplweb/bpp/issues/licencje-zewnetrzne))
- Zgłoszenia błędów wysyłane do GlitchTipa nie zawierają już danych osobowych: adresy e-mail, adresy IP, numery PESEL, numery kont bankowych i kart oraz tokeny są zamazywane także w treści komunikatów i w zmiennych lokalnych tracebacku, które dalej trafiają do zgłoszenia i ułatwiają diagnozę. ([#sentry-dane-osobowe](https://github.com/iplweb/bpp/issues/sentry-dane-osobowe))
- Wydruk wyników wyszukiwania: nowe ustawienia w danych uczelni (Redagowanie ➡ Struktura ➡ Uczelnia, sekcja „Wydruki”). Po przebudowie stylów wydruku we wrześniu 2026 raport z wyszukiwania drukował się (także do PDF przez „Zapisz jako PDF”) czcionką 10,5 pt zamiast dawnych 9 pt i z marginesami 2 cm zamiast dawnych 0,5 cm, przez co w tabeli mieściło się wyraźnie mniej tekstu w wierszu, a opis pracy łamał się w wiele krótkich linii. Teraz: pole „Wielkość czcionki wydruku wyników wyszukiwania (pt)” (domyślnie 9 — jak przed zmianą) oraz „Orientacja kartki wydruku wyników wyszukiwania” (wybór w oknie drukowania — domyślnie, jak dotąd; pionowa; pozioma). Marginesy kartki ustawia się w istniejących polach „Margines … wydruku” — mają teraz podpowiedź, np. ``0.5cm`` przywraca dawny wygląd. W tabeli wydruku kolumny „Charakter” i „Typ MNiSW/MEiN” nie łamią już słów w środku (wcześniej np. „czasopi-śmie”). W menu „Eksport” zamiast jednej pozycji „DOCX (Word)” są dwie: „MS Word (portret)” i „MS Word (pejzaż)” — plik Word na kartce A4 pionowej albo poziomej, z marginesami z ustawień uczelni; ta sama orientacja (z ustawienia uczelni) obowiązuje w eksporcie do Worda na stronie „Wyszukiwanie zapytaniem”. Ustawienie czcionki nie zmienia wyglądu wyników na ekranie ani innych wydruków. ([#fd444](https://github.com/iplweb/bpp/issues/fd444))
- Raporty: tabelę raportu można sklonować zamiast przepisywać jej kolumny od zera. W module redagowania („Raporty” → „Tabele”) formularz tabeli ma u góry przycisk „Klonuj”: tworzy on kopię o nazwie z dopiskiem „(kopia)” (kolejne: „(kopia 2)”, „(kopia 3)”…) i od razu otwiera jej formularz. Kopia ma te same kolumny w tej samej kolejności, z tymi samymi ustawieniami, oraz to samo domyślne sortowanie — wystarczy zmienić różnice. Oryginalna tabela i korzystające z niej raporty zostają bez zmian; kopia nie jest podpięta do żadnego raportu, dopóki nie wybierze się jej w polu „Tabela” sekcji raportu. Klonować może osoba z prawem dodawania tabel. Przycisk jest dostępny od wersji 202608.1399 (pochodzi z biblioteki django-flexible-reports); teraz doszły testy po stronie BPP i opis w dokumentacji redaktora („Raporty: tabele, kolumny i źródła danych”). ([#fd447](https://github.com/iplweb/bpp/issues/fd447))
- Raporty: źródło danych można poprawić wprost z otwartego raportu. Raport wyświetlony w przeglądarce ma pod przyciskami pobierania rozwijaną listę „Źródła danych tego raportu” — sekcje raportu w kolejności, a przy każdej odnośnik „edytuj źródło danych” z nazwą źródła. Odnośnik otwiera formularz źródła danych w module redagowania, a po kliknięciu „Zapisz” system wraca do tego samego raportu (ten sam autor, jednostka lub wydział, te same lata i opcje) i generuje go ponownie, więc efekt zmiany zapytania widać od razu; w formularzu jest też odnośnik „Wróć do raportu”. Wcześniej trzeba było przejść do „Raporty” → „Źródła danych”, odszukać właściwe źródło na liście, a po zapisaniu wygenerować raport od nowa. Ta sama lista, od razu rozwinięta, jest na stronie „Nie udało się wygenerować raportu” (niepoprawne zapytanie w źródle danych). Listę widzą tylko osoby, które mogą zmieniać źródła danych (superużytkownik, grupa „raporty”); pozostali użytkownicy raportu jej nie widzą, nie ma jej też na wydruku ani w plikach Word i Excel. „Zapisz i kontynuuj edycję” oraz błąd w zapytaniu zostawiają w formularzu. Formularz „Źródła danych” otwarty z menu działa jak dotąd, a przycisk „otwórz do edycji” nad raportem nadal otwiera definicję raportu. Sekcje bez własnego źródła danych (w domyślnych raportach „4.3. Inne”) nie mają odnośnika. ([#fd448](https://github.com/iplweb/bpp/issues/fd448))
- Patenty: nowe pola i pełniejszy opis bibliograficzny (FD#449). W formularzu
  patentu (Redagowanie → Patenty) doszły pola: „Uprawnieni” (podmioty uprawnione
  z patentu, także spoza uczelni — tekst wpisany tak, jak ma się pojawić
  w opisie), „Typ patentu” (``polski`` / ``zagraniczny``), „Kraj” (pokazuje się
  po wybraniu typu ``zagraniczny``; wpisanie kraju przy innym typie formularz
  odrzuca) oraz „Data opublikowania” — osobna, obok dotychczasowej daty decyzji,
  która dostała etykietę „Data decyzji”. Opis bibliograficzny patentu zawiera
  teraz, oprócz tytułu, twórców, „Informacji”, „Szczegółów” i „Uwag”, także:
  numer prawa wyłącznego (na początku opisu), uprawnionych (po tytule), strony,
  numer zgłoszenia, datę zgłoszenia, datę decyzji, datę opublikowania oraz adres
  WWW poprzedzony słowami ``Opublikowano w:``, np. ``PL123456. Tytuł.
  Uniwersytet X. [AUT.] JAN KOWALSKI. W: WUP 06/25. Nr zgłoszenia: P.654321,
  Data zgłoszenia: 14.06.2022, Data decyzji: 13.11.2024, Data opublikowania:
  10.02.2025. Opublikowano w: https://…``. Pole puste nie zostawia w opisie
  ani etykiety, ani przecinka; jeśli strony są już wpisane w „Szczegółach”, nie
  są powtarzane. Nowe pola widać też na stronie rekordu (ramka „Patent” w karcie
  „Informacje dodatkowe” — tylko gdy są wypełnione), w API (``/api/v1/patent/``)
  i w wyszukiwaniu po numerze zgłoszenia, numerze prawa i uprawnionych na liście
  patentów w module redagowania. Czego zmiana nie rusza: patent bez wypełnionych
  pól patentowych i bez adresu WWW ma opis identyczny jak dotąd; słownik „Rodzaj
  prawa patentowego” i pole „Wydzial” zostają bez zmian; typ patentu, kraj
  i rodzaj prawa nie wchodzą do opisu bibliograficznego; uczelnie z własnym
  szablonem opisu przypisanym do patentów zachowują swój szablon. Po aktualizacji
  opisy istniejących patentów przeliczają się same (w tle). ([#fd449](https://github.com/iplweb/bpp/issues/fd449))
- Pełna strona autora w publicznej części serwisu (podsumowanie dorobku, biogram, statystyki, wykresy, metryki) jest teraz dostępna wyłącznie dla autorów uczelni — obecnych i byłych, czyli osób, które mają lub miały przypisanie do jakiejkolwiek jednostki uczelni innej niż jednostka wskazana w polu „Obca jednostka” w ustawieniach uczelni (liczą się też jednostki typu „Doktoranci” czy „Pracownicy emerytowani” oraz zakończone zatrudnienia). Wcześniej współautor spoza uczelni, przypisany wyłącznie do jednostki obcej, miał taki sam profil jak pracownik, co sugerowało, że jest autorem uczelni. Teraz pod tym samym adresem widać prostą stronę z imieniem i nazwiskiem, komunikatem „Autor spoza uczelni” oraz przyciskiem „Pokaż prace współautorskie” (bez liczby prac); dotychczasowe linki do takiego autora nadal działają. Strona ta nie trafia do mapy strony (sitemap) i nie jest indeksowana przez wyszukiwarki, a w API ostatnich publikacji autora pole ``profil_url`` dla takiego autora jest puste. Autor bez żadnego przypisania do jednostki zachowuje pełną stronę jak dotąd; jeśli w ustawieniach uczelni nie wskazano „Obcej jednostki”, nic się nie zmienia. W instalacjach obsługujących kilka uczelni przynależność liczona jest względem uczelni, której stronę się ogląda. Panel redagowania nie zmienia się; redaktor widzi na prostej stronie przycisk „Otwórz do edycji”, a pełny profil wraca po dodaniu autorowi przypisania do jednostki uczelni. Autorowi spoza uczelni nie liczymy też w publicznej części serwisu podsumowań dorobku: raport slotów autora i raporty autora nie przyjmują go (formularz pokazuje komunikat), ranking autorów go pomija (także w eksporcie), w sieci powiązań pozostaje węzłem grafu (z liczbą wspólnych prac na powiązaniach), ale bez liczby wszystkich prac, sum IF i punktów — jego kółko ma stały, neutralny rozmiar, a eksport XLSX jego prac zawiera tylko arkusz z listą prac — bez arkusza „Podsumowanie” z liczbą prac i sumami w latach. Autor ten pozostaje wyszukiwalny, a jego prace dostępne. ([#fd640](https://github.com/iplweb/bpp/issues/fd640))
- Wysyłka do PBN: BPP sprawdza teraz listę autorów także w profilu instytucji
  w PBN, a nie tylko w rekordzie publikacji. Zdarza się, że rekord publikacji
  w PBN ma komplet autorów (tylu, ilu jest w BPP), a w profilu instytucji —
  czyli tam, gdzie uczelnia składa oświadczenia — widać ich mniej, np.
  3 autorów w BPP i w rekordzie publikacji, a 1 w profilu instytucji.
  Dotychczas BPP tego nie zauważał: wysyłka kończyła się samym komunikatem
  o sukcesie.

  Po udanej wysyłce pracy z formularza rekordu, akcją „Wyślij do PBN” albo
  z kolejki eksportu BPP pobiera jej wpis z profilu instytucji (robił to już
  wcześniej) i porównuje z tym, co wysłał. Gdy profil instytucji
  pokazuje mniej autorów, obok komunikatu o sukcesie pojawia się żółte
  ostrzeżenie, np. „UWAGA: w profilu instytucji w PBN jest 1 z 3 wysłanych
  autorów — brakuje 2. Prawdopodobnie brakuje: …”. Widać je nad formularzem
  rekordu, po akcji „Wyślij do PBN” na liście prac i w komunikacie wpisu
  w kolejce eksportu do PBN. Liczby są pewne; nazwiska to wskazówka
  (dopasowanie po imieniu i nazwisku).

  Czego zmiana nie robi: niczego dodatkowo nie wysyła do PBN i niczego w PBN
  nie poprawia — tylko pokazuje różnicę. Autorzy, redaktorzy i tłumacze
  liczeni są razem. Gdy PBN nie zwróci wpisu pracy z profilu instytucji,
  porównania nie ma — BPP nie sięga wtedy po dane pobrane wcześniej. Masowa
  synchronizacja uruchamiana przez administratora z wiersza poleceń tego
  sprawdzenia nie wykonuje. Tuż po pierwszej wysyłce nowej pracy profil instytucji bywa
  aktualizowany przez PBN z opóźnieniem, więc ostrzeżenie może być
  przejściowe. ([#fd641](https://github.com/iplweb/bpp/issues/fd641))
- Pliki rekordów nigdy nie giną z systemu. Plik repozytorium usunięty w formularzu publikacji trafia do kosza, widocznego w tym samym formularzu w sekcji „pliki repozytorium w koszu” — zaznaczenie „♻️ Przywróć z kosza” i zapis rekordu przywraca plik. Nowe „Archiwum plików” (Historia zmian → Archiwum plików) zbiera pliki, które straciły powiązanie z rekordem — rekord usunięty trwale z kosza, usunięty załącznik zgłoszenia, plik podmieniony na inny albo usunięty z pola — z informacją, do czego należały, kto i kiedy je odpiął, oraz z możliwością pobrania. ([#fd587-wieczne-pliki](https://github.com/iplweb/bpp/issues/fd587-wieczne-pliki))
- Zgłaszanie publikacji: zgłaszający dostaje teraz e-mail z potwierdzeniem otrzymania zgłoszenia (także po naniesieniu poprawek), a po dodaniu publikacji do bazy — e-mail z linkiem do wpisu. Rekord dodany w redagowaniu ze zgłoszenia (przycisk dodania rekordu na podstawie zgłoszenia) automatycznie oznacza zgłoszenie jako „zaakceptowane – dodane do bazy BPP” i wiąże je z rekordem; tak samo działa już import zgłoszenia importerem prac. Wcześniej strona po wysłaniu zgłoszenia zapowiadała taki e-mail, ale nie był wysyłany. ([#mantis1288](https://github.com/iplweb/bpp/issues/mantis1288))
- Nowa publiczna strona „Licencje” (``/licencje/``, link w stopce każdej strony, dostępna bez logowania): pokazuje licencję BPP (MIT) oraz spis oprogramowania zewnętrznego dołączonego do BPP — biblioteki Pythona i JavaScript/CSS, fonty i ikony — z wersjami, licencjami i pełnymi tekstami licencji. Cały spis można pobrać jako plik tekstowy ``THIRD_PARTY_LICENSES.txt`` (#1196). ([#1196](https://github.com/iplweb/bpp/issues/1196))
- Błędy JavaScriptu z przeglądarki (na stronach serwisu i w panelu administracyjnym) mogą trafiać do GlitchTipa (Sentry), tak jak błędy serwera: wystarczy ustawić ``SENTRY_CLIENT_DSN``. Skrypt jest serwowany lokalnie, a przed wysłaniem z przeglądarki usuwane są dane osobowe (parametry adresów URL, ciasteczka, e-maile, numery PESEL, tokeny). Bez tej zmiennej nic się nie ładuje; Rollbar działa jak dotąd, dopóki ma ustawiony token (#1200). ([#1200](https://github.com/iplweb/bpp/issues/1200))

### Usunięto

- Usunięto z repozytorium pliki, których licencja nie pozwalała dystrybuować ich razem z BPP albo które nie były już używane: obrazek tła serwera testowego (Freepik — licencja wymagała przypisania autorstwa i zabraniała sublicencjonowania), ``giphy.gif`` po usuniętym imporcie z Egerii oraz dźwięk ``alert.wav`` zastąpiony wcześniej przez Tone.js. Panel administracyjny serwera testowego (``DJANGO_BPP_ENABLE_TEST_CONFIGURATION``) oznaczają teraz ukośne pomarańczowe pasy w tle i pasek ostrzegawczy u góry ekranu, rysowane samym CSS; ze stopki zniknęła informacja o autorze obrazka. ([#obrazki-bez-licencji](https://github.com/iplweb/bpp/issues/obrazki-bez-licencji))


## bpp 202611.1409 (2026-11-22)

### Naprawione

- Poprawiono kontrast tekstu w panelu administracyjnym we wszystkich motywach kolorystycznych: przyciski „Filtruj" i „Wykonaj", licznik „Wybrano x z y", przycisk „Zapisz" w dolnym pasku, przyciski narzędzi („Dodaj", „Eksport", „Kolumny"), nagłówki tabeli, linki, teksty pomocy, nagłówki inline'ów, placeholder pól autouzupełniania oraz zaznaczone pozycje w panelu filtrów spełniają teraz wymóg WCAG AA (co najmniej 4,5:1). ([#admin-kontrast](https://github.com/iplweb/bpp/issues/admin-kontrast))
- Moduł redagowania: przy przechodzeniu kursorem między pozycjami górnego menu
  rozwijane podmenu nie migają już (wcześniej przez chwilę widać było dwa
  półprzezroczyste podmenu naraz), a przy wąskim oknie wyszukiwarka stoi tuż
  pod paskiem menu, bez pustego pasa. ([#admin-menu-miganie](https://github.com/iplweb/bpp/issues/admin-menu-miganie))
- Pliki wysyłane przez nginx (``X-Accel-Redirect``), m.in. ``/favicon.ico`` i chronione pobrania, nie powodują już w logach serwera aplikacji błędu „Exception in ASGI application … Response content shorter than Content-Length”. ([#asgi-content-length-sendfile](https://github.com/iplweb/bpp/issues/asgi-content-length-sendfile))
- Lista autorów rekordu w module redagowania (``?rekord__id__exact=…``) nie kończy się już błędem 500, gdy rekord jest w koszu — zamiast listy wyświetla się informacja, że rekord jest w koszu, z linkiem do jego edycji (bez „Pokaż na stronie" i bez dodawania autorów); dla nieistniejącego rekordu pojawia się czytelny komunikat. ([#autorzy-rekordu-w-koszu](https://github.com/iplweb/bpp/issues/autorzy-rekordu-w-koszu))
- Przejścia między stronami nie „mrugają” już pustą stroną — strona nie jest ukrywana do końca wczytania skryptów; do inicjalizacji ukryte jest tylko menu na telefonie i podmenu. ([#bez-mrugania](https://github.com/iplweb/bpp/issues/bez-mrugania))
- Deduplikator publikacji pokazuje teraz prawdziwy procent podobieństwa (np. „92%” zamiast „1%”) i czytelne rodzaje rekordów („Wydawnictwo ciągłe”/„Wydawnictwo zwarte”), pierwsze skanowanie nie wyświetla już pustego okna potwierdzenia, a po uruchomieniu skanowania znika nieaktualny komunikat „0/0 publikacji”. ([#deduplikator-publikacji-ui](https://github.com/iplweb/bpp/issues/deduplikator-publikacji-ui))
- ``cleanup_demo_data`` nie przerywa się już błędem ``ProtectedError`` przy kasowaniu książek nadrzędnych z rozdziałami — rozdziały są najpierw odpinane od książek. ([#demo-cleanup-rozdzialy](https://github.com/iplweb/bpp/issues/demo-cleanup-rozdzialy))
- Panel filtrów w adminie nie przełącza się już na ciemne kolory, gdy system lub przeglądarka ma tryb ciemny — reszta admina jest jasna, a mieszanka dawała jasnoszare przyciski z nieczytelnym tekstem na ciemnym tle (Firefox). ([#filter-panel-no-dark-mode](https://github.com/iplweb/bpp/issues/filter-panel-no-dark-mode))
- Rekordy tworzone poza formularzami admina mają teraz wpis na stronie „Historia” w adminie. Dotyczy to: importu z PBN (prace, autorzy, źródła, wydawcy, jednostki domyślne), kopii „Toż”, importu pracowników (autorzy, zatrudnienia, jednostki), importera autorów PBN, źródeł tworzonych przy przemapowaniu źródeł PBN, wydziałów tworzonych przy imporcie jednostek z XLSX, importu patentów z SQLite oraz poleceń ``zaloz_jednostki_domyslne``, ``import_wydawca_alias`` i ``import_wydawca_poziom``. Autorem wpisu jest zalogowany użytkownik, uruchamiający sesję importu albo właściciel importu. Gdy import idzie z polecenia ``manage.py`` bez użytkownika, przy pierwszym takim rekordzie powstaje nieaktywne konto ``system-user-<login>`` (od loginu systemowego, z którego uruchomiono polecenie; przy kolizji nazwy z innym kontem dostaje kolejny numer). ([#historia-importow](https://github.com/iplweb/bpp/issues/historia-importow))
- Zmiany istniejących rekordów robione poza formularzami admina zostawiają teraz wpis na stronie „Historia” (u autorów także wersję, do której można wrócić). Dotyczy to: scalania autorów w deduplikatorze (wpis u autora głównego, na każdej przeniesionej pracy i wpis o usunięciu duplikatu), przemapowania źródeł, źródeł skasowanych w PBN (także usunięcia źródła) i prac autora między jednostkami (z cofnięciami), aktualizacji autorów i zatrudnień w imporcie pracowników (także zakończenia zatrudnienia osób spoza pliku), importu POLON, importu dyscyplin, ustawiania ORCID-u, stron, tomu, numeru zeszytu i streszczenia z porównania z CrossRef, ustawiania wartości z punktacji źródła w module rozbieżności oraz powiązań autorów, źródeł i wydawców z rekordami PBN. ([#historia-zmian](https://github.com/iplweb/bpp/issues/historia-zmian))
- Po wygaśnięciu sesji (np. po restarcie serwera) doładowywane przez HTMX fragmenty stron — np. panel filtrów w module redagowania — nie pokazują już formularza logowania wewnątrz fragmentu: przeglądarka przechodzi na pełną stronę logowania, a po zalogowaniu wraca do oglądanej strony. ([#htmx-login-redirect](https://github.com/iplweb/bpp/issues/htmx-login-redirect))
- Ustawienie autorowi ORCID-u z danych dostawcy w importerze publikacji (pojedynczo i zbiorczo) trafia teraz do historii autora w adminie: kto, kiedy i przy której sesji importu zmienił ORCID. Poprzedni stan można przywrócić z historii. Wcześniej ORCID zmieniał się bez śladu. ([#importer-historia-orcid](https://github.com/iplweb/bpp/issues/importer-historia-orcid))
- Strona główna: najechanie na kafel („Autorzy”, „Jednostki”…) nie zmienia już jego tła na białe niezależnie od motywu — w trybie ciemnym i przy kaflach wypełnionych kolorem tekst pozostaje czytelny. ([#kafle-hover-motyw](https://github.com/iplweb/bpp/issues/kafle-hover-motyw))
- Kafle „Przeglądaj bazę publikacji” na stronie głównej mają równą wysokość (także na wąskich ekranach) i kolejność: autorzy, jednostki, źródła, wydawcy, lata. ([#kafle-strony-glownej](https://github.com/iplweb/bpp/issues/kafle-strony-glownej))
- Eksport XLSX rozbieżności punktów w komparatorze źródeł PBN uwzględnia te same filtry co lista (m.in. „tylko źródła z publikacjami w okresie”), więc obejmuje dokładnie to, co widać na liście. ([#komparator-zrodel-eksport-filtry](https://github.com/iplweb/bpp/issues/komparator-zrodel-eksport-filtry))
- Konfigurator wyglądu: po „Zastosuj dla wszystkich” historia od razu pokazuje nowy wpis z przyciskiem „Wczytaj” (wcześniej dopiero po przeładowaniu strony); wpisy mają próbki kolorów i tryb kolorów, żeby łatwo je rozróżnić. ([#konfigurator-historia](https://github.com/iplweb/bpp/issues/konfigurator-historia))
- Strona autora i źródła na telefonie: przyciski obsługi („Przemapuj prace”, „Otwórz do edycji”) są pod nazwą zamiast ściskać nagłówek; na telefonach i tabletach nie pokazuje się już podpowiedź „Wciśnij klawisz /”, a wyniki wyszukiwarki nie mają na sztywno białego tła (poprawnie wyglądają w motywach ciemnych). ([#konfigurator-poprawki](https://github.com/iplweb/bpp/issues/konfigurator-poprawki))
- Na stronie rekordu w koszu (tylko do odczytu) nie są już wyświetlane przyciski „Zapisz i wyślij do PBN” oraz „Zapisz i wyślij do PBN w tle” — rekord trzeba najpierw przywrócić. ([#kosz-bez-przyciskow-pbn](https://github.com/iplweb/bpp/issues/kosz-bez-przyciskow-pbn))
- Kreator pierwszego uruchomienia pyta o konto administratora także wtedy, gdy w bazie są już zwykłe konta (np. konto techniczne ``bpp-system`` zakładane przy generowaniu danych demo) — liczy się tylko superużytkownik; na instalacjach z administratorem krok zakładania konta zostaje zamknięty na stałe, także po skasowaniu konta admina (django-first-run-wizard 0.3.0). ([#kreator-konto-techniczne](https://github.com/iplweb/bpp/issues/kreator-konto-techniczne))
- Przy przejściach między stronami pasek menu na komputerze nie „skacze” już na moment (pasek „Menu” z telefonu i rozciągnięte pozycje przed inicjalizacją). ([#menu-bez-skoku](https://github.com/iplweb/bpp/issues/menu-bez-skoku))
- Rozwijane menu w górnym pasku strony (np. „ewaluacja", „PBN", „operacje") nie zmienia już szerokości po najechaniu myszą na pozycję. Wcześniej przy przesunięciu najdłuższej pozycji w bok cała ramka menu poszerzała się o kilka pikseli i „skakała"; teraz pozycja nadal płynnie przesuwa się w prawo, ale ramka menu stoi w miejscu. ([#menu-hover](https://github.com/iplweb/bpp/issues/menu-hover))
- Strzałki rozwijania w pasku menu są widoczne od razu po wczytaniu strony — nie znikają już na moment przy przejściach i odświeżaniu. ([#menu-strzalki](https://github.com/iplweb/bpp/issues/menu-strzalki))
- Metryki ewaluacyjne: naprawiono błąd serwera przy wejściu na metryki okresu 2026–2030 (status generowania nowego okresu nie mógł zostać zapisany przez rozjechaną sekwencję identyfikatorów) oraz błąd serwera na liście „Metryki jednostek” — jednostki obce (niezatrudniające pracowników) nie są już na niej pokazywane. ([#metryki-jednostek-bledy-serwera](https://github.com/iplweb/bpp/issues/metryki-jednostek-bledy-serwera))
- „Metryki jednostek” i „Metryki wydziałów”: przełączenie na okres ewaluacji, w którym metryk jeszcze nie policzono (np. 2026–2030), nie kończy się już stroną „nie znaleziono”. Zestawienie jednostki bez metryk wraca na listę z komunikatem, a lista — gdy w okresie nie ma żadnych metryk — sama uruchamia ich przeliczenie z ustawieniami domyślnymi (osobom uprawnionym do przeliczania) i pokazuje postęp; pozostali widzą informację, że metryki nie zostały jeszcze policzone. ([#metryki-jednostek-okres-bez-metryk](https://github.com/iplweb/bpp/issues/metryki-jednostek-okres-bez-metryk))
- Metryki ewaluacyjne: komunikat o braku danych odsyła teraz do przycisku
  „Uruchom generowanie” zamiast do polecenia dla administratora serwera. ([#metryki-komunikat-brak-danych](https://github.com/iplweb/bpp/issues/metryki-komunikat-brak-danych))
- Ponowne generowanie metryk ewaluacyjnych nie aktualizowało średniej PKDaut/slot i procentu wykorzystania slotów (zostawały wartości z pierwszego generowania). ([#metryki-srednie-po-przeliczeniu](https://github.com/iplweb/bpp/issues/metryki-srednie-po-przeliczeniu))
- Metryki ewaluacyjne na telefonie: kolumny i wykresy układają się jedna pod drugą, przyciski filtrów zawijają się zamiast wystawać za ekran, a tabele prac w szczegółach metryki autora mieszczą się na ekranie (bez kolumn Lp. i Rok — rok pod tytułem, przyciski jeden pod drugim). ([#metryki-telefon](https://github.com/iplweb/bpp/issues/metryki-telefon))
- Wyszukiwanie precyzyjne: warunek „DOI równe (puste)” (podobnie dla pól Adnotacje, Informacje, Szczegóły i Uwagi) znajduje teraz także rekordy, w których pole w ogóle nie zostało wypełnione; na liście zapisanych formularzy wyszukiwania w module redagowania kolumny mają polskie nazwy („właściciel” zamiast „Owner”). ([#multiseek-puste-doi](https://github.com/iplweb/bpp/issues/multiseek-puste-doi))
- Nieudane logowanie przez SSO (Keycloak/OIDC) pokazuje teraz komunikat z przyczyną odmowy — np. że konto z tym adresem e-mail już istnieje i trzeba je połączyć z SSO w profilu — zamiast bez słowa wracać na stronę główną. ([#oidc-komunikat-bledu](https://github.com/iplweb/bpp/issues/oidc-komunikat-bledu))
- Pasek ścieżki (okruszki) pod menu: tekst jest wyśrodkowany w pionie — wcześniej pod tekstem było wyraźnie więcej miejsca niż nad nim. ([#okruszki-odstep](https://github.com/iplweb/bpp/issues/okruszki-odstep))
- Komunikaty-ostrzeżenia (żółte) na wszystkich stronach miały zbędnie dużą wysokość i wyśrodkowany tekst — styl przeznaczony dla komunikatu „nie znaleziono jednostek” na liście jednostek obejmował każde ostrzeżenie. Teraz ostrzeżenia mają zwykły wygląd, a duży wyśrodkowany komunikat został tylko na liście jednostek. ([#ostrzezenia-wysokie](https://github.com/iplweb/bpp/issues/ostrzezenia-wysokie))
- Reset przypięć, odpinanie wszystkich sensownych możliwości i statystyki przypięć nie obejmują już patentów — patenty nie biorą udziału w przypięciach i odpięciach dyscyplin. ([#patenty-bez-przypiec](https://github.com/iplweb/bpp/issues/patenty-bez-przypiec))
- Strażnik kolejki eksportu do PBN (``queue_watchdog``) znów budzi wpisy, które nigdy nie zostały podjęte lub których ponowienie przepadło — wcześniej filtr ``retry_after_user_authorised=False`` pomijał wszystkie wpisy, bo pole przyjmuje tylko wartości ``True`` lub puste (NULL). ([#pbn-watchdog-null](https://github.com/iplweb/bpp/issues/pbn-watchdog-null))
- Tabela krzyżowa bez wybranego wymiaru kolumn („(brak)”) nie dubluje już wartości w dodatkowej, nienazwanej kolumnie — nagłówek „RAZEM” stoi nad właściwymi liczbami. ([#pivot-bez-kolumn](https://github.com/iplweb/bpp/issues/pivot-bez-kolumn))
- Przycisk „Pokaż wszystkie prace” na stronie autora (oraz „Pokaż wszystkie publikacje” na stronach jednostki, źródła i wydawcy) od razu pokazuje listę prac — wcześniej przewijał stronę do formularza wyszukiwania, a po kliknięciu „Szukaj” otwierał wyszukiwarkę, której formularz na telefonie zasłaniał cały ekran. Na stronie autora przycisk pokazuje liczbę prac, np. „Pokaż wszystkie prace (52)”, a obok są mniejsze przyciski zakresów lat, np. „2022–2025 (34)”, prowadzące do listy prac autora z tych lat (tylko zakresy, w których autor ma prace). Tak samo kliknięcia na stronie autora w rok na wykresie, w wiersz „Statystyk wg charakteru” i w nazwisko współautora prowadzą prosto do listy prac (rok na wykresie także na stronach jednostki i źródła, a nazwiska „najczęstszych autorów” na stronach jednostki, źródła i wydawcy). Na liście wyników zniknął też duży lewy margines (szczególnie widoczny na telefonie), a odnośnik „Powrót” nad wynikami nazywa się teraz „Zawęź w wyszukiwarce” i otwiera wyszukiwarkę z bieżącym zapytaniem. ([#pokaz-wszystkie-prace-lista-wynikow](https://github.com/iplweb/bpp/issues/pokaz-wszystkie-prace-lista-wynikow))
- Przemapowanie prac autora: komunikaty nie wyświetlają się podwójnie, podgląd nie twierdzi już, że operacja jest nieodwracalna, link „Szczegóły” i przycisk „Przemapuj prace” widzą tylko uprawnieni, a jednostka domyślna z dopiskiem skrótu uczelni jest rozpoznawana. ([#przemapuj-prace-autora-ui](https://github.com/iplweb/bpp/issues/przemapuj-prace-autora-ui))
- Rozbieżności dyscyplin: rozbieżność ma czytelną nazwę (tytuł pracy, autor lub źródło i rok) w komunikatach i nawigacji zamiast „RozbieznosciView object (…)”. ([#rozbieznosci-dyscyplin-czytelna-nazwa](https://github.com/iplweb/bpp/issues/rozbieznosci-dyscyplin-czytelna-nazwa))
- Usunięcie używanej pozycji słownika (np. typu odpowiedzialności „aut.", języka, charakteru formalnego, typu MNiSW/MEiN, statusu korekty, licencji/wersji/czasu udostępnienia OpenAccess, serii wydawniczej, konferencji, rodzaju prawa patentowego, zewnętrznej bazy danych) albo jednostki przypisanej w autorstwach nie kasuje już po cichu powiązanych autorstw i rekordów — moduł redagowania odmawia usunięcia i pokazuje listę obiektów, które z tej pozycji korzystają. ([#slowniki-protect](https://github.com/iplweb/bpp/issues/slowniki-protect))
- Strona autora: sekcja „Osiągnięcia naukowe” (dane z RAD-on) pokazuje od razu
  wskaźnik „Pobieranie danych z RAD-on…”, zamiast pojawiać się znienacka po
  chwili i przesuwać treść strony pod kursorem; gdy RAD-on nie ma danych
  o autorze, sekcja znika. ([#strona-autora-radon-wskaznik](https://github.com/iplweb/bpp/issues/strona-autora-radon-wskaznik))
- Strony autora, jednostki i wydziału: przycisk „Pokaż wszystkie prace” /
  „Pokaż wszystkie publikacje” pokazuje liczbę prac i ma strzałkę z menu
  gotowych wyborów (z liczbą prac przy każdym): prace z zakresów lat, według
  typu (publikacje, streszczenia, inne), według najliczniejszych charakterów
  formalnych oraz przejście do wyszukiwarki z filtrami na tej samej stronie.
  Na stronie autora mały przycisk zakresu lat stał wcześniej między dwoma
  dużymi przyciskami i psuł układ. ([#strona-autora-zakresy-lat](https://github.com/iplweb/bpp/issues/strona-autora-zakresy-lat))
- Wyrównano w pionie pasek menu: pozycje menu („szukaj”, „przeglądaj”, „raporty” itd.) były o kilka pikseli wyżej niż napis „BPP” z logo, a ikona widgetu dostępności UserWay w prawym górnym rogu stała niżej niż środek paska i wystawała pod niego. Teraz wszystkie elementy stoją w osi paska niezależnie od motywu kolorystycznego, także na telefonie. ([#top-bar-wyrownanie](https://github.com/iplweb/bpp/issues/top-bar-wyrownanie))
- Tryb ciemny (motywy „Niebieski ciemny”, „Niebieski (jasny lub ciemny wg ustawień systemu)” i motywy z konfiguratora wyglądu z trybem ciemnym) w metrykach ewaluacyjnych i optymalizacji publikacji: wiersz tabeli metryk po najechaniu nie podświetla się już na biało, wykresy (rozkład prac, produktywność, mapy ciepła) mają ciemne tło i jasne opisy osi, a napis w środku kółka „wykorzystanie slotów” i pasek „średnia PKDaut/slot” są czytelne. W szczegółach metryki autora prace wybrane mają ciemnozielone tło z czytelnym tekstem, a cała strona optymalizacji publikacji nie ma już białego tła. Przy okazji przyciski w ramkach komunikatów (np. „Statystyki”, „Pobierz XLSX”) mają właściwy kolor napisu, a zaznaczone wiersze tabel nie gubią koloru co drugi wiersz. ([#tryb-ciemny-metryki](https://github.com/iplweb/bpp/issues/tryb-ciemny-metryki))
- Tryb ciemny (motywy „Niebieski ciemny”, „Niebieski (jasny lub ciemny wg ustawień systemu)” i motywy z konfiguratora wyglądu z trybem ciemnym) obejmuje teraz także moduły z własnymi stylami: deduplikatory autorów, publikacji i źródeł, import z PBN, kolejkę eksportu do PBN, pobieranie z PBN, przemapowanie źródeł PBN, komparatory publikacji i źródeł PBN, liczbę N, dwudyscyplinowców, kreator konfiguracji, a także strony błędów, zapytania DjangoQL, importy, raporty slotów, rozbieżności i inne strony z kolorami wpisanymi w szablonach — jasne panele, tabele i szare napisy nie zostają już białe ani nieczytelne. Wygląd w trybie jasnym bez zmian. ([#tryb-ciemny-moduly](https://github.com/iplweb/bpp/issues/tryb-ciemny-moduly))
- Przycisk dostępności UserWay pojawia się od razu na swoim miejscu — po odświeżeniu strony nie „wjeżdża” już z boku. ([#userway-bez-animacji](https://github.com/iplweb/bpp/issues/userway-bez-animacji))
- Poprawiono drobne usterki interfejsu: polskie znaki i odmianę liczebników na stronie „Szukaj zapytaniem” (oraz ikonę dokumentu przy modelu „Rekord”), polski opis przełącznika DjangoQL w adminie, link do dokumentacji w API i na pulpicie admina, nazwę modułu i modelu przypisań w zgłoszeniach publikacji (oraz błąd wysyłki powiadomienia, gdy autor zgłoszenia nie ma jednostki), odmianę liczebników, nazwę pliku bez ścieżki i puste komórki próbki w imporcie pracowników, opisy pól PBN w ustawieniach uczelni oraz ukrywanie przycisku „Usuń osobisty układ” w oknie konfiguracji kolumn. ([#usterki-ui-dokumentacja](https://github.com/iplweb/bpp/issues/usterki-ui-dokumentacja))
- Wyszarzony przycisk „Usuń” na stronie rekordu z PBN UID ma znowu zwykły, mały rozmiar (🔒 Usuń), a wyjaśnienie, dlaczego rekordu nie można usunąć, pokazuje się w dymku po najechaniu kursorem, zamiast rozpychać stopkę długim tekstem. ([#usun-zablokowany-maly-przycisk](https://github.com/iplweb/bpp/issues/usun-zablokowany-maly-przycisk))
- Po usunięciu zgłoszenia publikacji do kosza w module redagowania system wraca teraz na listę zgłoszeń (z zachowanymi filtrami), zamiast przenosić na stronę główną panelu administracyjnego. ([#zgloszenia-powrot-po-usunieciu](https://github.com/iplweb/bpp/issues/zgloszenia-powrot-po-usunieciu))
- Rekordy tworzone przez importer publikacji są odnotowane na stronie „Historia” w module redagowania. Wcześniej publikacja dodana importerem (z DOI/CrossRef, PBN, BibTeX, strony WWW itd., także przy imporcie zgłoszenia publikacji) nie miała tam żadnego wpisu, więc nie było wiadomo, kto i skąd ją dodał. Teraz każda publikacja (wydawnictwo ciągłe, zwarte, patent) dostaje wpis „Utworzono przez importer publikacji (sesja #…, źródło: …, zgłoszenie #…)” z nazwą użytkownika prowadzącego import i datą — również gdy rekord tworzy zadanie w tle. Tak samo odnotowani są autorzy utworzeni w importerze (przycisk „Utwórz nowego” lub tworzenie wszystkich niedopasowanych autorów); dla nich zapisywana jest też wersja początkowa rekordu, do której można wrócić z poziomu historii. Wycofany (nieudany) import nie zostawia wpisów w historii. ([#fd441](https://github.com/iplweb/bpp/issues/fd441))
- W pracach doktorskich i habilitacyjnych pola autor i promotor znów podpowiadają wszystkich autorów, także z obcych jednostek i byłych pracowników (zamiast tylko aktualnie zatrudnionych), co zapobiega tworzeniu zdublowanych profili autorów. ([#fd445](https://github.com/iplweb/bpp/issues/fd445))
- W panelu administracyjnym zgłoszeń publikacji link z pola „Dostępna w sieci pod adresem” otwiera się w nowej karcie, więc oglądane zgłoszenie pozostaje otwarte. ([#fd456](https://github.com/iplweb/bpp/issues/fd456))
- Import publikacji z pliku BibTeX: znaczniki LaTeX są zamieniane na zwykły tekst we wszystkich polach tekstowych — tytule, tytule czasopisma, tytule książki/konferencji (``booktitle``), wydawcy, streszczeniu, słowach kluczowych, nazwiskach i imionach autorów oraz właścicielu patentu. Wcześniej do rekordu trafiały surowe znaczniki, np. ``The war in {U}kraine, 2014--2022`` zamiast „The war in Ukraine, 2014–2022”. Usuwane są klamry chroniące wielkie litery (``{U}kraine`` → „Ukraine”), cudzysłowy LaTeX-a (dwa grawisy … dwa apostrofy) zamieniane na typograficzne “…”, ``--`` i ``---`` na półpauzę i pauzę, a polskie i inne znaki diakrytyczne zapisane jako polecenia LaTeX-a (``{\l}``, ``{\k a}``, ``\'{n}``, ``\"{o}``) na właściwe litery (ł, ą, ń, ö); znikają też proste polecenia formatujące (``\textit{…}``, ``\emph{…}``) i escapowane znaki (``\%``, ``\&``). Pojedyncze ``%`` i ``&`` spotykane w eksportach z baz (np. „50% of patients”, „Smith & Jones”) zostają zwykłymi znakami, a wzory matematyczne ``$…$`` pozostają bez zmian. W streszczeniu zachowany jest podział na wiersze i akapity; w pozostałych polach zawinięcia wierszy zastępuje pojedyncza spacja. Słowa kluczowe, które po oczyszczeniu byłyby puste, są pomijane. Podgląd tytułu przy wczytywaniu pliku z wieloma rekordami pokazuje ten sam, oczyszczony tytuł, który trafi do rekordu. ([#fd458](https://github.com/iplweb/bpp/issues/fd458))
- Importer publikacji dopasowuje źródło (czasopismo) po tytule bez względu na wielkość liter i znaki diakrytyczne. Wcześniej tytuł podany przez CrossRef bez akcentów, np. „Vedelem Tudomany”, nie był dopasowywany do źródła „Védelem Tudomány” zapisanego w BPP, a porównanie z CrossRef pokazywało oba tytuły jako różne. Teraz takie źródło jest dopasowywane automatycznie, a porównanie z CrossRef oznacza tytuły jako zgodne „po pominięciu wielkości liter i znaków diakrytycznych”. Dopasowanie po ISSN/e-ISSN nadal ma pierwszeństwo przed tytułem. Jeśli tytuł pasuje do kilku różnych źródeł, decyduje ISSN, a bez niego importer niczego nie wybiera sam i zostawia wybór redaktorowi. Zdublowane źródła różniące się tylko akcentami (np. „Védelem Tudomány” i „Vedelem Tudomany”, często pozostałość po wcześniejszym nieudanym dopasowaniu) traktowane są jak jedno czasopismo — wybierany jest rekord z większą liczbą prac; gdy mają różne ISSN, importer pokazuje ostrzeżenie o duplikacie i odsyła do deduplikatora źródeł. Importy list ministerialnych, punktacji źródeł i Impact Factor nadal dopasowują tytuły ściśle. ([#fd460](https://github.com/iplweb/bpp/issues/fd460))
- Importer publikacji, krok „Punktacja”: informacja o autorach z dyscyplin HST (dziedziny humanistyczne, społeczne i teologiczne, dla których obowiązują inne zasady punktacji) wyświetla się jako żółte ostrzeżenie, a nie jako czerwony komunikat wyglądający na błąd uniemożliwiający import. Prawdziwe błędy formularza nadal są wyświetlane na czerwono. ([#fd481](https://github.com/iplweb/bpp/issues/fd481))
- Źródła danych raportów (w module redagowania: „Źródła danych”) z językiem zapytania „DjangoQL” przyjmują teraz te same pola co „Szukaj zapytaniem”, w tym wybór konkretnego obiektu z listy, np. ``charakter_formalny__rel = "Artykuł w czasopismie [5]"``. Wcześniej takie zapytanie, skopiowane z wyszukiwania zapytaniem, było odrzucane przy zapisie komunikatem „Unknown field: charakter_formalny__rel”, a raport nie dawał się zdefiniować. Ten sam zestaw pól obowiązuje przy zapisie źródła danych i przy generowaniu raportu. Komunikaty o błędnym zapytaniu dostały podpowiedzi: gdy w języku „django-dsl” użyto składni DjangoQL (pole z końcówką ``__rel`` albo ścieżka z kropką, np. ``charakter_formalny.skrot``), komunikat radzi zmienić „Query language” na „DjangoQL” albo zapisać pole jako ``charakter_formalny__skrot``; gdy w DjangoQL wpisano ``charakter_formalny__skrot``, komunikat podpowiada zapis ``charakter_formalny.skrot``. Jeśli zapisane wcześniej zapytanie DjangoQL przestało być poprawne (np. po aktualizacji systemu), generowanie raportu pokazuje komunikat „Nie udało się wygenerować raportu” — redaktor raportów widzi przy nim treść błędu, zapytanie i przycisk „otwórz do edycji” — zamiast błędu serwera (500). Istniejące źródła danych w języku „django-dsl” działają bez zmian. ([#fd523](https://github.com/iplweb/bpp/issues/fd523))
- W module redagowania rozwijane menu u góry strony nie jest już przykrywane przez listę podpowiedzi pola szybkiego wyszukiwania („Wpisz, aby wyszukać... lub wciśnij / ...”). Dotąd, gdy po wpisaniu kilku liter lista podpowiedzi była otwarta, a użytkownik najechał na pozycję menu (np. **Wprowadzanie danych**), podmenu pojawiało się pod listą podpowiedzi i jego pozycji nie dało się kliknąć — szczególnie na węższym ekranie, gdzie pole wyszukiwania przenosi się pod menu. Teraz najechanie na menu (lub przejście do niego klawiaturą) zamyka listę podpowiedzi, a otwarte menu zawsze rysuje się nad nią i nad innymi rozwijanymi listami podpowiedzi w formularzach. Samo wyszukiwanie działa bez zmian: skrót ``/``, podpowiedzi i przejście do wybranego rekordu działają jak dotąd; po zamknięciu menu wystarczy ponownie kliknąć pole wyszukiwania. ([#fd526](https://github.com/iplweb/bpp/issues/fd526))
- Przycisk „Moje wartości domyślne” nad formularzami raportów z menu „raporty” (Raport autorów, Raport jednostek, Raport wydziałów, Raport uczelni i własne raporty) znowu działa. Wcześniej kliknięcie go kończyło się błędem serwera (500) zamiast otwarcia okna z ustawieniami — dotyczyło to każdego z tych raportów i każdego użytkownika. Teraz okno się otwiera, a zapisane w nim wartości (np. lata „Od roku”/„Do roku”, format wyjściowy, sortowanie, wybrany autor) są podstawiane przy kolejnym otwarciu formularza. To samo dotyczy przycisku wartości domyślnych dla wszystkich użytkowników (widocznego dla superużytkownika). Naprawiono też znikanie pól „Od roku” i „Do roku” z okna wartości domyślnych: wcześniej co któreś odświeżenie formularza usuwało je z okna razem z zapisanymi w nich latami, teraz pozostają, a zapisane lata nie przepadają. Zapisane domyślnie autor lub jednostka, którzy zostali później usunięci, nie powodują błędu — pole zostaje po prostu puste. Okno wartości domyślnych dla formularza, którego już nie ma (np. raportu usuniętego albo ze zmienionym slugiem), pokazuje stronę „nie znaleziono” zamiast błędu serwera. Pozostałe formularze z tym przyciskiem działają bez zmian. ([#fd528](https://github.com/iplweb/bpp/issues/fd528))
- Przycisk „Usuń” na rekordzie, który ma odpowiednik w PBN (PBN UID), nie znika już bez słowa — jest wyszarzony z wyjaśnieniem, dlaczego rekordu nie można usunąć. Akcje kosza w adminie sprawdzają uprawnienia do usuwania (i zmiany — przy przywracaniu) dla każdego rekordu. Rekord w koszu zachowuje swój adres (slug) i identyfikatory: nowy autor o tym samym imieniu i nazwisku dostaje kolejny adres, a wpisanie ORCID-u, PBN UID czy nazwy należącej do rekordu z kosza kończy się czytelnym komunikatem „przywróć tamten rekord z kosza” zamiast błędu serwera. Do kosza nie trafia rekord, na który wskazuje inny rekord (np. promotor doktoratu, wydawca pracy dyplomowej, redaktor źródła), ani praca z autorami z kilku uczelni. ([#fd539](https://github.com/iplweb/bpp/issues/fd539))
- Ukrywanie autorów działa teraz we wszystkich publicznych miejscach. Dotąd
  autor z odznaczonym polem „Pokazuj na stronie jednostki” (sekcja
  „Widoczność” w formularzu autora) znikał z list pracowników i autorów
  publikacji na stronie jednostki, ale jeśli był kierownikiem jednostki, jego
  nazwisko nadal pokazywało się w nagłówku strony jako „Kierownik: …” — teraz
  nagłówek go pomija (i pokazuje tylko osobę, która jest kierownikiem właśnie
  tej jednostki, a nie innej). Autor z odznaczonym polem „Pokazuj
  w wyszukiwaniu” nie jest już podpowiadany w polu „Nazwisko i imię”
  w publicznej wyszukiwarce (Wyszukaj). Celowo NADAL można go wybrać
  w raportach (raport slotów, raporty autora) i w formularzu „Zgłoś nową
  publikację” — ukryty autor musi móc zgłosić własną pracę, a współautor
  wskazać go na liście autorów. Ponadto akcje na liście autorów „Ukryj
  wybranych autorów na stronach jednostek i w rankingu” i „Pokaż wybranych
  autorów na stronach jednostek i w rankingu” oraz akcje zmiany statusu
  korekty na listach publikacji („Ustaw status korekty: przed korektą” itp.) od razu
  odświeżają strony publiczne — wcześniej niezalogowani odwiedzający mogli
  jeszcze przez kilka minut widzieć stary stan (np. ukrytego autora na stronie
  jednostki). Bez zmian: indeks autorów (pole „Pokazuj w indeksie autorów”),
  ranking, strona autora i API działają jak dotąd, a redakcja nadal widzi
  wszystkich autorów. ([#fd561](https://github.com/iplweb/bpp/issues/fd561))
- Gdy importer publikacji rozpozna autora już istniejącego w bazie po numerze ORCID i dopisze mu zatrudnienie w jednostce obcej, w historii autora („Historia” w module redagowania) pojawia się wpis „Dodano zatrudnienie w jednostce „…” przez importer publikacji (sesja #…, źródło: …, zgłoszenie #…)” z użytkownikiem prowadzącym import i datą. Wcześniej takie zatrudnienie pojawiało się bez śladu. Jeśli autor miał już to zatrudnienie, nic się nie zmienia i wpis nie powstaje. ([#fd600](https://github.com/iplweb/bpp/issues/fd600))
- Deduplikator publikacji (menu **operacje → deduplikator publikacji**) znajduje
  teraz duplikaty w obrębie tego samego rodzaju rekordu. Dotąd prawie nie
  wykrywał par artykuł–artykuł ani książka–książka: np. ten sam artykuł z 2024 r.
  wpisany dwa razy, raz z tytułem kończącym się „… w populacji wielkopolskiej”,
  raz „… w populacji małopolskiej”, nie trafiał na listę, bo za najbardziej
  podobny rekord program uznawał… ten sam artykuł i go pomijał. W praktyce
  wykrywane były tylko pary z tym samym DOI zapisanym inaczej, z identycznym
  tytułem albo pary artykuł–rozdział. Teraz każda praca jest porównywana
  z kilkoma najbardziej podobnymi pracami z tego samego roku (z pominięciem jej
  samej), a na listę trafiają pary o podobieństwie tytułu co najmniej 80% albo
  zgodnym DOI, ISBN, adresie WWW lub źródle. Każda para pojawia się na liście
  raz (bez osobnego wiersza „B ↔ A”), a gdy tę samą pracę wpisano trzy razy,
  widać wszystkie trzy pary. Naprawiono też drugi problem: nowe skanowanie
  kasowało wcześniejsze decyzje **Nie jest duplikatem**, więc odrzucone pary
  wracały na listę. Teraz taka decyzja jest zapamiętana na stałe — para nie
  wróci przy kolejnych skanowaniach (także dla innego zakresu lat); decyzja jest
  usuwana dopiero, gdy jeden z rekordów pary zostanie skasowany. Bez zmian:
  prace różniące się numerem części
  („cz. II” i „cz. III”) nie są parowane, deduplikator niczego nie scala ani nie
  usuwa, a pary potwierdzone przyciskiem **Potwierdź jako duplikat** nowe
  skanowanie tego samego zakresu lat nadal zastępuje. Po aktualizacji warto
  uruchomić skanowanie ponownie — lista może być dłuższa niż dotąd; czas
  skanowania pozostaje mniej więcej taki sam jak przed zmianą. Para oznaczona
  jako **Nie jest duplikatem** w trakcie trwającego skanowania również nie
  pojawi się w jego wynikach. ([#fd603](https://github.com/iplweb/bpp/issues/fd603))
- Wysyłka do PBN publikacji z lat 2022–2023 z przypisaną dyscypliną znów działa. Wcześniej każde pobranie słowników z PBN (import z PBN, integrator PBN) zerowało w „Tłumaczu dyscyplin” (PBN API → rekordy tłumacza dyscyplin BPP do PBN) pole „Dyscyplina w PBN 2022-2023”, bo system szukał słownika dyscyplin PBN o niewłaściwych datach obowiązywania i żadnego nie znajdował. Próba wysłania takiej publikacji kończyła się komunikatem „Nie mogę przetłumaczyć dyscypliny … dla roku 2022/2023, ponieważ w Tłumaczu Dyscyplin PBN API nie ma wpisu dla tego roku dla tej dyscypliny”. Dotyczyło to wszystkich dyscyplin. Teraz dla okresu 2022–2023 wybierany jest słownik PBN obowiązujący w tym okresie (od 11.11.2022 do 5.10.2023), a dla 2017–2021 — słownik obowiązujący w latach 2018–2022, niezależnie od tego, w którym miesiącu PBN ustawił daty graniczne słowników. Po aktualizacji puste pola tłumacza uzupełniają się automatycznie z zapisanych już na serwerze słowników PBN, bez łączenia z PBN; wpisy już wypełnione (także ręcznie) zostają bez zmian, a kolejne pobranie słowników nie kasuje wpisu dla lat 2017–2021 ani 2022–2023, gdy nie znajdzie odpowiednika. Dyscypliny, których nie było w danym słowniku PBN (np. „inżynieria bezpieczeństwa” w latach 2017–2021), nadal nie mają odpowiednika dla tego okresu. Publikacje z lat 2022–2023, których wysyłka się nie udała, trzeba po aktualizacji wysłać do PBN ponownie. ([#fd608](https://github.com/iplweb/bpp/issues/fd608))
- Punkty dla dyscyplin i sloty liczone ze wzorów „pierwiastek z k/m” oraz „k/m”
  są teraz zgodne z § 13 ust. 6 rozporządzenia w sprawie ewaluacji jakości
  działalności naukowej (t.j. Dz.U. 2026 poz. 1346): wartość √(k/m) albo k/m
  jest najpierw zaokrąglana do czterech miejsc po przecinku (połówki w górę),
  a dopiero potem mnożona przez punkty. Dotąd BPP mnożył niezaokrąglony
  pierwiastek, przez co wynik mógł różnić się na trzecim–czwartym miejscu po
  przecinku. Przykład: redakcja monografii za 20 pkt, 6 redaktorów, w tym
  1 z danej dyscypliny — √(1/6) = 0,4082, więc punkty dla dyscypliny wynoszą
  teraz 20 × 0,4082 = **8,1640** (wcześniej 8,1650); slot 0,4082 bez zmian.
  Podobnie artykuł za 70 pkt z 2 autorami, z czego 1 z dyscypliny: 49,4970
  (wcześniej 49,4975). Dotyczy artykułów, monografii, rozdziałów i redakcji
  (także referatów) liczonych z √(k/m) albo k/m; zmiana widoczna jest wszędzie,
  gdzie BPP pokazuje punkty i sloty (strona rekordu, raporty slotów, metryki
  ewaluacyjne, optymalizacja). Dla wzoru k/m także slot autora liczony jest
  teraz z zaokrąglonego k/m (k/m ÷ k): np. przy 2 autorach z dyscypliny na
  3 ogółem slot autora to 0,3334 (wcześniej 0,3333). Bez zmian: rekordy liczone
  w 100% (np. artykuły za 100, 140, 200 pkt) oraz przypadki, gdy wszyscy autorzy
  są z dyscypliny (k = m). Poprawiono też sloty przy minimum 10% wartości
  punktowej: gdy √(k/m) albo k/m jest mniejsze niż 0,1, punkty były już dotąd
  podnoszone do 10% wartości, ale slot zostawał niższy. Teraz slot (udział
  jednostkowy, § 16 ust. 2: punkty dla dyscypliny ÷ punkty pracy ÷ k) wynika
  z tych podniesionych punktów — wynosi 0,1 dla dyscypliny i 0,1 ÷ k dla każdego
  autora z dyscypliny. Przykład: artykuł za 70 pkt ze 150 autorami, w tym 1
  z danej dyscypliny — √(1/150) = 0,0816, punkty 7,0000 (bez zmian), slot
  **0,1000** (wcześniej 0,0816); przy 2 autorach z dyscypliny na 500 ogółem
  slot każdego z nich to 0,0500. Dotyczy prac z bardzo dużą liczbą autorów;
  może to zmienić wybór prac w optymalizacji ewaluacji i sumy slotów autorów.
  **Po aktualizacji** BPP sam przelicza w tle zapisaną punktację dyscyplin
  i sloty wszystkich prac z autorami przypisanymi do dyscyplin — nie trzeba
  uruchamiać żadnego polecenia. Przeliczenie rusza kilka chwil po starcie
  nowej wersji, odbywa się raz (po kolejnych restartach już się nie powtarza),
  strona działa normalnie w trakcie, a w dużej bazie trwa ono od kilkunastu
  minut do około godziny; w tym czasie raporty slotów mogą pokazywać dla części
  prac jeszcze stare wartości. Data zlecenia i liczba prac są widoczne w panelu
  administracyjnym („Wersje przeliczeń”). Po zakończeniu warto ponownie
  wygenerować metryki ewaluacyjne i wyniki optymalizacji, jeśli były już
  liczone. Rekordy zapisywane po aktualizacji są liczone nowym sposobem od razu. ([#fd610](https://github.com/iplweb/bpp/issues/fd610), [#fd618](https://github.com/iplweb/bpp/issues/fd618))
- Importer publikacji pobiera redaktorów książek. Wcześniej przy imporcie po
  DOI monografii redagowanej (CrossRef podaje wtedy tylko redaktorów, bez
  autorów) krok „Autorzy” był pusty i redaktorów trzeba było dopisywać ręcznie
  w module redagowania. Teraz redaktorzy z CrossRef, PBN, BibTeX-a (pole
  ``editor`` w ``@book``, ``@collection`` i ``@proceedings``; ``@collection``
  jest teraz rozpoznawany jako książka redagowana) i DSpace
  (``dc.contributor.editor``) pojawiają się w kroku „Autorzy” z typem
  „redaktor” (kolumna „Typ”), przed autorami, i są dopasowywani do osób w BPP
  tak jak autorzy. Osoba będąca jednocześnie redaktorem i autorem dostaje
  jeden nowy rekord autora po kliknięciu „Utwórz N niedopasowanych autorów”.
  W utworzonym rekordzie redaktorzy mają typ odpowiedzialności „red.”, a
  sugestia punktacji uwzględnia redakcję. Dotyczy tylko książek (monografii,
  książek redagowanych, materiałów konferencyjnych) — przy rozdziałach
  i referatach redaktorzy książki nadrzędnej nadal nie są dodawani. Sesje
  pobrane przed aktualizacją się nie zmieniają: aby pobrać redaktorów, trzeba
  zaimportować DOI ponownie. ([#fd619](https://github.com/iplweb/bpp/issues/fd619))
- Importer publikacji, krok „Dopasowanie autorów”, okno „Edycja autora”: lista „Dyscyplina” była pusta („Brak wyników”) dla autorów dopasowanych wcześniej — automatycznie albo ręcznie — nawet gdy autor miał przypisane dyscypliny na rok publikacji (np. autor z dyscypliną i subdyscypliną na 2026 r.). Lista działała tylko po ponownym wybraniu autora z wyszukiwarki. Teraz po otwarciu okna lista zawiera dyscypliny autora z roku publikacji.

  Gdy autor nie ma przypisanej dyscypliny na rok publikacji, pod polem „Dyscyplina” pojawia się komunikat „Autor nie ma przypisanej dyscypliny na rok …”, a lista podpowiada: dyscypliny autora z ubiegłego roku (albo z najbliższego wcześniejszego roku, w którym autor je miał — komunikat podaje ten rok); jeśli autor nie miał dyscypliny nigdy — dyscypliny typowe dla uczelni, czyli najczęściej przypisywane autorom w pracach z ostatnich trzech lat (przeliczane raz na dobę); a gdy w bazie nie ma jeszcze prac z dyscyplinami — wszystkie dyscypliny. Wybrana dyscyplina zostaje przy „Utwórz publikację” przypisana autorowi na rok publikacji (powiązanie autor–dyscyplina) i użyta w pracy; w wierszu autora widać etykietę „przypiszę na rok …”. Przypisanie trafia do historii autora z loginem osoby prowadzącej import, tytułem pracy oraz numerem sesji importu i rekordu. Autorów, którzy mają już przypisanie na rok publikacji, zmiana nie dotyczy — importer nie zmienia ich dyscyplin. Formularz zgłaszania publikacji i edycja rekordów w module redagowania działają bez zmian. ([#fd620](https://github.com/iplweb/bpp/issues/fd620))
- Przyciski „Pobierz po ISBN” i „Pobierz po DOI” przy polu „Odpowiednik w PBN” (formularz wydawnictwa zwartego; „Pobierz po DOI” także w wydawnictwie ciągłym) znajdują teraz rekordy, które w PBN istnieją. Wcześniej np. rozdział z ISBN-em książki kończył się komunikatem „Taka publikacja nie istnieje ani w bazie PBN…”, a przy wysyłce PBN odpowiadał „Publikacja o identycznym ISBN lub ISMN już istnieje”. Przyczyny: PBN był pytany tylko o jeden zapis numeru i tylko o rekordy z tego samego roku, a znalezione rekordy odrzucano, gdy ich tytuł lub rok różnił się od pracy w BPP albo gdy były już powiązane z inną pracą.

  Teraz wyszukiwanie najpierw sprawdza dane z PBN pobrane już do BPP oraz prace BPP, które mają ustawiony odpowiednik w PBN, a dopiero potem pyta PBN — po kolei o ISBN bez myślników i z myślnikami, w odmianie 13- i 10-cyfrowej, a DOI w zapisie takim, jak wpisano, i małymi literami (adres ``https://doi.org/`` przed DOI nie przeszkadza; wielkość liter w DOI nie ma znaczenia). Rok pracy nie zawęża już wyników, tylko ustawia rekordy z tego samego roku na początku listy. Gdy nic się nie znajdzie, komunikat wymienia sprawdzone zapisy numeru.

  Przyciski niczego nie wiążą automatycznie — znaleziony rekord trzeba wybrać w polu „Odpowiednik w PBN” (wcześniej przycisk potrafił po cichu ustawić odpowiednik innej pracy w BPP, dopasowanej po tytule). W podpowiedziach pola „Odpowiednik w PBN” przy każdym rekordzie widać teraz jego rodzaj w PBN, np. ``[książka]`` albo ``[rozdział]``, a wpisanie ISBN-u z myślnikami też znajduje rekord. Uwaga: rozdział ma ISBN książki, więc „Pobierz po ISBN” w rozdziale zwykle pokaże książkę — rekordu ``[książka]`` nie należy wybierać jako odpowiednika rozdziału; rozdział wprowadza się z wydawnictwem nadrzędnym. ([#fd622](https://github.com/iplweb/bpp/issues/fd622))
- Importer publikacji, „Utwórz publikację”: gdy autor miał na rok publikacji przypisaną dyscyplinę, ale inną niż wybrana w imporcie (np. dyscyplina przepisana ze zgłoszenia publikacji albo przypisania autora zmienione w module redagowania już po kroku autorów), tworzenie rekordu kończyło się ramką „Wystąpił błąd” z komunikatem „Problem danych wejściowych: Autor nie ma przypisania na dany rok do takiej dyscypliny.” — bez wskazania, którego autora to dotyczy. Teraz zanim cokolwiek zostanie zapisane, na przeglądzie końcowym pojawia się ramka „Nie można utworzyć pracy — dyscypliny autorów” z listą takich osób: wybrana dyscyplina, dyscypliny przypisane na ten rok, odnośnik do kroku „Autorzy” (żeby wybrać jedną z przypisanych dyscyplin) i nazwisko jako odnośnik do strony autora w module redagowania, otwierany w nowej karcie. Po poprawce wystarczy ponownie kliknąć „Utwórz publikację” — dane importu są zachowane. Gdy przypisania zmienią się dopiero po kliknięciu, ta sama lista pojawia się w ramce „Wystąpił błąd” obok przycisku „Spróbuj ponownie”. Autor, który na rok publikacji nie ma żadnej dyscypliny, nadal dostaje przypisanie wybranej dyscypliny automatycznie przy tworzeniu rekordu (np. dla prac z 2027 r.); importer nie zmienia istniejących przypisań dyscyplin autorów. ([#fd623](https://github.com/iplweb/bpp/issues/fd623))
- „Moje wartości domyślne” w formularzach raportów (m.in. raport slotów — autor i ewaluacja) nie gubią już pól „Od roku”/„Do roku” ani zapisanych w nich wartości: pakiet django-formdefaults 0.6.4 wylicza wartości początkowe podawane przez funkcję zamiast okresowo kasować takie pola razem z ustawieniami użytkowników. ([#formdefaults-064](https://github.com/iplweb/bpp/issues/formdefaults-064))
- Okno „Moje wartości domyślne” nie bywa już puste po usunięciu lub zmianie opisu formularza w bazie (np. po zmianie adresu raportu), a formularz, którego klasy nie da się już odtworzyć, daje stronę „nie znaleziono” zamiast błędu serwera — pakiet django-formdefaults 0.6.5. ([#formdefaults-065](https://github.com/iplweb/bpp/issues/formdefaults-065))

### Dokumentacja

- Usunięto z notatek deweloperskich i przykładów w dokumentacji adresy e-mail, nazwiska osób, domeny instalacji i skróty uczelni klientów. ([#anonimizacja-notatek](https://github.com/iplweb/bpp/issues/anonimizacja-notatek))
- Odświeżono stronę „Import pracowników” w dokumentacji: opis aktualnego przebiegu importu (mapowanie kolumn, dwa kroki zapisu, odpięcia, log zmian) i nowe zrzuty ekranu na danych demo. ([#dokumentacja-admin-import-pracownikow](https://github.com/iplweb/bpp/issues/dokumentacja-admin-import-pracownikow))
- Strony administratora o konfiguracji PBN, integracji z DSpace, eksporcie CERIF i grupach uprawnień dostały zrzuty ekranu na danych demo, a ich opis poprawiono zgodnie z bieżącym interfejsem. ([#dokumentacja-admin-integracje](https://github.com/iplweb/bpp/issues/dokumentacja-admin-integracje))
- Odświeżono zrzuty ekranu na stronie „Zgłaszanie publikacji” w dokumentacji administratora (dane demo, aktualny interfejs) i uzupełniono opis przypisywania osób obsługujących zgłoszenia wydziałów. ([#dokumentacja-admin-zglaszanie-publikacji](https://github.com/iplweb/bpp/issues/dokumentacja-admin-zglaszanie-publikacji))
- Odświeżono zrzuty ekranu i opis parametrów na stronach „API systemu BPP” i „REST API (/api/v1/)” w dokumentacji. ([#dokumentacja-api-index](https://github.com/iplweb/bpp/issues/dokumentacja-api-index))
- Nowa strona instrukcji użytkownika „Bibliografia w asystencie AI” opisuje podłączenie bibliografii do asystenta AI przez serwer MCP, ze zrzutami ekranu na danych demo. ([#dokumentacja-asystent-ai](https://github.com/iplweb/bpp/issues/dokumentacja-asystent-ai))
- Nowa strona dokumentacji „Duplikaty publikacji (deduplikator)” dla redaktorów: skanowanie, lista par, decyzje i ręczne usuwanie duplikatu, ze zrzutami ekranu na danych demo. ([#dokumentacja-duplikaty-publikacji](https://github.com/iplweb/bpp/issues/dokumentacja-duplikaty-publikacji))
- Nowa strona w dokumentacji redaktora: „Autorzy z dwiema dyscyplinami (dwudyscyplinowcy)” — jak czytać listę, co znaczą kolumny „Status” i „Sloty” oraz jak przez „Optymalizuj” przenieść pracę do drugiej dyscypliny autora, ze zrzutami ekranu na danych demo. ([#dokumentacja-dwudyscyplinowcy](https://github.com/iplweb/bpp/issues/dokumentacja-dwudyscyplinowcy))
- Dodano do dokumentacji stronę „Metody logowania do systemu” (konta BPP, LDAP/Active Directory, Keycloak, Microsoft, ORCID, wiązanie kont i blokada logowania) oraz opis logowania przez ORCID i SSO na stronie dla użytkowników. ([#dokumentacja-logowanie-metody](https://github.com/iplweb/bpp/issues/dokumentacja-logowanie-metody))
- Nowa strona administratora „Pulpit administratora” opisuje ramki i wykresy Panelu Sterowania oraz dane o kliknięciach w menu i logowaniach, które system przy tym zapisuje. ([#dokumentacja-panel-administracyjny](https://github.com/iplweb/bpp/issues/dokumentacja-panel-administracyjny))
- Dokumentacja: odświeżono zrzuty ekranu ustawień uczelni, widoczności autorów, konfiguracji kolumn w module redagowania, miejsc pracy autora i kolejności autorów rekordu na danych demonstracyjnych oraz zaktualizowano opisy do obecnego interfejsu. ([#dokumentacja-panel-uczelnia](https://github.com/iplweb/bpp/issues/dokumentacja-panel-uczelnia))
- Nowa strona instrukcji użytkownika „Sieć powiązań autorów” — jak otworzyć i czytać sieć współautorów (2D i 3D), ze zrzutami ekranu na danych demo. ([#dokumentacja-powiazania-autorow](https://github.com/iplweb/bpp/issues/dokumentacja-powiazania-autorow))
- Nowa strona dokumentacji „Przemapowanie prac autora”: przenoszenie prac autora między jednostkami krok po kroku, co się zmienia, cofanie i historia, ze zrzutami ekranu na danych demo. ([#dokumentacja-przemapowanie-prac-autora](https://github.com/iplweb/bpp/issues/dokumentacja-przemapowanie-prac-autora))
- Odświeżono zrzuty ekranu i przykładowe zapytania DjangoQL na stronie „Wyszukiwanie i filtrowanie rekordów w module Redagowanie” (dane demo, aktualny interfejs). ([#dokumentacja-redaktor-wyszukiwanie-redagowanie](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-wyszukiwanie-redagowanie))
- Nowa strona dokumentacji „Tabela krzyżowa — zestawienia w wyszukiwaniu precyzyjnym” z instrukcją krok po kroku, przykładami i zrzutami ekranu na danych demo. ([#dokumentacja-tabela-krzyzowa](https://github.com/iplweb/bpp/issues/dokumentacja-tabela-krzyzowa))
- Dodano do dokumentacji cykl czterech artykułów o wyszukiwaniu precyzyjnym (podstawy formularza, przykłady zapytań, praca z wynikami, zapisane formularze) ze zrzutami ekranu na danych demo. ([#dokumentacja-wyszukiwanie-precyzyjne](https://github.com/iplweb/bpp/issues/dokumentacja-wyszukiwanie-precyzyjne))
- Rozbudowano dokumentację „Konfigurator wyglądu” (Instrukcja administratora): opis wszystkich sekcji ustawień, podglądów (komputer/telefon/tablet, gość/obsługa, wersja jasna i ciemna), inspektora, zapisywania motywów, przymiarki, zastosowania i historii zmian — ze zrzutami ekranu i przykładami krok po kroku. ([#konfigurator-wygladu-dokumentacja](https://github.com/iplweb/bpp/issues/konfigurator-wygladu-dokumentacja))
- Dokumentacja wyszukiwania precyzyjnego, tabeli krzyżowej i pobierania listy publikacji używa nazw z obecnego formularza: „Wyświetl wyniki” (zamiast „Wyświetl wyniki wyszukiwania”), „Wyczyść formularz” (zamiast „Resetuj formularz”), lista „Raport” (zamiast „Rodzaj raportu”), sortowanie „Sortuj” / „+ dodaj sortowanie” (najwyżej dwa poziomy) oraz „Pokaż jako zapytanie DjangoQL” jako pozycja menu „Formularz”; podpisy na dwóch zrzutach poprawione. ([#nazwy-wyszukiwarki-precyzyjnej](https://github.com/iplweb/bpp/issues/nazwy-wyszukiwarki-precyzyjnej))
- Dokumentacja deweloperska: „Soft-delete (kosz)” — co jest kasowane miękko, a co nie i dlaczego, PBN, historia zmian, okno serwisowe — oraz spec „Historia zmian (reversion)”. ([#soft-delete-docs](https://github.com/iplweb/bpp/issues/soft-delete-docs))
- Zrzuty ekranu w dokumentacji odtworzono na świeżo wygenerowanych danych demo: scenariusze (``bin/docs-screenshots.py``) i skrypty przygotowujące dane (``bin/docs-demo-*.py``) wybierają autorów, jednostki, prace i czasopisma z bazy według wspólnych reguł, zamiast identyfikatorów i nazw ze starego zrzutu bazy. ([#zrzuty-bez-pk](https://github.com/iplweb/bpp/issues/zrzuty-bez-pk))

### Usprawnienie

- Komunikaty wyświetlane podczas filtrowania list w module redagowania są teraz stonowane (bez żartów, które można było wziąć za błąd lub przytyk), a co jakiś czas zamiast nich pojawia się krótka wskazówka, np. o przypinaniu panelu filtrów czy otwieraniu rekordu w nowej karcie. ([#admin-komunikaty-filtrowania](https://github.com/iplweb/bpp/issues/admin-komunikaty-filtrowania))
- Strona publikacji: kliknięcie w pole z BibTeX kopiuje go do schowka (kursor „kopiuj” zamiast „zakaz”). ([#bibtex-klik-kopiuje](https://github.com/iplweb/bpp/issues/bibtex-klik-kopiuje))
- CI sprawdza, czy pull request z numerem zgłoszenia Freshdesk w tytule (``FD#<numer>``) zawiera opis zmiany do historii wydań (``src/bpp/newsfragments/fd<numer>.<typ>.rst``); świadomy wyjątek oznacza się etykietą ``bez-newsfragmentu``. ([#ci-fd-newsfragmenty](https://github.com/iplweb/bpp/issues/ci-fd-newsfragmenty))
- Generator danych demo (`create_demo_data`) tworzy teraz dane do ewaluacji: rodzaje autorów (ok. 60% N, 30% B, 10% doktorantów), dyscypliny autorów publikacji, punktację czasopism i poziomy wydawców wg rozporządzenia, a na końcu przelicza sloty, liczbę N i metryki dla okresów ewaluacji (do pominięcia flagą `--bez-ewaluacji`). ([#demo-dane-ewaluacja](https://github.com/iplweb/bpp/issues/demo-dane-ewaluacja))
- Dane demo (``create_demo_data``) zawierają teraz także lokalne lustro PBN (czasopisma, wydawców, naukowców, publikacje, oświadczenia i historię wysyłki, z celowymi różnicami dla komparatorów, „pobrane” w chwili generowania), celowe duplikaty i rozbieżności dla deduplikatorów i list rozbieżności, autorów w dwóch dyscyplinach (pseudonim „dwudyscyplinowy”), prace doktorskie i habilitacyjne, patenty, konferencje, serie wydawnicze, granty i nagrody; motywy mają dużo więcej imion, nazwisk i tytułów, doszły motywy „mitologia” i „trylogia”; opcja ``--konta-demo`` zakłada konta admin, redaktor, raporty i user (hasło = login), a ``--bez-dodatkow`` zostawia sam rdzeń danych. ([#demo-dane-pbn-brudy](https://github.com/iplweb/bpp/issues/demo-dane-pbn-brudy))
- ``create_demo_data`` zapisuje w historii każdego utworzonego rekordu (publikacje, autorzy, jednostki, źródła, wydawcy, zgłoszenia publikacji i in.) wpis „Utworzono poleceniem create_demo_data”, przypisany do konta technicznego ``bpp-system`` albo użytkownika z ``--uzytkownik``; ``cleanup_demo_data`` usuwa tę historię razem z danymi demo. ([#demo-historia](https://github.com/iplweb/bpp/issues/demo-historia))
- Generator danych demo (``create_demo_data``) tworzy także zgłoszenia publikacji (opcja ``--zgloszen``, domyślnie 40) we wszystkich statusach obiegu; zaakceptowane są podpięte do wygenerowanych prac, a ``cleanup_demo_data`` je usuwa. ([#demo-zgloszenia](https://github.com/iplweb/bpp/issues/demo-zgloszenia))
- Strony źródła i wydawcy: ramka „Ewaluacja” pokazuje bieżący okres ewaluacji (z tabeli okresów, dziś 2026–2030), a poprzednie okresy są zwinięte pod nią; gdy wykazu za bieżący okres jeszcze nie wczytano, ramka mówi to wprost zamiast „spoza wykazu”. ([#ewaluacja-okresy-zrodlo-wydawca](https://github.com/iplweb/bpp/issues/ewaluacja-okresy-zrodlo-wydawca))
- Ikona menu na telefonie rysowana z osobnych pasków w kolorze napisów paska (w motywach ciemnych wszystkie paski mają ten sam kolor); konfigurator wyglądu pozwala wybrać jej kształt (trzy/dwa paski, paski różnej długości, kropki), animację w „X” po otwarciu i napis obok („Menu”, własny albo brak). ([#ikona-menu](https://github.com/iplweb/bpp/issues/ikona-menu))
- Indeksy autorów, jednostek, źródeł i wydawców same dobierają liczbę kolumn do szerokości okna (do trzech) — wcześniej trzy kolumny były dopiero od 1024 px, a przy nieco węższym oknie tylko dwie mimo wolnego miejsca. ([#indeksy-kolumny](https://github.com/iplweb/bpp/issues/indeksy-kolumny))
- Konfigurator wyglądu ma 12 nowych gotowych motywów o różnym charakterze (m.in. klasyczny akademicki, nowoczesny minimalistyczny, nocny, wysokiego kontrastu, przyrodniczy) — różnią się nie tylko kolorami, ale też czcionkami, kształtem przycisków, paskiem menu, kaflami i stopką, a wszystkie spełniają wymogi kontrastu WCAG. ([#konfigurator-gotowe-motywy](https://github.com/iplweb/bpp/issues/konfigurator-gotowe-motywy))
- Konfigurator wyglądu ma linki: w menu „redagowanie” na stronie i w zakładce „WWW” panelu administracyjnego. Dostęp do konfiguratora mają superużytkownicy oraz grupy „web” i „administracja” (pozostała obsługa nie widzi linków i nie może go otworzyć). ([#konfigurator-linki](https://github.com/iplweb/bpp/issues/konfigurator-linki))
- Konfigurator wyglądu: menu na środku paska (na komputerze) i możliwość ukrycia stopki; opcja ikony menu nazywa się teraz „Po otwarciu menu na telefonie”. ([#konfigurator-menu-stopka](https://github.com/iplweb/bpp/issues/konfigurator-menu-stopka))
- Konfigurator wyglądu: podgląd na tablecie, przełącznik „Gość / Obsługa” (strona tak, jak widzi ją niezalogowany odwiedzający albo zalogowana obsługa); podglądy budują się wszystkie, także przy obu wersjach kolorów. ([#konfigurator-podglady](https://github.com/iplweb/bpp/issues/konfigurator-podglady))
- Nowy konfigurator wyglądu (``/bpp/konfigurator-wygladu/``, link przy polu „Motyw kolorystyczny” uczelni): administrator wybiera kolor paska menu, kolor główny i dodatkowy, tło strony, czcionkę tekstu i nagłówków (lokalne albo z internetu, domyślnie z Bunny Fonts bez śledzenia odwiedzających), logo BPP, własny skrót i logo uczelni na pasku, ikony, zaokrąglenia i cień menu, rogi i kolory przycisków, kolory komunikatów i wykresów, kolor paska ścieżki i stopki, wygląd kafli strony głównej, grafikę w tle, przycisk dostępności UserWay oraz ikonę strony (favicon). Może zacząć od dotychczasowego motywu BPP. Strona dostaje automatycznie wersję jasną i ciemną (według ustawień systemu odwiedzającego). Zmiany widać na żywym podglądzie stron tej bazy (także w widoku telefonu); superużytkownik jednym przyciskiem „Zastosuj” włącza nowy wygląd dla wszystkich, a pozostała obsługa może motyw zapisać do późniejszego zastosowania. Motyw można przymierzyć na całej stronie tylko dla siebie, a historia ostatnich zmian pozwala wrócić do poprzedniej wersji albo do motywu sprzed konfiguratora. Strona błędu (gdy BPP chwilowo nie działa) jest w motywie uczelni. Po aktualizacji BPP motyw przebudowuje się sam. Konfigurator pilnuje czytelności: za jasne kolory odrzuca i podpowiada najbliższy czytelny odcień. ([#konfigurator-wygladu](https://github.com/iplweb/bpp/issues/konfigurator-wygladu))
- Kosz: autora, którego prace są już w koszu, można teraz przenieść do kosza — tak samo źródło, wydawcę, konferencję, serię wydawniczą i uczelnię, na które wskazują wyłącznie rekordy z kosza. Przeniesienie blokują tylko powiązania z rekordami, które nie są w koszu; strona „Usuń do kosza” pokazuje osobno listę powiązanych rekordów w koszu z informacją, że ich przywrócenie będzie wymagało najpierw przywrócenia tego rekordu. Przywrócenie publikacji (zgłoszenia, słownika), która wskazuje na rekord w koszu — np. autora, promotora, źródło, wydawcę albo książkę nadrzędną — jest odmawiane z komunikatem „Najpierw przywróć z kosza: …” z linkami do tych rekordów, zamiast tworzyć publikację powiązaną z rekordem usuniętym. Autor w koszu nie pojawia się w wyszukiwaniu i zestawieniach autorów. ([#kosz-powiazania-w-koszu](https://github.com/iplweb/bpp/issues/kosz-powiazania-w-koszu))
- Kosz w panelu administracyjnym: strona „Nie można przenieść do kosza" wylicza rekordy, które blokują operację (pogrupowane per rodzaj powiązania, z linkami, najwyżej 15 na grupę, z wyraźnym oznaczeniem rekordów, które same są w koszu); rekord z kosza ma przycisk „♻️ Przywróć" i nie ma linku „Pokaż na stronie" (strona publiczna dawała 404); filtr „♻️ Kosz" jest ostatni w panelu filtrów, a strony kosza wyglądają jak reszta panelu (Grappelli). ([#kosz-ui](https://github.com/iplweb/bpp/issues/kosz-ui))
- Raporty tabelaryczne wyszukiwania zaawansowanego (tabela, punktacja sumaryczna) oddają teraz większość szerokości kolumnie z opisem pracy; kolumny liczbowe są wąskie i wyrównane do prawej, a długie wartości w kolumnach „Charakter” i „Typ MNiSW/MEiN” są łamane zamiast rozpychać tabelę. Formularz tabeli krzyżowej jest ułożony jak schemat tabeli: wymiar wierszy z lewej, wymiar kolumn u góry, zawartość komórek i liczba wierszy na stronie w środku. ([#multiseek-tabele](https://github.com/iplweb/bpp/issues/multiseek-tabele))
- Tytuł wyników wyszukiwania zaawansowanego („Rezultat wyszukiwania”) nie siedzi już w osobnej ramce z szarym paskiem pod spodem. Po najechaniu wygląda jak pole tekstowe; kliknięcie w tytuł (lub w ikonę ołówka) otwiera pole na całą szerokość z przyciskami „Zapisz” i „Anuluj”, a Esc anuluje zmianę. ([#multiseek-tytul](https://github.com/iplweb/bpp/issues/multiseek-tytul))
- Wyszukiwanie zaawansowane ma czytelniejszy układ opcji pod polami wyszukiwania: rodzaj raportu i sortowanie są w jednym pasku, kierunek sortowania przełącza się przyciskiem ↑ rosnąco / ↓ malejąco, a drugie kryterium sortowania („potem”) dodaje się i usuwa na żądanie. Sortowanie ograniczono do dwóch poziomów. Zapis formularza, wczytywanie zapisanych formularzy i podgląd zapytania DjangoQL są teraz w menu „Formularz”. ([#multiseek-uklad](https://github.com/iplweb/bpp/issues/multiseek-uklad))
- Okresy ewaluacji (2022–2025, 2026–2030) są zdefiniowane w panelu administracyjnym; na stronach metryk ewaluacyjnych, liczby N i optymalizacji na pasku okresu u góry strony można wybrać okres — domyślny to okres obejmujący bieżący rok. ([#okres-ewaluacji](https://github.com/iplweb/bpp/issues/okres-ewaluacji))
- Lista dwudyscyplinowców pokazuje autorów i publikacje z okresu ewaluacji wybranego na pasku okresu u góry strony (domyślnie okresu obejmującego bieżący rok) zamiast na sztywno z lat 2022–2025. ([#okres-ewaluacji-dwudyscyplinowcy](https://github.com/iplweb/bpp/issues/okres-ewaluacji-dwudyscyplinowcy))
- Komparator PBN, komparator źródeł PBN i deduplikator autorów działają dla okresu ewaluacji wybranego na pasku okresu (2022–2025 albo 2026–2030), więc porządki w danych można robić zarówno dla starego, jak i nowego okresu: komparator PBN liczy statystyki i otwiera listy w module redagowania dla lat wybranego okresu; w komparatorze źródeł domyślny zakres lat to wybrany okres, a filtr „Tylko źródła z publikacjami w latach …” pokazuje lata tego okresu (zamiast „bez publikacji 2022-2025”), tak samo przy eksporcie do XLSX i masowej aktualizacji; deduplikator autorów pokazuje dyscypliny z lat wybranego okresu, a skanowanie uruchomione ze strony ustala kolejność kandydatów wg prac z tego okresu (nocne skanowanie zachowuje okres ostatniego skanu; gdy wyniki policzono dla innego okresu, strona o tym ostrzega). W „Zapytaniu” przykład audytu ewaluacyjnego jest teraz dostępny dla każdego okresu ewaluacji. ([#okres-ewaluacji-komparatory](https://github.com/iplweb/bpp/issues/okres-ewaluacji-komparatory))
- Liczba N, udziały za cały okres, dyscypliny nieraportowane, weryfikacja bazy i eksporty liczone są teraz dla okresu ewaluacji wybranego na pasku okresu u góry strony (np. 2026–2030), a dane i ręcznie wpisane sankcje poszczególnych okresów nie nadpisują się nawzajem. ([#okres-ewaluacji-liczba-n](https://github.com/iplweb/bpp/issues/okres-ewaluacji-liczba-n))
- Liczba N okresu ewaluacji, który jeszcze trwa (np. 2026–2030), jest średnią tylko z lat, które minęły albo trwają — w 2026 r. z samego 2026 (osoba na pełnym etacie wnosi najwyżej 1) — zamiast dzielenia przez wszystkie lata okresu; kolumna „Liczba N - koniec” pokazuje wtedy rok bieżący. ([#okres-ewaluacji-liczba-n-proporcjonalnie](https://github.com/iplweb/bpp/issues/okres-ewaluacji-liczba-n-proporcjonalnie))
- Metryki ewaluacyjne liczą się i wyświetlają dla okresu ewaluacji wybranego na pasku okresu u góry strony (domyślnie okresu obejmującego bieżący rok), a metryki różnych okresów są przechowywane obok siebie. ([#okres-ewaluacji-metryki](https://github.com/iplweb/bpp/issues/okres-ewaluacji-metryki))
- Optymalizacja ewaluacji (przebiegi solvera, przypięcia, zamiana dyscyplin, przeglądarka, eksporty, weryfikacja) działa dla okresu ewaluacji wybranego na pasku okresu u góry strony zamiast na sztywno dla lat 2022–2025; wyniki i analizy są zapisywane osobno dla każdego okresu. ([#okres-ewaluacji-optymalizacja](https://github.com/iplweb/bpp/issues/okres-ewaluacji-optymalizacja))
- Wydruk oświadczeń (dawniej „wydruk oświadczeń 2022-25”) działa dla okresu ewaluacji wybranego na pasku okresu, a treść oświadczenia podaje lata okresu, do którego należy praca (np. „za lata 2026-2030”), zamiast na sztywno „2022-2025”. Stary adres strony przekierowuje na nowy. ([#okres-ewaluacji-oswiadczenia](https://github.com/iplweb/bpp/issues/okres-ewaluacji-oswiadczenia))
- Wybór okresu ewaluacji jest teraz paskiem na całą szerokość strony pod ścieżką nawigacji (zamiast pozycji w górnym menu): okresy są przyciskami obok siebie, wybrany jest wyróżniony, a pasek podkreśla, że od niego zależy cała treść strony poniżej. ([#okres-ewaluacji-pasek](https://github.com/iplweb/bpp/issues/okres-ewaluacji-pasek))
- Snapshoty odpięć są zapisywane osobno dla każdego okresu ewaluacji: obejmują tylko prace z lat okresu wybranego na pasku okresu, a ich zaaplikowanie nie zmienia przypięć prac z innego okresu. Lista snapshotów pokazuje snapshoty wybranego okresu oraz starsze snapshoty obejmujące wszystkie lata. ([#okres-ewaluacji-snapshoty](https://github.com/iplweb/bpp/issues/okres-ewaluacji-snapshoty))
- Generowanie metryk ewaluacyjnych za jeden okres nie blokuje już innego okresu: metryki pozostałych okresów można w tym czasie przeglądać, filtrować i generować, a informacja „Wizualizacja wygenerowana w dniu …” jest pokazywana osobno dla każdego okresu. ([#okres-ewaluacji-status-metryk](https://github.com/iplweb/bpp/issues/okres-ewaluacji-status-metryk))
- Strona autora pokazuje metryki ewaluacyjne ze wszystkich okresów ewaluacji, pogrupowane wg okresu; przycisk metryki otwiera ją zawsze we właściwym okresie, a szczegóły metryki mają odnośniki „Ten autor w innych okresach ewaluacji” do porównania wyników. ([#okres-ewaluacji-strona-autora](https://github.com/iplweb/bpp/issues/okres-ewaluacji-strona-autora))
- Okres ewaluacji jest w adresie stron ewaluacji (np. /ewaluacja_liczba_n/2026-2030/udzialy-za-calosc/), więc link do strony za konkretny okres można komuś wysłać; przełączanie okresu na pasku działa za każdym kliknięciem (wcześniej wybór bywał gubiony, gdy strona odpytywała status generowania). ([#okres-ewaluacji-w-adresie](https://github.com/iplweb/bpp/issues/okres-ewaluacji-w-adresie))
- Wysyłka oświadczeń do PBN działa dla okresu ewaluacji wybranego na pasku okresu: zakres lat domyślnie obejmuje cały okres (zamiast na sztywno 2022–2025) i nie wychodzi poza niego. ([#okres-ewaluacji-wysylka-oswiadczen](https://github.com/iplweb/bpp/issues/okres-ewaluacji-wysylka-oswiadczen))
- Okres ewaluacji wybrany na pasku okresu u góry strony jest zapamiętywany dla użytkownika: obowiązuje na wszystkich stronach ewaluacji, także po ponownym zalogowaniu. Okresy ewaluacji są w panelu administracyjnym tylko do odczytu — ich zmiany wprowadza aktualizacja systemu. ([#okres-ewaluacji-zapamietany](https://github.com/iplweb/bpp/issues/okres-ewaluacji-zapamietany))
- Pasek „Porady BPP” na stronie głównej można zamknąć przyciskiem ×; przeglądarka zapamiętuje zamknięcie, a pasek wraca dopiero po zmianie treści porad. Porady opisują teraz aktualne funkcje BPP (szybkie i precyzyjne wyszukiwanie, tabela krzyżowa, eksport BibTeX/RIS, sieć powiązań, widget publikacji, asystent AI i inne) i linkują do odpowiednich stron dokumentacji, otwieranych w nowym oknie. ([#pasek-porad](https://github.com/iplweb/bpp/issues/pasek-porad))
- ``make prepare-developer-machine`` instaluje skanery bezpieczeństwa: ``trufflehog`` (hook pre-commit) oraz ``grype``, ``osv-scanner``, ``trivy`` i ``jq`` (``bin/scan-deps.sh``); na Linuksie z GitHub Releases z weryfikacją SHA-256, na macOS z Homebrew. ([#prepare-dev-security-tools](https://github.com/iplweb/bpp/issues/prepare-dev-security-tools))
- Przełącznik jasnej i ciemnej wersji strony na pasku menu — „pigułka” ze słońcem i księżycem (☀ | ☾): na komputerze po prawej stronie paska, na telefonie na pasku obok ikony menu, widoczna bez otwierania menu. Podświetlona połowa pokazuje wersję widoczną teraz (domyślnie zgodną z ustawieniami systemu); kliknięcie drugiej połowy wybiera tę wersję na stałe (podświetlenie dostaje obwódkę), a ponowne kliknięcie wybranej wraca do ustawień systemu. Wybór pamięta przeglądarka, także bez logowania, i obowiązuje od pierwszej klatki po wczytaniu strony (bez mignięcia). Przełącznik obsługuje klawiatura (strzałki, Spacja) i czytniki ekranu. Pojawia się przy motywach, które mają obie wersje — „Niebieski (jasny lub ciemny wg ustawień systemu)” i motywach z konfiguratora wyglądu w trybie „Automatyczny”. Wydruk zawsze jest jasny. ([#przelacznik-trybu-kolorow](https://github.com/iplweb/bpp/issues/przelacznik-trybu-kolorow))
- Strony źródła i wydawcy pokazują, ile punktów w bieżącej ewaluacji daje publikacja jednego autora: artykuł w czasopiśmie (punktacja z wykazu) oraz monografia, rozdział i redakcja u wydawcy (wg poziomu wydawcy). ([#punkty-ewaluacji-zrodlo-wydawca](https://github.com/iplweb/bpp/issues/punkty-ewaluacji-zrodlo-wydawca))
- Na listach języków, charakterów formalnych, typów KBN i charakterów PBN w menu „Dane systemowe” jest filtr „używane w rekordach” oraz akcje „Ukryj nieużywane” (chowa z list wyboru tylko pozycje, na które nie wskazuje żaden rekord — można ją bezpiecznie uruchomić na całej liście), „Ukryj zaznaczone” i „Pokaż zaznaczone”. ([#slowniki-ukryj-nieuzywane](https://github.com/iplweb/bpp/issues/slowniki-ukryj-nieuzywane))
- Kosz (soft-delete): usunięcie publikacji, autora bez prac, nieużywanej uczelni, źródła, wydawcy, konferencji lub serii wydawniczej przenosi rekord do kosza zamiast kasować go trwale. Rekord znika z serwisu, wyszukiwarki, raportów, ewaluacji i API (konsumenci OAI-PMH/CERIF i ``/api/v1/usuniete/`` dostają nagrobek), a w adminie można go przywrócić akcją „♻️ Przywróć zaznaczone” (filtr „Kosz”). Autorzy, streszczenia i bazy zewnętrzne publikacji znikają i wracają razem z nią. Odpięcie od publikacji ostatniego autora uczelni również daje nagrobek w OAI-PMH/CERIF. Kosz i przywrócenie są zapisywane w dzienniku operacji i w historii rekordu (z powodem i użytkownikiem). Rekord w koszu jest zamrożony (baza danych odrzuca jego zmiany); trwałe usuwanie z kosza w panelu jest na razie wyłączone. Usunięcie konferencji lub serii nie kasuje już publikacji. **Wdrożenie wymaga okna serwisowego** (migracje budują indeksy na dużych tabelach publikacji bez ``CONCURRENTLY`` i przebudowują widoki/triggery cache). **Migracje są nieodwracalne — przed wdrożeniem zrób kopię bazy; powrót tylko z kopii.** Jednostek nie można usuwać (także do kosza) — zamiast tego ukrywa się je (pole „Widoczna”). Import (PBN, importer autorów PBN, import wydawców z pliku) nie tworzy duplikatu rekordu z kosza — pomija go i zgłasza. Autorzy z kosza nie pojawiają się w raportach ewaluacji (raport zerowy, dwudyscyplinowcy, metryki, liczba N, optymalizacja). ([#soft-delete-kosz](https://github.com/iplweb/bpp/issues/soft-delete-kosz))
- Kosz a PBN: przeniesienie do kosza publikacji wysłanej do PBN zleca wycofanie oświadczeń instytucji, a przywrócenie — ponowną wysyłkę (tylko rekordu, który był w PBN). Rekord z jakimkolwiek niezakończonym wpisem kolejki PBN nie trafia do kosza ani z niego nie wraca, dopóki kolejka nie zakończy jego przetwarzania (wiszącą wysyłkę można usunąć z kolejki ręcznie); rekordu z kosza nie da się zakolejkować do wysyłki. Konta użytkownika, który ma wpisy w kolejce PBN, nie można usunąć — należy je dezaktywować. Import z PBN nie przywraca rekordów z kosza — pomija je i raportuje („w PBN jest rekord X, ale u nas jest usunięty”). Autorzy z kosza nie liczą się do liczby N po jej przeliczeniu (po przeniesieniu autora do kosza lub przywróceniu go liczbę N trzeba przeliczyć). Wycofanie z PBN nie kończy się błędem: przy problemie z autoryzacją czeka na zalogowanie do PBN, przy innych błędach jest ponawiane — do skutku (do tego czasu rekordu nie można przywrócić z kosza). Zleceń wycofania nie można usuwać ani ponawiać ręcznie, a wysyłanego właśnie wpisu — usunąć; historia wysyłek rekordów z kosza nie jest sprzątana. ([#soft-delete-pbn](https://github.com/iplweb/bpp/issues/soft-delete-pbn))
- Tryb ciemny dla motywu niebieskiego: w polu „Motyw kolorystyczny” uczelni są dwa nowe warianty — „Niebieski (jasny lub ciemny wg ustawień systemu)”, który przełącza stronę na ciemne kolory, gdy odwiedzający ma w systemie lub przeglądarce włączony tryb ciemny, oraz „Niebieski ciemny” (zawsze ciemny). Ciemne kolory obejmują listy, strony autorów, jednostek, źródeł i publikacji, wyszukiwarkę z wynikami, raporty, formularze, menu i komunikaty; tekst spełnia wymogi kontrastu WCAG AA, a wydruk pozostaje jasny. Dotychczasowe motywy wyglądają bez zmian. Przy okazji najechanie na kafel strony głównej („Autorzy”, „Jednostki”…) nie wymusza już białego tła. ([#tryb-ciemny](https://github.com/iplweb/bpp/issues/tryb-ciemny))
- Wersja ciemna strony jest teraz dostępna dla odwiedzających przy każdym motywie: przełącznik ze słońcem i księżycem (☀ | ☾) jest na pasku menu u wszystkich klientów. Domyślny wygląd się nie zmienia — motyw jasny pozostaje jasny także wtedy, gdy odwiedzający ma w systemie tryb ciemny; wersję ciemną włącza on sam kliknięciem księżyca (wybór pamięta przeglądarka), a kliknięcie słońca wraca do domyślnego wyglądu. Przy motywach „ciemnych” przełącznik pozwala odwrotnie wybrać wersję jasną, a przy motywach „jasny lub ciemny wg ustawień systemu” — wybrać wersję niezależnie od systemu. W konfiguratorze wyglądu ustawienie „Tryb kolorów” określa teraz, co widać, zanim odwiedzający sam wybierze; motywy z konfiguratora przebudowują się same po aktualizacji. ([#tryb-ciemny-pigulka-zawsze](https://github.com/iplweb/bpp/issues/tryb-ciemny-pigulka-zawsze))
- Tryb ciemny dla wszystkich motywów wbudowanych: oprócz niebieskiego także zielony, pomarańczowy, bursztynowo-granatowy (VIZJA), pomarańczowo-granatowy (MWSL) i czerwono-błękitny mają w polu „Motyw kolorystyczny” uczelni po dwa nowe warianty — „… (jasny lub ciemny wg ustawień systemu)”, z przełącznikiem trybu kolorów na pasku menu, oraz „… ciemny” (zawsze ciemny). Kolory motywu (linki, ikony, wyróżnienia) są w wersji ciemnej rozjaśnione tak, by tekst był czytelny. Dotychczasowe motywy wyglądają bez zmian. ([#tryb-ciemny-wszystkie-motywy](https://github.com/iplweb/bpp/issues/tryb-ciemny-wszystkie-motywy))
- Wyniki wyszukiwania: na pasku nad listą jest teraz przycisk „Widok”, którym
  można zmienić rodzaj raportu (lista, tabela, punktacja sumaryczna, BibTeX,
  tabela krzyżowa…) bez wracania do formularza wyszukiwarki — zapytanie
  i sortowanie zostają bez zmian. ([#wyniki-widok-rodzaj-raportu](https://github.com/iplweb/bpp/issues/wyniki-widok-rodzaj-raportu))
- Nowe ``make xdist-bench``: mierzy na danej maszynie, przy ilu workerach xdist suita testów biegnie najszybciej, zapisuje wynik w ``.pytest-xdist-bench.json`` i od tej pory ``-n auto`` nie przekracza tej liczby (nadal ograniczone też wolnym RAM-em). Benchmark mierzy też szczytowe zużycie RAM przy każdej liczbie workerów (procesy pytest i kontenery testcontainers) i w ``make xdist-bench-show`` podaje wymagania: ile RAM-u potrzeba przy najszybszym ``-n`` i ile workerów zmieści się przy 8/16/32/64/128 GB RAM. ([#xdist-bench](https://github.com/iplweb/bpp/issues/xdist-bench))
- Błędy serwera mogą być zgłaszane do GlitchTip (serwera zgodnego z Sentry) — równolegle z Rollbarem albo zamiast niego. Wystarczy ustawić ``SENTRY_DSN`` (opcjonalnie ``SENTRY_ENVIRONMENT``, ``SENTRY_TRACES_SAMPLE_RATE``, ``SENTRY_SEND_DEFAULT_PII``); bez tej zmiennej wszystko działa jak dotąd. Wyłączenie Rollbara sprowadza się do usunięcia ``ROLLBAR_ACCESS_TOKEN``. ([#zglaszanie-bledow-glitchtip](https://github.com/iplweb/bpp/issues/zglaszanie-bledow-glitchtip))
- Zgłoszenia publikacji trafiają do tego samego kosza co publikacje i słowniki: na liście zgłoszeń jest filtr „♻️ Kosz” (zgłoszenia skasowane wcześniej też tam są), „Usuń do kosza” z powodem, akcja i przycisk „♻️ Przywróć”; zgłoszenie w koszu jest tylko do odczytu, a jego link do edycji wysłany autorowi przestaje działać. Usunięcie zgłoszenia nie kasuje już jego autorów i załączników — wracają razem z nim po przywróceniu. ([#zgloszenia-kosz](https://github.com/iplweb/bpp/issues/zgloszenia-kosz))
- Datę udostępnienia pracy w otwartym dostępie można teraz podać bez dnia — samym miesiącem i rokiem. W formularzu artykułu (wydawnictwa ciągłego) oraz książki i rozdziału (wydawnictwa zwartego), w sekcji „OpenAccess”, pole daty nazywa się teraz „OpenAccess: data udostępnienia (dzień lub miesiąc i rok)” i jest zwykłym polem tekstowym. Przyjmuje pełną datę (np. ``30.12.2025``, ``2025-12-30``, ``2025.12.30``) albo miesiąc i rok (np. ``12.2025``, ``2025-12``, ``2025.12``); po zapisie pokazuje wartość jako ``30.12.2025`` albo ``12.2025``. Wcześniej trzeba było wpisać pełną datę, więc gdy dzień nie był znany, do PBN trafiał zmyślony dzień (np. 31.12.2025 zamiast „grudzień 2025”). Miesiąc i rok są wysyłane do PBN jako miesiąc i rok udostępnienia — BPP nie dopisuje dnia; pełna data jest wysyłana tak jak dotąd. Sam rok (np. ``2025``) nie jest przyjmowany — formularz pokaże komunikat, że PBN wymaga co najmniej miesiąca i roku (PBN odrzuca rekordy z samym rokiem udostępnienia). Rok musi mieścić się w zakresie od 1900 do bieżącego roku powiększonego o 10 lat. Data wpisana w sekcji „OpenAccess” ma pierwszeństwo przed datami dostępu do strony WWW („Dostęp dnia”), które BPP wysyła jako datę udostępnienia tylko wtedy, gdy pole daty udostępnienia jest puste. Przy pobieraniu prac z PBN miesiąc i rok udostępnienia są zapisywane jako miesiąc i rok — wcześniej BPP zapisywał je jako 1. dzień miesiąca, a sam rok jako 1 stycznia. Gdy PBN podaje sam rok, BPP nie zapisuje daty udostępnienia i trzeba ją uzupełnić ręcznie. Raport kompletności danych POL-on traktuje miesiąc i rok udostępnienia jak podaną datę udostępnienia; sam rok uznaje za brak daty. ([#fd281](https://github.com/iplweb/bpp/issues/fd281))
- Nowa opcja uczelni „Kafel „Wydziały” zamiast „Jednostki” na stronie głównej” (Redagowanie ➡ Struktura ➡ Uczelnia, sekcja „Strona wizualna”). Po jej zaznaczeniu na stronie głównej, w sekcji „Przeglądaj bazę publikacji”, zamiast kafla „Jednostki” (indeks wszystkich jednostek: wydziałów, katedr, zakładów) pojawia się kafel „Wydziały” z opisem „Przeglądaj wg wydziału”, prowadzący do nowego indeksu wydziałów (adres ``/bpp/wydzialy/``). Indeks pokazuje wyłącznie widoczne jednostki najwyższego poziomu tej uczelni — w instalacji z kilkoma uczelniami każda widzi tylko swoje wydziały. Nazwa kafla i nagłówki indeksu biorą się z nazewnictwa ustawionego w systemie (np. „Instytuty”, gdy wydział nazywa się „instytut”). Opcja jest domyślnie wyłączona, więc bez jej zaznaczenia strona główna wygląda jak dotąd; menu „przeglądaj” i indeks jednostek (``/bpp/jednostki/``) się nie zmieniają. ([#fd391](https://github.com/iplweb/bpp/issues/fd391))
- Lista sesji importera publikacji (przycisk „Importy w toku / ostatnie” na stronie głównej importera) ma nowe filtry, które ułatwiają wyłapywanie nieudanych importów. Wcześniej dało się filtrować tylko po dacie, tytule, DOI, źródle i użytkowniku, a anulowane importy były zawsze ukryte. Teraz są dodatkowo: „Status” z wyborem kilku statusów naraz (wszystkie etapy importu, „Błąd importu”, „Zakończono”, „Anulowano” oraz „Utknięte” — import, w którym pobieranie danych albo tworzenie rekordu od kilku minut nie robi postępu), „Etap błędu” („Pobieranie danych” albo „Tworzenie rekordu”) i „Rekord wynikowy” („Z rekordem” / „Bez rekordu”). W tabeli doszła kolumna „Rekord” z odnośnikami „Pokaż” (strona publikacji w BPP) i „Edytuj” (moduł redagowania), a pod etykietą „Błąd importu” widać etap, na którym import się nie powiódł (treść błędu pojawia się po najechaniu na etykietę). Bez wybranego statusu lista wygląda jak dotąd — anulowane importy pozostają ukryte, dopóki nie zaznaczy się statusu „Anulowano”. Przy okazji zmiana pól „Data do”, „Tytuł” i „DOI” od razu odświeża listę (wcześniej filtr zadziałał dopiero po zmianie innego pola albo po naciśnięciu Enter). ([#fd442](https://github.com/iplweb/bpp/issues/fd442))
- W raportach z menu „raporty” (Raport autorów, Raport jednostek, Raport wydziałów, Raport uczelni) wyświetlanych w przeglądarce opis bibliograficzny każdej pracy jest teraz odnośnikiem — kliknięcie otwiera stronę tej pracy. Wcześniej opis był zwykłym tekstem i aby przejść do pracy, trzeba było jej szukać osobno. Zmiana obejmuje kolumnę „Opis bibliograficzny” w domyślnym kształcie; kolumn, których szablon administrator zmienił ręcznie, aktualizacja nie rusza. Pliki „Microsoft Word (DOCX)” i „Microsoft Excel (XLSX)” wyglądają tak jak dotąd — opis jest w nich zwykłym tekstem, bez odnośników. ([#fd525](https://github.com/iplweb/bpp/issues/fd525))
- Z przypisań autorów do dyscyplin da się teraz jednym kliknięciem przejść do autora. Dotąd na liście **Wprowadzanie danych → Powiązania autorów z dyscyplinami** kliknięcie w nazwisko otwierało formularz samego przypisania (np. „Kowalski Jan — 2025”), a na tym formularzu autor był tylko polem wyboru, więc żeby zobaczyć kartę autora trzeba było go osobno wyszukać. Teraz lista ma nową kolumnę ``Link do autora`` z odnośnikiem ``👤 przejdź do autora``, a formularz edycji przypisania pokazuje ten sam odnośnik tuż pod polem ``Autor``; odnośnik otwiera stronę redagowania autora. Na formularzu dodawania nowego przypisania odnośnika nie ma (autor nie jest jeszcze zapisany). Nie zmienia się nic poza tym: kliknięcie w nazwisko na liście nadal otwiera przypisanie, a filtry, sortowanie, eksport i zapis działają jak dotąd. ([#fd569](https://github.com/iplweb/bpp/issues/fd569))
- Historia zmian z porównywaniem i przywracaniem wersji obejmuje teraz
  wszystkie rekordy edytowane w module redagowania: publikacje (wydawnictwa
  ciągłe i zwarte, patenty, prace doktorskie i habilitacyjne), zgłoszenia
  publikacji, źródła, wydawców, konferencje, serie wydawnicze, jednostki,
  wszystkie słowniki, użytkowników, grupy i ustawienia. Wcześniej wersje
  miały tylko autorzy i uczelnia, a przy pozostałych rekordach „Historia”
  pokazywała jedynie, kto i kiedy coś zmienił. Wersja publikacji obejmuje
  też autorów (z jednostką, dyscypliną, afiliacją i kolejnością),
  streszczenia, dodatkowe tytuły, zewnętrzne bazy danych, granty, nagrody,
  pliki w repozytorium i słowa kluczowe. Strona „Historia” (przycisk
  w prawym górnym rogu formularza) ma nowy, czytelny wygląd: przy każdej
  zmianie widać, kto i kiedy ją wprowadził oraz skąd przyszła (moduł
  redagowania, strona, import lub narzędzie, API, system). Po zaznaczeniu
  wersji starszej i nowszej przycisk „Porównaj zaznaczone wersje” pokazuje
  tabelę tylko ze zmienionymi polami: pełne wartości z wersji starszej
  i nowszej po bokach, a pośrodku sama zmiana — usunięte słowa przekreślone
  na czerwono, dodane podświetlone na zielono, przy autorach i innych
  listach pozycje dodane, usunięte i zmienione (np. „Afiliuje: tak → nie”).
  Kliknięcie daty pokazuje rekord w stanie z tej wersji (tylko do podglądu,
  bez edycji) wraz z pozycjami (np. autorami dopisanymi później), które
  przywrócenie usunie lub przywróci; przycisk „♻️ Przywróć tę wersję”
  przywraca rekord do tego stanu, a wpis w historii
  wymienia przywrócone pola (np. „Przywrócono wersję z …. Zmieniono: Tytuł
  oryginalny, Strony.”). Zgłoszenia publikacji mają historię także dla zgłoszenia
  z formularza na stronie, poprawki zgłaszającego, zwrotu do autora
  i importu. Hasła
  i tokeny użytkowników nie są zapisywane w historii ani cofane przy
  przywracaniu. Wersje zapisują się od chwili aktualizacji i są trzymane bez
  limitu czasu; starsze zmiany widać w tabeli „Wcześniejsza historia”, bez
  przywracania. Nowa lista „Historia zmian (rewizje)” w administracji
  pozwala przejrzeć wszystkie zmiany z filtrem po źródle. Przeniesienie do
  kosza, przywrócenie z kosza i akcje masowe (np. „Ustaw status korekty”)
  też trafiają do historii, każdy rekord osobno — przywrócenie wersji
  jednego rekordu nie zmienia innych. Historię i porównanie wersji
  rekordu z kosza można oglądać, ale wersję da się przywrócić dopiero po
  wyjęciu rekordu z kosza (strona „Historia” pokazuje wtedy ramkę
  z przyciskiem „♻️ Przywróć z kosza”). Najnowsza wersja ma w historii
  plakietkę „wersja aktualna”, a podgląd wersji o tej samej treści co
  aktualna mówi wprost, że zapis niczego nie zmieni. Jedną akcją masową na publikacjach można teraz
  zmienić najwyżej 5000 rekordów (wcześniej 20000); przy większej liczbie
  wystarczy zawęzić listę filtrami.
  Przy okazji: gdy formularz w module redagowania ma błędy, a pierwsze pole
  z błędem jest poza ekranem, komunikat „Prosimy naprawić poniższe błędy”
  ma link „Przejdź do pierwszego błędu”, który rozwija sekcję, przewija do
  pola i ustawia w nim kursor. ([#fd587](https://github.com/iplweb/bpp/issues/fd587))
- Akcje masowe na listach w module redagowania zapisują teraz zmiany w „Historii” każdego zmienionego rekordu. Dotyczy to akcji „Ukryj wybranych autorów na stronach jednostek i w rankingu” i „Pokaż wybranych autorów na stronach jednostek i w rankingu” na liście autorów oraz akcji „Ustaw status korekty: przed korektą”, „Ustaw status korekty: w trakcie korekty” i „Ustaw status korekty: po korekcie” na listach wydawnictw ciągłych, wydawnictw zwartych i prac doktorskich. Dotąd te akcje zmieniały rekordy bez śladu — np. po ukryciu 30 autorów akcją masową w „Historii” żadnego z nich nie było informacji, kto i kiedy to zrobił, a stanu sprzed zmiany nie dało się przywrócić. Teraz każdy zmieniony rekord ma w „Historii” wpis z użytkownikiem, datą i opisem, np. „Ukryto na stronach jednostek i w rankingu (akcja masowa)” albo „Ustawiono status korekty: po korekcie (akcja masowa)”. U autorów „Historia” zawiera też wersję sprzed zmiany, więc pomyłkę można cofnąć przyciskiem przywracania wersji (tak jak przy akcjach „… wszędzie”). Publikacje nie mają zapisywanych wersji — w ich „Historii” widać kto i kiedy zmienił status, a poprzedni status ustawia się ponownie akcją albo w formularzu. Wpis dostają tylko rekordy, w których coś się faktycznie zmieniło. Te akcje są teraz dostępne tylko dla użytkowników z prawem edycji danego typu rekordów, a jedną akcją można zmienić najwyżej 2000 autorów albo 20000 publikacji — przy większym zaznaczeniu akcja niczego nie zmienia i prosi o zawężenie listy filtrami. Akcje aktualizują też datę ostatniej zmiany rekordu, więc systemy pobierające z API tylko rekordy zmienione od danej daty (``ostatnio_zmieniony_after``) widzą te zmiany. Działanie samych akcji (które pola zmieniają) się nie zmienia. ([#fd604](https://github.com/iplweb/bpp/issues/fd604))
- Lista sesji importera publikacji ma przycisk „Tylko błędy importu”, który jednym kliknięciem zostawia na liście tylko importy zakończone błędem (drugie kliknięcie wyłącza filtr), i pamięta ustawiony widok. Wcześniej po wejściu w import i powrocie na listę filtry i sortowanie wracały do ustawień domyślnych. Teraz filtry i sortowanie są w adresie strony (odświeżenie, przycisk „Wstecz” i zakładka pokazują ten sam widok), a ostatni zestaw jest zapamiętany na czas zalogowania: po powrocie na listę przyciskiem „Importy w toku / ostatnie” widać ten sam widok z komunikatem „Pokazuję zapamiętane filtry i sortowanie z Twojej ostatniej wizyty na tej liście: …” (z wypisanymi filtrami) i przyciskiem „Wyczyść”, który przywraca widok domyślny. Przycisk „Reset” przy filtrach czyści same filtry (sortowanie zostaje). Zapamiętywany jest widok każdego użytkownika osobno; numer strony tabeli nie jest zapamiętywany. ([#fd615](https://github.com/iplweb/bpp/issues/fd615))
- Nowe zestawienie „Metryki jednostek” w PDF dla kierowników jednostek i klinik: menu „ewaluacja → metryki jednostek (PDF)” albo przycisk „Metryki jednostek (PDF)” nad tabelą metryk ewaluacyjnych. Zestawienie jest liczone z metryk ewaluacyjnych w wybranym okresie, osobno dla każdej dyscypliny jednostki, a gdy dyscyplin jest kilka — z podsumowaniem całej jednostki na pierwszej stronie. Pokazuje wypełnienie slotów i punkty każdej osoby w formie kółek, wykres bąbelkowy, który dzieli osoby na grupy („Filar jednostki”, „Dobre prace, niewykorzystane sloty”, „Pełne sloty, słabsze prace”, „Wymaga wsparcia”) na tle mediany jednostki, listę efektywności, strukturę punktacji prac, wolne sloty z szacunkiem punktów do zdobycia, wnioski i zalecenia. Obok pobierania PDF jest podgląd w przeglądarce. Dostęp: osoby z grupy „wprowadzanie danych” widzą wszystkie jednostki; kierownik jednostki (konto powiązane z autorem, który ma w jednostce funkcję „kierownik”) widzi automatycznie swoją jednostkę z podjednostkami; pozostałym użytkownikom administrator może wskazać jednostki w nowym polu „Metryki jednostek — jednostki do wglądu” w edycji użytkownika (bez żadnych innych uprawnień). Kierownik i osoby ze wskazanymi jednostkami mają zestawienia na stronie „Mój profil”. Zestawienie nie porównuje jeszcze wyników z poprzednim okresem. ([#fd617](https://github.com/iplweb/bpp/issues/fd617))
- Formularz „Zgłoś publikację”, krok „Autorzy”: gdy autor nie ma przypisanej dyscypliny na rok publikacji, lista „Dyscyplina” pokazywała dotąd tylko „Brak przypisania dla roku …”, a dyscypliny nie dało się wskazać. Teraz lista ma nagłówek „Autor nie ma dyscypliny na rok …” i podpowiada — tak samo jak importer publikacji — dyscypliny autora z ubiegłego roku (albo z najbliższego wcześniejszego roku, w którym je miał; rok jest w nagłówku), a gdy autor nie miał dyscypliny nigdy — dyscypliny typowe dla uczelni (najczęściej przypisywane w pracach z ostatnich trzech lat); pod polem jest objaśnienie. Można wybrać tylko dyscyplinę z podpowiedzi. Po wysłaniu zgłoszenia wybrana dyscyplina zostaje przypisana autorowi na rok publikacji (powiązanie autor–dyscyplina), a w historii autora powstaje wpis „Przypisano dyscyplinę … podczas zgłaszania pracy „…” (zgłoszenie #…)” z loginem zgłaszającego albo — przy zgłoszeniu bez logowania — jego adresem e-mail. Autorów, którzy mają przypisanie na rok publikacji, zmiana nie dotyczy: lista i walidacja działają jak dotąd. Edycja zgłoszenia w module redagowania nadal wymaga dyscypliny z przypisań autora. ([#fd620](https://github.com/iplweb/bpp/issues/fd620))
- Na liście autorów (Redagowanie ➡ Wprowadzanie danych ➡ Autorzy) są dwie nowe
  akcje: „Ukryj wybranych autorów wszędzie (strony jednostek, ranking,
  wyszukiwanie, indeks, API, strona autora)” i „Pokaż wybranych autorów
  wszędzie (…)”. Dotąd akcją masową dało się ukryć autorów tylko na stronach
  jednostek i w rankingu — żeby schować np. kilkunastu byłych doktorantów
  także w wyszukiwarce, indeksie autorów, API i usunąć ich strony, trzeba było
  otwierać każdego autora osobno i odznaczać pola w sekcji „Widoczność” we
  właściwej kolejności. Teraz jedna akcja odznacza (albo zaznacza z powrotem)
  wszystkie pola: „Pokazuj na stronie jednostki”, „Pokazuj w rankingu”,
  „Pokazuj w wyszukiwaniu”, „Pokazuj w indeksie autorów”, „Pokazuj w API”
  i „Pokazuj stronę autora”, a strony publiczne odświeżają się od razu.
  Każda zmiana jest zapisywana w „Historii” autora (wpis „Ukryto wszędzie
  (akcja masowa)” / „Pokazano wszędzie (akcja masowa)”), więc pojedynczego
  autora można przywrócić do poprzedniego stanu. Akcje są dostępne tylko dla
  użytkowników z prawem edycji autorów; jedną akcją można zmienić najwyżej
  2000 autorów (przy większym zaznaczeniu trzeba zawęzić listę filtrami).
  Ustawienia widoczności są zapisane na autorze, więc w instalacji z kilkoma
  uczelniami ukrycie działa na stronach wszystkich uczelni. Bez zmian: dotychczasowe akcje „Ukryj
  / Pokaż wybranych autorów na stronach jednostek i w rankingu” działają jak
  wcześniej, a pole „Pokazuj sieć powiązań” nie jest zmieniane. ([#fd561-ukryj-wszedzie](https://github.com/iplweb/bpp/issues/fd561-ukryj-wszedzie))
- Nowe zestawienie „Metryki wydziałów” (wersja testowa, „beta”) — to samo co „Metryki jednostek”, ale dla całego wydziału: menu ``ewaluacja → metryki wydziałów (PDF)``. Obejmuje osoby ze wszystkich jednostek wydziału, grupy osób i mediany liczy na tle wydziału, a na pierwszej stronie ma tabelę „Jednostki wydziału” (osoby, wypełnienie slotów, punkty, średnia za slot, potencjał każdej jednostki). Pojawia się tylko na uczelniach z włączonym ustawieniem „Używaj wydziałów”. Widzą je osoby z pełnymi uprawnieniami oraz te, które mają wgląd w jednostkę główną wydziału (kierownik tej jednostki albo osoba, której administrator wskazał wydział w profilu) — wgląd w pojedynczą klinikę nie wystarcza. Przycisk „podgląd” przy metrykach jednostek i wydziałów otwiera teraz zestawienie jako zwykłą stronę BPP — z menu, ścieżką nawigacji i przyciskiem „Pobierz PDF” — zamiast gołej strony w nowej karcie. ([#fd617-wydzialy](https://github.com/iplweb/bpp/issues/fd617-wydzialy))
- Zestawienie „Metryki jednostek” jest oznaczone jako wersja testowa („beta”) — w menu, na liście, w profilu i w samym PDF-ie. Na liście „Metryki jednostek” jest wyszukiwarka: wpisz fragment nazwy, skrótu albo wydziału, a lista zawęża się od razu w trakcie pisania. Wielkość liter i polskie znaki nie mają znaczenia (np. „lodz” znajdzie „Łódź”), a kilka słów może być w dowolnej kolejności („pediatrii klinika”). Link z wynikiem wyszukiwania można wysłać komuś innemu. Przy uczelniach z wydziałami lista ma też kolumnę „Wydział”. Zestawienie PDF lepiej wykorzystuje strony: pierwsza dyscyplina nie zaczyna nowej strony, karty osób nie przeskakują w całości na następną stronę, a podpisy na wykresie bąbelkowym nie nachodzą na siebie ani na bąble. ([#fd617-wyszukiwanie](https://github.com/iplweb/bpp/issues/fd617-wyszukiwanie))
- Oświadczenia do prac z okresu ewaluacji 2026–2030 drukują się z osobnego szablonu treści (panel administracyjny → Szablony): z latami „2026-2030” i adnotacją „[stara podstawa prawna]” do uzupełnienia, gdy będzie obowiązujący tekst dla nowego okresu; oświadczenia za 2022–2025 bez zmian. ([#oswiadczenia-szablon-2026-2030](https://github.com/iplweb/bpp/issues/oswiadczenia-szablon-2026-2030))
- Publiczny adres rekordu przeniesionego do kosza (publikacji, autora, źródła, wydawcy, uczelni) zwraca teraz HTTP 410 „Gone" ze stroną „Ten rekord został usunięty z bibliografii" — bez żadnych danych rekordu, z linkami do wyszukiwania i strony głównej, oznaczoną dla wyszukiwarek jako ``noindex``. Adresy, które nigdy nie istniały, dalej zwracają 404. ([#rekord-usuniety-410](https://github.com/iplweb/bpp/issues/rekord-usuniety-410))

### Usunięto

- Z metryk ewaluacyjnych (lista, statystyki, szczegóły autora) usunięto ostrzeżenie o poglądowym charakterze prezentowanych danych. ([#metryki-bez-ostrzezenia](https://github.com/iplweb/bpp/issues/metryki-bez-ostrzezenia))


## bpp 202611.1408 (2026-11-21)

### Naprawione

- Strony przeglądania (źródła, wydawcy, lata, rok) odmieniają liczebniki poprawnie (np. „12 publikacji”, „22 publikacje”), a lista źródeł liczy prace jednym zapytaniem zamiast osobnych zapytań dla każdej karty. ([#browse-odmiana-liczebnikow](https://github.com/iplweb/bpp/issues/browse-odmiana-liczebnikow))
- „Rozdział książki” (i inne charaktery formalne o nazwie zaczynającej się od „Rozdział”) miał błędnie charakter ogólny „książka”, a „Podręcznik akademicki” i „Skrypt” — „inne”; migracja to poprawia (tylko tam, gdzie wartości nie zmieniono ręcznie), co poprawia też opisy bibliograficzne tych prac. ([#charakter-ogolny-rozdzialy](https://github.com/iplweb/bpp/issues/charakter-ogolny-rozdzialy))
- Wszystkie zadania denormalizacji (``denorm.tasks.*``) trafiają teraz do dedykowanej kolejki Celery ``denorm`` — wcześniej kierowane było tam tylko nieużywane już ``flush_single``, a właściwe przeliczanie szło kolejką ogólną. ([#denorm-routing-kolejki](https://github.com/iplweb/bpp/issues/denorm-routing-kolejki))
- Domyślna wartość ``ADMINS`` (gdy nie ustawiono jej w konfiguracji) jest teraz adresem-zaślepką ``ustaw-email-admina@example.invalid`` zamiast prywatnego adresu autora. Wcześniej instalacje bez ustawionego ``ADMINS`` pokazywały ten adres m.in. jako ``adminEmail`` w publicznym ``/cerif-oai/?verb=Identify``. Wyszukiwanie w PubMed przekazuje teraz adres e-mail administratora zamiast jego nazwy. ([#domyslny-admins-zaslepka](https://github.com/iplweb/bpp/issues/domyslny-admins-zaslepka))
- Import z POLON nie przerywa się już błędem, gdy w pliku komórka „OSWIADCZENIE_O_DYSCYPLINACH” jest pusta — taki wiersz traktowany jest jak brak oświadczenia o dyscyplinach. ([#import-polon-puste-oswiadczenie](https://github.com/iplweb/bpp/issues/import-polon-puste-oswiadczenie))
- Formularz zmiany hasła ma teraz podpowiedzi ``autocomplete``, dzięki czemu menedżery haseł (np. Bitwarden) proponują wygenerowane hasło i aktualizują zapisany login. ([#password-change-autocomplete](https://github.com/iplweb/bpp/issues/password-change-autocomplete))
- Formularz ustawiania nowego hasła po resecie ma podpowiedzi ``autocomplete="new-password"``, więc menedżery haseł (np. Bitwarden) proponują wygenerowane hasło. ([#password-reset-autocomplete](https://github.com/iplweb/bpp/issues/password-reset-autocomplete))
- Strona ustawiania nowego hasła po resecie zawiera ukryte pole z nazwą użytkownika, dzięki czemu menedżery haseł (np. Bitwarden) aktualizują właściwy zapisany login. ([#password-reset-username](https://github.com/iplweb/bpp/issues/password-reset-username))
- Dane Open Access monografii i rozdziałów (tryb dostępu, licencja, wersja tekstu, czas udostępnienia) są teraz wysyłane do PBN — wcześniej blok ``openAccess`` był pomijany dla wszystkich wydawnictw zwartych (FD#281). Rekordy wysłane do PBN przed tą poprawką nie mają tam danych OA, dopóki nie zostaną wysłane ponownie. Aby je odnaleźć: Wprowadzanie danych → Wydawnictwa zwarte, włącz wyszukiwanie DjangoQL (przełącznik przy polu wyszukiwania) i wpisz ``pbn_uid != None and openaccess_tryb_dostepu != None and openaccess_licencja != None and openaccess_wersja_tekstu != None and openaccess_czas_publikacji != None`` (rekordy już obecne w PBN, z kompletem danych OA). Aby wysłać je zbiorczo: zaznacz wszystkie wyniki („Zaznacz wszystkie …”) i wybierz akcję „Wyślij do PBN w tle” — rekordy trafią do kolejki eksportu (postęp: PBN API → Kolejka eksportu). Jednorazowo można zakolejkować do 2000 rekordów; przy większej liczbie zawęź wyniki filtrem „rok” i powtórz dla kolejnych lat. ([#pbn-oa-monografie](https://github.com/iplweb/bpp/issues/pbn-oa-monografie))
- Rozbieżności dyscyplin: lista pokazuje teraz także prace, których autor nie ma dyscypliny w danym roku (wcześniej licznik je liczył, a tabela pomijała); po wykonaniu akcji lista zachowuje filtry; eksport XLSX zawiera rok i dyscyplinę rekordu; rekord, który nie przechodzi walidacji, jest pomijany z czytelnym komunikatem zamiast błędu serwera; przy przetwarzaniu w tle link prowadzi do strony z postępem i wynikiem, dostępnej dla redaktora; poprawiono treść komunikatu o brakującej dyscyplinie, polskie nagłówki raportu źródeł i kafelek na stronie uczelni (wcześniej błąd 404); usunięto nieużywane przyciski „przypisz wszystkim”, które działały bez względu na filtry. ([#rozbieznosci-dyscyplin-poprawki](https://github.com/iplweb/bpp/issues/rozbieznosci-dyscyplin-poprawki))
- Lista najczęstszych współautorów na stronie autora: tytuł naukowy w osobnej, mniejszej linii pod nazwiskiem, a ludzik i liczba wspólnych prac wyrównane do prawej — długie tytuły nie rozbijają już wierszy. ([#wspolautorzy-uklad](https://github.com/iplweb/bpp/issues/wspolautorzy-uklad))
- Importer publikacji (krok „Źródło”) oraz uzupełnianie danych z CrossRef w module redagowania dopasowują teraz czasopismo w pierwszej kolejności po ISSN/e-ISSN (także gdy numer zapisano w drugim polu lub bez myślnika), a tytuł służy wyłącznie jako rozwiązanie zapasowe. Wcześniej np. artykuł z „Applied Sciences” (ISSN 2076-3417) trafiał do innego źródła o podobnym tytule zamiast do „Applied Sciences-Basel”, przez co importer proponował złą punktację. ([#fd451](https://github.com/iplweb/bpp/issues/fd451))
- Rekord utworzony importerem publikacji ze zgłoszenia przejmuje teraz zadeklarowane przez autora informacje o opłacie za publikację (bezkosztowość, źródła finansowania, kwota brutto) — wcześniej były gubione. ([#fd453](https://github.com/iplweb/bpp/issues/fd453))
- W panelu administracyjnym wydawnictw ciągłych i zwartych można teraz wpisać datę udostępnienia w otwartym dostępie (OpenAccess), wysyłaną do PBN jako data udostępnienia. ([#fd281-data-oa-admin](https://github.com/iplweb/bpp/issues/fd281-data-oa-admin))

### Dokumentacja

- Dokumentacja: nowa strona dla redaktorów „Duplikaty autorów i źródeł — jak je scalić” (deduplikator autorów i źródeł, przemapowanie prac i źródeł, usuwanie pustych źródeł). ([#dokumentacja-redaktor-duplikaty](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-duplikaty))
- Dodano instrukcję dla redaktorów „Impact Factor, kwartyle i punktacja źródeł — jak je uzupełnić” (eksport ISSN, import pliku z JCR, przenoszenie IF i kwartyli na prace) ze zrzutami ekranu. ([#dokumentacja-redaktor-impact-factor-i-punktacja](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-impact-factor-i-punktacja))
- Dodano instrukcję dla redaktora: import list ministerialnych (punkty i dyscypliny czasopism) z podglądem, zapisem i przeniesieniem punktów na prace. ([#dokumentacja-redaktor-import-list-ministerialnych](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-import-list-ministerialnych))
- Dokumentacja dla redaktorów: nowa strona „Import danych z POL-on i liczba N” ze zrzutami ekranu — eksport z POL-on, podgląd i zapis importu, komunikaty błędów, obliczanie liczby N i różnice względem SEDN. ([#dokumentacja-redaktor-import-polon-liczba-n](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-import-polon-liczba-n))
- Instrukcja redaktora: nowa strona „Jak dodać publikację importerem (DOI, BibTeX, PBN)” — import krok po kroku ze zrzutami ekranu i opisem typowych problemów. ([#dokumentacja-redaktor-importer-publikacji](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-importer-publikacji))
- Dodano stronę dokumentacji dla redaktorów „Liczba N — najczęstsze pytania” z przyczynami różnic między liczbą N w BPP a SEDN/POL-on. ([#dokumentacja-redaktor-liczba-n-faq](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-liczba-n-faq))
- Dokumentacja: nowa strona dla redaktorów „Metryki ewaluacyjne autorów” (przeliczanie metryk, czytanie tabeli, filtry i eksport, szczegóły autora z odpinaniem dyscyplin, statystyki). ([#dokumentacja-redaktor-metryki-ewaluacyjne](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-metryki-ewaluacyjne))
- Dokumentacja: lista kontrolna dla redaktorów na nowy rok (dyscypliny autorów i czasopism, punktacja, sloty, oświadczenia). ([#dokumentacja-redaktor-nowy-rok](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-nowy-rok))
- Nowa strona dokumentacji dla redaktorów: obsługa zgłoszeń publikacji (lista, filtry, importer, zwrot do autora, powiadomienia). ([#dokumentacja-redaktor-obsluga-zgloszen](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-obsluga-zgloszen))
- Dokumentacja: nowa strona dla redaktorów „Optymalizacja ewaluacji — wybór prac do slotów” (uruchamianie optymalizacji, czytanie wyników, eksport do Excela, odpinanie prac niewykazanych i powrót ze snapshotu). ([#dokumentacja-redaktor-optymalizacja-ewaluacji](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-optymalizacja-ewaluacji))
- Dodano stronę dokumentacji dla redaktorów o oświadczeniach autorów: polach w rekordzie, wydruku pojedynczym i masowym oraz wysyłce oświadczeń do PBN z logami. ([#dokumentacja-redaktor-oswiadczenia](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-oswiadczenia))
- Dodano przewodnik dla redaktorów „PBN: wysyłanie prac, kolejka i porównanie z BPP” ze zrzutami ekranu (autoryzacja, wysyłka pojedyncza i zbiorcza, kolejka eksportu, import, pobieranie danych, komparatory i tabela komunikatów błędów). ([#dokumentacja-redaktor-pbn-wysylka-i-synchronizacja](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-pbn-wysylka-i-synchronizacja))
- Dokumentacja: nowa strona dla redaktorów „Rozbieżności dyscyplin — jak je znaleźć i poprawić” (rozbieżności dyscyplin autorów i źródeł, akcje zbiorcze, filtry). ([#dokumentacja-redaktor-rozbieznosci-dyscyplin](https://github.com/iplweb/bpp/issues/dokumentacja-redaktor-rozbieznosci-dyscyplin))
- Instrukcja użytkownika: tabela „gdzie szukać jakich danych”, zrzuty ekranu wyszukiwania, przeglądania, strony autora i strony publikacji oraz nowa strona „Jak pobrać listę publikacji” (np. do sprawozdania). ([#dokumentacja-wyszukiwanie-zrzuty](https://github.com/iplweb/bpp/issues/dokumentacja-wyszukiwanie-zrzuty))
- Dokumentacja dla użytkowników: nowe strony ze zrzutami ekranu — „Jak zgłosić nową publikację”, „Nie mogę się zalogować”, „Gdzie sprawdzić punkty i sloty” oraz przewodnik „Raporty krok po kroku” dla osób przygotowujących zestawienia. Strona „Raporty i rankingi” opisuje aktualne zasady rankingu autorów. ([#dokumentacja-zgloszenie-logowanie-raporty](https://github.com/iplweb/bpp/issues/dokumentacja-zgloszenie-logowanie-raporty))
- Dokumentacja importera publikacji opisuje wszystkich dostawców danych (CrossRef, PBN, BibTeX z importem wielu prac, DSpace, pozostałe strony WWW), kroki „Punktacja” i „Sprawdź w PBN” oraz powiązanie ze zgłoszeniami publikacji. ([#importer-dostawcy](https://github.com/iplweb/bpp/issues/importer-dostawcy))
- Instrukcja „Mój profil autora” ma zrzuty ekranu z oznaczeniami i opisuje nowe menu „konto” (dawniej „wyloguj”); zrzuty do dokumentacji generuje skrypt ``bin/docs-screenshots.py`` według reguł z „Zrzuty ekranu do dokumentacji”. ([#zrzuty-ekranu-dokumentacji](https://github.com/iplweb/bpp/issues/zrzuty-ekranu-dokumentacji))

### Usprawnienie

- Generator danych demo zapisuje fałszywy plik POL-on („Rozszerzone zestawienie pracowników podmiotu”) dla uczelni demo — opcja ``--polon-plik`` w ``create_demo_data`` albo osobne polecenie ``generuj_plik_polon_demo`` na istniejącej bazie demo; po imporcie dla lat 2022–2025 liczba N wychodzi ≥ 12 w trzech dyscyplinach i < 12 w czwartej. ([#demo-plik-polon](https://github.com/iplweb/bpp/issues/demo-plik-polon))
- Demon ``denorm-queue`` zgłasza do Rollbara przedłużającą się niedostępność bazy danych (po 15 minutach, potem co 30 minut); krótkie restarty bazy są tylko ostrzeżeniem w logu. Wymaga ``django-denorm-iplweb`` w wersji z obsługą okresu karencji. ([#denorm-queue-rollbar](https://github.com/iplweb/bpp/issues/denorm-queue-rollbar))
- Strony jednostki i źródła: wybór lat jako zakres „od–do” (jak na stronie autora), wykresy publikacji, punktów i IF w latach z klikalnymi latami; na stronie jednostki typy publikacji jako przełączniki. ([#jednostka-zrodlo-lata-wykresy](https://github.com/iplweb/bpp/issues/jednostka-zrodlo-lata-wykresy))
- Wyszukiwanie z wybranymi latami: kolejne lata i stykające się zakresy są łączone w jedno pole „Zakres lat” (np. 2020 + 2021 + 2022–2025 → 2020–2025). ([#kompresja-lat-wyszukiwanie](https://github.com/iplweb/bpp/issues/kompresja-lat-wyszukiwanie))
- ``make prepare-developer-machine`` instaluje skanery bezpieczeństwa: ``trufflehog`` (hook pre-commit) oraz ``grype``, ``osv-scanner``, ``trivy`` i ``jq`` (``bin/scan-deps.sh``); na Linuksie z GitHub Releases z weryfikacją SHA-256, na macOS z Homebrew. ([#prepare-dev-security-tools](https://github.com/iplweb/bpp/issues/prepare-dev-security-tools))
- Nowe przeglądanie wydawców: indeks A–Z (kafel na stronie głównej i pozycja w menu „przeglądaj”) oraz strona wydawcy z wykresami w latach, wyszukiwarką z wyborem zakresu lat, poziomami wydawcy i aliasami; w wyszukiwarce nowe pole „Wydawca” (obejmuje prace zapisane pod aliasami). ([#przegladanie-wydawcow](https://github.com/iplweb/bpp/issues/przegladanie-wydawcow))
- Strony źródła i wydawcy pokazują najczęściej publikujących autorów (klik w nazwisko wyszukuje ich prace w tym źródle / u tego wydawcy) oraz jednostki z największą liczbą prac; nagłówek wydawcy ma znaczek aktualnego poziomu z wykazu, a formularze wyszukiwania na stronach źródła, wydawcy i jednostki mają ten sam wygląd co wyszukiwarka autora (typy publikacji jako przełączniki, zwijana lista byłych pracowników). ([#sekcje-zrodla-wydawcy](https://github.com/iplweb/bpp/issues/sekcje-zrodla-wydawcy))
- Strona wydawcy ma czytelny adres ze slugiem nazwy (``/bpp/wydawca/<slug>/``); stare adresy po numerze (``/bpp/wydawca/<id>/``) oraz adresy aliasów przekierowują na nią na stałe (301). ([#slug-wydawcy](https://github.com/iplweb/bpp/issues/slug-wydawcy))
- Strona wydawcy rozdziela książki i rozdziały: liczniki w nagłówku, przyciski „Pokaż książki” / „Pokaż rozdziały”, osobne wykresy w latach i filtr rodzaju w wyszukiwarce. ([#wydawca-ksiazki-rozdzialy](https://github.com/iplweb/bpp/issues/wydawca-ksiazki-rozdzialy))
- Strona źródła pokazuje na wykresach punktację MNiSW i Impact Factor samego czasopisma w latach zamiast sum punktów jego prac, a wszystkie wykresy „w latach” wyświetlają punkty i liczby prac jako liczby całkowite, a IF z dwoma miejscami po przecinku. ([#wykresy-punktacja-zrodla](https://github.com/iplweb/bpp/issues/wykresy-punktacja-zrodla))
- Wyszukiwarka prac na stronie autora: lata zaznacza się jako zakres „od–do” (klik w pierwszy i ostatni rok, z podglądem pod kursorem); pojedyncze lata dodaje się lub odznacza z wciśniętym Ctrl (⌘ na Macu). ([#zakres-lat-autor](https://github.com/iplweb/bpp/issues/zakres-lat-autor))
- Wyszukiwarka prac na stronie autora: zaznaczony ciągły zakres lat trafia do formularza wyszukiwania jako jedno pole „Zakres lat” (np. 2020–2024) zamiast listy pojedynczych lat. ([#zakres-lat-autor-multiseek](https://github.com/iplweb/bpp/issues/zakres-lat-autor-multiseek))
- Podbito django-denorm-iplweb do 1.16.0: restart lub krótka niedostępność bazy danych nie generuje już błędów w zadaniach denorm, a demon ``denorm_queue`` zgłasza do Rollbara dopiero niedostępność dłuższą niż 15 minut (potem co 30 minut). ([#denorm-1-16](https://github.com/iplweb/bpp/issues/denorm-1-16))
- Minimalna wersja Pythona podniesiona do 3.11.5 (produkcja i CI nadal na 3.12); podbito ``soupsieve`` do 4.1 i ``opentelemetry-api`` do 1.45.2, co zamyka 4 podatności zgłaszane przez pip-audit. ([#python-3-11-5-soupsieve](https://github.com/iplweb/bpp/issues/python-3-11-5-soupsieve))
- Obrazy Docker (produkcja, test-runner) i CI przeszły z Pythona 3.12 na 3.14. ([#python-3-14-obrazy](https://github.com/iplweb/bpp/issues/python-3-14-obrazy))


## bpp 202611.1407 (2026-11-09)

### Naprawione

- Strona autora: kafelki podsumowania dorobku nie rozjeżdżają się już w Firefoksie pod Linuksem, przycisk „Pokaż wszystkie prace” przewija do sekcji „Wyszukaj publikacje autora”, a sam formularz wyszukiwania ma czytelniejszy układ (typy i lata jako przełączniki, jednostki w kolumnach, tytuł i przycisk w jednym rzędzie). ([#autor-wyszukiwarka-uklad](https://github.com/iplweb/bpp/issues/autor-wyszukiwarka-uklad))
- Komunikat na liście autorów publikacji (bez wybranego rekordu) wskazuje właściwy przycisk „Autorzy" zamiast nieistniejącego „Edytuj autorów". ([#komunikat-przycisk-autorzy](https://github.com/iplweb/bpp/issues/komunikat-przycisk-autorzy))
- Szybszy raport slotów — ewaluacja oraz raport upoważnień PBN (HTML i eksport XLSX): licencja OpenAccess, identyfikator z systemu kadrowego, afiliowana jednostka i funkcja autora nie są już doczytywane osobnym zapytaniem dla każdego wiersza. ([#raport-ewaluacji-n-plus-jeden](https://github.com/iplweb/bpp/issues/raport-ewaluacji-n-plus-jeden))
- API (/api/v1/patent/, /api/v1/praca_doktorska/, /api/v1/praca_habilitacyjna/) i strony rekordów nie zwracają już błędu 500, gdy w słowniku brakuje stałego wpisu (charakter formalny PAT/D/H, język „polski", typ odpowiedzialności „aut.") — pole jest wtedy puste, a brak trafia do logu jako ostrzeżenie. ([#slowniki-stale-bez-500](https://github.com/iplweb/bpp/issues/slowniki-stale-bez-500))
- Naprawiono wyciek połączeń z bazą danych w serwerze aplikacji (ASGI).
  Część kodu wykonywanego poza wątkiem żądania — m.in. strony błędów
  404/500 oraz middleware ``easyaudit`` — otwierała połączenia, których
  nikt nie zamykał; wisiały jako bezczynne aż do restartu procesu
  i przy większym ruchu zapychały pulę ``pgbouncer``, co kończyło się
  błędami „server closed the connection unexpectedly”. Usunięto
  przestarzałą globalną podmianę ``sync_to_async``
  (``thread_sensitive=False``), a połączenia otwarte w wątkach puli
  pętli ASGI są teraz zamykane po każdym zadaniu.

### Usprawnienie

- Szybszy start serwera aplikacji i workerów Celery (ok. 1,7 s → 1,2 s): ciężkie biblioteki (OR-Tools, pandas, WeasyPrint, xhtml2pdf, idutils) są ładowane dopiero przy pierwszym użyciu, a nie przy każdym starcie procesu. ([#leniwe-importy-start](https://github.com/iplweb/bpp/issues/leniwe-importy-start))
- ``make tests-only-playwright`` nie instaluje już przeglądarek przy każdym uruchomieniu (wcześniej wywoływało ``sudo apt``), tylko sprawdza ich obecność; liczbę workerów poza CI liczy z wolnego RAM-u według osobnego profilu pamięci Playwrighta (``make xdist-measure-playwright``) i uruchamia testy pod limitem pamięci, żeby nie zamrozić laptopa. ([#playwright-workers-ram](https://github.com/iplweb/bpp/issues/playwright-workers-ram))
- Liczbę workerów xdist w ``make tests-*`` poza CI liczy teraz plugin ``pytest-xdist-memory``: mierzy pamięć workerów przy każdym przebiegu (z Chromium, Daphne i kontenerem PG) i dobiera ``-n auto`` do wolnego RAM-u; ``bin/xdist_workers.py`` i targety ``xdist-measure``/``xdist-calc`` usunięto. ([#xdist-memory-plugin](https://github.com/iplweb/bpp/issues/xdist-memory-plugin))


## bpp 202611.1406 (2026-11-08)

### Naprawione

- Zapis uczelni, jednostki lub opublikowanego artykułu natychmiast odświeża stronę główną wraz z jej górnym paskiem — wcześniej unieważnianie cache'u strony głównej nie działało i zmiany (np. przełączniki widoczności menu) pojawiały się dopiero po godzinie. Cache górnego paska jest też czyszczony dla wszystkich domen, nie tylko domeny przypiętej do uczelni. ([#inwalidacja-strony-glownej](https://github.com/iplweb/bpp/issues/inwalidacja-strony-glownej))
- Kreator pierwszego uruchomienia pokazuje błędy formularza (np. za słabe hasło administratora) w zbiorczej ramce na górze strony, nad sekcją „Informacja", z linkami do błędnych pól; po wysłaniu formularza z błędami strona przewija się do tej ramki. ([#kreator-bledy-na-gorze](https://github.com/iplweb/bpp/issues/kreator-bledy-na-gorze))
- Menu wielokolumnowe w górnym pasku (np. „ewaluacja", „PBN", „operacje") dopasowują szerokość do treści: menu, w którym widoczna jest tylko jedna pozycja albo jedna kolumna, otwiera się jako wąskie menu jednokolumnowe, a puste kolumny są ukrywane. ([#top-menu-szerokosc-kolumn](https://github.com/iplweb/bpp/issues/top-menu-szerokosc-kolumn))
- Aktualizacja Django do 5.2.19 (poprawki bezpieczeństwa). ([#django-5-2-19](https://github.com/iplweb/bpp/issues/django-5-2-19))
- Aktualizacja oauthlib do 4.0.1 (poprawka bezpieczeństwa GHSA-3jp2-3mrg-2vxc / CVE-2026-49272). ([#oauthlib-4-0-1](https://github.com/iplweb/bpp/issues/oauthlib-4-0-1))

### Usprawnienie

- Podstrona autora: kliknięcie słupka (lub punktu) na wykresach w latach otwiera wyszukiwarkę z pracami autora z danego roku — z wykresów punktów i IF w formacie tabeli (gdy użytkownik ma go do wyboru); kliknięcie nazwiska współautora pokazuje ich wspólne prace, a ikonka ludzika obok prowadzi na stronę współautora; statystyki wg charakteru powyżej 8 pozycji zwijają się pod „Rozwiń”. Do eksportu publikacji (BibTeX, RIS) doszedł plik XLSX z punktacją (IF, PK, dyscyplina, sumy w latach; PKdAut i sloty — gdy uczelnia pokazuje raport slotów autora). ([#autor-klikalne-wykresy-wspolautorzy](https://github.com/iplweb/bpp/issues/autor-klikalne-wykresy-wspolautorzy))
- Testy: okresowe sprzątanie GC przeniesione z `src/conftest.py` do pluginu pytest-gc-steward (konfiguracja w `pytest.ini`); `--gc-report` pokazuje, z czego składają się śmieci zbierane przez GC. ([#pytest-gc-steward](https://github.com/iplweb/bpp/issues/pytest-gc-steward))
- Testy: okresowe sprzątanie GC (worker xdist nie puchnie już do ~1,8 GB), a `make tests-without-playwright` poza CI dobiera liczbę workerów do wolnego RAM-u i uruchamia testy z limitem pamięci. ([#testy-gc-xdist-ram](https://github.com/iplweb/bpp/issues/testy-gc-xdist-ram))


## bpp 202611.1405 (2026-11-05)

### Naprawione

- `make prepare-developer-machine` instaluje teraz `pandoc` (apt, dnf, pacman i brew), potrzebny do eksportu DOCX; wcześniej trzeba było doinstalować go ręcznie. ([#prepare-developer-machine-pandoc](https://github.com/iplweb/bpp/issues/prepare-developer-machine-pandoc))
- Podbito ``cssselect2`` do 0.10 — znikają ostrzeżenia WeasyPrint „Invalid or unsupported selector, '::note-call'” (oraz ``::note-marker``, ``::note-callback``) wypisywane przy starcie każdego polecenia ``manage.py``. ([#cssselect2-note-call](https://github.com/iplweb/bpp/issues/cssselect2-note-call))


## bpp 202611.1404 (2026-11-04)

### Usprawnienie

- Pole „Pokazuj” autora zastąpiono osobnymi ustawieniami widoczności:
  na stronie jednostki, w rankingu, w wyszukiwaniu globalnym, w indeksie
  autorów, w API oraz „Pokazuj stronę autora”. Dotychczasowe ukrycie
  autora przechodzi na stronę jednostki, ranking, indeks i API.

  Strona autora jest dostępna niezależnie od pozostałych ustawień — dzięki
  temu linki do współautorów z opisów prac nie kończą się już błędem 404.
  Stronę autora można schować dopiero po wyłączeniu jego widoczności
  w wyszukiwaniu i w indeksie; nazwisko takiego autora nie jest wtedy
  nigdzie linkowane. W API autor ukryty widoczny jest jako „dane ukryte”.
- Redakcja oglądająca stronę autora z wyłączonym „Pokazuj stronę autora”
  widzi wyraźny komunikat, że strona jest ukryta i pozostali użytkownicy
  (także zalogowani bez uprawnień redakcyjnych) dostają błąd 404.


## bpp 202610.1403 (2026-11-03)

### Naprawione

- Pole wyszukiwania DjangoQL w adminie (np. lista zgłoszeń publikacji) nie jest już nienaturalnie niskie — ma tę samą wysokość co zwykłe pole wyszukiwania Grappelli. ([#admin-djangoql-wysokosc-pola](https://github.com/iplweb/bpp/issues/admin-djangoql-wysokosc-pola))
- Dwukolumnowe menu w adminie nie skacze już do jednej długiej kolumny po zjechaniu z niego kursorem i nie mruga przy wyjeździe przez dolną krawędź. Wszystkie rozwijane menu admina zanikają szybciej i w trakcie zanikania nie reagują już na kursor — powrót myszą w miejsce znikającego menu nie wywołuje go ponownie „znikąd". ([#admin-menu-dwukolumnowe-mruganie](https://github.com/iplweb/bpp/issues/admin-menu-dwukolumnowe-mruganie))
- Eksport prac autora do BibTeX/RIS (synchroniczny i w tle) nie zawiera prac o statusach korekty ukrytych na stronach publicznych także wtedy, gdy zleca go redaktor (plik wychodzi poza stronę) oraz gdy nie da się ustalić uczelni. ([#eksport-autora-widocznosc](https://github.com/iplweb/bpp/issues/eksport-autora-widocznosc))
- Na stronie raportu w panelu administracyjnym nie wyświetla się już angielski komentarz techniczny nad przyciskiem „Klonuj” (django-flexible-reports 0.5.1). ([#flexible-reports-komentarz-klonuj](https://github.com/iplweb/bpp/issues/flexible-reports-komentarz-klonuj))
- Hasło nie może już składać się głównie z własnych danych konta — imienia, nazwiska, loginu i adresu e-mail, także przestawionych i z dopiskami (np. „przykladowska-zofia” albo „ZofiaPrzykladowska1990” dla Zofii Przykładowskiej); wcześniej takie hasła przechodziły, bo walidator Django porównywał hasło z każdym polem osobno. ([#haslo-dane-konta](https://github.com/iplweb/bpp/issues/haslo-dane-konta))
- Historia zmian w adminie: gdy rekord ma tylko wpisy sprzed włączenia
  wersjonowania, nad nimi nie pojawia się już mylący komunikat „Ten obiekt nie
  posiada historii zmian” ani zachęta do wyboru daty z pustej listy wersji. ([#historia-komunikat-starej-historii](https://github.com/iplweb/bpp/issues/historia-komunikat-starej-historii))
- Importer publikacji: przyciski „Spróbuj ponownie” i „Wróć do początku” w oknie błędu są teraz wyrównane w jednej linii. ([#importer-task-error-przyciski](https://github.com/iplweb/bpp/issues/importer-task-error-przyciski))
- W module redagowania zamiana miejscami dwóch wierszy tej samej osoby na liście autorów (np. jako autora i redaktora) nie kończy się już fałszywym błędem „Istnieje już instancja modelu…”, a powtórzona pozycja autora daje czytelny komunikat zamiast błędu serwera — dotyczy wydawnictw ciągłych, zwartych i patentów. ([#kolejnosc-autorow-inline](https://github.com/iplweb/bpp/issues/kolejnosc-autorow-inline))
- Przyciski „PBN" / „Zobacz w PBN" / „PI" nad formularzem edycji w module redagowania (wydawnictwa ciągłe i zwarte, autorzy, źródła, kopie danych PBN) oraz linki do PBN w deduplikatorze autorów, przemapowaniu źródeł, komparatorze i importerze publikacji nie prowadzą już do adresu „None" w instalacjach z więcej niż jedną uczelnią — link powstaje dla uczelni z adresu strony. Test pilnuje, by żaden szablon nie wołał tych linków bez uczelni. ([#link-do-pbn-admin-none](https://github.com/iplweb/bpp/issues/link-do-pbn-admin-none))
- Strona ``/mcp/`` podaje poprawną instrukcję podłączenia ChatGPT (Ustawienia →
  Wtyczki → Dodaj → Serwer MCP, transport Streamable HTTP, potem
  „Uwierzytelnij”) bez włączania trybu deweloperskiego i sugeruje pracę
  z konektorem w trybie Work; ChatGPT może się logować przez adres ``/mcp/auth``. ([#mcp-chatgpt-wtyczki](https://github.com/iplweb/bpp/issues/mcp-chatgpt-wtyczki))
- Linki do PBN w eksporcie duplikatów źródeł, na stronie wpisu kolejki eksportu PBN oraz w modalu wyboru autora w importerze publikacji powstają teraz z adresu PBN skonfigurowanego dla uczelni, a nie z wpisanego na sztywno adresu produkcyjnego. W instalacji z kilkoma uczelniami prowadziły wcześniej do cudzego systemu, a link do źródła dodatkowo trafiał pod nieistniejącą już ścieżkę. Test pilnuje, by adres PBN nie wracał do kodu ani do szablonów jako wpisany na sztywno. ([#pbn-url-z-konfiguracji-uczelni](https://github.com/iplweb/bpp/issues/pbn-url-z-konfiguracji-uczelni))
- Strona autora: wykres „Punkty MNiSW w latach” nie jest rysowany, gdy w
  pokazywanych latach są same zera (tak jak już działo się z Impact Factor);
  w „Statystykach wg charakteru” przy jednym charakterze formalnym nie ma
  wiersza „Razem”; w edytorze wyróżnionych prac numery pozycji nie wychodzą
  poza lewą krawędź panelu. ([#profil-autora-wykresy-zera](https://github.com/iplweb/bpp/issues/profil-autora-wykresy-zera))
- Wzmocniono ochronę danych osobowych w REST API: e-mail, data urodzenia i poprzednie nazwiska autorów, autorzy ukryci, ich powiązania z jednostkami oraz adnotacje nagród są widoczne wyłącznie dla redaktorów (grupa „wprowadzanie danych”) i superużytkowników — pozostali zalogowani widzą to samo co anonim. ([#sec-api-dane-osobowe](https://github.com/iplweb/bpp/issues/sec-api-dane-osobowe))
- Wzmocniono kontrolę widoczności nagród w REST API: nagrody przypięte do rekordów lub autorów niewidocznych w API są dostępne wyłącznie dla redakcji. ([#sec-api-nagrody-widocznosc](https://github.com/iplweb/bpp/issues/sec-api-nagrody-widocznosc))
- Wzmocniono zabezpieczenia wyszukiwarki DjangoQL w panelu administracyjnym: schemat zapytań nie udostępnia już modeli uwierzytelniania ani pól z poświadczeniami, użytkownika (np. ``utworzyl``) da się filtrować tylko po loginie, imieniu i nazwisku, a wszystkie adminy z tą wyszukiwarką korzystają ze wspólnego schematu BPP. ([#sec-djangoql-sekrety](https://github.com/iplweb/bpp/issues/sec-djangoql-sekrety))
- Wzmocniono zabezpieczenia w kilku miejscach: trasy testowe stron błędów są dostępne tylko dla superużytkownika, reset hasła ma dodatkowy limit per adres e-mail i nie informuje o istnieniu konta, rozszerzono maskowanie sekretów w raportach Rollbara, poprawiono uprawnienia modułu dwudyscyplinowców i podglądu kolejki denorm, uzupełniono escapowanie w kilku szablonach, odpięto nieużywane trasy zakładek menu admina oraz dodano nagłówek Content-Security-Policy w trybie raportowania. ([#sec-drobne-hardening](https://github.com/iplweb/bpp/issues/sec-drobne-hardening))
- Wzmocniono zabezpieczenia endpointu listy kolekcji DSpace w panelu administracyjnym oraz akcji wysyłki do DSpace (wymagane uprawnienia i zakres dostępnych uczelni). Akcje wysyłki do DSpace i lista kolekcji DSpace są dostępne wyłącznie dla superużytkownika oraz członków nowej grupy uprawnień „eksport do DSpace”, którą superużytkownik nadaje ręcznie. ([#sec-dspace-admin-endpoint](https://github.com/iplweb/bpp/issues/sec-dspace-admin-endpoint))
- Wzmocniono zabezpieczenia eksportów do arkuszy (XLSX/CSV): wartości tekstowe zaczynające się od znaków interpretowanych przez arkusz kalkulacyjny jako formuła są zapisywane jako zwykły tekst. ([#sec-eksport-formuly](https://github.com/iplweb/bpp/issues/sec-eksport-formuly))
- Wzmocniono zabezpieczenia wyświetlania komunikatów systemowych: treść komunikatów jest escapowana, a HTML renderowany jest tylko dla komunikatów jawnie oznaczonych jako bezpieczne. ([#sec-escapowanie-komunikatow](https://github.com/iplweb/bpp/issues/sec-escapowanie-komunikatow))
- Wzmocniono kontrolę uprawnień w podpowiedziach pól powiązanych w panelu administracyjnym (lookupy grappelli) — dostępne są wyłącznie modele, do których użytkownik ma uprawnienie podglądu, a filtry ograniczono do prostych warunków na polach danego modelu. ([#sec-grappelli-lookup](https://github.com/iplweb/bpp/issues/sec-grappelli-lookup))
- Wzmocniono zabezpieczenia importera publikacji: dane z adresów WWW, DSpace i Omega-PSIR są pobierane wyłącznie przez HTTPS na porcie 443 (adresy „http://” są automatycznie zamieniane na „https://”). ([#sec-importer-tylko-https](https://github.com/iplweb/bpp/issues/sec-importer-tylko-https))
- Wzmocniono zabezpieczenia importów plików (XLSX/XLS/CSV): wszystkie importery sprawdzają przed przetwarzaniem limit rozmiaru pliku oraz rozmiar po dekompresji i zgłaszają czytelny komunikat o odrzuceniu pliku. ([#sec-limity-importow](https://github.com/iplweb/bpp/issues/sec-limity-importow))
- Wzmocniono zabezpieczenia logowania przez Microsoft (Office 365): przy ustawionym konkretnym katalogu Entra ID (``MICROSOFT_AUTH_TENANT_ID``) weryfikowane są claimy ``iss``/``tid`` tokenu; bez konkretnego katalogu (pusty, ``common``, ``organizations``, ``consumers``) serwer startuje, ale zgłaszane jest ostrzeżenie ``bpp.W201`` i komunikat dla superusera po zalogowaniu, a logować mogą się wyłącznie konta Microsoft już powiązane z kontem BPP (bez zakładania nowych kont i wiązania po e-mailu, chyba że ``MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING=True``); nowe konto Microsoft nie jest automatycznie wiązane po adresie e-mail z istniejącym kontem administracyjnym lub posiadającym hasło lokalne (chyba że ``MICROSOFT_AUTH_LINK_BY_EMAIL=True``). ([#sec-microsoft-tenant](https://github.com/iplweb/bpp/issues/sec-microsoft-tenant))
- Wzmocniono zabezpieczenia serwera OAuth/MCP: token dostępu jest przyjmowany wyłącznie w nagłówku ``Authorization`` (nie w adresie URL), PKCE wymaga metody S256, ekran zgody pokazuje host adresu przekierowania, a dynamiczna rejestracja klientów ogranicza liczbę i długość ``redirect_uris``. ([#sec-oauth-hardening](https://github.com/iplweb/bpp/issues/sec-oauth-hardening))
- Wzmocniono zabezpieczenia podpowiedzi wydawnictwa nadrzędnego z PBN: dostęp tylko dla redakcji, sprawdzanie uprawnień przy pobieraniu z PBN oraz limit liczby zapytań na użytkownika. ([#sec-pbn-autocomplete-auth](https://github.com/iplweb/bpp/issues/sec-pbn-autocomplete-auth))
- Wzmocniono zabezpieczenia autoryzacji w PBN API: powrót z PBN jest akceptowany tylko wtedy, gdy autoryzację rozpoczęto z poziomu BPP w tej samej sesji użytkownika w ciągu ostatnich 10 minut. ([#sec-pbn-callback-state](https://github.com/iplweb/bpp/issues/sec-pbn-callback-state))
- Wzmocniono zabezpieczenia podglądu szablonu opisu bibliograficznego w adminie: wymaga on uprawnienia do edycji szablonów, przyjmuje treść tylko metodą POST z tokenem CSRF, a wynik jest sanityzowany. ([#sec-podglad-szablonu](https://github.com/iplweb/bpp/issues/sec-podglad-szablonu))
- Wzmocniono kontrolę widoczności w grafie powiązań autora: autorzy ukryci są dostępni tylko dla redaktorów, a prace o ukrytych statusach korekty nie wchodzą do metryk, listy źródeł i powiązań liczonych z filtrem. ([#sec-powiazania-widocznosc](https://github.com/iplweb/bpp/issues/sec-powiazania-widocznosc))
- Wzmocniono zabezpieczenia profilu autora i eksportu BibTeX/RIS: respektowanie ukrytych statusów korekty i ukrytych autorów, bramka sekcji slotów zgodna z raportem slotów, limit żądań eksportu, walidacja rozdzielczości zdjęcia oraz wybranych publikacji w panelu administracyjnym. ([#sec-profil-autora](https://github.com/iplweb/bpp/issues/sec-profil-autora))
- Wzmocniono zabezpieczenia rankingu autorów: ustawienie „Pokazuj ranking autorów” jest teraz egzekwowane po stronie serwera także dla formularza, wyników i eksportu raportu, nie tylko w menu. ([#sec-ranking-widocznosc](https://github.com/iplweb/bpp/issues/sec-ranking-widocznosc))
- Wzmocniono zabezpieczenia pól HTML (szczegóły i informacje rekordów, opis jednostki, teksty uczelni na stronie głównej i w deklaracji dostępności) — treść jest czyszczona przy każdym zapisie oraz przy wyświetlaniu. ([#sec-sanityzacja-pol-html](https://github.com/iplweb/bpp/issues/sec-sanityzacja-pol-html))
- Nadawanie statusu superużytkownika oraz edycja i usuwanie kont superużytkowników w panelu administracyjnym są dostępne wyłącznie dla superużytkowników; pozostali administratorzy mogą nadawać tylko uprawnienia, które sami posiadają. ([#sec-superuser-tylko-dla-superuserow](https://github.com/iplweb/bpp/issues/sec-superuser-tylko-dla-superuserow))
- Wzmocniono zabezpieczenia: dodano ostrzeżenie systemowe (`manage.py check --database default`) wskazujące aktywne konta z dostępem do panelu administracyjnego bez przypisanych uczelni w instalacjach z więcej niż jedną uczelnią. Superużytkownik po zalogowaniu dostaje komunikat z liczbą takich kont i linkiem do listy użytkowników przefiltrowanej filtrem „dostęp do uczelni: brak przypisania”. ([#sec-tenant-system-check](https://github.com/iplweb/bpp/issues/sec-tenant-system-check))
- Wzmocniono zabezpieczenia: usunięto nieużywane pomocnicze trasy django-tinymce (`/tinymce/…`); edytor TinyMCE w panelu administracyjnym działa bez zmian. ([#sec-tinymce-trasy](https://github.com/iplweb/bpp/issues/sec-tinymce-trasy))
- Wzmocniono zabezpieczenia konfiguracji integracji uczelni (PBN, DSpace, ORCID, Clarivate): sekcje „PBN API”, „Clarivate Analytics API”, „ORCID” i „DSpace” w edycji uczelni (łącznie z zawartymi w nich przełącznikami) oraz przywracanie wersji uczelni z historii są dostępne wyłącznie dla superużytkownika, a nie dla pozostałych ról (np. grupy „struktura”); hasła i tokeny nie są wyświetlane w formularzu (puste pole zachowuje dotychczasową wartość), a nowo wpisywane adresy API PBN i DSpace muszą używać https i wskazywać na publicznie dostępny serwer. ([#sec-uczelnia-integracje](https://github.com/iplweb/bpp/issues/sec-uczelnia-integracje))
- Wzmocniono zabezpieczenia adresów WWW publikacji i deklaracji dostępności (dozwolone tylko adresy http/https w linkach) oraz walidację plików logo SVG i favicony wgrywanych w ustawieniach uczelni. ([#sec-url-schemat-logo](https://github.com/iplweb/bpp/issues/sec-url-schemat-logo))
- Włączono walidację siły haseł zgodnie z NIST SP 800-63B: odrzucane są hasła z listy słabych haseł — powtórzenia jednego znaku, hasła o mniej niż 5 różnych znakach, proste sekwencje (np. 12345…, abcde…, qwerty…), hasła zawierające słowa związane z serwisem (nazwa systemu, nazwa lub skrót uczelni, domena, słowa z `DJANGO_BPP_PASSWORD_CONTEXT_WORDS`) hasła łatwe do odgadnięcia według oceny zxcvbn liczonej lokalnie na serwerze (próg `DJANGO_BPP_PASSWORD_MIN_ZXCVBN_SCORE`, domyślnie 3) oraz hasła znane z wycieków (Have I Been Pwned, wyłącznik `DJANGO_BPP_PASSWORD_CHECK_PWNED`). Obowiązuje także w kreatorze pierwszego uruchomienia. ([#sec-walidatory-hasel](https://github.com/iplweb/bpp/issues/sec-walidatory-hasel))
- Wzmocniono kontrolę widoczności w publicznych widokach (BibTeX rekordu, strona autora, przeglądanie po latach, strona główna, podpowiedzi autocomplete) oraz dostępu do zapisanych formularzy wyszukiwania — rekordy o ukrytych statusach korekty, ukryci autorzy i cudze prywatne formularze nie są już dostępne dla osób bez uprawnień. ([#sec-widocznosc-ukrytych](https://github.com/iplweb/bpp/issues/sec-widocznosc-ukrytych))
- Wzmocniono zabezpieczenia formularza zgłaszania publikacji: limit liczby zgłoszeń na godzinę (osobny dla niezalogowanych per IP i dla zalogowanych per konto), łączny limit rozmiaru załączników, oczyszczanie tematu powiadomienia e-mail oraz blokada startu produkcji z włączoną CAPTCHA i kluczem-placeholderem. ([#sec-zglos-limity](https://github.com/iplweb/bpp/issues/sec-zglos-limity))
- Formularz zmiany hasła nie rozciąga się już na całą szerokość okna, a nad nim nie pojawia się nieprawdziwa informacja o wylogowaniu po zmianie hasła (sesja pozostaje aktywna, użytkownik widzi potwierdzenie zmiany). ([#zmiana-hasla-szerokosc](https://github.com/iplweb/bpp/issues/zmiana-hasla-szerokosc))
- Podbito autobahn do 26.10.1: zamyka CVE-2026-77528 bez wciągania numpy do każdego procesu (leniwy import flatbuffers, crossbario/autobahn-python#1983); zdjęto wyjątek z whitelisty pip-audit. ([#autobahn-26-10-1](https://github.com/iplweb/bpp/issues/autobahn-26-10-1))
- Powiadomienia WebSocket wysyłane z kontekstu asynchronicznego (ASGI) nie
  przewracają się już o błąd ``asyncio.run() cannot be called from a running
  event loop``. Przyczyna była w pakiecie ``django-channels-broadcast``, który
  łatał asyncio globalnie dla całego procesu; poprawka weszła w jego wersji
  0.3.1 i BPP jej teraz wymaga. ([#channels-broadcast-0-3-1](https://github.com/iplweb/bpp/issues/channels-broadcast-0-3-1))
- Zaktualizowano biblioteki, od których zależy BPP, zamykając 30 znanych
  podatności bezpieczeństwa: ``pyjwt`` (13), ``pypdf`` (8), ``urllib3`` (3),
  ``anyio`` (2), ``soupsieve`` (2) i ``oauthlib`` (1). Dla ``oauthlib``
  oznaczało to przejście na nową wersję główną — zgodność warstwy OAuth
  (logowanie do serwera MCP, integracja Microsoft) została sprawdzona testami. ([#cve-bump-2026-10](https://github.com/iplweb/bpp/issues/cve-bump-2026-10))
- Zaktualizowano zależności z poprawkami bezpieczeństwa (48 podatności): Pillow 13.0, djangorestframework 3.18.2, pypdf 6.21, certifi 2026.10.19, opentelemetry-api 1.45.1. ([#deps-audit-2026-10-22](https://github.com/iplweb/bpp/issues/deps-audit-2026-10-22))
- Zaktualizowano zależności z poprawkami bezpieczeństwa (8 podatności): Twisted 26.10.0rc1 (poprawki są na razie tylko w wersji kandydującej), brotli 1.2.1, setuptools 84.2.1. ([#deps-audit-2026-10-24](https://github.com/iplweb/bpp/issues/deps-audit-2026-10-24))
- Zaktualizowano zależności z poprawkami bezpieczeństwa zgłoszonymi przez Dependabota: brotlicffi 1.2.1.0, werkzeug 3.1.9 (narzędzia testowe), js-yaml 4.3.2 i vitest 4.1.12 (narzędzia deweloperskie). ([#deps-dependabot-2026-10-24](https://github.com/iplweb/bpp/issues/deps-dependabot-2026-10-24))
- Zaktualizowano bibliotekę wykresów plotly.js z 2.x do 4.x (#883), co usuwa krytyczną podatność XSS w zależności ``maplibre-gl``. Wykresy w panelu administracyjnym oraz w metrykach i porównaniu dyscyplin ewaluacji przepisano na nowy format tytułów osi; z paska narzędzi wykresów wyłączono przycisk wysyłania danych do chmury Plotly. ([#gh883-plotly-4](https://github.com/iplweb/bpp/issues/gh883-plotly-4))
- Obrazy Dockera i CI budują frontend na Node.js 24 LTS zamiast 20 (EOL) — plotly.js 4 wymaga Node.js 22 lub nowszego, przez co po #885 nie budował się obraz testowy ani testy JS. ([#node-24](https://github.com/iplweb/bpp/issues/node-24))
- Zapis rekordu w module redagowania, w którym ten sam autor z tym samym typem odpowiedzialności został wpisany w dwóch wierszach (np. dwa nowe wiersze albo istniejący wiersz zmieniony na autora z nowego wiersza), kończył się błędem serwera. Teraz formularz pokazuje komunikat „Ten autor z tym typem odpowiedzialności jest już przypisany do rekordu.” — dotyczy wydawnictw ciągłych, zwartych i patentów. ([#rollbar-5321-duplikat-autora](https://github.com/iplweb/bpp/issues/rollbar-5321-duplikat-autora))
- Pobieranie rekordu z PBN po UID w polach autouzupełniania (publikacje, autorzy, źródła, wydawcy) pokazuje teraz czytelny komunikat, gdy w PBN nie ma rekordu o podanym UID albo PBN zwróci błąd HTTP, zamiast surowego błędu i zgłoszenia w Rollbarze. ([#rollbar5366-autocomplete-pbn-brak-rekordu](https://github.com/iplweb/bpp/issues/rollbar5366-autocomplete-pbn-brak-rekordu))
- Opis tekstowy przypisania autor-dyscyplina, którego autor lub dyscyplina zostały już usunięte, nie zgłasza już fałszywego błędu do Rollbara. ([#rollbar5357-autor-dyscyplina-str](https://github.com/iplweb/bpp/issues/rollbar5357-autor-dyscyplina-str))
- Zapis wydawnictwa ciągłego, zwartego lub patentu w module redagowania nie kończy się już sporadycznie zakleszczeniem bazy danych (deadlock) z równoległym przeliczaniem punktów dla dyscyplin w tle — edytowany rekord jest blokowany na początku zapisu, zanim zmienione zostaną tabele punktacji. ([#rollbar5363-deadlock-admin](https://github.com/iplweb/bpp/issues/rollbar5363-deadlock-admin))
- Importer publikacji nie kończy się już błędem 500 (``'QuerySet' object has no attribute 'pk'``) przy luźnym dopasowaniu wydawcy po początku nazwy — porównanie wydawcy zwraca teraz rekord wydawcy, a nie zapytanie do bazy. ([#rollbar5355-importer-wydawca](https://github.com/iplweb/bpp/issues/rollbar5355-importer-wydawca))
- Link „Optymalizuj" na stronie rekordu widzą tylko użytkownicy z uprawnieniami do wprowadzania danych, a nie każdy zalogowany (wcześniej kończył się błędem 403). ([#rollbar5364-link-optymalizuj](https://github.com/iplweb/bpp/issues/rollbar5364-link-optymalizuj))
- Zapis wydawnictwa ciągłego, zwartego lub patentu w module redagowania nie przelicza już punktów dla dyscyplin na starej liście autorów (sprzed zapisu autorów z formularza) — tabele punktacji są przebudowywane po zapisaniu autorów, a zbiorcze pole z punktami dyscyplin przelicza się w tle (odroczone przez ``denorm.deferred`` z django-denorm-iplweb 1.15.0). Zmniejsza to też ryzyko zakleszczeń bazy danych przy zapisie. ([#rollbar5363-odroczenie-punktow-dyscyplin](https://github.com/iplweb/bpp/issues/rollbar5363-odroczenie-punktow-dyscyplin))
- Przy wysyłce do PBN z nieważnym lub unieważnionym tokenem użytkownika system pokazuje teraz prośbę o ponowną autoryzację w PBN (z linkiem), zamiast niezrozumiałego komunikatu o błędzie dekodowania JSON; wartość tokena nie trafia już do komunikatów, logów ani raportów błędów (pbn-client 0.2.3). ([#rollbar5336-pbn-403-token](https://github.com/iplweb/bpp/issues/rollbar5336-pbn-403-token))
- Zaktualizowano monitoring błędów Rollbar: biblioteka serwerowa ``pyrollbar``
  do wersji 1.5.0, a przeglądarkowa ``rollbar.js`` do 4.0.0. Nowe wydanie
  przeglądarkowe ogranicza rozrost danych telemetrycznych na długo otwartych
  kartach; porzucone w nim wsparcie dla Node 18 nie ma wpływu na BPP, bo statyki
  budowane są na Node 20. Konfiguracja nie wymagała zmian — filtr zgłoszeń
  ``checkIgnore`` oraz własne transformy zamazujące kod autoryzacyjny OAuth
  działają bez modyfikacji. ([#rollbar-pyrollbar-1-5-0-js-4-0-0](https://github.com/iplweb/bpp/issues/rollbar-pyrollbar-1-5-0-js-4-0-0))
- Strona „Lata" nie kończy się już błędem 500, gdy w danych jest rekord z rokiem spoza czterech cyfr (np. 212) — taki rok ma własną stronę z listą publikacji. ([#rollbar5358-rok-trzycyfrowy](https://github.com/iplweb/bpp/issues/rollbar5358-rok-trzycyfrowy))
- Scalanie duplikatów autorów zapisuje uczelnię na wpisach kolejki eksportu do PBN — w instalacji z kilkoma uczelniami wysyłka nie kończy się już błędem ``MultipleObjectsReturned``. Rekord, który już czeka w kolejce, nie przerywa scalania. Stare wpisy kolejki bez uczelni (przy kilku uczelniach w systemie) kończą się czytelnym komunikatem z prośbą o ponowne zlecenie wysyłki z panelu właściwej uczelni. ([#rollbar5359-scalanie-autorow-kolejka-pbn-uczelnia](https://github.com/iplweb/bpp/issues/rollbar5359-scalanie-autorow-kolejka-pbn-uczelnia))
- Konfiguracja TinyMCE dostosowana do wersji 7: usunięto nieistniejące wtyczki (print, paste są teraz w rdzeniu, spellchecker zastąpiono sprawdzaniem pisowni przeglądarki), poprawiono nazwy przycisków paska narzędzi i ustawiono license_key: gpl — znikają błędy 404 i ostrzeżenia w konsoli w adminie. ([#tinymce-7-config](https://github.com/iplweb/bpp/issues/tinymce-7-config))
- REST API (``/api/v1/``): w instalacji wielouczelnianej endpointy publikacji (``wydawnictwo_ciagle``, ``wydawnictwo_zwarte``, ``patent``, ``praca_doktorska``, ``praca_habilitacyjna`` oraz ich autorstwa, streszczenia i identyfikatory zewnętrznych baz) zwracają już tylko publikacje uczelni, pod której adresem wysłano zapytanie — tak samo jak ``/api/v1/szukaj/`` i ``/api/v1/zapytanie/rekord/``. Wcześniej oddawały rekordy wszystkich uczelni (#808). W instalacji jednouczelnianej nic się nie zmienia. ([#808](https://github.com/iplweb/bpp/issues/808))
- Dashboard admina przed dokończeniem kreatora pierwszego uruchomienia nie pokazuje już w kafelkach strony „Konfiguracja uczelni” — endpointy `/admin-dashboard/` (oraz admin_tools, grappelli, session_security) są pomijane przez middleware kreatora (#873). ([#873](https://github.com/iplweb/bpp/issues/873))
- Bezpieczeństwo: w obrazach Dockera i w CI podniesiono `uv` do 0.13.5 (GHSA-hq85-5cpj-mr62 — uv usuwa ze swojej listy zaufanych certyfikatów skompromitowany urząd certyfikacji emSign ECC Root CA - G3), a `pip` w obrazie do 26.2.2. Odpowiednik dla połączeń HTTPS z aplikacji (`certifi` 2026.10.19) wszedł osobno.
- Przycisk „Metryki ewaluacyjne” na stronie autora widzą tylko osoby uprawnione do oglądania metryk (pełne uprawnienia ewaluacji lub zalogowany autor na własnej stronie) — pozostałym prowadził do błędu 403.
- Ustawienie „tylko dla zespołu” dla pól „Status” i „Praca recenzowana” oraz tabeli
  punktów i slotów na stronie rekordu działa zgodnie z nazwą — wcześniej ukrywało
  te informacje przed wszystkimi, także przed zespołem (FD#497).
- W instalacji obsługującej kilka uczelni kolejka eksportu do PBN
  (``/pbn_export_queue/``) pokazuje, liczy, ponawia i usuwa wyłącznie
  wpisy uczelni, na której domenie jest zalogowany użytkownik — także
  superuser. Wcześniej redaktor jednej uczelni widział kolejkę pozostałych
  i mógł zlecić ponowną wysyłkę ich prac, choć i tak trafiłyby tylko na
  profil instytucji, do której jest zalogowany w PBN. Pełny podgląd
  kolejki wszystkich uczelni pozostaje w panelu administracyjnym.
- Wyszukiwanie bez wyników pokazuje teraz „Razem: 0" zamiast nieaktualnego licznika, a komunikat „Brak elementów" nie jest już numerowany jako pozycja „0." (FD#503).
- `make prepare-developer-machine` na Debianie i Ubuntu instaluje Yarn Classic 1.22.22 z npm zamiast pakietu `yarnpkg` z apt, który na Ubuntu 26.04 dawał Yarn 4.1.0.

### Dokumentacja

- Nowy rozdział instrukcji administratora „Grupy uprawnień” — które grupy
  uprawnień należy traktować jak konto administratora, dlaczego, oraz
  zalecenia dotyczące nadawania ich, logowania z MFA, przeglądu członków
  i historii zmian. ([#sec-docs-role-uprzywilejowane](https://github.com/iplweb/bpp/issues/sec-docs-role-uprzywilejowane))
- Dokumentacja: podstrona autora i eksport BibTeX/RIS celowo pokazują pełny dorobek autora, także w instalacjach z kilkoma uczelniami (#930). ([#930-pelny-dorobek-autora](https://github.com/iplweb/bpp/issues/930-pelny-dorobek-autora))
- Nowy rozdział instrukcji użytkownika „Mój profil autora” — jak po
  zalogowaniu samodzielnie uzupełnić zdjęcie, biogram, linki do profili
  i wyróżnione publikacje. Instrukcja redaktora opisuje, gdzie te same pola
  są w rekordzie autora i jak powiązać konto użytkownika z autorem;
  zaktualizowano też opis strony autora i edytora jej układu.

### Usprawnienie

- Panel sterowania admina ładuje wykresy leniwie — dane i biblioteka Plotly pobierają się dopiero, gdy wykres pojawia się na ekranie (z animowanym szkieletem i możliwością ponowienia przy błędzie). Strony admina pokazują się od razu po wczytaniu treści, zamiast czekać na wszystkie zasoby (m.in. zewnętrzny widget wsparcia), a htmx jest ładowany raz, w wersji zminifikowanej. ([#admin-dashboard-lazy-charts](https://github.com/iplweb/bpp/issues/admin-dashboard-lazy-charts))
- Widget wsparcia Freshworks w module redagowania wczytuje się dopiero po kliknięciu przycisku „Support BPP", zamiast przy każdym otwarciu strony. ([#admin-freshworks-leniwy](https://github.com/iplweb/bpp/issues/admin-freshworks-leniwy))
- Klawiatura znaków specjalnych (kbw-keypad, ok. 43 KB JS/CSS) ładuje się w panelu administracyjnym już tylko na formularzach z polami, które jej używają (wydawnictwa, autor, źródło, praca doktorska), a nie na każdej stronie admina. ([#admin-keypad-tylko-na-formularzach](https://github.com/iplweb/bpp/issues/admin-keypad-tylko-na-formularzach))
- Dodanie raportu we flexible-reports (formularzem albo przez „Klonuj”) zakłada mu automatycznie nieaktywną definicję raportu — wystarczy ustawić w niej poziom, dostęp i uczelnie, i włączyć, by raport pojawił się w menu „raporty” na stronie. „Definicje raportów” są teraz pierwszą pozycją sekcji „Raporty” w menu panelu administracyjnego. ([#auto-definicje-raportow](https://github.com/iplweb/bpp/issues/auto-definicje-raportow))
- Eksport patentów do DSpace przekazuje także numer zgłoszenia (``dc.identifier.other``) i datę zgłoszenia (``dc.date.submitted``); członkowie grupy „eksport do DSpace” mają w menu panelu administracyjnego osobną sekcję DSpace. ([#dspace-patenty](https://github.com/iplweb/bpp/issues/dspace-patenty))
- Eksport publikacji autora zlecany przez niezalogowanych użytkowników ma
  limit startów na adres IP (domyślnie 10 na godzinę) oraz limit eksportów
  jednocześnie oczekujących w kolejce (domyślnie 20); oba limity ustawia się
  zmiennymi ``DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_IP_NA_GODZINE`` i
  ``DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_W_KOLEJCE``. ([#eksport-autora-limity-anon](https://github.com/iplweb/bpp/issues/eksport-autora-limity-anon))
- Eksport synchroniczny prac autora do BibTeX/RIS zwraca osobom z uprawnieniami redakcyjnymi pełny dorobek (także prace o statusach korekty ukrytych na stronach publicznych); eksport w tle zachowuje zakres publiczny, a widoczność ukrytego autora sprawdza jedna reguła wspólna dla strony autora i eksportu. ([#eksport-autora-redakcja-pelny](https://github.com/iplweb/bpp/issues/eksport-autora-redakcja-pelny))
- Eksport publikacji autora do BibTeX/RIS jest generowany wyłącznie w tle (Celery) — dawne adresy ``eksport.bib``/``eksport.ris`` przekierowują na stronę eksportu; redakcja dostaje pełny dorobek w pliku dostępnym tylko dla niej. ([#eksport-autora-tylko-celery](https://github.com/iplweb/bpp/issues/eksport-autora-tylko-celery))
- Widget wsparcia Freshdesk: osobne widgety dla zalogowanych i anonimowych użytkowników (zmienne ``DJANGO_BPP_FRESHDESK_WIDGET_ID`` / ``DJANGO_BPP_FRESHDESK_WIDGET_ID_ANON``), a zalogowani są uwierzytelniani w widgecie tokenem JWT, gdy ustawiono ``DJANGO_BPP_FRESHDESK_WIDGET_JWT_SECRET``. Przy włączonym JWT widget dla zalogowanych nie otwiera się bez tokenu — zamiast niego ładuje się widget anonimowy, a gdy go nie skonfigurowano, zakładka „Pomoc” kieruje do support.iplweb.pl. ([#freshdesk-widget-jwt-anon](https://github.com/iplweb/bpp/issues/freshdesk-widget-jwt-anon))
- Historia zmian autora z możliwością przywrócenia poprzedniej wersji: każda
  zmiana — w module redagowania i samodzielna edycja profilu przez autora na
  stronie (biogram, zdjęcie, profile zewnętrzne, wyróżnione publikacje) — jest
  zapisywana jako wersja z informacją kto, kiedy i co zmienił. Przycisk
  „Historia” w formularzu autora pokazuje wersje i pozwala wrócić do dowolnej
  z nich (bez cofania miejsc pracy, dyscyplin i absencji); starsze wpisy sprzed
  wersjonowania są widoczne pod spodem. Podgląd i przywracanie wersji (także
  uczelni) respektuje zakres uczelni w trybie multi-hosted, a odzyskiwanie
  usuniętych rekordów jest tylko dla superużytkownika. ([#historia-zmian-autora](https://github.com/iplweb/bpp/issues/historia-zmian-autora))
- W „Raportach w menu strony” można wybrać ikonę wyświetlaną w menu „raporty” — dowolną z zestawu Foundation Icons, z podglądem w panelu administracyjnym. Bez wyboru raport dostaje, jak dotąd, ikonę zależną od poziomu. ([#ikona-menu-raportow](https://github.com/iplweb/bpp/issues/ikona-menu-raportow))
- Strona ``/mcp/`` i sekcja „Serwer MCP dla asystentów AI” w ustawieniach
  uczelni wskazują prawidłowy certyfikat SSL z kompletnym łańcuchem jako warunek
  konieczny podłączenia asystenta AI — przeglądarka ukrywa brak certyfikatu
  pośredniego, ale klienci MCP się wtedy nie łączą. ([#mcp-certyfikat-ssl](https://github.com/iplweb/bpp/issues/mcp-certyfikat-ssl))
- Strona ``/mcp/`` jest czytelniejsza: przycisk „Dodaj serwer” poprzedza zdanie
  mówiące, co się po kliknięciu stanie i co zrobić, gdy nic się nie stanie;
  ścieżki plików konfiguracyjnych (Cursor, Windsurf, Codex) pokazują się
  w wariancie pasującym do systemu czytelnika — na Windows z ``%USERPROFILE%``
  zamiast ``~``; wklejki kopiuje się kliknięciem w całe pole (osobny przycisk
  „Kopiuj” zniknął), a po skopiowaniu pole potwierdza to zieloną ramką. ([#mcp-strona-uzytecznosc](https://github.com/iplweb/bpp/issues/mcp-strona-uzytecznosc))
- Menu użytkownika w górnym pasku nazywa się teraz „konto” (zamiast „wyloguj”) i zbiera „mój profil”, „zmianę hasła” oraz — dla superużytkownika — „zaloguj jako inny użytkownik”; „wyloguj” jest ostatnią pozycją, oddzieloną kreską, więc kliknięcie nagłówka menu nie wylogowuje już od razu. ([#menu-konto](https://github.com/iplweb/bpp/issues/menu-konto))
- Przycisk „Przeglądaj najnowsze prace" na stronie głównej otwiera wyszukiwanie zaawansowane w formacie „lista", posortowane malejąco po dacie utworzenia rekordu; formularz nie jest już pusty — od razu zawiera domyślne pole do wpisania warunku. ([#najnowsze-prace-multiseek](https://github.com/iplweb/bpp/issues/najnowsze-prace-multiseek))
- Polecenie `pbn_ott_na_token` zamienia jednorazowy kod OTT z PBN na token PBN użytkownika (albo ustawia gotowy token przez `--token`) bez użycia przeglądarki. ([#pbn-ott-na-token](https://github.com/iplweb/bpp/issues/pbn-ott-na-token))
- Nowa polityka haseł zgodna z NIST SP 800-63B: hasło ma co najmniej 15 znaków,
  ale nie musi już zawierać cyfr ani znaków specjalnych, a system przestał
  wymuszać zmianę hasła co 30 dni (rotację można przywrócić zmienną
  `DJANGO_BPP_PASSWORD_DURATION_SECONDS`). Te same wymagania obowiązują teraz
  także przy zakładaniu konta w panelu administracyjnym i w kreatorze
  pierwszego uruchomienia. Istniejące hasła pozostają ważne.

  Nowa komenda `manage.py wymus_zmiane_hasel` wymusza zmianę hasła przy
  najbliższym wejściu na stronę wszystkim użytkownikom logującym się hasłem BPP
  (albo tylko wskazanym loginom lub członkom grup; `--dry-run` pokazuje, kogo
  obejmie). ([#polityka-hasel-nist](https://github.com/iplweb/bpp/issues/polityka-hasel-nist))
- Strona autora: nowa sekcja „Podsumowanie dorobku" (liczba publikacji, łączny Impact Factor, łączne punkty MNiSW) oraz linki do profili autora w Web of Science, Scopus, Google Scholar i w portalu uczelni (np. PPM) — z etykietą linku ustawianą per uczelnia. Identyfikatory może uzupełnić redaktor albo sam autor w „Mój profil", wklejając po prostu adres swojego profilu. ([#profil-autora-podsumowanie-linki](https://github.com/iplweb/bpp/issues/profil-autora-podsumowanie-linki))
- „Mój profil”: obok „Edytuj swoją stronę” jest przycisk „Zobacz swoją stronę”
  prowadzący do publicznej strony autora. ([#profil-autora-zobacz-strone](https://github.com/iplweb/bpp/issues/profil-autora-zobacz-strone))
- „Definicje raportów” w panelu administracyjnym nazywają się teraz „Raporty w menu strony” — lepiej oddaje to, że chodzi o podpięcie raportu do menu strony WWW (poziom, dostęp, uczelnie, ikona), a nie o sam raport. ([#raporty-w-menu-strony](https://github.com/iplweb/bpp/issues/raporty-w-menu-strony))
- Sekrety integracji (token aplikacji i tokeny użytkowników PBN, hasło Clarivate, sekret ORCID) są przechowywane w bazie w postaci zaszyfrowanej kluczem ``DJANGO_BPP_FIELD_ENCRYPTION_KEY`` (dotychczasowy ``DSPACE_CREDENTIALS_KEY`` nadal działa); doszło polecenie ``manage.py zaszyfruj_sekrety`` (z opcją ``--rotuj``) oraz ostrzeżenia systemowe o braku klucza. ([#sec-szyfrowanie-sekretow](https://github.com/iplweb/bpp/issues/sec-szyfrowanie-sekretow))
- Przycisk „Support BPP" w adminie i na stronie publicznej zastąpiła zakładka „Pomoc" w prawym dolnym rogu ekranu: nie zasłania rozwijanych menu, a w adminie wystaje znad dolnej belki z przyciskami (Zapisz, Usuń) zamiast na nią nachodzić. Okno zgłoszenia wyskakuje z zakładki i do niej się chowa, a zwykle otwiera się od razu, bo ładuje się już po najechaniu na zakładkę. Zakładkę można przeciągnąć w lewo lub w prawo (pozycja jest zapamiętywana), a okno otwiera też klawisz „?" naciśnięty poza polem tekstowym. Na stronie publicznej widget wsparcia ładuje się dopiero, gdy jest potrzebny. ([#support-zakladka](https://github.com/iplweb/bpp/issues/support-zakladka))
- Ocena siły hasła zna teraz także polskie nazwy miejscowości (zxcvbn-pl 0.2.0) — hasła z nazwy miasta i przewidywalnego dopisku (np. „Czestochowa2024!”) są odrzucane jako łatwe do odgadnięcia. ([#zxcvbn-pl-miejscowosci](https://github.com/iplweb/bpp/issues/zxcvbn-pl-miejscowosci))
- Ocena siły hasła rozpoznaje teraz także formy odmienione nazw miejscowości, imion i nazwisk (zxcvbn-pl 0.3.0, dane SGJP) — np. „ZielonejGorze2020” czy „Kowalskiego1990” są odrzucane tak samo jak ich formy podstawowe. ([#zxcvbn-pl-odmiany](https://github.com/iplweb/bpp/issues/zxcvbn-pl-odmiany))
- Ocena siły hasła (zxcvbn) zna teraz polskie pospolite słowa, imiona i nazwiska, także wpisane bez polskich znaków (pakiet zxcvbn-pl) — hasła złożone z jednego takiego słowa i cyfr (np. „słoneczko123456”, „Malgorzata12345”) są odrzucane jako łatwe do odgadnięcia, a frazy z kilku słów nadal przechodzą. ([#zxcvbn-slownik-pl](https://github.com/iplweb/bpp/issues/zxcvbn-slownik-pl))
- Listy rekordów w panelu admina (autorzy, wydawnictwa ciągłe i zwarte) czytają konfigurację wybieralnych kolumn raz na wyświetlenie zamiast kilkanaście razy, a pierwsze wyświetlenie w procesie nie odtwarza już układu kolumn zapytaniem na każdą kolumnę (np. lista wydawnictw ciągłych: 132 → 45 zapytań SQL przy pierwszym, 51 → 42 przy kolejnych wyświetleniach). ([#admin-dynamic-columns-n1](https://github.com/iplweb/bpp/issues/admin-dynamic-columns-n1))
- Formularz raportów (autora, jednostki, wydziału, uczelni) ma nowe pole
  "Sortowanie". Obok dotychczasowego porządku (rok malejąco, potem opis
  bibliograficzny) można wybrać uporządkowanie alfabetyczne wg nazwisk autorów —
  przydatne przy spisach do sprawozdań rocznych. Wybór dotyczy także eksportu do
  MS Word i MS Excel. Domyślną wartość pola dla swojej instalacji można ustawić
  w panelu domyślnych wartości formularzy. ([#fd467](https://github.com/iplweb/bpp/issues/fd467))
- Importer publikacji uruchomiony przyciskiem „Użyj importera” ze zgłoszenia publikacji otwiera się teraz w tej samej karcie, a po zakończonym imporcie pokazuje przycisk „Wróć do zgłoszeń”, który wraca na listę zgłoszeń z tymi samymi filtrami. ([#fd482](https://github.com/iplweb/bpp/issues/fd482))
- Eksport publikacji autora do BibTeX/RIS jest chroniony przed botami:
  link prowadzi na stronę z przyciskiem „Generuj”, a niezalogowany
  użytkownik musi najpierw przejść weryfikację ALTCHA.
- Formularz zgłaszania publikacji przyjmuje w polu „Link do publikacji lub DOI"
  identyfikator DOI w dowolnej postaci (`10.xxxx/…`, `doi:10.xxxx/…`,
  `doi.org/…`, `http(s)://dx.doi.org/…`), a także PMID, PMCID i identyfikator
  arXiv — system sam zamienia go na poprawny adres; adres strony bez `https://`
  również jest akceptowany (FD#480).
- Kreator pierwszego uruchomienia ma teraz 3 kroki z paskiem postępu: konto administratora, dane uczelni oraz osobny, opcjonalny krok integracji z PBN. Krok PBN zaczyna się od pytania, czy instalujący ma już nazwę i token aplikacji. Można go pominąć („uzupełnię później" albo „nie wiem, o co chodzi" z krótkim wyjaśnieniem, czym jest PBN). Kreator wskazuje wtedy, gdzie uzupełnić dane później. Dopóki kreator nie jest dokończony, strona nie pokazuje się nikomu — kto nie jest administratorem, trafia na logowanie, a po nim z powrotem do kreatora (FD#499).
- Nowy układ strony autora: zamiast dwóch kolumn o nierównej długości
  strona składa się z pasów — sekcji na całą szerokość albo par sekcji
  obok siebie. Puste sekcje znikają, a ich sąsiad zajmuje cały pas, więc
  na stronie nie powstają duże puste miejsca. Zdjęcie z biogramem oraz
  afiliacja z identyfikatorami tworzą osobne karty, wykresy w latach stoją
  obok siebie, a wyszukiwarka prac autora jest pod sekcjami. Kolejność,
  szerokość (pół / cała) i widoczność sekcji ustawia się w adminie uczelni.
  Kliknięcie kafla identyfikatora kopiuje go do schowka.
- `make prepare-developer-machine` i `make playwright-install` pobierają już tylko Chromium Headless Shell (jak CI), zamiast wszystkich przeglądarek Playwright.
- `make prepare-developer-machine` korzysta teraz ze skryptów w `bin/prepare-developer-machine/`: rozpoznaje wersję macOS, architekturę oraz dystrybucję Linuksa (apt, dnf, pacman), na Linuksie instaluje przypięte `uv` oraz nagłówki potrzebne do zbudowania `python-ldap` (brak `lber.h`).
- `make prepare-developer-machine` sprawdza sumę SHA-256 instalatora `uv` przed jego uruchomieniem, a na Fedorze/RHEL i Archu instaluje przypiętą wersję `yarn`.

### Usunięto

- Usunięto rozbudowaną tabelkę uprawnień (pakiet ``django-tabular-permissions``) wyświetlaną w adminie pod listami uprawnień użytkownika i grupy — do nadawania uprawnień służy standardowy widget Django z dwiema listami. ([#usun-tabular-permissions](https://github.com/iplweb/bpp/issues/usun-tabular-permissions))
- Usunięto pole „Opis” (i „Pokazuj opis”) autora — zastępuje je biogram.
  Dotychczasowa treść opisu, o ile była wpisana, została przeniesiona do
  wewnętrznych adnotacji autora (niewidocznych na stronie WWW). Usunięto
  też ustawienie szerokości lewej kolumny strony autora, zbędne po
  przejściu na układ w pasy.


## bpp 202609.1402 (2026-09-13)

### Naprawione

- Okno wyszukiwania globalnego ma spójne kolory motywu uczelni: obramowanie pola, nagłówki grup, zaznaczony wynik i ikonki pomocy nie są już zawsze niebieskie, lecz w kolorze głównym motywu — tak jak pasek postępu wyszukiwania. ([#global-search-kolory-motywu](https://github.com/iplweb/bpp/issues/global-search-kolory-motywu))
- Przycisk „Wstecz" w importerze publikacji nie przywraca już nieaktualnego
  układu kroku 1 (wybór źródła przyciskami radio i lista sesji pod spodem).
  Przeglądarki, które odwiedziły importer przed wprowadzeniem kafelków,
  trzymały jego zrzut w pamięci podręcznej historii HTMX-a — a że nowa wersja
  strony celowo nic już tam nie zapisuje, nieaktualny zrzut nie miał jak
  zostać nadpisany. Strona kasuje go teraz przy wejściu. ([#importer-wstecz-stary-uklad](https://github.com/iplweb/bpp/issues/importer-wstecz-stary-uklad))
- Kafelki wyboru źródła danych w importerze publikacji wyglądają teraz tak
  samo jak kafelki kreatora „Zgłoś publikację": ikona, pogrubiony tytuł i opis
  zwykłą czcionką. Wcześniej globalna reguła dla linków w ramkach ``callout``
  pogrubiała cały kafelek i podkreślała po najechaniu myszą każdą linię jego
  tekstu. Kafelki na obu ekranach unoszą się teraz delikatnie pod kursorem
  (z poszanowaniem ustawienia „ogranicz ruch" w systemie). ([#kafelki-importera-wyglad](https://github.com/iplweb/bpp/issues/kafelki-importera-wyglad))
- Otwieranie i zamykanie okna wyszukiwania globalnego nie przesuwa już paska
  nawigacji ani okruszków — rozmyte tło płynnie narasta i gaśnie nad nieruchomą
  stroną, bez białej szczeliny pod paskiem po naciśnięciu ESC. ([#okno-wyszukiwania-bez-skokow-ukladu](https://github.com/iplweb/bpp/issues/okno-wyszukiwania-bez-skokow-ukladu))
- Pasek nawigacji po sekcjach na stronie jednostki (jednostki aktualne / koła
  naukowe / jednostki historyczne) przypina się przy przewijaniu POD paskiem
  breadcrumbs, a nie na nim, a kliknięcie pozycji zostawia nagłówek sekcji pod
  paskiem -- widoczny, zamiast schowanego za belkami. Dodatkowo kotwice
  (``<a href="#...">``) w całym serwisie przewijają się już pod belki sticky,
  a nie za nie. ([#sticky-nav-jednostki](https://github.com/iplweb/bpp/issues/sticky-nav-jednostki))
- Okno wyszukiwania globalnego nie zapada się już do pustego rozmiaru przy
  dopisywaniu lub kasowaniu znaków — poprzednie wyniki zostają widoczne
  (przygaszone, z paskiem postępu w polu) aż do nadejścia nowych. ([#wyszukiwanie-bez-zapadania-okna](https://github.com/iplweb/bpp/issues/wyszukiwanie-bez-zapadania-okna))
- Wyszukiwanie wydawnictwa nadrzędnego rozumie teraz ISBN. Pola „Wydawnictwo
  nadrzędne" (w module redakcyjnym, w wyszukiwarce publicznej i w formularzu
  zgłaszania publikacji) szukają po numerze ISBN i e-ISBN niezależnie od tego,
  czy myślniki wpisano w wyszukiwarce, czy zapisano je w bazie. Pole
  „Wydawnictwo nadrzędne w PBN" przestało wymagać poprawnej cyfry kontrolnej —
  ISBN z literówką był dotąd po cichu traktowany jak tytuł i nie znajdował
  niczego — oraz przestało ograniczać wyszukiwanie w PBN do monografii
  autorskich, przez co nie znajdowało prac zbiorowych pod redakcją, czyli
  najczęstszych wydawnictw nadrzędnych. Dodatkowo, jeżeli w PBN numer zapisano
  jako ISBN-13, a wpisano ISBN-10 (lub odwrotnie), rekord zostanie znaleziony. ([#wyszukiwanie-isbn-wydawnictwo-nadrzedne](https://github.com/iplweb/bpp/issues/wyszukiwanie-isbn-wydawnictwo-nadrzedne))
- Wyszukiwarki globalne — publiczna i redakcyjna — znajdują teraz prace po numerze
  ISBN niezależnie od tego, czy myślniki lub spacje wpisano w wyszukiwarce, czy
  zapisano je w bazie. Przeszukiwany jest także numer e-ISBN, a rekord zapisany
  jako ISBN-13 zostanie znaleziony po wpisaniu ISBN-10 i odwrotnie. Wcześniej
  wyszukiwarka publiczna porównywała numer dosłownie, bez żadnej normalizacji,
  a redakcyjna normalizowała obie strony porównania niejednakowo — przez co
  przepadał m.in. ISBN-10 z cyfrą kontrolną „X". ([#wyszukiwarki-globalne-isbn](https://github.com/iplweb/bpp/issues/wyszukiwarki-globalne-isbn))
- Importer publikacji podpowiada teraz język pracy również dla angielskiego
  i pozostałych języków z danych referencyjnych BPP. Dotąd dopasowanie szło
  wyłącznie przez pole „Skrót nazwy języka wg API CrossRef", które wypełnione
  jest tylko dla polskiego — więc import pracy z ``language="en"`` zostawiał
  pole „Język" puste. Teraz, gdy to pole jest niewypełnione, importer sięga po
  kod BCP 47 języka (uzupełniony dla polskiego, angielskiego, niemieckiego,
  francuskiego, hiszpańskiego, rosyjskiego i włoskiego), pomijając oznaczenie
  regionu. Ta sama poprawka dotyczy języka streszczeń. ([#autodetekcja-jezyka-kod-bcp47](https://github.com/iplweb/bpp/issues/autodetekcja-jezyka-kod-bcp47))

### Usprawnienie

- Endpointy API ``recent_author_publications`` i ``recent_unit_publications`` zwracają przy każdej publikacji ``rekord_url`` — adres typowanego detalu rekordu w API, tak jak ``/szukaj/``. ([#api-recent-rekord-url](https://github.com/iplweb/bpp/issues/api-recent-rekord-url))
- Serwis wystawia własny serwer MCP pod adresem ``/mcp`` (publiczny) oraz
  ``/mcp/auth`` (z logowaniem OAuth). Asystenci AI obsługujący zdalne serwery
  MCP łączą się jednym adresem — bez instalowania czegokolwiek i bez podawania
  adresu uczelni. Instrukcja podłączenia jest na stronie ``/mcp/`` — zalogowani
  dostają ją od razu w wariancie z logowaniem, pozostali w wariancie publicznym
  z zachętą do zalogowania się lub postarania o konto. Stan samego
  endpointu (niezależny od sondy ``/health/`` Dockera) pokazuje ``/mcp/status``.
  Serwer MCP można wyłączyć dla danej uczelni w jej ustawieniach (sekcja „Serwer
  MCP dla asystentów AI”) — niezależnie od REST API, którego wyłączenie nie jest
  do tego potrzebne. ([#mcp-hostowany](https://github.com/iplweb/bpp/issues/mcp-hostowany))
- Tabela krzyżowa (multiseek „precyzyjne" oraz „Szukaj zapytaniem") jest teraz
  stronicowana — domyślnie 50 wierszy na stronę, do wyboru 25/50/100/250.
  Wiersze można sortować alfabetycznie albo po kolumnie „RAZEM" (klikając
  nagłówek), w obu kierunkach. Wiersz i kolumna „RAZEM" nadal podsumowują cały
  wynik, nie tylko widoczną stronę, a eksport do XLSX/CSV zapisuje pełną macierz
  w wybranej kolejności. ([#pivot-stronicowanie-sortowanie](https://github.com/iplweb/bpp/issues/pivot-stronicowanie-sortowanie))
- Uporządkowane style wydruku (``@media print``) dla serwisu publicznego
  i panelu administracyjnego: znika nawigacja, stopka, banery i widgety,
  tło jest białe zamiast szarego, a skala typografii została sprowadzona do
  rozmiarów dokumentu (tekst 10,5 pt, nagłówki 11–16 pt) zamiast ekranowych
  ``rem``. Naprawione też: martwa klasa ``hide-on-print`` (nie miała
  definicji w CSS, więc przycisk zgłoszeń i banery serwera testowego mimo
  wszystko się drukowały), ignorowane ustawienia marginesów strony
  z django-constance oraz pusta pierwsza strona wydruków z admina. ([#print-styles](https://github.com/iplweb/bpp/issues/print-styles))
- Okno wyszukiwania globalnego zmienia teraz wysokość płynnie, gdy lista wyników
  rośnie lub maleje, zamiast przeskakiwać do nowego rozmiaru w jednej klatce. ([#wyszukiwanie-plynna-zmiana-wysokosci](https://github.com/iplweb/bpp/issues/wyszukiwanie-plynna-zmiana-wysokosci))
- Raport slotów – ewaluacja ma dwie nowe kolumny: „Typ MNiSW/MEiN” publikacji oraz
  „Funkcja” autora (aktualna funkcja z profilu autora), również w eksporcie XLSX
  (FD#473).


## bpp 202608.1401 (2026-08-25)

### Naprawione

- Panel administracyjny nie zgłasza już błędu serwera użytkownikowi, który ma
  status personelu, ale nie należy do żadnej z grup budujących menu. Dotyczyło
  to również osób z samą grupą „administracja", a więc typowego zarządcy
  użytkowników — dla nich panel był całkowicie niedostępny. Przy okazji
  naprawione zostało ukrywanie pozycji „Zgłoszenia publikacji": dotąd osobom
  bez odpowiedniej grupy znikał z menu „Importer publikacji", a same
  zgłoszenia pozostawały widoczne. ([#menu-admina-bez-grup](https://github.com/iplweb/bpp/issues/menu-admina-bez-grup))

### Usprawnienie

- Na liście użytkowników w panelu administracyjnym pojawiła się akcja
  „Odblokuj logowanie", zdejmująca blokadę założoną po nieudanych próbach
  logowania. Wcześniej wymagało to uprawnień do modeli ``axes``, których BPP
  nie nadaje żadnej grupie — w praktyce odblokować mógł wyłącznie
  superużytkownik albo administrator serwera z linii poleceń. Akcja radzi
  sobie z blokadą zapisaną inną wielkością liter niż nazwa konta (logowanie
  przez LDAP), a samo odblokowanie zapisuje się w dzienniku panelu
  administracyjnego — kto i kiedy zdjął blokadę. ([#axes-odblokuj-z-admina](https://github.com/iplweb/bpp/issues/axes-odblokuj-z-admina))
- Zablokowanie logowania po serii nieudanych prób pokazuje teraz normalną
  stronę BPP z komunikatem „Konto tymczasowo zablokowane" zamiast białej
  strony z jednym zdaniem, nieodróżnialnej dla użytkownika od awarii serwera.
  Strona mówi wprost, że blokada mija sama, ale odliczanie startuje od
  ostatniej próby logowania — kolejne kliknięcia „Zaloguj" przedłużają
  blokadę. Czas blokady wydłużono z 30 minut do godziny. ([#axes-strona-blokady](https://github.com/iplweb/bpp/issues/axes-strona-blokady))
- Raport slotów - ewaluacja pokazuje aktualny i afiliowany wydział autora
  w uczelniach korzystających ze struktury wydziałowej. ([#raport-slotow-ewaluacja-wydzialy](https://github.com/iplweb/bpp/issues/raport-slotow-ewaluacja-wydzialy))
- Serwer OAI-PMH korzysta teraz z utrzymywanej biblioteki ``oaipmh`` (fork ETH
  Library) zamiast porzuconego ``pyoai`` z 2017 roku. Protokół i wystawiane
  rekordy pozostają bez zmian; jedyna widoczna różnica to blok ``<toolkit>``
  w odpowiedzi ``Identify``, który podaje teraz nazwę nowej biblioteki. Zmiana
  odblokowuje aktualizację ``setuptools`` do wersji z załatanym CVE-2026-59890,
  którą ``pyoai`` blokował. ([#785](https://github.com/iplweb/bpp/issues/785))


## bpp 202608.1400 (2026-08-16)

### Naprawione

- Listy jednostek oraz wydawnictw zwartych w panelu administracyjnym dociągały
  część danych osobno dla każdego wiersza, mimo że deklaracja w kodzie mówiła co
  innego. Lista jednostek pobierała pojedynczo rodzaj jednostki, uczelnię
  i jednostkę nadrzędną, a lista wydawnictw zwartych — wydawcę. Powiązania te są
  teraz pobierane jednym zapytaniem dla całej strony. ([#admin-brakujace-joiny](https://github.com/iplweb/bpp/issues/admin-brakujace-joiny))
- Assety frontendu (CSS i tłumaczenia) budują się raz na przebieg testów,
  a nie osobno w każdym procesie roboczym ``pytest-xdist``. Przy
  ``-n auto`` na dziesięciu rdzeniach startowało jedenaście równoległych
  ``grunt build`` piszących do tych samych plików — niepotrzebne obciążenie
  maszyny i wyścig na zapisie. ([#assets-build-raz-na-przebieg](https://github.com/iplweb/bpp/issues/assets-build-raz-na-przebieg))
- Formularz logowania serwera uwierzytelniania (``authserver``, brama SSO do
  Grafany, Dozzle, Flowera i Netdaty) nie twierdzi już, że jest logowaniem
  awaryjnym ani że "system jest w trakcie uruchamiania" — żadne z tych zdań nie
  było prawdziwe: to zwykła ścieżka logowania do narzędzi administracyjnych.
  Strona nazywa się teraz "Logowanie do BPP" i jest napisana po polsku
  z diakrytykami. Zalogowany użytkownik bez uprawnień administratora zamiast
  generycznego błędu 403 webserwera dostaje stronę z wyjaśnieniem, na jakie konto
  jest zalogowany, i przyciskiem wylogowania. ([#authserver-logowanie-tresc](https://github.com/iplweb/bpp/issues/authserver-logowanie-tresc))
- Filtr „Wydział" na liście autorów w panelu admina listował wszystkie jednostki
  (na produkcji 504 pozycje) zamiast samych wydziałów — teraz pokazuje wyłącznie
  jednostki-korzenie i filtruje po całym poddrzewie wydziału, co dodatkowo
  usuwa setki zbędnych zapytań przy każdym wyświetleniu listy. ([#autor-filtr-wydzial](https://github.com/iplweb/bpp/issues/autor-filtr-wydzial))
- Importer publikacji: rekordy BibTeX wyeksportowane z Web of Science i Scopusa
  (nazwy pól pisane wielką literą — ``Author``, ``Title``, ``Journal``, ``Year``)
  nie były rozpoznawane. Wpis pokazywał się na liście bez tytułu, a pobranie
  danych kończyło się komunikatem, że dostawca nic nie zwrócił. Nazwy pól BibTeX
  są zgodnie ze specyfikacją niewrażliwe na wielkość liter i tak są teraz
  traktowane. ([#bibtex-wielkosc-liter-pol](https://github.com/iplweb/bpp/issues/bibtex-wielkosc-liter-pol))
- Eksport CERIF/OpenAIRE: jednostka, której jednostka nadrzędna jest wyłączona
  z eksportu (``widoczna=False`` albo ``nie_eksportuj_przez_api``), nie zostawia
  już pustego elementu ``PartOf``. Pusty ``PartOf`` jest niepoprawny wobec
  schematu profilu, a walidator euroCRIS przerywał na nim harvest całego zestawu
  ``openaire_cris_orgunits`` — przez co kolejne jednostki nie trafiały do indeksu
  i ich powiązania z publikacji wyglądały na wiszące (dwa błędy walidatora
  z jednej przyczyny). Taka jednostka jest teraz podpinana pod uczelnię, więc
  drzewo organizacyjne pozostaje spójne, a o ukrytej jednostce nadrzędnej nadal
  nic nie wychodzi na zewnątrz. ([#cerif-pusty-partof](https://github.com/iplweb/bpp/issues/cerif-pusty-partof))
- Metadana wskazująca deklarację dostępności zawierała adres z doklejonym
  nawiasem klamrowym (``...deklaracja-dostepnosci/}``), przez co wskazywała
  nieistniejącą stronę. Dotyczyło to instalacji, w których deklaracja jest
  serwowana przez BPP (opcja „tekst", nie zewnętrzny adres). ([#deklaracja-dostepnosci-meta-url](https://github.com/iplweb/bpp/issues/deklaracja-dostepnosci-meta-url))
- ``grunt build`` odświeża teraz sam znacznik kompletnego builda assetów.
  Wcześniej robiła to wyłącznie reguła w ``Makefile``, więc ręcznie odpalony
  ``npx grunt build`` budował pliki, ale zostawiał znacznik nieaktualny —
  i kolejne ``make assets`` przebudowywało wszystko bez potrzeby.

  Budowanie assetów przed testami stoi dodatkowo pod zamkiem plikowym: dwa
  przebiegi ``pytest`` uruchomione naraz w tym samym katalogu roboczym nie
  wejdą już sobie w drogę, pisząc równolegle do tych samych plików. ([#grunt-odswieza-sentinel](https://github.com/iplweb/bpp/issues/grunt-odswieza-sentinel))
- Kasowanie autora nie jest już blokowane komunikatem o braku uprawnień do
  usunięcia obiektów „ilość udziałów dla autora". Django sprawdza uprawnienie do
  usunięcia każdego obiektu kasowanego kaskadowo, a adminy udziałów ewaluacyjnych
  odmawiały go bezwarunkowo — również superuserowi — więc autora, dla którego
  policzono udziały, nie dało się skasować. Udziały są danymi wtórnymi
  (przeliczalnymi z danych źródłowych), więc giną razem z autorem; nadal nie można
  ich dopisać ani zmienić ręcznie. Redakcja otrzymała też brakujące uprawnienia do
  udziałów za cały okres, żeby kasowanie autora działało dla użytkowników spoza
  grupy administracyjnej. ([#kasowanie-autora-udzialy-ewaluacyjne](https://github.com/iplweb/bpp/issues/kasowanie-autora-udzialy-ewaluacyjne))
- Kasowanie publikacji nie jest już blokowane komunikatem o braku uprawnień do
  usunięcia obiektu „log zmiany punktacji". Django admin sprawdza uprawnienie do
  usunięcia każdego obiektu kasowanego kaskadowo, a admin logu rozbieżności
  odmawiał go bezwarunkowo — również superuserowi — więc żadnego wydawnictwa
  ciągłego, do którego powstał wpis w logu, nie dało się skasować. Log nadal
  pozostaje niemodyfikowalny (nie można go dopisać ani zmienić), a redakcja
  otrzymała uprawnienia do modeli aplikacji rozbieżności, żeby kasowanie
  publikacji działało także dla użytkowników spoza grupy administracyjnej. ([#kasowanie-publikacji-log-punktacji](https://github.com/iplweb/bpp/issues/kasowanie-publikacji-log-punktacji))
- Kasowanie sesji importu PBN nie jest już blokowane komunikatem o braku
  uprawnień do usunięcia wpisów dziennika importu. Django sprawdza uprawnienie do
  usunięcia każdego obiektu kasowanego kaskadowo, a admin dziennika odmawiał go
  bezwarunkowo — również superuserowi — więc nieusuwalna była w praktyce każda
  sesja, która się wykonała, bo każdy import wpisy dziennika produkuje. Dziennik
  nadal pozostaje niepodrabialny: nie można dopisać do niego wpisu ani zmienić
  istniejącego, a ginie wyłącznie razem ze swoją sesją. ([#kasowanie-sesji-importu-pbn](https://github.com/iplweb/bpp/issues/kasowanie-sesji-importu-pbn))
- Na stronie rekordu przycisk "Otwórz w PBN" prowadził do adresu ``None``
  w instalacjach obsługujących więcej niż jedną uczelnię. Link jest teraz
  budowany na podstawie adresu PBN uczelni, której stronę ogląda użytkownik,
  a gdy uczelni nie da się ustalić — przycisk nie jest pokazywany.

  Poprawka objęła też wariant opisu bibliograficznego
  ``browse/praca_tabela.html``: usunięty zdublowany znacznik zamykający
  komórkę tabeli oraz podniesiony do HTTPS link do doi.org. ([#link-do-pbn-multi-hosted](https://github.com/iplweb/bpp/issues/link-do-pbn-multi-hosted))
- Strona przekroczenia czasu zapytania (błąd 504) jest poprawnie odczytywana
  przez czytniki ekranu: ikona ma atrybut ``alt`` (nie jest już czytana jako
  nazwa pliku graficznego), a dokument deklaruje język polski zamiast
  angielskiego — wcześniej cała polska treść była odczytywana angielską
  fonetyką (kryteria WCAG 2.2 AA 1.1.1 i 3.1.1). ([#wcag-alt-obrazow](https://github.com/iplweb/bpp/issues/wcag-alt-obrazow))
- Przyspieszono listę autorów w panelu administracyjnym. Gdy była na niej
  włączona kolumna „aktualna jednostka”, nazwa każdej jednostki wymagała
  osobnego zapytania o uczelnię — jednego na każdy wiersz strony. Lista
  rozwijana filtru „Wydział” miała ten sam problem: jedno zapytanie na
  każdą pozycję.

  Obie relacje są teraz dociągane jednym zapytaniem. Na kopii bazy
  produkcyjnej liczba zapytań tej listy spadła ze 102 do 45. ([#wydajnosc-changelist-autorow](https://github.com/iplweb/bpp/issues/wydajnosc-changelist-autorow))
- Przyspieszono listy rozwijane filtrów w panelu administracyjnym. Filtr
  „Jednostka" dociągał uczelnię osobnym zapytaniem dla każdej pozycji listy
  (na dużej bazie ponad 500 zapytań na każde wejście na listę autorów),
  a filtry „Utworzone przez" i „Ostatnio zmienione przez" pobierały imię
  i nazwisko użytkownika dwoma dodatkowymi zapytaniami na pozycję. Teraz
  każda z tych list powstaje jednym zapytaniem. ([#wydajnosc-filtry-admina](https://github.com/iplweb/bpp/issues/wydajnosc-filtry-admina))
- Przyspieszono indeks jednostek w części publicznej. Liczba autorów przy
  każdej jednostce była liczona osobnym zapytaniem, i to kilkukrotnie na
  wiersz — na dużej bazie dawało to ponad 500 zapytań na jedno wyświetlenie
  strony. Teraz liczby przychodzą jednym zapytaniem razem z listą jednostek. ([#wydajnosc-indeks-jednostek](https://github.com/iplweb/bpp/issues/wydajnosc-indeks-jednostek))
- Rozstrzyganie szablonu w testach nie wymaga już bazy danych: loader
  ``dbtemplates`` (stojący przed loaderami dyskowymi) odpytywał
  ``django_template`` o listę znanych nazw, a wynik trzymał w globalnej dla
  procesu zmiennej kasowanej przy każdym zapisie wiersza ``Template``. Testy
  bez ``django_db`` renderujące szablon przechodziły albo padały w zależności
  od tego, co wcześniej przeleciało na tym samym workerze xdist. ([#766](https://github.com/iplweb/bpp/issues/766))

### Dokumentacja

- Dokumentacja administratora opisuje eksport CERIF/OpenAIRE: adres endpointu
  ``/cerif-oai/``, przełączniki na obiekcie Uczelnia, identyfikatory ROR, reguły
  widoczności rekordów, walidację walidatorem euroCRIS oraz rejestrację w DRIS
  i OpenAIRE Provide. ([#cerif-dokumentacja-admin](https://github.com/iplweb/bpp/issues/cerif-dokumentacja-admin))
- Dokumentacja administratora: jak podejrzeć dane wychodzące eksportem
  CERIF/OpenAIRE — gotowe adresy dla zestawu osób (``ListRecords``,
  ``ListIdentifiers``, ``GetRecord``), opis stronicowania
  ``resumptionToken``, pobieranie przyrostowe oraz recepty na ``curl``,
  ``xmllint`` i zrzut całego zestawu osób do CSV. ([#cerif-podglad-danych](https://github.com/iplweb/bpp/issues/cerif-podglad-danych))

### Usprawnienie

- Komunikat o ciasteczkach nie zasłania już całej strony. Zamiast
  pełnoekranowego okna z przyciemnieniem i rozmyciem pojawia się dyskretny
  pasek przy dolnej krawędzi okna — treść serwisu można czytać i przeglądać
  od razu, bez podejmowania decyzji o ciasteczkach. Ma to znaczenie zwłaszcza
  dla osób trafiających z wyszukiwarki wprost na opis publikacji, a także dla
  użytkowników czytników ekranu i klawiatury, którym poprzednie okno blokowało
  dostęp do nawigacji i stopki. ([#cookie-banner-pasek](https://github.com/iplweb/bpp/issues/cookie-banner-pasek))
- Pliki statyczne są prekompresowane gzipem już w obrazie Dockera, a wyjście
  django-compressora (``CACHE/``) przy starcie kontenera. Nginx w ``bpp-deploy``
  ma ``gzip_static on`` włączone od dawna, ale bez plików ``.gz`` dyrektywa nic
  nie robiła — każde żądanie kompresowało plik od nowa. Największe assety
  (``plotly.min.js`` 4,4 MB, ``three-bundle.js`` 1,9 MB) schodzą teraz z dysku
  gotowe, mocniej skompresowane (poziom 9 zamiast 5) i bez narzutu CPU na brzegu. ([#prekompresja-gzip-staticow](https://github.com/iplweb/bpp/issues/prekompresja-gzip-staticow))
- Tytuły obcojęzyczne publikacji są teraz oznaczane atrybutem ``lang``
  (kryterium WCAG 2.2 AA 3.1.2) — na stronach szczegółów, listach i w wynikach
  wyszukiwania. Czytnik ekranu odczyta angielski tytuł angielską fonetyką
  zamiast polskiej. Wymaga wypełnionego pola „Kod języka wg BCP 47" w słowniku
  języków; opisy bibliograficzne złapią znacznik po najbliższym nocnym
  przeliczeniu. Jeśli administrator ma w bazie własną wersję szablonu
  ``opis_bibliograficzny.html`` (zapisaną kiedyś w panelu „Szablony stron"),
  znacznik go nie obejmie — trzeba dopisać filtr ``oznacz_jezyk`` ręcznie albo
  usunąć wiersz komendą ``manage.py drop_dbtemplate opis_bibliograficzny.html``,
  żeby wrócić do wersji z repozytorium. ([#wcag-lang-tytulow](https://github.com/iplweb/bpp/issues/wcag-lang-tytulow))
- Konfiguracja REST API ``/api/v1/`` w obiekcie Uczelnia: obok istniejącego
  głównego wyłącznika doszły opcja „tylko dla zalogowanych" oraz osobne
  przełączniki czterech grup endpointów (dane bibliograficzne, wyszukiwanie,
  kafelki do osadzania, narzędzia redaktorskie). Domyślnie wszystko działa tak
  jak dotychczas. Wyłączone endpointy zwracają czytelny komunikat zamiast
  gołego 404, a widget osadzania odróżnia świadomą decyzję administratora
  od nieistniejącego autora. ([#api-v1-przelaczniki](https://github.com/iplweb/bpp/issues/api-v1-przelaczniki))


## bpp 202608.1399 (2026-08-05)

### Naprawione

- Naprawiono grupę błędów w kluczach blokad i pamięci podręcznej.

  Klucze liczone wbudowaną funkcją ``hash()`` przyjmowały inną wartość w każdym
  procesie serwera (sól ``PYTHONHASHSEED``). Skutkiem było to, że blokady
  chroniące przed równoczesnym uruchomieniem zadań w ogóle nie działały między
  procesami: dwa zgłoszenia wysyłki oświadczeń do PBN złożone w tej samej chwili
  mogły przejść oba i zakolejkować ZDUPLIKOWANĄ wysyłkę oświadczeń do PBN, a
  pobierania danych z PBN mogły wystartować równolegle mimo blokady. Z tego
  samego powodu pamięć podręczna licznika rekordów na listach w panelu
  administracyjnym była w praktyce nieskuteczna (każdy proces serwera miał
  własną, rozłączną przestrzeń kluczy), przez co ciężkie zapytania zliczające
  wykonywały się wielokrotnie zamiast raz.

  Naprawiono też pamięć podręczną panelu filtrów w panelu administracyjnym,
  która budowała klucz z adresu w pamięci zamiast z parametrów filtrowania.
  Powodowało to, że po zmianie filtrów przez maksymalnie 5 minut wyświetlał się
  panel filtrów wyliczony dla innego, wcześniejszego zestawu parametrów (błędnie
  podświetlone aktywne filtry).

  Statystyki na pulpicie administratora deklarują teraz jawnie, że ich treść
  zależy od domeny (nagłówek ``Vary: Host``). Wewnętrzna pamięć podręczna
  rozdzielała je po domenie już wcześniej — to zabezpieczenie na wypadek
  pośredniczących pamięci podręcznych HTTP (proxy, CDN), które bez tego
  nagłówka mogłyby współdzielić odpowiedź między domenami. ([#advisory-locki-pythonhashseed](https://github.com/iplweb/bpp/issues/advisory-locki-pythonhashseed))
- Lekki serwer uwierzytelniania (``authserver``, obsługujący logowanie do
  Grafany i Dozzle) znów wstaje. Od czasu wprowadzenia faviconów podążających
  za hostem workery gunicorna wywracały się przy starcie, bo kod ``bpp``
  sięgał po modele aplikacji, których authserver celowo nie instaluje.
  Ten sam problem — ujawniający się dopiero przy renderowaniu formularza
  logowania — dotyczył edytora zapytań DjangoQL. Dochodzi test odpalający
  authserver w osobnym procesie, żeby kolejna taka regresja nie przeszła
  niezauważona. ([#authserver-minimalne-installed-apps](https://github.com/iplweb/bpp/issues/authserver-minimalne-installed-apps))
- Powiązanie autor-jednostka bez daty rozpoczęcia pracy nie może się już
  zdublować: zapis pracy tworzył je metodą „sprawdź i utwórz", a deklarowana
  unikalność trójki (autor, jednostka, data rozpoczęcia) nie chroniła wierszy
  z pustą datą — dwa równoległe zapisy (import, masowa edycja) produkowały
  duplikat. Dodano częściowy warunek unikalności obejmujący wyłącznie wiersze
  z pustą datą rozpoczęcia (wielokrotne, datowane okresy zatrudnienia pozostają
  dozwolone), a migracja scala istniejące duplikaty, przepinając na ocalały
  wiersz powiązania z importu pracowników. Zapis pracy przy równoległym
  utworzeniu powiązania nie kończy się już błędem. ([#autor-jednostka-dup](https://github.com/iplweb/bpp/issues/autor-jednostka-dup))
- Datowane okresy zatrudnienia autora w tej samej jednostce nie mogą się już
  nakładać: dwa równoległe zapisy (import, masowa edycja) tworzyły metodą
  „sprawdź i utwórz" częściowo pokrywające się przedziały pracy, których żaden
  warunek unikalności nie wykrywał. Dodano ograniczenie wykluczające
  (EXCLUDE / btree_gist) na przedziale ``[rozpoczęcie, zakończenie]`` z granicami
  domkniętymi obustronnie — okresy przylegające (koniec + 1 dzień = następny
  początek) i rozłączne pozostają legalne, a otwarty koniec (bez daty
  zakończenia) traktowany jest jako trwający do teraz. Migracja poprzedzająca
  odmawia założenia ograniczenia z czytelną listą kolizji, gdy w bazie istniałyby
  już nakładające się okresy (zamiast je po cichu scalać). Dodawanie jednostki
  przy równoległym utworzeniu pokrywającego okresu nie kończy się już błędem. ([#autor-jednostka-okresy-bez-nakladan](https://github.com/iplweb/bpp/issues/autor-jednostka-okresy-bez-nakladan))
- Naprawiono wyciek identyfikatora Google Analytics między uczelniami w
  instalacjach wielo-uczelnianych. Snippet GA był cache'owany w szablonie pod
  globalnym kluczem, mimo że ``GOOGLE_ANALYTICS_PROPERTY_ID`` jest ustawiany
  per-uczelnia — pierwszy odwiedzający jednej uczelni „rozgrzewał" fragment
  swoim identyfikatorem, a przez kolejną godzinę goście pozostałych uczelni
  dostawali cudzy snippet, przez co ich ruch raportował się do konta Google
  innej instytucji. Fragment nie jest już cache'owany. ([#cache-google-analytics-per-uczelnia](https://github.com/iplweb/bpp/issues/cache-google-analytics-per-uczelnia))
- Naprawiono komendę ``create_demo_data``: nazwy wydziałów i jednostek są teraz
  globalnie unikalne także dla motywów z małą pulą nazw (dawniej cyklowanie /
  losowanie zderzało się z unikalnym indeksem ``nazwa`` → ``IntegrityError``),
  a masowe wstawianie (``bulk_create``) jest odporne na przejściowe deadlocki z
  równoległym workerem denorm (Celery ``flush_single``) dzięki retry na
  ``40P01``/``40001``. ([#create_demo_data_denorm](https://github.com/iplweb/bpp/issues/create_demo_data_denorm))
- Przebudowa bazy od zera (odtworzenie wszystkich migracji na pustej bazie)
  nie pada już na dwóch latentnych blokerach kolejności. Po pierwsze, usunięto
  wywołania ``denorm_init`` w środku historii migracji, które budowały triggery
  z dzisiejszych modeli i odwoływały się do kolumn dochodzących dopiero w
  późniejszych migracjach — triggery denorm odtwarza teraz sygnał
  ``post_migrate`` na kompletnym schemacie. Po drugie, migracja indeksów GIN
  zakładająca indeks na tabeli ``easyaudit_crudevent`` deklaruje teraz zależność
  od aplikacji ``easyaudit``, więc tabela istnieje, zanim indeks zostanie
  utworzony. Obie zmiany są no-opem dla istniejących baz. ([#denorm-init-rebuild-od-zera](https://github.com/iplweb/bpp/issues/denorm-init-rebuild-od-zera))
- Favicon podąża teraz za hostem w instalacji wielo-uczelnianej: każda domena
  dostaje własny favicon (dotąd wszystkie uczelnie dostawały favicon site'u o
  ``SITE_ID``). Fragment cache faviconu w ``bare.html`` kluczowany jest per host.
  Dodatkowo zapis favicona jednej uczelni nie gasi już aktywnego favicona innej
  uczelni (biblioteczny ``Favicon.save`` resetował flagę globalnie po
  ``SITE_ID`` — teraz reset jest ograniczony do site'u zapisywanego favicona). ([#favicon-per-host](https://github.com/iplweb/bpp/issues/favicon-per-host))
- Import list ministerialnych: przyciski „Anuluj"/„Ponów" na stronie live
  dostają teraz token CSRF nagłówkiem ``X-CSRFToken`` (wrapper
  ``hx-headers`` wokół regionu live-operacji). Bez tego przy
  ``CSRF_COOKIE_HTTPONLY=True`` POST-y liveops kończyły się błędem 403. ([#import-list-ministerialnych-liveops-csrf](https://github.com/iplweb/bpp/issues/import-list-ministerialnych-liveops-csrf))
- Strona „import absencji" pokazuje teraz listę importów absencji zamiast —
  jak dotąd — listy importów POLON. ([#import-polon-index-absencji](https://github.com/iplweb/bpp/issues/import-polon-index-absencji))
- Lista wyników importu pracowników wykonywała trzy zapytania do bazy na każdy
  wiersz importu i powielała ten sam blok skryptu w każdym wierszu HTML-a. Przy
  tysiącu wierszy dawało to ponad trzy tysiące zapytań i dziewięć megabajtów
  strony. Teraz liczba zapytań nie zależy od liczby wierszy. ([#import-pracownikow-n-plus-jeden](https://github.com/iplweb/bpp/issues/import-pracownikow-n-plus-jeden))
- Poprawiono plik wzorcowy importu pracowników (kompletna ramka, przykładowe
  wiersze, opis kolumn); rozdzielono go od danych testowych. ([#import_pracownikow](https://github.com/iplweb/bpp/issues/import_pracownikow))
- Naprawiono przyciski „Anuluj"/„Ponów" na stronach postępu importu punktacji
  źródeł oraz deduplikatora źródeł — zwracały błąd 403 (CSRF token missing).
  Przy ``CSRF_COOKIE_HTTPONLY=True`` biblioteka liveops nie mogła odczytać
  tokenu z ciasteczka; token jest teraz wstrzykiwany nagłówkiem ``X-CSRFToken``
  przez wrapper ``hx-headers`` (jak w imporcie pracowników). ([#liveops-csrf-cancel-restart](https://github.com/iplweb/bpp/issues/liveops-csrf-cancel-restart))
- Naprawiono gubienie współbieżnych zmian (lost update) na singletonach statusu
  optymalizacji ewaluacji. Metody ``rozpocznij()``/``zakoncz()`` modeli
  ``Status*`` zapisują teraz tylko pola, które faktycznie zmieniają (atomowy
  ``UPDATE`` po ``pk=1``), zamiast nadpisywać cały wiersz — dzięki czemu status
  „w trakcie" i ``task_id`` ustawione przez współbieżne zadanie nie są już
  cofane, a przycisk nie odblokowuje się przedwcześnie. ([#lost-update-singletony-statusu](https://github.com/iplweb/bpp/issues/lost-update-singletony-statusu))
- Przyspieszono testy Playwright przez bezpośrednie ustawianie pobocznych pól
  Select2, usunięcie zbędnych oczekiwań oraz ograniczenie konkurencji między
  procesami Chromium, zachowując pełne interakcje w testach autocomplete i
  wpisywania wartości. ([#playwright-procent-odpowiedzialnosci-speed](https://github.com/iplweb/bpp/issues/playwright-procent-odpowiedzialnosci-speed))
- Import PBN nie tworzy już zdublowanych powiązań publikacja-instytucja-osoba:
  trójka (instytucja, publikacja, osoba) w ``PublikacjaInstytucji`` dostała
  unikalny constraint, a migracja usuwa duplikaty istniejące w bazie
  (zostawiając z każdej grupy wiersz o najniższym identyfikatorze). ([#publikacja-instytucji-duplikaty](https://github.com/iplweb/bpp/issues/publikacja-instytucji-duplikaty))
- Rollbar: błędy konwersji DOCX (``DocxConversionError``) są teraz grupowane w jedno
  zgłoszenie per serwer, zamiast rozbijać się na dziesiątki osobnych itemów (treść
  raportu z nazwiskiem autora wyciekała do domyślnego fingerprintu Rollbara). ([#rollbar-docx-fingerprint](https://github.com/iplweb/bpp/issues/rollbar-docx-fingerprint))
- Publiczne API ``/api/v1/autor_jednostka/`` nie ujawnia już powiązań
  zatrudnienia (jednostka, daty, funkcja, identyfikator) autorów oznaczonych
  jako ukryci (``pokazuj=False``) użytkownikom niezalogowanym. ([#sec-autor-jednostka-ukryci](https://github.com/iplweb/bpp/issues/sec-autor-jednostka-ukryci))
- Adminowa wyszukiwarka DjangoQL nie udostępnia już modelu użytkownika
  (``BppUser``) przez relację ``Autor.user`` — pola ``pbn_token``, ``email`` i
  ``is_superuser`` przestały być filtrowalne, co eliminowało możliwość
  odczytania cudzego tokenu PBN metodą blind-oracle. ([#sec-djangoql-admin-bppuser](https://github.com/iplweb/bpp/issues/sec-djangoql-admin-bppuser))
- Import plików XLSX odrzuca teraz nadmiernie duże pliki przed przetwarzaniem i
  wczytuje skoroszyt strumieniowo (tryb read-only), co zabezpiecza workera
  importu przed wyczerpaniem pamięci (OOM) na „grubym" pliku. ([#sec-import-rozmiar-readonly](https://github.com/iplweb/bpp/issues/sec-import-rozmiar-readonly))
- Naprawiono podatność stored-XSS w panelu administracyjnym „Przemapowanie prac
  autora": tytuł/źródło/wydawnictwo publikacji są teraz escapowane przy
  renderowaniu historii przemapowań. ([#sec-przemapuj-xss](https://github.com/iplweb/bpp/issues/sec-przemapuj-xss))
- Produkcja nie uruchomi się już po cichu z placeholderowym ``SECRET_KEY``
  (nieustawiona zmienna środowiskowa lub niezmieniony ``.env.docker``) —
  zamiast startować z publicznie znanym kluczem (ryzyko forgowania sesji i
  tokenów resetu hasła) proces przerywa start z czytelnym komunikatem. ([#sec-secret-key-guard](https://github.com/iplweb/bpp/issues/sec-secret-key-guard))
- Endpointy zapytań DjangoQL ``/api/v1/zapytanie/*`` są teraz objęte
  throttlingiem po użytkowniku, co ogranicza ryzyko przeciążenia bazy przez
  zalogowanego użytkownika wysyłającego wiele równoległych, kosztownych zapytań. ([#sec-zapytanie-throttling](https://github.com/iplweb/bpp/issues/sec-zapytanie-throttling))
- Biblioteki JavaScript i CSS są ładowane z serwera uczelni, a nie z zewnętrznych
  CDN-ów (unpkg.com, jsdelivr, cdnjs). Wcześniej lista wyników importu pracowników,
  ekran powiązań spoza pliku, importer publikacji, wykresy optymalizacji ewaluacji
  i ekran przemapowania źródła sięgały po pliki do sieci zewnętrznej — w sieciach
  bez dostępu do tych serwerów (VPN, firewall) strona potrafiła wisieć kilkadziesiąt
  sekund, zanim się wyświetliła. ([#self-hosting-assetow](https://github.com/iplweb/bpp/issues/self-hosting-assetow))
- Dodano barierę bazodanową (advisory lock, niezależną od Redisa) chroniącą
  dwa najgroźniejsze zadania — optymalizację z odpinaniem oraz odpinanie
  wszystkich sensownych możliwości — przed równoległym uruchomieniem po tym,
  jak rolling restart workera skasuje lock ``celery_singleton``. Duplikat
  przebiegu wycofuje się, zanim wejdzie w masowe odpinanie przypięć uczelni. ([#singleton-bariera-bazodanowa](https://github.com/iplweb/bpp/issues/singleton-bariera-bazodanowa))
- Status generowania metryk: częściowy indeks unikalny gwarantuje, że istnieje
  co najwyżej jeden wiersz bez przypisanej uczelni. Wcześniej dwa równoległe
  żądania mogły utworzyć dwa takie wiersze, po czym analiza odpinania publikacji
  zwracała błąd 500 aż do ręcznego posprzątania bazy. Migracja usuwa nadmiarowe
  wiersze, jeśli już powstały. ([#statusgenerowania-null](https://github.com/iplweb/bpp/issues/statusgenerowania-null))
- Synchroniczny eksport XLSX szczegółów raportu slotów uczelni dostał limit
  wierszy (jak pozostałe raporty slotów): zamiast ryzykować wyczerpanie pamięci
  przy bardzo dużym raporcie, przy przekroczeniu progu zwraca czytelny komunikat
  z prośbą o zawężenie filtrów. Próg jest wyższy niż w pozostałych raportach, bo
  eksport całej uczelni jest z natury najszerszy. ([#uczelnia-export-limit](https://github.com/iplweb/bpp/issues/uczelnia-export-limit))
- Naprawiono błąd, przez który import słownika dyscyplin z PBN mógł zablokować
  się trwale. Brak unikalności UUID-ów powodował, że dwa równoległe importy
  tworzyły zduplikowany słownik lub dyscyplinę, a od tego momentu każdy kolejny
  import przerywał się błędem ``MultipleObjectsReturned`` — aż do ręcznego
  uporządkowania bazy danych. Migracja scala istniejące duplikaty (przepinając
  powiązania tłumacza dyscyplin) i zakłada brakujące ograniczenia unikalności. ([#unikalne-uuid-dyscyplin-pbn](https://github.com/iplweb/bpp/issues/unikalne-uuid-dyscyplin-pbn))
- Naprawiono wyciek scommitowanych danych między testami importu pracowników.
  Autouse fixture zdejmował na czas testu wskaźnik bieżącej pętli zdarzeń
  i przywracał go po — a ponieważ Django wybiera magazyn połączeń właśnie po
  tym wskaźniku (``asgiref.local.Local(thread_critical=True)``), zapisy testu
  trafiały na inne połączenie, poza jego transakcją, i commitowały się mimo
  ``django_db``. W testach liveops raportuje teraz przez ``MockProgress``,
  więc ścieżka ASGI (i cały problem) w ogóle się nie uruchamia. ([#wyciek-markera-petli](https://github.com/iplweb/bpp/issues/wyciek-markera-petli))
- Eksport XLSX raportów slotów (autor, ewaluacja, zerowy, upoważnienie PBN)
  buduje plik strumieniowo zamiast trzymać trzy kopie danych naraz w pamięci,
  a przy zbyt dużym raporcie zwraca czytelny komunikat z prośbą o zawężenie
  filtrów zamiast ryzykować wyczerpanie pamięci procesu. ([#xlsx-export-memory](https://github.com/iplweb/bpp/issues/xlsx-export-memory))
- Naprawiono błąd, przez który jednostki ukryte (``widoczna=False``, m.in.
  "Obca jednostka" skupiająca autorów obcych) zwracały 404 przez REST API,
  psując eksport bibliografii u konsumentów podążających za hiperłączami z
  autorów. Widoczność nie bramkuje już API — o dostępności jednostki przez API
  decyduje wyłącznie nowe pole ``nie eksportuj przez API`` (domyślnie wyłączone,
  czyli wszystkie jednostki są eksportowane). Redaktor może nim jawnie wykluczyć
  wybraną jednostkę z API. ([#api-jednostka-obca-404](https://github.com/iplweb/bpp/issues/api-jednostka-obca-404))
- Blokada zasobu po stronie PBN (HTTP 423) jest ponawiana, zamiast kończyć
  wysyłkę terminalnym błędem technicznym. Dotyczy też odpowiedzi 423 z ciałem
  w formacie JSON, których poprzednia wersja klienta nie rozpoznawała jako
  blokady. ([#pbn-423-ponawianie](https://github.com/iplweb/bpp/issues/pbn-423-ponawianie))
- Synchronizacja słownika dyscyplin z PBN nie trzyma już otwartej transakcji
  bazodanowej przez cały czas pobierania danych z PBN. Pobranie (remote) wykonuje
  się teraz przed otwarciem transakcji (wzorzec ``sync_dictionary`` z pakietu
  ``django-pbn-client``), a zapis leci atomowo — dłuższa niedostępność PBN nie
  blokuje już połączenia bazodanowego. ([#pbn-d3-sync-dictionary](https://github.com/iplweb/bpp/issues/pbn-d3-sync-dictionary))
- Widok 3D sieci powiązań autorów nie wywala się już na przeglądarkach bez
  WebGL-a: zamiast czarnego prostokąta i błędu w konsoli pokazuje komunikat
  z wyjaśnieniem i odsyłaczem do widoku 2D. Sieci powiązań (2D, 3D oraz
  zasilające je pliki JSON) zostały dodatkowo wyłączone spod indeksowania
  w ``robots.txt`` — dla robotów wyszukiwarek to sam koszt zapytań, bez
  żadnej treści do zaindeksowania. ([#rollbar4006](https://github.com/iplweb/bpp/issues/rollbar4006))
- Formularz „Zgłoś publikację" znów podpowiada jednostkę i dyscyplinę autora
  zalogowanym użytkownikom bez uprawnień redaktorskich. Endpoint, z którego
  korzysta ta podpowiedź — tylko czytający dane, niczego nie zapisujący —
  trafił przez pomyłkę pod bramkę uprawnień redaktorskich, więc taki
  użytkownik dostawał w tle błąd i tracił podpowiedź (po cichu, bo to
  zapytanie w tle). Dla niezalogowanych podpowiedź nadal nie działa — tak jak
  wcześniej.
- Import osób z API instytucji PBN radzi sobie z osobami, którym PBN zmienił
  identyfikator. ``polonUuid`` (identyfikator z POL-onu) jest stabilną
  tożsamością osoby, a ``personId`` PBN potrafi zmienić — np. po scaleniu
  zdublowanych profili. Import dopasowywał wpis wyłącznie po ``personId``,
  więc taka osoba rozbijała się o unikalność ``polonUuid`` i była pomijana;
  teraz jej wpis jest przepinany na nowy identyfikator. Osoby bez
  ``polonUuid`` są pomijane z czytelnym komunikatem w logu, zamiast trafiać
  do monitoringu jako „konflikt tożsamości".
- Klucz cytowania w eksporcie BibTeX znów zawiera nazwisko pierwszego autora —
  dotyczyło to prac doktorskich i habilitacyjnych oraz rekordów otwieranych
  bezpośrednio ze strony rekordu. Wcześniej klucz cichcem gubił nazwisko
  i zostawało samo ``<rok>_id<numer>``; wyjątek był połykany, więc eksport
  działał, tylko z gorszym kluczem.
- Monitoring błędów po stronie przeglądarki przestał zbierać zgłoszenia, na
  które nie da się zareagować: awarie pochodzące wyłącznie z obcych skryptów
  (np. widget dostępności ładowany z zewnętrznego serwera) oraz zdarzenia, które
  nie niosą ani lokalizacji, ani treści błędu. Błędy z kodu BPP są raportowane
  jak dotąd.
- Naprawiono cichy ReferenceError w produkcyjnym bundlu JS: funkcja
  ``dalLoadLanguage`` (polskie tłumaczenia autouzupełniania django-autocomplete-light /
  select2) była usuwana przez tree-shaking esbuilda, przez co pola autouzupełniania
  traciły polskie komunikaty. Loader języka jest teraz jawnie eksportowany na
  ``window`` w lokalnym wrapperze odpornym na tree-shaking.
- Podniesiono minimalną wersję ``pyasn1`` do 0.6.4 (podatności PYSEC-2026-3455,
  PYSEC-2026-3456, PYSEC-2026-3457 w zależności tranzytywnej).
- Przy wysyłce rekordu do PBN z panelu redagowania brakujące dane dają teraz
  konkretny komunikat („Musi być DOI lub adres WWW", „Brak odpowiednika języka
  w PBN") zamiast generycznego „Kod błędu: …". Dotyczy sytuacji, w których
  rekordu po prostu nie da się wysłać, dopóki nie uzupełni się danych —
  to nie jest awaria systemu i nie jest już jako awaria zgłaszane.
- Przypięto wersję ``uv`` we wszystkich workflow-ach CI (``setup-uv`` bez
  ``version`` brał „latest", przez co gate ``uv.lock in sync`` potrafił
  zaświecić się na czerwono na gałęzi, która nie ruszała zależności —
  ten sam lockfile przechodził na uv 0.11.29, a padał na 0.11.31).
- Rollbar: błędy "nie znaleziono strony" (``Http404``) są teraz grupowane w jedno
  zgłoszenie per serwer i widok, zamiast zakładać osobne zgłoszenie dla każdego
  nieistniejącego adresu odwiedzonego przez roboty indeksujące. Przy okazji
  zgłoszenia rozróżniają teraz uczelnie po adresie, pod którym faktycznie
  wystąpiły — istotne przy instalacjach obsługujących wiele uczelni naraz.
- Rozdziały z wydawnictwem nadrzędnym pobranym z PBN pokazują teraz to
  wydawnictwo w opisie bibliograficznym ("W: tytuł"). Opis bibliograficzny
  przestał być trzymany w bazie (dbtemplates) — jest brany wprost z aktualnego
  szablonu na dysku, więc poprawki szablonu działają od razu po aktualizacji,
  bez ręcznej synchronizacji (FD#329).
- Usunięto fałszywy alarm w monitoringu błędów, zgłaszany przy kasowaniu autora.
  Zachowanie samego kasowania nie ulega zmianie.
- W publicznym formularzu zgłaszania publikacji znów działa automatyczne
  podpowiadanie jednostki i dyscypliny po wybraniu autora. Endpoint
  ``/bpp/api/ostatnia-jednostka-i-dyscyplina/`` przestał wymagać uprawnień
  redaktorskich, zalogowania oraz tokenu CSRF — niczego nie zmienia, tylko
  odczytuje dane dostępne publicznie także na stronie autora, a zgłaszać
  publikacje mogą również osoby niezalogowane. Wcześniej podpowiedź znikała
  po cichu (bez komunikatu), bo blokada trafiała w zapytanie AJAX.
- Zgłoszenia błędów wysyłane do monitoringu znów zawierają linie kodu w miejscu
  awarii. Reguła maskowania danych wrażliwych obejmowała pole o nazwie ``code``,
  a pod tą samą nazwą biblioteka monitoringu przechowuje linię kodu źródłowego
  każdej ramki śladu wywołań — od 11 lipca 2026 skutkowało to zamazywaniem
  całych śladów wywołań i utrudniało diagnostykę. Kody autoryzacyjne OAuth są
  nadal maskowane, również w adresach URL i zmiennych lokalnych.
- ``make build`` buduje teraz lokalny obraz developerski ``bpp_testserver:dev`` —
  ten, którym ``docker-compose.yml`` uruchamia wszystkie serwisy aplikacyjne,
  czyli jedyny budowany obraz, jaki cokolwiek lokalnie odpala. Wcześniej nie miał
  on nawet targetu w ``docker-bake.hcl``, więc ``make build`` kończył się na
  zielono, odświeżywszy wyłącznie sześć obrazów produkcyjnych, których lokalnie
  nie uruchamia nic. Obraz starzał się w nieskończoność, a ponieważ compose
  podkłada bind-mountem świeże ``./src`` pod jego stary ``/opt/venv``, kod
  z dzisiaj spotykał zależności sprzed tygodnia (objaw: ``ModuleNotFoundError``
  na pakiecie dodanym do ``pyproject.toml`` już po zbudowaniu obrazu).

  Obrazy produkcyjne przeniesiono pod ``make build-production``, a dawne
  zachowanie ``make build`` (wszystko naraz) jest dostępne jako ``make
  build-all``. ``PUSH_TO_REGISTRY=true make build`` nie kończy się już cichym
  niewypałem, tylko błędem odsyłającym do ``build-production``.

### Dokumentacja

- Test inwalidacji cache'a strony głównej po zapisie Uczelni biegnie teraz
  na realnym backendzie (``LocMemCache``) i sprawdza SKUTEK zamiast mocka
  ``cache.delete``. Dowodzi pełnej ścieżki: pierwsze żądanie zapisuje kontekst,
  zapis Uczelni faktycznie unieważnia klucz, kolejne żądanie dostaje nową
  nazwę zamiast zapamiętanej starej. Dołożono warunek kontrolny (zmiana z
  pominięciem sygnału zostawia starą wartość w cache), który pada, gdyby cache
  przestał działać. Inwalidacja działa poprawnie — bug nie ujawniony. ([#cache-test-inwalidacja-uczelnia-realny-backend](https://github.com/iplweb/bpp/issues/cache-test-inwalidacja-uczelnia-realny-backend))
- Test rozdzielności cache'a per-host dla ``robots.txt`` biegnie teraz na
  realnym backendzie (``LocMemCache``) zamiast na wyłączonym ``DummyCache``.
  Wcześniej przechodził trywialnie — nie dowodził, że ``cache_page`` nie
  przecieka między domenami multi-hosted. Dołożono warunek kontrolny
  (trafienie w cache przy powtórzonym żądaniu), który realnie pada, gdy
  cache przestaje działać. ([#cache-test-robots-realny-backend](https://github.com/iplweb/bpp/issues/cache-test-robots-realny-backend))
- ``make cerif-validate`` nie wymaga już Mavena ani JDK — pobiera gotowego
  JAR-a walidatora euroCRIS z wydań https://github.com/iplweb/openaire-cris-validator
  albo uruchamia go z obrazu ``iplweb/cerif-validator``. Wystarczy JRE 17+
  lub Docker. ([#cerif-validator-artefakt](https://github.com/iplweb/bpp/issues/cerif-validator-artefakt))
- Guard izolacji bazy pod xdist dostał drugą sondę — na teardownie testu, po
  pełnej finalizacji fixture'ów. W przeciwieństwie do dotychczasowej sondy
  setupowej (która wskazywała sprawcę heurystycznie, jako „poprzedni test DB")
  ta wskazuje go wprost: brudne tabele na własnym teardownie znaczą, że
  zostawił je ten właśnie test. ``BPP_LEAK_GUARD_STRICT=1`` zamienia raport
  w twardy błąd. ([#leak-guard-teardown](https://github.com/iplweb/bpp/issues/leak-guard-teardown))
- Usunięto trzy zbędne shimy zgodności (``pbn_api.const``, ``pbn_api.utils``,
  ``pbn_api.client.transport``) — czyste re-eksporty z pakietów PBN. Kod importuje
  teraz stałe, helpery słownikowe i transport wprost z ``pbn_client`` (spójnie z
  resztą kodu po ekstrakcji). Warstwa zgodności ``pbn_api.exceptions`` oraz baza
  modeli ``pbn_api.models.base`` pozostają (mają zawartość BPP-specific / stanowią
  punkt rozszerzeń). ([#pbn-slim-shims](https://github.com/iplweb/bpp/issues/pbn-slim-shims))

### Usprawnienie

- Publiczne API (``/api/v1/``): usunięto problem N+1 na endpointach listowych.
  Listy wydawnictw ciągłych i zwartych, patentów, autorów, źródeł, nagród oraz
  przypisań autorów wykonywały dotąd od jednego do trzech dodatkowych zapytań
  NA KAŻDY wiersz strony (pola tekstowe relacji: status korekty, tryb dostępu /
  wersja tekstu / licencja OpenAccess, typ odpowiedzialności, zasięg źródła,
  obiekt nagrody, jednostki autora). Liczba zapytań nie zależy już od liczby
  zwróconych rekordów — np. lista wydawnictw ciągłych z czterema rekordami
  zeszła z 23 do 11 zapytań.

  Dodatkowo parametr ``?limit=`` ma teraz twardy górny limit 500 rekordów na
  żądanie (wcześniej dowolna wartość, także anonimowo), a autoryzowane
  ``/api/v1/zapytanie/rekord/`` przestało pobierać indeks wyszukiwania
  pełnotekstowego i kilkadziesiąt zbędnych kolumn dla każdego wiersza. ([#api-n-plus-jeden](https://github.com/iplweb/bpp/issues/api-n-plus-jeden))
- Strony przeglądania autora, jednostki, źródła i uczelni są teraz cache'owane dla anonimów (odciążenie ruchu). Formularz „szukaj publikacji" celuje w widok ``BuildSearch`` oznaczony ``@csrf_exempt`` (zapisuje wyłącznie do własnej sesji odwiedzającego), dzięki czemu szablony nie renderują już ``{% csrf_token %}`` i wchodzą do współdzielonego cache'a publicznego. ([#browse-csrf-exempt-cache](https://github.com/iplweb/bpp/issues/browse-csrf-exempt-cache))
- Publiczne strony przeglądania (lata, rok, listy autorów, źródeł i jednostek
  oraz strona rekordu) są zapamiętywane w cache'u HTTP dla użytkowników
  niezalogowanych — ścina to ruch robotów indeksujących z bazy danych. Cache
  jest izolowany per domena (multi-hosted: treść jednej uczelni nigdy nie
  trafi pod domenę innej) oraz per stan zgody na ciasteczka (osoba, która
  odmówiła zgody, nigdy nie dostanie strony z włączoną analityką), omija
  użytkowników zalogowanych w obie strony, a zapis danych w panelu
  administracyjnym unieważnia go natychmiast. ([#cache-http-anonim](https://github.com/iplweb/bpp/issues/cache-http-anonim))
- Zapis konferencji nie unieważnia już cache'u publicznych stron przeglądania.
  Nazwa konferencji nie jest renderowana na żadnej z tych stron, a integrator
  PBN zapisuje każdą konferencję bezwarunkowo — w efekcie każdy przebieg
  integratora zerował cały cache i strony publiczne startowały po nim na zimno. ([#cache-publiczny-bez-konferencji](https://github.com/iplweb/bpp/issues/cache-publiczny-bez-konferencji))
- Eksport danych w formacie CERIF-XML zgodnym z wytycznymi euroCRIS/OpenAIRE
  (OpenAIRE Guidelines for CRIS Managers 1.2.0). Nowy endpoint OAI-PMH wystawia
  publikacje, osoby, jednostki organizacyjne, patenty i konferencje, co pozwala
  zarejestrować instalację w rejestrze DRIS oraz w infrastrukturze OpenAIRE. ([#cerif-export](https://github.com/iplweb/bpp/issues/cerif-export))
- Słowniki BPP (charaktery formalne, rodzaje praw patentowych, języki, tryby
  Open Access) mają uzupełnione odpowiedniki w słownikach kontrolowanych
  używanych przez eksport CERIF/OpenAIRE. Uzupełnienie obejmuje przypadki
  jednoznaczne i nie nadpisuje wartości wpisanych wcześniej ręcznie; pozycje
  wymagające decyzji merytorycznej wypisuje polecenie ``cerif_raport_mapowan``. ([#cerif-mapowania](https://github.com/iplweb/bpp/issues/cerif-mapowania))
- W ustawieniach Uczelni można wyłączyć eksport danych osób do CERIF/OpenAIRE.
  Po wyłączeniu zestaw „openaire_cris_persons" pozostaje pusty, a autorzy
  pojawiają się w opisach publikacji wyłącznie jako imię i nazwisko — bez
  własnych rekordów, identyfikatorów ORCID i historii zatrudnienia. Powiązanie
  publikacji z jednostką uczelni pozostaje bez zmian. ([#cerif-osoby-przelacznik](https://github.com/iplweb/bpp/issues/cerif-osoby-przelacznik))
- Identyfikatory ROR (Research Organization Registry) uczelni i jednostek są
  sprawdzane przy zapisie — identyfikator ma wbudowaną sumę kontrolną, więc
  literówka zostaje odrzucona od razu, zamiast objawić się brakiem powiązania
  w OpenAIRE. Nowe polecenie ``cerif_ustaw_ror`` pokazuje stan identyfikatorów
  wszystkich uczelni i podpowiada kandydatów z rejestru ROR po nazwie. ([#cerif-ror](https://github.com/iplweb/bpp/issues/cerif-ror))
- Przyspieszono workflowy GitHub Actions przez odchudzenie obrazu testowego,
  równoległe skanowanie zależności i aktualizowanie baseline bez pełnego
  odtwarzania migracji. ([#ci-workflows-speed](https://github.com/iplweb/bpp/issues/ci-workflows-speed))
- Statyki (JS/CSS) nie są już unieważniane w cache przeglądarki przy każdym
  wydaniu. Katalog wyjściowy django-compressor przestał zawierać numer wersji
  (``CACHE-{VERSION}`` → ``CACHE``); pliki i tak są nazywane hashem swojej
  treści, więc ścieżka zmienia się tylko wtedy, gdy realnie zmieni się JS/CSS —
  deploy bez zmian we front-endzie oszczędza użytkownikom ~305 KB gzip zbędnego
  pobierania. ([#compress-output-dir-hash](https://github.com/iplweb/bpp/issues/compress-output-dir-hash))
- Oficjalne obrazy Docker wykorzystują cache niezmienionych warstw zależności,
  odświeżany co tydzień, co skraca kolejne buildy bez utrwalania starych pakietów. ([#docker-build-cache](https://github.com/iplweb/bpp/issues/docker-build-cache))
- Higiena zadań w tle i retencji danych:

  * długo działające zadania cykliczne (przeliczanie powiązań autorów, skan
    duplikatów autorów, automatyczna przebudowa cache dopasowań PBN) dostały
    limity czasu i blokadę pojedynczej instancji — zawieszone zadanie nie
    zablokuje już slotu workera na 6 godzin;
  * skanowanie duplikatów autorów dostało dodatkowo barierę w bazie danych:
    przebieg wycofuje się, gdy inny już trwa, i to ZANIM skasuje dotychczasowe
    wyniki. Sama blokada w Redisie nie wystarczała, bo restart dowolnego
    workera ją zwalniał. Porzucone przebiegi (po ubitym workerze) są
    automatycznie przeterminowywane, więc nie blokują skanowania na zawsze;
  * przeliczanie powiązań autorów buduje wynik w tabeli tymczasowej i dopiero
    gotowy przepisuje do tabeli docelowej — czas, przez który tabela powiązań
    jest zablokowana dla zapisów, skrócił się z całego przeliczania do samego
    przepisania wierszy (na ścieżce zadania cyklicznego);
  * dobowa przebudowa cache dopasowań PBN przesunięta z 3:30 na 4:30, żeby nie
    startowała równocześnie z porządkowaniem kolejności rekordów;
  * nieudane próby logowania (django-axes) są kasowane po 90 dniach — dotąd
    wpisy generowane przez boty skanujące panel administracyjny zostawały
    w bazie bezterminowo;
  * pliki XLS importu pracowników są wreszcie kasowane zgodnie z ustawioną
    retencją — komenda istniała, ale nic jej nie uruchamiało;
  * naprawiono wpis harmonogramu czyszczenia kolejki eksportu do PBN, który
    wskazywał na nieistniejącą nazwę zadania i przez to nigdy się nie wykonywał.

  ([#higiena-zadan-w-tle](https://github.com/iplweb/bpp/issues/higiena-zadan-w-tle))
- Import list IF przeniesiony z long_running na django-liveops: postęp
  importu na żywo przez WebSocket, spójny z pozostałymi importerami. ([#import-list-if-liveops](https://github.com/iplweb/bpp/issues/import-list-if-liveops))
- Import z POLON i import absencji przeniesiono ze starego mechanizmu
  ``long_running`` na ``django-liveops``: postęp na żywo przez WebSocket +
  HTMX, anulowanie i ponawianie operacji, wynik renderowany bez odświeżania
  strony. Zachowano wielohostowe zawężanie importu POLON do uczelni oraz
  domknięcie podglądu zapisem do bazy. ([#import-polon-liveops](https://github.com/iplweb/bpp/issues/import-polon-liveops))
- Lista importów POLON pokazuje teraz tabelę ze statystykami każdego importu:
  ile wierszy miał plik, ilu autorów dotyczyło uczelni, ilu dopasowano do bazy,
  ile wierszy zmieniono, ile zakończyło się błędem oraz ilu autorów kwalifikuje
  się do odpięcia. Nazwa pliku jest skracana (pełna widoczna w dymku), a rok
  importu widoczny wprost na liście. ([#import-polon-statystyki-listy](https://github.com/iplweb/bpp/issues/import-polon-statystyki-listy))
- Lista wyników importu pracowników jest stronicowana po stronie serwera, a filtry
  (rodzaj dopasowania, wyszukiwanie tekstowe, stan pola) działają na całym
  imporcie, a nie tylko na widocznej stronie. Wyszukiwanie obejmuje też imiona,
  poprzednie nazwiska i ORCID autora oraz nazwę jego aktualnej jednostki. ([#import-pracownikow-paginacja](https://github.com/iplweb/bpp/issues/import-pracownikow-paginacja))
- Przyspieszono wyszukiwanie i przeglądanie danych dzięki poprawkom indeksów w
  bazie: indeksy pełnotekstowe autorów, źródeł, jednostek, patentów, prac
  doktorskich i habilitacyjnych oraz wydawnictw ciągłych i zwartych przeniesiono
  z GiST na GIN (na zrzucie produkcyjnym analogiczna zmiana dla rekordów dała
  przyspieszenie od 1,7× do 19,6× zależnie od kształtu zapytania), usunięto
  zduplikowane indeksy GiST autorów i źródeł, dodano indeksy funkcyjne pod
  przeglądanie alfabetyczne A–Z (autorzy, źródła, jednostki) oraz brakujący
  indeks na dacie zdarzeń w dzienniku zmian. ([#indeksy-gin-i-funkcyjne](https://github.com/iplweb/bpp/issues/indeksy-gin-i-funkcyjne))
- Ścieżkę ASGI liveops (``WebProgress`` → channel layer → odbiór komunikatu)
  pokrywa teraz test integracyjny na realnym Redisie. Testy jednostkowe
  raportują postęp przez ``MockProgress``, więc bez tego testu transport
  nie byłby w ogóle sprawdzany. ([#liveops-asgi-test](https://github.com/iplweb/bpp/issues/liveops-asgi-test))
- Import list ministerialnych korzysta teraz z pakietu ``django-liveops``
  (podgląd postępu na żywo przez WebSocket + HTMX) zamiast wewnętrznej
  aplikacji ``long_running``. Routing live/cancel/restart jest generyczny
  (``op_type`` = ``<app_label>.<model_name>``) i mieszka w samym pakiecie
  liveops, więc konwersja kolejnych importów nie wymaga żadnej warstwy
  pośredniej po stronie BPP. ([#liveops-import-list-ministerialnych](https://github.com/iplweb/bpp/issues/liveops-import-list-ministerialnych))
- Nowy typ raportu „tabela krzyżowa" w wyszukiwarce Multiseek: grupowanie
  wyników (oraz prac autora) w formie pivota — wybierany wymiar wierszy
  i kolumn (rok, charakter, typ, jednostka, dyscyplina, koszyk punktów PK,
  język, autor, źródło) oraz metryka w komórce (liczba prac, suma punktów
  PK, Impact Factor, cytowań, punktacji wewnętrznej), z sumami brzegowymi
  i eksportem tabeli do XLSX/CSV. ([#multiseek-pivot](https://github.com/iplweb/bpp/issues/multiseek-pivot))
- Import pracowników: nowa opcja „Nadpisuj daty zatrudnienia (od/do)
  wartościami z pliku" (szuflada „Opcje zaawansowane"). Pozwala skorygować
  daty istniejących okresów zatrudnienia — np. po wcześniejszym imporcie
  pliku bez dat, który ostemplował wszystkich datą importu. Puste komórki
  niczego nie kasują; przed zapisem system pokazuje liczbę nadpisań i prosi
  o potwierdzenie. ([#nadpisywanie-dat-zatrudnienia](https://github.com/iplweb/bpp/issues/nadpisywanie-dat-zatrudnienia))
- Identyfikator repozytorium wystawiany przez endpoint OAI-PMH (``/oai/``)
  wynika teraz z konfiguracji uczelni: domyślnie z jej domeny, a opcjonalnie
  z nowego pola „Identyfikator repozytorium OAI-PMH" w danych uczelni. Dzięki
  temu w instalacji obsługującej kilka uczelni każda z nich ma własną,
  rozłączną przestrzeń identyfikatorów, a identyfikator można zachować mimo
  zmiany domeny serwisu. Doszedł też przełącznik „Udostępniaj endpoint
  OAI-PMH" (domyślnie włączony), pozwalający wyłączyć ten adres dla wybranej
  uczelni. ([#oai-identyfikator-repozytorium](https://github.com/iplweb/bpp/issues/oai-identyfikator-repozytorium))
- Główny bundle JavaScript jest teraz w pełni minifikowany (esbuild
  ``--minify``; wcześniej brakowało ``--minify-identifiers``, więc bundle
  woził pełne nazwy zmiennych). Rozmiar spadł z 921,5 KB do 785,4 KB
  (-136,2 KB, -14,8%), a po kompresji gzip — z 242,6 KB do 221,5 KB
  (-21,0 KB, -8,7%). Bundle ładowany jest render-blocking w ``<head>``,
  więc zysk dotyczy każdego wejścia na stronę.

  Przy okazji uodporniono na minifikację łatę eksportującą globalną
  przestrzeń nazw ``yl`` z django-autocomplete-light. Dotąd dopasowywała
  ona sztywną nazwę ``yl2``, którą ``--minify-identifiers`` zmienia — bez
  poprawki autouzupełnianie (select2) w panelu administracyjnym przestałoby
  działać. Łata dopasowuje teraz kształt deklaracji zamiast nazwy, a build
  przerywa się z czytelnym błędem, jeśli nie uda się jej zaaplikować. ([#odchudzenie-bundla-js](https://github.com/iplweb/bpp/issues/odchudzenie-bundla-js))
- Narzędzie diagnostyczne ``pbn_test_wysylka_interaktywna`` korzysta teraz z
  pakietowych helperów ``pbn_client`` do dekodowania identyfikatora publikacji
  (``decode_publication_object_id``) oraz porównywania oświadczeń
  (``diff_statements`` + ``statement_key_*``). Przy niejednoznacznej odpowiedzi
  PBN (lista różna od jednego elementu) narzędzie głośno sygnalizuje błąd i pyta
  o kontynuację zamiast po cichu jechać dalej. ([#pbn-adopt-statement-helpers](https://github.com/iplweb/bpp/issues/pbn-adopt-statement-helpers))
- Ujednolicono parsowanie błędów wysyłki do PBN. Czysty, wersjonowany kontrakt
  błędów (``ErrorRecord`` + ``parse``/``serialize``) trafił do pakietu
  ``pbn-client`` (0.2.1), a wszystkie miejsca wyświetlania w BPP (kolejka
  eksportu, widoki detalu, panel admina ``SentData``) korzystają teraz z niego
  jako cienkie adaptery — znika kilka kruchych, rozjeżdżających się parserów.
  Poprawia to m.in. błąd wyświetlania błędów o payloadzie liczbowym oraz kruchy
  skrót w panelu admina; readery rozumieją już nowy format v1 (reader-first). ([#pbn-error-record](https://github.com/iplweb/bpp/issues/pbn-error-record))
- Wydzielono komunikację z PBN i generyczny zapis danych Django do samodzielnych
  pakietów ``pbn-client`` oraz ``django-pbn-client`` publikowanych na PyPI; BPP
  zależy od nich jak od każdej innej zależności (bez katalogu ``packages/``). ([#pbn-klienci-workspace](https://github.com/iplweb/bpp/issues/pbn-klienci-workspace))
- Codzienny alarm o błędach technicznych w kolejce eksportu do PBN wskazuje
  konkretne wpisy — numer, rekord, powód zatrzymania i link do panelu
  administracyjnego — zamiast samego licznika. ([#pbn-kolejka-alarm-wpisy](https://github.com/iplweb/bpp/issues/pbn-kolejka-alarm-wpisy))
- Normalizacja danych osobowych autora z PBN (``lastName``/``familyName`` oraz
  ``firstName``/``givenNames``/``name``) korzysta teraz z ``pbn_client.normalize_author_name``
  — jedno źródło prawdy dla niespójnych kształtów PBN, obejmujące także pole
  ``familyName``, którego wcześniejsza normalizacja rekordu PBN nie rozpoznawała. ([#pbn-normalize-author](https://github.com/iplweb/bpp/issues/pbn-normalize-author))
- ``pobierz_mongodb`` przyjmuje teraz parametr ``on_error``: ``"raise"`` (domyślne,
  dotychczasowe fail-fast — błąd zapisu jednego rekordu przerywa cały import) lub
  ``"skip"`` (deleguje do pakietowego ``download_to_model`` — zły rekord jest
  logowany i liczony, a import reszty listy kończy się; zwraca
  ``DownloadResult(processed, errored)``). Przydatne przy masowych synchronizacjach,
  gdzie pojedynczy zepsuty rekord nie powinien przerywać całego przebiegu.
  Zachowanie domyślne bez zmian. ([#pbn-pobierz-mongodb-on-error](https://github.com/iplweb/bpp/issues/pbn-pobierz-mongodb-on-error))
- Rozpoznanie „publikacja nie istnieje w PBN” (HTTP 422 „was not exists!”)
  odbywa się teraz RAZ w endpoincie pakietu ``pbn_client``
  (``get_publication_by_id`` rzuca ``PublicationNotFound``), a nie jest
  duplikowane w BPP. ``BrakIDPracyPoStroniePBN`` jest aliasem
  ``PublicationNotFound`` (ta sama klasa), więc istniejące handlery działają bez
  zmian. Zwykły HTTP 404 świadomie NIE jest traktowany jako brak pracy (bywa
  przejściowy) i nie kasuje lokalnego cache'u publikacji. ([#pbn-publication-not-found](https://github.com/iplweb/bpp/issues/pbn-publication-not-found))
- Usunięto wielokrotnie powtarzane zapytania do bazy w publicznych szablonach
  (strona rekordu, jednostki i autora). Szablony odwoływały się po kilka razy do
  tych samych metod modelu (``autorzy_dla_opisu``, ``pracownicy``,
  ``wspolpracowali``, ``liczba_cytowan``, ``jednostki_gdzie_ma_publikacje``,
  podjednostki, streszczenia, metryki ewaluacyjne), a każde odwołanie budowało
  świeży queryset, czyli osobne odpytanie warstwy danych. Dane są teraz materializowane
  raz — przez ``prefetch_related`` w widoku, przekazanie gotowych list przez
  kontekst oraz ``{% with %}`` w szablonach. Lista pracowników jednostki dostała
  dodatkowo ``select_related("aktualna_funkcja")``.

  Poniższe liczby zmierzono na konfiguracji testowej, czyli przy WYŁĄCZONYM
  cacheops (``CACHEOPS_ENABLED = False`` w ``settings/test.py``). Na produkcji
  ``bpp.jednostka`` oraz ``bpp.wydawnictwo_ciagle_streszczenie`` są w ``CACHEOPS``
  (``get``/``fetch``/``count``/``exists``), więc część usuniętych zapytań trafiała
  tam do Redisa, a nie do PostgreSQL — realny zysk dla strony strukturalnej
  jednostki i dla streszczeń będzie odpowiednio mniejszy. Wartości pokazują skalę
  powtórzeń, a nie gwarantowane przyspieszenie produkcyjne (rekord z 6 autorami;
  jednostka z 12 pracownikami; jednostka strukturalna z 4 podjednostkami; autor
  z 3 pracami i 3 metrykami):

  * strona rekordu: 43 → 41 zapytań ogółem; lista autorów opisu 4 → 1,
    streszczenia 6 → 1;
  * strona jednostki (lista pracowników): 35 → 27 zapytań ogółem; ``bpp_autor``
    9 → 4, ``bpp_autor_jednostka`` 4 → 1;
  * strona jednostki (struktura podjednostek): 53 → 33 zapytania ogółem;
    ``bpp_jednostka`` 16 → 5;
  * strona autora: 39 → 33 zapytania ogółem; agregat cytowań 3 → 2, metryki
    ewaluacyjne 5 → 1, jednostki autora 2 → 1.

  ([#powtarzane-zapytania-szablony-publiczne](https://github.com/iplweb/bpp/issues/powtarzane-zapytania-szablony-publiczne))
- Strony przeglądania (Autorzy, Źródła, Jednostki) otwierają się znacznie
  szybciej. Licznik obiektów i rządek dostępnych liter były przeliczane od
  nowa przy każdym wejściu, skanując całą tabelę — teraz liczą się raz i są
  zapamiętywane do najbliższej zmiany danych. Na bazie 68 tys. autorów
  wejście na „Autorzy → wszyscy" skróciło się z 410 ms do 56 ms (7,4×). ([#przegladanie-zliczenia-z-cache](https://github.com/iplweb/bpp/issues/przegladanie-zliczenia-z-cache))
- W ustawieniach Uczelni można teraz wyłączyć REST API (``/api/v1/``) oraz
  eksport CERIF/OpenAIRE. Oba interfejsy są domyślnie włączone, więc dotychczasowe
  wdrożenia nie zmieniają zachowania. Po wyłączeniu endpointy zwracają błąd 404. ([#przelaczniki-api](https://github.com/iplweb/bpp/issues/przelaczniki-api))
- Raport slotów uczelni (``RaportSlotowUczelnia``) działa teraz na
  django-liveops: pasek postępu na żywo przez WebSocket/HTMX, możliwość
  anulowania, a po zakończeniu automatyczne przejście do tabeli wyników.
  Zachowane zawężenie per-uczelnia oraz owner-scoping listy, wyników i API v1. ([#raport-slotow-liveops](https://github.com/iplweb/bpp/issues/raport-slotow-liveops))
- Wyszukiwanie zapytaniem (DjangoQL) pozwala teraz wyeksportować listę
  autorów do CSV/XLSX — obok danych kadrowych (jednostka, tytuł, ORCID, PBN
  UID i inne) plik zawiera liczbę prac, Σ slotów i Σ pkdaut dla każdego
  autora. ([#zapytanie-eksport-autorow](https://github.com/iplweb/bpp/issues/zapytanie-eksport-autorow))
- Wyszukiwanie zapytaniem (DjangoQL) pozwala teraz wybrać postać wyniku
  (rekordy, lista, tabela, punktacja, BibTeX) i wyeksportować wyniki do CSV,
  XLSX, HTML, DOCX oraz BibTeX-a — tak jak multiwyszukiwarka. ([#zapytanie-eksporty](https://github.com/iplweb/bpp/issues/zapytanie-eksporty))
- Tabela krzyżowa dla autorów dostała metryki bibliometryczne — „liczba prac",
  „Σ slotów" i „Σ pkdaut" — wraz z przekrojami po roku publikacji, dyscyplinie,
  jednostce przy pracy, typie odpowiedzialności i charakterze formalnym oraz
  czterema nowymi presetami (produktywność jednostek, ranking slotowy autorów,
  udziały dyscyplinowe, wkład punktowy jednostek). ([#zapytanie-pivot-autor-metryki-bibliometryczne](https://github.com/iplweb/bpp/issues/zapytanie-pivot-autor-metryki-bibliometryczne))
- Wyszukiwanie zapytaniem (DjangoQL) pozwala teraz przedstawić wynik jako tabelę
  krzyżową — z wyborem wymiaru wiersza, kolumny i miary, dokładnie tak jak w
  wyszukiwaniu formularzowym — oraz wyeksportować samą macierz do CSV i XLSX. ([#zapytanie-tabela-krzyzowa](https://github.com/iplweb/bpp/issues/zapytanie-tabela-krzyzowa))
- Tabela krzyżowa w wyszukiwaniu zapytaniem (DjangoQL) działa teraz także dla
  modelu Autor (kartoteka kadrowa: jednostka, tytuł, ORCID, PBN UID i inne),
  razem z eksportem macierzy do CSV/XLSX i gotowymi presetami w sekcji pomocy. ([#zapytanie-tabela-krzyzowa-autorzy](https://github.com/iplweb/bpp/issues/zapytanie-tabela-krzyzowa-autorzy))
- Przyspieszenie strony głównej oraz list autorów, źródeł i jednostek: usunięto
  zbędne ``SELECT DISTINCT`` z zapytań przeglądania. Deduplikacja jest teraz
  dokładana tylko tam, gdzie filtr faktycznie łączy tabele mogące zwielokrotnić
  wiersze (tryb wielouczelniany), a nie bezwarunkowo — dzięki temu licznik
  publikacji i lista ostatnio zmienionych rekordów korzystają z indeksów zamiast
  przetwarzać całą tabelę.

  Przy okazji poprawiono zawyżone liczby publikacji na stronie „Lata": w
  instalacjach wielouczelnianych publikacja z kilkoma wpisanymi autorstwami tej
  samej uczelni była liczona wielokrotnie, więc licznik przy roku pokazywał
  więcej pozycji, niż faktycznie znajdowało się na liście. ([#zbedny-distinct-przegladanie](https://github.com/iplweb/bpp/issues/zbedny-distinct-przegladanie))
- Na formularzu zgłaszania publikacji weryfikacja ALTCHA jest teraz na górze,
  a kafelki wyboru rodzaju publikacji pojawiają się dopiero po jej zakończeniu —
  usuwa to możliwość kliknięcia zanim weryfikacja się policzy. ([#zglos-captcha-gating](https://github.com/iplweb/bpp/issues/zglos-captcha-gating))
- Nowy raport „kompletność danych POL-on" (menu *ewaluacja*, dla redaktorów
  danych): wskazuje, przy którym pracowniku i w którym rekordzie brakuje danych
  wymaganych przez § 2 ust. 10 rozporządzenia MNiSW z 16 czerwca 2026 r.
  (Dz. U. 2026 poz. 811). Zestawienie zbiorcze pokazuje autorów posortowanych
  malejąco po brakach wymaganych, a widok szczegółów wypisuje przy każdym
  rekordzie naruszone wymogi wraz z podstawą prawną i linkiem prosto do
  formularza edycji. Raport odróżnia dane wymagane bezwarunkowo od tych, których
  rozporządzenie żąda tylko „jeżeli posiada" — te drugie liczone są osobno i nie
  zawyżają pilności. Zakres raportu to lata **od 2026 wzwyż**: górna granica
  pozostaje otwarta, dopóki MEiN nie ogłosi długości nowego okresu ewaluacyjnego,
  żeby raport nie przestał po cichu widzieć najnowszych rekordów. ([#fd437](https://github.com/iplweb/bpp/issues/fd437))
- Marker „[❌ USUNIĘTY]" w reprezentacji tekstowej lustrzanych obiektów PBN
  (instytucje, publikacje, konferencje, wydawcy, czasopisma, naukowcy) korzysta
  teraz ze wspólnego helpera ``with_deleted_marker`` z pakietu
  ``django-pbn-client`` — koniec sześciu zduplikowanych bloków ``if is_deleted``. ([#pbn-a2-deleted-marker](https://github.com/iplweb/bpp/issues/pbn-a2-deleted-marker))
- BPP adoptuje API paczek PBN w wersji 0.2: property ``is_deleted`` zamiast
  magic-stringa ``status == "DELETED"`` w modelach PBN, ``is_valid_object_id``
  z ``pbn_client`` jako implementacja ``check_mongoId`` oraz
  ``get_or_download`` z ``django_pbn_client`` w funkcjach ``ensure_*``
  integratora — usuwając zduplikowany kod przy zachowaniu identycznego
  zachowania. ([#pbn-adopt-api-02](https://github.com/iplweb/bpp/issues/pbn-adopt-api-02))
- Optymalizacje wydajności warstwy requestu: ``NotificationsMiddleware`` nie
  wykonuje już pełnoskanowego ``UPDATE`` na tabeli wiadomości przy każdym
  requeście zalogowanego użytkownika (odsiew tanim zapytaniem po
  zaindeksowanym ``user_id``), a cache ``cacheops`` objął rozstrzyganie
  domena→``Site``, grupy uprawnień oraz słowniki (tytuł, język, typ KBN,
  charakter formalny, funkcja autora, dyscyplina naukowa). Konferencje
  celowo pozostają poza ``cacheops`` — integrator PBN zapisuje każdy rekord
  bezwarunkowo, więc cache generowałby tysiące inwalidacji na przebieg. ([#wydajnosc-p0](https://github.com/iplweb/bpp/issues/wydajnosc-p0))
- Rejestracje klientów MCP, które nigdy nie doszły do skutku (użytkownik zamknął
  kartę, przerwane logowanie, narzędzie testowe), są odtąd automatycznie
  sprzątane po tygodniu — tabela aplikacji OAuth nie rośnie już bez ograniczeń.
  Aplikacje realnie używane, z ważnym tokenem lub trwającym logowaniem, są
  nietykalne. Ręczne uruchomienie: `usun_osierocone_aplikacje_oauth`
  (z `--dry-run` do samego policzenia). ([#656](https://github.com/iplweb/bpp/issues/656))
- Nowa encja "projekt badawczy" wraz z zespołem projektu. Numery grantów
  można teraz przypiąć do projektu, a projekty wychodzą w eksporcie
  CERIF-XML w zestawie ``openaire_cris_projects``. ([#701](https://github.com/iplweb/bpp/issues/701))
- Nowa encja "finansowanie" wraz ze słownikiem instytucji finansujących
  (z identyfikatorami ROR i Crossref Funder ID). Finansowanie projektów
  wychodzi w eksporcie CERIF-XML w zestawie ``openaire_cris_funding``.
  Kwoty są eksportowane wyłącznie po włączeniu opcji w ustawieniach uczelni. ([#702](https://github.com/iplweb/bpp/issues/702))
- CI: testy przeglądarkowe (Playwright) są ponawiane raz przy porażce
  (``pytest-rerunfailures``), a pull obrazów Docker (``iplweb/bpp_dbserver``,
  ``redis``, test-runner) ma retry z backoffem. Redukuje szum CI z flake'ów
  Playwrighta i timeoutów rejestru, nie maskując przy tym niedeterminizmu w
  testach jednostkowych — retry jest zawężony wyłącznie do testów z markerem
  ``playwright``.
- Motywy demonstracyjne w ``create_demo_data`` wzbogacono o czarne
  charaktery. Do puli generowanych autorów dołączyli wrogowie: w motywie
  „Wiedźmin" (m.in. Vilgefortz, Emhyr var Emreis, Leo Bonhart), w motywie
  „Harry Potter" — śmierciożercy i inni złoczyńcy (m.in. Voldemort,
  Bellatrix Lestrange, Dolores Umbridge), a w motywie „Disney" — klasyczni
  złoczyńcy (m.in. Jafar, Skaza, Urszula, Cruella de Mon).
- Nowa zmienna środowiskowa ``DJANGO_BPP_ROLLBAR_IGNORE_SMTP_AUTH_ERRORS``
  (domyślnie wyłączona) pozwala wyciszyć w monitoringu błędów zgłoszenia
  o odrzuconych poświadczeniach serwera poczty na konkretnej instalacji.
  Do użycia tam, gdzie administratorzy poczty po stronie klienta mają znaną
  awarię, której nie da się naprawić po naszej stronie. Pozostałe błędy poczty
  — w tym błędny adres odbiorcy czy nadawcy — są raportowane jak dotąd.
- Zgłoszenie publikacji domknięte importerem prac oznacza się teraz samo.
  Po zakończeniu importu uruchomionego przyciskiem „Użyj importera" zgłoszenie
  dostaje status „zaimportowany przez importer prac", a przy zgłoszeniu widać,
  kto i o której je zaimportował oraz jaki rekord powstał. Lista zgłoszeń
  w panelu administracyjnym ma nowy filtr „Stan obsługi", domyślnie pokazujący
  tylko zgłoszenia wymagające uwagi. Gdy na to samo DOI czeka kilka zgłoszeń,
  importer pyta operatora, które domknąć, zamiast wybierać samodzielnie (FD#443).


## bpp 202607.1398 (2026-07-22)

### Naprawione

- Naprawiono endpoint ``/api/v1/autor/`` (regresja #568): pole ``email`` było
  zadeklarowane w serializerze, ale pominięte w ``Meta.fields`` — każde żądanie
  kończyło się błędem 500. E-mail jest teraz usuwany z odpowiedzi dla anonimów
  (klucz nieobecny, nie pusty), a zalogowani redaktorzy widzą także autorów
  ukrytych (``pokazuj=False``). ([#api-autor-email-widocznosc](https://github.com/iplweb/bpp/issues/api-autor-email-widocznosc))
- Publiczne API autorów (``/api/v1/autor/``) nie ujawnia już danych osobowych
  (e-mail, pełna data urodzenia, poprzednie nazwiska) ani autorów oznaczonych
  jako ukryci (``pokazuj=False``) użytkownikom niezalogowanym. ([#api-autor-pii-anon](https://github.com/iplweb/bpp/issues/api-autor-pii-anon))
- Podrzędne endpointy API (streszczenia, autorstwa, identyfikatory zewnętrznych baz danych) respektują flagę ``nie_eksportuj_przez_api`` rekordu nadrzędnego — anonimowy użytkownik nie może już enumerować ich kluczy i wyciągać danych rekordu wyłączonego z eksportu. ([#api-child-nie-eksportuj](https://github.com/iplweb/bpp/issues/api-child-nie-eksportuj))
- Skanery CVE w pipeline wydań (osv-scanner, grype, trivy) są przypięte do
  konkretnych wersji i weryfikowane po sumie kontrolnej SHA256 — koniec z
  pobieraniem nieprzypiętego kodu z gałęzi ``main`` i ruchomego ``latest``
  (zamknięty wektor supply-chain w jobie z uprawnieniami do zapisu). ([#ci-pin-cve-scanners](https://github.com/iplweb/bpp/issues/ci-pin-cve-scanners))
- Naprawiono samowystarczalność testów na gałęzi ``dev`` oraz kompletność obrazu
  test-runnera CI, usuwając przy tym nieużywany dostęp do demona Dockera. ([#dev-ci-test-runner](https://github.com/iplweb/bpp/issues/dev-ci-test-runner))
- Naprawiono zawieszanie się przeładowania serwera deweloperskiego
  (``runserver`` na Daphne/ASGI) po zmianie kodu. Endpoint live-reload z
  ``django-dev-helpers`` serwuje teraz asynchroniczny strumień SSE pod ASGI, więc
  otwarte połączenia ``/__dev_reload__/`` są anulowane od razu przy rozłączeniu
  lub autoreloadzie zamiast blokować restart do wygaśnięcia
  ``application_close_timeout`` (bump do ``django-dev-helpers`` 0.1.13). ([#dev-reload-asgi](https://github.com/iplweb/bpp/issues/dev-reload-asgi))
- Workflow oficjalnych obrazów Docker nie uruchamia już pustego przebiegu dla każdego PR-a; obrazy powstają wyłącznie w release candidate albo po ręcznym wywołaniu. ([#docker-workflow-manual-only](https://github.com/iplweb/bpp/issues/docker-workflow-manual-only))
- Kreator pierwszego uruchomienia: dwa równoległe żądania tworzące pierwsze
  konto administratora nie mogą już utworzyć dwóch superużytkowników
  (blokada transakcyjna zamiast sprawdzenia podatnego na wyścig). Ukończony
  kreator nie wykonuje już zapytań do bazy przy każdym żądaniu — po
  zakończeniu konfiguracji middleware sam się wyłącza, a widoki ``/setup/``
  zwracają 404 (usunięcie uczelni lub użytkownika nie otwiera ponownie
  kreatora). Wymaga ``django-first-run-wizard>=0.2.0``. ([#first-run-wizard-state](https://github.com/iplweb/bpp/issues/first-run-wizard-state))
- Naprawiono flaky testy zależne od danych słownikowych: ``post_migrate`` odtwarza
  teraz ``RodzajJednostki`` po transakcyjnym flushu testów (``TRUNCATE`` zmiatał
  słowniki zaseedowane migracjami danych, których żaden receiver nie odtwarzał).
  Seed reużywa oryginalnych funkcji migracji (0449/0454/0464) — bez duplikacji
  wartości. ([#flaky-slowniki-post-migrate](https://github.com/iplweb/bpp/issues/flaky-slowniki-post-migrate))
- Import pracowników: pojedynczy wiersz z błędnymi danymi dat zatrudnienia
  (np. data rozpoczęcia późniejsza niż zakończenia) nie przerywa już całego
  zatwierdzania. Błędny wiersz jest wycofywany i oznaczany w logu zmian, a
  pozostałe wiersze integrują się normalnie; liczba pominiętych błędnych
  wierszy trafia do podsumowania. ([#import-daty-izolacja-blednych-wierszy](https://github.com/iplweb/bpp/issues/import-daty-izolacja-blednych-wierszy))
- Usuwanie importu dyscyplin oraz uruchamianie zadań przetwarzania są teraz dostępne wyłącznie przez POST z tokenem CSRF (wcześniej mutowały stan przez GET). ([#import-dyscyplin-get-mutation](https://github.com/iplweb/bpp/issues/import-dyscyplin-get-mutation))
- Import pracowników: nowy okres zatrudnienia, którego data rozpoczęcia
  przypada dzień po zakończeniu poprzedniego (i zostaje scalony z nim w jeden
  ciągły okres), nie jest już błędnie liczony w podsumowaniu jako „utworzono
  nowy okres". ([#import-licznik-scalonych-okresow](https://github.com/iplweb/bpp/issues/import-licznik-scalonych-okresow))
- Przywrócono aktualizacje na żywo pasków postępu operacji długotrwałych
  (import POLON, absencje, raporty). Brakowało autoryzatora subskrypcji
  kanałów WWW (``CHANNELS_BROADCAST_SUBSCRIPTION_AUTHORIZER``), przez co
  przeglądarka nie mogła zasubskrybować kanału operacji — dane importowały
  się, ale pasek postępu stał, a strona nie przekierowywała po zakończeniu
  (trzeba było odświeżać ręcznie). Kanał-strona operacji jest teraz
  dostępny wyłącznie jej właścicielowi. ([#import-polon-live-updates](https://github.com/iplweb/bpp/issues/import-polon-live-updates))
- Import pracowników i jednostek: pliki wieloarkuszowe (kilka arkuszy z danymi
  w jednym skoroszycie, np. dwie uczelnie) są teraz odrzucane z czytelnym
  komunikatem zamiast wywalać się w trakcie przetwarzania. Obowiązuje zasada
  „jeden arkusz = jeden import" — plik należy podzielić na osobne pliki
  (po jednym arkuszu) i zaimportować każdy osobno. ([#import-pracownikow-jeden-arkusz](https://github.com/iplweb/bpp/issues/import-pracownikow-jeden-arkusz))
- Import pracowników i jednostek: pusty wiersz w pliku XLSX (np. na końcu
  arkusza) nie przerywa już całego importu — puste wiersze są pomijane tak
  samo jak w plikach CSV. Błędy przetwarzania trafiają teraz na konsolę oraz
  do Rollbara, a same operacje importu (wraz z pełnym tracebackiem błędu) i ich
  wyniki są widoczne w panelu administracyjnym. ([#import-pracownikow-obsluga-bledow](https://github.com/iplweb/bpp/issues/import-pracownikow-obsluga-bledow))
- Import punktacji źródeł: gdy w bazie są dwa źródła o tym samym tytule,
  dopasowanie rozstrzyga teraz po ISSN/e-ISSN zamiast rezygnować z wiersza.
  Numer ISSN z pliku jest przy tym porównywany krzyżowo z oboma polami
  źródła (issn oraz e_issn), bo JCR bywa niespójny w kolumnach ISSN/eISSN. ([#import-punktacji-zrodel-issn-disambiguacja](https://github.com/iplweb/bpp/issues/import-punktacji-zrodel-issn-disambiguacja))
- Import pracowników i jednostek: naprawiono zebrę tabeli rezultatów — obie
  linie karty rekordu mają teraz jedno wspólne tło (Foundation cieniował
  osobno drugi wiersz każdej karty). Wiersz szczegółów jest dodatkowo wcięty
  o kolumnę „Poz", żeby wyrównywał się do kolumny „Osoba". ([#import-rezultaty-kolory-wierszy](https://github.com/iplweb/bpp/issues/import-rezultaty-kolory-wierszy))
- Import pracowników dopasowuje jednostki także wtedy, gdy nazwa w pliku jest
  skrócona słowo-po-słowie (np. „Zakład Piel. Anestezjol. i Intens. Opieki
  Medycznej" → „Zakład Pielęgniarstwa Anestezjologicznego i Intensywnej Opieki
  Medycznej"). Dopasowanie po skrócie trafia zawsze do weryfikacji. ([#import-skroty-jednostek](https://github.com/iplweb/bpp/issues/import-skroty-jednostek))
- Import pracowników w instalacji z wieloma uczelniami: jednostki oznaczone „do
  utworzenia" nie były tworzone (a powiązani z nimi pracownicy po cichu pomijani),
  bo pipeline w tle ustalał uczelnię przez „jedyną w systemie" — przy >1 uczelni
  degradowało to do braku uczelni. Import zapamiętuje teraz uczelnię z requestu
  (host → Site → Uczelnia) i używa jej przy tworzeniu jednostek. Gdy uczelni nie da
  się ustalić jednoznacznie, ekran weryfikacji jednostek wyświetla widoczne
  ostrzeżenie zamiast po cichu pomijać import. ([#import-uczelnia-multi-hosted](https://github.com/iplweb/bpp/issues/import-uczelnia-multi-hosted))
- Import pracowników i jednostek na instalacjach multi-hosted działa teraz
  ściśle w zakresie uczelni bieżącej domeny: lista importów, ekrany
  poszczególnych importów i profile mapowania kolumn są ograniczone do uczelni
  z requestu (import innej uczelni jest niewidoczny — także dla superusera),
  a wejście pod domeną bez ustalonej uczelni przekierowuje na stronę główną. ([#import-uczelnia-scoping](https://github.com/iplweb/bpp/issues/import-uczelnia-scoping))
- Importer publikacji: przyciski wstecz/naprzód w przeglądarce nie rozbijają już
  kroku wizarda ani nie dublują pól wyboru (select2). Przy przywracaniu historii
  HTMX serwer zwraca teraz pełną, świeżo wyrenderowaną stronę zamiast fragmentu,
  więc np. krok „Dopasowanie źródła" ponownie podpowiada dopasowanego wydawcę. ([#importer-htmx-history-restore](https://github.com/iplweb/bpp/issues/importer-htmx-history-restore))
- Importer publikacji: naprawiono zawieszanie się listy „Importy w toku /
  ostatnie" w Safari po nawigacji HTMX i cofnięciu (Wstecz) — ponowna
  inicjalizacja tabeli/filtrów jest teraz idempotentna, więc strona nie staje
  się nieklikalna. ([#importer-safari-lista-sesji](https://github.com/iplweb/bpp/issues/importer-safari-lista-sesji))
- Importer publikacji: pobieranie URL od użytkownika (WWW/DSpace/Omega-PSIR) pinuje połączenie do zweryfikowanego adresu IP (zamknięcie okna na DNS rebinding), nakłada twardy limit rozmiaru pobieranego ciała oraz całkowity budżet czasu na wszystkie przekierowania — utwardzenie przeciw SSRF i wyczerpaniu pamięci. ([#importer-ssrf-dns-rebinding](https://github.com/iplweb/bpp/issues/importer-ssrf-dns-rebinding))
- Załatano lukę path-traversal w serwowaniu mediów: ścieżka jest teraz normalizowana przed sprawdzeniem guardu, więc obejścia typu ``public/../protected/plik.pdf`` nie omijają już ochrony katalogu ``protected/``. ([#media-protected-traversal](https://github.com/iplweb/bpp/issues/media-protected-traversal))
- Hardening bezpieczeństwa integracji OAuth/MCP i klienta PBN po przeglądzie:
  walidacja hosta w przekierowaniu logowania Microsoft (blokada open-redirect),
  maskowanie sekretów OAuth w Rollbarze (``refresh_token``, ``code``,
  ``code_verifier``, ``token``), egzekwowanie zakresu ``read`` na tokenach
  bearer, liczenie rejestracji DCR po realnym IP klienta (proxy-aware), oraz
  zaprzestanie wypisywania tokenów PBN do stdout i wysyłania surowego body
  odpowiedzi PBN wraz z sekretnymi nagłówkami do Rollbara. ([#oauth-mcp-security](https://github.com/iplweb/bpp/issues/oauth-mcp-security))
- Odpięcie pracownika przy ponownym imporcie nie kasuje już zaplanowanej
  przyszłej daty zakończenia zatrudnienia. Każda ustawiona data końca (przeszła
  lub przyszła) jest traktowana jako świadoma decyzja i nie jest nadpisywana
  datą wczorajszą; osoba bez ustawionej daty końca nadal jest odpinana normalnie. ([#odpiecia-przyszla-data](https://github.com/iplweb/bpp/issues/odpiecia-przyszla-data))
- Naprawiono przejęcie konta przez logowanie OIDC: tożsamość jest teraz
  trwale wiązana z parą ``(issuer, sub)`` zamiast dopasowywana po adresie
  e-mail. Istniejące konta łączy się z SSO świadomie (re-auth hasłem w
  profilu), a ``email_verified`` jest wymagane przy zakładaniu konta. ([#oidc-sub-binding](https://github.com/iplweb/bpp/issues/oidc-sub-binding))
- Logowanie przez ORCID wiąże konto po zweryfikowanej tożsamości ORCID
  (``ORCIDIdentity``, powiązanej świadomie z poziomu „Mój profil" po
  potwierdzeniu hasłem), a nie po edytowalnym ``Autor.email``. Zamyka to
  możliwość przejęcia cudzego konta przez redaktora z uprawnieniem do zmiany
  autorów. ([#orcid-account-identity](https://github.com/iplweb/bpp/issues/orcid-account-identity))
- Usunięto podwójne pobieranie słownika dyscyplin z PBN podczas integracji i
  initial-setupu — ``sync_disciplines()`` samo pobiera słownik, więc dodatkowe
  ``download_disciplines()`` tuż przed nim tylko dublowało zapytanie do PBN. ([#pbn-double-download-disciplines](https://github.com/iplweb/bpp/issues/pbn-double-download-disciplines))
- Naprawiono podatność stored-XSS przy wyświetlaniu błędów kolejki eksportu do
  PBN. Treść błędu pochodząca z PBN (niezaufana) była wstawiana do HTML bez
  escapowania — w filtrze ``format_pbn_error``, w widgecie panelu admina oraz
  przez ``|safe`` w szablonie szczegółów. Wszystkie te miejsca escapują teraz
  dane PBN przed wyrenderowaniem. ([#pbn-queue-stored-xss](https://github.com/iplweb/bpp/issues/pbn-queue-stored-xss))
- Załatano podatności bezpieczeństwa w zależnościach: ``click`` (8.4.2) i
  ``pillow`` (12.3.0) podniesione do wersji z poprawkami. Podatność
  ``setuptools`` (PYSEC-2026-3447) jest świadomie whitelistowana w skanie
  pip-audit — jej fix (setuptools 83) usuwa moduł ``pkg_resources`` wymagany
  przez bibliotekę OAI-PMH (``pyoai``), więc bump wywalałby start aplikacji. ([#pip-audit-vulns](https://github.com/iplweb/bpp/issues/pip-audit-vulns))
- Polecenie ``make release-candidate`` przerywa się po nieudanym dispatchu i
  obserwuje wyłącznie run utworzony po bieżącym wywołaniu workflow. ([#release-candidate-run-selection](https://github.com/iplweb/bpp/issues/release-candidate-run-selection))
- Naprawiono zawieszanie ``run-site`` przy ``Ctrl+C`` (dev stack) — bump
  ``django-run-site`` 0.20.1 (ograniczona, ponawiana eskalacja SIGKILL: shutdown
  zawsze się kończy zamiast blokować w nieskończoność, gdy grupowy kill trafiał
  na zombie autoreloadera i gubił sygnał, zostawiając osierocony runserver +
  celery) oraz ``django-dev-helpers`` 0.1.14 (sprzątanie plików ``.dev_helpers_*``
  rejestrowane w procesie-rodzicu autoreloadu, żeby nie wyciekały przy każdym
  zamknięciu). ([#run-site-ctrl-c-hang](https://github.com/iplweb/bpp/issues/run-site-ctrl-c-hang))
- Schemat DjangoQL dla API/MCP (agent-facing) nie pozwala już filtrować po
  dacie urodzenia autora (``urodzony``) — pole było wyrocznią PII przy
  zautomatyzowanym dostępie przez ``/api/v1/zapytanie/``. ([#sec-djangoql-urodzony-blocklist](https://github.com/iplweb/bpp/issues/sec-djangoql-urodzony-blocklist))
- Importer publikacji izoluje teraz sesje i paczki między uczelniami w trybie
  multi-host: redaktor jednej uczelni nie odczyta ani nie zmodyfikuje sesji,
  paczki BibTeX ani jej wpisu należących do innej uczelni (dotąd obiekty
  pobierano po samym identyfikatorze — podatność IDOR). W obrębie jednej
  uczelni warsztat pozostaje współdzielony; superuser widzi wszystko. ([#sec-importer-izolacja-uczelni](https://github.com/iplweb/bpp/issues/sec-importer-izolacja-uczelni))
- Importer publikacji (provider „Pozostałe strony WWW") waliduje teraz adres
  docelowy przez rozwiązanie DNS przed każdym żądaniem i po każdym
  przekierowaniu — blokuje pobieranie z adresów loopback, prywatnych,
  link-local oraz endpointów metadanych chmury (ochrona przed SSRF). ([#sec-www-importer-ssrf](https://github.com/iplweb/bpp/issues/sec-www-importer-ssrf))
- Endpoint ``/api/v1/zapytanie/`` (rekord/autor/autorzy) respektuje teraz tę
  samą politykę widoczności co ``/api/v1/szukaj/``: izolację uczelni w trybie
  multi-host, ukryte statusy korekty oraz rekordy oznaczone
  ``nie_eksportuj_przez_api``. Wcześniej autoryzowane zapytanie DjangoQL mogło
  zwrócić rekordy i autorów spoza uczelni oglądającego. ([#sec-zapytanie-scope-uczelni](https://github.com/iplweb/bpp/issues/sec-zapytanie-scope-uczelni))
- Bezpieczeństwo: publiczne API ``/api/v1/autor/`` nie ujawnia już adresu
  e-mail autorów (RODO) i pomija autorów oznaczonych jako niewidoczni
  (``pokazuj=False``). ([#security-api-autor-email](https://github.com/iplweb/bpp/issues/security-api-autor-email))
- Bezpieczeństwo: pod-zasoby API (``/wydawnictwo_ciagle_autor/``,
  ``/wydawnictwo_ciagle_streszczenie/``, ``/wydawnictwo_ciagle_zewnetrzna_baza_danych/``
  oraz odpowiedniki dla wydawnictw zwartych) ukrywają teraz również rekordy
  o statusie korekty ukrytym dla API — uzupełnia to wcześniejsze ukrywanie
  rekordów oznaczonych ``nie_eksportuj_przez_api``, dając na pod-zasobie tę
  samą widoczność co na rekordzie-rodzicu. ([#security-api-podzasoby-widocznosc](https://github.com/iplweb/bpp/issues/security-api-podzasoby-widocznosc))
- Naprawiono lukę autoryzacji: operacje redaktorskie — klonowanie rekordów
  („Toż"), nadpisywanie punktacji źródeł, przemapowywanie i usuwanie źródeł,
  dodawanie do kolejki PBN oraz cały moduł analizy/optymalizacji ewaluacji
  (w tym masowe odpinanie prac i kasowanie metryk) — wymagają teraz uprawnień
  „wprowadzanie danych" (lub superusera), a nie samego zalogowania. Dodatkowo
  klonowanie „Toż" wykonuje się wyłącznie przez POST z tokenem CSRF (wcześniej
  mutowało dane już na GET). ([#security-authz-redaktorskie-endpointy](https://github.com/iplweb/bpp/issues/security-authz-redaktorskie-endpointy))
- Bezpieczeństwo: publiczne endpointy embedu ostatnich publikacji autora i
  jednostki (``recent_author_publications`` / ``recent_unit_publications``)
  stosują teraz pełną politykę widoczności API — honorują flagę „nie eksportuj
  przez API" oraz izolację między uczelniami (jak ``/api/v1/szukaj/``), a nie
  tylko ukryte statusy korekty. ([#security-embed-recent-scope](https://github.com/iplweb/bpp/issues/security-embed-recent-scope))
- Bezpieczeństwo: rekordy o statusie korekty ukrytym na poziomie „podgląd"
  nie są już odnajdywane w globalnej wyszukiwarce ani otwierane na stronie
  szczegółów przez zwykłe zalogowane konto — dostęp mają wyłącznie
  użytkownicy z uprawnieniami redaktorskimi (wprowadzanie danych). Dotąd
  ograniczenie obejmowało tylko użytkowników anonimowych. ([#security-podglad-zalogowany](https://github.com/iplweb/bpp/issues/security-podglad-zalogowany))
- Bezpieczeństwo: importer publikacji z repozytorium DSpace nie pobiera już
  danych z adresów wewnętrznych (loopback, sieci prywatne, endpointy metadata
  chmury) — provider DSpace korzysta teraz z tej samej ochrony przed SSRF co
  provider WWW (walidacja hosta i bezpieczne śledzenie przekierowań). ([#security-ssrf-dspace](https://github.com/iplweb/bpp/issues/security-ssrf-dspace))
- Bezpieczeństwo: import publikacji z systemu Omega-PSIR korzysta teraz z tej
  samej ochrony przed SSRF co pozostałe providery (walidacja hosta przy każdym
  przekierowaniu) — publiczny adres repozytorium nie może już przekierować
  importera na usługę wewnętrzną. ([#security-ssrf-omega-psir](https://github.com/iplweb/bpp/issues/security-ssrf-omega-psir))
- Bezpieczeństwo: tytuły publikacji importowane z PBN są sanityzowane
  (``safe_tytul_html``) — złośliwy rekord upstream nie może już wstrzyknąć
  kodu HTML/JavaScript renderowanego na publicznych stronach (stored XSS).
  Zachowana zostaje naukowa notacja inline (kursywa, indeksy dolne/górne);
  tytuły bez znaczników pozostają nietknięte (bez podwójnego kodowania). ([#security-tytul-xss-import](https://github.com/iplweb/bpp/issues/security-tytul-xss-import))
- Bezpieczeństwo: importery plików XLSX odrzucają teraz bomby dekompresyjne
  (zip-bomb) — plik, który po rozpakowaniu przekracza bezpieczny limit
  rozmiaru, jest odrzucany przed załadowaniem do pamięci, co chroni workera
  importu przed wyczerpaniem pamięci (OOM). Dotyczy import_common,
  import_dyscyplin, integrator2, ewaluacja2021 oraz import_polon. ([#security-xlsx-decompression-bomb](https://github.com/iplweb/bpp/issues/security-xlsx-decompression-bomb))
- Bezpieczeństwo: etykiety wyszukiwarki w panelu administracyjnym (nazwiska
  autorów, nazwy jednostek, źródeł, konferencji, użytkowników) są teraz
  escapowane — domyka to sanityzację globalnej wyszukiwarki także dla widoku
  staff/superusera. ([#security-xss-admin-autocomplete](https://github.com/iplweb/bpp/issues/security-xss-admin-autocomplete))
- Bezpieczeństwo: usunięto podatność stored XSS. Pola ``informacje``,
  ``szczegoly`` i ``uwagi`` rekordu (renderowane w opisie bibliograficznym)
  są teraz sanityzowane przy zapisie tak jak tytuły, a etykiety globalnej
  wyszukiwarki (nazwiska autorów, nazwy jednostek i źródeł) są escapowane —
  nie da się już wstrzyknąć skryptu przez te pola. ([#security-xss-szczegoly](https://github.com/iplweb/bpp/issues/security-xss-szczegoly))
- Bezpieczeństwo: zamknięto obejście proof-of-work CAPTCHA w kreatorze
  zgłoszeń publikacji. Bot mógł, ustawiając wprost ``current_step`` formularza
  wieloetapowego, przeskoczyć krok z captchą i utrwalić pliki na dysku bez
  rozwiązania PoW (wektor disk-exhaustion). Pliki są teraz zapisywane
  wyłącznie po realnym zaliczeniu kroku z captchą (serwerowy marker w sesji). ([#security-zglos-captcha-bypass](https://github.com/iplweb/bpp/issues/security-zglos-captcha-bypass))
- Stopka serwisu (oraz panel admina i Rollbar ``code_version``) na produkcji
  pokazuje teraz finalną wersję wydania bez sufiksu ``rcN``. Promocja RC →
  produkcja nakłada cienki patch-layer na przetestowany obraz RC, podmieniając
  zapieczoną wersję kandydata na finalną; deployment ``:staging`` nadal pokazuje
  wersję ``rcN`` wraz z git SHA. ([#stopka-wersja-bez-rc-na-produkcji](https://github.com/iplweb/bpp/issues/stopka-wersja-bez-rc-na-produkcji))
- Testy ``import_pracownikow`` nie zakładają już danych referencyjnych w bazie
  (``Tytul`` „dr", ``Funkcja_Autora`` „asystent") — same je zapewniają przez
  fixtury/``get_or_create``, więc nie padają zależnie od kolejności wykonania. ([#testy-import-pracownikow-samowystarczalne](https://github.com/iplweb/bpp/issues/testy-import-pracownikow-samowystarczalne))
- Uodporniono dwa testy na wymiecenie danych referencyjnych przez
  transakcyjnego sąsiada (flaky na CI): test CrossRef API wylicza teraz
  oczekiwany PK języka z klucza naturalnego zamiast go hardkodować, a test
  kreatora pierwszego uruchomienia dostaje fixturą wiersz-singleton stanu
  (``FirstRunWizardState``), bez którego middleware zwracał 302 zamiast 404. ([#testy-samowystarczalne-crossref-wizard](https://github.com/iplweb/bpp/issues/testy-samowystarczalne-crossref-wizard))
- Kolejne testy nie zakładają już danych słownikowych w bazie (Jezyk „polski",
  Typ_Odpowiedzialnosci, Rzeczownik, Crossref_Mapper) — same je zapewniają przez
  fixtury (`jezyki`, `typy_odpowiedzialnosci`, nowe `rzeczowniki`/`crossref_mappery`)
  lub `get_or_create`, więc nie padają zależnie od kolejności wykonania. ([#testy-samowystarczalne-slowniki](https://github.com/iplweb/bpp/issues/testy-samowystarczalne-slowniki))
- Tytuły publikacji i opisy bibliograficzne są sanityzowane wąską allowlistą
  (kursywa, indeksy dolne/górne, pogrubienie) — u źródła przy zapisie oraz przy
  renderowaniu (``|safe_tytul``) — co zamyka trwały XSS z tytułów pochodzących
  z importu i anonimowych zgłoszeń. Przy okazji pseudo-znaczniki liter greckich
  (``<beta>``, ``<Delta>``) są zamieniane na właściwe znaki Unicode zamiast być
  usuwane. Nowa komenda ``sanityzuj_tytuly`` czyści istniejące dane. ([#xss-tytul-opis](https://github.com/iplweb/bpp/issues/xss-tytul-opis))
- Domknięto lukę stored-XSS w tytułach publikacji w pozostałych językach
  (``Wydawnictwo_*_Tytul``): są teraz sanityzowane przy każdym zapisie
  (``save()``), tak jak tytuł oryginalny i przetłumaczony, a komenda
  ``sanityzuj_tytuly`` czyści również istniejące, brudne dane w tych polach.
  Dodatkowo w metrykach ewaluacji filtr ``safe_tytul`` stosowany jest po
  skróceniu tekstu (``truncatewords_html``), żeby nie rozcinać znaczników. ([#xss-tytuly-dodatkowe-jezyki](https://github.com/iplweb/bpp/issues/xss-tytuly-dodatkowe-jezyki))
- Formularz zgłaszania publikacji: ograniczono anonimowe uploady (maks. 20 MB
  na plik, maks. 5 plików na krok) i rozdzielono pliki tymczasowe kreatora od
  plików trwałych zgłoszeń. Dodano komendę ``wyczysc_zglos_tmp`` czyszczącą
  porzucone pliki tymczasowe (domyślnie starsze niż 24 h) — do wpięcia w cron.
  Zapobiega to zapełnieniu dysku przez porzucone sesje kreatora, bez ryzyka
  skasowania plików ukończonych zgłoszeń. Dodatkowo obniżono globalny limit
  ``DATA_UPLOAD_MAX_NUMBER_FILES`` (100 → 10), by Django odrzucał masowe uploady
  już przy parsowaniu żądania. ([#zglos-upload-limits](https://github.com/iplweb/bpp/issues/zglos-upload-limits))
- Zaktualizowano Django do 5.2.16 (poprawki bezpieczeństwa serii 5.2 LTS). ([#django-5.2.16](https://github.com/iplweb/bpp/issues/django-5.2.16))
- Import punktacji źródeł: strona postępu/wyników odświeża status
  automatycznie po zakończeniu importu. Moduł przeniesiono ze starego
  mechanizmu ``long_running`` (jednorazowy push przez WebSocket, który mógł
  przepaść) na ``django-liveops`` — stan jest stanowy i renderowany przy
  każdym wczytaniu strony, więc odświeżenie lub deep-link zawsze pokazuje
  aktualny wynik. ([#fd431-import-punktacji-zrodel-liveops](https://github.com/iplweb/bpp/issues/fd431-import-punktacji-zrodel-liveops))
- Naprawiono błąd, przez który pobranie z PBN pracy nieistniejącej po stronie
  PBN (odpowiedź HTTP 422) kończyło się ``TypeError`` zamiast poprawnego
  rozpoznania braku pracy. Obsłużono też przypadek, gdy treść odpowiedzi PBN
  przychodzi jako bajty. ([#pbn-422-typeerror](https://github.com/iplweb/bpp/issues/pbn-422-typeerror))
- Decyzja o dodaniu ``DISTINCT`` w wyszukiwarce multiseek nie opiera się już na
  przeszukiwaniu tekstu wygenerowanego SQL-a (kruche — zależne od aliasów i
  formatowania zapytania). Zamiast tego złączenia mnożące rekordy (autorzy, bazy
  zewnętrzne) wykrywane są po realnych nazwach tabel w zapytaniu
  (``query.alias_map``), co jest odporne na aliasy i szczegóły generowania SQL-a. ([#sec-r3-multiseek-distinct](https://github.com/iplweb/bpp/issues/sec-r3-multiseek-distinct))
- Naprawiono komendę ``oai_all`` (harvester OAI-PMH), która była niesprawna:
  używała usuniętego w Pythonie 3.9 ``Element.getchildren()`` (crash), miała
  zaszyty adres HTTP i zakres dat kończący się w 2020, nie ustawiała timeoutu
  ani nie sprawdzała statusu odpowiedzi, a błędny ``resumptionToken`` mógł
  zapętlić ją w nieskończoność. Teraz URL i zakres dat są parametrami, żądania
  mają timeout i ``raise_for_status``, XML jest parsowany świadomie przestrzeni
  nazw, a bezpieczniki (limit żądań + wykrywanie powtórzonego tokenu) chronią
  przed pętlą. ([#sec-r3-oai-all](https://github.com/iplweb/bpp/issues/sec-r3-oai-all))
- Logowanie diagnostyczne OIDC (Keycloak) nie zrzuca już domyślnie surowych
  wartości claimów. Poziom DEBUG loguje teraz wyłącznie nazwy claimów i
  zredagowany kształt wartości (typ, długość, klucze), bez danych osobowych
  (adresy e-mail, nazwy grup/ról, identyfikatory). Surowe wartości można
  tymczasowo odblokować osobnym opt-inem ``DJANGO_BPP_OIDC_DEBUG_CLAIM_VALUES=1``. ([#sec-r3-oidc-claim-redaction](https://github.com/iplweb/bpp/issues/sec-r3-oidc-claim-redaction))
- Import PBN: naprawiono obsługę błędu zapisu statusu sesji — wcześniej ``except
  BaseException`` połykał przerwania workera (KeyboardInterrupt/SystemExit), a
  następujący po nim ``except Exception`` był martwym, nieosiągalnym kodem. Teraz
  łapany jest wyłącznie ``Exception`` (przerwania się propagują), a nieudany
  zapis błędu jest logowany z tracebackiem i zgłaszany do Rollbara. ([#sec-r3-pbn-import-except](https://github.com/iplweb/bpp/issues/sec-r3-pbn-import-except))
- Kolejka eksportu do PBN: usunięto wyścigi (race conditions) przy zlecaniu i
  podejmowaniu wysyłki. Dodano częściowy unikat gwarantujący co najwyżej jeden
  aktywny wpis na rekord (duplikaty enqueue zamieniają się w idempotentne
  ``AlreadyEnqueuedError`` zamiast tworzyć zdublowane wpisy), a podejmowanie
  pracy przez workera odbywa się teraz atomowo (``select_for_update`` z
  pomijaniem zablokowanych wierszy), więc dwa procesy nie wyślą tego samego
  rekordu równolegle. ([#sec-r3-pbn-queue-atomic](https://github.com/iplweb/bpp/issues/sec-r3-pbn-queue-atomic))
- Utwardzono zadanie ``remove_file`` (kasowanie plików raportów). Poprzednie
  sprawdzenie ``startswith(MEDIA_ROOT/report)`` przepuszczało ścieżki rodzeństwa
  o wspólnym prefiksie (``…/report-evil/…``) oraz traversal (``…/report/../…``).
  Teraz ścieżka jest rozwiązywana (``Path.resolve()`` — łamie ``..`` i symlinki)
  i musi leżeć wewnątrz katalogu raportów; brak pliku traktowany jest
  idempotentnie (nie jest błędem). ([#sec-r3-remove-file](https://github.com/iplweb/bpp/issues/sec-r3-remove-file))
- Reset przypięć dyscypliny nie blokuje już żądania HTTP. Wcześniej widok
  mógł wisieć do 10 minut, śpiąc w pętli i odpytując globalny licznik
  denormalizacji (czekając także na cudzą pracę). Teraz reset, oczekiwanie na
  denormalizację i optymalizacja biegną w zadaniu Celery, a użytkownik jest
  przekierowywany na stronę statusu z podglądem postępu. ([#sec-r3-reset-pins-async](https://github.com/iplweb/bpp/issues/sec-r3-reset-pins-async))
- Aktualizacja liczby cytowań z Web of Science działa teraz hurtowo. Wcześniej
  dla każdej uczelni ponownie przechodzono cały korpus, a każdy zmieniony rekord
  był doczytywany (``get()``) i zapisywany (``save()``) osobno. Teraz korpus jest
  odpytywany raz na typ publikacji, wyniki wszystkich klientów WoS są scalane,
  rekordy doczytywane jednym zapytaniem, a zapis idzie jednym ``bulk_update`` —
  znacznie mniej zapytań do bazy przy dużym korpusie. ([#sec-r3-wos-bulk-update](https://github.com/iplweb/bpp/issues/sec-r3-wos-bulk-update))
- Bezpieczeństwo: domknięto kilka wektorów XSS — komunikaty systemowe wstrzykiwane
  do skryptu na stronie są escapowane dla kontekstu JavaScript, tytuł raportu
  wyszukiwania („suggested-title") jest sanityzowany przy zapisie tak samo jak w
  edytorze tytułu, a linki w panelach administracyjnych (m.in. deduplikator
  autorów) budują etykiety przez ``format_html`` zamiast surowego ``mark_safe``. ([#security-xss-hardening-l234](https://github.com/iplweb/bpp/issues/security-xss-hardening-l234))
- Bezpieczeństwo: eksport XLSX rozbieżności punktacji sanityzuje tytuły i nazwy
  źródeł zaczynające się od znaku formuły (``=``, ``+``, ``-``, ``@``) — chroni
  przed CSV/Formula Injection przy otwarciu pliku w Excelu/LibreOffice.
- Bezpieczeństwo: importer punktacji JCR (Clarivate) odrzuca pliki XLSX będące
  bombami dekompresyjnymi (zip-bomb) PRZED wczytaniem do pamięci — chroni workera
  importu przed wyczerpaniem pamięci (OOM).
- Bezpieczeństwo: nazwiska autorów pochodzące z importu (np. BibTeX) są teraz
  escapowane przy wyświetlaniu w rankingu autorów oraz w panelu admina importera
  publikacji — usunięto podatność stored XSS (surowa interpolacja do
  ``mark_safe()``/``safe()`` zastąpiona przez ``format_html``).
- Dopasowywanie autorów przy imporcie prac (CrossRef, PBN, POL-on, import
  kadr) oraz w deduplikatorze autorów uwzględnia teraz pole "poprzednie
  nazwiska". Dzięki temu osoba, która zmieniła nazwisko (np. z dwuczłonowego
  "Gawlik-Dziki" na jednoczłonowe "Gawlik" albo z panieńskiego na nazwisko po
  mężu), jest poprawnie kojarzona z istniejącym rekordem zamiast tworzyć
  duplikat. Poprzednie nazwisko dopasowywane jest jako dokładny człon listy
  (rozdzielanej przecinkami), więc częste nazwiska nie generują fałszywych
  dopasowań (FD#407).
- Ekran „Import pracowników — przetwarzanie” znów pokazuje postęp na żywo
  (etapy, log oraz panel wyniku) bez ręcznego przeładowywania strony.
  Wcześniej, gdy serwis korzystał równocześnie z powiadomień WebSocket w
  innym miejscu, subskrypcja operacji była nadpisywana i strona pozostawała
  pusta aż do odświeżenia. Dodatkowo przycisk „Zapisz zmiany do bazy” na
  panelu wyniku działa teraz także wtedy, gdy panel pojawił się przez
  WebSocket (bez pełnego przeładowania). Wymaga ``django-channels-broadcast``
  w wersji 0.2.2 lub nowszej.
- Fallback konwersji DOCX (html2docx) działa teraz przez usługę HTTP zamiast
  uruchamiania kontenera przez ``docker.sock``. Appserver nie potrzebuje już
  dostępu do demona Dockera hosta ani Docker CLI w obrazie — usuwa to ryzyko,
  w którym błąd w aplikacji dawałby kontrolę nad całym hostem. Adres usługi
  podaje zmienna środowiskowa ``DJANGO_BPP_HTML2DOCX_URL`` (brak = fallback
  wyłączony, degradacja miękka).
- Hardening pipeline'u wydań: przypięto do konkretnych wersji (i digestów)
  narzędzia dotąd ściągane z ruchomych tagów w jobach z sekretami —
  obraz ``aquasec/trivy`` (skan CVE), binarkę buildx ``lab`` (build obrazów)
  oraz ``uvx bumpver``/``uvx towncrier`` (bump wersji i changelog). Zamyka to
  wektor supply-chain, w którym podmiana ``:latest``/``lab:latest``/najnowszego
  pakietu z PyPI mogłaby wykonać nieprzypięty kod obok ``DOCKER_PAT`` /
  ``contents: write``. Dodatkowo skan CVE (Trivy) wydzielono do osobnego joba
  bez ``DOCKER_PAT`` — narzędzie skanujące nie ma już w zasięgu sekretu do
  push-a obrazów (build → scan → promote).
- Import pracowników nie proponuje już odpięcia powiązań wskazujących na
  „Obcą jednostkę”. Dotychczas osoba przypisana do obcej jednostki (np.
  z zagranicznej współafiliacji publikacji), której nie było w pliku
  importu, trafiała na listę powiązań do odpięcia. Teraz takie afiliacje
  są pomijane niezależnie od tego, czy autor figuruje w pliku.
- Import pracowników: POST decyzji o jednostkach honoruje teraz te same ograniczenia
  co interfejs (parent tylko z korzeni, „mapuj" tylko na widoczne jednostki
  skupiające pracowników), a nienumeryczny identyfikator jednostki/tytułu nie
  wywraca już widoku błędem 500.
- Import pracowników: akcje w tabelach podglądu i odpięć (wybór autora, przepięcie,
  odpięcie) podmieniają teraz zawartość wiersza przez HTMX ``innerHTML`` zamiast
  ``outerHTML``, dzięki czemu węzeł wiersza zostaje stały i DataTables poprawnie
  odświeża go po zmianie — wcześniej filtrowanie/sortowanie po edycji potrafiło
  przywrócić starą treść wiersza z pamięci podręcznej.
- Import pracowników: gdy integracja pominie część wierszy (osoby bez
  rozstrzygniętego dopasowania albo bez przypisanej jednostki), panel wyniku
  pokazuje teraz żółty status „Import zakończony częściowo" z licznikami
  pominiętych, zamiast zielonego „Import zakończony". Dodano też brakujący
  licznik osób ze znanym autorem, ale bez jednostki (dotąd znikały z podsumowania).
- Import pracowników: hub Kroku 1 wyjaśnia teraz wprost, że wybór „Zapisz tylko
  jednostki" odkłada tytuły (utworzą się automatycznie przy imporcie osób w
  Kroku 2), więc świadomy wybór zakresu struktury nie zaskakuje operatora.
- Import pracowników: integracja odrzuca teraz odwrócony zakres dat zatrudnienia
  (data rozpoczęcia późniejsza lub równa dacie zakończenia) zamiast po cichu
  zapisywać go do bazy — ``Autor_Jednostka.clean()`` nie było wołane przy
  ``save()`` na ścieżce commitu.
- Import pracowników: na ekranie zakończonego importu przyciski „Zobacz
  szczegóły" i „Log zmian" są teraz w jednej linii (button-group), zamiast
  zawijać się jeden pod drugi.
- Import pracowników: zatwierdzenie importu używa teraz atomowego compare-and-set
  na stanie, więc dwa równoległe zatwierdzenia (np. podwójne kliknięcie przy
  wielu workerach) nie mogą już uruchomić integracji dwa razy i zduplikować
  utworzonych autorów, jednostek czy przepięć prac.
- Import z CrossRef: autor podany samym inicjałem imienia (np. "Lech-Maranda
  E.") jest teraz dopasowywany do pełnego imienia w BPP ("Lech-Marańda Ewa").
  Inicjał + nazwisko (z pominięciem polskich znaków diakrytycznych) trafia na
  listę kandydatów z niską pewnością — importer pokazuje go jako sugestię do
  potwierdzenia, nie wiąże automatycznie.
- Importer CrossRef: przy imporcie rozdziałów i innych publikacji książkowych
  (``book-chapter``, ``book``, ``monograph`` itd.) automatycznie zaznaczany jest
  ptaszek „jest wydawnictwem zwartym". Wcześniej nowo utworzone mapowania typów
  CrossRef dostawały domyślnie wartość „nie", przez co rozdziały trafiały do
  formularza jako wydawnictwa ciągłe.
- Importer publikacji: prace na liście „Potencjalne duplikaty w BPP" (krok
  weryfikacji) są teraz klikalnymi linkami — do publicznej strony rekordu oraz
  do modułu redagowania — dzięki czemu można sprawdzić potencjalny duplikat.
- Integracja źródeł z PBN (``integruj_zrodla``, Faza 2 pobierania źródeł)
  iteruje teraz strumieniowo po źródłach bez dopasowania PBN (server-side
  cursor) zamiast ładować wszystkie naraz do pamięci — mniejszy i stały ślad
  pamięciowy przy pełnym imporcie.
- Na ekranie weryfikacji jednostek przycisk „Zapisz decyzje” nie gubi już
  ustawionych wyborów, gdy któryś wiersz ma „mapuj na istniejącą” bez wskazanej
  jednostki docelowej. Wcześniej błąd walidacji robił przekierowanie i
  resetował **wszystkie** decyzje; teraz formularz przeładowuje się z zachowanymi
  wartościami i podświetla tylko wiersz, który wymaga uzupełnienia.
- Na ekranie „Import pracowników — przetwarzanie” przyciski „Anuluj” i „Ponów”
  działają ponownie i wyglądają jak przyciski. Wcześniej kliknięcie „Anuluj”
  kończyło się cichym błędem 403 (brak tokenu CSRF), ponieważ token nie był
  przekazywany w żądaniu htmx przy włączonym ``CSRF_COOKIE_HTTPONLY``; teraz
  token jedzie nagłówkiem ``X-CSRFToken``. Dołożono też brakujące style
  przycisków sterujących oraz listy etapów operacji.
- Na podstronie „Ludzie spoza XLS” (odpięcia) kolumna „Odepnij?” pojawia się
  tylko w podglądzie. Po zapisaniu (integracji) importu znika w całości —
  decyzje są już wykonane, więc pusty, nieklikalny checkbox tylko mylił.
- Naprawiono ``Autorzy.objects.filter_rekord()`` wywoływane z rekordem
  pobranym z bazy: klucz główny z ``TupleField`` (tuple) trafiał w ścieżkę
  lookupów wielokolumnowych FK i kończył się błędem PostgreSQL „operator
  nie istnieje: integer[] = integer". Manager normalizuje teraz tuple do
  listy.
- Naprawiono błąd w ``PatentSerializer`` API: pole ``autorzy_set`` linkowało do
  ``wydawnictwo_zwarte_autor-detail`` zamiast do ``patent_autor-detail``, przez co
  odnośniki do autorów patentu prowadziły pod niewłaściwy adres. Teraz wskazują na
  właściwy endpoint autorów patentu.
- Naprawiono niestabilne (zależne od ziarna RNG, pod pytest-xdist)
  testy sortowania listy kolejki eksportu PBN
  (``test_pbnexportqueuelistview_sort_by_pk`` /
  ``...sort_by_reverse_pk``). Drugi rekord tworzony był przez bare
  ``baker.make(Wydawnictwo_Ciagle)``, które losowało pole ``rok`` (często
  ujemne), przez co wypadał z domyślnego filtra roku widoku
  (``rok_od=2022``) i asercja robiła ``IndexError``. Testy nadają teraz
  ``rok=current_rok()`` i zawężają asercję do własnych wierszy.
- Po zakończeniu analizy pliku (import pracowników i jednostek) ekran nie pokazuje
  już żółtego komunikatu „To był podgląd…" — od razu przechodzi na stronę
  szczegółów importu, gdzie prowadzi przez kolejne kroki zapisu.
- Pobieranie źródeł z PBN nie zawiesza się już na 90% (krok „Aktualizacja
  brakujących dyscyplin..."). Skan dyscyplin iteruje teraz strumieniowo po
  źródłach PBN (server-side cursor, tylko potrzebne kolumny) zamiast ładować
  całą tabelę do pamięci — poprzednio worker Celery bywał ubijany przez OOM.
- Podgląd importu pracowników pokazuje teraz w osobnej kolumnie jednostkę,
  do której autor jest przypisany **obecnie**, oraz tę **z pliku** (w formie
  „obecna → docelowa”). Etykieta opcji „przepnij prace” podaje pełne nazwy
  jednostek zamiast samych skrótów (które bywały puste), więc widać skąd i
  dokąd trafiają prace autora.
- Poprawiona stabilność testów ``import_pracownikow`` przy uruchamianiu
  współbieżnym (pytest-xdist, sharding CI): testy Playwright (sync-API na
  greenletach) potrafiły zostawić w wątku workera ustawiony ``asyncio``
  running-loop marker, przez co kolejny test analizy importu na tym samym
  workerze wywalał ``async_to_sync`` (eager-runner liveops →
  ``WebProgress`` → ``channel_layer.group_send``) na „You cannot use
  AsyncToSync in the same thread as an async event loop". Wyjątek był
  połykany przez runner, a stan importu utykał na ``zmapowany`` — flake
  zależny od kolejności shardowania. Fixture izoluje teraz test od
  wyciekłej pętli (zeruje marker na czas testu i przywraca go po nim).
- Poprawiona stabilność testów przy uruchamianiu współbieżnym (pytest-xdist,
  sharding CI): izolowany per-worker ``MEDIA_ROOT`` w tempdirze (zamiast
  współdzielonego ``src/media``), poprawna kolejność teardownu fixture'ów
  Playwright (TRUNCATE bazy dopiero po zamknięciu przeglądarki), reruny
  ``@flaky`` działające także dla ``AssertionError``, jednoznaczne flagi
  eager Celery, przywrócony per-worker ``KEY_PREFIX`` cache'a constance
  oraz czyszczenie cache ``Site`` w testowym serwerze Daphne.
- Publikacja oznaczona jako bezkosztowa jest teraz zawsze wysyłana do PBN jako
  bezkosztowa, nawet gdyby w danych pozostała niewyczyszczona kwota opłaty. Wcześniej
  taki sprzeczny stan danych (możliwy przy imporcie lub bezpośrednim zapisie, poza
  formularzem) mógł wygenerować pakiet danych odwracający intencję operatora.
- Strona rekordu: gdy praca nie ma autorów, sekcja autorów (szary pasek pod
  tytułem) nie jest już renderowana.
- Tabele DataTables znów mają polskie etykiety (np. „Szukaj" zamiast „Search").
  Domyślny język ustawiany był w ``$(document).ready`` na końcu strony, co
  przegrywało wyścig z inicjalizacją tabel w blokach treści — teraz konfiguracja
  jest ustawiana synchronicznie, zaraz po załadowaniu bundla, więc każda tabela ją
  widzi.
- Ustabilizowano flaky testy pod shardingiem (pytest-split + xdist). Pod
  obciążeniem CI test commitujący dane poza rollback zostawiał w bazie workera
  ambient autorów/jednostek/stopni/stanowisk, przez co kolejne testy pękały na
  unikalnym constraincie (``bpp_jednostka_nazwa_key`` itp.) albo na asercjach
  „pusta baza". Dodano defensywny guard izolacji w ``src/conftest.py``, który
  przed każdym testem czyści wyciekłe dane domenowe (TRUNCATE tabel pustych w
  baseline, bez ruszania danych referencyjnych). Dodatkowo testy
  ``import_pracownikow`` używają globalnie unikalnych nazw jednostek, a test
  wykrywania duplikatów autorów asertuje inwariantę klastra zamiast globalnej
  liczby kandydatów.
- Ustabilizowano test fazy general deduplikatora autorów
  (``test_general_finds_pair_with_unicode_hyphen_variant``), który flakował
  pod ``pytest-xdist``/shardingiem. Faza general skanuje całą tabelę autorów,
  więc ambient rekordy scommitowane przez sąsiednie testy (o pospolitych
  nazwiskach jak „Nowak"/„Kowalski") doczepiały się do klastra i przejmowały
  rolę rekordu głównego, psując asercję na dokładnej liczbie i tożsamości pary.
  Test sprawdza teraz wyłącznie własną inwariantę: po normalizacji myślnika
  Unicode obaj autorzy trafiają do tego samego klastra duplikatów.
- Usunięto niestabilność testów integracji jednostek importu pracowników przy
  uruchamianiu współbieżnym (pytest-xdist, sharding CI): sąsiedni test mógł
  zostawić w bazie zacommitowaną drugą uczelnię (ambient-data), przez co
  ``Uczelnia.objects.get_single_uczelnia_or_none()`` degradował do ``None`` i
  tryb „brak" nie tworzył jednostki. Testy utwardzono, gwarantując dokładnie
  jedną uczelnię (zielone w izolacji, wcześniej czerwone w niektórych układach
  shardów).
- W podglądzie importu pracowników zmiana autora przez wyszukiwarkę Select2
  („dopasuj do istniejącego autora” / „inny autor”) znów się zapisuje.
  Wcześniej wybór nie zapisywał się nigdzie — Select2 emituje zdarzenie
  ``change`` przez jQuery, którego natywny listener htmx nie łapał, więc żądanie
  zapisu nie wychodziło. Dodano mostek zdarzenia (``select2:select`` →
  natywny ``change``).
- Walidacyjne odrzucenia publikacji przez PBN (np. brak daty udostępnienia w
  otwartym dostępie) pokazują teraz czytelny komunikat dla redaktora zamiast
  surowego JSON-a, i nie zaśmiecają Rollbara (to błąd danych, nie kodu).
- Zmiana samej opłaty za publikację (np. oznaczenie pracy jako bezkosztowej) jest
  teraz wysyłana do PBN po kliknięciu „wyślij do PBN", nawet gdy pozostałe dane
  rekordu się nie zmieniły. Wcześniej dla uczelni wysyłających prace bez oświadczeń
  system pokazywał „Identyczne dane rekordu… Nie aktualizuję" i pomijał aktualizację
  opłaty, bo opłaty nie były częścią porównywanego pakietu danych (FD#301).

### Usprawnienie

- Plik „po imporcie" (skorygowany) importu pracowników zawiera teraz ZAWSZE
  cały blok danych zatrudnienia — czas pracy od-do, funkcję w jednostce,
  stanowisko dydaktyczne, grupę pracowniczą, wymiar etatu i podstawowe
  miejsce pracy — niezależnie od tego, czy plik wejściowy te kolumny
  zawierał. Puste komórki dają miejsce na ręczne uzupełnienie danych przed
  re-importem. ([#eksport-blok-zatrudnienia-always](https://github.com/iplweb/bpp/issues/eksport-blok-zatrudnienia-always))
- Import pracowników: gdy wartość w pliku przekracza dopuszczalną długość pola
  (np. nazwisko czy tytuł powyżej 200 znaków), analiza pokazuje teraz czytelny
  komunikat po polsku wskazujący arkusz, wiersz, pole oraz limit (zamiast
  surowego angielskiego komunikatu formularza). ([#import-czytelny-blad-dlugosci](https://github.com/iplweb/bpp/issues/import-czytelny-blad-dlugosci))
- Import pracowników: na stronie wyników (``/rezultaty/``) doszedł filtr
  „Rodzaj dopasowania" (twardy / zgadywanie / wielu / brak / ręczny / rekord
  główny) oraz skrót „do pominięcia (bez decyzji)". Ostrzeżenie finalizacji o
  wierszach do pominięcia prowadzi teraz jednym kliknięciem wprost do tabeli
  odfiltrowanej do tych wierszy. ([#import-filtr-rodzaj-dopasowania](https://github.com/iplweb/bpp/issues/import-filtr-rodzaj-dopasowania))
- Weryfikacja jednostek (import pracowników): auto-dopasowana jednostka jest
  teraz linkiem do swojej publicznej strony oraz ma odnośnik „admin" do edycji
  w panelu administracyjnym. ([#import-jednostki-linki-dopasowania](https://github.com/iplweb/bpp/issues/import-jednostki-linki-dopasowania))
- Import pracowników rozpoznaje teraz kolumny „Data od"/„Data do" (daty
  zatrudnienia), „Gł. zakład pracy" (podstawowe miejsce pracy) oraz podwójną
  kolumnę „Wymiar etatu" (tekst + ułamek), sprowadzając wymiar do jednej
  kanonicznej postaci i odrzucając wiersz, gdy obie wersje wymiaru się różnią. ([#import-kolumny-wykaz](https://github.com/iplweb/bpp/issues/import-kolumny-wykaz))
- Na stronie wyników importu pracowników można pobrać oryginalny plik XLSX oraz
  kanoniczny, skorygowany plik „po imporcie" (z identyfikatorami BPP i poprawnymi
  wartościami z bazy), gotowy do ponownego, bezobsługowego wczytania. ([#import-pobieranie-plikow](https://github.com/iplweb/bpp/issues/import-pobieranie-plikow))
- Import POLON: lista importów pokazuje uczelnię, z której import został
  zaczęty, i jest zawężona do bieżącej uczelni (multi-hosted) — importy
  jednej uczelni nie pojawiają się na stronie innej. Stare importy sprzed
  wprowadzenia pola (bez uczelni) pozostają widoczne wszędzie. ([#import-polon-uczelnia-lista](https://github.com/iplweb/bpp/issues/import-polon-uczelnia-lista))
- Import pracowników przyjmuje teraz pliki **CSV** (obok XLSX) — z automatycznym
  wykrywaniem formatu, kodowania (UTF-8/CP1250) i separatora (``;``/``,``/tab). ([#import-pracownikow-csv-zrodla](https://github.com/iplweb/bpp/issues/import-pracownikow-csv-zrodla))
- Import pracowników: gdy dopasowanie po nazwisku trafi na rekord-duplikat, operacje zatrudnienia (przypisanie do jednostki, zmiana miejsca pracy, przepięcia) kierowane są teraz do rekordu głównego autora — oryginału z ORCID, tytułem i odpowiednikiem w API instytucjonalnym PBN — bez scalania rekordów. Widoki rezultatów, odpięć i audytu wzbogacono o ORCID, linki do profilu autora i panelu admina oraz wskaźnik pochodzenia z API instytucjonalnego PBN; dodano zbiorcze zaznaczanie odpięć z bieżącego filtra tabeli oraz aktywne wyszukiwanie i stronicowanie (DataTables) na ekranie audytu. Przekolorowano plakietki statusów dopasowania autora (m.in. „wielu kandydatów" na czerwono, osobny kolor dla wyboru operatora). ([#import-pracownikow-dedup-ui](https://github.com/iplweb/bpp/issues/import-pracownikow-dedup-ui))
- Import pracowników ma teraz ekran **mapowania kolumn**: pliki z inaczej
  nazwanymi lub brakującymi kolumnami można dopasować do pól systemowego importu
  (z auto-propozycją i zapisywalnymi profilami dla powtarzalnych plików). ([#import-pracownikow-mapowanie-kolumn](https://github.com/iplweb/bpp/issues/import-pracownikow-mapowanie-kolumn))
- Import pracowników potrafi teraz w podglądzie utworzyć nowego autora dla wierszy
  bez dopasowania (checkbox „utwórz nowego autora" — tworzenie następuje dopiero
  przy zapisie do bazy). Odpięcia autorów spoza pliku pokazywane są jako lista
  per-autor z checkboxami (domyślnie odznaczone); zakończenie zatrudnienia
  wykonuje się tylko dla zaznaczonych, dopiero w fazie zapisu, ze świeżą weryfikacją
  stanu bazy. ([#import-pracownikow-nowy-autor-odpiecia](https://github.com/iplweb/bpp/issues/import-pracownikow-nowy-autor-odpiecia))
- Import pracowników rozbija teraz sklejoną komórkę „tytuł/imię/nazwisko" na
  składniki i pokazuje **pewność dopasowania** każdego autora (twardy match /
  zgadywanie / wielu kandydatów / brak). Niepewne wiersze można poprawić w
  podglądzie: skorygować rozbicie nazwiska albo wybrać właściwego kandydata z
  listy — bez ponownego wgrywania pliku. ([#import-pracownikow-parser-pewnosc](https://github.com/iplweb/bpp/issues/import-pracownikow-parser-pewnosc))
- Import pracowników potrafi teraz przepiąć prace autora ze starej jednostki na
  jednostkę z pliku: w podglądzie pojawia się kolumna „Przepnij prace” z checkboxem
  (oraz akcja zbiorcza dla wszystkich wierszy z różnicą jednostki), a samo
  przepięcie wykonuje się dopiero w fazie zapisu do bazy. Każde przepięcie jest
  rejestrowane jako powiązane z importem i można je cofnąć z widoku „Przemapowanie
  prac autora” — z raportem, ile przypisań przywrócono, a ile pominięto z powodu
  późniejszych zmian afiliacji. ([#import-pracownikow-przepiecie-prac](https://github.com/iplweb/bpp/issues/import-pracownikow-przepiecie-prac))
- Import pracowników: gdy na starcie nie wybrano masowego przepięcia prac,
  krok z autorami w ogóle nie pokazuje kontrolek przepinania — ani
  per-wierszowych checkboxów, ani przycisku „Zaznacz przepięcie prac dla
  wszystkich z różnicą jednostki”. ([#import-przepinanie-gate](https://github.com/iplweb/bpp/issues/import-przepinanie-gate))
- Uczytelniono stronę wyników importu pracowników. Pasek filtrów podzielono na
  zawsze widoczne (jednostka, tytuł naukowy, data od/do — radia w poziomie)
  i zwijane („Więcej filtrów…"), dodano licznik „Pokazano X z Y rekordów".
  Kartę rekordu przebudowano: przycisk „zmień autora" trafił pod dopasowanego
  autora, porównania plik→baza układają się w siatkę, a pola stopnia służbowego
  i stanowiska dydaktycznego są ukrywane, gdy plik ich nie zawiera. Etykietę
  „baza:" zmieniono na czytelniejsze „obecnie:". ([#import-rezultaty-filtry](https://github.com/iplweb/bpp/issues/import-rezultaty-filtry))
- Na ekranie „Rezultaty” importu pracowników dodano selektor liczby
  wierszy na stronę (10 / 25 / 50 / 100 / wszystkie, domyślnie 25) wraz
  z pagerem. Paginacja działa po stronie klienta i współgra z istniejącym
  paskiem filtrów. Ogranicza rozmiar renderowanego drzewa DOM, dzięki
  czemu edycja dopasowanego autora przez Select2 nie spowalnia się przy
  importach z dużą liczbą wierszy. ([#import-rezultaty-paginacja](https://github.com/iplweb/bpp/issues/import-rezultaty-paginacja))
- Import pracowników rozpoznaje i weryfikuje stopnie służbowe oraz stanowiska
  dydaktyczne (pełne ekrany weryfikacji, jak tytuły), a także rozbija kolumnę
  „nazwisko imię", parsuje złożoną nazwę komórki i importuje adres e-mail. ([#import-slowniki-pipeline](https://github.com/iplweb/bpp/issues/import-slowniki-pipeline))
- Dodano słowniki „stopień służbowy" (na autorze) oraz „stanowisko dydaktyczne"
  (na powiązaniu autor-jednostka), dostępne w panelu „Dane systemowe". Tabela
  podglądu importu pracowników porównuje e-mail, stopień służbowy i stanowisko
  dydaktyczne z danymi w bazie i podświetla różnice; e-mail ustawiany jest tylko
  dla nowo tworzonych autorów (istniejących nie nadpisuje), a niepoprawny lub zbyt
  długi adres jest pomijany z ostrzeżeniem, bez przerywania analizy. ([#import-slowniki-stopnie-stanowiska](https://github.com/iplweb/bpp/issues/import-slowniki-stopnie-stanowiska))
- Nowa aplikacja ``import_sqlite``: import danych z plików SQLite generowanych
  przez zewnętrzne harvestery bibliograficzne (pierwszy obsługiwany typ rekordu:
  patenty). Polecenie ``import_sqlite_scan`` skanuje plik i wypisuje CSV-e do
  przeglądu (unikalni twórcy z kandydatami dopasowania oraz lista rekordów),
  a ``import_sqlite_apply`` — po ręcznym uzgodnieniu twórców w kolumnie
  ``decyzja`` — tworzy lub aktualizuje rekordy (idempotentnie po numerze prawa
  wyłącznego). Dopasowanie twórców reużywa komparatora autorów BPP. ([#import-sqlite-patenty](https://github.com/iplweb/bpp/issues/import-sqlite-patenty))
- Import pracowników synchronizuje teraz daty zatrudnienia (data od / data do)
  wokół pojęcia okresu identyfikowanego przez „datę od": ta sama data od
  uzupełnia „datę do" istniejącego okresu, a inna data od tworzy nowy okres
  zatrudnienia (nowy rekord powiązania autor-jednostka). Obie daty są widoczne w
  porównywarce „plik vs baza" w podglądzie, a „data do" jest wstawiana tylko gdy
  w bazie jest pusta (różnicę pokazujemy, nie nadpisujemy). ([#import-sync-daty-zatrudnienia](https://github.com/iplweb/bpp/issues/import-sync-daty-zatrudnienia))
- Tabela autorów w imporcie pracowników jest teraz dwuwierszową „kartą"
  (mieści się w interfejsie, akcje dopasowania autora i przepięcia prac mają
  miejsce), a nad nią pasek filtrów pozwala pokazać osoby, u których dane pole
  (jednostka, e-mail, tytuł naukowy, stopień służbowy, funkcja w jednostce,
  stanowisko dydaktyczne) jest zmienione, zgodne albo puste w pliku (łączenie
  pól przez „i"). Doszły kolumny porównania „plik → baza" dla tytułu naukowego
  i funkcji w jednostce, a etykiety pól mapowania doprecyzowano („Tytuł /
  stopień naukowy (np. dr, dr hab, prof)", „Stopień służbowy (np. major,
  kapitan)"). ([#import-tabela-dwuwierszowa](https://github.com/iplweb/bpp/issues/import-tabela-dwuwierszowa))
- Podgląd importu pracowników pokazuje teraz zmiany wymiaru etatu, grupy
  pracowniczej i podstawowego miejsca pracy (gdy kolumny są zmapowane), a wiersze
  bez dopasowania mają jawny wybór „Pomiń / Utwórz nowego / Dopasuj". Przed
  zapisem osób hub ostrzega, ile wierszy bez dopasowania zostanie pominiętych. ([#import-widocznosc-zatrudnienia](https://github.com/iplweb/bpp/issues/import-widocznosc-zatrudnienia))
- Importer publikacji: wklejony BibTeX ``@patent{...}`` jest teraz rozpoznawany
  i parsowany (numer zgłoszenia, uprawniony, jurysdykcja, rodzaj prawa, data
  zgłoszenia) zamiast lądować z pustym typem publikacji. Dodano
  ``_create_patent`` tworzące prawdziwy rekord ``bpp.Patent`` (z odfiltrowaniem
  pól ``typ_kbn``/``charakter_formalny``, których ten model nie ma) oraz pole
  ``ImportSession.rodzaj_rekordu`` sterujące trójstronnym dispatchem
  (ciągłe/zwarte/patent) — na razie dostępne programistycznie, wizard nie ma
  jeszcze UI do wyboru "Patent" jako rodzaju rekordu ani kroku edycji pól
  patentowych (osobna praca).

  Przy okazji: formularz weryfikacji nie pozwala już wybrać "Patent" (ani
  "Praca doktorska"/"Praca habilitacyjna") jako charakteru formalnego dla
  wydawnictwa ciągłego/zwartego — wcześniej taki wybór tworzył zmieszany,
  utykający w adminie rekord (importer omija ``full_clean()``, więc guard
  ``ZapobiegajNiewlasciwymCharakterom`` nigdy się nie odpalał). ([#importer-bibtex-patenty](https://github.com/iplweb/bpp/issues/importer-bibtex-patenty))
- Importer publikacji: wklejenie wielu wpisów BibTeX naraz tworzy teraz
  "paczkę" prac (``MultipleWorksImport``), którą można zaimportować po jednej
  z listy — z osobnym statusem każdego wpisu (oczekuje / zaimportowany / błąd /
  pominięty / uszkodzony), pomijaniem i ponawianiem. Wcześniej z wielu wklejonych
  wpisów po cichu importowany był tylko pierwszy; teraz żaden wpis (w tym
  uszkodzony) nie ginie bez śladu. ([#importer-bibtex-wiele-prac](https://github.com/iplweb/bpp/issues/importer-bibtex-wiele-prac))
- Strona główna importera publikacji pokazuje teraz kafle źródeł danych
  (BibTeX, CrossRef, PBN, DSpace, pozostałe strony WWW) z ikoną i krótkim
  opisem „co i skąd", zamiast od razu pełnego formularza. Kliknięcie kafla
  przechodzi (przez HTMX, z prawdziwą zmianą adresu i historią przeglądarki —
  Wstecz/Naprzód oraz odświeżenie działają poprawnie) do formularza pobrania
  danych wybranego źródła. Pod kaflami pojawił się też slim-bar z liczbą
  importów w toku, linkujący do pełnej listy sesji. ([#importer-kafelki-landing](https://github.com/iplweb/bpp/issues/importer-kafelki-landing))
- Importer publikacji: kreator ma teraz pełne UI dla patentów. Wklejenie
  BibTeX ``@patent{...}`` automatycznie oznacza rekord jako patent, a krok
  „Weryfikacja" pokazuje trój-drożny wybór rodzaju (ciągłe/zwarte/patent) i —
  dla patentu — edytowalne pola patentowe (numer zgłoszenia, data zgłoszenia,
  numer prawa wyłącznego, data decyzji, rodzaj prawa, uprawniony, wdrożenie,
  wydział) zamiast bezsensownych dla patentu charakteru formalnego/typu MNiSW.
  Ścieżka patentu pomija kroki „Źródło" i „Sprawdź w PBN" (patent nie ma
  czasopisma/wydawcy i nie jest wysyłany do PBN), prowadząc: Weryfikacja →
  Autorzy → Punktacja (ręczna) → Przegląd → Utwórz. Operator może też ręcznie
  przełączyć rekord na/z patentu w kroku Weryfikacji. ([#importer-patenty-ui](https://github.com/iplweb/bpp/issues/importer-patenty-ui))
- Importer publikacji: po wybraniu kafla źródła krok 1 pokazuje teraz wyłącznie
  pole na dane wybranego dostawcy (textarea dla BibTeX, jedno pole na adres/DOI
  dla pozostałych), bez powtórnego wyboru źródła i bez listy sesji pod spodem.
  Kafle źródeł układają się w 3 kolumny (3 + 2), przyciski nawigacyjne mają
  normalny rozmiar zamiast pomniejszonego, a etykiety statusów na liście sesji
  są zielone tylko dla importów zakończonych (w toku — szare/pomarańczowe,
  błędy — czerwone). ([#importer-uproszczenie-kafelki](https://github.com/iplweb/bpp/issues/importer-uproszczenie-kafelki))
- Panel administracyjny jednostek: przy instalacji z wieloma uczelniami (>1)
  lista jednostek dostaje filtr „uczelnia", którym superuser może zawęzić widok
  do jednej uczelni. Na instalacji z jedną uczelnią filtr się nie pokazuje. ([#jednostka-admin-filtr-uczelnia](https://github.com/iplweb/bpp/issues/jednostka-admin-filtr-uczelnia))
- Warstwa autoryzacji OAuth 2.1 dla serwera MCP: BPP działa jako Authorization
  Server (`django-oauth-toolkit`) z endpointami `/o/authorize`, `/o/token`,
  `/o/revoke_token`, własnym Dynamic Client Registration `/o/register/` (RFC 7591)
  i metadanymi `/.well-known/oauth-authorization-server` (RFC 8414). API `/api/v1/`
  przyjmuje token `Bearer` z uprawnieniami zalogowanego użytkownika (odczyt),
  udostępnia endpoint `/api/v1/whoami/` do weryfikacji tożsamości i jest twardo
  read-only dla tokenów. Logowanie w kroku zgody korzysta ze wszystkich metod BPP
  (hasło/LDAP/Microsoft/ORCID/Keycloak). Tokeny są krótkotrwałe, z rotacją refresh
  i unieważnieniem przy zmianie hasła lub dezaktywacji konta. ([#mcp-oauth-authorization](https://github.com/iplweb/bpp/issues/mcp-oauth-authorization))
- Eksport wyników Multiseek do formatów dokumentu: **HTML** i **DOCX (Word)** —
  odwzorowują aktualny widok (lista opisów lub tabela punktacyjna). W widoku
  BibTeX dostępny jest eksport do pliku **.bib**. Formaty pojawiają się w
  rozwijanym menu „Eksport" obok istniejących CSV/XLSX. ([#multiseek-eksport-html-docx-bibtex](https://github.com/iplweb/bpp/issues/multiseek-eksport-html-docx-bibtex))
- Zezwolono na planowanie przyszłych dat zakończenia zatrudnienia w powiązaniach
  autor–jednostka (np. z góry ustalony koniec umowy). Import listy pracowników
  z datą końca w przyszłości nie przerywa się już na ograniczeniu bazy danych;
  w miejsce dawnego zakazu wprowadzono odporny na czas warunek „początek pracy
  wcześniejszy niż koniec". ([#przyszle-daty-zatrudnienia](https://github.com/iplweb/bpp/issues/przyszle-daty-zatrudnienia))
- Bezpieczeństwo: w konfiguracji produkcyjnej włączono nagłówki transportu —
  ``SECURE_CONTENT_TYPE_NOSNIFF``, ``SECURE_SSL_REDIRECT`` oraz HSTS
  (``SECURE_HSTS_SECONDS`` = 1 rok, z ``INCLUDE_SUBDOMAINS``) jako
  defense-in-depth wobec ataków typu SSL-strip/MITM i MIME-sniffing. ([#security-hsts-nosniff](https://github.com/iplweb/bpp/issues/security-hsts-nosniff))
- Bezpieczeństwo: formularz resetu hasła jest ograniczany liczbą żądań
  per adres IP (domyślnie 5 na godzinę) — chroni przed zalewaniem skrzynek
  mailami resetu (email-bombing) wzmacnianym przez kolejkę Celery. ([#security-password-reset-ratelimit](https://github.com/iplweb/bpp/issues/security-password-reset-ratelimit))
- Formularz zgłaszania publikacji może teraz wymagać od niezalogowanych
  użytkowników weryfikacji proof-of-work ALTCHA (self-hosted, bez usług
  zewnętrznych, zgodny z RODO) — jako ochrona przed automatycznym spamem.
  Funkcja jest domyślnie **wyłączona** (opt-in: ``ZGLOS_CAPTCHA_ENABLED``);
  klucz ``ALTCHA_HMAC_KEY`` jest generowany automatycznie po stronie wdrożenia.
  Obok weryfikacji pojawia się informacja, że zalogowanie się ją pomija.
  Dodatkowo: zalogowany użytkownik z ustawionym adresem e-mail ma to pole
  zablokowane do edycji (wypełniane adresem z konta). ([#zglos-captcha-altcha](https://github.com/iplweb/bpp/issues/zglos-captcha-altcha))
- Retencja porzuconych plików tymczasowych kreatora zgłaszania publikacji jest
  teraz uruchamiana automatycznie jako cykliczne zadanie Celery beat (co 6 h),
  obok pozostałych zadań czyszczących. Rdzeń czyszczenia jest współdzielony z
  management-commandą ``wyczysc_zglos_tmp`` (do ręcznych/ops uruchomień). Dzięki
  temu retencja jedzie razem z kodem aplikacji — nie wymaga osobnej konfiguracji
  crona po stronie wdrożenia. ([#zglos-tmp-celerybeat](https://github.com/iplweb/bpp/issues/zglos-tmp-celerybeat))
- Eksport wyników wyszukiwania (multiseek) do XLSX zyskał kolumny „Źródło" oraz
  „Typ MNiSW/MEiN", a także drugi wariant, w którym cały opis bibliograficzny
  jest w jednej kolumnie (obok IF, PK, Charakter, Typ MNiSW/MEiN). Wybór wariantu
  odbywa się z rozwijanego przycisku „Eksport" nad listą wyników (FD#373). ([#fd373](https://github.com/iplweb/bpp/issues/fd373))
- Import pracowników — ekran weryfikacji jednostek: pole „Mapuj na" jest teraz
  przeszukiwalną listą (Select2), a widoczne pole-cel zależy od decyzji: „Mapuj"
  pokazuje listę jednostek, „Utwórz nową" — wybór wydziału (z opcją utworzenia
  w korzeniu). Wybór wydziału nie ogranicza już listy w „Mapuj na". ([#import-jednostki-mapuj-select2](https://github.com/iplweb/bpp/issues/import-jednostki-mapuj-select2))
- Utwardzenia bezpieczeństwa logowania SSO (OIDC): tożsamość i decyzja
  o zaufaniu kotwiczone na podpisanym id_token (``sub``/``iss``/
  ``email_verified`` autorytatywne, kontrola zgodności ``sub`` z userinfo
  wg OIDC Core §5.3.2), walidacja ``aud``/``azp`` tokenu względem
  ``client_id``, czyszczenie nieaktualnych flag trybu linkowania konta,
  pomijanie kont zdezaktywowanych przy dopasowaniu po ``(issuer, sub)``
  oraz stały dostęp do „Połącz konto z SSO" w profilu (multi-realm). ([#oidc-hardening-p2](https://github.com/iplweb/bpp/issues/oidc-hardening-p2))
- Kosztowne endpointy wyszukiwania API (``/api/v1/szukaj/`` pełnotekstowe oraz
  ``/api/v1/autor/`` z filtrem ``nazwisko__icontains``) mają teraz limity liczby
  żądań (osobne dla anonimowych i zalogowanych), chroniące przed nadużyciami.
  Globalny throttling reszty API pozostaje wyłączony bez zmian. ([#sec-r3-api-search-throttle](https://github.com/iplweb/bpp/issues/sec-r3-api-search-throttle))
- API ``/api/v1/`` zyskało wyszukiwanie: nowy endpoint ``GET /api/v1/szukaj/``
  (rankowane wyszukiwanie pełnotekstowe po wszystkich typach publikacji, parametry
  ``q``, ``rok_od``, ``rok_do``, paginacja LimitOffset), filtr ``autor/?nazwisko=``
  (dopasowanie częściowe, bez rozróżniania wielkości liter) oraz filtr ``?autor=``
  na endpointach ``wydawnictwo_ciagle_autor`` / ``wydawnictwo_zwarte_autor`` /
  ``patent_autor`` (pełny harvest prac autora). Endpoint ``/szukaj/`` respektuje ukrywanie rekordów
  (``nie_eksportuj_przez_api``, ukryte statusy korekty) oraz zawężenie
  multi-uczelnia.
- Ekran szczegółów importu pracowników pozwala teraz **dopasować wiersz z
  pliku do istniejącego już w bazie autora**, zamiast edytować dane wejściowe
  zaczytane z pliku. Dla wierszy bez dopasowania lub z wieloma kandydatami
  dostępna jest wyszukiwarka autorów uczelni (obejmująca również osoby bez
  bieżącego zatrudnienia — np. przeniesione lub dopiero zatrudniane), a
  dopasowania pewne i luźne można w każdej chwili podmienić przyciskiem
  „zmień autora". Usunięto możliwość ręcznej edycji imion, nazwiska i tytułu
  odczytanych z pliku — tych danych już się nie nadpisuje z poziomu podglądu.
- Eksport schematu DjangoQL dla LLM obejmuje teraz trzy kanoniczne korzenie
  (``bpp.Rekord``, ``bpp.Autor``, ``bpp.Autorzy``) — pełny round-trip dla
  endpointów ``/api/v1/zapytanie/{rekord,autor,autorzy}/``. Komenda
  ``opisz_schemat_djangoql_dla_llm`` zyskała tryb ``--wszystkie-korzenie``
  (generuje wszystkie trzy naraz) oraz wyprowadzanie ścieżki wyjścia z ``--model``.
  Wszystkie korzenie używają tego samego bezpiecznego ``RekordLLMSchema``
  (blocklist PII + brak nazw instytucji + wartości tylko bezpiecznych słowników).
- Import pracowników i jednostek jest teraz **dwustopniowy: najpierw struktura,
  potem osoby**. Po analizie hub prowadzi przez Krok 1 (rozstrzygnij i zapisz
  jednostki, ewentualnie tytuły) i dopiero potem odblokowuje Krok 2 (import osób).

  - „Zapisz tylko jednostki" / „Zapisz jednostki + tytuły" (przyciski obok siebie,
    normalny rozmiar) **nie ustawiają już całego importu na „zintegrowany"** —
    import dostaje osobny stan **„struktura zapisana (osoby czekają)"**, z którego
    dokańcza się import osób przyciskiem „Zapisz osoby do bazy".
  - Import osób jest **zablokowany**, a szczegóły autorów (kafelki „Ludzie z XLS"
    / „Ludzie spoza XLS") **ukryte**, dopóki jednostki nie zostaną zapisane —
    przypisywanie autorów bez kompletnej listy jednostek nie ma sensu.
- Import pracowników i struktury pozwala teraz utworzyć z przeanalizowanego
  pliku **samą strukturę — bez importu osób**. Na ekranie przeglądu, obok
  przycisku „Zapisz do bazy" (pełny import: struktura + osoby), dostępne są
  dwie dodatkowe akcje: „Utwórz tylko jednostki" (same jednostki) oraz
  „Utwórz jednostki + tytuły" (jednostki i tytuły naukowe). Oba warianty
  tworzą wyłącznie strukturę i **nie dotykają autorów ani ich zatrudnień**.
  Po takim imporcie ponowna analiza pliku wraca do pełnego zakresu.
- Import pracowników nie przerywa się już, gdy jednostka wskazana w pliku
  nie istnieje w bazie. Analiza klasyfikuje każdą jednostkę: dokładne
  dopasowanie, dopasowanie automatyczne po bardzo zbliżonej nazwie
  (z widocznym oznaczeniem) albo brak dopasowania. Jednostki bez
  dopasowania trafiają na nowy ekran „Weryfikacja jednostek", gdzie można
  je utworzyć, zmapować na istniejącą lub pominąć — a właściwe utworzenie
  odbywa się dopiero przy zapisie importu. Nowe jednostki są zakładane pod
  wybranym wydziałem (albo pod „Wydziałem Domyślnym" / w korzeniu, zależnie
  od ustawienia uczelni ``Używaj wydziałów``). Zachowanie można wyłączyć
  przełącznikiem ``Twórz brakujące jednostki`` na ekranie mapowania kolumn.
- Import pracowników rozpoznaje teraz osobną kolumnę ``Drugie imię``.
  Na ekranie mapowania kolumn można wskazać ją jako oddzielne pole; przy
  integracji drugie imię jest doklejane do pierwszego w jednym polu imion
  autora (np. ``Jan`` + ``Paweł`` → ``Jan Paweł``). Pliki kadrowe rozbijające
  imiona na dwie kolumny nie tracą już drugiego imienia.
- Import pracowników: gdy wszystkie jednostki i tytuły z pliku są już w bazie,
  kreator pomija Krok 1 (zapis struktury) i pokazuje od razu Krok 2 (import osób).
  W Kroku 1 przyciski „Zobacz tytuły" i „Zapisz jednostki + tytuły" chowają się,
  gdy nie ma żadnego tytułu do utworzenia. Opcja „przepnij wszystkie prace" ma
  wyraźniejszy, wieloliniowy opis (jest groźna na dojrzałej bazie) i przy
  zaznaczaniu wymaga świadomego potwierdzenia.
- Import pracowników: gdy zapis struktury (Krok 1) nie utworzy niczego nowego —
  wszystkie jednostki i słowniki są już w bazie — przycisk zmienia się na
  „Przejdź do kolejnego kroku", a klik przenosi od razu do Kroku 2 (import osób)
  z pominięciem ekranu „Struktura zapisana" (nic nie zapisano, więc celebracja
  byłaby myląca). Przycisk potwierdzania kandydata przy „Wielu kandydatach" na
  ekranie rezultatów jest teraz normalnej wielkości i ma etykietę „potwierdź".
- Importer publikacji: dla źródeł spoza PBN dodano przed krokiem „Przegląd"
  nowy krok „Sprawdź w PBN". Zalogowany do PBN operator wyszukuje odpowiednik
  pracy po DOI, tytule i stronie WWW (do 10 pozycji na oś), może obejrzeć
  rekordy w PBN i wybrać jeden z nich jako odpowiednik PBN importowanej pracy.
  Niezalogowanemu operatorowi proponujemy zalogowanie się do PBN lub pominięcie
  kroku (weryfikacja jest opcjonalna). Zastąpiono dotychczasowe ciche
  dopasowywanie odpowiednika po DOI jawnym wyborem operatora.
- Importer publikacji: rok publikacji można wpisać lub poprawić ręcznie na
  kroku weryfikacji. Gdy źródło (np. rekord CrossRef) nie zawiera roku wydania,
  operator uzupełnia go sam, dzięki czemu importer może zaproponować punktację i
  utworzyć rekord zamiast zatrzymywać się na komunikacie „brak roku publikacji".
- Listy „ludzie spoza XLS" (odpięcia) oraz autorów w imporcie pracowników mają
  teraz filtrowanie i sortowanie po stronie przeglądarki (DataTables), zgodne z
  htmx (podmiana wierszy) i leniwym pickerem autora (Select2).
- Moduł nazywa się teraz w interfejsie „import pracowników i jednostek”
  (menu, tytuły, okruszki) — zamiast samego „import pracowników”.
- Na stronie edycji zgłoszenia publikacji w adminie przycisk „Użyj importera"
  znajduje się teraz w pasku akcji nad tabelą (obok „Zwróć do autora"), a nie
  w wierszu tabeli. Gdy zgłoszenie ma rozpoznany numer DOI, importer otwiera się
  z wypełnionym providerem CrossRef; gdy jest tylko adres strony — z importem
  z ogólnej strony WWW; gdy zgłoszenie nie ma żadnego adresu, przycisk się nie
  pojawia (FD#430).
- Plik „po imporcie” (do pobrania po zakończeniu importu pracowników) jest
  teraz zamrażany przy finalizacji — zapisywany raz, jako trwały rekord tego,
  co faktycznie trafiło do BPP. Późniejsze zmiany danych autorów nie mają już
  wpływu na wcześniej pobrany plik. Dla importów zakończonych przed tą zmianą
  plik jest nadal budowany na bieżąco z aktualnego stanu bazy.
- Szczegóły importu pracowników prezentowane są teraz jako **przegląd z
  kafelkami**: „Jednostki", „Ludzie z XLS", „Ludzie spoza XLS" oraz „Tytuły".
  Każdy kafelek pokazuje liczby do rozstrzygnięcia (m.in. dopasowania pewne,
  luźne i do zaakceptowania) i prowadzi do dedykowanej podstrony z tabelą,
  formularzem i szczegółami. Kafelki „Jednostki" i „Tytuły" pojawiają się
  tylko wtedy, gdy jest co weryfikować. Listę powiązań autor–jednostka spoza
  importowanego pliku (odpięcia) wydzielono na osobną stronę.
- Tytuły naukowe z importowanego pliku są teraz dopasowywane do słownika, a
  brakujące można **utworzyć podczas importu** — analogicznie do jednostek.
  Nazwy nierozpoznane trafiają na ekran weryfikacji, gdzie można je utworzyć,
  zmapować na istniejący tytuł albo pominąć; nazwę i skrót nowego tytułu można
  poprawić przed zapisem. Wcześniej tytuł spoza słownika był po cichu
  pomijany, przez co autor pozostawał bez tytułu. Automatyczne tworzenie
  brakujących tytułów można wyłączyć na ekranie mapowania kolumn.
- Widok „Szukaj zapytaniem" korzysta teraz z ograniczonego schematu DjangoQL
  (allow-lista rdzenia bibliograficznego): podpowiedzi i zapytania obejmują tylko
  modele publikacji, autorów, jednostek, źródeł i słowniki, bez szumu z
  wewnętrznych tabel PBN / importu / deduplikacji / ewaluacji. Wyszukiwanie
  DjangoQL w panelu administracyjnym pozostaje pełne. Dodano też komendę
  ``manage.py opisz_schemat_djangoql_dla_llm`` generującą zwięzły, ostemplowany
  wersją opis tej przestrzeni wyszukiwania dla modeli językowych (LLM).

### Usunięto

- Usunięto martwy kod integracji słownika dyscyplin (``integruj_dyscypliny``
  i pomocnicze funkcje w ``pbn_integrator/utils/dictionaries.py``). Kod ten
  wywoływał nieistniejącą metodę klienta ``get_discipline_groups()`` i zakładał
  nieaktualny kształt odpowiedzi PBN — nie miał żadnego produkcyjnego wywołania,
  a jedynie testy charakteryzujące zepsuty kontrakt. Właściwa synchronizacja
  dyscyplin odbywa się przez ``download_disciplines()``/``sync_disciplines()``. ([#pbn-remove-dead-disciplines-legacy](https://github.com/iplweb/bpp/issues/pbn-remove-dead-disciplines-legacy))


## bpp 202607.1397 (2026-07-08)

### Naprawione

- Liczniki filtrów w adminie: naprawiono ``NoReverseMatch`` (połykany wyjątek,
  szum w logach/Rollbarze) przy filtrowaniu changelistów adminów bez endpointu
  ``_filter_count`` (np. użytkownicy). Licznik jest teraz liczony wyłącznie tam,
  gdzie admin faktycznie wystawia ten endpoint. ([#admin-filter-count-bppuser](https://github.com/iplweb/bpp/issues/admin-filter-count-bppuser))
- API ``/api/v1/patent/{id}/`` zwracało błąd 500 dla patentów z ustawionym
  rodzajem prawa patentowego (goły ``RelatedField`` nie miał reprezentacji).
  Pole ``rodzaj_prawa`` jest teraz serializowane jako jego nazwa. ([#api-patent-rodzaj-prawa](https://github.com/iplweb/bpp/issues/api-patent-rodzaj-prawa))
- Naprawiono błąd 500 (NoReverseMatch) w API REST dla ``/api/v1/praca_doktorska/``
  oraz ``/api/v1/praca_habilitacyjna/``, gdy rekord miał ustawionego wydawcę —
  pole ``wydawca`` generowało hiperłącze bez przestrzeni nazw ``api_v1:``. ([#api-praca-doktorska-habilitacyjna-wydawca](https://github.com/iplweb/bpp/issues/api-praca-doktorska-habilitacyjna-wydawca))
- Import PBN: obca jednostka uczelni nie musi już być podpięta do wydziału. Uczelnie nieużywające wydziałów nie dostają fałszywego alertu „Obca jednostka nie jest podpięta do żadnego wydziału tej uczelni" — wystarczy poprawnie ustawiony FK ``Uczelnia.obca_jednostka``. ([#obca-jednostka-bez-wydzialu](https://github.com/iplweb/bpp/issues/obca-jednostka-bez-wydzialu))
- Import z PBN jest teraz odporny na niekompletne i zdryfowane rekordy — pojedynczy zły wpis nie wywala już całego wsadu, tylko jest pomijany, liczony i raportowany. Rekordy strukturalnie nieimportowalne (bez wersji bieżącej, bez typu obiektu, rozdział bez książki nadrzędnej) są jawnie pomijane; nieznane klucze z PBN (np. ``reviewers``) trafiają do adnotacji zamiast przerywać import; zdublowane lub brakujące rekordy słownika języków degradują do języka domyślnego zamiast wywalać rekord; a książki bez wydawcy poprawnie wchodzą (i nie wywracają post-importowej punktacji zwartych). ([#pbn-import-hardening](https://github.com/iplweb/bpp/issues/pbn-import-hardening))
- Import z PBN: czasopisma bez ISSN (PBN podsyła wtedy syntetyczny placeholder ``xpbn-<uuid>``) nie wywalają już importu błędem ``value too long`` — placeholder jest traktowany jako brak ISSN. Dotyczy zarówno masowego importu źródeł MNiSW, jak i importu pojedynczej publikacji z PBN. ([#pbn-xpbn-issn](https://github.com/iplweb/bpp/issues/pbn-xpbn-issn))
- Upload punktacji źródła: wartości dziesiętne wpisane z przecinkiem (np.
  ``impact_factor`` = ``3,2``) nie wywalają już zapisu błędem 500 — przecinek
  jest normalizowany do kropki. Dotyczy zarówno tworzenia, jak i nadpisywania
  punktacji; wartość niepoprawna po normalizacji zwraca teraz czytelny błąd 400
  zamiast 500. ([#punktacja-przecinek-dziesietny](https://github.com/iplweb/bpp/issues/punktacja-przecinek-dziesietny))
- Na stronie głównej nagłówek sekcji ze strukturą organizacyjną pokazuje
  teraz „Wybierz jednostkę" (zamiast zawsze „Wybierz wydział"), gdy uczelnia
  nie używa wydziałów (opcja „Używaj wydziałów" ustawiona na NIE).

### Usprawnienie

- Import POLON i import absencji: gdy import uruchomiono bez zapisu do bazy
  (tryb podglądu), na stronie wyników pojawia się przycisk „Zapisz ten import
  do bazy danych", który po potwierdzeniu uruchamia ten sam import ponownie,
  tym razem z zapisem zmian do bazy. ([#import-polon-zapis-do-bazy](https://github.com/iplweb/bpp/issues/import-polon-zapis-do-bazy))
- W adminie wydawnictw ciągłych dodano filtr „Źródło: status w PBN"
  (skasowany/aktywny/brak) — pozwala wyłapać prace, których źródło jest
  skasowane w PBN. W adminie źródeł dodano filtr „PBN: status"
  (skasowany/aktywny/brak) po statusie odpowiednika źródła w PBN. ([#pbn-status-zrodlo-ciagle](https://github.com/iplweb/bpp/issues/pbn-status-zrodlo-ciagle))
- Zwijanie długich list autorów (powyżej 25 nazwisk) na stronie rekordu jest
  teraz konfigurowalne. Uczelnia ustawia domyślne zachowanie (domyślnie
  włączone), a zalogowany użytkownik może je nadpisać we własnym profilu
  (zawsze zwijaj / nigdy nie zwijaj / jak uczelnia). Usunięto też efekt
  podświetlenia (kolor i poświatę) z nazwisk „naszych" autorów — zostaje
  samo pogrubienie. ([#zwijanie-listy-autorow](https://github.com/iplweb/bpp/issues/zwijanie-listy-autorow))
- Importer publikacji: nowy krok „Punktacja" sugerujący punkty ministerialne (dla artykułów z punktacji źródła, dla monografii/rozdziałów z poziomu wydawcy) z jawnym pokazaniem podstawy albo powodu, gdy sugestia nie jest możliwa; sugestia jest tylko podpowiedzią i pozostaje edytowalna. W kroku dopasowania autorów można teraz ustawić typ autora (autor/redaktor).
- Kasowanie jednostek w panelu administracyjnym jest teraz bezpieczne — usunąć można wyłącznie jednostkę w pełni pustą (bez podjednostek i bez żadnych obiektów przypiętych do niej przez klucze obce). Przy próbie skasowania niepustej jednostki system wyświetla listę tego, co ją blokuje, zamiast po cichu kasować powiązane dane w kaskadzie.
- Na liście jednostek w panelu administracyjnym dodano kolumnę
  „Uczelnia" (za kolumną „Jednostka nadrzędna"), pokazującą skrót
  nazwy uczelni, do której należy dana jednostka.


## bpp 202607.1396 (2026-07-07)

### Naprawione

- Import z PBN pomija obiekty usunięte po stronie PBN (``status == "DELETED"``),
  gdy nie mają jeszcze odpowiednika w BPP — wcześniej taka praca, wydawca lub
  naukowiec (import autorów z uczelni) był tworzony jako nowy rekord w BPP
  (``Wydawnictwo_Ciagle``/``Wydawnictwo_Zwarte``, ``Wydawca``, ``Autor``).
  Dopasowywanie istniejących rekordów BPP pozostaje bez zmian. ([#pbn-import-pomijaj-deleted](https://github.com/iplweb/bpp/issues/pbn-import-pomijaj-deleted))
- Formularz zgłoszenia publikacji nie pozwala już wybrać dla autora jednostki,
  do której nie można się afiliować (węzeł rodzaju „Wydział" albo jednostka
  obca). Zamiast nieczytelnego błędu walidacji przy zapisie zgłaszający dostaje
  komunikat wprost na polu „Jednostka" z prośbą o wskazanie jednostki
  podrzędnej. Zgłoszony autor jest zawsze afiliowany, więc wybór jednostki
  nieprzyjmującej afiliacji nie miał sensu. ([#438](https://github.com/iplweb/bpp/issues/438))
- Importer publikacji nie pozwala już utworzyć pracy, w której autor
  afiliuje do jednostki nieprzyjmującej afiliacji (np. węzła rodzaju
  „Wydział"). Sprawdzenie odbywa się na etapie formularza przeglądu — przed
  zleceniem zadania w tle — więc osoba importująca dostaje czytelny
  komunikat wskazujący autora i jednostkę do poprawienia, zamiast błędu
  walidacji w trakcie tworzenia rekordu. Dodano pomocniczą metodę
  ``Jednostka.przyjmuje_afiliacje()``, która rozstrzyga, czy do danej
  jednostki można afiliować (jednostka obca lub rodzaj z wyłączoną
  afiliacją zwracają „nie"). ([#438](https://github.com/iplweb/bpp/issues/438))
- Adres ``/bpp/wydzial/<slug>/`` przekierowuje teraz także wtedy, gdy
  slug nie odpowiada żadnemu dawnemu wydziałowi, ale istnieje jednostka
  o dokładnie tym slugu (np. wydział założony od razu w drzewie
  jednostek) — użytkownik trafia wówczas wprost na
  ``/bpp/jednostka/<ten-sam-slug>/``. Dotychczasowe przekierowania
  dawnych wydziałów na ich węzły-lustra działają bez zmian; nieznane
  slugi nadal zwracają 404.
- Importer publikacji: sesja pobierania danych (np. z CrossRef po DOI) nie
  zawiesza się już na stałe na „Pobieram dane od dostawcy…". Gdy zadanie w tle
  zginęło poza kontrolą aplikacji (ubity/zgubiony worker Celery), status sesji
  zostawał w nieskończoność w stanie „Trwa pobieranie", a strona odświeżała się w
  kółko. Dodano watchdog: sesja tkwiąca zbyt długo w pobieraniu/tworzeniu rekordu
  jest automatycznie oznaczana jako błąd z możliwością ponowienia. Timeout
  zapytania HTTP do CrossRef jest teraz ustawiony jawnie i konfigurowalny
  (`IMPORTER_STALL_TIMEOUT`, `CROSSREF_API_TIMEOUT`).
- Naprawiono losowe błędy „relacja raport_slotow_raportzerowyentry
  nie istnieje" przy oglądaniu raportu slotów — autorzy zerowi.
  Wyniki raportu odczytywane są z tymczasowej (sesyjnej) tabeli
  PostgreSQL, a odpowiedź renderowana była leniwie — pod serwerem
  ASGI równoległy request (np. websocket powiadomień otwierany przez
  przeglądarkę) mógł w międzyczasie zamknąć połączenie z bazą, przez
  co tabela tymczasowa znikała przed odczytem. Strona raportu
  renderuje się teraz w całości w obrębie tego samego połączenia.

  Dodatkowo przezroczysty reconnect do bazy danych (silnik
  ``django_bpp.db_connclosed_fix``) loguje ostrzeżenie zamiast
  działać po cichu — utrata stanu sesji PostgreSQL (tabele
  tymczasowe, advisory locks) jest teraz widoczna w logach.
- Podświetlanie składni w polu wyszukiwania admina włącza się teraz warunkowo —
  tylko gdy zaznaczono przełącznik „używaj DjangoQL". Przy zwykłym wyszukiwaniu
  podłańcuchowym pole wygląda jak normalny input (wcześniej kolorowanie składni
  było aktywne niezależnie od stanu przełącznika).
- Strona jednostki wyświetlana w stylu wydziału (rodzaj jednostki z
  zaznaczoną opcją „Pokazuj stronę w stylu wydziału") odtwarza układ
  dawnej strony wydziału: panel nagłówka z nazwą, opisem i zestawieniem
  liczb (jednostki aktualne, koła naukowe, jednostki historyczne),
  pod nim wyśrodkowany przycisk „Pokaż wszystkie publikacje" filtrujący
  po wydziale (jak na dawnej stronie wydziału — jeden zwięzły wpis
  w formularzu wyszukiwania zamiast listy wszystkich podjednostek),
  a dalej sekcje strukturalne. Link „Otwórz do edycji" znajduje się
  w prawym górnym rogu panelu. Karty hierarchii „Wchodzi w skład" oraz „Jednostki
  podrzędne" pozostają w tym stylu ukryte — strukturę podjednostek
  prezentują sekcje strukturalne. Na zwykłych jednostkach bez zmian.
- W formularzach raportów poziomu „jednostka" (np. „Raport jednostek")
  pole „Jednostka" nie oferuje już jednostek najwyższego poziomu
  (wydziałów), gdy uczelnia ma włączone używanie wydziałów — dla
  wydziałów przeznaczony jest osobny raport poziomu „wydział". Lista
  podpowiedzi i walidacja pola działają teraz tak samo, jak w rankingu
  autorów.

### Dokumentacja

- Uwaga dla instalacji wielopodmiotowych: migracja ustawiająca „wydziałowi"
  zakaz afiliacji (``RodzajJednostki.autor_moze_afiliowac=False``) rozpoznaje
  rodzaj po nazwie „Wydział". Jeśli w danym tenancie zmieniono nazwę tego
  rodzaju w słowniku, flagę trzeba ustawić ręcznie w panelu administracyjnym
  (słownik „Rodzaje jednostek"), aby zadziałały zabezpieczenia przed afiliacją
  autorów do wydziału. ([#438](https://github.com/iplweb/bpp/issues/438))

### Usprawnienie

- Admin ``Wydawnictwo ciągłe`` i ``Wydawnictwo zwarte`` ma nowy filtr „PBN:
  status" — pozwala wyłapać rekordy powiązane z pracą skasowaną w PBN
  (``DELETED``), aktywną (``ACTIVE``) albo bez powiązania. To samo zawężenie
  działa też w wyszukiwaniu DjangoQL: ``pbn_uid.status = "DELETED"``. ([#admin-filtr-pbn-status](https://github.com/iplweb/bpp/issues/admin-filtr-pbn-status))
- Nowa komenda ``audytuj_afiliacje_jednostek`` — raportuje wiersze przypisań
  autorów (publikacje ciągłe, zwarte, patenty, zgłoszenia) z zaznaczoną
  afiliacją do jednostki, której rodzaj nie dopuszcza afiliacji (np. węzła
  „Wydział" powstałego z konwersji). Z opcją ``--napraw`` odznacza w takich
  wierszach afiliację. Przydatna do porządkowania danych zastanych po
  konwersji Wydział→Jednostka. ([#438](https://github.com/iplweb/bpp/issues/438))
- Na podstronie źródła panel „Dyscypliny naukowe w ewaluacji” pokazuje
  teraz dyscypliny aż do najnowszego roku obecnego w bazie danych i to
  właśnie ten najnowszy rok jest domyślnie rozwinięty. Wcześniej zakres
  prezentowanych lat oraz domyślnie otwarty rok były ustawione na sztywno,
  przez co świeżo wgrane dyscypliny (np. za kolejny rok ewaluacji) nie były
  widoczne bez zmiany w kodzie (Freshdesk 296).
- Słownik „rodzaje jednostek" ma nową opcję „Autor może afiliować".
  Gdy jest odznaczona, przy zapisie pracy z autorem afiliującym na
  jednostkę tego rodzaju system zgłosi błąd walidacji — analogicznie do
  obcej jednostki. Rodzaj „Wydział" ma tę opcję domyślnie wyłączoną:
  afiliacja powinna wskazywać jednostkę podrzędną (instytut, katedrę,
  klinikę), a nie sam wydział. Opcję można zmienić w adminie, w słowniku
  rodzajów jednostek.
- Uczelnia, która nie używa wydziałów, ale ma strukturę drzewa
  jednostek (jednostka główna z podjednostkami), dostaje w
  wyszukiwarce publikacji nowe pole „Jednostka nadrzędna”. Działa
  jak dawny filtr „Wydział”: obejmuje jednym wpisem całe poddrzewo
  wybranej jednostki-korzenia, zamiast wymagać wskazania każdej
  podjednostki osobno. Pole pojawia się wyłącznie wtedy, gdy taka
  struktura faktycznie istnieje; uczelnie z wydziałami korzystają
  dalej z pola „Wydział”.

  Na stronie jednostki-korzenia (widok w stylu wydziału) przycisk
  „Pokaż wszystkie publikacje” ustala teraz ten filtr poddrzewa,
  zamiast budować długą listę wszystkich jednostek potomnych — także
  w uczelniach bez wydziałów. Jednostki bez podjednostek i jednostki
  położone głębiej w drzewie działają jak dotychczas (jawna lista).


## bpp 202607.1395 (2026-07-05)

### Naprawione

- Ikony Foundation w górnym menu (``top_bar.html``) nie pokazywały się przez
  chwilę jako "kwadraciki z kodem" (tofu) w Firefoksie, zanim font ikonowy się
  doczytał. Font ``foundation-icons.woff`` jest teraz preloadowany w ``<head>``,
  a ``@font-face`` ma wymuszone ``font-display: block`` — zamiast pudełek z kodem
  widać pustkę, a po doczytaniu fontu ikona doskakuje. ([#top-bar-ikony-font-preload](https://github.com/iplweb/bpp/issues/top-bar-ikony-font-preload))
- Deduplikator źródeł: naprawiono kierunek proponowanego przemapowania. Dotąd
  stroną docelową zostawało źródło o większej liczbie publikacji — przez co dla
  pary „źródło ministerialne (z MNiSW ID) + duplikat bez MNiSW ID" deduplikator
  proponował przepięcie źródła ministerialnego na cel bez MNiSW ID, co walidacja
  i tak odrzucała. Teraz źródło z (efektywnym) MNiSW ID jest zawsze celem
  przemapowania, a duplikat bez MNiSW ID stroną przepinaną — niezależnie od
  liczby publikacji. (Istniejące listy wymagają ponownego skanu.)
- Import PBN: anulowanie importu przez przycisk (HTMX) nie kończy się już
  błędem 500 (odwołanie do nieistniejącej trasy w szablonie postępu).
  Dodatkowo zapisy postępu nie nadpisują się nawzajem (zawężone zapisy pola
  ``progress_data`` i odświeżenie przed modyfikacją), a sondaż autoryzacji
  PBN przeniesiono z konstruktora menedżera importu do startu zadania
  (brak ukrytego wywołania API przy samym utworzeniu obiektu).
- Import POLON (multi-hosted): przypięcie importu do uczelni z requestu. Raport "autorzy z dyscyplinami, których nie było w pliku" pokazuje teraz wyłącznie aktualnie zatrudnionych w uczelni importu (wcześniej wyciekał autorów innych uczelni z tej samej bazy). Walidacja pola ZATRUDNIENIE sprawdza nazwę uczelni importu, a nie dowolnej uczelni w systemie; import nie modyfikuje też danych autora zatrudnionego w innej uczelni.
- Import z CrossRef poprawnie dopasowuje teraz źródło (czasopismo) także wtedy,
  gdy w bazie istnieje kilka zdublowanych rekordów o tej samej nazwie — wcześniej
  zdublowane źródło (np. „Zeszyty Naukowe SGSP") zostawało niedopasowane i pole
  źródła pozostawało puste (FD#422).
- Przyspieszono renderowanie stron w panelu administracyjnym. Każda
  lista obiektów wykonywała wcześniej ~300 zbędnych zapytań do bazy o
  szablony (``dbtemplates`` sprawdzał w bazie każdą z ~150 nazw
  szablonów admina, mimo że nie ma tam żadnego z nich), przez co
  strony otwierały się zauważalnie wolno. Po aktualizacji
  ``django-dbtemplates-iplweb`` do wersji ``4.4.0`` i włączeniu opcji
  ``DBTEMPLATES_SKIP_UNKNOWN_NAMES`` te zapytania znikają — strony
  admina renderują się kilkukrotnie szybciej.
- Strona autora w instalacji wielouczelnianej (multi-homed): naprawiono trzy
  powiązane usterki (FD#390).

  - Link „PBN UID" oraz „Naukowiec z POL-on" na stronie autora znów prowadzi
    do właściwego PBN — używa uczelni rozpoznanej z adresu, zamiast gubić link
    przy więcej niż jednej uczelni.
  - Autor będący pracownikiem swojej uczelni nie jest już błędnie pokazywany
    jako „z obcej uczelni", gdy przy okazji figuruje w „obcej jednostce" innej
    uczelni: przy ustalaniu aktualnej jednostki prawdziwa jednostka pracownicza
    ma pierwszeństwo przed jednostką obcą.
  - Edycja autora działa dla uprawnionego personelu każdej uczelni, z którą
    autor był kiedykolwiek związany (obecnie lub historycznie) — koniec z
    błędem „nie znaleziono" dla autora spoza aktualnej uczelni.
- Tytuł publikacji na stronie rekordu nie jest już zniekształcany przez
  metadane dla menedżerów bibliografii (COinS) — numery stron są poprawnie
  osadzane, zamiast wyciekać jako wewnętrzny tekst diagnostyczny (FD#420).
- Wizard zgłaszania publikacji nie crashuje już na kroku opłat w instalacji
  multi-hosted: formularz kosztu publikacji przekazuje teraz uczelnię z requestu
  do walidacji modelu, zamiast zgadywać przez ``Uczelnia.objects.get()``
  (``MultipleObjectsReturned`` przy więcej niż jednej uczelni; Rollbar #400).

### Usprawnienie

- Nazwy poziomów struktury (uczelnia, wydział, jednostka) w menu i na stronach są teraz odmieniane przez przypadki prawdziwym silnikiem odmiany opartym o słownik SGJP (`django-polish-inflection`), zamiast sztywnej tabeli form. Dzięki temu formy są poprawne w każdym przypadku, a zgodność liczebnikowa działa jak należy (np. „2 jednostki" zamiast błędnego „2 jednostek"). Instalacje, które przemianowały te nazwy (np. „wydział" → „dział"), podają teraz w konfiguracji tylko mianownik liczby pojedynczej — pozostałe przypadki i liczbę mnogą wylicza automatycznie silnik. ([#odmiana-instytucji-silnik-sgjp](https://github.com/iplweb/bpp/issues/odmiana-instytucji-silnik-sgjp))
- W instalacji wieloośrodkowej (multi-hosted) w adminach PBN API — „Publikacje
  instytucji", „Publikacje instytucji V2" oraz „Oświadczenia instytucji" —
  dodano filtr po instytucji PBN oraz kolumnę wskazującą instytucję. Filtr
  i kolumna pojawiają się tylko gdy w systemie jest więcej niż jedna uczelnia;
  na zwykłej instalacji jednouczelnianej nic się nie zmienia. ([#pbn-instytucja-admin-filter](https://github.com/iplweb/bpp/issues/pbn-instytucja-admin-filter))
- Uproszczono dziewięć złożonych funkcji oznaczonych dotąd ``# noqa: C901``
  (eksport XLSX możliwości odpinania, analiza duplikatów autorów, scalanie
  danych CrossRef/PBN, porównywanie metryk autorów oraz cztery eksportery
  BibTeX). Powtarzalne łańcuchy ``if``/``elif`` i zduplikowane bloki zastąpiono
  tabelami danych (deskryptory kolumn, reguły scoringu, specyfikacje pól) oraz
  wydzielonymi funkcjami pomocniczymi. Zachowanie jest niezmienione —
  zabezpieczone nowymi testami charakteryzującymi — a kod jest znacznie
  czytelniejszy i łatwiejszy w utrzymaniu. ([#uproszczenie-zlozonosci-c901](https://github.com/iplweb/bpp/issues/uproszczenie-zlozonosci-c901))
- Uproszczono kolejne 22 złożone funkcje oznaczone dotąd ``# noqa: C901``
  (scoring i przemapowywanie podobnych źródeł PBN, scalanie i wyszukiwanie
  duplikatów autorów oraz źródeł, dopasowywanie autorów po stronie PBN, import
  słowników/dyscyplin/czasopism PBN, budowa menu, eksport XLSX raportu slotów,
  parsowanie historii komunikatów PBN, finder plików statycznych, middleware
  blokujące złośliwe żądania, polecenie porównywania szablonów oraz aktualizacja
  liczby cytowań z WoS). Powtarzalne łańcuchy ``if``/``elif`` i zduplikowane
  bloki zastąpiono tabelami danych (reguły scoringu, deskryptory pól, listy
  strategii dopasowania) oraz wydzielonymi funkcjami pomocniczymi; każda funkcja
  ma teraz złożoność cyklomatyczną poniżej 10. Zachowanie jest niezmienione —
  zabezpieczone nowymi testami charakteryzującymi pinującymi bieżące zachowanie
  przed refaktorem — a kod jest znacznie czytelniejszy i łatwiejszy w utrzymaniu. ([#uproszczenie-zlozonosci-c901-tura2](https://github.com/iplweb/bpp/issues/uproszczenie-zlozonosci-c901-tura2))
- Konsolidacja Wydział→Jednostka, Faza A (addytywna): nowy słownik
  `RodzajJednostki` z flagami behawioralnymi, pole `Jednostka.rodzaj` (FK) obok
  dotychczasowego `rodzaj_jednostki`, pola per-węzeł przeniesione z wydziału
  (`zezwalaj_na_ranking_autorow`, `poprzednie_nazwy`, `skrot_nazwy`), kolumna
  `legacy_wydzial_id`, poszerzenie sluga jednostki. Zamknięto wyciek niewidocznych
  jednostek przez API, sitemap i autouzupełnianie (bramka logowania na
  edytorskim endpointcie). Komendy `waliduj_konwersje_wydzialow` (skan przed
  konwersją) oraz `konwertuj_wydzialy_na_jednostki` (idempotentna konwersja
  wydziałów na ukryte węzły drzewa jednostek). Zmiany w pełni addytywne — nic nie
  jest usuwane, `Wydzial` nietknięty. ([#438](https://github.com/iplweb/bpp/issues/438))
- Admin źródeł: nowe kolumny „mniswID" i „Publikacje" (liczba prac,
  sortowalna) oraz filtry „ma mniswID" i „ma publikacje" — ułatwiają
  znalezienie i hurtowe usunięcie źródeł bez publikacji i bez mniswID.
- Autocomplete autorów w panelu admina pokazuje teraz wszystkich autorów,
  zgrupowanych w trzy sekcje (``optgroup``) wyróżniające ich powiązanie
  z aktualnie obsługiwaną uczelnią:

  * „Autorzy z naszej uczelni” — autorzy, których ``aktualna_jednostka``
    należy do uczelni rozwiązanej z bieżącej domeny
    (``Uczelnia.objects.get_for_request``).
  * „Autorzy powiązani historycznie z naszą uczelnią” — autorzy z dowolnym
    wpisem ``Autor_Jednostka`` w naszej uczelni, niezależnie od ``aktualna_jednostka``.
  * „Autorzy zewnętrzni” — pozostali (np. z innych uczelni federacji
    multi-hosted lub bez powiązania z jednostką).

  Wcześniej autocomplete twardo filtrował wyłącznie autorów z aktualną
  jednostką w bieżącej uczelni, co uniemożliwiało wybranie wieloetatowca,
  byłego pracownika ani autora z uczelni partnerskiej.
- Deduplikator źródeł działa znacznie szybciej: indeks GIN trigram na
  nazwie/skrócie źródła + prefiltr operatorem podobieństwa zamiast pełnego
  skanu tabeli na każde skanowane źródło. Na liście duplikatów wyraźnie
  widać, czy źródło ma mniswID (co wskazuje, które źródło zostawić jako główne).
- Deduplikator źródeł: wyszukiwanie duplikatów przeniesione do skanu w tle
  (Celery) z podglądem postępu na żywo (django-liveops), zamiast wolnego
  przeliczania przy każdym otwarciu strony. Po skanie pokazywana jest trwała
  lista wszystkich par duplikatów z akcjami: przemapuj, „to nie duplikat",
  ignoruj, odłóż na później.
- Dodano import punktacji źródeł z pliku eksportu czasopism (XLSX/CSV):
  po wczytaniu pliku system pokazuje podgląd rozbieżności wskaźnika IF i
  kwartyla dla źródeł, a po zatwierdzeniu zapisuje wartości. Przeniesienie na
  prace odbywa się przez moduł rozbieżności punktacji (FD#388).
- Gdy import publikacji (kreator importera oraz prefill z CrossRef w panelu
  administracyjnym) nie może jednoznacznie dopasować źródła, bo w bazie istnieją
  zduplikowane czasopisma o tej samej nazwie i różnych ISSN-ach, formularz odsyła
  teraz do deduplikatora źródeł zamiast po cichu zostawić puste pole (FD#422).
- Import PBN: strony podglądu sesji nie ładują już wszystkich wpisów
  dziennika przy każdym odpytaniu HTMX (co 5 s). Widoki logów są ograniczone
  do 200 najnowszych wpisów, co eliminuje liniowo rosnący koszt zapytań przy
  długich importach. Pełny dziennik pozostaje dostępny do pobrania.
- Masowe kasowanie źródeł bez publikacji: nowa akcja w adminie „Usuń
  zaznaczone źródła BEZ publikacji (wsadowo)" oraz komenda
  ``usun_zrodla_bez_publikacji`` (z opcjami ``--bez-mnisw`` i ``--dry-run``).
  Rozwiązuje błąd „TooManyFieldsSent" przy próbie skasowania dziesiątek tysięcy
  źródeł naraz — akcja działa z „zaznacz wszystkie pasujące", a komenda omija
  limit pól formularza w ogóle. Źródła z publikacjami nigdy nie są kasowane.
  Akcja admina kasuje w paczkach po 5000 (każda commituje się osobno), więc
  ewentualny timeout requestu na dużym zbiorze nie cofa całego postępu —
  ponowne uruchomienie akcji dokańcza resztę.
- Przemapowanie źródeł: źródło ministerialne (z MNiSW ID) można teraz
  przemapować/zdeduplikować na inne źródło o TYM SAMYM MNiSW ID — czyli
  zdeduplikować dwa rekordy tego samego czasopisma ministerialnego (wcześniej
  było to całkowicie zablokowane). Przenoszenie publikacji do czasopisma o
  innym MNiSW ID pozostaje zablokowane. Wysyłkę do PBN można pominąć
  (odznaczając checkbox), bo dane w PBN się nie zmieniają.
- Przemapowanie źródła: strona pokazuje teraz dwa symetryczne panele — „Źródło
  źródłowe" i „Źródło docelowe" — z tym samym kompletem parametrów (skrót, ISSN,
  e-ISSN, PBN UID, MNiSW ID, BPP ID, liczba publikacji). Panel docelowy doczytuje
  się na żywo po wyborze źródła w liście, podświetla zgodny ISSN i ostrzega, gdy
  przemapowanie źródła ministerialnego trafiłoby na czasopismo o innym (lub
  brakującym) MNiSW ID — zanim jeszcze klikniesz „Przemapuj". Każdy panel ma też
  link „Otwórz w panelu administracyjnym", datę ostatniej modyfikacji oraz badge
  wieku („utworzone wcześniej/później" — po niższym BPP ID, bo Zrodlo nie
  przechowuje daty utworzenia), co ułatwia ocenę, który rekord jest starszy.
- SEO: metadane cytowań (Google Scholar, Dublin Core, PRISM, JSON-LD) na
  stronie opisu publikacji przeniesione do sekcji `<head>` (wcześniej trafiały
  do `<body>`, gdzie parsery Google Scholar je ignorowały). Dodano link
  kanoniczny, opis (`meta description`) i tagi Open Graph dla strony publikacji
  oraz domyślne dla całego serwisu, a `robots.txt` ogłasza teraz host-zależny
  adres sitemapy.
- Widget osadzania publikacji autora i jednostki na zewnętrznych stronach WWW: jednolinijkowy loader `<script src=".../static/embed/bpp-publikacje.js">` parametryzowany przez `data-*` (slug/ID, limit, zakres lat, styl lista/tabela, własne style), z dokumentacją zawierającą interaktywny generator kodu i podgląd na żywo. Endpoint API jednostki zwraca dorobek wraz z pod-jednostkami; oba endpointy embedu filtrują rekordy zgodnie z publiczną widocznością.

### Usunięto

- Import PBN: usunięto martwą warstwę WebSocket/Channels (konsumenci,
  routing, helpery powiadomień). Niezgodność koperty komunikatów sprawiała,
  że żadna wiadomość WS nie docierała do przeglądarki — cały podgląd
  postępu na żywo i tak realizuje odpytywanie HTMX, które pozostaje bez
  zmian. Mniej kodu i jedna zależność ASGI mniej, bez zmiany zachowania.


## bpp 202606.1394 (2026-06-29)

### Naprawione

- Dodawanie publikacji po DOI z CrossRef nie kończy się już błędem serwera
  (HTTP 500) dla rekordów z nietypowymi danymi licencji lub brakującym
  tytułem kontenera (FD#323).
- Import z CrossRef poprawnie dopasowuje czasopismo, którego tytuł zawiera znak „&" lub inne encje HTML (np. „Leukemia & Lymphoma") — pole źródła nie zostaje już puste (FD#321).
- Kopiowanie rekordu przyciskiem „toż" nie kończy się już błędem serwera dla rekordów powiązanych z PBN — kopia powstaje bez przeniesienia unikalnego identyfikatora PBN (FD#328).
- Panel administracyjny nie pobiera już fontów z ``fonts.googleapis.com``
  przy każdym wyświetleniu strony. Rodziny używane przez przełącznik
  motywów (Inter, Open Sans, Roboto, Lato, Source Sans Pro) są teraz
  hostowane lokalnie jako pliki ``.woff2`` w ``static/bpp/fonts/``
  (podzbiory ``latin`` i ``latin-ext``, z polskimi znakami diakrytycznymi).

  Usuwa to zewnętrzną zależność sieciową: przeglądarka nie łączy się już z
  serwerami Google, a awaria DNS nie blokuje ładowania panelu (wcześniej
  ``@import`` z Google potrafił wieszać renderowanie i powodować timeouty
  testów przeglądarkowych). Ładowanie admina jest też szybsze i nie
  wycieka informacji o korzystaniu z systemu do podmiotów trzecich.
- Redakcja monografii na poziomie 1 wydawcy dla autorów z dyscyplin HST (w rekordach mieszanych HST/nie-HST) jest punktowana poprawnie — z mnożnikiem ×2 (40 pkt zamiast 20) (FD#230).

### Usprawnienie

- Funkcje „rozbieżności punktacji IF" i „rozbieżności punktacji MNiSW" zostały
  połączone w jedną opcję „rozbieżności punktacji/kwartyli", rozszerzoną o
  kwartyle Scopus i WoS. Domyślnie pomijane są rekordy, w których źródło ma
  wartość 0 lub brak — można je odsłonić przełącznikiem. Poprawiono też
  wykrywanie rozbieżności: poprzednio mogło pomijać prace, gdy punktacja źródła
  z innego roku przypadkiem zgadzała się z wartością pracy.
- Importer publikacji: autodetekcja języka pracy przypisuje teraz język także
  dla pozycji w językach spoza pary polski/angielski (np. niemiecki, francuski,
  rosyjski, ukraiński) — o ile w Danych systemowych istnieje odpowiedni język z
  ustawionym skrótem CrossRef. Wcześniej taki rekord bywał wykrywany, ale język
  pozostawał pusty (FD#389).
- Rozbudowano listę rozbieżności punktacji. Zmieniono kolejność kolumn (tytuł,
  rok, wartość z pracy, źródło, wartość ze źródła) i usunięto kolumnę „ostatnio
  zmieniony". Filtr stanu źródła ma teraz trzy tryby: „standardowy", „pokazuj
  również zerowe rekordy" oraz „pokazuj wyłącznie zerowe rekordy", gdzie „zerowe"
  oznacza źródło z wartością 0 / pustym kwartylem albo bez wpisu punktacji za rok
  pracy. Wykrywane są też prace, których źródło nie ma w ogóle wpisu za dany rok,
  a praca ma niezerową wartość — dotyczy to wszystkich metryk (Impact Factor,
  MNiSW, kwartyle Scopus i WoS); takie rekordy są wyraźnie oznaczane.

  Dodano filtr po charakterze formalnym (lista z polami wyboru, domyślnie
  wszystkie zaznaczone). Domyślnie operacja „ustaw wg źródła" / „ustaw wszystkie
  wg źródła" NIE kasuje wartości w pracy, gdy źródło jest puste — takie rekordy są
  pomijane, a komunikat podaje, ile pominięto. Nowy przełącznik „W przypadku braku
  kwartyla/punktacji w źródle, kasuj kwartyl/punktację w pracy" (domyślnie
  wyłączony) pozwala świadomie wyczyścić wartość w pracy. Te same zmiany objęły
  eksport XLSX.


## bpp 202606.1393 (2026-06-24)

### Naprawione

- Wydruk PDF raportu slotów - autor zawiera teraz wszystkie rekordy autora, a
  nie tylko pierwszą stronę (wcześniej, przy więcej niż 25 pracach, PDF urywał
  się na pierwszej stronie i zostawała namiastka pagera). Dodatkowo każda tabela
  (osobna dla każdej dyscypliny autora) ma nagłówek z nazwą dyscypliny, dzięki
  czemu przy autorze z kilkoma dyscyplinami wiadomo, której tabela dotyczy, a
  stopka tabeli z sumą punktów i slotów pokazuje się tylko raz, na końcu tabeli,
  zamiast powtarzać się na każdej podstronie wielostronicowego wydruku (FD#405).


## bpp 202606.1392 (2026-06-24)

### Naprawione

- Eksport raportu slotów - autor do PDF zawiera teraz wyłącznie sam raport.
  Wcześniej do pliku PDF potrafiło wyciec menu serwisu, surowy szablon
  powiadomień (`{{#clickURL}}`) i stopka strony — działo się tak, gdy serwer
  nie zdążył dociągnąć stylów do wydruku. PDF jest teraz generowany z
  dedykowanego, samowystarczalnego szablonu, więc wygląda poprawnie niezależnie
  od stanu plików statycznych (FD#405).

### Usprawnienie

- Zgłoszenia błędów w Rollbarze zawierają teraz w polu ``custom`` login
  zalogowanego użytkownika (a dla ruchu niezalogowanego — wyraźne oznaczenie
  użytkownika anonimowego), co ułatwia powiązanie błędu z konkretną osobą.


## bpp 202606.1391 (2026-06-20)

No significant changes.


## bpp 202606.1390 (2026-06-17)

### Naprawione

- Zaktualizowano trzy zależności tranzytywne do wersji łatających
  podatności zgłoszone w audycie ``pip-audit``: ``bleach`` do 6.4.0
  (GHSA-8rfp-98v4-mmr6, GHSA-gj48-438w-jh9v), ``daphne`` do 4.2.2
  (PYSEC-2026-213, PYSEC-2026-214) oraz ``pypdf`` do 6.13.2
  (CVE-2026-48735, CVE-2026-49460, CVE-2026-49461, CVE-2026-54530,
  CVE-2026-54531). Minimalne wersje są od teraz egzekwowane przez
  ``constraint-dependencies`` w ``pyproject.toml``, dzięki czemu
  przyszłe przeliczenie ``uv.lock`` nie cofnie się poniżej
  załatanego wydania.


## bpp 202606.1389 (2026-06-17)

No significant changes.


## bpp 202606.1388 (2026-06-13)

No significant changes.


## bpp 202606.1387 (2026-06-13)

### Naprawione

- Triggery denormalizacji (``django-denorm-iplweb``, bump do ``1.12.1``)
  rozwiązują teraz identyfikator typu treści (``content_type_id``)
  dynamicznie w momencie zadziałania triggera, zamiast mieć go zaszytego
  na stałe w treści triggera. Dzięki temu znikają błędy
  ``ForeignKeyViolation`` na tabeli ``denorm_dirtyinstance``, gdy
  identyfikatory w ``django_content_type`` zmienią numerację po stronie
  triggerów — np. po odtworzeniu bazy z innego zrzutu albo po przebudowie
  typów treści. ``drop_triggers`` poprawnie usuwa też osierocone triggery
  po wcześniejszych wersjach biblioteki (pełny ``drop`` + ``install``).

### Usprawnienie

- Arkusze CSS motywów są mniejsze (−5%, ok. 16 KB na motyw) po
  usunięciu dziewięciu nieużywanych komponentów Foundation (m.in.
  karuzela orbit, suwak slider, przełącznik switch, menu off-canvas).
  Lista komponentów jest teraz wspólna dla wszystkich sześciu motywów
  (jeden plik zamiast sześciu kopii), z udokumentowanym audytem użycia.
- Mniej zbędnych zapytań SQL na często odwiedzanych stronach: wyniki
  multiwyszukiwarki dla raportów tabelarycznych liczą rekordy i sumy
  punktacji jednym skanem zamiast dwóch; przeglądanie lat nie wykonuje
  ponownie tych samych COUNT-ów; eksport multiseek nie odpytuje bazy
  o typ rekordu dla każdego wiersza z osobna (procesowy cache
  ``ContentType``); API ostatnich publikacji autora nie pobiera ~40
  zbędnych kolumn i nie duplikuje publikacji, gdy autor występuje na
  rekordzie wielokrotnie.
- Przeglądanie autorów działa szybciej i poprawniej ukrywa autorów
  obcych: lista nie buduje już GROUP BY po wszystkich przypisaniach
  autorów, filtr „autorzy bez prac" korzysta ze zmaterializowanej tabeli
  cache zamiast skanować pięć tabel źródłowych, a autor przypisany
  wyłącznie do jednostki sztucznej (Obca / „Błędna") jest teraz ukrywany
  także wtedy, gdy figuruje tylko w jednej z nich.
- Przeglądanie kolejnych stron wyników multiwyszukiwarki jest szybsze:
  liczba rekordów i sumy punktacji są liczone raz na zapytanie
  (cache 30 min), a nie od nowa przy każdej stronie. Zmiana formularza,
  wyrzucenie rekordu z wyników lub zalogowanie przelicza od razu.
- Strona pojedynczego rekordu (adres ze slugiem) ładuje się szybciej:
  kolumna ``slug`` w tabeli cache ``bpp_rekord_mat`` dostała indeks —
  wcześniej każde wejście na stronę rekordu skanowało całą tabelę.
  Dodatkowo sprawdzenie „czy rekord ma punktację/sloty" na stronie
  szczegółów kosztuje jedno zapytanie zamiast dwóch.
- Strony ładują się szybciej: główny pakiet JavaScript (``bundle.js``)
  schudł o ~600 KB (−39%) po usunięciu nieużywanej biblioteki Tone.js
  (dźwięki powiadomień nigdy nie były włączone), a start kontenera nie
  traci już czasu na ponowną minifikację zminifikowanego wcześniej
  JavaScriptu (``COMPRESS_JS_FILTERS``).
- Trigger odświeżający tabele cache (``bpp_rekord_mat`` /
  ``bpp_autorzy_mat``) działa wydajniej i poprawniej: edycja publikacji
  nie kasuje już i nie wstawia od nowa wszystkich wierszy autorów
  (czysty upsert zamiast DELETE z kaskadą FK), masowe operacje nie
  zużywają subtransakcji per wiersz, zmiana autora wpisu „in-place"
  poprawnie aktualizuje cache, a usunięcie jednej z dwóch ról tego
  samego autora (np. autor + redaktor) nie usuwa już obu wierszy
  z cache autorów.
- Wyszukiwanie pełnotekstowe działa szybciej: indeks pełnotekstowy
  tabeli cache rekordów zmienił typ z GiST na GIN. Na danych
  produkcyjnych typowe kształty zapytań przyspieszają od 1,7× do
  prawie 20× (zapytania z dwoma słowami), bez zauważalnego kosztu
  przy zapisie.


## bpp 202606.1386 (2026-06-12)

### Naprawione

- Wydruki (m.in. raporty z multiseek) nie zajmują już niepotrzebnie
  dodatkowej, prawie pustej strony. Stopka „Dokument wygenerowano przy
  pomocy systemu…” była spychana na kolejną stronę, ponieważ kontenery
  treści miały na ekranie ustawione ``min-height: 100vh`` (przyklejenie
  stopki do dołu okna). W druku ``100vh`` oznacza całą wysokość kartki,
  więc treść była rozciągana na pełną stronę. Reguły te są teraz
  neutralizowane w ``@media print``.


## bpp 202606.1385 (2026-06-10)

### Naprawione

- Naprawiono błąd serwera (HTTP 500) przy zgłaszaniu publikacji z
  załącznikiem PDF większym niż 2,5 MB. W kreatorze „Zgłoś publikację"
  dodanie takiego pliku w kroku z danymi przerywało wysyłkę z błędem —
  plik tymczasowy był zapisywany dwukrotnie, a drugi zapis trafiał na
  już przeniesiony plik. Pliki dowolnej wielkości są teraz przyjmowane
  poprawnie.


## bpp 202606.1384 (2026-06-09)

No significant changes.


## bpp 202606.1383 (2026-06-09)

No significant changes.


## bpp 202606.1382 (2026-06-09)

### Naprawione

- Deduplikator autorów uruchamia skanowanie mimo nieaktualnych danych PBN,
  pokazując ostrzeżenie, oraz normalizuje Unicode'owe myślniki w nazwiskach
  przed bucketowaniem kandydatów.
- Dodano brakujące polskie tłumaczenia komunikatów ``django-mptt`` używanych w
  drzewiastym panelu administracyjnym.
- Poprawiono kolejność i blokadę kolumn w eksporcie tabeli Jednostka z modułu redagowania.

### Usprawnienie

- Dodano eksport tabel Jednostka i Wydział z modułu redagowania w Django adminie.
- Dodano eksport wyników Multiseek do CSV i XLSX z limitem 5000 rekordów,
  linkami BPP/PBN, nazwami plików i arkuszy opartymi o tytuł raportu oraz
  ochroną komórek arkusza przed interpretacją jako formuły.
- Ulepszono pełnotekstowe wyszukiwanie publikacji przez ważenie tytułów,
  autorów, DOI, roku oraz opisu bibliograficznego w cache'owanym indeksie.


## bpp 202606.1381 (2026-06-08)

No significant changes.


## bpp 202606.1380 (2026-06-05)

### Naprawione

- Lista (changelist) w panelu administracyjnym dla modeli z eksportem
  XLSX (m.in. wydawnictwa, autorzy, dyscypliny autorów) wykonywała
  zapytanie filtrujące i wyszukujące **dwukrotnie** przy każdym
  wyświetleniu — raz przy sprawdzaniu uprawnień do eksportu
  (``has_export_permission`` budowało własny ``ChangeList`` tylko po to,
  by policzyć rekordy), a drugi raz przy renderowaniu listy. Teraz
  ``ChangeList`` jest budowany raz na żądanie, więc kosztowne zapytanie
  nie powtarza się. Przy okazji znika zdublowany komunikat o błędzie
  składni w wyszukiwarce DjangoQL.

### Usprawnienie

- Widok „Szukaj zapytaniem" oraz wyszukiwarki DjangoQL w panelu
  administracyjnym zyskują wygodniejszy edytor zapytań (dzięki
  nowej wersji ``djangoql-iplweb``):

  * **Podświetlanie składni** w polu zapytania, a w razie błędu —
    czerwona falka pod miejscem, które trzeba poprawić (nieznane
    pole albo błąd składni).
  * **Zapytania wieloliniowe** — ``Shift+Enter`` wstawia nową linię,
    zwykły ``Enter`` nadal wykonuje wyszukiwanie.
  * **Przycisk „Sformatuj"** — czytelnie wcina i łamie długie
    zapytanie na wiele linii.
  * **Panel „Wyjaśnij liczby"** — na żądanie pokazuje, ile rekordów
    pasuje do każdej gałęzi zapytania (czerwone = tu wynik schodzi do
    zera, bursztynowe = martwa gałąź ``or``). Uzupełnia dotychczasowe
    rozbicie „dlaczego 0 wyników".
  * **Podpowiedzi wartości w listach** ``pole in ( … )`` — autocomplete
    działa też wewnątrz nawiasów listy, nie tylko po operatorze.

  W panelu administracyjnym podświetlanie składni jest włączone dla
  wszystkich wyszukiwarek DjangoQL.


## bpp 202606.1379 (2026-06-05)

No significant changes.


## bpp 202606.1378 (2026-06-04)

### Naprawione

- Wyszukiwarka zapytań DjangoQL (``/bpp/zapytanie/``) nie zwraca już
  zduplikowanych wyników. Filtrowanie po relacji „do wielu" (np.
  ``autorzy.autor.nazwisko ~ "Kowalski"``) tworzyło złączenie, które
  powielało ten sam rekord raz na każdy pasujący wiersz powiązany —
  przez co lista i licznik wyników były zawyżone. Wyniki są teraz
  zwracane jako lista unikalnych obiektów.

### Usprawnienie

- Na stronie rekordu prace z bardzo długą listą autorów (powyżej 25)
  domyślnie pokazują widok skrócony: pierwszych pięciu autorów, a po
  wielokropku autorów z jednostek uczelni (z numerem ich pozycji na
  liście, np. ``(264.)``). Przycisk „Pokaż wszystkich (N)" rozwija pełną
  listę, a „Zwiń listę autorów" wraca do skróconej. Autorzy z naszej
  uczelni są wyróżnieni także na pełnej liście. Pełna lista pozostaje w
  treści strony, więc kopiowanie, wydruk i indeksowanie obejmują
  wszystkich autorów.

  Długi opis bibliograficzny jest dodatkowo zwijany do kilku linii z
  przyciskiem „rozwiń" (pojawia się tylko gdy opis faktycznie się nie
  mieści).
- Usprawnienia integracji z DSpace w panelu redagowania:

  - W mapowaniach DSpace pole „Uczelnia" jest teraz podstawiane domyślnie
    (jedyna uczelnia w systemie, a przy wielu — uczelnia bieżącego
    serwisu).
  - Pole „UUID kolekcji DSpace" zamienia się w listę kolekcji pobieraną na
    żywo z DSpace wybranej uczelni — nie trzeba już przepisywać UUID
    ręcznie. Gdy DSpace jest nieosiągalny, pole wraca do ręcznego
    wpisania identyfikatora.
  - Dla rekordów wysłanych do repozytorium pojawia się link „zobacz
    w repozytorium" — na stronie edycji rekordu, w dzienniku wysyłek oraz
    na publicznej stronie szczegółów rekordu (karta „Linki zewnętrzne").
- Widok „Szukaj zapytaniem": pola ``<fk>__rel`` z autocomplete (wybór autora,
  jednostki, tytułu naukowego z podpowiedzi i filtrowanie po wybranym obiekcie),
  obok dotychczasowej składni z kropką. Gdy zapytanie zwróci 0 rekordów, widok
  pokazuje teraz rozbicie wyjaśniające, który warunek wyzerował wynik.
- Wyszukiwarka DjangoQL w adminie (Źródło, Autor, Wydawca, Jednostka,
  Autor-Dyscyplina, Wydawnictwo ciągłe/zwarte oraz nowo włączone Patent, Praca
  doktorska i habilitacyjna) używa teraz wspólnego schematu ``BppQLSchema``:
  pickery ``<fk>__rel`` z autocomplete wyboru obiektu (po widocznych pozycjach),
  agregaty relacji, części dat oraz rozbicie „dlaczego 0 wyników". Publikacje są
  opisywane/szukane przez opis bibliograficzny.
- Wyszukiwarka zapytań DjangoQL (``/bpp/zapytanie/``) obsługuje teraz
  agregaty relacji oraz części dat. W zapytaniu można odwołać się do
  liczby powiązanych obiektów przez ``<relacja>__count`` (np.
  ``autorzy__count > 5`` zwraca rekordy z więcej niż pięcioma autorami)
  oraz do sum, średnich, minimów i maksimów pól liczbowych powiązanych
  modeli przez ``<relacja>__<pole>__sum`` / ``__avg`` / ``__min`` /
  ``__max``.

  Pola dat i czasu można porównywać po wyodrębnionych częściach —
  ``<pole>__year``, ``__month``, ``__day``, ``__quarter`` itd., a dla
  pól ze znacznikiem czasu dodatkowo ``__hour``, ``__minute``,
  ``__second``.

  Nowe pola pojawiają się również w podpowiedziach (autouzupełnianiu)
  edytora zapytań.


## bpp 202606.1377 (2026-06-02)

### Naprawione

- Dodano exponential backoff (5 prób, max ~30 sekund) przy pobieraniu
  ``PublikacjaInstytucji_V2`` (UUID publikacji z PBN API v2). Poprzednio
  jedna próba kończyła się warningiem "nie jest błędem", co myliło użytkowników
  — brak V2 oznacza brak możliwości generowania linków do PBN Interfejs
  i wysyłki oświadczeń (wymagany UUID). Teraz system automatycznie ponawia
  z rosnącym czasem oczekiwania (2s, 4s, 8s, 16s, 32s).

  Jeśli po wszystkich próbach nadal nie ma V2 — wyświetlany jest BŁĄD (czerwony)
  z sugestią użycia wysyłki w tle (PBN Export Queue) zamiast interaktywnej.

  **Ważne dla deploymentu**: przy interaktywnej wysyłce z admina może być potrzebne
  zwiększenie timeoutu nginx/gunicorn dla ścieżek ``/admin/`` do minimum 90-120 sekund
  (domyślne 30-60s może być za mało przy 5 próbach z opóźnieniami).
- Poprawka w ``sync_publication``: POST oświadczeń publikacji w trybie
  selektywnym (``Uczelnia.pbn_kasuj_dyscypliny_selektywnie=True``, default)
  wysyła teraz TYLKO oświadczenia brakujące w PBN (``only_in_intended``),
  nie pełen zestaw lokalnych. Wcześniej kod wywoływał
  ``WydawnictwoPBNAdapter.pbn_get_api_statements()`` zwracające wszystkie
  lokalne statements i POST-ował kompletny zestaw — także te oświadczenia,
  które już były w PBN. Przy założeniu że API PBN może nie być
  idempotentne (odrzucić duplikaty, utworzyć zduplikowane rekordy albo
  zachowywać się nieprzewidywalnie), wysyłanie tylko brakujących jest
  bezpieczniejsze — nie dublujemy żądań dla już istniejących oświadczeń,
  co zachowuje ich metadata w PBN (``addedTimestamp`` itp.).

  Krok 3 algorytmu (PBN puste + BPP ma) nadal wysyła wszystkie oświadczenia
  publikacji, bo w tym scenariuszu ``only_in_intended`` = wszystkie klucze
  lokalne. Krok 5 (tryb batch, ``pbn_kasuj_dyscypliny_selektywnie=False``)
  pozostaje bez zmian — po ``delete_all`` PBN jest puste, więc POST wysyła
  pełen zestaw BPP (wipe+rewrite).
- Poprawka w narzędziu CLI ``pbn_test_wysylka_interaktywna``:

  - krok porównania oświadczeń (KROK 6/8) używał lokalnego cache'a
    ``OswiadczenieInstytucji`` (snapshot z poprzedniej synchronizacji
    PBN) jako reprezentanta „stanu BPP", co powodowało fałszywą
    identyczność po zmianach w rekordzie — skasowaniu autora,
    zmianie/wypięciu dyscypliny lub innej edycji ``Wydawnictwo_*_Autor``
    (cache nie był re-synchronizowany, pokazywał stare 3 oświadczenia
    nawet po faktycznym zmniejszeniu intencji BPP do 2). Narzędzie
    teraz porównuje **intencję BPP na żywo** — to co by wygenerował
    ``WydawnictwoPBNAdapter.pbn_get_api_statements()`` gdyby wysyłać
    teraz — z aktualnym stanem PBN. Dodatkowo KROK 1/8 pokazuje zarówno
    cache jak i intencję żywą, żeby od razu widać było rozjazd.
  - narzędzie zawsze pyta osobno o DELETE oświadczeń i osobno o POST
    oświadczeń, także gdy porównanie zwróciło identyczność —
    użytkownik może wymusić operację np. dla empirycznego sprawdzenia
    reakcji PBN (wcześniej flow kończył się wczesnym ``return`` po
    identyczności bez opcji kontynuacji). Domyślna wartość pytania
    zależy od wyniku porównania: „identyczne" → default ``n``,
    „różnice" → default ``t``.
- Refaktoryzacja wysyłki publikacji do PBN (``sync_publication``): publikacja
  jest zawsze wysyłana przez endpoint repozytoryjny
  ``POST /api/v1/repositorium/publications`` (bez oświadczeń w body), a
  dyscypliny/oświadczenia synchronizowane są w osobnym kroku przez
  ``/api/v2/institution-profile/statements`` dopiero po potwierdzeniu
  wysyłki publikacji. Dzięki temu nieudana wysyłka publikacji (np. HTTP
  423 Locked albo inna przejściowa awaria PBN) nie kasuje już istniejących
  oświadczeń w profilu instytucji — wcześniej kasowanie działo się przed
  POST i tracono dane przy każdym niepowodzeniu.

  Algorytm synchronizacji oświadczeń: GET aktualnego stanu PBN, porównanie
  z intencją BPP (``WydawnictwoPBNAdapter.pbn_get_json_statements()``)
  przez klucz ``(personId, disciplineId)``, selektywne DELETE (per-osoba
  przez ``delete_publication_statement(personId, role)``) brakujących w
  BPP + POST dodatkowych. Tryb kasowania sterowany nową flagą
  ``Uczelnia.pbn_kasuj_dyscypliny_selektywnie`` (domyślnie ``True``;
  ``False`` używa ``delete_all`` + POST batch).

  Nowy wyjątek ``StatementsResendFailedException`` (w
  ``pbn_api.exceptions``) jest podnoszony gdy retry x3 z exponential
  backoff (2s/4s/8s) na GET/DELETE/POST /v2/statements się wyczerpie.
  Klasyfikowany w ``pbn_export_queue`` jako ``RETRY_LATER`` — kolejka
  ponowi wysyłkę za kilka minut.

  Usunięto pole ``Uczelnia.pbn_api_kasuj_przed_wysylka`` (obsolete —
  stary pre-upload DELETE zastąpiony nowym algorytmem diff po wysyłce).
  Flaga ``Uczelnia.pbn_wysylaj_bez_oswiadczen`` pozostaje z dotychczasową
  semantyką (odmawia wysyłki publikacji bez oświadczeń).

### Usprawnienie

- Dodano interaktywne narzędzie CLI
  ``pbn_test_wysylka_interaktywna`` (Django management command) do
  eksperymentalnego testowania flow wysyłki publikacji i oświadczeń do PBN
  krok po kroku. Narzędzie prowadzi użytkownika przez kolejne fazy —
  generowanie JSON publikacji, wybór endpointa (``/api/v1/publications``
  all-in-one albo ``/api/v1/repositorium/publications`` bez oświadczeń),
  POST publikacji, GET i porównanie oświadczeń lokalnych z tym co jest w
  PBN, DELETE oświadczeń i POST przez ``/api/v2/institution-profile/statements``
  — pokazując dla każdego kroku metodę HTTP, URL, body i odpowiedź
  serwera. Narzędzie nie modyfikuje lokalnej bazy BPP i posiada tryb
  ``--dry-run``. Służy jako baza do audytu zachowania PBN API i
  projektowania bezpieczniejszej kolejności operacji wysyłki (scenariusz:
  nieudana wysyłka publikacji kasowała wcześniej istniejące oświadczenia).


## bpp 202606.1376 (2026-06-01)

### Naprawione

- Na formularzach nowych raportów (np. „Raport autorów”) sekcja
  „Opcje zaawansowane” jest teraz rozwijanym akordeonem (z markerem
  ``+``/``−``) umieszczonym wewnątrz ramki „Wybierz parametry”, spójnym
  wizualnie z filtrami na stronie „Ranking autorów”.

  Pola zakresów od/do (Punkty MNiSW, Impact Factor, Punktacja
  wewnętrzna) wyświetlają się obok siebie — analogicznie do pól
  „Od roku”/„Do roku” — zamiast jedno pod drugim.
- Spolszczono okno ostrzeżenia o wygasającej sesji
  (``django-session-security``) — wcześniej wyświetlało się po angielsku
  zarówno na stronie publicznej, jak i w panelu administracyjnym.
  Pakiet nie dostarcza skompilowanych tłumaczeń dla języka polskiego,
  więc komunikaty („Your session is about to expire”, „seconds”,
  „Click or type to extend your session.”) zostały przetłumaczone
  w katalogu tłumaczeń projektu.


## bpp 202606.1375 (2026-06-01)

### Naprawione

- Naprawiono rozbijanie dwukolumnowego układu strony rekordu przez
  treść streszczenia. Streszczenia importowane z zewnętrznych źródeł
  zawierają operatory porównania wpisane wprost w tekst (np.
  ``<30 IU/dL``, ``ct<or ≥15K``, ``>= 1%``). Pojedynczy znak ``<`` bez
  zamykającego ``>`` był traktowany przez minifikator HTML jak otwarcie
  znacznika, który połykał dalszy markup (w tym zamykające znaczniki
  prawej kolumny) — cała strona zlewała się do jednej kolumny, a tekst
  streszczenia wyświetlał się jako posortowana sieczka słów.

  Streszczenia są teraz renderowane przez filtr ``|safe_streszczenie``,
  który escape'uje gołe operatory ``<``/``>`` i sanityzuje pozostały
  markup (usuwa m.in. znaczniki JATS z importu Crossref oraz ewentualny
  kod XSS), oddając poprawny, zbalansowany HTML. Dotyczy to widoku
  rekordu oraz listy najnowszych streszczeń na stronie uczelni.


## bpp 202606.1374 (2026-06-01)

No significant changes.


## bpp 202606.1373 (2026-06-01)

### Naprawione

- Cztery widoki wykonujące mutacje danych zostały przerobione z metody
  HTTP ``GET`` na ``POST`` z ekranem potwierdzenia. Wcześniej kliknięcie
  zwykłego linku (lub np. prefetch w przeglądarce) mogło wykonać ciężką
  operację bez świadomej akcji użytkownika i bez ochrony CSRF. Teraz
  ``GET`` wyświetla ekran potwierdzenia z formularzem ``POST``,
  zabezpieczonym tokenem CSRF, a sama mutacja wykonywana jest dopiero
  po akceptacji.

  Dotyczy widoków:

  - ``komparator_pbn_udzialy:rebuild`` — przebudowa rozbieżności PBN
    (uruchamia zadanie Celery z ``clear_existing=True``).
  - ``rozbieznosci_if:ustaw_wszystkie`` — masowe ustawienie IF
    z punktacji źródła dla przefiltrowanych rekordów.
  - ``rozbieznosci_pk:ustaw_wszystkie`` — masowe ustawienie punktów
    MNiSW z punktacji źródła dla przefiltrowanych rekordów.
  - ``snapshot_odpiec:nowy`` — utworzenie nowego snapshotu odpięć.
  - ``snapshot_odpiec:aplikuj`` — zaaplikowanie snapshotu na bazę.
- Eksporty XLSX (porównanie publikacji BPP–PBN, lista publikacji
  do wysyłki oświadczeń) sanityzują teraz wartości komórek przed
  zapisem. Wartości tekstowe zaczynające się od ``=``, ``+``, ``-``,
  ``@`` lub białego separatora są poprzedzane apostrofem,
  co powstrzymuje Excela / LibreOffice'a przed interpretacją ich
  jako formuł (CSV/Formula Injection wg OWASP). Pomocnicza funkcja
  ``bpp.util.sanitize_xlsx_cell`` / ``sanitize_xlsx_row`` jest
  dostępna do wykorzystania w kolejnych eksportach.
- Klient PBN-API wykonuje teraz wszystkie zapytania HTTP (``GET``,
  ``POST``, ``DELETE``, autoryzacja OAuth) z jawnymi limitami czasu
  łączenia i odpowiedzi. Wcześniej brak ``timeout`` powodował, że
  zawieszony serwer PBN mógł zablokować w nieskończoność proces web
  albo workera Celery. Wartość można nadpisać przez ``settings``
  lub zmienną środowiskową ``PBN_CLIENT_HTTP_TIMEOUT`` (sekundy
  jako liczba albo ``connect,read``); domyślnie 30 s connect / 120 s
  read.
- Naprawiono błąd w ``docker/appserver/entrypoint-appserver.sh`` powodujący
  że nowsze pliki staticów (np. CSS po dodaniu nowego SCSS-a) nie trafiały
  na produkcję mimo zredeployowania nowego obrazu.

  Poprzednio entrypoint kopiował ``cp -ru /app/staticroot.baked/. "$STATIC_ROOT/"``
  — flaga ``-u`` (update only if newer) porównywała mtime źródła z mtime
  docelowym. mtime w ``.baked`` pochodzi z czasu ``grunt build`` w trakcie
  buildu obrazu, podczas gdy mtime na named volume z czasu ``cp`` przy
  poprzednim restarcie kontenera. Jeśli poprzedni restart nastąpił później
  niż grunt build w nowym obrazie (typowy scenariusz przy deployach jeden
  po drugim), ``cp -u`` cicho skipował kopiowanie i volume utrzymywał stare
  pliki — a ``django-compressor`` produkował bundle z tych przestarzałych
  źródeł.

  Teraz używamy ``cp -rf`` — zawsze nadpisuje pliki istniejące w ``.baked``,
  bez sprawdzania mtime. Ochrona tenant-specific zmian (custom branding
  wgrany post-deploy do podkatalogów spoza ``.baked``) jest zachowana,
  ponieważ ``cp`` i tak nie kasuje plików spoza źródła.

  **Symptom dla użytkowników poprzedniego zachowania**: po dodaniu nowych
  reguł CSS (np. nowych klas SCSS) i zredeployowaniu obrazu, na produkcji
  nadal widoczny jest stary styl. Workaround manualny:
  ``docker compose exec appserver cp -rf /app/staticroot.baked/. "$STATIC_ROOT/" && docker compose exec appserver python src/manage.py compress -v0 --force``.
  Po tym fixie nie jest już potrzebny.
- Publiczny autocomplete w ``zglos_publikacje`` (wybór wydawcy
  i wydawnictwa nadrzędnego) escape'uje teraz nazwy z bazy BPP
  oraz dane pobrane z PBN przy budowie etykiet w wynikach. Wcześniej
  ``mark_safe(f"...")`` interpolował wartości bez sanityzacji,
  przez co tytuł lub nazwa wydawcy zawierające znaczniki HTML
  mogły wstrzyknąć skrypt na publicznej stronie zgłoszenia.
- Tworzenie zadań w tle dla pobrań z PBN
  (``pbn_downloader_app.tasks.create_task_with_lock``) oraz wysyłki
  oświadczeń (``pbn_wysylka_oswiadczen`` widok startu zadania) jest
  teraz chronione przez Postgresowy advisory lock. Wcześniej sprawdzenie
  ``filter(status="running").exists()`` wewnątrz ``transaction.atomic()``
  nie gwarantowało wzajemnego wykluczenia — dwa równoczesne żądania
  mogły obydwa nie znaleźć aktywnego zadania i obydwa założyć kolejne,
  przez co dwóch workerów mogło naraz wykonywać tę samą operację.
- Widoki listy problemów PBN, szczegółów rozbieżności dyscyplin
  oraz szczegółów brakującego autora w module
  ``komparator_pbn_udzialy`` wymagają teraz członkostwa w grupie
  „wprowadzanie danych”. Wcześniej te trzy widoki były dostępne
  publicznie, mimo że pokazują dane synchronizowane z PBN i wewnętrzne
  identyfikatory BPP.

### Usprawnienie

- Aplikacja ``formdefaults``, dotychczas utrzymywana w drzewie BPP,
  została wymieniona na zewnętrzny pakiet ``django-formdefaults``
  (PyPI). Dane (``FormRepresentation``, ``FormFieldRepresentation``,
  ``FormFieldDefaultValue``) i utrwalone wartości domyślne pozostają
  nietknięte — Django zastosuje pięć nowych migracji przyrostowo
  (``pre_registered``, ``is_auto_snapshot`` plus dwa unique constraints).

  Każdy formularz frontendowy zalogowanego użytkownika dostał teraz
  przycisk **„Moje wartości domyślne”** w prawym górnym rogu,
  otwierający popup do edycji własnych ustawień startowych pola
  po polu. Użytkownicy z flagą ``is_staff`` widzą obok drugi
  przycisk **„Systemowe wartości domyślne”** — edytuje on
  wartość systemową, którą widzą wszyscy. Domyślne uprawnienie pakietu
  (``is_superuser``) zostało rozszerzone na ``is_staff`` przez ustawienie
  ``FORMDEFAULTS_CAN_EDIT_SYSTEM_WIDE``.

  Przyciski pojawiają się m.in. w nowych raportach, raporcie slotów,
  rankingu autorów, importerze publikacji, importach (POLON, dyscypliny,
  lista IF, lista ministerialna, pracownicy, udziały) oraz w wizardzie
  zgłoszenia publikacji. Stary admin ``/admin/formdefaults/...`` nadal
  działa.
- Wizard importera publikacji (CrossRef): gdy dopasowanie autora trafia
  na **wielu** kandydatów (np. dwóch autorów o tym samym nazwisku — z
  diakrytykiem i bez), system pre-zaznacza najlepszego (więcej publikacji,
  ORCID), zapisuje pełną listę z metadanymi i wyświetla rozwijaną listę
  alternatyw z badge'ami `pewność` / `liczba publikacji` / `ORCID`.
  Kliknięcie kandydata przepina dopasowanie jednym requestem.

### Usunięto

- Aplikacja ``dynamic_columns`` została wydzielona do osobnego pakietu
  ``django-dynamic-columns`` (publikacja na PyPI, repo
  ``iplweb/django-dynamic-columns``). Z perspektywy BPP nic się nie
  zmienia: konfiguracja w ``settings.DYNAMIC_COLUMNS_ALLOWED_IMPORT_PATHS``
  oraz ``settings.DYNAMIC_COLUMNS_FORBIDDEN_COLUMN_NAMES`` pozostaje
  identyczna, a wszystkie zapisane przez użytkowników wybory kolumn w
  adminie nadal działają — pakiet zachowuje te same tabele i migracje
  co poprzednia, wbudowana w BPP aplikacja.
- Usunięto martwą aplikację ``create_test_db`` wraz z jej jedynym
  poleceniem ``manage.py create_test_db``. Komenda wykorzystywała
  sztuczkę z ``manage.py test --keepdb`` do utworzenia bazy testowej
  i nie była już używana przez CI ani lokalny workflow. Aktualnie
  funkcjonalność pokrywają ``pytest-testcontainers`` (testy
  integracyjne na ulotnym kontenerze PostgreSQL) oraz
  ``run-site --from-dump`` (odtworzenie bazy z dumpa).


## bpp 202605.1372 (2026-05-04)

### Naprawione

- Naprawiono healthcheck lekkiego `authserver`-a, który zwracał
  `503 Service Unavailable` przez `AttributeError` na nieistniejącym
  `settings.CELERY_BROKER_URL`. Sonda Redis jest teraz pomijana, gdy
  ustawienia nie konfigurują brokera Celery — `authserver` nie używa
  kolejki zadań, więc jego stan zdrowia nie zależy od Redis-a. Sonda
  PostgreSQL działa bez zmian.

## bpp 202605.1371 (2026-05-04)

### Naprawione

- Batchowe enqueueowanie do PBN
  (`queue_pbn_export_batch`) raportuje teraz nieoczekiwane
  błędy do Rollbara i logów zamiast cicho je połykać.
  Wcześniej blok `except Exception: pass` w pętli po
  rekordach pochłaniał wszystkie wyjątki (DB error,
  integrity error, programmer error) — pojedynczy zły
  rekord nie zatrzymywał batcha, ale operator nie miał
  żadnej widoczności co poszło nie tak. Brakujące rekordy
  (`DoesNotExist`) i już-w-kolejce
  (`AlreadyEnqueuedError`) nadal są pomijane bez alertu —
  to nie są błędy.
- Endpoint `/health/` faktycznie sprawdza teraz dostępność
  PostgreSQL (`SELECT 1`) i Redisa (`PING` z 2-sekundowym
  timeoutem) i zwraca `503` z listą niedostępnych komponentów
  zamiast bezwarunkowego `200 OK`. Docker healthcheck
  serwisów `appserver` / `authserver` wykrywa teraz awarię
  bazy lub brokera — wcześniej kontener pozostawał oznaczony
  jako „healthy” mimo że strona nie była w stanie obsłużyć
  żadnego requestu.
- Endpointy `/bpp/api/upload-punktacja-zrodla/`,
  `/bpp/api/punktacja-zrodla/`, `/bpp/api/rok-habilitacji/`,
  `/bpp/api/ostatnia-jednostka-i-dyscyplina/` oraz
  `/bpp/api/pubmed-id/` wymagają teraz zalogowania.
  Wcześniej były `csrf_exempt` bez sprawdzania
  uwierzytelnienia — w szczególności
  `upload-punktacja-zrodla` przyjmował anonimowe POST-y
  i tworzył wpisy `Punktacja_Zrodla` w bazie. Adminowy JS
  nadal działa bez zmian (sesja zalogowanego użytkownika);
  zmiana blokuje wyłącznie wywołania nieautoryzowane.
- Naprawiono auto-uzupełnianie jednostki i dyscypliny przy dodawaniu
  autora w publicznym formularzu „Zgłoś publikację”. Skrypt
  `autorform_dependant.js` wysyłał POST do
  `/bpp/api/ostatnia-jednostka-i-dyscyplina/` bez tokenu CSRF —
  publiczne `base.html` (w przeciwieństwie do admin-owego) nie ma
  globalnego `$.ajaxSetup` dodającego nagłówek `X-CSRFToken`,
  więc żądanie kończyło się odpowiedzią 403 i pola nie były
  wypełniane. Skrypt czyta teraz `csrfmiddlewaretoken` z ukrytego
  pola formularza i dokleja go do danych żądania.
- Strony przeglądania `/bpp/browse/autorzy/`,
  `/bpp/browse/zrodla/` i `/bpp/browse/jednostki/`
  generują listę aktywnych literek alfabetu jednym zapytaniem
  `SELECT DISTINCT` zamiast 26+ osobnych `EXISTS`-ów
  (po jednym na każdą literkę z osobnym matchingiem dla
  polskich znaków). Polskie diakrytyki nadal mapują się na
  kanoniczne litery (`Ą` → `A`, `Ł` → `L` itd.).
- Task `pbn_downloader_app.tasks.download_institution_publications`
  nie wykonuje już redundantnego sprawdzenia stanu
  „running” poza transakcją. Atomowy check-and-create
  w `create_task_with_lock` nadal zapobiega duplikatom;
  usunięcie wcześniejszego, nie-atomowego check-a likwiduje
  race-window, w którym dwa workery przechodziły check, oba
  otrzymywały `ValueError` w wyścigu o lock i jeden niepotrzebnie
  failował zamiast po prostu czekać.
- Taski importu dyscyplin (`stworz_kolumny`,
  `przeanalizuj_import_dyscyplin`,
  `integruj_import_dyscyplin`) faktycznie ryglują rekord
  `Import_Dyscyplin` przez `SELECT ... FOR UPDATE`.
  Wcześniej wywołanie `select_for_update().filter(pk=pk)`
  zwracało leniwy `QuerySet`, który nigdy nie był ewaluowany —
  SQL z klauzulą `FOR UPDATE` nie szedł do bazy, a lock
  realnie nie istniał. Przy równoczesnym przetwarzaniu tego
  samego importu (np. user kliknie „Przeanalizuj” dwa razy
  pod rząd) workery mogły deptać sobie po polach FSM.
- `test_health_check_returns_503_when_db_down` zatruwał blocker
  `pytest-django` dla całego workera xdist (`monkeypatch.setattr` na
  `ConnectionProxy` wstrzykiwał bound `_blocking_wrapper` do
  `connections[default].__dict__`, co nadpisywało class-level patch
  i czyniło `django_db_blocker.unblock()` bezskutecznym). Multiseek
  testy padały deterministycznie 50 errors w `setup_databases`.
  Patch zmieniony na `health._check_db` (symetrycznie do testu
  redis-down). Dodatkowo middleware `test_logging_*` w
  `test_page_validation.py` zyskały autouse fixture wpinający
  `caplog.handler` bezpośrednio do loggera `django.request` —
  po zmianie `propagate=False` z commita audytu caplog nie widział
  WARNING-ów o zablokowanych żądaniach.

### Usprawnienie

- Admin interface dla aplikacji `importer_publikacji`: superuser może
  przeglądać historię importu publikacji (model `ImportSession` z
  oryginalnym tekstem BibTeX w polu `raw_data`) oraz dopasowanych
  autorów (model `ImportedAuthor`). Obie klasy zarejestrowane w
  Django adminie jako read-only (bez możliwości ręcznego tworzenia
  lub edycji, podgląd tylko). Lista sesji wspiera filtrowanie po statusie,
  dostawcy, dacie i autorach; wyszukiwanie po identyfikatorze, tytule,
  DOI; szczegóły sesji pokazują sformatowane JSON `raw_data`,
  `normalized_data`, `matched_data` oraz tabelę autorów z
  linkami do dopasowanych obiektów BPP.

- Deduplikator autorów: gruntowna przebudowa UI. Tytuł i pozycje
  menu uproszczone z "Deduplikator autorów PBN" na "Deduplikator
  autorów" (bez znacznika BETA), wpis dodany dodatkowo do podmenu
  "Operacje". Tryb skanowania (PBN/ogólny) prezentowany jest jako
  kolorowy badge przy "Główny rekord autora", filtr "Pokaż wyniki"
  zmieniony z radio-buttonów na poziomy button-group.

  Przyciski na karcie każdego potencjalnego duplikatu pogrupowane
  w trzy logiczne sekcje: Podgląd (otwórz wyd. ciągłe/zwarte,
  redagowanie, stronę główną, PBN), Decyzja ("Nie jest duplikatem
  głównego autora", usuń autora bez publikacji), Scalanie (cztery
  warianty scalania). Przyciski "Scal + ustaw dyscyplinę" oraz
  "Scal + ustaw subdyscyplinę" są ukryte, gdy główny autor nie ma
  żadnej dyscypliny.

  Powody podobieństwa renderowane są jako kolorowe chipy z ikonami
  Foundation, z tonami match/info/weak/warn dobranymi do siły
  przesłanki. Procent pewności jest sklampowany do zakresu 0–100%
  (wcześniej widoczne były wartości typu 140% wynikające z surowego
  score).

  Naprawione: oznaczenie autora jako nie-duplikat (przycisk
  "Nie jest duplikatem głównego autora") wykonuje się teraz przez
  AJAX z fadeOut karty, zamiast przeładowywać widok i przeskakiwać
  do kolejnego głównego autora. Naprawiono też "Scal wszystkie",
  który dla kandydatów z trybu ogólnego zwracał błąd 400 (JS
  wysyłał `main_scientist_id` zamiast `main_autor_id`); brakujące
  parametry trafiają teraz dodatkowo do Rollbara.

- Deduplikator autorów: nowy tryb "ogólny" znajdujący duplikaty wśród
  autorów spoza listy pracowników instytucji w PBN. Jeden przycisk
  "Skanuj duplikaty" uruchamia obie fazy (PBN + ogólna) sekwencyjnie.
  Widok pozwala filtrować wyniki radio-button-em (PBN/Ogólny/Oba),
  eksport XLSX zawiera kolumnę "Tryb". Anulowanie fazy ogólnej skutkuje
  statusem "Częściowo zakończone" — wyniki PBN pozostają dostępne.

- Formularz zgłaszania publikacji: pomocniczy tekst pola „Link do publikacji
  lub DOI" jest teraz dobierany w zależności od kombinacji rodzaju publikacji
  i formy dostępu — m.in. fragment o katalogach BN/NUKAT pojawia się tylko
  przy monografii i rozdziale w dostępie ograniczonym, a wzmianka o PBN
  znika dla publikacji typu „Inne". Dla rodzaju „Inne" pole nie jest
  wymagane (ponieważ tych publikacji nie wysyłamy do PBN); dla dostępu
  ograniczonego pozostaje wymagany plik PDF.

- Logi backendu Django zawierają teraz timestamp w formacie
  ISO oraz nazwę loggera, co pozwala korelować zdarzenia
  między równoczesnymi workerami w produkcji bez polegania
  wyłącznie na timestampach z `systemd` / Celery. Domyślnie
  skonfigurowane są też loggery `django.security`
  (SuspiciousOperation, DisallowedHost, niewłaściwy CSRF token),
  `django.request` (4xx/5xx requestów) i `celery`
  (retry, ack, errors). Dotychczasowy logger `pbn_import`
  zachowuje swój dawny czysty format (bez timestampu) na
  potrzeby UI pełnotekstowego importu.

- Polecenie `manage.py run_site` strumieniuje teraz logi
  runservera, celery i PostgreSQL równocześnie do jednego
  terminala z kolorowymi prefiksami (`web`, `celery`, `pg`)
  — jak `docker compose up`. Linie z różnych procesów są
  serializowane przez wątkowy multiplekser, więc się nie sklejają.
  Dodatkowo na lokalnym dev-stacku z `run_site` cookie banner
  jest automatycznie ukrywany — endpoint auto-loginu ustawia
  cookie `cookielaw_accepted=1` w odpowiedzi z przekierowaniem,
  co przy zwyczajowym workflow (uruchom `run_site` → przeglądarka
  otwiera autologin → przekierowanie na `/`) eliminuje banner.

- Task `zaktualizuj_liczbe_cytowan` (pobieranie liczby
  cytowań z Web of Science) używa teraz
  `celery_singleton.Singleton` z 2-godzinnym lockiem
  w Redisie i `time_limit=2h`. Dwa równoczesne uruchomienia
  (np. ręczne kliknięcie + zaplanowany cron) nie odpytają już
  zewnętrznego API podwójnie, a zawieszony WoS request
  nie zablokuje workera w nieskończoność.

- `manage.py run_site` zapisuje teraz numer portu runservera do
  gitignored pliku `.run_site_port` (analogicznie do
  `.run_site_token`). Agent kodujący nie musi już parsować bannera
  ani logów — składa URL z `cat .run_site_port` + `cat .run_site_token`. Plik jest ulotny: kasowany na exit run_site.

- `manage.py run_site` zapisuje teraz porty PostgreSQL i Redis-a
  (testcontainers) do gitignored plików `.run_site_pg_port` i
  `.run_site_redis_port` (analogicznie do `.run_site_port`). Agent
  kodujący może podpiąć `psql` / `redis-cli` bez parsowania bannera
  — w stdoucie banner zawiera teraz gotowe snippety dla obu narzędzi.
  Pliki są ulotne: kasowane na exit run_site.

### Usunięto

- Usunięto pozostałości po niezainstalowanej integracji
  Sentry: moduł `django_bpp.sentry_support`, jego test,
  endpoint `/sentry_test/` oraz sekcja `SENTRYSDK_*`
  w `.env.example`. Projekt używa Rollbara — żadne
  ustawienie Sentry nie było aktywne, a artefakty wprowadzały
  w błąd. Endpointy `/test_403/`, `/test_500/`
  i `/test_exception/` (do podglądu stron błędów i
  weryfikacji integracji Rollbara) pozostają.

  Z `package.json` usunięto pakiet `font-awesome 4.1.0`
  (nie był importowany przez bundle ani template'y; biblioteka
  po EOL z dostępnymi CVE). Aktywnie używany `jqueryui 1.11.1`
  zostaje — wymiana wymaga osobnej, większej zmiany.

  Z `bpp/tasks.py` usunięto martwą funkcję `my_limit()`
  i moduł-globalny słownik `task_limits` — funkcja nie była
  nigdzie wywoływana, a per-procesowy słownik nie miał szans
  działać poprawnie z wieloma workerami.

## bpp 202605.1370 (2026-05-02)

### Naprawione

- Importer publikacji wywalał się z `TypeError: '>' not supported between instances of 'NoneType' and 'int'` przy próbie utworzenia rekordu, gdy
  dane źródłowe (np. BibTeX) nie zawierały roku publikacji. Po stronie
  `ISlot` dodano obsługę `rok=None` (zwracane jest `CannotAdapt`,
  sloty nie są liczone), a w samym imporcie `_create_publication`
  waliduje obecność roku i zgłasza czytelny komunikat zamiast pełnego
  tracebacku.
- Naprawa testów Playwright (Chromium) padających na CI od commit-a `bafd8f209` (session-scoped `channels_live_server`). Daphne subprocess fork-uje z pytest worker process-u i dziedziczy monkey-patch `pytest_django._blocking_wrapper` na `BaseDatabaseWrapper.ensure_connection`, przez co każde zapytanie do DB w middleware (`django_countdown`, `bpp_setup_wizard`) crashowało z `RuntimeError: Database access not allowed` → 500 → puste strony → timeout-y Playwright. Fix: `set_database_connection` w subprocesie Daphne przywraca oryginalną implementację `ensure_connection`.

### Usprawnienie

- Dodano polecenia `dump_pbn_token` i `load_pbn_token` do
  przenoszenia tokenu PBN użytkownika między instancjami BPP — bez
  zrzutu całej bazy. `dump_pbn_token --user=<nazwa>` wypisuje JSON
  z tokenem i datą jego ostatniej aktualizacji na stdout, a
  `load_pbn_token --user=<nazwa>` czyta ten JSON ze stdin i ustawia
  te same wartości lokalnemu użytkownikowi.

  W `run_site` dodano flagę `--get-pbn-token-from USERNAME@SSH-HOST`, która automatyzuje ten transfer — łączy się po
  SSH ze wskazanym hostem (alias z `~/.ssh/config`), uruchamia
  `dump_pbn_token` w kontenerze `appserver` z katalogu
  `bpp-deploy` i wynik wgrywa do lokalnej bazy. Domyślne ścieżki i
  nazwę serwisu można nadpisać flagami `--remote-deploy-path` i
  `--remote-compose-service`.

- Nowa komenda `manage.py run_site` — uruchamia dev stack BPP w testcontainerach
  na losowych portach (PG + Redis), opcjonalnie odtwarza dump bazy
  (`--from-dump path`, autodetect `.sql` / `.sql.gz` / `.dump`), tworzy
  superusera `admin/admin`, odpala `runserver` i otwiera przeglądarkę.
  Eliminuje konflikty portów przy wielu konfiguracjach BPP na jednym serwerze.

## bpp 202604.1369 (2026-04-28)

### Naprawione

- Naprawiono generowanie `src/baseline-sql/baseline.sql`: komenda
  `baseline_rebuild` uruchamia teraz `pg_dump` *wewnątrz*
  testcontenera (`docker exec`) zamiast używać klienta z hosta.
  Gdy host miał nowszy major PostgreSQL niż obraz bazowy
  (`iplweb/bpp_dbserver:psql-16.13`), `pg_dump` w wersji 17
  wstawiał do dumpa dyrektywę `SET transaction_timeout = 0;`,
  której PostgreSQL 16 nie zna — przez co odtworzenie baseline'u
  na docelowej wersji się wywalało. Klient i serwer są teraz
  zawsze w tym samym majorze. Dodatkowo scrubber wycina takie
  linie jako safety net na wypadek przyszłych nowych dyrektyw.
- Naprawiono komunikat o przeterminowanym haśle, który pojawiał się
  użytkownikom zalogowanym przez Microsoft (`microsoft_auth`) lub
  ORCID (`orcid_integration`) bez formularza zmiany hasła. Hasłem
  takich kont zarządza zewnętrzny IdP, więc polityka wygasania nie
  powinna ich w ogóle obejmować — middleware
  `ConditionalPasswordChangeMiddleware` już to respektował, ale
  context processor `password_status` z `django-password-policies`
  nadal sprawdzał wiek hasła w bazie i ustawiał
  `password_change_required = True` w kontekście szablonu, przez co
  `base.html` renderował callout bez formularza (zmienna `form`
  istnieje tylko w widoku zmiany hasła, do którego middleware słusznie
  nie przekierowywał). Dodano
  `django_bpp.context_processors.conditional_password_status`,
  który symetrycznie pomija sprawdzenie dla backendów OAuth z
  `EXTERNAL_AUTH_BACKENDS` i deleguje do oryginalnego context
  processora wyłącznie dla zwykłego logowania `ModelBackend`.

### Usprawnienie

- CI: shardy `pytest` w workflow `Tests` nie odpalają już `make assets` przy starcie. Obraz `test-runner` ma zapieczone CSS i `.mo`
  z buildu obrazu (stage `test-runner` w `docker/bpp_base/Dockerfile`),
  więc `conftest.py` honoruje teraz zmienną `BPP_SKIP_ASSETS_BUILD=1`
  ustawioną w `docker-compose.test.ci.yml`.

  Wcześniej każdy z ośmiu równoległych shardów wpadał w
  `pytest_configure` i — z powodu braku sentinela
  `node_modules/.installed` w obrazie — odpalał pełny `yarn install` +
  `grunt build` przed pierwszym testem. Lokalny dev nie jest zmieniony:
  bez tej zmiennej `conftest.py` nadal uruchamia `make assets` jako
  safety net.

- Pipeline release-u (`make new-release` oraz `make release`)
  weryfikuje teraz zaleznosci pod katem znanych CVE PRZED zbumpieniem
  wersji i wystartowaniem builda. Nowy target `make scan-deps`
  generuje SBOM (CycloneDX) z `uv.lock` przez `uv export --no-dev`
  i puszcza go przez OSV-Scanner, Grype oraz Trivy. Jezeli ktorykolwiek
  skaner znajdzie HIGH/CRITICAL CVE, `make` zatrzyma sie z exit 1 i
  release nie ruszy — zeby pominac (na wlasna odpowiedzialnosc), uzyj
  `./bin/scan-deps.sh --no-gate`. Wymagane narzedzia: `brew install osv-scanner grype trivy`.

  Workflow `dependency-audit.yml` rozszerzony o drugi job
  `multi-scanner`, ktory na CI generuje ten sam SBOM i odpala te
  same trzy skanery jako defense-in-depth obok istniejacego gate-u
  `uv-secure`. Nowe skanery sa report-only (zapisuja markdown do
  `GITHUB_STEP_SUMMARY`, nie blokuja merga) — chodzi o widocznosc
  findings, ktorych nie wykryla baza `uv-secure`, bez ryzyka
  zablokowania PR-a falszywym pozytywem z innej bazy CVE.

## bpp 202604.1368 (2026-04-28)

### Naprawione

- Naprawiono migrację `0413_bppuser_autor_onetoone`, która kończyła
  się błędem `cannot ALTER TABLE "bpp_bppuser" because it has pending trigger events` na bazach z istniejącymi danymi. Migracja została
  oznaczona jako nieatomowa, dzięki czemu deferred triggery (`denorm`)
  odpalane przez `RunPython` wystrzeliwują przed kolejnymi
  `ALTER TABLE` na tej samej tabeli.

## bpp 202604.1367 (2026-04-28)

### Naprawione

- `MaliciousRequestBlockingMiddleware` blokował legalne żądania
  DataTables AJAX, jeśli tabela miała wiele kolumn — biblioteka
  serializuje per-kolumnowe metadane (`columns[N][data]`,
  `[search][value]`, …) do query stringu, który łatwo przekraczał
  limit 2048 znaków. Konsekwencja: kontrolki DataTables na widokach
  `/api/...` zwracały HTTP 444 zamiast danych, a integracyjne testy
  Playwright (m.in. `import_dyscyplin`) timeout'owały się czekając
  na dane, których serwer odmówił.

  Dwie zmiany:

  - Limit `MAX_FULL_PATH_LENGTH` podniesiony 2048 → 4096 znaków
    (mieści typowy DataTables-payload bez otwierania drzwi rekurencyjnym
    `?next=` od skanerów, bo te i tak obsługuje osobny check).
  - Ścieżki zawierające `/api/` są zwolnione z check'u długości pełnego
    URL — endpointy API legalnie generują wzdęte query stringi, a
    scanner-boty z rekurencyjnymi przekierowaniami i tak nie kierują
    swoich łańcuchów na `/api/`. (middleware-api-whitelist)

- Pełen suite testów Playwright zostaje przyspieszony z ~3:50 do ~2:24
  (−85 s, −38 %) bez utraty pokrycia.

  Główne źródło zysku — naprawa ukrytego buga w
  `django_bpp.playwright_util.select_select2_autocomplete`: pierwszy
  `wait_for_selector` na `#select2-{id}-container` trafiał w pełen
  30-sekundowy timeout w testach gdzie ten wariant markupu nie istnieje
  (formularze inline django-grappelli admin), zanim wpadał do bloku
  `except` z fallbackowym selektorem siostrzanym. Helper jest używany
  w 64 miejscach — każde wywołanie traciło ~30 s. Najwolniejsze testy
  jak `test_changeform_add_full_flow` (3 wywołania select2) traciły
  ~90 s na samych timeoutach.

  Naprawa: race obu selektorów przez listę `", "` w jednym
  `wait_for_selector` — zwracamy się do `.select2-selection` (zawsze
  klikalny element) zamiast container'a. Efekt:

  - `test_changeform_add_full_flow`: 97 s → 8 s
  - `test_admin_wydawnictwo_ciagle_dowolnie_zapisane_nazwisko`:
    67 s → 8 s
  - `test_procent_odpowiedzialnosci_*_dwoch_autorow` cluster:
    37–48 s → 12–18 s

  Drugi front — eliminacja antywzorców `wait_for_load_state(networkidle)`
  i sztywnych `wait_for_timeout()` w testach Playwright, zastępowane
  warunkowymi waitami (`expect(...).to_have_value()`,
  `page.expect_navigation`, polling DB/listy dialogów):

  - `test_integracyjny` (import dyscyplin): 75 s → 13 s — usunięte
    sztywne sleepy i `networkidle` na stronie z otwartym WebSocketem
  - `test_multiseek_*` (6 testów): 30+ s → ~2 s — `expect_navigation`
    zamiast `networkidle` po klikach search
  - `test_smoke` crawler: usunięty `networkidle` w pętli (zawsze
    trafiał w 10 s timeout bo strony BPP mają long-polling)
  - `test_toz_tamze`, `test_admin_forms`, `test_clarivate`,
    `test_change_form_pbn_isbn_doi_etc`, `test_change_form_pubmed`,
    `test_crossref_api_sync_playwright` — sztywne `wait_for_timeout`
    zamienione na polling licznika rekordów / listy dialogów / wartości
    pól; w przypadku dialog handlerów polling musi pompować event loop
    przez `page.wait_for_timeout` (a nie `time.sleep`), bo handler
    odpala się tylko gdy Playwright przetwarza eventy. (playwright-suite-speedup)

- Naprawiono blokowanie zapytań AJAX widgetów DataTables przez
  `MaliciousRequestBlockingMiddleware`. Limit długości pełnego URL-a
  (`MAX_FULL_PATH_LENGTH`) został podniesiony z 2048 na 8192 — DataTables
  przy ~10 kolumnach generuje query string z percent-encoded metadanymi
  kolumn (`columns%5B0%5D%5Bdata%5D=…`) przekraczający 2 KB, ale dobrze
  mieszczący się w 8 KB (zgodnie z domyślnym `large_client_header_buffers`
  nginxa i `LimitRequestLine` Apacha). Eksponencjalnie rosnące łańcuchy
  `?next=` produkowane przez bot-skannery nadal są łapane — albo przez
  nowy próg, albo przez detektor zagnieżdżonego `?next=`.

- Naprawiono błąd teardown testów `TransactionTestCase` (m.in. testów
  Playwright z `transaction=True`) — `TRUNCATE` Django flush'a wywalał
  się na FK z niezarządzanej tabeli `bpp_rekord_mat` do zarządzanej
  `bpp_charakter_formalny`. Monkey-patch `_fixture_teardown` (dodający
  `allow_cascade=True` i retry przy deadlocku) został przeniesiony z
  `src/fixtures/conftest.py` do `src/conftest.py`: ten pierwszy plik
  jest siostrzanym katalogiem względem testów i pytest go automatycznie
  NIE ładuje dla testów spoza `src/fixtures/`, więc patch nigdy nie
  zaczepiał się dla większości testów transakcyjnych.

- Naprawiono losowe failowanie kilku testów Playwrighta uruchamianych
  równolegle z `-n auto`. Testy używające session-scoped fixture
  `channels_live_server` (jeden Daphne na worker, reuse między
  testami) były wrażliwe na pollution stanu w shared ASGI procesie:
  wycieki konekcji DB i race między test'em a serwerem na widoczność
  commitowanych danych.

  Dodano function-scoped warianty `admin_page_per_test` i
  `preauth_asgi_page_per_test` (oparte o istniejący
  `channels_live_server_per_test`) — każdy test dostaje świeży
  proces Daphne. Przepięto na nie testy:

  - `test_bpp_notifications`
  - `test_global_search_logged_in`
  - `test_procent_odpowiedzialnosci_baseModel_AutorFormset_jeden_autor`
  - `test_procent_odpowiedzialnosci_baseModel_AutorFormset_dwoch_autorow`
  - `test_procent_odpowiedzialnosci_baseModel_AutorFormset_dobrze_potem_zle_dwoch_autorow`

  Pozostałe testy (~67) nadal używają szybkiego session-scoped
  `channels_live_server` — bez regresji wydajności.

## bpp 202604.1366 (2026-04-27)

### Naprawione

- Rozszerzono `MaliciousRequestBlockingMiddleware` o dwie dodatkowe
  heurystyki ograniczające szum w logach od skanerów bezpieczeństwa:

  - Pełny URL (ścieżka + query string) dłuższy niż 2048 znaków zwraca
    HTTP 444. Dotychczasowy limit 1024 znaków obejmował tylko
    `request.path` i przepuszczał wzdęte query stringi.
  - Parametr `next=` zawierający kolejne `?next=` (po dekodowaniu
    query stringu przez Django) jest blokowany jako odcisk bota
    podążającego za przekierowaniami logowania bez cookies — typowy
    wzorzec rekurencyjnie zakodowanych łańcuchów krążących między
    `/accounts/login/` a `/admin/login/`.

  Pojedynczy, prawidłowy `next=` (np. po nieautoryzowanej próbie
  wejścia do widoku `toz`) pozostaje dozwolony. (blokada-zagnezdzonych-next)

- Naprawiono renderowanie paginacji w widokach z HTMX (np. `/pbn_export_queue/`),
  gdzie stopka strony lądowała pomiędzy pagerem a tabelą. Przyczyną była
  minifikacja HTML aplikowana do fragmentów ładowanych przez
  `hx-swap="innerHTML"` — `minify-html` zaprojektowany dla pełnych
  dokumentów restrukturyzował niezamknięte/puste tagi (m.in. pusty
  `<li class="ellipsis">`) w partial-ach, rozjeżdżając DOM po wstawieniu.

  Wprowadzono prewencję systemową przeciwko regresjom tej klasy:

  - `BppMinifyHtmlMiddleware` omija minifikację gdy żądanie ma nagłówek
    `HX-Request: true` (wszystkie HTMX-owe partial-e bypassują minifier).
  - Linter `djlint` dodany do pre-commit z aktywnymi regułami
    strukturalnymi (H020 puste-tag-pair, H025 orphan-tag) — wykrywa
    podobne pułapki przed merge-em.
  - Test integralności `test_html_minify_integrity.py` weryfikuje że
    typowe trefne wzorce (puste `<li>`, `<p/>`, `<span/>`) po
    minifikacji nie rozjeżdżają struktury DOM, plus że HTMX-owe requesty
    są właściwie bypassowane.

  Dodatkowo style paginacji `pagination_with_anchor.html` przeniesione z
  inline `<style>` (re-injektowanego przy każdym HTMX-swap-ie) do
  osobnego SCSS partial-a `_pagination.scss` importowanego z głównych
  schematów (blue/orange/green). (htmx-minify-paginacja)

### Usprawnienie

- Broker Celery przeniesiony z RabbitMQ na Redis (baza `DB 1`,
  zmienna `DJANGO_BPP_REDIS_DB_BROKER`). Result backend (Redis `DB 2`)
  i routing tasków bez zmian — migracja jest neutralna funkcjonalnie.

  Usunięte zostały:

  - serwis `rabbitmq` z `docker-compose.yml` i
    `docker-compose.test.yml`,
  - zmienne `DJANGO_BPP_RABBITMQ_*` z konfiguracji oraz
    `.env.docker` / `.env.example`,
  - zależność pakietu `amqp` z `pyproject.toml`,
  - start kontenera RabbitMQ w plugin-ie `testcontainers_bpp`,
  - pozycja „RabbitMQ" z menu admina (DOCKER_SERVICES_MENU).

  Po pull-u wymagany jest `uv lock` / rebuild obrazów (zniknie
  biblioteka `amqp`); istniejące deploye po przepięciu wymagają
  `stop workers → up -d → start workers`. Zadania zalegające
  w kolejce RabbitMQ przy migracji zostaną porzucone.

  Lokalne `docker compose up` startuje teraz znacząco szybciej —
  RabbitMQ pod emulacją amd64 na arm64 potrafił rozgrzewać się
  ~3 minuty, Redis w sekundę.

  Dla deploymentów: zmiany w `bpp-deploy` (compose, init-configs,
  prometheus job, nginx routing `/rabbitmq/`) muszą zostać
  wdrożone razem z tą wersją obrazu — szczegóły w `CHANGELOG` repo
  `iplweb/bpp-deploy`.

  Dodano `CELERY_BROKER_TRANSPORT_OPTIONS` z `visibility_timeout`
  ustawionym na 6 godzin — Redis re-deliveruje zadanie po tym
  timeout-cie jeśli worker padł, więc wartość musi przekraczać
  najdłuższy realny task (PBN export, import POLON). (celery-broker-redis)

## bpp 202604.1365 (2026-04-27)

### Usprawnienie

- Uproszczono healthcheck kontenera `celerybeat` — sprawdza on teraz
  wyłącznie dostępność brokera (RabbitMQ) przez świeże połączenie AMQP,
  bez wcześniejszego dwustopniowego badania pidfile + brokera.

  Sprawdzenie żywotności procesu beata przez `/celerybeat.pid` było
  redundantne, ponieważ `celery beat` jest procesem PID 1 kontenera —
  gdy padnie, kontener wychodzi i healthcheck nie jest wtedy nawet
  uruchamiany. Pozostawienie wyłącznie sondy brokera daje to, czego
  healthcheck nie wie z samego faktu, że kontener jeszcze biegnie.

  Dodatkowo usunięto pośredni skrypt `docker/beatserver/healthcheck.sh`
  — `HEALTHCHECK` w `docker/beatserver/Dockerfile` woła teraz
  bezpośrednio `python /app/healthcheck_broker.py`.

## bpp 202604.1364 (2026-04-27)

### Naprawione

- Naprawiono renderowanie formularza zgłaszania publikacji
  (`/zglos_publikacje/`) — stopka strony była "wciągana" do
  wnętrza przycisku "następny krok" / "zakończ i wyślij do akceptacji".
  Przyczyną były XHTML-owe samozamykające się `<span class="fi-..."/>`
  przy ikonach Foundation: minifier `minify-html` (zgodnie ze
  specyfikacją HTML5) ignoruje `/` na elementach nie-void, więc span
  pozostawał otwarty, a wraz z nim zjadał także zamykający `</button>`,
  co powodowało, że dalsza zawartość strony — łącznie ze stopką — stawała
  się dzieckiem przycisku. Spany ikon zamieniono na pełną parę
  `<span></span>`.
- Przypięto wersję `sass` do `~1.99.0` w `package.json` zamiast
  `^1.91.0`. Powód: blokada przed niekontrolowanym podniesieniem do
  Sass 2.0 (które przerobi `@import` z deprecation warning na twardy
  błąd kompilacji) oraz przed minor bumps (np. 1.100.x), które mogą
  eskalować nowe kategorie deprecation warnings. Świadomy upgrade
  wymaga teraz ręcznej zmiany pinu i przeglądu konsekwencji.
- Wszystkie `uses:` w workflowach GitHub Actions zostały przepięte z ruchomych tagów (`@v6`, `@v4` itd.) na pełne 40-znakowe SHA z komentarzem wersji. Chroni przed atakami typu tag-promotion (np. atakujący przejmuje konto utrzymującego akcję i przepina tag `@v4` na złośliwy commit). Dodano także `zizmor` jako pre-commit hook by wyłapywać regresje + plik konfiguracyjny `zizmor.yml` z udokumentowanymi pre-existing tech-debt findings (osobne follow-up PR-y).
- Wyciszono `if-function` w Dart Sass podczas `make assets` — wewnętrzne
  ostrzeżenia z foundation-sites 6.9.0 (util/\_value.scss, <span id="breakpoint.scss">breakpoint.scss</span>,
  <span id="color.scss">color.scss</span>, <span id="flex.scss">flex.scss</span>, <span id="math.scss">math.scss</span>), nieusuwalne z poziomu naszego repo,
  ponieważ Foundation jest w trybie maintenance. Komentarz w
  `Gruntfile.js` wyjaśnia, dlaczego każda z trzech kategorii
  (`global-builtin`, `if-function`, `import`) jest na liście
  `silenceDeprecations`. Liczba ostrzeżeń budowy spadła z 50 do 0.

### Dokumentacja

- Audyt potwierdził, że wszystkie ścieżki instalacji w CI i Docker buildzie używają `uv sync --frozen` (deterministic install z hashami SHA-256 z `uv.lock`). Dodano `--frozen` do targetów `prepare-developer-machine-*` w Makefile (pierwsze setup deweloperskie). Powstał `docs/SECURITY_PRACTICES.md` agregujący polityki bezpieczeństwa BPP.
- Dodano `SECURITY.md` z polityką zgłaszania luk bezpieczeństwa (preferowany kanał: GitHub Security Advisory) oraz SLA dla łat. README odsyła do polityki zamiast publicznego issue trackera.
- Jawnie zadeklarowano PyPI jako jedyny domyślny indeks `uv` w `pyproject.toml`. Chroni przed dependency confusion (publikacją zlosliwego pakietu na PyPI o tej samej nazwie co przyszly prywatny pakiet).

### Usprawnienie

- BPP nie jest już instalowany jako Python package — wszystkie `uv sync` używają `--no-install-project`. Usunięto `[project.scripts]` (`bpp-manage.py` był dead code) i `[project.entry-points."pytest11"]` (workspace install nie jest potrzebny). Plugin `testcontainers_bpp` ładowany teraz przez `-p testcontainers_bpp.plugin` w `pytest.ini` addopts. Udokumentowano politykę wheel-only z 11 pre-existing sdist-only deps jako accepted exceptions w `pyproject.toml` `[tool.uv]` komentarzu.

- Dodano `cooldown` do `.github/dependabot.yml` dla wszystkich trzech ekosystemów (Python/uv, GitHub Actions, Docker). Aktualizacje czekają 3 dni (major: 7) zanim Dependabot otworzy PR — chroni przed wciąganiem swieżo skompromitowanych wersji (np. atak typu LiteLLM 2.5h przed quarantine). Aktualizacje security (CVE) automatycznie omijają cooldown.

- Dodano `make uv-lock-cooldown` jako defense-in-depth do Dependabot cooldown — ręczne wywołanie `uv lock` z 3-dniowym oknem ostygania (pakiety opublikowane w ostatnich 3 dniach są wykluczane). Pakiety in-house (`*-iplweb`) zwolnione z cooldownu (atak na konto teamu uderzylby je tak czy tak). Override `CUTOFF` przez env var.

- Dodano workflow `Dependency vulnerability scan` (`.github/workflows/dependency-audit.yml`) używający `uv-secure` do skanowania `uv.lock` pod kątem znanych CVE. Triggers: zmiany w `uv.lock`/`pyproject.toml`, weekly cron poniedziałek 6:00 UTC, manualny `workflow_dispatch`. Gate: HIGH/CRITICAL z dostępnym fix-em failuje workflow; LOW/MEDIUM raportowane w job summary. Przy okazji wprowadzania bumpniety `jaraco.context` z 6.0.1 do 6.1.2 (GHSA-58pv-8j8x-9vj2 — ReDoS w transitive zależności).

- Uruchamianie testów na świeżej maszynie nie wymaga już hostowego klienta
  `psql`. Plugin `testcontainers_bpp` mountuje `baseline.sql` jako
  `/docker-entrypoint-initdb.d/01-baseline.sql` w kontenerze Postgresa,
  więc wbudowany entrypoint obrazu sam ładuje dump przy starcie — wewnątrz
  kontenera, bez udziału hosta. Plugin ustawia też
  `DJANGO_BPP_TEST_TEMPLATE=bpp`, dzięki czemu Django tworzy `test_bpp`
  przez natywne `CREATE DATABASE … WITH TEMPLATE bpp` (instant clone w
  silniku), zamiast ponownie odgrywać dump przez `psql`. Hostowy `psql`
  pozostaje wymagany tylko dla `manage.py baseline_load` i scenariusza
  `--no-testcontainers` (gdzie usługi dostarcza docker-compose).

  Konwencja lokalizacji baseline: `src/baseline-sql/baseline.sql`;
  override przez `BPP_BASELINE_SQL_PATH`. Patch w
  `django_pg_baseline.patches` dodatkowo zamyka połączenie Django i
  ubija pozostałe sesje na bazie-szablonie (`pg_terminate_backend`)
  przed CREATE, żeby Postgres pozwolił na clone.

## bpp 202604.1363 (2026-04-27)

### Usprawnienie

- Workerzy Celery emituja teraz eventy lifecycle (`worker-online`,
  `worker-heartbeat`, `worker-offline`) oraz eventy zadan
  (`task-received`, `task-started`, `task-succeeded`,
  `task-failed`) na RabbitMQ. Dzieki temu Flower poprawnie pokazuje
  status workerow (online/offline) oraz historie wykonywanych zadan.
  Wczesniej workerzy startowali z `task events: OFF` i Flower nie
  widzial ich w ogole.

## bpp 202604.1362 (2026-04-26)

### Naprawione

- Zaktualizowano zależności bezpieczeństwa wskazane przez Dependabot:
  `werkzeug` `3.1.3` → `3.1.8` (naprawa `safe_join()` dla
  nazw urządzeń specjalnych Windows; transient dep przez
  `pytest-httpserver`) oraz `sqlparse` `0.5.3` → `0.5.5`
  (DoS przy formatowaniu list krotek; transient dep przez Django).

### Usunięto

- Usunięto nieużywaną zależność deweloperską `PyPDF2` z
  `pyproject.toml`. Testy PDF korzystają z pakietu `pypdf`,
  który trafia do środowiska jako zależność tranzytywna
  `xhtml2pdf`. `PyPDF2` jest nieutrzymywany i posiadał alert
  bezpieczeństwa Dependabot bez dostępnej poprawki.

## bpp 202604.1361 (2026-04-21)

### Usprawnienie

- Autorzy powiązani z kontami użytkowników mogą teraz przeglądać swoje
  własne metryki ewaluacyjne. Dodano dwupoziomowy system uprawnień: pełny
  dostęp (administratorzy i grupa "wprowadzanie danych") oraz dostęp
  autorski (tylko podgląd własnych metryk). Dodano pole BppUser.autor
  (OneToOneField) łączące konta użytkowników z rekordami autorów,
  automatyczne dopasowywanie po adresie e-mail, stronę profilu użytkownika
  oraz link "Mój profil" w menu nawigacji. (freshdesk-308)

## bpp 202604.1360 (2026-04-20)

### Usprawnienie

- Zmniejszono rozmiar obrazów Docker o ~25% (z ~1.67 GB do ~1.25 GB
  rozpakowanego `iplweb/bpp_appserver`). Zmiany w `docker/bpp_base`:
  - `collectstatic` uruchamiany w builder stage — `node_modules`
    (~327 MB) nie trafia już do runtime, shipowany jest tylko pre-
    populowany `/app/staticroot`.
  - `uv` usunięty ze stage `runtime` — entrypointy używają
    `python`/`celery`/`uvicorn`/`gunicorn` wprost z `.venv/bin`.
  - Poprawiono błąd w zmiennej `PATH` (wskazywała `/.venv/bin`
    zamiast `/app/.venv/bin`) — działało to tylko dzięki `uv run`.
  - `pygad` instalowany bez `matplotlib` (biblioteka używana wyłącznie
    dla nieużywanych funkcji plotowania zbieżności algorytmu genetycznego).
  - `uv sync` ograniczony do realnych extras produkcyjnych
    (`--extra ldap --extra office365`) zamiast `--all-extras`;
    `testcontainers` oraz pakiety z grupy dev nie trafiają już do
    obrazu.
  - `gunicorn` oraz `watchdog` przeniesione do głównych zależności
    w `pyproject.toml` — wcześniej były doinstalowywane runtime'owo
    przez `uv pip install`.
  - Katalogi `tests` na poziomie aplikacji oraz `src/integration_tests`
    nie są już kopiowane do obrazów produkcyjnych.

## bpp 202604.1359 (2026-04-20)

### Naprawione

- Stopka na stronie głównej potrafiła wyświetlić się wewnątrz prawej
  kolumny (sekcja „Najnowsze rekordy ze streszczeniem") zamiast na
  dole jako pełnoszerokościowy pasek. Przyczyną było użycie filtra
  `truncatewords` (który nie zna się na HTML) na streszczeniach
  publikacji zawierających znaczniki z bazy (np. `<jats:p>`).
  Truncate obcinał tekst w środku znacznika, pozostawiając niedomknięte
  tagi, przez co przeglądarka dopasowywała zamknięcia dopiero na
  stopce. Przełączono na `truncatewords_html`, który zamyka otwarte
  tagi w punkcie obcięcia i utrzymuje poprawne drzewo DOM.

## bpp 202604.1358 (2026-04-20)

### Naprawione

- Pole „Nazwa użytkownika" na stronie `/accounts/login/` było
  wyświetlane bez stylu Foundation — wąskie, niskie, wyraźnie inne
  niż pole „Hasło". Przyczyną była agresywna minifikacja HTML przez
  `django-minify-html` usuwająca atrybut `type="text"` (domyślny
  w HTML5), do którego odwołuje się Foundation 6 przez selektor
  `input[type="text"]`. Po skonfigurowaniu middleware z opcją
  `keep_input_type_text_attr=True` atrybut jest zachowywany i pole
  wygląda tak samo jak pozostałe pola tekstowe w systemie.

  Dodatkowo włączono `keep_closing_tags=True` — treści z bazy
  (np. znacznik `<jats:p>` w abstraktach publikacji) po zrzuceniu
  opcjonalnych `</li>`/`</p>` potrafiły rozjechać drzewo DOM
  i przesłaniać stopkę na stronie głównej.

  Zaktualizowano rok w stopce na 2026.

### Usprawnienie

- Zastąpiono nieutrzymywany pakiet `django-fsm` jego aktywnie
  rozwijanym forkiem `django-fsm-2`. API pozostało niezmienione
  (`from django_fsm import FSMField, transition, GET_STATE`),
  więc zmiana jest przezroczysta dla kodu i migracji bazy danych.
  Dzięki temu znika ostrzeżenie `UserWarning` o braku wsparcia
  dla `django-fsm`.

## bpp 202604.1357 (2026-04-19)

### Naprawione

- Context processor `bpp.context_processors.constance_config` używa
  teraz `constance.utils.get_values_for_keys` zamiast
  `getattr(config, key)`. Od django-constance 4.x
  `Config.__getattr__` wykrywa aktywną pętlę `asyncio` i zwraca
  `AsyncValueProxy` zamiast bezpośredniej wartości. Django test
  client w nowszych wersjach startuje pętlę wewnętrznie, więc w
  testach (i faktycznie w ASGI-runtime) szablony renderujące
  `{{ WYDRUK_MARGINES_GORA|default:"2cm" }}` emitowały
  `RuntimeWarning: Synchronous access to Constance setting 'WYDRUK_MARGINES_*' inside an async loop`.
  `get_values_for_keys` idzie prosto do backendu, bez detekcji
  pętli, więc działa identycznie w obu kontekstach i nie odpala
  warningu.

- Dodano filtr w `pytest.ini` wygłuszający `DeprecationWarning: pkg_resources is deprecated` pochodzący z `oaipmh/common.py`
  (pyoai 2.5.0). Kod jest upstream-owy, nie mamy forku — filtr jest
  adekwatny do istniejącego już wpisu dla `oaipmh.server`.

- Dodano stabilne `order_by` do QuerySetów, które były stronicowane
  bez jawnego sortowania. Django emitowało wtedy
  `UnorderedObjectListWarning: Pagination may yield inconsistent results with an unordered object_list`, a kolejne strony mogły
  zwracać zduplikowane lub pominięte rekordy.

  Poprawione miejsca:

  - Autocomplete w `bpp.views.autocomplete`: `Dyscyplina_Naukowa`
    (`kod`), `Wydawnictwo_Zwarte` dla wydawnictwa nadrzędnego i
    wariantów admina (`tytul_oryginalny`), `Wydawnictwo_Ciagle`
    admin (`tytul_oryginalny`), `Zrodlo` (`nazwa` — zarówno
    bazowy queryset jak i `QuerySetSequence` z priorytetami PBN).
  - `pbn_wysylka_oswiadczen.views.PublicationListView` — combined
    `QuerySetSequence` sortowany `-rok, tytul_oryginalny, pk`.
  - `RaportSlotowUczelnia.get_details_set()` — sortowanie po
    `autor__nazwisko, autor__imiona, pk` dla stabilnej paginacji
    szczegółów raportu.
  - `RozbieznosciView` — dodano `Meta.ordering = ["id"]` (bazowy
    abstrakcyjny model już miał tę opcję, ale lokalne `Meta` ją
    nadpisywało). Migracja `0021` to wyłącznie `AlterModelOptions`
    (model jest `managed = False`, brak DDL).

- Mocki danych testowych PBN dla endpointów paginowanych są teraz
  owinięte w `fixtures.pbn_api.pbn_pageable_json` — zgodnie z
  rzeczywistym kształtem odpowiedzi PBN (`{content, pageable, number, totalElements, totalPages, ...}`). Wcześniej mocki zwracały
  płaską listę / pustą listę, co w
  `PBNClient._pages` triggerowało
  `RuntimeWarning: PBNClient.{get,post}_page request for ... did not return a paged resource, maybe use PBNClient.{get,post} (without 'page') instead`. Produkcyjne wywołania
  (`search_publications`, `get_institution_publication_v2`,
  `get_institution_statements_of_single_publication`) pozostają bez
  zmian — to są paginowane endpointy PBN, więc `get_pages` /
  `post_pages` są poprawne; problem był tylko w mockach.

  Poprawione pliki testowe:

  - `src/pbn_api/tests/test_client_sync.py`
  - `src/pbn_api/tests/test_client_helpers.py`
  - `src/pbn_api/tests/test_bpp_admin_helpers.py`
  - `src/bpp/tests/test_views/test_api.py`

- Naprawiono `ValueError: Plugin already registered under a different name` przy zbieraniu testów — `fixtures.conftest` został usunięty
  z listy `pytest_plugins` w `src/conftest.py`. Plik `conftest.py`
  jest auto-rejestrowany przez pytest pod pełną ścieżką, więc
  równoległa rejestracja pod nazwą moduły powodowała kolizję.

- Naprawiono `fixture 'kierunek_studiow' not found` w testach
  `test_KierunekStudiowQueryObject` — fixture przeniesiony z
  `src/fixtures/conftest.py` do `src/fixtures/conftest_models.py`,
  który jest zarejestrowany w `pytest_plugins` i tym samym widoczny
  globalnie. Fixture w zwykłym `conftest.py` był dostępny tylko dla
  testów w podrzędnych katalogach.

- Naprawiono błąd testów VCR (`AttributeError: property '_get_version_string' of 'VCRHTTPResponse' object has no setter`)
  występujący po podniesieniu `vcrpy` do 8.1.1. W `conftest.py`
  usunięto workaround rejestrujący `version_string` jako
  read-only `property` — nowa wersja `vcrpy` ustawia ten atrybut
  natywnie w `VCRHTTPResponse.__init__`, a stary shim kolidował
  z tą inicjalizacją.

- Naprawiono zapis naive datetime do pól `DateTimeField` w kilku
  miejscach kodu produkcyjnego, które używały `datetime.now()`
  zamiast `django.utils.timezone.now()`. Przy `USE_TZ=True` Django
  wywoływało `RuntimeWarning: received a naive datetime while time zone support is active` i interpretowało wartość w lokalnej strefie
  czasowej — co przy zmianach DST mogło prowadzić do niespójności
  dat w bazie.

  Zasięg zmian:

  - `OptimizationRun.finished_at` — zapisywane w
    `ewaluacja_optymalizacja.tasks.optimization` oraz w komendach
    `solve_uczelnia` i `solve_evaluation`.
  - `remove_old_objects` (`bpp.util`) — filtr wieku plików
    używany m.in. przez `remove_old_oswiadczenia_export_files`
    i `remove_old_integrator_files`.
  - `TemplateAdmin.template_updated` — filtr rekordów do
    przebudowy cache opisu bibliograficznego.

- Podniesiono zależność `MOAI-iplweb` do 2.0.2. Nowa wersja forka
  zastępuje przestarzałe `pkg_resources` (`iter_entry_points`,
  `working_set`) przez standardowe `importlib.metadata` — eliminuje
  16 ostrzeżeń `DeprecationWarning: pkg_resources is deprecated as an API` pojawiających się przy uruchamianiu testów i zbieraniu pluginów
  OAI.

- Przeniesiono rejestrację generatorów `model_bakery` dla
  `ArrayField` i `SearchVectorField` z imperatywnego
  `setup_model_bakery()` do deklaratywnego
  `BAKER_CUSTOM_FIELDS_GEN` w `django_bpp.settings.base`. Dzięki
  temu generatory są znane od startu Django, niezależnie od kolejności
  ładowania plików `conftest.py` — eliminuje sporadyczne
  `TypeError: field search type <SearchVectorField> is not supported by baker` w testach uruchamianych bez załadowanego
  `src/fixtures/conftest.py`.

- Pytest nie emituje już ostrzeżeń `PytestAssertRewriteWarning: Module already imported so cannot be rewritten; fixtures.conftest_*`
  (85 wystąpień w poprzednim runie). Przywrócono deklarację
  `pytest_plugins = [...]` w top-level `src/conftest.py` — pytest
  rejestruje `fixtures.conftest_{models,publications,system,browser, disciplines}` jako pluginy z aplikowanym assert-rewritingiem
  przed ich pierwszym importem.

  Jednocześnie `fixtures/__init__.py` przestał eager-importować
  `conftest_*` — wcześniejsze `from .conftest_X import *`
  pociągało te moduły przez łańcuch
  `from fixtures.playwright_fixtures import ...` → `fixtures/ __init__.py` PRZED rejestracją jako plugin, co właśnie generowało
  ostrzeżenia.

  Stałe (`NORMAL_DJANGO_USER_LOGIN/PASSWORD`, `JEDNOSTKA_UCZELNI`,
  `JEDNOSTKA_PODRZEDNA`) przeniesione do nowego modułu
  `fixtures.const`, żeby `from fixtures import X` mogło je
  re-eksportować bez ściągania modułów-pluginów.

- Usunięto `RuntimeWarning: Model 'long_running.testreport' was already registered` w testach `long_running`. Testowy model
  `TestReport` został przeniesiony z inline'owej definicji we
  fixturze do `test_bpp.models` wraz z migracją, dzięki czemu
  model jest rejestrowany w `apps` tylko raz, a nie przy każdym
  wywołaniu fixture'a.

- Usunięto redundantne dekoratory `@pytest.mark.django_db` nałożone
  na fixtury w plikach `conftest.py`. Pytest 8 ostrzegał
  `PytestRemovedIn9Warning: Marks applied to fixtures have no effect`, a sam marker i tak nie miał efektu — dostęp do bazy
  danych w fixturach jest dziedziczony z testu wywołującego. W pytest 9
  stosowanie markerów na fixturach będzie błędem.

- Wyciszono `RemovedInDjango60Warning: The FORMS_URLFIELD_ASSUME_HTTPS transitional setting is deprecated` w konfiguracji pytest
  (`pytest.ini`). Ustawienie zostaje, bo jest intencjonalnym opt-in
  na domyślne zachowanie Django 6.0 — jego usunięcie w 5.x przywróci
  warningi z `forms.URLField` dla URL-i bez schematu. Filter do
  zdjęcia razem z samym ustawieniem podczas upgrade na Django 6.0.

- Wyrównano `class Meta: model = ...` w tabelach `django-tables2`
  do faktycznego typu wierszy w QuerySecie. Dotychczas wyświetlane były
  ostrzeżenia `UserWarning: Table data is of type <X> but <Y> is specified in Table.Meta.model`:

  - `RankingAutorowTable` — `model = Autor` → `model = Sumy`
    (dane pochodzą z `Nowe_Sumy_View` / `Sumy`, nie bezpośrednio
    z `Autor`).
  - `RaportSlotowUczelniaTable` — `model = Cache_Punktacja_Autora_Query` → `model = RaportSlotowUczelniaWiersz` (widok listy iteruje po rekordach
    `RaportSlotowUczelnia.raportslotowuczelniawiersz_set`).

  `Meta.model` w `django-tables2` służy tylko do introspekcji pól;
  poza zniknięciem samego ostrzeżenia zachowanie tabel nie uległo
  zmianie.

- Zamieniono zależność `django-dbtemplates` na utrzymywany przez IPLweb
  fork `django-dbtemplates-iplweb` (\>=4.3.2). Fork używa
  `importlib.metadata` zamiast przestarzałego `pkg_resources`, co
  likwiduje `DeprecationWarning: pkg_resources is deprecated as an API`
  podczas uruchamiania testów i serwera. Nazwa importu (`dbtemplates`)
  nie zmienia się — kod aplikacji nie wymaga modyfikacji.

- Zbumpowano `MOAI-iplweb` z `==2.0.0` do `>=2.0.1` (release
  2.0.1 zawiera fix `datetime.utcnow()` → `datetime.now(UTC)`).
  Zniknęły ostrzeżenia `DeprecationWarning` z `moai/oai.py`.

  Dodano dwa targetowane filtry w `pytest.ini` dla pozostałych
  zewnętrznych warningów, których nie mamy gdzie naprawić w bpp:

  - `oaipmh.server` (paczka `pyoai` 2.5.0) — wywołuje
    `datetime.utcnow()`; nie mamy forka, zgłoszenie upstream
    w toku.
  - `webtest.forms` (paczka `webtest` 3.0.7) — używa
    `bs4.findAll` zamiast `find_all`; nie mamy forka, zgłoszenie
    do `Pylons/webtest` w toku.

  Zmienione zależności tranzytywne (uv downgrade wymuszone przez
  moai-iplweb `sqlalchemy<2` i `setuptools<80`): `sqlalchemy 2.0.44 → 1.4.54`, `setuptools 80.9 → 79.0`.

- Zbumpowano `django-denorm-iplweb` z `>=1.10.1` do `>=1.10.2`.
  Release 1.10.2 dodaje `get_joining_fields()` do inline'owej
  klasy `JoinField` w `TriggerFilterQuery` (`denorm/ denorms.py`), dzięki czemu Django 6.0 już nie emituje
  `RemovedInDjango60Warning: The usage of get_joining_columns() in Join is deprecated`.

- `import_polon` zapisuje teraz pola `Autor_Dyscyplina.zatrudnienie_od`
  i `zatrudnienie_do` jako tz-aware `datetime`. Wcześniej
  `normalize_date()` zwracał naiwny `datetime` (z `dateutil.parser`),
  przez co Django przy `USE_TZ=True` emitowało `RuntimeWarning: received a naive datetime` i interpretowało wartość w lokalnej strefie
  czasowej, co przy DST mogło powodować niespójności.

- `long_running.util.wait_for_object` nie blokuje już workera
  `time.sleep`-em. W razie `DoesNotExist` woła
  `current_task.retry(countdown=1, max_retries=no_tries)` — celery
  planuje ponowne uruchomienie tego samego zadania za sekundę, a worker
  obsługuje w tym czasie inne zadania. Po wyczerpaniu prób celery
  podnosi oryginalny `DoesNotExist`. Zniknął też
  `DeprecationWarning` emitowany przy każdym wywołaniu.

  Kontrakt: funkcję wywołujemy wyłącznie z kontekstu zadania celery
  (`task.delay(...)`, `.apply_async(...)`, `.apply(...)`).
  Wywołanie funkcji-zadania wprost jako zwykłej funkcji
  (`task_func(pk)`) nie ustawia `current_task` i omija mechanizm
  retry. Testy, które wcześniej wołały `analyze_file` i
  `task_sprobuj_wyslac_do_pbn` bezpośrednio, zostały przerobione
  na wywołanie przez celery (`.delay(...).get()` albo
  `.apply(args=..., ...).get()` — `.apply()` potrzebne tam, gdzie
  test mockuje `task.apply_async` do weryfikacji re-schedulowania
  i wtedy `.delay()` trafiłoby w mock zamiast uruchomić body
  zadania).

### Dokumentacja

- Workflow `Docker - oficjalne obrazy`
  (`.github/workflows/build-docker-images.yml`) buduje i publikuje
  obrazy docker automatycznie tylko przy pushu na `master`. Dla
  branchy `feature/**`, `fix/**`, `hotfix/**` build odpala się
  tylko wtedy, gdy w root repo istnieje pusty plik flaga
  `.docker-build` — zmiana oszczędza Docker Cloud Build minuty
  zużywane przez każdy push na długie feature-branche. Ręczne
  uruchomienie niezależnie od flagi: `gh workflow run build-docker-images.yml --ref <branch>` (lub GUI GitHub Actions).

  Aby włączyć auto-build na branchu:

      touch .docker-build
      git add .docker-build && git commit -m "ci: enable docker auto-build"

  Aby wyłączyć:

      git rm .docker-build && git commit -m "ci: disable docker auto-build"

### Usprawnienie

- Migracja do Django 5.2 LTS. System korzysta teraz z Django w wersji
  5.2.x zamiast 4.2.x; 4.2 LTS wchodzi w fazę EOL w kwietniu 2026 i
  traci wsparcie bezpieczeństwa.

  W ramach migracji zaktualizowano pakiety zależne do wersji
  kompatybilnych z Django 5.2: `django-crispy-forms`, `django-mptt`,
  `django-tables2`, `django-taggit`, `django-filter`,
  `django-import-export` (z 3.x na 4.x), `django-grappelli` (z 3.x
  na 4.x), `django-fsm`, `django-reversion`, oraz `Unidecode`.

  Porzucone `django-htmlmin` (brak wydań od 2019 r.) zastąpione przez
  utrzymywane `django-minify-html` — minyfikator HTML oparty o
  rust-owy `minify-html`. Middleware jest aktywne tylko w środowisku
  produkcyjnym, tak jak dotychczas.

  Nie wymaga interwencji administratora — wszystkie zmiany są
  transparentne na poziomie interfejsu użytkownika i panelu admina.

## bpp 202604.1356 (2026-04-17)

### Usunięto

- Wydzielono budowanie obrazu `iplweb/bpp_dbserver` z tego
  repozytorium do osobnego projektu
  ([github.com/iplweb/bpp-dbserver](https://github.com/iplweb/bpp-dbserver)).
  Usunięty został katalog `docker/dbserver/` oraz target `dbserver`
  z `docker-bake.hcl`; `docker-compose.yml`, `docker-compose.test.yml`,
  workflowy GitHub Actions i konfiguracja testcontainers pullują teraz
  wersjonowany tag `iplweb/bpp_dbserver:psql-16.13` zamiast budować
  obraz lokalnie. Cel: niezależny release cycle obrazu bazy (bump
  Postgresa nie wymaga release'u BPP) i eliminacja tagu `:latest`
  po stronie konsumentów.

## bpp 202604.1355 (2026-04-17)

No significant changes.

## bpp 202604.1354 (2026-04-17)

No significant changes.

## bpp 202604.1353 (2026-04-17)

### Naprawione

- Naprawiono czyszczenie kontenerów tworzonych przez plugin
  `testcontainers_bpp`. Jawny cleanup w `pytest_unconfigure`
  bywał pomijany przy abrupt-exit procesu pytest (`sys.exit` z
  fixture, nieprzechwycony wyjątek), a Ryuk jako fallback również
  zawodził przy restarcie Docker Desktop, pozostawiając osierocone
  kontenery PostgreSQL / Redis / RabbitMQ. Dodano safety net przez
  `atexit`, który zatrzymuje kontenery przy każdym normalnym
  zakończeniu procesu pytest (szanuje `BPP_TESTCONTAINERS_REUSE`).

  Dodano też target `make clean-testcontainers`, który jednym
  poleceniem usuwa wszystkie kontenery oznaczone etykietą
  `org.testcontainers=true` oraz stałonazwane `bpp-tc-*` —
  ratunek gdy cleanup mimo wszystko padnie (np. `SIGKILL` na
  pytest albo restart demona Docker).

- Naprawiono kolizję nazw URL-i w panelu administracyjnym: trzy widoki
  "toż" (dla `Wydawnictwo_Ciagle`, `Wydawnictwo_Zwarte` oraz `Patent`)
  były zarejestrowane pod tą samą nazwą `admin_bpp_wydawnictwo_ciagle_toz`,
  przez co `reverse()` zawsze zwracał adres widoku patentu. Nazwy zostały
  rozdzielone na `admin_bpp_wydawnictwo_ciagle_toz`,
  `admin_bpp_wydawnictwo_zwarte_toz` i `admin_bpp_patent_toz`, oraz
  dodano test regresyjny.

- Uporządkowano konfigurację DevOps: usunięto martwy hook
  `pre-commit-circleci` (projekt używa GitHub Actions), skrócono
  `start_period` healthchecka serwisu `appserver` z 1800s do 120s,
  dodano raportujący (non-blocking) skan obrazów Docker przez Trivy
  w workflow `build-docker-images.yml` oraz zastąpiono
  `filterwarnings = ignore` w `pytest.ini` trybem `default`
  z wąskimi wyjątkami dla znanego szumu z bibliotek zewnętrznych,
  tak aby realne ostrzeżenia (np. `USE_L10N` z Django) były widoczne.

- Usunięto nadpisanie `SESSION_COOKIE_SECURE` i `CSRF_COOKIE_SECURE`
  w `production.py`, które wyłączało bezpieczne flagi ciasteczek sesji
  i CSRF. Wartości z `base.py` (`True`) są teraz poprawnie dziedziczone
  — ciasteczka są wysyłane wyłącznie przez HTTPS. Rozpoznawanie połączeń
  szyfrowanych za nginx-em działa dzięki już ustawionemu
  `SECURE_PROXY_SSL_HEADER`.

- Zoptymalizowano widok listy lat publikacji (`/lata/`) — zamiast
  wykonywać osobne zapytanie `COUNT` dla każdego rocznika, widok
  pobiera liczby publikacji jednym zapytaniem `GROUP BY`. Na
  uczelniach z szerokim zakresem lat publikacji strona ładuje się
  wyraźnie szybciej.

### Usprawnienie

- Dodano testy jednostkowe dla aplikacji `django_pg_baseline`
  pokrywające ładowanie konfiguracji, obliczanie świeżości migracji,
  generowanie metadanych, monkey-patch tworzenia bazy testowej,
  regenerację dumpu oraz komendy zarządzające (`baseline_check`,
  `baseline_info`, `baseline_load`, `baseline_rebuild`).

- Logika szybkiego bootstrapu bazy testowej z `pg_dump` (dotychczas
  rozproszona po `baseline/`, `src/conftest.py`, `Makefile`,
  `docker-compose.baseline.yml` i entrypoincie kontenera) została
  wyodrębniona do reusable Django app `django_pg_baseline` w
  `src/django_pg_baseline/`.

  Pakiet udostępnia cztery komendy zarządzania: `baseline_rebuild`
  (regeneruje dump przez `testcontainers`, bez potrzeby oddzielnego
  `docker-compose.baseline.yml`), `baseline_load` (ładuje dump do
  wskazanej bazy, no-op gdy baza nie jest pusta), `baseline_check`
  (gate CI sprawdzający deltę migracji) oraz `baseline_info`
  (czytelny raport o stanie baseline).

  Monkey-patch na `_create_test_db`, wcześniej wklejony inline w
  `src/conftest.py`, jest teraz instalowany automatycznie z
  `AppConfig.ready()` gdy pakiet jest w `INSTALLED_APPS`.

  Katalog z dumpem został przeniesiony z `baseline/` do
  `src/baseline-sql/` — `baseline.sql` i `baseline.meta.json`
  dalej żyją w repo, ale jako wyraźny data sidecar obok kodu pakietu.
  Konfiguracja w `settings.PG_BASELINE` została skrócona z ~25 linii
  do kilku kluczy; defaulty (lista argumentów `pg_dump`, zamrażane
  kolumny timestampów, alias bazy, próg freshness) żyją teraz w samym
  pakiecie, a projekt-konsument ustawia tylko `BASELINE_DIR` plus
  ewentualne nadpisania.

  Zależność `testcontainers[postgres]` jest opcjonalna
  (`uv sync --extra baseline-rebuild`) — wymagana tylko dla
  `baseline_rebuild`, pozostałe komendy jej nie potrzebują.

- Zmienna `DJANGO_SETTINGS_MODULE` została przeniesiona z sekcji
  `environment:` kontenerów (`appserver`, `celerybeat`,
  `workerserver-*`, `denorm-queue`) do plików `.env` / `.env.docker`
  / `.env.example`. Devowy docker-compose konsekwentnie używa ustawień
  `django_bpp.settings.local`; serwis `authserver` pozostaje bez
  zmian (korzysta z własnego modułu `django_bpp.settings.auth_server`).

### Usunięto

- Usunięto dev-only serwis `webserver` (nginx) z `docker-compose.yml`
  oraz katalog `docker/webserver/`. Produkcyjny nginx żyje w osobnym
  repozytorium `bpp-deploy` (`defaults/webserver/`) i znacząco
  różni się od dotychczasowej wersji lokalnej (HTTP/3 QUIC, nagłówki
  bezpieczeństwa, resolver Dockera, `/healthz`). Trzymanie dwóch
  rozjechanych kopii w dwóch repo powodowało dryf konfiguracji
  i fałszywe poczucie testowania prod-ready stacka lokalnie.

  Lokalny development używa `runserver` razem z infrastrukturą
  podnoszoną przez `docker compose up db redis rabbitmq`, więc
  nginx przed appserverem był nadmiarowy. Jeśli potrzebujesz
  przetestować pełny stack za nginxem zgodny z produkcją, użyj
  `bpp-deploy`.

- Usunięto mechanizm automatycznych offsetów portów per-worktree: skrypt
  `bin/prepare-worktree.sh`, targety `make new-worktree` /
  `make clean-worktree` oraz sekcję „Docker exposed ports (with worktree
  offset)” w `.env.example`. Równoległa izolacja testów jest realizowana
  przez `testcontainers_bpp` (losowe porty), więc dev-stack może
  spokojnie jeździć na jednej kopii usług na maszynę na domyślnych
  portach (`5432` / `6379` / `5672` / `8000` …).

## bpp 202604.1352 (2026-04-08)

No significant changes.

## bpp 202603.1351 (2026-03-03)

### Naprawione

- Przywrócono brakujący przycisk "Zmień hasło" na stronie zmiany hasła. (password-change-submit)

### Usprawnienie

- Przycisk "Tamże" w wydawnictwie zwartym kopiuje teraz również pola
  "Wydawnictwo nadrzędne" oraz "Wydawnictwo nadrzędne w PBN". (tamze-wydawnictwo-nadrzedne)

## bpp 202602.1349 (2026-02-03)

No significant changes.

## bpp 202602.1347 (2026-02-03)

No significant changes.

## bpp 202602.1346 (2026-02-03)

No significant changes.

## bpp 202602.1345 (2026-02-03)

No significant changes.

## bpp 202602.1344 (2026-02-02)

### Usprawnienie

- Dodano możliwość konfiguracji marginesów wydruku przez panel administracyjny
  (Ustawienia → Wydruk). Nowe opcje: WYDRUK_MARGINES_GORA, WYDRUK_MARGINES_DOL,
  WYDRUK_MARGINES_LEWO, WYDRUK_MARGINES_PRAWO. Domyślna wartość: 2cm.
  Naprawiono również błąd powodujący wyświetlanie uciętej linii na górze
  wydrukowanych stron (ukryto element skip-link w widoku wydruku). (konfigurowalne-marginesy-wydruku)

## bpp 202602.1343 (2026-02-02)

No significant changes.

## bpp 202601.1342 (2026-01-28)

No significant changes.

## bpp 202601.1341 (2026-01-28)

### Naprawione

- Naprawiono błąd podwójnego potwierdzenia w modułach ewaluacja_optymalizacja,
  multiseek oraz import_dyscyplin. Kliknięcie przycisków z atrybutem
  `data-confirm` wyświetlało dwa okna dialogowe potwierdzenia. Przyczyną były
  zduplikowane handlery - globalny w `event-handlers.js` i lokalne w szablonach.
  Usunięto duplikaty z szablonów, pozostawiając obsługę w globalnym handlerze. (double-confirm-fix)
- Naprawiono błąd importu książek z PBN, gdzie redaktorzy (EDITOR) byli importowani
  jako autorzy gdy brakowało danych afiliacji. Dodano komendę
  `fix_pbn_import_oswiadczen_ksiazki` do naprawy istniejących rekordów. (fix_pbn_editor_import)

### Usprawnienie

- Podczas importu oświadczeń z PBN, pole `data_oswiadczenia` na rekordach autorów publikacji jest teraz automatycznie ustawiane na podstawie pola `statedTimestamp` z oświadczenia PBN. (data_oswiadczenia_import)
- Dodano nowy moduł Deduplikator Publikacji umożliwiający automatyczne wykrywanie potencjalnych duplikatów publikacji w bazie danych. Funkcje modułu obejmują: skanowanie publikacji w zadanym zakresie lat, wykrywanie duplikatów na podstawie DOI, WWW, ISBN, źródła i podobieństwa tytułów, prezentację wyników z oceną podobieństwa oraz możliwość oznaczania rekordów jako duplikaty lub nie-duplikaty. (deduplikator_publikacji)
- Ulepszono metodę wyszukiwania autora przy integracji oświadczeń z PBN. Teraz oprócz wyszukiwania po pbn_uid_id, system próbuje również znaleźć autora po ORCID, a następnie po imieniu i nazwisku (case-insensitive). Dzięki temu autorzy bez przypisanego pbn_uid_id będą poprawnie dopasowywani podczas importu dyscyplin z oświadczeń PBN. (get_bpp_autor_fallback)
- Komparator PBN: połączono widoki rozbieżności dyscyplin i brakujących autorów w jedną stronę "Problemy PBN". Nowa tabela wyświetla wszystkie typy problemów z kolorowymi etykietami: różne dyscypliny (niebieski), brak autora w BPP (czerwony), brak powiązania (pomarańczowy), brak publikacji (szary). Dodano pogrupowane filtry i rozbudowane statystyki dla każdego typu problemu. Na stronach szczegółów dodano BPP ID dla autorów i publikacji. (komparator_pbn_udzialy_unified_view)
- Komenda `pbn_import` zawiera teraz krok "Konfiguracja jednostek" w menu interaktywnym oraz flagę `--disable-institutions` dla trybu batch. (pbn_import_institutions)

## bpp 202601.1340 (2026-01-23)

No significant changes.

## bpp 202601.1339 (2026-01-22)

No significant changes.

## bpp 202601.1338 (2026-01-22)

### Naprawione

- Naprawiono filtr "dyscyplina nieprzypisana" w przeglądarce ewaluacji. Filtr
  teraz prawidłowo znajduje tylko publikacje autorów dwudyscyplinowców, którzy
  mieli możliwość użycia dyscypliny X, ale przypisali dyscyplinę Y. Wcześniej
  filtr zwracał wszystkie publikacje autorów z daną dyscypliną, niezależnie od
  tego czy była ona przypisana do publikacji i czy autor był dwudyscyplinowcem. (filtr-dyscyplina-nieprzypisana)
- usunięto techniczne odniesienia do nazwy "Celery" z interfejsu użytkownika;
  użytkownik końcowy nie powinien widzieć szczegółów implementacyjnych systemu kolejkowania zadań (remove-celery-ui-references)

### Usprawnienie

- Zoptymalizowano czas startu serwera aplikacji. Migracje bazy danych wykonywane są synchronicznie,
  natomiast zadania collectstatic, compress i generate_500_page uruchamiane są w tle równolegle
  ze startem serwera uvicorn. Skraca to czas do dostępności serwera o ~15-90 sekund. (appserver-startup-optimization)
- Przeglądarka ewaluacji: dodano nowy filtr "Dyscyplina nieprzypisana", który pozwala wyszukiwać publikacje autorów posiadających daną dyscyplinę (główną lub subdyscyplinę) w swoim profilu, niezależnie od tego jaką dyscyplinę mają przypisaną do konkretnej publikacji. Zmieniono również układ panelu filtrów na 2 wiersze po 3 elementy dla lepszej czytelności. (dyscyplina-nieprzypisana-filter)
- Uproszczono kryteria doboru publikacji do wysyłki oświadczeń PBN. Publikacje są teraz
  wybierane tylko na podstawie roku wydania i obecności PBN UID, bez dodatkowych wymagań
  dotyczących autorów (dyscyplina, zatrudnienie, afiliacja, jednostka). Dzięki temu możliwe
  jest "wyczyszczenie" błędnie wysłanych oświadczeń - gdy autor miał przypisaną dyscyplinę,
  a następnie została ona usunięta, system nadal podejmie ponowną wysyłkę tej publikacji
  w celu usunięcia starych oświadczeń z PBN. (simplify-pbn-publication-criteria)

## bpp 202601.1337 (2026-01-22)

### Naprawione

- Naprawiono błąd AttributeError w imporcie POLON gdy pole rodzaj_autora
  w rekordzie Autor_Dyscyplina było puste. (import_polon_rodzaj_autora_none)
- Naprawiono problem z drukowaniem tabel z wyszukiwarki multiseek w przeglądarce
  Edge (formaty "Tabela" oraz "tabela z punktacją wewnętrzną"). Przyczyną był
  atrybut CSS `overflow: hidden`, który powodował ukrycie zawartości podczas
  drukowania w starszych wersjach Edge. (multiseek-table-print-edge)

### Usprawnienie

- Dodano raportowanie błędów do Rollbar w module importu danych z POLON.
  Błędy podczas wczytywania plików Excel/CSV są teraz automatycznie
  zgłaszane do systemu monitoringu wraz z kontekstem operacji. (rollbar-import-polon)

## bpp 202601.1336 (2026-01-21)

### Naprawione

- Naprawiono błąd IntegrityError przy edycji zgłoszenia publikacji - pole przyczyna_zwrotu było ustawiane na None zamiast pusty ciąg znaków. (przyczyna_zwrotu_fix)

## bpp 202601.1335 (2026-01-19)

### Naprawione

- Naprawiono błąd "NOT NULL constraint" dla pola `error_traceback` w tabeli
  `pbn_import_importsession`, który występował podczas automatycznego anulowania
  utraconej sesji importu PBN. Metoda `auto_cancel_if_lost()` używa teraz
  `mark_failed()` zamiast ręcznego ustawiania pól, co zapewnia poprawne
  wypełnienie wszystkich wymaganych pól (w tym `error_traceback` i `completed_at`). (auto-cancel-null-traceback)
- Naprawiono błąd naruszenia klucza obcego podczas importu publikacji instytucji z PBN. Funkcja <span class="title-ref">zapisz_publikacje_instytucji</span> nie sprawdzała istnienia rekordów Scientist i Institution przed utworzeniem PublikacjaInstytucji, co powodowało IntegrityError gdy osoba lub instytucja nie istniała lokalnie w bazie danych. (fix-fk-publikacja-instytucji)

### Usprawnienie

- Moduł importu oświadczeń (StatementImporter) teraz prawidłowo zapisuje nieścisłości wykryte podczas integracji oświadczeń do bazy danych (model ImportInconsistency). Wcześniej nieścisłości były jedynie wypisywane na konsolę i tracone. (statement_import_inconsistency)

## bpp 202601.1334 (2026-01-18)

No significant changes.

## bpp 202601.1333 (2026-01-18)

No significant changes.

## bpp 202601.1332 (2026-01-18)

No significant changes.

## bpp 202601.1331 (2026-01-18)

No significant changes.

## bpp 202601.1330 (2026-01-16)

No significant changes.

## bpp 202601.1329 (2026-01-16)

No significant changes.

## bpp 202601.1328 (2026-01-16)

No significant changes.

## bpp 202601.1327 (2026-01-15)

No significant changes.

## bpp 202601.1326 (2026-01-15)

No significant changes.

## bpp 202601.1325 (2026-01-14)

No significant changes.

## bpp 202601.1324 (2026-01-14)

No significant changes.

## bpp 202601.1323 (2026-01-14)

No significant changes.

## bpp 202601.1322 (2026-01-14)

No significant changes.

## bpp 202601.1321 (2026-01-14)

No significant changes.

## bpp 202601.1320 (2026-01-14)

No significant changes.

## bpp 202601.1319 (2026-01-14)

No significant changes.

## bpp 202601.1318 (2026-01-14)

No significant changes.

## bpp 202601.1317 (2026-01-14)

No significant changes.

## bpp 202601.1316 (2026-01-14)

No significant changes.

## bpp 202601.1315 (2026-01-14)

No significant changes.

## bpp 202601.1314 (2026-01-13)

No significant changes.

## bpp 202601.1313 (2026-01-13)

### Usprawnienie

- Dodano możliwość zmiany ustawień technicznych systemu w czasie działania
  przez panel administracyjny (django-constance). Nowy link "Ustawienia systemu"
  w menu "Administracja" dostępny wyłącznie dla superużytkowników. Początkowe
  ustawienia: punktacja wewnętrzna, oświadczenie KEN, struktura wydziałowa,
  integracja z Google Analytics. Dodano również możliwość globalnego wyłączenia
  pól punktacji (Index Copernicus, SNIP) - wyłączone pola znikają zarówno z
  modelu Uczelnia jak i z formularzy edycji publikacji. (constance)
- Dodano pola ewaluacji PBN/SEDN dla wydawnictw ciągłych i zwartych. Nowe pola
  pozwalają oznaczyć publikacje jako powstałe w ramach projektów FNP, NCN, NPRH
  lub UE, oraz jako indeksowane w czasopismach, artykuły recenzyjne lub edycje
  naukowe. Pola tłumaczeń i konferencji WoS są obliczane automatycznie podczas
  eksportu. Detekcja języka polskiego obsługuje różne warianty skrótów: pol, pl,
  POL, PL, pol., pl., POL., PL. itp. (pbn-evaluation-fields)

## bpp 202601.1312 (2026-01-12)

### Usprawnienie

- Dodano endpoint autoryzacyjny <span class="title-ref">/\_\_external_auth/is_superuser/</span> dla superużytkowników oraz konfigurację nginx proxy dla zewnętrznych usług monitoringu (Grafana, Dozzle, Beszel) z uwierzytelnianiem SSO przez BPP. (external-auth)

## bpp 202601.1311 (2026-01-06)

No significant changes.

## bpp 202601.1310 (2026-01-06)

No significant changes.

## bpp 202601.1309 (2026-01-06)

No significant changes.

## bpp 202601.1308 (2026-01-06)

No significant changes.

## bpp 202601.1307 (2026-01-06)

### Usprawnienie

- Dodano nowy widok "Przegladarka ewaluacji" umozliwiajacy przegladanie wszystkich publikacji z raportowanych dyscyplin. Widok wyswietla pozioma tabele z punktacja dyscyplin, filtrowanie po roku, tytule, dyscyplinie i nazwisku autora, oraz pozwala na przypinanie/odpinanie dyscyplin i zamiane dyscypliny na druga dla autorow dwudyscyplinowych. (przegladarka-ewaluacji)
- Optymalizacja odpinania slotów pomija teraz prace jednoautorskie - nie ma sensu ich odpinać, bo nie ma alternatywnego autora do przypisania slotu. (unpinning-skip-single-author)
- Dodano funkcję analizy możliwości zamiany dyscyplin w module optymalizacji ewaluacji. Funkcja wyszukuje publikacje wieloautorskie, gdzie zamiana dyscypliny autora (główna \<-\> subdyscyplina) zwiększa całkowitą punktację za publikację. Analiza wykorzystuje równoległe przetwarzanie z Celery chord dla przyspieszenia obliczeń (2.5-6x szybciej). (zamiana-dyscyplin)

## bpp 202601.1306 (2026-01-04)

### Usprawnienie

- Dodano bonus +1 slot dla autorów z dwoma dyscyplinami, gdy jedna z nich jest nieraportowana. Bonus jest doliczany po obliczeniu średniej liczby N, więc nie wpływa na wartość liczby N dla uczelni. (bonus-nieraportowana)
- Kolejka eksportu PBN: dodano nowy status "Wykluczone" dla publikacji, które z przyczyn projektowych nie mogą być eksportowane (nieobsługiwany charakter formalny, brak mapowania PBN dla typu, wyłączony eksport prac bez punktów). Status ten odróżnia świadome wykluczenia od prawdziwych błędów - wyświetlany jest szarą ikoną i nie pozwala na ponowną wysyłkę. (wykluczone-status)

## bpp 202512.1305 (2025-12-29)

No significant changes.

## bpp 202512.1304 (2025-12-29)

### Usprawnienie

- Ulepszono obsługę błędów w funkcji wyslij_informacje_o_platnosciach: dodano sprawdzanie wartości zwracanej przez upload_publication_fee (success=True), re-raise dla nieobsłużonych HttpException oraz NeedsPBNAuthorisationException. Komunikaty błędów wyświetlają się teraz czytelnie nad paskiem postępu (tqdm.write). (pbn_integrator_sync)
- Dodano dwa nowe raporty XLSX w module optymalizacji ewaluacji: "Raport SEDN \#1" (szczegółowy per-autor) oraz "Raport SEDN \#2" (zagregowany per-publikacja). Raporty zawierają dane o publikacjach z lat 2022-2025 wraz z informacją o wskazaniu przez algorytm optymalizacji. Przycisk "Pobierz wszystkie XLS (ZIP)" przeniesiono do nowej, trzeciej linii przycisków. (sedn-reports)

## bpp 202512.1303 (2025-12-23)

No significant changes.

## bpp 202512.1302 (2025-12-22)

No significant changes.

## bpp 202512.1301 (2025-12-22)

No significant changes.

## bpp 202512.1300 (2025-12-22)

No significant changes.

## bpp 202512.1299 (2025-12-22)

No significant changes.

## bpp 202512.1298 (2025-12-22)

No significant changes.

## bpp 202512.1297 (2025-12-22)

No significant changes.

## bpp 202512.1296 (2025-12-17)

No significant changes.

## bpp 202512.1295 (2025-12-17)

No significant changes.

## bpp 202512.1294 (2025-12-17)

No significant changes.

## bpp 202512.1293 (2025-12-17)

No significant changes.

## bpp 202512.1292 (2025-12-15)

### Usprawnienie

- Aktualizacja aplikacji do analizy rozbieżności Impact Factor - usunięto nieużywaną funkcjonalność wysyłki do PBN. (rozbieznosci_if_update)
- Nowa aplikacja do analizy rozbieżności punktów MNiSW pomiędzy rekordami a źródłami. (rozbieznosci_pk)
- Nowa aplikacja do wydruku oświadczeń pracowników. (wydruki_oswiadczen)

## bpp 202512.1291 (2025-12-03)

No significant changes.

## bpp 202512.1290 (2025-12-03)

### Usprawnienie

- Deduplikator autorów: rozbudowa przycisków scalania - dodano opcje "Scal + ustaw dyscyplinę" i "Scal + ustaw subdyscyplinę" dla automatycznego przypisywania dyscyplin do prac bez dyscypliny. Dodano przyciski "Pokaż wyd. ciągłe" i "Pokaż wyd. zwarte" otwierające moduł redagowania z filtrem DjangoQL. Poprawiono wykrywanie zamiany imienia z nazwiskiem (teraz obie strony muszą się zgadzać). Zmieniono kolor przycisku "Nie są duplikatami" na czerwony. (deduplikator-przyciski)
- Możliwość ręcznego wpisania sankcji dla każdej z dyscyplin w module Liczba N. Sankcje zmniejszają limit slotów (3N - sankcje) używany w optymalizacji ewaluacji. (sankcje)

## bpp 202512.1289 (2025-12-03)

No significant changes.

## bpp 202511.1288 (2025-11-30)

### Usprawnienie

- Dodano możliwość anulowania długo trwających zadań w module optymalizacji ewaluacji. Przyciski anulowania są dostępne na stronach statusu zadań optymalizacji z odpinaniem oraz analizy możliwości odpinania. (anulowanie-zadan-optymalizacji)
- Plik ZIP z wynikami optymalizacji bulk jest teraz cache'owany w bazie danych, co przyspiesza ponowne pobieranie wyników bez konieczności regenerowania pliku. (cache-zip-optymalizacji)
- Poprawiono obsługę wygaśnięcia sesji podczas żądań HTMX - zamiast wstrzykiwania strony logowania w miejsce elementu, użytkownik jest teraz przekierowywany na stronę logowania z zachowaniem pierwotnego adresu URL. (htmx-login-redirect)
- Rozszerzono moduł optymalizacji ewaluacji o widok szczegółów prac autora z możliwością eksportu do XLSX: prace nazbierane, prace nienazbierane, prace odpięte, wszystkie prace. Dodano również eksport ZIP ze wszystkimi dyscyplinami. (prace-autora-eksporty)
- Refaktoryzacja wewnętrzna: rozbito duże pliki na mniejsze moduły tematyczne w aplikacjach ewaluacja_optymalizacja, ewaluacja_metryki, pbn_api, pbn_integrator i bpp. Poprawa czytelności i łatwości utrzymania kodu. (refaktoryzacja-modulow)
- Ulepszono wyświetlanie statusów długo działających zadań w module optymalizacji ewaluacji. Dodano automatyczne odświeżanie stanu co 5 sekund, wyraźne komunikaty o etapach przetwarzania oraz globalne śledzenie stanu zadań analizy odpinania. (statusy-zadan-optymalizacji)

## bpp 202511.1285 (2025-11-27)

No significant changes.

## bpp 202511.1284 (2025-11-27)

No significant changes.

## bpp 202511.1283 (2025-11-25)

No significant changes.

## bpp 202511.1282 (2025-11-24)

No significant changes.

## bpp 202511.1280 (2025-11-13)

No significant changes.

## bpp 202511.1279 (2025-11-13)

No significant changes.

## bpp 202511.1278 (2025-11-13)

No significant changes.

## bpp 202511.1277 (2025-11-13)

No significant changes.

## bpp 202511.1276 (2025-11-13)

No significant changes.

## bpp 202511.1275 (2025-11-13)

### Naprawione

- Uszczelnienie warunków uczelni w module optymalizacji ewaluacji (ewaluacja-optymalizacja-warunki)
- Poprawiono liczenie liczby N dla uczelni - usunięto błąd prowadzący do niedokładności w przypadku wielu autorów z mniej niż całym etatem (liczba-n-czesc-etatu)

### Usprawnienie

- Dodano funkcję przemapowania publikacji z jednego źródła do drugiego. Funkcja dostępna dla administratorów na stronie źródła, umożliwia przeniesienie wszystkich publikacji do innego źródła z zachowaniem historii i możliwością cofnięcia operacji. (przemapuj-zrodlo)
- Zmieniono tekst przycisku na stronie głównej: "Dodaj ją do bazy" → "Zgłoś ją do bazy!" dla lepszej komunikacji procesu zgłaszania publikacji (przycisk-zglos-publikacje)
- Przejście na RabbitMQ jako broker komunikatów dla zadań Celery (rabbitmq-broker)

## bpp 202510.1274 (2025-10-22)

No significant changes.

## bpp 202510.1273 (2025-10-22)

No significant changes.

## bpp 202510.1272 (2025-10-21)

No significant changes.

## bpp 202510.1271 (2025-10-21)

### Naprawione

- Poprawiono błąd w module optymalizacji ewaluacji, gdzie komunikat o zakończeniu zadania wyświetlał się przedwcześnie, zanim wszystkie dane zostały zapisane do bazy danych. Teraz system czeka na rzeczywiste zakończenie wszystkich procesów i zapisanie wszystkich wyników przed wyświetleniem komunikatu o sukcesie. (optymalizacja-completion-fix)
- Poprawiono błąd w module optymalizacji ewaluacji dla funkcji "Optymalizuj, odpinając sloty", gdzie komunikat o zakończeniu zadania wyświetlał się przedwcześnie, zanim wszystkie procesy optymalizacji poszczególnych dyscyplin zakończyły się i zapisały dane do bazy. System teraz prawidłowo czeka na zakończenie wszystkich procesów Celery, weryfikuje zapisanie danych do bazy i wyświetla stan "finalizowania" przed pokazaniem komunikatu o sukcesie. (optymalizacja-unpin-completion-fix)
- Zmieniono sposób monitorowania postępu przeliczania optymalizacji w funkcji "Optymalizuj, odpinając sloty". System teraz nie używa zadań Celery do śledzenia postępu, tylko bezpośrednio monitoruje bazę danych. Przed rozpoczęciem przeliczania usuwa wszystkie istniejące OptimizationRun dla uczelni, następnie uruchamia zadania optymalizacji i wyświetla postęp jako procent ukończonych dyscyplin względem wszystkich raportowanych dyscyplin uczelni. (optymalizacja-unpin-no-celery-tracking)
- Naprawiono przedwczesne pokazywanie komunikatu "zadanie zakończone" w funkcji "Optymalizuj, odpinając sloty":
  - Naprawiono status "Zakończono" pokazujący się od razu po wejściu na stronę statusu zadania. Status teraz zawsze pokazuje "W trakcie" dopóki <span class="title-ref">task.ready() == False</span>, bez względu na stan bazy danych (która może zawierać stare rekordy z poprzedniego uruchomienia przed ich skasowaniem przez zadanie Celery).
  - System teraz czeka aż zadanie Celery faktycznie zakończy się (<span class="title-ref">task.ready() == True</span>) zanim pokaże komunikat o sukcesie w sekcji postępu, zamiast wyświetlać sukces gdy <span class="title-ref">completed_count == discipline_count == 0</span> na samym początku procesu. (optymalizacja-unpin-premature-success)
- Poprawiono wyświetlanie postępu w funkcji "Optymalizuj, odpinając sloty":
  - Faza denormalizacji teraz pokazuje liczbę rekordów do przeliczenia zamiast ogólnego komunikatu "Sprawdzanie kolejki przeliczania"
  - Procent postępu w pasku jest teraz zaokrąglony do liczby całkowitej (zamiast wielu miejsc po przecinku)
  - Po zakończeniu zadania system teraz poprawnie przekierowuje do strony głównej z komunikatem o sukcesie zamiast wyświetlać stronę z "zadaniem w trakcie wykonywania"
  - Monitorowanie postępu odbywa się przez bazę danych (dla fazy optymalizacji) i task.info (dla fazy denormalizacji) (optymalizacja-unpin-progress-fix)

### Usprawnienie

- Zrównoleglono obliczanie metryk ewaluacyjnych - teraz każdy autor-dyscyplina jest przetwarzany jako osobny task Celery, co pozwala wykorzystać wiele workerów jednocześnie i znacznie przyspieszyć generowanie metryk (3-7x szybciej przy 4-8 workerach). Postęp jest aktualizowany w czasie rzeczywistym - każdy zakończony task atomowo zwiększa licznik przetworzonych pozycji w bazie danych (metryki-parallel)
- W module optymalizacji publikacji dodano możliwość szybkiej zmiany dyscypliny autora bezpośrednio z interfejsu optymalizacji. Dla autorów posiadających dwie dyscypliny (dyscyplina_naukowa i subdyscyplina_naukowa) wyświetlany jest przycisk "Zmień dyscyplinę na: \[nazwa dyscypliny\] (\[kod\])" umożliwiający natychmiastową zmianę. Alternatywne dyscypliny niezgodne z dyscyplinami źródła publikacji są oznaczone przekreśleniem dla łatwiejszej identyfikacji potencjalnych problemów. Po zmianie dyscypliny następuje automatyczne przeliczenie punktacji, slotów oraz metryk ewaluacyjnych dla wszystkich autorów publikacji (optymalizuj-publikacje-zmiana-dyscypliny)
- Kolejka eksportu PBN: dodano możliwość pobierania i kopiowania wysłanych danych JSON bezpośrednio z widoku szczegółów kolejki. Dla błędnych eksportów dostępne są narzędzia diagnostyczne: automatyczne generowanie e-maila do helpdesku PBN oraz tworzenie promptu dla AI zgodnego z dokumentacją API PBN (<https://pbn.nauka.gov.pl/api/>) (pbn-export-queue-json-download)
- W module optymalizacji ewaluacji zmieniono nazwę tabeli "Ostatnie optymalizacje" na "Ostatnie kalkulacje".
  Dodano przycisk "Resetuj przypięcia" w wierszu RAZEM, który resetuje przypięcia dla wszystkich rekordów
  z lat 2022-2025, gdzie autor ma dyscyplinę, jest zatrudniony i afiliuje. Operacja działa asynchronicznie
  przez zadanie Celery, tworzy snapshot przed zmianami i automatycznie przelicza punktację. (reset-all-pins)
- Panel przypięć dyscyplin w module optymalizacji ewaluacji - możliwość podglądu statystyk przypięć/odpięć dla lat 2022-2025 oraz resetowania przypięć dla każdej dyscypliny osobno (z automatycznym tworzeniem snapshotu). (reset-discipline-pins)

## bpp 202510.1270 (2025-10-19)

### Naprawione

- Poprawiono generowanie linków w wykresach na panelu administracyjnym - kliknięcie na wykres charakteru formalnego teraz poprawnie przekierowuje do listy rekordów z filtrem `?charakter_formalny__id__exact=ID` zamiast nieprawidłowego `?charakter_formalny=ID` (admin-dashboard-charakter-filter-fix)

### Usprawnienie

- Dodano DynamicAdminFilterMixin do 24 klas administracyjnych posiadających 2 lub więcej filtrów w list_filter, co znacząco poprawia wydajność i użyteczność filtrowania w panelu administracyjnym Django dla dużych zbiorów danych. Zmiany dotyczą następujących modułów: deduplikator_autorow, rozbieznosci_dyscyplin, bpp (Autor_Dyscyplina, Wydawnictwo_Autor_Base, BppMultiseekVisibility, Wydawca), zglos_publikacje, ewaluacja_metryki, przemapuj_prace_autora, ewaluacja_liczba_n, dynamic_columns, admin_dashboard, django_countdown, importer_autorow_pbn, pbn_import, pbn_downloader_app oraz pbn_api. (dynamic-admin-filter-mixin)
- Dodano możliwość warunkowego włączania liczników w filtrach panelu administracyjnego. Liczniki wyświetlają się tylko gdy zarówno ustawienie `settings.DYNAMIC_FILTER_COUNTS_ENABLE` jak i atrybut `dynamic_filter_counts_enable` klasy admina są ustawione na `True`. Ustawienie globalne ma priorytet. Gdy liczniki są wyłączone, nie wyświetlają się placeholdery `(…)` ani nie są wykonywane żądania HTMx do pobierania liczników. (dynamic-filter-counts-conditional)
- PBN API: dodano automatyczne logowanie niepożądanych odpowiedzi z serwera PBN. System zapisuje w bazie danych sytuacje, gdy serwer PBN zmienia UID publikacji która już posiadała PBN UID, lub gdy odpowiada numerem UID który już istnieje w bazie danych. Wszystkie zarejestrowane zdarzenia są dostępne w panelu administracyjnym w menu "PBN API" -\> "Niepożądane odpowiedzi PBN", gdzie można przeglądać szczegóły każdego zdarzenia (wysłane dane JSON, odpowiedź serwera, użytkownik, czas wystąpienia) (pbn-niepozadane-odpowiedzi)
- Ulepszone wyszukiwanie w rekordach powiązanych na stronie szczegółów publikacji: pole wyszukiwania pojawia się tylko gdy jest więcej niż 2 rekordy powiązane, przepisano funkcjonalność JavaScript na prostszy i bardziej niezawodny mechanizm wykorzystujący zapisane dane w atrybucie data-records zamiast manipulacji DOM, dodano podświetlanie znalezionych fraz. Przeniesiono sekcję "Informacje dodatkowe" poza układ dwukolumnowy, dzięki czemu zajmuje ona teraz pełną szerokość ekranu dla lepszej czytelności. (wyszukiwanie-rekordow-powiazanych)

## bpp 202510.1269 (2025-10-19)

No significant changes.

## bpp 202510.1268 (2025-10-19)

No significant changes.

## bpp 202510.1267 (2025-10-19)

No significant changes.

## bpp 202510.1266 (2025-10-19)

### Naprawione

- Naprawiono błąd Internal Server Error przy próbie użycia akcji adminowej "Wyślij do PBN w tle". Problem był spowodowany brakiem funkcji top_contributors_view w module admin_dashboard oraz błędnym formatowaniem HTML w linku do kolejki eksportu. (admin_action_pbn_fix)

### Usprawnienie

- Dodano trzy wykresy donut (pierścieniowe) pokazujące hierarchiczny rozkład charakterów formalnych w bazie danych w środkowej kolumnie panelu administracyjnego. Pierwszy wykres przedstawia charaktery stanowiące kumulatywnie 90% wszystkich publikacji plus kategoria "Inne" (10%). Drugi wykres dzieli te 10% na kolejne 90% (9% całości) plus "Inne" (1% całości). Trzeci wykres szczegółowo pokazuje rozbicie ostatniego 1% najmniej popularnych charakterów. (admin_dashboard_charakter_formalny_pie_charts)
- Po kliknięciu w wykres typu donut dla charakteru formalnego użytkownik zostaje przekierowany do admina z przefiltrowaną listą publikacji dla danego charakteru formalnego. (admin_dashboard_charakter_formalny_pie_charts_clickable)
- Dodano płynne przejścia kolorów (animacje CSS) przy przełączaniu pomiędzy schematami kolorystycznymi w panelu administracyjnym oraz dla efektów hover w menu. Przejścia trwają 0,2 sekundy i obejmują kolory tła, tekstu oraz ramek. (admin_theme_smooth_transitions)
- Dodano cache dla strony głównej uczelni (uczelnia.html) - funkcja get_uczelnia_context_data() jest teraz cachowana przez 1 godzinę. Dodatkowo rozszerzono konfigurację CACHEOPS o modele: Uczelnia, Wydzial, Jednostka oraz Wydawnictwo_Ciagle_Streszczenie, co zapewnia automatyczną invalidację cache przy zmianach w panelu administracyjnym. (cache_uczelnia_page)
- Dodano interaktywny dashboard administracyjny jako główną stronę Django Admin. Dashboard zawiera:
  - Statystyki podstawowe (publikacje, autorzy, jednostki, użytkownicy)
  - Tabelę ostatnich logowań z automatycznym odświeżaniem (HTMX)
  - Wykresy aktywności użytkowników z podziałem na dzień/tydzień/miesiąc (Plotly)
  - Wykres nowych publikacji w różnych okresach czasowych (Plotly)
  - Wyszukiwarkę aplikacji i modeli z dynamicznym filtrowaniem (JavaScript)
  - Integrację z systemem easyaudit do śledzenia logowań (dashboard_admin)
- Dodano polską lokalizację dla wszystkich wykresów Plotly.js - wykresy wyświetlają teraz polskie nazwy dni tygodnia, miesięcy i formaty daty. (plotly_lokalizacja_pl)
- Ukryto logo Plotly na wszystkich wykresach w panelu administracyjnym (admin_dashboard) oraz w widokach metryk ewaluacyjnych (ewaluacja_metryki). (plotly_ukryj_logo)
- Dodano wykres poziomy z ilością zgłoszeń publikacji według dni tygodnia w pierwszej kolumnie panelu zarządzania (dane z ostatniego miesiąca). Kliknięcie w słupek wykresu przekierowuje do listy zgłoszeń z wybranego dnia tygodnia. (zglos_publikacje_weekday_chart)

## bpp 202510.1265 (2025-10-17)

### Naprawione

- Naprawiono fałszywe pytania o opuszczenie strony w admincie - teraz pytanie pojawia się tylko gdy użytkownik faktycznie zmieni dane w formularzu. (naprawiono_falszywe_alerty_opuszczenia_strony)
- Naprawiono brak animacji "throbbera" na przyciskach "Zapisz" w panelu administracyjnym w przeglądarce Safari. Safari zatrzymywała wykonywanie JavaScriptu podczas submitu formularza, więc animacja oparta na zmianie wartości przycisku nie była widoczna. Rozwiązanie: dla Safari używana jest animacja CSS (obracające się kółko ładowania) wyświetlana wewnątrz przycisku, która działa niezależnie od JavaScriptu. Inne przeglądarki zachowują oryginalną animację ze znakami Braille'a (safari-submit-spinner)

### Usprawnienie

- Dodano aplikację **django_countdown** umożliwiającą planowane wyłączanie serwisu. Administrator może ustawić czas odliczania do zamknięcia serwisu - na stronie pojawi się czerwony, pulsujący baner z komunikatem i odliczaniem czasu. Po osiągnięciu wyznaczonego czasu serwis zostaje automatycznie zablokowany dla wszystkich użytkowników (z wyjątkiem superużytkowników, którzy mogą zalogować się do panelu administracyjnego i usunąć odliczanie, aby odblokować serwis). Dodatkowo, administrator może określić planowany czas zakończenia prac konserwacyjnych (pole **maintenance_until**) - na zablokowanej stronie wyświetlane jest wówczas odliczanie do końca przerwy, a po jego zakończeniu strona automatycznie odświeża się po 5 sekundach. Superużytkownicy w trakcie konserwacji widzą zamiast zablokowanej strony normalną stronę z pomarańczowym bannerem informującym o trwającej konserwacji i pozostałym czasie do jej zakończenia. Funkcjonalność przydatna przy planowanych pracach konserwacyjnych (django_countdown)
- Skonsolidowano kod licznika odliczającego do przerwy technicznej w jednym miejscu - całość logiki (HTML i JavaScript) znajduje się teraz w szablonie django_countdown/countdown_banner.html, co ułatwia utrzymanie i rozwój tej funkcjonalności. (django_countdown_consolidation)
- Dodano kompletne testy dla aplikacji `django_countdown` obejmujące walidację modelu, middleware blokujący dostęp oraz context processor. (django_countdown_tests)

## bpp 202510.1264 (2025-10-16)

No significant changes.

## bpp 202510.1263 (2025-10-16)

No significant changes.

## bpp 202510.1262 (2025-10-16)

No significant changes.

## bpp 202510.1261 (2025-10-16)

No significant changes.

## bpp 202510.1260 (2025-10-16)

No significant changes.

## bpp 202510.1259 (2025-10-16)

No significant changes.

## bpp 202510.1258 (2025-10-16)

No significant changes.

## bpp 202510.1257 (2025-10-16)

No significant changes.

## bpp 202510.1256 (2025-10-16)

No significant changes.

## bpp 202510.1255 (2025-10-16)

No significant changes.

## bpp 202510.1254 (2025-10-16)

No significant changes.

## bpp 202510.1253 (2025-10-16)

No significant changes.

## bpp 202510.1252 (2025-10-15)

No significant changes.

## bpp 202510.1251 (2025-10-15)

No significant changes.

## bpp 202510.1250 (2025-10-15)

No significant changes.

## bpp 202510.1249 (2025-10-15)

No significant changes.

## bpp 202510.1248 (2025-10-15)

No significant changes.

## bpp 202510.1248 (2025-10-15)

No significant changes.

## bpp 202510.1248 (2025-10-15)

No significant changes.

## bpp 202510.1247 (2025-10-15)

No significant changes.

## bpp 202510.1246 (2025-10-14)

### Usprawnienie

- dodaj "zapasowy" konwerter do MS Word dla środowisk, w których najnowszy pandoc zawodzi (VMWare ESX na procesorach Xeon Silver) - za pomocą dockera i obrazu iplweb/html2docx

## Bpp 202510.1245 (2025-10-13)

No significant changes.

## Bpp 202510.1244 (2025-10-13)

No significant changes.

## Bpp 202510.1243 (2025-10-12)

No significant changes.

## Bpp 202510.1242 (2025-10-12)

### Usprawnienie

- Dodano pola punkty_kbn i charakter_formalny do widoku rozbieżności dyscyplin źródeł.
  Dodano filtr "punkty MNISW/MEIN" z opcjami filtrowania: większe niż 5, 10, 20, 30, 50, 100. (rozbieznosci_punkty_charakter)
- Przy tworzeniu rekordu "tamże" w wydawnictwach zwartych teraz kopiowane są również pola kwartylów (WoS i SCOPUS), obok już istniejących punktów i Impact Factor. Wcześniej kwartyle były kopiowane tylko w wydawnictwach ciągłych. (tamze_kwartyle_copy)

## Bpp 202510.1241 (2025-10-12)

### Usprawnienie

- Poprawiono system śledzenia wysyłania danych do PBN (SentData).

  - Dodano tworzenie rekordów SentData PRZED wywołaniem API PBN, co zapewnia pełny audyt prób wysyłki.
  - Wprowadzono nowe pola w modelu SentData:
    - `submitted_successfully` - flaga wskazująca czy wywołanie API zakończyło się sukcesem
    - `submitted_at` - timestamp momentu wysyłki danych
    - `api_response_status` - pełna odpowiedź z API PBN (jako TextField)
  - Zmieniono logikę tworzenia rekordów tak, aby aktualizować istniejące rekordy zamiast tworzyć nowe przy próbach ponowienia, co zapobiega niekontrolowanemu wzrostowi bazy danych.
  - Dodano nowe metody w SentDataManager:
    - `create_or_update_before_upload()` - tworzy lub aktualizuje rekord przed API
    - `check_if_upload_needed()` - sprawdza czy wysyłka jest potrzebna (tylko na podstawie udanych wysyłek)
    - `mark_as_successful()` - oznacza rekord jako udany po sukcesie API
    - `mark_as_failed()` - oznacza rekord jako nieudany z informacjami o błędzie
  - Zapewniono kompatybilność wsteczną - istniejące metody `check_if_needed()` i `updated()` zostały zachowane.
  - Poprawiono logikę ponawiania prób przy błędach walidacji API, przywracając `time.sleep(0.5)` między próbami.

  Dzięki tym zmianom system teraz tworzy kompletne ślady audytowe dla wszystkich prób wysyłki do PBN (zarówno do API publikacji jak i repozytorium), jednocześnie utrzymując czystość i wydajność bazy danych. (pbn-sentdata-pre-api-creation)

## Bpp next (2025-10-12)

### Usprawnienie

- Poprawiono system śledzenia wysyłania danych do PBN (SentData).

  - Dodano tworzenie rekordów SentData PRZED wywołaniem API PBN, co zapewnia pełny audyt prób wysyłki.
  - Wprowadzono nowe pola w modelu SentData:
    - `submitted_successfully` - flaga wskazująca czy wywołanie API zakończyło się sukcesem
    - `submitted_at` - timestamp momentu wysyłki danych
    - `api_response_status` - pełna odpowiedź z API PBN (jako TextField)
  - Zmieniono logikę tworzenia rekordów tak, aby aktualizować istniejące rekordy zamiast tworzyć nowe przy próbach ponowienia, co zapobiega niekontrolowanemu wzrostowi bazy danych.
  - Dodano nowe metody w SentDataManager:
    - `create_or_update_before_upload()` - tworzy lub aktualizuje rekord przed API
    - `check_if_upload_needed()` - sprawdza czy wysyłka jest potrzebna (tylko na podstawie udanych wysyłek)
    - `mark_as_successful()` - oznacza rekord jako udany po sukcesie API
    - `mark_as_failed()` - oznacza rekord jako nieudany z informacjami o błędzie
  - Zapewniono kompatybilność wsteczną - istniejące metody `check_if_needed()` i `updated()` zostały zachowane.
  - Poprawiono logikę ponawiania prób przy błędach walidacji API, przywracając `time.sleep(0.5)` między próbami.

  Dzięki tym zmianom system teraz tworzy kompletne ślady audytowe dla wszystkich prób wysyłki do PBN (zarówno do API publikacji jak i repozytorium), jednocześnie utrzymując czystość i wydajność bazy danych. (pbn-sentdata-pre-api-creation)

## Bpp 202510.1240 (2025-10-12)

### Usprawnienie

- Add your info here (pbn-sentdata-pre-api-creation)

## Bpp 202510.1240 (2025-10-12)

No significant changes.

## Bpp 202510.1236 (2025-10-07)

### Usprawnienie

- Dodano możliwość opcjonalnego włączenia statystyk Prometheus poprzez zmienną środowiskową DJANGO_BPP_ENABLE_PROMETHEUS (prometheus_stats)

## Bpp 202510.1235 (2025-10-07)

### Usprawnienie

- Zastąpienie systemu śledzenia błędów Sentry SDK na Rollbar. Wszystkie wywołania `capture_exception` z modułu `sentry_sdk` zostały zamienione na `rollbar.report_exc_info(sys.exc_info())`. (sentry-rollbar)

## Bpp 202510.1234 (2025-10-05)

### Naprawione

- errata (logo na pierwszej stronie)

## Bpp 202510.1232 (2025-10-05)

### Usprawnienie

- Dodano dedykowaną stronę błędu 500 (wewnętrzny błąd serwera) z przyjaznym dla użytkownika interfejsem oraz poleceniem zarządzającym umożliwiającym wygenerowanie statycznej wersji strony dla środowiska produkcyjnego. (custom-500-page)
- Raport slotów: obliczanie slotów dla wszystkich typów autorów (dyscyplina, zatrudniony, doktorant, inny zatrudniony, naukowiec). (raport-slotow-wszystkie-typy-autorow)

## Bpp 202510.1231 (2025-10-05)

### Naprawione

- Zaktualizowano bibliotekę django-sendfile2 z wersji 0.7.0 do 0.7.2 w celu naprawienia błędu kompatybilności z Python 3.12. Wcześniejsza wersja powodowała błąd AttributeError podczas próby wyświetlenia ikony favicon ('module posixpath has no attribute pathmod') ze względu na zmiany w wewnętrznych interfejsach modułu pathlib wprowadzone w Python 3.12. (django_sendfile2_python312)
- Poprawiono obliczanie metryk ewaluacyjnych dla autorów dwudyscyplinowych. (ewaluacja_metryki_dwudyscyplinowi)
- Wyłączono widget dostępności UserWay podczas uruchamiania testów (gdy settings.TESTING = True) w celu poprawy stabilności testów. (userway_tests)

### Usprawnienie

- Moduł ewaluacji liczba N: dodano czerwone ostrzeżenie w widoku weryfikacji bazy danych dla rekordów Autor_Dyscyplina (2022-2025) bez uzupełnionego rodzaju zatrudnienia (rodzaj_autora). Ostrzeżenie wyświetla się w pierwszej sekcji raportu weryfikacyjnego wraz z linkiem do przeglądania problematycznych rekordów w panelu administracyjnym. (ewaluacja_liczba_n_weryfikacja_ostrzezenie)
- Zmieniono angielskie słowo "Bottom" na polskie "Najniższe" w statystykach metryk ewaluacyjnych dla lepszej czytelności i bardziej neutralnego brzmienia. (ewaluacja_metryki_najnizsze)
- Moduł ewaluacji metryk: dodano rodzaje autora "Z" (inni zatrudnieni) oraz "brak danych". Domyślnie przy generowaniu metryk zaznaczone są wszystkie rodzaje autorów (N, D, Z, brak danych). Zrefaktoryzowano kod: wspólna funkcja generuj_metryki() w utils.py eliminuje duplikację kodu między zadaniem Celery a komendą zarządzającą. (ewaluacja_metryki_rodzaje_autora)
- Dodano widget wsparcia technicznego Freshworks dla zalogowanych użytkowników, umożliwiający bezpośredni kontakt z zespołem pomocowym. Widget automatycznie identyfikuje użytkownika na podstawie jego danych w systemie. Dodano niestandardowy przycisk wsparcia "!?!" w prawym dolnym rogu strony, który po najechaniu myszką wyświetla tekst "Support BPP" z animacją fade-in, a po kliknięciu uruchamia widget Freshworks. (freshworks_widget)
- Dodano wsparcie dla awaryjnego wyświetlania logo w skali szarości. Gdy plik logo uczelni nie istnieje w systemie plików (nawet jeśli pole jest ustawione w bazie danych), system wyświetla domyślną ikonę bpp-icon.png w skali szarości z 70% przezroczystością, co wizualnie odróżnia ją od prawdziwego logo. (greyscale_fallback_logo)
- Dodano nową opcję "nie porównuj po tytułach" do importu list ministerialnych, która umożliwia porównywanie źródeł wyłącznie po identyfikatorach ISSN, E-ISSN i MNISWID, bez uwzględniania tytułów czasopism. Opcja jest domyślnie włączona i zapobiega problemom z dopasowywaniem periodyków o identycznych lub podobnych nazwach (np. "Electronics" oraz "Electronics (Switzerland)"), gdy w bazie występuje tylko jedno źródło o danej nazwie. Użytkownicy mogą wyłączyć tę opcję w formularzu importu, aby przywrócić dopasowywanie również po tytułach. (import_list_ministerialnych_nie_porownuj_po_tytulach)
- Zwiększono elastyczność polecenia zarządzającego <span class="title-ref">remap_jednostka</span>. Teraz akceptuje zarówno slugi, jak i identyfikatory numeryczne jednostek jako parametry wejściowe. Dodano obsługę formatów mieszanych oraz zaktualizowano tekst pomocy z przykładami użycia. (remap_jednostka_slug_support)
- Strona główna wyświetla teraz bezpośrednio szablon uczelnia.html zamiast przekierowania HTTP 301. Zmiana poprawia SEO, eliminując niepotrzebne przekierowanie z głównego URL na URL uczelni. (root_page_no_redirect)
- Dodano testowe linki do podglądu stron błędów 403 i 500 pod adresami /test_403/ i /test_500/ (wymagane logowanie). (test_error_pages)
- Zmieniono wykrywanie serwera testowego z analizy nazwy domeny na użycie zmiennej konfiguracyjnej DJANGO_BPP_ENABLE_TEST_CONFIGURATION dla bardziej niezawodnej identyfikacji środowiska testowego. (test_server_settings)

### Usunięto

- Usunięto pakiet django-robots i zastąpiono go statycznym plikiem robots.txt blokującym roboty od dostępu do wrażliwych adresów URL (admin, raporty, logowanie, ewaluacja itp.) (robots-static)

## Bpp 202509.1230 (2025-09-30)

### Naprawione

- Poprawiono wyświetlanie liczby prac nazbieranych algorytmem plecakowym na stronie szczegółów metryk ewaluacyjnych autora. Wcześniej liczba mogła być niepoprawnie wyświetlana jako 0 gdy lista prac nie była pobrana z bazy danych. (metryki-liczba-prac)

### Usprawnienie

- Dodano widget dostępności UserWay (WCAG) do stron ogólnodostępnych systemu, umożliwiający użytkownikom dostosowanie interfejsu do własnych potrzeb w zakresie dostępności. Widget automatycznie dostosowuje swoją kolorystykę do aktualnie używanego motywu kolorystycznego strony. (widget_wcag)

## Bpp 202509.1228 (2025-09-28)

### Naprawione

- Poprawiono mechanizm przypinania i odpinania dyscyplin w optymalizacji publikacji - teraz używa właściwych identyfikatorów powiązań autor-publikacja zamiast identyfikatorów cache. (optymalizacja_publikacji_id_fix)

## Bpp 202509.1227 (2025-09-28)

### Naprawione

- Poprawiono wyświetlanie zakresów lat na stronie "Przeglądaj wg roku". Nagłówki dekad teraz poprawnie pokazują rzeczywiste zakresy lat dostępnych w bazie danych (np. "2020-2025" dla bieżącej dekady, "2010-2019" dla pełnych dekad) zamiast błędnych wartości. (przegladaj_wg_roku)

### Usprawnienie

- Ulepszono funkcjonalność deduplikatora autorów PBN w zakresie wyszukiwania i priorytetyzacji.

  Zmiany obejmują:

  - Resetowanie licznika pominiętych autorów podczas wyszukiwania - teraz wyszukiwanie po nazwisku zawsze pokazuje wszystkie pasujące wyniki, niezależnie od wcześniej pominiętych autorów
  - Priorytetyzacja autorów z najnowszymi publikacjami (2022-2025) - autorzy z publikacjami z ostatnich lat są teraz wyświetlani jako pierwsi, co ułatwia pracę z aktywnymi naukowcami
  - Zachowanie funkcjonalności pomijania autorów podczas zwykłego przeglądania (bez wyszukiwania)

  Aplikacja automatycznie sprawdza czy główny autor lub którykolwiek z jego duplikatów ma publikacje z lat 2022-2025 i wyświetla takich autorów w pierwszej kolejności. (deduplikator_autorow_priorytet)

- Dodano nową aplikację "Przemapuj prace autora" umożliwiającą masowe przenoszenie prac autorów między jednostkami organizacyjnymi.

  Funkcjonalność obejmuje:

  - Wyszukiwanie autorów po nazwisku i imieniu z poziomu interfejsu webowego
  - Automatyczne sugerowanie przemapowania z "Jednostki Domyślnej" do aktualnej jednostki autora
  - Zabezpieczenie przed przypadkowym przemapowaniem do "Jednostki Domyślnej" (jednostka ta może być tylko źródłem, nie celem)
  - Podgląd zmian przed wykonaniem przemapowania z listą przykładowych prac
  - Pełna historia operacji z zapisem szczegółów przemapowanych prac (ID, tytuły, rok, źródło/wydawnictwo) w formacie JSON
  - Integracja z interfejsem przeglądania autorów - przycisk "Przemapuj prace" widoczny obok "Otwórz do edycji" dla zalogowanych użytkowników
  - Panel administracyjny z możliwością przeglądania historii przemapowań, w tym szczegółowej listy przemapowanych publikacji

  Aplikacja jest dostępna pod adresem <span class="title-ref">/przemapuj_prace_autora/</span> i wymaga zalogowania. (przemapuj_prace_autora)

- Dodano polecenie zarządzające `ukryj_nieuzywane_dyscypliny` umożliwiające ukrycie nieużywanych dyscyplin naukowych w systemie. Polecenie ustawia `Dyscyplina_Naukowa.widoczna = False` dla wszystkich dyscyplin, które nie są przypisane do żadnych autorów ani publikacji. Opcja `--dry-run` pozwala na podgląd zmian bez ich zapisywania. (ukryj_nieuzywane_dyscypliny)

- Dodano nowe polecenie zarządzania `ukryj_nieuzywane_jezyki` do automatycznego ukrywania nieużywanych języków w systemie. Polecenie skanuje wszystkie publikacje (wydawnictwa ciągłe, zwarte, prace doktorskie i habilitacyjne oraz źródła) i oznacza jako widoczne tylko te języki, które są faktycznie używane. Obsługuje tryb testowy `--dry-run` do podglądu zmian bez ich zapisywania. (ukryj_nieuzywane_jezyki)

- Na stronie szczegółów źródła wyświetlane są teraz tylko dyscypliny oznaczone jako widoczne (widoczna=True). (ukryj_niewidoczne_dyscypliny_na_stronie_zrodla)

## Bpp 202509.1226 (2025-09-27)

### Usprawnienie

- lepsze wyświetlanie kolejki eksportu do PBN: odświeżanie on-demand, sortowanie, możliwośc filtrowania
- możliwość grupowej wysyłki rekordów z kolejki eksportu PBN

## Bpp 202509.1225 (2025-09-26)

### Usprawnienie

- filtruj efekt importu list ministerialnych
- matchuj import źródeł po mniswId (ID ministerialne) - import_list_ministerialnych
- nie pozwalaj na import innych formatów niz XSLX i CSV w import_polon i import_list_ministerialnych

## Bpp 202509.1224 (2025-09-26)

### Naprawione

- import POLON: nie importuj osób z plików XLS/CSV którzy są zatrudnieni w innych instytucjach

### Usprawnienie

- możliwość filtrowania rankingu autorów po rodzajach prac

## Bpp 202509.1223 (2025-09-08)

### Naprawione

- eksport raportu rozbieżności dyscyplin: zamiast numerków czytelny plik XLSX + przejście z głównej strony na stronę z filtrowaniem rok \>= 2022

## Bpp 202509.1221 (2025-09-07)

### Naprawione

- nie licz slotów/punktów za publikację autorom "inny zatrudniony"

## Bpp 202508.1214 (2025-08-31)

### Naprawione

- poprawnie wylogowuj z Microsoft Office

## Bpp 202508.1213 (2025-08-31)

### Usprawnienie

- możliwość umieszczenia prostego "widgetu" z pracami autora na jego stronie

## Bpp 202508.1208 (2025-08-25)

### Usprawnienie

- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat do formatu XLSX
- export BibTeX z poziomu administratora
- komparator PBN -- BETA
- możliwość eksportu XLSX oraz BibTeX jako akcja admina
- możliwość ponownej wysyłki elementu z kolejki eksportu PBN
- umożliwiaj wpisywanie przecinków zamiast kropek w DecimalField
- umożliwiaj łatwe przechodzenie na profil instytucji celem weryfikacji danych
- ładniejsza strona 503,503,504 serwera nginx

## Bpp 202508.1207 (2025-08-25)

### Usprawnienie

- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat
- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat do formatu XLSX
- export BibTeX z poziomu administratora
- możliwość eksportu XLSX oraz BibTeX jako akcja admina
- możliwość ponownej wysyłki elementu z kolejki eksportu PBN
- umożliwiaj łatwe przechodzenie na profil instytucji celem weryfikacji danych

## Bpp 202508.1206 (2025-08-25)

### Usprawnienie

- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat
- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat do formatu XLSX
- export BibTeX z poziomu administratora
- możliwość eksportu XLSX oraz BibTeX jako akcja admina
- możliwość ponownej wysyłki elementu z kolejki eksportu PBN
- umożliwiaj łatwe przechodzenie na profil instytucji celem weryfikacji danych

## Bpp 202508.1205 (2025-08-25)

### Usprawnienie

- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat
- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat do formatu XLSX
- export BibTeX z poziomu administratora
- możliwość eksportu XLSX oraz BibTeX jako akcja admina
- możliwość ponownej wysyłki elementu z kolejki eksportu PBN
- umożliwiaj łatwe przechodzenie na profil instytucji celem weryfikacji danych

## Bpp 202508.1204 (2025-08-24)

### Usprawnienie

- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat
- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat do formatu XLSX
- umożliwiaj łatwe przechodzenie na profil instytucji celem weryfikacji danych

## Bpp 202508.1203 (2025-08-24)

### Usprawnienie

- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat
- eksport ISSNów i e-ISSNów źródeł z publikacjami z ostatnich 5 lat do formatu XLSX
- umożliwiaj łatwe przechodzenie na profil instytucji celem weryfikacji danych

## Bpp 202508.1202 (2025-08-23)

### Usprawnienie

- nie pozwalaj na dwukrotne kliknięcie przycisków "Zapisz..." w module redagowania

## Bpp 202508.1201 (2025-08-22)

### Naprawione

- napraw (raz jeszcze) formularz użytkownika przy zainstalowanej autoryzacji microsoft_auth

## Bpp 202508.1199 (2025-08-21)

### Naprawione

- Poprawnie pokazuj pole "Przedstawiaj w PBN jako" dla formularza użytkownika w module redagowania dla
  instalacji używających Microsoft Auth.
- spraw, aby formularz logowania poprawnie przesyłał na stronę docelową

## Bpp 202508.1188 (2025-08-11)

### Usprawnienie

- możliwość wysyłki prac PBN bez zadeklarowanych oświadczeń (#1414)

## Bpp 202508.1186 (2025-08-11)

### Naprawione

- dodaj charakter `edited-book` dla importu z CrossRef (#1455)

## Bpp 202508.1184 (2025-08-11)

### Usprawnienie

- eksport samych oświadczeń
- polecenie do ustawienia pustych dat oświadczeń rekordów po 2022.

## Bpp 202507.1183 (2025-07-02)

### Naprawione

- usuń problem z przeliczaniem publikacji HST (PKd autora większe niż PK pracy)

## Bpp 202506.1182 (2025-06-04)

### Naprawione

- nie stosuj mnożnika 1.5 dla HST poziom 1 redakcja monografi, autorstwo rozdziału

## Bpp 202506.1181 (2025-06-04)

### Naprawione

- errata do mappera punktów dla wydawnictw ciągłych

### Usprawnienie

- procedura weryfikująca zamapowania autorów przy pierwszym imporcie z PBN

## Bpp 202506.1180 (2025-06-04)

### Usprawnienie

- popraw przypisywanie punktów PK po imporcie z PBN (#1490)
- opcjonalne pole z pytaniem o publikację pełnego tekstu pracy (#1491)

## Bpp 202505.1179 (2025-05-11)

### Naprawione

- jeżeli ilość slotów za 4 lata jest mniejsza, jak 1 to podciągaj slot dla artykułów do 1; analogicznie slot dla
  monografii za 4 lata -- jeżeli mniejszy, jak 1 to podciągaj do 1.
- zaokrąglaj ilość udziałów oraz liczby N do 2 miejsc po przecinku

### Usprawnienie

- flaga dla obiektu Uczelnia umożliwiająca włączenie/wyłączenie zaokrąglania udziałów do pełnych slotów
- obniżaj ilość udziałów do 4 jeżeli wyjdzie więcej
- obsługa dyscyplin nie raportowanych (ilość slotów mniejsza niż 12 za ostatni rok ewaluacji)
- podgląd ilości udziałów autorów za każdy rok wraz z eksportem

## Bpp 202504.1178 (2025-04-13)

### Naprawione

- naliczaj udziały dla doktorantów/innych zatrudnionych, ale nie wliczaj ich do liczby N

### Usprawnienie

- dodaj system kadrowy ID do eksportu danych autor+dyscyplina z modułu redagowania
- w przypadku zdublowania adresu strony WWW, wymuszaj unikalny dodając hashtag i losowe znaki

## Bpp 202504.1176 (2025-04-07)

### Naprawione

- nie licz punktacji N dla autorów spoza N

## Bpp 202504.1174 (2025-04-01)

### Naprawione

- błąd importu POLON przy określonym autorze, ale nie określonych polach dyscyplin
- lepsze parsowanie daty w plikach importu POLON w formacie CSV

## Bpp 202503.1172 (2025-03-31)

### Naprawione

- poprawne liczenie liczby N

## Bpp 202503.1171 (2025-03-31)

### Naprawione

- workerserver nie wymaga obecności polecenia zip(1)

## Bpp 202503.1169 (2025-03-31)

### Usprawnienie

- można zapisywać/wczytywać snapshoty przypięć i odpięć w module optymalizacji

## Bpp 202503.1166 (2025-03-21)

### Usprawnienie

- Lepsza wysyłka wydawnictwa nadrzędnego w PBN
- automatyczne obliczanie liczby N dla uczelni
- licz dyscypliny dla autora rodzaju 'inny zatrudniony'
- raporty ewaluacyjne 2022-2025
- tłumacz dyscyplin PBN obsługuje teraz 3 zakresy lat

## Bpp 202503.1165 (2025-03-16)

### Usprawnienie

- Lepsza wysyłka wydawnictwa nadrzędnego w PBN

## Bpp 202503.1164 (2025-03-16)

### Naprawione

- lepsze matchowanie dyscyplin zawierających wielkie litery, spacje, nawiasy z opisem w imporcie POLON

### Usprawnienie

- PBN UID dla publikacji musi być unikalny na całą bazę
- import absencji z POLON
- importuj "zatrudnienie do" i "zatrudnienie od" z POLONu
- lepsze drukowanie oświadczeń
- możliwość importu POLON z CSV
- ostrzegaj, jeżeli serwer PBN nie odpowie PBN UID
- uwzględniaj pole 'rodzaj autora' obiektu Autor_Dyscyplina przy obliczeniach -- autorzy
  z innym rodzajem niż "pracownik zaliczany do liczby N" lub "doktorant" NIE będą mieli
  obliczanych punktów za dyscypliny

## Bpp 202503.1162 (2025-03-05)

### Naprawione

- errata importu PBN (redaktorzy)

### Usprawnienie

- możliwość ukrywania języków - dla danych nieużywanych

## Bpp 202503.1161 (2025-03-03)

### Naprawione

- prawidłowa obsługa ostrzeżeń w TextNotificatorze

### Usprawnienie

- zwiększ czas grace-time dla tokena PBN do 24 godzin

## Bpp 202503.1160 (2025-03-02)

### Usprawnienie

- umożliwiaj dla wydawnictw zwartych wprowadzanie "okładek" z PBNu czyli wydawnictw nadrzędnych tylko w PBN
- uszczelnianie PBN UID: odmawiaj ustawienia istniejącego PBN UID dla nowego rekordu (dublowanie PBN UID) oraz ostrzegaj, gdy PBN UID dla rekordu jest modyfikowany (czyli rekord ma PBN UID i po wysyłce wg odpowiedzi z PBNu powinien być ten UID inny...)
- wyłącz bezpośrednią modyfikację pola PBN UID

## Bpp 202502.1159 (2025-02-27)

### Usprawnienie

- ostrzegaj w przypadku wysyłki PBN, jeżeli autor z dyscypliną nie posiada odpowiednika w PBN
- pokazuj wartość licencji OpenAccess w raporcie uczelnia - ewaluacja

## Bpp 202502.1158 (2025-02-22)

### Usprawnienie

- w przypadku nowych instalacji, włączaj domyślnie opcję "Wysyłaj zawsze PBN UID uczelni jako afiliację"

## Bpp 202502.1157 (2025-02-18)

### Usprawnienie

- możliwość wysyłki prac do PBN za pomocą kolejki - w tle (work in progress...)

## Bpp 202502.1156 (2025-02-17)

### Naprawione

- popraw niepoprawne wyświetlanie jednostek na pierwszej stronie uczelni

## Bpp 202502.1155 (2025-02-17)

### Usprawnienie

- lepsze wyświetlanie danych z PBN w module redagowania
- możliwość zmiany nazewnictwa, uczelnia -\> instytut, wydział -\> zakład, jednostka -\> zespół, i inne
- pokazuj źródła bez prac w przeglądaniu danych -- opcja

## Bpp 202502.1154 (2025-02-16)

### Naprawione

- zabezpieczaj przed pojawianiem się błędu "Connection already closed" po restarcie serwera bazodanowego

## Bpp 202412.1152 (2024-12-29)

### Usprawnienie

- umożliwiaj podanie parametru roku za który wgrywane będą informacje o opłatach do PBN

## Bpp 202412.1150 (2024-12-05)

### Usprawnienie

- wyłączaj wysyłanie e-mail gdy SentrySDK skonfigurowane

## Bpp 202412.1149 (2024-12-05)

### Usprawnienie

- zaimplementowano "miękkie kasowanie" w zgłoszeniach publikacji (#1468)
- specjalny widok do testowania konfiguracji Sentry

## Bpp 202411.1148 (2024-11-25)

### Usprawnienie

- obsługa publikacji z punktacją HST + nie-HST (#1316)

## Bpp 202411.1145 (2024-11-25)

### Naprawione

- korekta raportu zerowego -- opcja "pokazuj występujących we wszystkich latach
  z zakresu" poprawnie obsługuje autorów nie mających deklaracji dyscyplin
  za cały raportowany czasokres (#1413)

## Bpp 202411.1144 (2024-11-18)

### Usprawnienie

- import list ministerialnych, kolory dla dyscyplin (#1411)
- przeszukiwanie po polu "Status korekty" w multiwyszukiwarce (#1437)
- możliwość wydruku oświadczeń dot. dyscyplin z poziomu widoku publikacji dla osób zalogowanych, z uprawnieniem do dodawania
  rekordów (#1438)
- dodaj punktację do źródła / uzupełnij punktację ze źródła obsługuje również kwartyle (#1460)
- usunięto odwołania do pól dla Komisji Centralnej z kodu (#1462)
- wyświetlaj kwartyl WoS/SCOPUS w raportach (#1464)

## Bpp 202410.1142 (2024-10-14)

### Naprawione

- nie pokazuj dyscyplin z nie-aktualnego roku (#1314)

### Usprawnienie

- obsługa dyscyplin źródeł dla kolejnych lat; możliwość odfiltrowania autorów nie będących pracownikami w rozbieżności
  dyscyplin źródeł, możliwość filtrowania po roku, ograniczenie wyświetlanych prac do prac
  z roku 2017 i wyższych;

  możliwość eksportowania rozbiezności dyscyplin źródeł/rekordów do formatu XLS, (#1411)

- dodaj ID systemu kadrowego do raportu slotów zerowego i raportu slotów ewaluacja upoważnienia (#1458)

- dodaj PBN UID do raportu slotów - ewaluacja (#1459)

- wyświetlaj kwartyl źródła (WoS i SCOPUS) w raporcie slotów - ewaluacja (#1464)

## Bpp 202410.1141 (2024-10-08)

### Naprawione

- parametryzacja czasu otwarcia połączeń + domyślne wyłączenie persistent connections na produkcji (do momentu Django 5,
  gdzie można będzie użyć psycopg-pool)

## Bpp 202410.1140 (2024-10-07)

### Naprawione

- usuń błąd który nie wyświetlał nie-obcych autorów w sytuacji gdy byli przypisani do obcej jednostki + błędnej jednostki (ale mieli dodatkowe przypisania, właściwe dla uczelni) w sytuacji wyłączonej opcji "pokazuj obcych autorów w przeglądaniu danych" (#1445)
- podpowiadaj dyscyplinę dla wpisywania autorów przez "zakładkę" (powyżej 25 autorów)
- szybsze generowanie XLSa w raport slotów - ewaluacja

### Usprawnienie

- maksymalny rok dla PBN ustawiony na 2025 (#1409)
- wyswietlaj ID systemu kadrowego w raport slotów - uczelnia (#1412)

## Bpp 202410.1138 (2024-10-02)

### Naprawione

- celery aktualizacja do 5.4.0 (lepsza współpraca z Python 3.11)
- obsługuj "puste" email backends (dummy, console, memory) na produkcji (w przypadku nie działającego e-maila mogą się przydać)

## Bpp 202410.1137 (2024-10-02)

### Naprawione

- celery aktualizacja do 5.4.0 (lepsza współpraca z Python 3.11)

## Bpp 202409.1136 (2024-09-26)

### Naprawione

- poprawka błędu uniemożliwiającego zaznaczenie wydziałów w rankingu autorów

## Bpp 202407.1135 (2024-07-27)

### Naprawione

- popraw błąd wyświetlania niektórych prac doktorskich (#1440)

### Usprawnienie

- nie pokazuj obcych autorów na stronach przeglądania danych (opcja obiektu 'Uczelnia')
- opcjonalnie nie wyświetlaj autorów bez publikacji na stronach przeglądania danych (opcja obiektu 'Uczelnia') (#1439)

## Bpp 202407.1134 (2024-07-26)

### Naprawione

- przeniesiono ustawienia "ranking autorów bez kół naukowych" do obiektu uczelnia,
- poprawki kodu: usunięcie kodu raportów jednostek i autorów, w tym tzw. "raport jednostek / autorów 2012",
- poprawki kodu: usunięcie celeryui oraz raportów zależnych (j/w); przesunięcie rankingu autorów do oddzielnego modułu (#1395)

## Bpp 202407.1133 (2024-07-25)

### Usprawnienie

- ranking autorów bez kół naukowych (#1395)

## Bpp 202407.1132 (2024-07-21)

### Naprawione

- importuj plik dyscyplin bazując na formacie POLON (fix \#1434)

## Bpp 202407.1131 (2024-07-20)

### Naprawione

- nie wyświetlaj nieaktualnych kół naukowych w polu "aktualne jednostki", przesuń do "jednostki historyczne"

## Bpp 202407.1130 (2024-07-20)

### Naprawione

- poprawiono dodawanie autorów przez "zakładkę Autorzy" - problem z komunikatem "wpisz rok" w polu dyscypliny
  dla wydawnictw ciągłych i zwartych

## Bpp 202406.1129 (2024-06-24)

### Naprawione

- eksport do PBN dopasowany do nowego API (błąd ValueError("Field 'id' expected a number but got '\*\*UID\*\*'.")) (#1410)
- poprawnie wyświetlaj w raportach aktualną jednostkę, gdy wybrano również autorów "zerowych"

## Bpp 202405.1128 (2024-05-23)

### Usprawnienie

- umożliwiaj dodawanie książek / rozdziałów przez CrossRef API (#1371)

## Bpp 202405.1126 (2024-05-22)

### Naprawione

- poprawne edytowanie autorów wydawnictwa zwartego przez "zakładkę"

### Usprawnienie

- dodano deklarację dostępności z opcją skonfigurowania jej w ramach serwisu
  lub na zewnątrz (#1398)
- dodaj flagi HttpOnly oraz Secure do ciasteczek sessionId oraz csrftoken,
  dodaj nagłówek X-Frame-Options (#1406)

## Bpp 202405.1125 (2024-05-13)

### Usprawnienie

- dodano kolumnę "impact factor" do raportu uczelnia - ewaluacja (new-1)
- dodano kolumnę "Aktualna jednostka" dla raportu slotów - uczelnia bez podziału na jednostki i wydziały (new-2)

## Bpp 202312.1123 (2023-12-11)

### Naprawione

- korekta literówek w nazwach pól w wyszukiwarce + migracja zapisanych formularzy wyszukiwania (new-1)

## Bpp 202312.1122 (2023-12-10)

### Naprawione

- napraw edycję dyscyplin dla prac przy większej ilości autorów -- przez
  zakładkę "Autorzy" dla wydawnictw ciągłych i zwartych (#1194)
- umożliwiaj edycję rekordów z dużą ilością autorów (wcześniej: błąd timeout) (#1207)
- porównuj prawidłowo autorów po ORCID w module dodawania z CrossRef (#1356)

### Usprawnienie

- opis w HTML również dla wydziału (new-1)
- wyświetlaj aktualną dyscyplinę/subdyscyplinę autora (#1314)
- więcej opcji edytora HTML - opis autora i jednostki (#1341)
- lepsza lista aktualnych pracowników na stronie jednostki (#1342)
- sortuj jednostki alfabetycznie (fix \#1344) (#1344)
- Zmiana nazw kolumn/etykiet:
  - PK na MNiSW/MEiN
  - Typ KBN/MNiSW na Typ MNiSW/MEiN (#1351)
- opcjonalnie wysyłaj do PBN prace bez oświadczeń (#1358)
- nie ustawiaj domyślnie ISSN bazując na e-issn dla prac pobieranych z
  CrossRef (#1361)
- wyłącz django-password-policies gdy aktywne logowanie przez Microsoft (#1364)

## Bpp 202311.1121 (2023-11-12)

### Usprawnienie

- kompatybilność z nowym API PBN w zakresie wysyłania dyscyplin ze słowników aktualnych i nieaktualnych (odpowiedniki-pbn)

## Bpp 202310.1118 (2023-10-19)

### Usprawnienie

- umożliwiaj importowanie punktów i dyscyplin źródeł z informacji z PBN,
  umożliwiaj weryfikację źródeł po stronie PBN (ten sam ISSN, różne MNISWID,
  brak informacji o dyscyplinach) (#1354)

## Bpp 202310.1116 (2023-10-01)

### Usprawnienie

- autoryzacja za pomocą Office 365 (office365)
- możliwość instalowania backendów autoryzacyjnych jako warianty podstawowego pakietu (warianty)

## Bpp 202309.1115 (2023-09-25)

### Usprawnienie

- licz sloty dla roku 2024, przy pomocy dotychczasowego algorytmu (rok-2024)

## Bpp 202309.1114 (2023-09-14)

### Naprawione

- napraw pobieranie journali przez ich PBN UID (pobieranie-journala-przez-pbn-id)
- ponownie włacz widoczność przycisków "Eksport" oraz "Dodaj z CrossRef API" (regresja-eksport-api)

### Usprawnienie

- import list ministerialnych 2023 (import-list-2023)

## Bpp 202309.1113 (2023-09-10)

### Usprawnienie

- obsługa API v2 dla dyscyplin PBN (nowe-dyscypliny-pbn)

## Bpp 202308.1112 (2023-08-31)

### Naprawione

- poprawka dotycząca parametru 'minimalne PK' dla raportu zerowego (ignoruj
  prace z wynikiem PK mniejszym, niż zadany parametr; poprzednio - mniejszym
  lub równym) (raport-zerowy-1)

## Bpp 202308.1111 (2023-08-29)

### Naprawione

- poprawiono wyświetlanie bannera dot. cookies; kod trackera Google pojawia się w tej sytuacji opcjonalnie (bug1-cookie)

### Usprawnienie

- konfigurowalny raport zerowy (raport-zerowy-1)

## Bpp 202307.1110 (2023-07-25)

### Naprawione

- poprawka błędu pojawiającego się przy wyświetlaniu wielu stron w multiwyszukiwarce (bug1)

## Bpp 202307.1107 (2023-07-21)

### Usprawnienie

- Django 4.2 (new)

## Bpp 202307.1106 (2023-07-09)

### Naprawione

- napraw błąd związany z przetwarzaniem zmiennych przez bibliotekę formularzy `django-crispy-forms` (template1)

### Usprawnienie

- Nie loguj "anonimowych" zdarzeń związanych ze zmianą rekordu przez easyaudit (new)

## Bpp 202307.1105 (2023-07-09)

### Usprawnienie

- Moduł import_dbf przesunięty do oddzielnego modułu -- plugina (new-2)

## Bpp 202307.1104 (2023-07-04)

### Naprawione

- poprawne wyszukiwanie po wydziale pierwszego zgłaszającego autora w module "Zgłoś publikację" (new-2)

### Usprawnienie

- modułowość oprogramowania -- możliwość instalowania pakietów w namespace `bpp_plugins`, które to
  kolejno zostaną automatycznie wykryte i dodane do INSTALLED_APPS (new-1)
- pole 'Opis' również dla autorów (new-2)

## Bpp 202305.1102 (2023-05-22)

### Usprawnienie

- nowy styl prezentacji jednostek na stronie wydziału (#1344)

## Bpp 202304.1101 (2023-04-17)

No significant changes.

## Bpp 202304.1100 (2023-04-17)

### Usprawnienie

- poprawna obsługa punktacji dyscyplin z dziedzin humanistycznych, społecznych i teologicznych (1331-dyscypliny)
- opis jednostki może zawierać tagi HTML (#1341)

## Bpp 202302.1099 (2023-02-21)

### Usprawnienie

- umożliwiaj pobieranie raportu slotów - uczelnia przez API w formacie JSON (#1332)

## Bpp 202302.1098 (2023-02-06)

### Naprawione

- poprawna obsługa parametrów początkowych dla formularzy inline z autorami w przypadku dodawania rekordu
  przy pomocy CrossRef API (#1310)

### Usprawnienie

- Możliwość dodawania i wyszukiwania oświadczeń Komisji Ewaluacji Nauki
  (Uniwersytet Medyczny w Lublinie) (#1318)
- dodanie kolumny z jednostką afiliowaną do raportu ewaluacja - upoważnienia (#1330)

## Bpp 202301.1097 (2023-01-01)

### Usprawnienie

- możliwość wysyłania wyłącznie informacji o płatnościach do PBNu (bez_numeru2)

## Bpp 202212.1096 (2022-12-27)

### Usprawnienie

- - mapowanie kół naukowych do powiązania autora i jednostki do rekordu --
    dla jednostek przypisz koło naukowe, do którego przypisany jest autor. (bez_numeru)

## Bpp 202211.1095 (2022-11-30)

### Naprawione

- naprawiono generowanie raportu slotów uczelnia w formacie XLSX (#1316)

### Usprawnienie

- umożliwiaj import opłat za publikację z plików XLSX generowanych przez system (bez_numeru)

## Bpp 202211.1094 (2022-11-22)

### Naprawione

- popraw literówkę (bez_numeru)

### Usprawnienie

- możliwość wyszukiwania po rodzaju jednostki (jednostka / koło naukowe) (bn1)
- możliwość wyszukiwania po kierunkach studiów (bn2)

## Bpp 202210.1092 (2022-11-20)

### Naprawione

- popraw literówkę (bez_numeru)

### Usprawnienie

- użyj standardowego polecenia env() zamiast django_getenv() do konfigurowania serwisu (bez_numeru)

## Bpp 202210.1091 (2022-10-16)

### Naprawione

- popraw literówkę w nazwie kolumny modułu redagowania (bez_numeru)

## Bpp 202210.1090 (2022-10-16)

### Naprawione

- załącz prawidłowo pliki tłumaczeń w pakiecie WHL (bez_numeru)

## Bpp 202209.1089 (2022-10-16)

### Naprawione

- prawidłowe łączenie do kanałów ASGI w sytuacji, gdy nazwa użytkownika zawiera znaki nie-alfanumeryczne lub akcenty (bez_numeru-01)
- prawidłowe wysyłanie listów e-mail w sytuacji gdy tytuł pracy zawiera nowe linie (moduł `zglos_publikacje`) (bez_numeru-02)
- prawidłowo obsługuj pliki dodawane w formularzu zgłoszenia pracy (bez_numeru-03)
- zmiana w powiadamianiu zgłaszających publikację: użyj nie jednostki pierwszego autora do określenia wydziału (a przez to
  osoby do powiadomienia), ale użyj pierwszej nie-obcej jednostki, jeżeli taka występuje, do określenia wydziału (a przez
  to osoby do powiadomienia) (bez_numeru-04)
- poprawne komunikaty przy braku ID autora w autocomplete dla dyscypliny (bez_numeru-05)

### Dokumentacja

- użycie `towncrier` do generowania list zmian (bez_numeru-01)

### Usprawnienie

- pokazuj aktualną funkcję autora po nazwisku w wyszukiwaniu globalnym (bez_numeru-01)
- umożliwiaj większy wybór kolumn przy wyświetlaniu tabelki autorów w module redagowania (bez_numeru-02)
- możliwość szybkiego dodawania zgłoszeń prac użytkowników jako
  wydawnictwo zwarte lub wydawnictwo ciągłe (b/n),
- możliwość porównywania danych prac z CrossRef API po DOI (b/n),
- możliwość importu rekordów z CrossRef API - do nowego rekordu wydawnictwa
  ciągłego (b/n),
- możliwość eksportowania danych z tabeli autora do formatu XLS (b/n),
- popraw błąd wyszukiwarki objawiający się problemami z sortowaniem po polu
  źródło/wydawnictwo nadrzędne (b/n),
- poprawiono błąd wysyłania rekordu do PBN w sytuacji, gdy lokalnie nie istnieje
  instytucja lub osoba (b/n),
- poprawki aplikacji do uruchamiania procesów w tle (b/n),
- nie wyświetlaj przycisku "pokaż w PBN" gdy autor nie ma określonego odpowiednika w PBN (b/n),
- szybsze wyświetlanie listy nazwisk dla odpowiedników PBN dla autora (b/n),
- możliwość wyboru widocznych kolumn w module redagowania (b/n),
- synchronizacja danych z istniejącymi rekordami z CrossRef API (b/n),
- możliwość oznaczenia jednostki jako "koło naukowe" (b/n),
- możliwość oznaczenia afiliacji autora do kierunku studiów (b/n),
- możliwość wymuszenia wysyłania publikacji afiliujących na uczelnię w sytuacji, gdy jednostka
  nie ma odpowiednika PBN UID a jest poprawną, zatrudniającą autorów jednostką uczelni (b/n),
- popraw wyszukiwanie autorów w sytuacji, gdy autor o nazwisku o tym samym początku
  posiada więcej prac naukowych, niż autor o krótszym nazwisku (b/n),
- użyj funkcji do pełnotekstowego wyszukiwania z Django (porzuć .extra) (b/n),
- pozbądź się wyszukiwania wg podobieństwa z modułu redagowania dla wydawców (b/n),

## Zmiany w poprzednich wersjach

Poniżej znajduje się lista zmian w formacie sprzed używania narzędzia `towncrier`.

### 202209.1088

- usunięto moduł generowania drukowanej "Kroniki Uczelni" (b/n),
- obsługa Python 3.10, Django 3.2 (#1115),
- użycie model_bakery zamiast model_mommy (b/n),
- aktualizuj listę charakterów w multiwyszukiwarce na bieżąco (#647),
- obsługa PostgreSQL 14 (#1243),
- aktualizacja biblioteki Celery do 5.2.2 (b/n),
- podgląd edycji schematu opisu bibliograficznego (#898),
- możliwość dopisywania własnych publikacji do bazy danych przez pracowników uczelni (#1237),
- możliwość edycji zgłoszeń publikacji + powiadomienia przez e-mail (#1255),
- nowa grupa użytkowników "zgłoszenia publikacji" - redaktorzy zajmujący się zgłoszeniami
  publikacji (b/n),
- w przypadku pustej grupy użytkowników "zgłoszenia publikacji", wysyłaj informację mailową
  do grupy użytkowników "wprowadzanie danych"
- możliwość wyłączenia wymagania informacji o opłatach w formularzu zgłaszania prac (b/n),
- wyświetlaj "flash messages" dla użytkownika niezalogowanego (b/n),
- włącz język zapytań dla modułu redagowania: autorzy, źródła, jednostki, itp.
  (b/n),
- możliwość eksportu danych wydawnictw ciągłych i zwartych do formatu XLSX (b/n),
- możliwość autoryzacji użytkowników za pomocą protokołu LDAP / ActiveDirectory (b/n),
- wstępna konfiguracja za pomocą django-environ (b/n),
- wszyscy zalogowani użytkownicy którzy chcą uzyskać dostęp do raportów muszą być dodani
  do grupy "generowanie raportów" (b/n),
- formularz zgłaszania publikacji opcjonalnie wymaga zalogowania (b/n),
- możliwość konfiguracji e-mail za pomoca pliku .env (b/n)
- możliwość konfiguracji kont administratora za pomocą pliku .env (b/n),
- usunięty błąd wyszukiwania wydawców w module redagowania po PBN ID (b/n),
- możliwość obliczania slotów za 2023 (b/n),
- zgłaszanie publikacji: mozna dopisywac redaktorow do grupy "zgłoszenia publikacji" aby
  tylko do nich docierały zgłoszenia publikacji, można też dodać ich jako osoby obsługujące
  zgłoszenia dla wydziału (Redagowanie -\> Administracja) aby dostawały e-maile wg wydziału
  pierwszej jednostki autora ze zgłoszenia publikacji (b/n),
- użycie backendu django-celery-email dla wysyłania e-maili out-of-band (b/n),
- logowanie dostępu do serwisu BPP za pomocą django-easy-audit (b/n),

### 202207.1087

- aktualizacja biblioteki do generowania PDF z systemu do wersji WeasyPrint 55.0, dodatkowe
  "uodpornienie" systemu drukującego na przestarzałe certyfikaty SSL na serwerze bpp (#1223),
- wyświetlaj aktualną jednostkę w raporcie slotów - ewaluacja (#1036)
- filtry wracają do raportu slotów - uczelnia (#985)
- możliwość edycji nagłówka strony dla wyświetlania i wydruków po stronie
  użytkownika (#1226)
- możliwość edycji stopki z poziou bazy danych (b/n),
- w sytuacji, gdy kolejność jednostek ustalana jest ręcznie, nie dziel strony
  Struktura -\> Jednostki w module redagowania na podstrony (#1211)
- umożliwiaj wygenerowanie kodu JSON wysyłanego do PBN API z linii
  poleceń -- polecenie `pbn_show_json` (b/n),
- poprawnie wysyłaj strony do PBN API (#1176),
- informacja o aktualnej jednostce w raportach "zerowych" (#1224),
- możliwość pobierania/uruchamiania systemu BPP za pomoca polecenia pipx (#1231),
- przed wyszukiwaniem pełnotekstowym usuń tagi HTML z zapytania (#1222),
- pokazuj w pierwszej kolejności odpowiedniki PBN dla wydawców, które posiadają
  ID ministerialne w module redagowania (#1174)
- pole bazodanowe "aktualny" znika z modelu Autor (b/n),
- pola "aktualna jednostka" oraz "aktualna funkcja" dla modelu Autor mogą mieć
  wartość pustą (null) (b/n),
- poprawiony skrypt odpinający miejsca pracy podczas importu danych
  kadrowych (#1229),
- polecenie przebudowania pola 'aktualna jednostka' dla powiązań autor+jednostka (b/n),
- możliwość wpisywania i eksportowania do PBN danych o kosztach publikacji (#1235),
- możliwość wyszukiwania publikacji w multiwyszukiwarce po aktualnej jednostce autora (#1236),
- ostrzegaj przed zdublowanym PBN UID przy zapisie prac w module redagowania (#1152),
- wyświetlaj opis jednostki na podstronie jednostki (#1217),
- lepsza prezentacja autorów na stronie jednostki przy wykorzystaniu pola "podstawowe miejsce pracy"
  oraz importu danych kadrowych (#1215)

### 202205.1086

- import pracowników: autorzy będą mieli aktualizowane tytuły naukowe przy imporcie,
  pod warunkiem, że tytuł o takiej samej nazwie lub skrócie jak w pliku XLS istnieje również
  po stronie BPP; w sytuacji, gdyby w pliku aktualizacji był
  podany pusty tytuł lub tytuł nie istniejący w systemie BPP, zmiana
  tytułu naukowego autora nie zostanie przeprowadzona (#1033)
- aktualna jednostka: w sytuacji, gdyby autor miał dwa lub więcej przypisań do jednostek
  w tym samym okresie czasu lub w sytuacji gdy daty rozpoczęcia lub zakończenia
  pracy są puste, system w pierwszej kolejności jako aktualną jednostkę
  ustali tą, gdzie autor rozpoczął pracę najwcześniej, zakończył najpóźniej,
  zaś w sytuacji braku jednej lub obydwu tych dat -- ustali jednostkę
  aktualną na tą, która została najpóźniej przypisana, wg numeru ID
  przypisania, zwiększającego się z każdym kolejnym przypisaniem (#1177),
- w REST-API przy eksporcie danych pojawiają się streszczenia z bazy danych,
  wraz z polem języka (#1208),
- poprawiono błąd związany z niepoprawnym wyliczaniem punktów dla prac
  w roku 2022 (#1209),
- raport slotów - ewaluacja pozwala na tworzenie raportów później niż dla
  2021 roku (#1210),
- definiowalna ilość wyświetlanych jednostek na stronę (#1211),
- możliwość ukrycia jednostek podrzędnych na stronie prezentacji danych (#1212),
- możliwość wyszukiwania w multiwyszukiwarce po pierwszej jednostce i po pierwszym
  wydziale (b/n),
- tylko jedno "podstawowe miejsce pracy" dla połączenia autor+jednostka (b/n),
- poprawna obsługa pola importowanego z Excela "podstawowe miejsce pracy" (#1213),
- pokazuj rekordy, którym należy skorygować pole "podstawowe miejsce pracy" oraz
  umożliwiaj jego wyłączenie (b/n),
- ustawiaj 'Aktualne miejsce pracy' autora na podstawie pola 'Podstawowe miejsce pracy' (b/n),
- szybsze i skuteczniejsze dopasowania źródeł przy integracji danych z PBN (b/n),
- polecenie `check_email` znika, korzystamy ze standardowego `sendtestemail` (b/n),
- pokazuj 'Aktualne miejsce pracy' na podstronie przeglądania autora oraz
  w module redagowania (b/n),
- nie pokazuj 'Aktualnego miejsca pracy' na podstronie autora jezeli jest to obca jednostka (b/n),
- import pracowników: umożliwiaj automatyczne przypisywanie obcej jednostki osobom,
  których nie ma w wykazie pracowników (b/n),
- przeglądanie/autor: umożliwiaj wyszukiwanie wyłącznie w jednostkach, w których
  autor ma publikacje (b/n),

### 202202.1085

- pola "kwartyl w SCOPUS" oraz "kwartyl w WoS" dla wydawnictwa ciągłego (częściowa
  implementacja \#1204),
- pola "kwartyl w SCOPUS" oraz "kwartyl w WoS" dla punktacji źródła na dany rok
  (częściowa implementacja \#1203),
- poprawne wykrywanie serwera testowego (#1191),
- ustawiaj nagłówek X-Forwarded-Proto i korzystaj z jego zawartości - celem poprawnego
  generowania linków m.in. w REST API (https zamiast http) (#1180),

### 202201.1083

- licz punktacje dla rozdziałów i monografii z roku 2022 wg reguł dla roku
  2021 (#1200),
- w przypadku uruchomienia na serwerze z nazwą "test" w domenie, ustaw tło na
  zawierające napis "serwer testowy" (#1191),
- wielowątkowy raport genetyczny (#1202),
- edycja tytułu raportu multiwyszukiwarki - teraz może zawierać on dodatkowe linie (#1201).

### 202201.1082

- nie używaj tagów HTML w generowanych raportach 3N (b/n),
- zawężaj raporty 3N do zakresu lat 2017-2021 (b/n),

### 202201.1081

- poprawka błędu związanego z uruchamianiem procedur na serwerze przez django_tee (#1171)
- potencjalna poprawka błędu związanego z jednoczesnym działaniem wielu wątków generujących raporty,
  przebudowujących dane itp. a powstawaniem deadlocks przy przebudowie bazy (#1185),
- wliczaj monografie do limitu 2.2N dla uczelni dla algorytmów liczących 3N (#1198),
- do algorytmu genetycznego wprowadzone zostały epoki - kolejne pokolenia osobników, korzystające z populacji
  rozwiązań obliczonych przez algorytm z poprzednimi ustawieniami (b/n),
- napraw stronę administracyjną django_tee (b/n).

### 202111.1081-rc7

- automatycznie odpinanie publikacji dla raportu genetycznego 3N (#965),

### 202110.1081-rc6

- raporty 3N plecakowy i genetyczny (#965),

### 202110.1081-rc1

- poprawka błędu związanego z importem maksymalnych slotów autora (b/n),
- możliwość złapania logów z poleceń uruchamianych w nocy do bazy danych (#1136),
- raport ewaluacja - upoważnienia (#1083),
- sprawdzanie i ostrzeganie użytkownika przy zapisie rekordów w sytuacji, gdy dane DOI lub WWW
  już istnieją w bazie danych (#1059),
- raport rozbieżności autor-źródło (#1023),
- z kodu usunięto funkcjonalność importu dyscyplin źródeł (#1122),
- możliwość importu streszczeń z rekordów PBN (#1146),
- dołączaj liczbę PK dla raportów wyjściowych 3N (#1159),
- nie bierz pod uwagę autorów bez okreslonych maksymalnych udziałów jednostkowych do raportów 3N (#1158),

### 202110.1081-rc0

- liczba N dla autora staje się ilością udziałów oraz ilością udziałów monografii (#1153),
- możliwość importu udziałów dla autorów z plików XLSX (#1144),
- raport 3N pobiera dane z bazy danych (#1157),
- możliwość dodawania streszczeń do rekordów (#1155),
- możliwość eksportu streszczeń do PBN (#1155),
- możliwość eksportu słów kluczowych do PBN (#1155),
- możliwość pobierania danych autora po PBN UID z modułu redagowania (#1154),
- usuń błąd polegający na nie wysyłaniu rekordu do PBN w sytuacji istniejących już identycznych danych
  w tabeli "Przesłane dane" po wycofaniu jego oświadczeń (#1149),
- usuń błąd polegający na nieprawidłowym importowaniu oświadczeń z PBN po eksporcie rekordu zawierającego
  oświadczenia z datą (pole statedTimestamp) (#1147),

### 202110.1081-beta2

- drobna korekta opisu bibliograficznego - wraca pole "uwagi" (b/n),
- drobna korekta funkcji `strip_html` - w przypadku pustego ciągu znaków, nie podnoś wyjątku (b/n)
- aktualizajca [django-denorm-iplweb](https://github.com/mpasternak/django-denorm-iplweb/) do wersji 0.5.3 -- korekta błędu z deadlockami (b/n),

### 202110.1081-beta1

- poprawiono błąd występujący przy wysyłaniu publikacji do PBN przez panel redagowania, w sytuacji, gdy
  wydawnictwo nadrzędne nie miało odpowiednika PBN UID, a użytkownik nie był autoryzowany (b/n),
- poprawiono bład występujący przy wysyłaniu publikacji do PBN i włączonym kasowaniu oświadczeń,
  w sytuacji, gdy serwer PBN odpowiada statusem 200 ale dokument nie zawiera tresci (b/n),
- usunięto kod odpowiadający za eliminowanie ciągu znaków \[kropka\]\[przecinek\] z opisów bibliograficznych (b/n),

### 202110.1081-beta0

- zmiana określenia z formularza raportu "tylko prace z jednostek uczelni" -\> "tylko prace z afiliacją uczelni"
  (#1094),
- okreslanie liczby N dla autora dla każdej z dyscyplin (#1143),
- poprawne przebudowywanie rekordów przy zmianie szablonu przy pomocy [django-denorm-iplweb](https://github.com/mpasternak/django-denorm-iplweb/) (#1107, \#1135),
- opcja "tylko prace afiliowane" dla raportów: uczelni, wydziału, jednostki i autora (#1092).

### 202110.1081-alpha

- pełnotekstowe wyszukiwanie dla indeksu wydawców, wydawców PBN, wydawnictw zwartych (#1102)
- caching-framework przy użyciu [django-denorm-iplweb](https://github.com/mpasternak/django-denorm-iplweb/) (#1099)
- raport optymalizujący 3N (#1131),
- liczba N dla uczelni dla każdej z dyscyplin (#1131),
- oznaczaj alias wydawcy w nazwie (#1097),
- pozwalaj odszukać aliasy wydawcy w adminie (#1097),

### 202109.1080-beta1

- kasowanie oświadczen dla rekordów z PK=0 z linii poleceń (#1121),
- błąd przy zapytaniu kasowania wszystkich dyscyplin przed wysłaniem do PBN nie zaburza
  dalszej wysyłki rekordu (#1130),
- poprawna obsługa parametru "nie wysyłaj prac z PK=0" dla integratora uruchamianego
  z linii poleceń (#1108),
- poprawne wyświetlanie komunikatu w przypadku próby eksportu pracy z PK=0 (#1108),

### 202109.1080-beta0

- możliwość nadpisywania dyscyplin podczas importu -- wystarczy podać imie i nazwisko istniejacego
  w systemie autora w pliku XLS (#884)
- możliwość zmiany opisu bibliograficznego przez użytkownika (#898),
- możliwośc zmiany tabelki z widokiem publikacji przez użytkownika (b/n),

### 202109.1080-alpha

- przypisywanie dyscyplin za pomocą opcji "rozbieżności dyscyplin" (#909),
- sortowanie opcji multiwyszukiwarki (opcja "Szukaj") (#895),
- polecenie `reset_multiseek_ordering` do resetowania kolejności sortowania do domyślnej (#895),

### 202109.1079

- akcja grupowego wysyłania do PBN w module Redagowania dostepna dla wydawnictwo zwartych (b/n),
- usunięto regresję związaną z polami WWW/DOI/publiczny WWW, polegającą na nie pojawianiu się ich
  wartości w formularzu w module redagowania i nie zapisywaniu się ich (b/n),
- pobieranie po DOI/ISBN zawsze pobiera rekordy z bazy danych PBNu (które to mogły się zmienić w
  tak zwanym międzyczasie w stosunku do lokalnego cache) (b/n),
- normalizuj ISBN zapisywany dla lokalnego cache publikacji PBNu (b/n),
- eksperymentalne wyszukiwanie za pomocą DjangoQL dla wydawnictw zwartych (b/n),
- wyświetlanie linku do wysłanych danych przy komunikacie błędu (b/n),
- łatwe przechodzenie z aliasu do wydawcy nadrzędnego (b/n),
- usunięto błąd który pojawiał się gdy tworzono wydawcę będącym aliasem z przypisaniem poziomów (b/n),
- możliwość wyszukania po konkretnym wydawcy indeksowanym z poziomu rekordu wydawcy w module Redagowania (b/n),
- poprawione tłumaczenie drobnych elementów w panelu Redagowania ("Add" -\> "Dodaj", "Filter" -\> "Filtruj) (b/n),
- poszerzone pole wyszukiwania tekstowego/języka DjangoQL w module redagowania (b/n),
- włącz DjangoQL dla wydawnictw ciągłych (b/n),
- usunięto błąd pojawiający sie w module Redagowania przy wysyłaniu do PBN, gdy wystąpił inny błąd,
  niż autoryzacji lub związany z wysłanymi już danymi (b/n),
- zmiana nomenklatury: publikacja w PBN API -\> publikacja z PBN API (b/n),
- możliwość pobierania prac z PBN API po identyfikatorze PBN UID z Redagowanie -\> PBN API -\> Publikacje -\> Dodaj (b/n),
- możliwość pobierania prac z PBN API po numerze MongoID z pola "Odpowiednik w PBN" (b/n),
- konfigurowalne w obiekcie uczelnia: kasowanie oświadczeń rekordu przed wysłaniem danych do PBN (b/n),
  konfigurowalne nie wysyłanie z automatu prac z PK=0 (b/n),
- liczenie slotów dla roku 2022 (wg algorytmu 2021) (b/n),
- wyłaczono opcje "Dodaj" dla widoczności pól w wyszukiwarce (b/n),
- polecenie 'pbn_importuj_wydawcow', pozwalające pobrać nowe dane z PBN do lokalnego indeksu wydawców (b/n),
- możliwość pobrania źródła przez PBN UID (b/n),

### 202108.1078

- pobieranie pracy z PBNu za pomocą ISBN uwzględnia E-ISBN w sytuacji, gdy ISBN nie jest wypełniony (b/n),
- w przypadku wielu prac z tym samym ISBN, wcisnienie przycisku "pobierz po ISBN" wyświetla je wszystkie (b/n),
- przy wysyłaniu do PBN, w przypadku braku wartości w polu ISBN, weź wartość z pola E-ISBN, jezeli istnieje (b/n),
- przy wysyłaniu do PBN, w przypadku trybu udostępnienia "po publikacji", gdy ilośc miesięcy jest pusta,
  wstawiaj tam cyfrę zero (b/n),
- przy wysyłaniu do PBN "z automatu", w przypadku gdyby po stronie PBN istniał już rekord o takim DOI lub
  ISBN, spróbuj automatycznie pobrać ten rekord i dopasować do wysyłanego (b/n),
- przy eksporcie do PBN, użyj strony WWW wydawnictwa nadrzędnego dla rozdziałów, w sytuacji, gdyby nie miały
  określonej strony WWW (b/n),
- nie pokazuj "publikacje instytucji" w module redagowania w menu (b/n),
- nie wysyłaj artykułów bez zadeklarowanych oświadczeń do PBN (b/n),
- kasowanie oswiadczen kasuje rowniez historie wysłanych danych (b/n),
- narzedzie command-line do PBN: możliwość wysłania wyłącznie błędnych rekordów ponownie, możliwość wymuszonego
  wysłania wszystkich rekordów (b/n),
- kasowanie obiektów SentData przy usuwaniu oświadczeń (b/n),
- poprawka błędu przy wysyaniu rekordów przy odpowiedzi serwera PBN 400 i istniejącym DOI/ISBN (b/n),
- opcja dla narzędzia command-line umożliwiająca wysyłąnie do PBN wyłącznie nowych rekordów (bez
  informacji w tabeli SentData) (b/n),
- nie wysyłaj do PBN, jeżeli rozdział nie ma oświadczeń (b/n),
- rozszerzono zakres wysyłanych prac do PBN przez automatyczne narzędzie zgodnie z w/wym poprawkami (b/n)
- umożliwiaj "odpinanie" dyscyplin (b/n),
- przycisk "pobierz po DOI" pobierający prace z PBNu po adresie DOI,
- lepsze komunikaty błędów w przypadku braku autoryzacji w PBN i kliknięciu przycisku "pobierz po DOI"
  lub "pobierz po ISBN" (b/n),
- nie pozwalaj na wpisanie adresu WWW w pole DOI (b/n),
- nie pozwalaj na wpisanie odnośnika do doi.org w pole WWW (b/n),
- lepsze komunikaty błędu w przypadku braku tokena autoryzacyjnego przy eksporcie do PBN (b/n),
- PBN wysłane dane otrzymują typ rekordu i możliwosć filtrowania/sortowania po nim (b/n),
- poprawki kodu przycisku "Wyślij ponownie" z wyslanych danych PBN (b/n)

### 202108.1077

- widoki PBN API umożliwiają łatwiejsze odnajdywanie rekordów na stronie PBN oraz w serwisie BPP (b/n),
- zwiększ ilosć widocznych prac w multiwyszukiwarce do 25000,
- aktualizuj lokalną kopię oświadczeń przy wysyłce rekordu (b/n),
- wycofywanie oświadczeń instytucji z poziomu modułu "Redagowanie" (b/n),
- przyciski umożliwiające szybkie przechodzenie między modułami PBN API a edycją prac w module "Redagowanie" (b/n)
- możliwość filtrowania rekordów wydanwnictwa zwartego wg posiadania lub nie wydawnicwa nadrzędnego oraz
  wg kryterium bycia lub nie wydawnictwem nadrzędnym dla innego rekordu (b/n),
- przycisk "Pobierz wg ISBN" w module redagowania, do pobierania odpowiedników z PBN po ISBN - interaktywnie
  (b/n),
- matchuj prace po ISBN - wyłącznie rekordy nadrzędne (b/n),
- użyj bardziej efektywnej metody pobierania danych do generowania PDF do raportu autorów (b/n),
- bardziej wydajne pobieranie PBN UID po ISBN (b/n),
- usuwanie wszystkich oświadczeń instytucji z linii poleceń (b/n),

### 202108.1075

- szybsze przeglądanie zawartości bazy w opcji PBN API w module redagowania (b/n),

### 202108.73

- poprawki importu i synchronizacji danych z PBN (b/n),
- możliwość konfiguracji wyświetlanych opcji w multiwyszukiwarce (#896),

### 202108.72

- poprawki matchowania rekordów przy wpisywaniu odpowiedników PBN w module redagowania: szybsze wyszukiwanie
  autorów, instytycji i publikacji, czytelniejsze rekordy instytucji i autorów, możliwość wyszukiwania publikacji
  po PBN ID, DOI, źródeł po PBN ID, ISSN, E-ISSN, książek po ISBN i inne
- pole "język oryginalny" dla tłumaczeń + eksport do PBN,
- jeżeli autor ma identyfikator PBN to nie wysyłaj ORCIDu (błąd o braku po stronie PBN),

### 202107.71

- usunięto pole "data ostatniej aktualizacji dla PBN" (#1061),
- szybsze pobieranie publikacji z profilu instytycji PBN, dokładniejsze matchowanie, pobieranie
  oświadczeń z profilu instytucji PBN, wydajniejsze importowanie do bazy danych danych z PBN (#1088),
- szukaj po tytule w danych wysłanych do PBN (#1086),
- nie wysyłaj ORCID gdy autor nie posiada dyscypliny (#1085),
- wysyłanie wydawnictwo zwartych do PBN (#1044),

### 202106.71

- w przypadku braku daty udostępnienia OpenAccess, wysyłaj rok + pierwszy miesiąc (b/n),

### 202106.70

- szybsze globalne wyszukiwanie (#1067),

- wyszukiwanie jednostek po PBN UID w module redagowania (#1071),

- wyświetlaj płaską listę jednostek przy wyszukiwaniu lub filtrowaniu w module redagowania (#1082),

- eksport PBN: wysyłaj nie-puste oświadczenia, nawet gdy jednostka nie ma ustawionego odpowiednika w PBN (#1070,

- wyświetlaj kolumne "Profil ORCID" dla raportu slotów - ewaluacja (#1075),

- usuń zbędny tekst "jest nadrzędną jednostką dla" (#1074)

- powiązania autorów z dyscyplinami z modułu redagowania:
  - wyświetlają PBN UID i umożliwiają filtrowanie po nim (#1072),
  - eksportują poprawnie wartość ORCID i PBN UID do formatu XLS/CSV (#1072),

- eksport PBN: nie wysyłaj pola 'months' w przypadku trybów opublikowania innych, niż 'po publikacji'
  (#1081)

- eksport PBN: próbuj wysyłać wszystkie ORCIDy, niezależnie czy są po stronie PBN czy nie (wyłącz
  "ciche" wysyłanie autorów z brakującym po stronie PBNu ORCIDem) (#1078),

- eksport PBN: matchuj publikacje również po źródle (#1080),

- eksport PBN: pobieraj wszystkich autorow (#1077) i wszystkie publikacje z PBNu (b/n)

### 202105.67

- usunięcie błędu polegającego na niemożliwości zapisania rekordu gdy w momencie
  tworzenia go dodany był autor z dyscypliną (b/n)
- hierarchia jednostek (#1018),
- raport uczelni (#1028)

### 202105.66

- w przypadku synchronizacji prac z PBN i podwójnego DOI, wyswietlaj komunikat,
- wyłącz raportowanie Sentry dla procesów interaktywncyh (#1064),

### 202105.65

- eksportuj naturalId w danych z PBN (#1063),
- lepsze matchowanie źródeł z PBN (#1064),
- weryfikuj obecnośc ORCID w PBN dla niezmatchowanych autorów (#1054),
- pobieraj wszystkie osoby z PBNu (b/n),
- pole dla wpisania wartości, czy praca występuje w profilu ORCID autora (#1054),
- nie eksportuj oświadczeń dla autorów bez afiliacji (#1055),

### 202105.64

- eksport danych dot. OpenAccess do PBN (#1045),
- możliwosć wyswietlania raportów tylko dla członków zespołu (#1047),
- nie dodawaj automatycznie linków w tytułach prac (#976),
- możliwość ponownej synchronizacji rekordów niepoprawnie wyslanych
  (#1052),
- możliwość wysłania wielu rekordów do PBN z poziomu listy rekordów w module
  redagowania (b/n),
- synchronizacja wysyłania do PBN opcjonalna przy edycji rekordu (#1051),
- edycja autorów może odbywać się niezależnie od edycji "głównego" rekordu
  (#1049),
- ograniczenie maksymalnej liczby autorów edytowanej razem z
  formularzem rekordu do 25,
- lepszy komponent dla określania uprawnień w module administratora (#1048),
- wyszukiwanie po DOI w multiwyszukiwarce, module redagowania, globalnym
  wyszukiwaniu (b/n),
- ostrzeganie o zdublowanych DOI w module administratora (b/n),
- możliwość wyszukiwania po PBN UID w globalnym wyszukiwaniu w module redagowania
  oraz w interfejsie użytkownika (b/n),

### 202104.62

- nie sprawdzaj obecnosci tabel rozbieżnosci dyscyplin przy starcie serwera (b/n),

### 202104.61

- tagi Google Scholar na podstronach publikacji (#993),
- wymiana danych z PBN przez API (#949),

### 202103.60

- pole "Afiliuje" w wyszukiwaniu traci operator "różne od" (#988),
- czasopismom (źródłom) można określać listę dyscyplin naukowych (#863),
- ulepszone linki tekstowe dla rekordów w bazie danych (#1001),
- raport slotów - autor może być eksportowany do PDF bezpośrednio z poziomu
  BPP (b/n),
- korygowanie "starych" linków tekstowych przy założeniu, że ID pracy na końcu
  linku nie uległo zmianie (#1015),
- umożliwiaj filtrowanie rekordów w module redagowania po osobie, która ostatnia
  zmieniała rekord oraz po osobie, która utworzyła rekord (#957),
- raport wyświetlający rozbieżności punktacji IF pomiędzy źródłem a rekordem
  (#1002),
- poprawne wyszukiwanie po słowach kluczowych (#1027),
- konfigurowalne numerki baz danych REDIS (#1026),
- walidacja pola 'Kod' przy edycji dyscyplin naukowych w module redagowania (#1030),

### 202103.59

- poprawnie generuj raporty slotów - uczelnia dla eksportu wszystkich prac (#1010),

### 202103.58

- poprawny link do przykladowego pliku do importu list IF (#1008),
- opis tekstowy artykułów na miniblogu w UI redagowania (#706),
- sortowanie powiązań Autor+Jednostka po dacie zatrudnienia, nie po nazwie (#1006),
- możliwośc wyświetlania wybranych stanowisk autorów dla aktualnych jednostek za nazwiskiem autora
  na stronie prezentacji danych autora (#1005),
- naprawiono błąd związany z przebudowaniem cache po wyłączeniu transakcji (b/n)
- nie licz punktów dla dyscypliny w sytuacji, gdy nie ma żadnych autorów w tej dyscypline
  (k=0) nawet dla progu 1 (#1006),
- prawidłowo formatuj tekstowe opisy obiektu "Poziom wydawcy" w module redagowania (#999),
- pola "od roku", "do roku" i "upoważnienie PBN" oraz kolumna "upoważnienie PBN" w
  raport slotów uczelnia - ewaluacja (#995)

### 202103.57

- limit slotów w raporcie slotów-uczelnia, możliwość wygenerowania wszystkich prac (#997),
- import list IF (#868),
- poprawka importu pól daty z plików XLSX (b/n),
- licz poprawnie punktację w przypadku k=0 (#986),
- rozbij źródło/wydawnictwo nadrzędne i szczegóły na dwie kolumny w raporcie slotów - ewaluacja (#939),

### 202103.56

- wyeliminowano błędy związane z niepoprawnie sformułowanymi zapytaniami w multiwyszukiwarce (b/n),
- wyeliminowano błędy związane z przeszukiwaniem po datach w przypadku operatorów mniejszy/większy/
  mniejszy lub równy/wiekszy lub równy (#982),
- wyeliminowano drobny bład podczas importu dyscyplin (#962),
- raport uczelnia-ewaluacja: jeżeli autor ma punktowane prace w danym roku w danej dyscyplinie, ale w innym
  roku będącym w zakresie raportu autor jest "zerowy", to nie pokazuj go jako zerowego (#984),
- wyeliminowano błąd przebudowy cache poprzez usuniecie 'globalnej' transakcji (#989),
- prawdziwe, indeksowane słowa kluczowe dla wszystkich rekordów, z możliwością edycji oraz przeszukiwania (#883),
- \[API\] słowa kluczowe eksportowane są teraz jako lista, nie jako ciąg znaków (b/n),
- \[raporty\] poprawka błędu uniemożliwiającego wygenerowanie raportu w formacie XLSX podczas gdy
  jeden z nagłówków elementów raporty zawierał w sobie znak "/" (slash) (b/n),
- poprawka błędu związanego z resetowaniem hasła,
- usunięto identyfikator pesel_md5 z systemu,
- import danych kadrowych z plików XLS (#983),
- \[ASGI\] raporty opracowywane w tle powinny przestać gubić komunikaty powiadomień,
- popraw błędy z wyświetlaniem stron z podwójnym znakiem "-" w polu "slug" (#980),
- popraw błędy przy imporcie dyscyplin w sytuacji gdy nie określono pola tytuł naukowy (#885),
- popraw błędy przy wyszukiwaniu jednostek bez wydziału (#964),
- możliwość indywidualnego określenia wliczania do rankingu dla każdego charakteru formalnego
  oraz typu KBN (#973)

### 202102.55

- ograniczenie ilości zapytań przy generowaniu rekordów do API (#981),
- poprawne sortowanie po źródle/wydawnictwie nadrzędnym (#938),
- ORCID i PBN ID w raporcie zerowym (#940),
- umozliwiaj grupową zmianę statusu korekty w module redagowania (#948),
- umożliwiaj tworzenie raportu z wymierną liczbą slotów dla autora (#966),
- opcjonalnie pokazuj autorów zerowych w raporcie slotów-uczelnia (#941),
- pokazuj ORCID w module redagowania przy powiązaniach autor-jednostka (#970),
- optymalizacja algorytmu liczącego dla zadania dużej ilości slotów w sytuacji,
  gdy pracownik jej nie osiąga (b/n),
- poprawne ukrywanie prac w wyszukiwaniu globalnym oraz po wpisanu URL (#950).

### 202101.54

- poprawne wyświetlanie charakteru formalnego dla doktoratów i habilitacji
  w widoku prac (b/n),
- możliwość wyszukania prac z ustawioną strona WWW \[errata\] (#865),
- aktualizacja pakietu django-password-policies-iplweb do wersji 0.8.0 (b/n),
- aktualizacja pakietu django-multiseek do wersji 0.9.43 (b/n),
- lepsze wyszukiwanie wg daty utworzenia rekordu dla zakresu dat (#932),
- wyświetlaj link do PubMedCentral dla prac z PMC ID (#959),
- poprawki pobierania PubMed ID (#958),
- poprawne zawężanie do zakresu punktów PK (#967),
- katalog cache ma nazwę z numerem wersji (#961),
- raport slotów uczelnia wg algorytmu plecakowego (#923),
- ustawienie ukrywania publikacji na podglądzie i w wyszukiwaniu globalnym (#950),
- w multiwyszukiwarce w polu "Wydawnictwo nadrzędne" pokazuj wyłącznie rekordy
  będące już wydawnictwami nadrzędnymi dla rekordów (#953).

### 202101.53

- poprawne opisy powiązań autora z dyscypliną w module redagowania (#686)
- zezwalaj na więcej, niż jedną pracę doktorską dla autora (#873)
- pełne BPP ID na stronie pracy (#951)
- możliwość wyszukania prac z ustawionym DOI (#864)
- możliwość wyszukania prac z ustawioną strona WWW (#865)
- opcjonalnie traktuj jako slot zerowy prace z PK=5 (#877)
- wygodny podgląd powiązań autora z dyscypliną w module redagowania (b/n)
- możliwość eksportu danych dyscyplin autorów w formacie XLS (#893)
- wyświetlanie rekordów powiązanych dla wydawnictw zwartych (#897)
- wyszukiwanie rekordów powiązanych dla wydawnictw zwartych (#897)

### 202101.52

- raport slotów - autor umożliwia zbieranie "do N slotów" dla autora (b/n),
- konfigurowane wartości domyślne dla daty w formularzach (#947)
- wyszukiwanie pełnotekstowe uwzględnia myślniki (#851)
- poprawne wyszukiwanie po polu "Licencja OpenAccess ustawiona" (#934)
- możliwość wyszukiwania po polu "charakter formalny ogólny" (#933)
- poprawne wyszukiwanie w polach numerycznych (#913)
- możliwość powiązania zewnętrznej bazy danych również dla wydawnictwo zwartych (#935)
- poprawne działanie funkcjo restartującej hasło na produkcji (#936)

### 202012.51

- zbieranie slotów dla autora za pomocą algorytmu plecakowego (b/n),
- ukrywanie statusów korekt w multiwyszukiwarce (#942),
- ukrywanie statusów korekt przy obliczaniu slotów -
  liczenie punktów za sloty w zależności od ustawienia statusu korekty (#945),
- ukrywanie wybranych statusów korekt w rankingach (#946),
- ukrywanie wybranych statusów korekt w raortach (#943),
- ukrywanie wybranych statusów korekt w API (#946),

### 202011.50

- prawidłowe obliczanie punktów dla tłumaczeń (#931)

### 202011.49

- podczas obliczania slotów dla liczby autorów z dyscypliny nie uwzględniaj autorów
  z odznaczonym polem "afiliuje" (#927)
- pole "pseudonim" dla autora (#921)
- wyświetlanie wewnętrznego ID autora na podstronie autora (b/n),
- możliwość otwarcia strony autora po ID za pomocą linku /bpp/autor/{ID}/ (b/n),
- prawidłowe obliczanie punktów dla referatów (#930)

### 202009.48

- umożliwiaj konfigurację domyślnych wartości parametrów dla
  wybranych formularzy oraz wyświetlanie dowolnego tekstu HTML przed i
  po formularzach (#922)
- zamiast zbierać prace na minimalny slot, zbieraj prace do osiągnięcia maksymalnego
  slotu: usunięta zostaje opcja "minimalny slot" oraz "wyświetlaj prace poniżej minimalnego
  slotu", dodana zostaje opcja "maksymalny slot" (#917)
- licz sloty dla roku 2021 jak dla roku 2020 (#925)
- poprawka błędu edycji wydawców (#925)

### 202008.47

- ograniczaj wyświetlanie do 20 tys rekordów przy braku zapytania w wyszukiwarce (b/n),

### 202008.46

- możliwość przypisywania grantów rekordom (b/n),
- możliwość przypisywania elementów repozytoryjnych (plików) rekordom (b/n),

### 202008.45

- backend cache zmieniony na django-redis-cache (wcześniej: pylibmc) (b/n),

### 202008.43

- lepszy silnik notyfikacji dynamicznych (channels+ASGI+uvicorn) (b/n),
- import danych o dyscyplinach autorów z plików DBF (b/n),
- dodatkowe pola "rodzaj autora" oraz "wymiar etatu" (b/n),
- import danych grantów, nr odbitek i liczne drobne poprawki importu DBF (b/n),

### 202007.41

- poprawione regenerowanie opisów bibliograficznych (#875)
- prawidłowe renumerowanie kolejności z poziomu polecenia nawet w sytuacji gdy afiliacja
  autora przypisana jest niepoprawnie (afiliuj="tak" przy obcej jednostce) (b/d)
- prawidłowe wyszukiwanie wydawnictw nadrzędnych w module redagowania (#882)

### 202006.40

- poprawne importowanie niektórych akcentowanych znaków z plików DBF (n/d),
- zamień pola "szczegóły" i "informacje" przy imporcie (#857)
- opcjonalna walidacja pola "Afiliowana" przy przypisaniu autora do rekordu
  za pomocą zmiennych środowiskowych (n/d),
- dodatkowe pole "nie eksportuj do API" dla rekordów wydawnictw zwartych, ciągłych,
  patentów, prac doktorskich i habilitacyjnych.

### 202006.39

- prace habilitacyjne i patenty w API (#859)
- nie importuj pola źródła 200C w przypadku importu DBF dla prac z redaktorami (#797)
- przy imporcie z plików DBF ustawiaj to samo ID jednostki co po stronie DBF (n/d)
- przy imporcie plików DBF poprawnie importuj wartości niepoprawnie zapisane w DBF (#876)
- upoważnienie PBN - pole (#840)

### 202006.38

- procedura serwerowa do wycinania wartości pola ISBN z pola "Uwagi" (#796)
- poprawione wycinanie numerów i suplementów (#845)
- lepszy opis dla rekordów z wydawnictwem nadrzędnym - oznaczenie wydania dla rozdziałów (#843)
- charakter formalny dostaje nowe pole - charakter ogólny (książka/rozdział/artykuł) (wynika z \#843)
- wyświetlaj informacje o czasie udostępnienia OpenAccess w API (#861)

### 202005.37

- eksport promotora w pracach doktorskich w API (b/n),
- pole "oznaczenie wydania" (#843),
- poprawnie importuj ilość stron dla monografii dla plików DBF (#847),
- lepsze przypisywanie grup punktowych w imporcie DBF (b/n),

### 202005.36

- poprawki importu rekordów z plików DBF oraz procedur wycinających
  dane na temat numeru i tomu (#845)
- import z plików DBF zachowuje oryginalne numery ID (b/n),
- eksport prac doktorskich w API (b/n),

### 202004.35

- filtrowanie po roku publikacji w API (#844)

### 202004.34

- zmiany nazw kolumn raportu ewaluacji (#830)
- dodatkowe pola metryczki rekordu oraz sumowanie w XLS w raportach slotów
  (#829),
- rozszerzanie listy źródeł przy imporcie plików DBF (b/n),
- nie wymagaj wydziału przy eksporcie do PBN - eksportuj całą uczelnię (#828)
- wygodniejsze sortowanie wydziałów w module redagowania oraz możliwość
  ręcznego sortowania jednostek (#802)

### 202004.33

- eksport pola public-uri do PBNu eksportuje w pierwszej kolejnosci adres publiczny,
  w drugiej - płatny, adresy generowane na podstawie PubMedID nie są już wysyłane (#834)
- eksportowane jest pole book-with-chapters do PBN (#824)
- nie usuwaj spacji przed kropką przy imporcie publikacji (b/n),

### 202004.32

- filtrowanie po charakterze formalnym w API (b/n)

### 202004.31

- filtrowanie po dacie w REST API dla obiektów Autor,
  Wydawnictwo_Ciagle, Wydawnictwo_Zwarte, Zrodlo (b/n),
- dodatkowe pola ISSN / EISSN w REST API (b/n),
- eksportuj identyfikator ORCID autora do PBN, datę modyfikacji rekordu
  dla wydawnictw, datę dostępu dla OpenAccess (#824)

### 202003.29

- Django 3.0 (b/n),
- REST API (b/n),
- narzędzie do dzielenia "podwójnych" wydawców po imporcie (b/n)

### 202003.27

- napraw błąd importu pliku dyscyplin uniemożliwiający zmianę zaimportowanych już
  dyscyplin (b/n),
- drobne poprawki zachowania admina (nie wyświetlaj listy tabel z importem danych z
  pliku DBF jeżeli nie są zaimportowane, nie pozwalaj na usuwanie własnego konta,
  nie pozwalaj na usunięcie ostatniego konta superużytkownika, nie wyświetlaj
  komunikatu błędu gdy próbujemy dopisać rekord z powiązaniem autora do rekordu
  w sytuacji gdy nie podano jednostki) (b/n),

### 202003.26

- wyświetlaj również wydawnictwa zwarte w raporcie slotów - ewaluacja (b/n),
- skracaj listę autorów gdy powyżej 100 znaków dla widoku HTML w raporcie slotów - ewaluacja (b/n),
- umożliwiaj filtrowanie raportu slotów - ewaluacja (b/n),

### 202003.25

- wyświetlaj kolumnę z ilością wszystkich autorów w raporcie slotów - autor (#807)
- wyświetlaj mniejsze czcionki w raporcie slotów - autor
- raport slotów - ewaluacja (#809)

### 202003.23

- wyświetlaj dodatkowe kolumny w raporcie slotów - autor (#807)

### 202003.22

- regresja: błędy raportu slotów (#811)

### 202003.21

- regresja: wyszukuj po polu "Dostęp dnia (wolny dostęp)" (#815)
- regresja: wyszukuj prawidłowo prace w obcych jednostkach (#816) + poprawki
  wydajności,
- ustalaj obcą jednostkę w uczelni przy imporcie (b/d),
- nie pozwalaj na ustalenie nie-obcej jednostki jako obcej dla uczelni (b/d),
- regresja: wyszukuj prawidłowo prace w obcych jednostkach (#816)
- poprawnie wyszukuj przypisania autora do dyscypliny w multiwyszukiwarce (b/d),
- mniejsza ilość zapytań o grupy użytkownika w redagowaniu (b/d),

### 202003.20

- ORCID i PBN ID w raport slotów - uczelnia (#808),
- wyświetlanie numeru PBN ID na stronie autora (b/n),
- licz sloty tylko dla autorów afiliowanych (#810)
- w przypadku zaznaczenia opcji 'afiliuje' przy obcej jednostce, zgłaszaj błąd (b/n),
- operatory do multiwyszukiwarki: afiliuje TAK/NIE, dyscyplina ustawiona TAK/NIE,
  obca jednostka TAK/NIE (umożliwia zapytania z \#816, \#817, \#814, \#815)

### 202003.19

- import pliku DBF nie dzieli tytułu po znaku równości na oryginalny i pozostały (b/n),
- autorom przypisanym do rekordów patentów można przypisywać dyscypliny naukowe (b/n),
- aktualizacja pakietów zależnych z przyczyn bezpieczeństwa (bleach3) (b/n),
- eksport PBN: eksportuj prace z PK większym, niż 5 (poprzedni warunek: większe lub równe) (b/n),
- aliasy wydawców (b/n),
- tworzenie źródła wprost z formularza dodawania wydawnictwa ciągłego w module redagowania (#800),
  tak utworzone źródło dostanie zawsze rodzaj źródła równy: periodyk,
- wyświetlanie PubMed ID, PMC ID oraz ISBN i ISSN w opisie bibliograficznym (#801, \#799),

### 202002.18

- wyświetlaj lata dla raportu zerowego w jednej kolumnie (#812)
- nie uwzględniaj wpisów dyscyplin bez punktacji w raporcie zerowym (#785)
- umożliwiaj oddzielne zarządzanie widocznością raportu slotów zerowych (#785)
- nie dodawaj pola 103 do konferencji przy imporcie DBF (#794)
- akceptuj podwójnych autorów przy imporcie DBF (#792)
- poprawnie rozpoznawaj formę główną autora (#806)
- poprawnie importuj z plików DBF numery stron i pola szczegółów (#795, \#796)

### 202002.17

- umożliwiaj poprawne wylogowanie użytkownika z systemu, bez wyświetlania strony błędu (#714)
- nie zgłaszaj awarii dla eksportu XLS pustych skoroszytów dla raportu slotów - autor (#782)
- umożliwiaj poprawne resetowanie hasła użytkownika (#675)
- napraw błąd w wyszukiwaniu pełnotekstowym (#683)

### v202002.16

- raport slotów "zerowy", pokazujący autorów z zadeklarowaną dyscypliną, ale bez prac w tej
  dyscyplinie (#785)

### v202002.15

- rezygnacja z Pipfile na rzecz pip-tools
- rezygnacja z Raven na rzecz sentry-sdk
- zmiany eksportu do PBN:
  - wyrzucono pole eksport-pbn-size,
  - wyrzucono pole employed-in-unit dla autorów/redaktorów,
  - wykasowano pola "other-contributors", generują się wszyscy autorzy (również obcy)
  - dla książek pod redakcją generują się wszyscy redaktorzy oraz nie generują się autorzy rozdziałów
  - dla książek i rozdziałów generują się tylko publikacje z punktacją PK\>5

### v202001.14

- poprawiony błąd związany z obliczaniem punktów dla dyscyplin z dziedziny nauk humanistycznych, etc.
  (sentry:BPP-UP-8Q)

### v202001.12

- poprawne obliczanie punktacji dla dyscyplin z dziedziny nauk humanistycznych, społecznych i teologicznych (#775)
- mniejszy rozmiar pliku wynikowego (whl)
- usunięto minimalną ilośc slotów dla raportu slotów - uczelnia (#781)
- rozbijanie raportu slotów - uczelnia na jednostki i wydziały (#784)

### v201911.9

- import baz danych z systemów zewnętrznych
- równolegle działające polecenie rebuild_cache, przyspieszające czas nocnej przebudowy cache bazy

### v201910.7

- niezwykle eleganckie tabele w XLS wraz z opisem (#766)
- bardziej widoczny indeks wydawców w module redagowania (#771)
- uwzględniaj prace posiadające 100 punktów PK dla "Monografia – wydawnictwo poziom I" (#770)
- klikalny tytuł pracy w raporcie slotów (#772)
- raport slotów z możliwością podania parametru poszukiwanej ilości slotów i opcjonalnym
  wyświetlaniem autorów poniżej zadanego slotu (#765)
- nie licz slotów dla prac wieloośrodkowych (typ MNiSW/MEiN=PW) (#761)
- zmiana nazwy kolumny "PKdAut" na "punkty dla autora" (#754)
- wyświetlaj punkty PK w raporcie autora (#769)
- nie kopiuj linku do płatnego dostępu w opcji "tamże" (#722)
- konfigurowalne "Rozbij punktację na jednostki" dla rankingu autorów (#750)

### v201910.6

- możliwość niezależnego ustalenia opcji widoku raportów "raport slotów - uczelnia" i "raport slotów - autor"
- poprawne kasowanie wcześniej zapisanej informacji o slotach i punktach
- poprawki pobierania arkuszy XLS dla raportu slotow - poprawnie eksportowane liczby, szerokośc kolumn

### v201910.5a0

- raport slotów - uczelnia: eksport do XLS bez tagów HTML, możliwość filtrowania
- usunięto zdublowaną tabelę dla raportu slotów autorów

### v201910.1a0

- tabelki z możliwością eksportu XLS - punkty i sloty dla autorów i uczelni

### v201909.0001-alpha

- przełączenie na system wersji numerowanych od kalendarza (calver, \#746)
- opcje wyświetlania raportu slotów i tabelki z punktacją slotów na podstronie pracy -- dla wszystkich,
  tylko dla zalogowanych lub dla nikogo.
- nie licz slotów dla punkty PK = 0 dla wydawnictw ciągłych
- możliwość umieszczenia dowolnego tekstu przed i po liście autorów w opisie bibliograficznym

### 1.0.31

- drobne poprawki zmiany nazwy raportu slotów

### 1.0.31-dev3

- w przypadku braku wpisanej wartości w pole "liczba znakow wydawniczych", do paczek dla PBN
  wrzucaj wartosc 0 (zero). Pole wg Bibliotekarzy nie jest już wymagane przez Ministerstwo,
  zas oprogramowanie PBN na ten moment jeszcze tego pola wymaga.
- kolumna z PK dla raportu slotów
- poprawiono matchowanie autorów dla importu dyscyplin w sytuacji szukania autora po tytule
  naukowym (#742)

### 1.0.31-dev2

- polecenie do automatycznego przypisywania dyscyplin - dla autorów, którzy mają przypisaną tylko
  jedną dyscyplinę dla danego roku, można za pomocą polecenia command-line przypisać z automatu
  tą dyscyplinę do wszystkich ich prac, które nie mają przypisanej dyscypliny
- raport slotów

### 1.0.31-dev1

- nie wymagaj ilości znaków wydawniczych od rozdziałów i monografii przy eksporcie dla PBN
- połącz 3 pola obiektu Charakter Formalny: "Artykuł w PBN", "Rozdział w PBN", "Ksiażka w PBN" w jedno
  pole "Rodzaj dla PBN", które to może przyjąć jedną z 3 powyższych wartości; wcześniejszy model umożliwiał
  eksportowanie jednego charkateru formalnego jako rozdział bądź książka, jednakże po usunięciu
  warunku dotyczącego liczby znaków wydawniczych, niektóre rekordy mogłyby w takiej sytuacji być
  eksportowane więcej, niż jeden raz.
- konfigurowalne podpowiadanie dyscypliny autora (w sytuacji gdy ma tylko jedną na dany rok) podczas
  przypisywania autora do rekordu publikacji; zmiana konfiguracji za pomoca obiektu 'Uczelnia' (#728),
- poprawka błędu gdzie dla autorow z dwoma dyscyplinami była podpowiedź dyscypliny a nie powinno jej byc
  (#729)
- rozbicie pliku test_admin.py na klika mniejszych celem usprawnienia efektywności testow uruchamianych
  za pomocą pytest-xdist (na wielu procesorach)

### 1.0.31-dev0

- liczenie punktów i slotów dla wydawnictw zwartych
- "charakter dla slotów" dla charakteru formalnego
- informacja o możliwości (lub niemożliwości) policzenia punktów dyscyplin dla rekordu w panelu administracyjnym

### 1.0.30-dev3

- "rozbieżności dyscyplin" - moduł umożliwiający podejrzenie różnic pomiędzy dyscyplinami
  przypisanymi na dany rok dla autora a dyscyplinami przypisanymi do rekordów
- lepsza obsługa kolejki cache

### 1.0.30-dev2

- poprawki drobnych błędów

### 1.0.30-dev1

- drobne poprawki

### 1.0.30-dev0

- poprawki

### 1.0.29-dev3

- wyświetlanie informacji o punktacji dla dyscyplin i slotach

### 1.0.29-dev2

- powiązanie rekordu publikacji z autorem pozwala również wprowadzić informację
  na temat dyscypliny

### 1.0.29-dev1

- umożliwiaj konfigurację opcji "pokazuj liczbę cytowań na stronie autora",
- poprawione kasowanie patentów
- poprawne wyszukiwanie po dyscyplinach
- procent odpowiedzialności za powstanie pracy wyświetla się na podstronie pracy

### 1.0.28

- poprawki importu dyscyplin: lepsze dopasowywanie autora z jednostką z pliku wejściowego
  do danych w systemie
- poprawiony błąd importu dyscyplin utrudniający poprawne wprowadzenie pliku do bazy
- możliwość wyszukiwania przez ORCID w multiwyszukiwarce oraz w globalnym wyszukiwaniu
- numer ORCID staje się unikalny dla autora

### 1.0.27

- dyscyplina główna i subdyscyplina wraz z procentowym udziałem
- możliwość identyfikowania autorów po ORCID przy imporcie dyscyplin
- nowy plik z przykładowymi informacjami dla importu dyscyplin,
- możliwość przypisywania rodzaju kolumny przy imporcie dyscyplin,
- możliwosć wprowadzania procentowego udziału odpowiedzialności autora w powstaniu
  publikacji
- Django 2.1

### 1.0.26

- wyszukiwanie zaawansowane: gdy podane jest imię i nazwisko ORAZ np jednostka lub
  typ autora, wyniki będą poprawne tzn związane ze sobą (autor + afiliacja), a nie
  tak jak do tej pory pochodzące z dowolnych powiązań autora do rekordu,
- nowy operator dla pól autor, jednostka, wydział, typ odpowiedzialności "równy+wspólny",
  który zachowuje się tak, jak do tej pory zachowywał się operator "równy". Gdy chcemy
  znaleźć rekordy wspólne opublikowane przez dwóch lub więcej autorów/jednostki/wydziały,
  gdy chcemy znaleźć rekordy, które np. mają typ autora "redaktor" i "tłumacz" - korzystamy
  z tego operatora; gdy chcemy znaleźć prace autora afiliowane na konkretną jednostkę,
  korzystamy z operatora "równy"
- kosmetyka wyświetlania szczegółów rekordu: pole "Zewnętrzna baza danych", justowanie
  nagłówków do prawej strony.
- wyszukiwanie: prawidłowo obsługuj zapytania o rekordy zarejestrowane
  w kilku zewnętrznych bazach danych

### 1.0.27-alpha

- obsługa punktacji SNIP

### 1.0.25

- mniejsza wielkość tytułu na wydruku z opcji "Wyszukiwanie" (#632)
- tytuł naukowy autora nie wchodzi do elementu opisu bibliograficznego rekordu
  (#633)
- możliwość określania drzewiastej struktury dla charakterów formalnych - określanie
  charakterów nadrzędnych, wraz z możliwością wyszukiwania z uwwzględnieniem
  tej struktury (#630)
- możliwość określenia dla rankingu autorów, aby wybierane były jedynie prace
  afiliowane na jednostkę uczelni (= czyli taką, która ma zaznaczone "skupia
  pracowników" w module Redagowanie - Struktura) (#584)

### 1.0.23

- możliwość skonfigurowania, czy na wydrukach z "Wyszukiwania" ma pojawiać się logo
  i nazwa uczelni oraz parametry zapytania (#603)
- poprawki wydruków - mniejsza czcionka i marginesy (#619)
- ukryj liczbę cytowań dla użytkowników niezalogowanych w wyszukiwaniu; dodaj raporty
  z opcjonalnie widoczną liczbą cytowań (#626)
- pozwalaj na określanie szerokości logo na wydrukach przez edycję obiektu "Uczelnia"
- automatycznie dodawaj ciąg znaków "W: " dla opisu bibliograficznego wydawnictwa
  zwartego (#618)
- wyszukiwanie po liczbie autorów, możliwość wyszukiwania rekordów bez uzupełnionych
  autorów (#598)
- możliwość sortowania przy użyciu pól liczba autorów, liczba cytowań, data ostatniej
  zmiany, data utworzenia rekordu i innych (#589)
- kropka na końcu opisu bibliograficznego, prócz rekordów z DOI (#604)
- definiowana ilość rekordów przy której pojawia się opcja "drukuj" i "pokaż wszystkie"
  dla użytkowników zalogowanych i anonimowych, poprzez edycję obiektu Uczelnia (#610)
- możliwość podglądania do 100 rekordów wydawnictw zwartych i ciągłych powiązanych
  do konferencji
- możliwość jednoczasowej edycji do 100 rekordów powiązań autora i jednostki w module
  redagowanie, przy edycji obiektu Jednostka

### 1.0.21

- możliwość ustalenia domyślnej wartości pola "Afiliuje" dla rekordów wiążących
  rekord pracy z rekordem autora
- możliwość wyszukiwania po liczbie cytowań; wyświetlanie liczby cytowań w tabelkach
  wyszukiwania
- możliwość pokazywania liczby cytowań w rankingu autorów z opcjonalnym ukrywaniem
  tego parametru za pomocą modułu redagowania (opcje obiektu Uczelnia)
- możliwość pokazywania liczby cytowań na podstronie autora z opcjonalnym ukrywaniem
  tego parametru za pomocą modułu redagowania (opcje obiektu Uczelnia)
- poprawiono błąd powodujący niewłaściwe generowanie eksportów PBN dla rekordów książek
  w których skład wchodziło powyżej 1 rozdziału (#623)
- poprawne wyświetlanie raportów jednostek i wydziałów, zgodne z ustawieniami
  obiektu "Uczelnia"
- poprawne eksportowanie do PBN konferencji indeksowanych w WOS/Scopus (#621)
- poprawione generowanie plików XLS w niektórych środowiskach (#601)
- możliwość określania rodzaju konferencji w module redagowanie: lokalna, krajowa,
  międzynarodowa oraz wyszukiwania po typach konferencji (#620)

### 1.0.20

- możliwość wyszukiwania nazwiska autora dla pozycji 1-3, 1-5 oraz dla ostatniej
  pozycji - dla użytkowników zalogowanych

### 1.0.19

- możliwość globalnej konfiguracji sposobu wprowadzania powiązań autorów z rekordami

### 1.0.18

- obsługa API WOS-AMR od Clarivate Analytics
- lepsze wyświetlanie rekordu patentu w widoku rekordu
- poprawka formularza edycji autorów powiązanych z rekordem w module redagowania -
  obecnie edycja odbywa się za pomocą formularzy poziomych, co zwiększyło czytelnosć
- możliwość oznaczania i wyszukiwania rekordów indeksowanych w zewnętrznych bazach danych
  (np. WoS, Scopus) dla wydawnictw ciągłych
- nazwa konferencji zawiera etykietę "WoS" lub "Scopus" w przypadku, gdy konferencja
  jest indeksowana,
- eksport PBN działa poprawnie w przypadku podania tej samej daty w polu "od" i "do"
- ukrywanie pól w "wyszukiwaniu" oraz brak dostępu do raportów zgodnie z ustawieniami
  systemu dokonanymi w module "Redagowanie"

### 1.0.17

- import i wyszukiwanie dyscyplin naukowych

### 1.0.16 (2018-03-20)

- błąd wyświetlania strony w przeglądarce Edge został naprawiony,
- data ostatniej modyfikacji dla PBN wyświetla się dla zalogowanych użytkowników

### 1.0.15 (2018-03-07)

- dodatkowe pole dla typu odpowiedzialności, umożliwiające mapowanie charakterów
  formalnych autorów na charaktery formalne dla PBN
- nowe pola dla patentów: wydział, rodzaj prawa patentowego, data zgłoszenia,
  numer zgłoszenia, data decyzji, numer prawa wyłącznego, wdrożenie.
- impact factor dla Komisji Centralnej ma 3 pola po przecinku (poprzednio 2)
- zmiana sposobu nawigacji na menu na górze ekranu,
- wyszukiwanie zyskuje nową szatę graficzną i animacje.

### 1.0.4 (2018-02-13)

- poprawienie błędu wyszukiwania autorów w przypadku, gdy w wyszukiwanym
  ciągu znajdzie się spacja,
- zezwalaj na dowolną wartość zapisanego imienia i nazwiska w module
  redagowania,
- umożliwiaj wyszukiwanie po pierwszym nazwisku i imieniu (pierwszy autor,
  redaktor, etc)

### 1.0.1 (2018-01-01)

- wyświetlanie danych OpenAccess na widoku pracy,
- wyświetlanie DOI w opisach bibliograficznych, raportach oraz widoku pracy,
- poprawiony błąd budowania zapytania SQL na potrzeby wyszukiwania pełnotekstowego

### 0.11.112 (2017-12-09)

- wyszukiwanie konferencji w globalnej nawigacji modułu redagowania

### 0.11.111 (2017-11-16)

- poprawiony błąd związany z wyborem pola "tylko prace z afiliowanych jednostek"
  występujący w formularzu raportu autorów
- optymalizacja wyświetlania podstrony jednostki w przypadku, gdy zawiera
  ona więcej, niż 100 autorów.

### 0.11.109 (2017-11-14)

- możliwość przejścia do panelu redagowania z każdej strony serwisu, gdzie
  tylko ma to sens (jednostki, autorzy, artykuły, wydziały),
- kosmetyczne poprawki wyświetla raportów,
- poprawiony błędny warunek dla funkcji raportu autorów "uwzględniaj tylko
  prace afiliowanych jednostek uczelni",

### 0.11.107 (2017-11-12)

- opcja "Stwórz autora" tworzy domyślnie autora niewidocznego na stronach
  jednostek, kapitalizując nazwiska,
- poprawiono błąd powodujący niepoprawne działanie funkcji usuwania
  pojedynczych rekordów z wyników wyszukiwania.

### 0.11.106 (2017-11-10)

- możliwość łatwego przechodzenia z formularza edycji w module redagowania do
  stron WWW dostepnych dla użytkownika końcowego
- \[kod\] generowanie opisu bibliograficznego autorów za pomocą systemu
  templatek Django; usunięcie kodu generowania opisu bibliograficznego
  autorów za pomocą własnych tagów,
- pole "Pokazuj na stronach jednostek" dla Autorów staje się polem "Pokazuj"
  i określa widoczność autora na stronie jednostki oraz w "Rankingu autorów"

### 0.11.104 (2017-11-08)

- usunięto błąd uniemożliwiający edycję już zapisanego autora w rekordach
  wydawnictwa ciągłego i zwartego

### 0.11.103 (2017-11-06)

- od tej wersji, dla wydawnictw zwartych, gdzie określone jest wydawnictwo nadrzędne,
  nie ma już potrzeby uzupełniania pola "Informacje", gdyż system w opisie
  bibliograficznym użyje tytułu wydawnictwa nadrzędnego,
- miniblog - możliwość umieszczenia aktualności na pierwszej stronie serwisu.
- obsługa przycisku "Uzupełnij rok" dla wydawnictwa zwartego (uzupełnia dane
  na podstawie pola "Szczegóły" bądź z "Wydawnictwo nadrzędne") oraz dla
  wydawnictwa ciągłego (uzupełnia dane na podstawie pola "Informacje").

### 0.11.101 (2017-11-03)

- opcjonalne uwzględnianie prac spoza jednostek uczelni w raportach autorów,
- naprawiono działanie konektora OAI-PMH,
- "prawdziwa" funkcja "pozostałe prace" dla raportów,
- poprawione wyświetlanie rekordów (poprawna obsługa tagów "sup" i "sub"
  w opisach bibliograficznych).

### 0.11.90 (2017-09-23)

- opcjonalne rozbicie na jednostki i wydziały w rankingu autorów
- możliwość ukrycia pola "Praca recenzowana"
- poprawki wyświetlania podstron autora i jednostki

### 0.11.77 (2017-09-19)

- poprawiono liczenie punktacji sumarycznej w rankingu autorów
- poprawiono wyszukiwanie dla podanych jednocześnie par autor + jednostka
- poprawki wydajności wyszukiwania

### 0.11.55 (2017-08-30)

- domyślne sortowanie rankingu autorów
- obsługa PostgreSQL 9.6

### 0.11.53 (2017-08-29)

- poprawiony błąd eksportowania plików XLS i DOCX utrudniający ich otwieranie
- poprawiony błąd wyszukiwania dla pola "Źródło"
- opcjonalne ukrywanie elementów menu serwisu dla użytkowników zalogowanych
  i niezalogowanych

### 0.11.50 (2017-08-23)

- poprawiony błąd uniemożliwiający sortowanie w rankingu autorów
- tabela rankingu autorów stylizowana podobnie jak inne tabele w systemie
- możliwość eksportowania rankingu autorów oraz raportów autorów, jednostek i
  wydziałów w różnych formatach wyjściowych (m.in. MS Excel, MS Word, CSV)

### 0.11.43 (2017-08-15)

- możliwość zmiany wyglądu kolorystycznego systemu
- nowy framework raportów oparty o zapytania w języku DSL, obsługiwany
  w pełni przez użytkownika końcowego
- konfigurowalny czas długości trwania sesji - możliwość wybrania, jak długo
  system czeka na reakcję użytkownika przed automatycznym jego wylogowaniem
- autorzy przy wyszukiwaniu przez globalną nawigację oraz w module "Redagowanie"
  wyświetlani są zgodnie z ilością publikacji w bazie
- możliwość automatycznego utworzenia autora i serii wydawniczej
  podczas wpisywania rekordu - bez konieczności przechodzenia do innej częsci
  modułu redagowania
- opcja resetu hasła w przypadku jego zapomnienia
- konfigurowalny czas do przymusowej zmiany hasła, konfigurowalny moduł
  zapamiętujący ostatnio wpisane hasła oraz konfigurowalna ilość
  ostatnio zapamiętanych haseł

### 0.11.19 (2017-07-15)

- do rekordu powiązania autora z wydawnictwem (zwartym, ciągłym lub patentem)
  dochodzi pole "afiliowany", domyślnie mające wartość 'PRAWDA'. Należy je
  odznaczyć w sytuacji, gdyby autor danej publikacji zgłosił powiązanie
  do jednostki będącej w strukturach uczelni w której jest zatrudniony jednakże
  jednoczasowo do tej publikacji zgłosił inną jednost
- do rekordu wydawnictwa zwartego, ciągłego, patentu, pracy doktorskiej i
  pracy habilitacyjnej dochodzą pola "strony", "tom" i "numer zeszytu":
  - w sytuacji, gdy są wypełnione, to ich wartości są używane do eksportu PBN,
  - w sytuacji, gdy są niewypełnione, system spróbuje wyekstrahować te dane z
    pól "szczegóły" i "informacje" analizując ciągi znaków, poszukując ciągów
    takich jak "vol.", "t.", "r.", "bd." dla tomu, "nr", "z.", "h." dla numeru
    zeszytu, "ss." lub "s." dla stron, "b. pag." dla braku paginacji,
  - podczas edycji rekordu w module "redagowanie" pola te zostaną uzupełnione
    przez system na podstawie pól "szczegóły" i "informacje" gdy użytkownik
    kliknie odpowiedni przycisk; w takiej sytuacji pola te, jeżeli zawierają
    jakieś informacje, zostaną nadpisane.
- konferencje - w module redagowania można dopisywać dane o konferencjach, które
  następnie mogą być przypisane do wydawnictwa ciągłego lub wydawnictwa
  zwartego
- struktura - w module redagowania za pomocą rekordu uczelni można ukryć
  wyświetlanie punktacji wewnętrznej oraz Index Copernicus
- autor - nowe pole "Open Researcher and Contributor ID"
- wygodna edycja kolejności wydziałów w module Redagowanie➡Struktura➡Uczelnia
- poprawiono błąd związany z obsługą pola dla rekordu Autor "Pokazuj na stronie
  jednostki". Autorzy którzy mają to pole odznaczone, nie będą prezentowani
  na stronach jednostek.
- dla typów KBN można określać odpowiadający im charakter PBN. Pole to zostanie
  użyte jako fallback w sytuacji, gdy rekord charakteru formalnego do którego
  przypisana jest dana praca nie ma określonego odpowiadającego mu charakteru
  PBN
- podgląd na znajdujące się w bazie charaktery PBN i przypisane im charaktery
  formalne i typy KBN w module "Redagowanie"
- w bloku "Adnotacje" w module "Redagowanie" wyświetla się ID oraz PBN ID
- pola "Seria wydawnicza" oraz "ISSN" dla wydawnictwa zwartego
- możliwość określania nagród oraz statusu wybitności pracy dla rekordów
  wydawnictw zwartych i wydawnictw ciągłych
- możliwość filtrowania po statusach openaccess w module "Wyszukiwanie" dla
  użytkowników niezalogowanych

### 0.11.0 (2017-07-05)

- obsługa Python 3 + Django 1.10

### 0.10.96 (2017-04-02)

- pierwsza publicznie dostępna wersja
