# Importer publikacji

## Wprowadzenie

Moduł **Importer publikacji** umożliwia import rekordów publikacji do systemu BPP
na podstawie danych pobranych z zewnętrznych źródeł. Import odbywa się w formie
wielokrokowego kreatora (wizarda), który prowadzi użytkownika przez kolejne etapy:
od pobrania danych, przez dopasowanie typu publikacji, źródła i autorów, aż po
utworzenie rekordu w bazie danych.

Moduł dostępny jest z menu **redagowanie**, w pozycji **Import publikacji**. Strona
główna importera to kafelki z dostępnymi źródłami danych oraz odnośnik
**„Importy w toku / ostatnie”**.

## Wymagane uprawnienia

Aby korzystać z importera, użytkownik musi spełniać jeden z warunków:

- posiadać status **pracownika** (`is_staff = True`), lub
- należeć do grupy **"wprowadzanie danych"**.

## Dostawcy danych (providerzy)

System obsługuje import z wielu źródeł danych. Każde źródło nazywane jest
**dostawcą** (providerem). Obecnie dostępni są:

| Dostawca | Dane wejściowe |
|---|---|
| [CrossRef](#crossref) | DOI |
| [DataCite](#datacite-preprinty-arxiv-zenodo-repod) | DOI z DataCite albo identyfikator / adres pracy w arXiv |
| [PBN](#pbn) | PBN UID albo adres pracy w repozytorium PBN |
| [PubMed](#pubmed) | PMID, DOI albo PMCID |
| [BibTeX](#bibtex) | wklejony kod BibTeX — jedna praca lub wiele naraz |
| [DSpace](#dspace) | adres strony pracy w repozytorium DSpace |
| [Pozostałe strony WWW](#pozostałe-strony-www) | adres strony publikacji |
| [Plik PDF](#plik-pdf) | plik PDF z pełnym tekstem pracy (opcja, wymaga GROBID) |
| [EPO (patenty)](#epo-patenty) | numer publikacji patentu, np. `EP1234567B1` (opcja, wymaga konta EPO OPS) |

### CrossRef

Dostawca **CrossRef** umożliwia import publikacji na podstawie identyfikatora DOI.

- **Dane wejściowe:** DOI publikacji (np. `10.1234/example.2024`)
- **Sposób działania:** System pobiera metadane publikacji z API CrossRef.
  Odpowiedź jest buforowana w tabeli `CrossrefAPICache` — ponowny import tego
  samego DOI (także po wcześniejszym wyszukiwaniu w komparatorze) nie odpytuje
  CrossRef drugi raz.
- **Automatycznie rozpoznawane dane:**
  - tytuł, rok, DOI, tom, numer, strony
  - autorzy (imię, nazwisko, ORCID)
  - nazwa czasopisma lub wydawcy
  - ISSN, E-ISSN, ISBN, E-ISBN
  - typ publikacji (np. `journal-article`, `book`, `book-chapter`)
  - język, abstrakt, słowa kluczowe, URL, licencja

### DataCite (preprinty arXiv, Zenodo, RepOD)

Dostawca **DataCite** pobiera rekordy, których numery DOI nadała agencja
DataCite, a nie CrossRef: przede wszystkim **preprinty z arXiv** (każda praca
w arXiv ma DOI `10.48550/arXiv.<numer>`), a także rekordy repozytoriów
Zenodo, RepOD, Figshare czy Dryad (zbiory danych, oprogramowanie, raporty).
CrossRef takich numerów nie zna — po wpisaniu ich w źródle CrossRef importer
odpowiada „CrossRef nie zna numeru DOI” i podpowiada źródło DataCite.

- **Dane wejściowe** (dowolna z postaci):
  - DOI, np. `10.5281/zenodo.15706117` albo `https://doi.org/10.48550/arXiv.2401.12345`,
  - identyfikator arXiv: `2401.12345`, `2401.12345v2`, stary format
    `hep-th/9901001`, także z przedrostkiem `arXiv:2401.12345`,
  - adres pracy w arXiv: `https://arxiv.org/abs/2401.12345` albo
    `https://arxiv.org/pdf/2401.12345v2`.

  Identyfikator arXiv jest zamieniany na DOI **bez numeru wersji** —
  DataCite rejestruje jeden DOI na pracę, a nie na każdą wersję.
- **Sposób działania:** system pobiera metadane z publicznego API DataCite
  (`api.datacite.org`, bez logowania).
- **Automatycznie rozpoznawane dane:** tytuł (z podtytułem), rok, DOI,
  autorzy (imię, nazwisko, ORCID; instytucje podane jako twórcy są
  pomijane), redaktorzy książek, wydawca (np. „arXiv”, „Zenodo”), typ,
  język, streszczenie, słowa kluczowe (bez klasyfikacji dziedzin OECD
  „FOS: …”), adres URL, licencja (Creative Commons ma pierwszeństwo),
  a gdy DataCite je podaje — czasopismo, ISSN, tom, numer i strony.
- **Typy publikacji:** preprint (także starsze rekordy arXiv opisane jako
  „Text”) → `posted-content`; artykuł → `journal-article`; książka →
  `book`; rozdział → `book-chapter`; referat → `proceedings-article`;
  materiały konferencyjne → `proceedings`; praca doktorska →
  `dissertation`; raport → `report` (bez mapowania — charakter formalny
  wybiera redaktor, jak dla raportów z BibTeX). Charakter formalny
  podpowiada [mapowanie typów CrossRef na BPP](#krok-2-weryfikacja-typu-publikacji).
- **Wersja wydawnicza preprintu:** jeśli DataCite wskazuje, że praca ukazała
  się też w czasopiśmie lub książce (np. preprint arXiv z odnośnikiem do
  DOI artykułu), w kroku weryfikacji pojawia się ramka **„Uwagi źródła
  DataCite”** z numerem DOI wersji wydawniczej. Jeśli uczelnia wykazuje
  wersję opublikowaną, zaimportuj ją ze źródła CrossRef zamiast preprintu.
- **Zbiory danych i oprogramowanie:** BPP nie ma dla nich osobnego
  charakteru formalnego. Import jest możliwy, ale typ trafia do
  mapowania jako `other`, a ramka „Uwagi źródła DataCite” ostrzega, że
  zasób nie jest publikacją w rozumieniu ewaluacji. Jeśli mimo to chcesz
  go zarejestrować, wybierz charakter ręcznie (np. „Dokument elektroniczny”
  albo „inne”); w przeciwnym razie anuluj import. Gdy zbiór danych
  uzupełnia publikację, ramka podaje jej DOI.
- **Komunikaty:** nieznany numer („DataCite nie zna pracy arXiv …” albo
  „DataCite nie zna numeru DOI …” z podpowiedzią źródła CrossRef) oraz
  brak połączenia lub błąd serwera DataCite pokazywane są po polsku
  w kroku pobierania; błąd połączenia trafia też do logu serwera.
- Po pobraniu importer sprawdza PBN i CrossRef jak dla innych źródeł
  (patrz [Łączenie źródeł danych](#łączenie-źródeł-danych)).

### PBN

Dostawca **PBN** pobiera publikację z Polskiej Bibliografii Naukowej.

- **Dane wejściowe:** PBN UID (24 znaki szesnastkowe) albo adres pracy
  w repozytorium PBN (`…/publication/view/<UID>`).
- **Sposób działania:** System odpytuje API PBN (tylko do odczytu) danymi
  aplikacji skonfigurowanymi w rekordzie uczelni. Typy PBN (`ARTICLE`, `BOOK`,
  `EDITED_BOOK`, `CHAPTER`) są mapowane na typy CrossRef, licencje Open Access
  na adresy Creative Commons.
- Odpowiednik w PBN jest wtedy znany z góry, więc krok
  [„Sprawdź w PBN”](#krok-6-sprawdź-w-pbn) jest pomijany, a utworzony
  rekord zostaje powiązany z pracą w PBN.

### PubMed

Dostawca **PubMed** pobiera opis pracy z bazy PubMed (NCBI) — przydatny dla
prac z nauk medycznych i biologicznych, także tych, których DOI nie ma
w CrossRef.

- **Dane wejściowe:** jeden z identyfikatorów:
    - PMID — same cyfry, np. `38123456` (także `PMID: 38123456` albo adres
      `https://pubmed.ncbi.nlm.nih.gov/38123456/`),
    - PMCID — `PMC` i cyfry, np. `PMC1234567` (także adres pracy
      w PubMed Central),
    - DOI — np. `10.1234/abcd.2024` albo `https://doi.org/…`.
- **Sposób działania:** system odpytuje NCBI E-utilities. DOI zamienia na
  PMID wyszukiwaniem w PubMed (pole `[doi]`), PMCID — przez opis pracy
  w bazie PubMed Central (`esummary`), a potem pobiera rekord PubMed w XML.
  Praca z PubMed Central, której nie ma w PubMed (bez PMID), nie zostanie
  zaimportowana — wtedy użyj DOI w dostawcy CrossRef.
- **Automatycznie rozpoznawane dane:**
    - tytuł (dla prac w innym języku niż angielski: tytuł oryginalny,
      a przekład angielski z PubMed jako drugi tytuł), rok, DOI, tom,
      numer, strony (skrócony zapis PubMed `123-30` jest rozwijany do
      `123-130`),
    - autorzy (imię, nazwisko, ORCID, afiliacje); autorzy zbiorowi (nazwy
      grup badawczych) są pomijani,
    - czasopismo (tytuł, skrót ISO), ISSN i e-ISSN,
    - język, streszczenie (sekcje streszczenia strukturalnego z nagłówkami),
    - słowa kluczowe autorów — a gdy ich nie ma, deskryptory MeSH,
    - **PubMed ID i PubMed Central ID** — trafiają do pól „PubMed ID”
      i „PubMed Central ID” tworzonego rekordu,
    - adres WWW: pełny tekst w PubMed Central, gdy praca tam jest; bez PMC,
      ale z DOI — adres od wydawcy uzupełnia CrossRef; bez obu — strona
      rekordu w PubMed.
- **Mapowanie typów PubMed na typy CrossRef:**
    - `Preprint` → `posted-content`,
    - artykuły w czasopismach (`Journal Article`, `Review`, `Case Reports`,
      `Letter`, `Editorial` i pozostałe) → `journal-article`,
    - rozdział z NCBI Bookshelf → `book-chapter`, cała książka → `book`.
- Brakujące pola (np. licencję, wydawcę) uzupełniają CrossRef i PBN — patrz
  [łączenie źródeł danych](#łączenie-źródeł-danych).
- **Ustawienia (opcjonalne):** każde zapytanie ma parametr `tool=bpp`.
  Zmienne środowiskowe `DJANGO_BPP_NCBI_EUTILS_EMAIL` (adres kontaktowy
  dla NCBI) i `DJANGO_BPP_NCBI_EUTILS_API_KEY` (klucz API NCBI, podnosi
  limit z 3 do 10 zapytań na sekundę) są wysyłane tylko, gdy je ustawiono.
  Import jednej pracy to najwyżej dwa zapytania, więc zwykle nie są
  potrzebne.

### BibTeX

Dostawca **BibTeX** umożliwia import publikacji na podstawie wklejonego kodu BibTeX.

- **Dane wejściowe:** Kod BibTeX wklejony w pole tekstowe, np.:

  ``` bibtex
  @article{klucz2024,
    title = {Tytuł publikacji},
    author = {Kowalski, Jan and Nowak, Anna},
    year = {2024},
    journal = {Nazwa Czasopisma},
    doi = {10.1234/example}
  }
  ```

- **Sposób działania:** System parsuje kod BibTeX i wyodrębnia metadane.
  Obsługiwane są formaty autorów `Nazwisko, Imię` oraz `Imię Nazwisko`.
- **Wiele wpisów naraz:** po wklejeniu kilku wpisów importer tworzy listę
  **„Import wielu prac”** — każdy wpis jest osobną pozycją, którą importuje się
  (przyciskiem „Importuj”, tym samym kreatorem) albo pomija. Lista pokazuje
  postęp („Zaimportowano X z Y”) i można do niej wrócić z „Importy w toku /
  ostatnie”.
- **Wiele DOI naraz:** osobny ekran **„Import wielu DOI”** przyjmuje listę
  numerów DOI (do 50 w jednym zleceniu; limit zmienia ustawienie
  `IMPORTER_WIELE_DOI_LIMIT`), pobiera dane z CrossRef w tle i pokazuje dla
  każdego DOI, czy praca jest już w BPP i w PBN. Rekordy powstają dopiero
  po przejściu kreatora przez redaktora — opis w
  [instrukcji redaktora](../redaktor/importer-publikacji.md#import-wielu-doi-naraz).

- **Mapowanie typów BibTeX na typy CrossRef:**

  - `article` → `journal-article`
  - `book` → `book`
  - `inbook`, `incollection` → `book-chapter`
  - `inproceedings`, `conference` → `proceedings-article`
  - `phdthesis`, `mastersthesis` → `dissertation`
  - `proceedings` → `proceedings`

### DSpace

Dostawca **DSpace** pobiera metadane pracy z repozytorium DSpace.

- **Dane wejściowe:** adres strony pracy w repozytorium.
- **Sposób działania:** wersja DSpace jest rozpoznawana po adresie:
  `…/items/<uuid>` → REST API DSpace 7+, `…/handle/<prefiks>/<sufiks>` →
  REST API DSpace 6. Metadane Dublin Core są mapowane na typy i pola BPP.

### Pozostałe strony WWW

Dostawca **Pozostałe strony WWW** wyciąga dane ze strony publikacji pod
podanym adresem — przydatny dla wydawców i repozytoriów, dla których nie ma
osobnego dostawcy.

- **Dane wejściowe:** adres strony publikacji.
- **Sposób działania:** system czyta metadane zapisane na stronie i łączy
  je w jeden wynik: tagi `citation_*` (Google Scholar / Highwire), Dublin
  Core, Schema.org (JSON-LD), OpenGraph oraz abstrakty z treści strony.
  Strony systemu **Omega-PSIR** są rozpoznawane automatycznie i czytane
  przez ich własny opis JSON-LD.

### Plik PDF

Dostawca **Plik PDF** odczytuje metadane z pliku PDF pracy. Jest widoczny
tylko wtedy, gdy na serwerze włączono opcjonalny odczyt PDF — patrz
[Odczyt danych z plików PDF (GROBID)](odczyt-pdf-grobid.md).

- **Dane wejściowe:** plik PDF (do 50 MB) — wybrany na kafelku albo
  **upuszczony w dowolnym miejscu strony importera** (na stronie z kafelkami
  i w kroku 1 dowolnego dostawcy; w trakcie importu upuszczenie nic nie robi).
  O upuszczaniu przypomina zdanie pod nagłówkiem strony z kafelkami
  („Masz plik PDF pracy? Przeciągnij go na to okno…”) — widoczne tylko
  razem z kafelkiem. Nad kreatorem widać pasek z procentem wysłanej części
  pliku, a po wysłaniu komunikat „Plik wysłany — analizuję dane z pliku…”,
  aż serwer odpowie.
- **Sposób działania:** GROBID odczytuje stronę tytułową: tytuł, autorów
  z afiliacjami, DOI, rok, czasopismo, streszczenie, słowa kluczowe. Gdy
  w pliku jest DOI, brakujące pola uzupełniają CrossRef i PBN
  ([łączenie źródeł danych](#łączenie-źródeł-danych)).
- **Ograniczenia:** skany bez warstwy tekstowej nie dają wyniku; typ pracy
  i źródło spoza czasopisma wybiera redaktor.
- **Plik w rekordzie:** po utworzeniu rekordu kopia pliku PDF trafia do
  niego jako element repozytorium (rodzaj „pełny tekst”, tryb dostępu
  niejawny — redaktor sam decyduje o udostępnieniu). Gdy pliku nie ma już
  na serwerze (np. usunięto go na stronie plików PDF importera), rekord
  powstaje bez elementu, a ekran „Publikacja została utworzona” o tym
  informuje.

### EPO (patenty)

Dostawca **EPO** pobiera patent (albo zgłoszenie patentowe, wzór użytkowy)
z bazy Europejskiego Urzędu Patentowego — tej samej, którą przegląda
Espacenet. Obejmuje patenty europejskie (EP), zgłoszenia międzynarodowe
(WO), patenty polskie (PL) i większość urzędów krajowych. Kafelek
**„EPO — patent po numerze publikacji”** jest widoczny tylko wtedy, gdy
administrator skonfigurował dostęp do EPO OPS (niżej).

- **Dane wejściowe:** numer publikacji: kod kraju, numer i opcjonalnie kod
  rodzaju, w dowolnym zapisie — `EP1234567`, `EP1234567A1`,
  `EP 1 234 567 B1`, `PL123456B1`, `WO2020123456`, `WO 2020/123456 A1`.
  Bez kodu rodzaju importer bierze udzielony patent (B, C, a dla wzorów
  użytkowych Y), a gdy go nie ma — zgłoszenie (A).
- **Sposób działania:** BPP loguje się do EPO Open Patent Services (OPS)
  v3.2 kluczem uczelni (token ważny ok. 20 minut, trzymany w cache) i pobiera
  dane bibliograficzne publikacji. Sesja od razu dostaje rodzaj rekordu
  **Patent** i idzie tą samą ścieżką co patent z BibTeX-a (`@patent`).
- **Mapowanie pól:**

  | Dane EPO | Pole patentu w BPP |
  |---|---|
  | tytuł wynalazku (polski, potem angielski, potem dowolny) | tytuł |
  | twórcy (nazwiska z wielkich liter zamieniane na „Nowak”) | autorzy |
  | numer zgłoszenia | numer zgłoszenia |
  | data zgłoszenia | data zgłoszenia |
  | numer publikacji B/C/Y (bez kodu rodzaju) | numer prawa wyłącznego |
  | data publikacji B/C/Y | data decyzji |
  | rok publikacji | rok |
  | zgłaszający | uprawnieni |
  | kraj | informacje („Kraj: …”) |
  | kod rodzaju A/B → wynalazek, U/Y → wzór użytkowy | rodzaj prawa |
  | streszczenie (gdy EPO je ma) | streszczenie |
  | odnośnik do Espacenet | adres WWW |

  Dla zgłoszenia (kod A) numer prawa wyłącznego i data decyzji zostają
  puste. Wszystkie pola redaktor może poprawić w kreatorze.
- **Ograniczenia:** EPO nie podaje afiliacji twórców ani ich ORCID —
  autorów dopasowuje się w BPP po imieniu i nazwisku. Patentu nie
  sprawdza się w PBN ani w CrossRef.

#### Konfiguracja dostępu do EPO OPS

EPO udostępnia OPS bezpłatnie (konto „OPS free” ma limit ok. 4 GB danych
tygodniowo — wielokrotnie więcej, niż zużywa import pojedynczych patentów).

1. Załóż konto na <https://developers.epo.org/> (przycisk rejestracji,
   potwierdzenie adresu e-mail).
2. Po zalogowaniu wejdź w **My Apps** → **Add a new App**, podaj nazwę
   (np. „BPP — nazwa uczelni”) i zaznacz produkt **OPS v3.2**.
3. Na stronie aplikacji skopiuj **Consumer Key** i **Consumer Secret**.
4. Ustaw zmienne środowiskowe serwera BPP (np. w pliku `.env` wdrożenia)
   i zrestartuj serwer aplikacji oraz worker Celery (pobieranie idzie
   w tle, przez worker):

   ```
   DJANGO_BPP_EPO_OPS_KEY=<Consumer Key>
   DJANGO_BPP_EPO_OPS_SECRET=<Consumer Secret>
   # opcjonalnie, domyślnie 30 sekund:
   DJANGO_BPP_EPO_OPS_TIMEOUT=30
   ```

Bez obu zmiennych kafelka EPO nie ma. Klucz i sekret to dane logowania —
nie wpisuj ich do repozytorium ani do zgłoszeń.

Komunikaty, które może zobaczyć redaktor:

- **„Europejski Urząd Patentowy nie zna publikacji …”** — numer nie
  istnieje albo kod rodzaju jest inny (np. B1 zamiast A1); pomaga podanie
  samego numeru bez kodu rodzaju.
- **„Wyczerpano limit zapytań konta EPO OPS (…)”** — przekroczony limit
  godzinowy lub tygodniowy konta (nagłówek `X-Rejection-Reason`).
- **„EPO OPS chwilowo ogranicza liczbę zapytań (…)”** — EPO zwalnia ruch
  przy przeciążeniu (nagłówek `X-Throttling-Control`); wystarczy odczekać.
- **„EPO OPS odrzucił klucz lub sekret aplikacji”** — błędne albo
  unieważnione dane w zmiennych środowiskowych.
- **„Nie udało się połączyć z EPO OPS …”** — problem z siecią lub proxy
  serwera; ostrzeżenie trafia też do monitoringu błędów.

## Kroki importu

### Krok 1: Pobranie danych

Po wybraniu dostawcy i wpisaniu identyfikatora (DOI) lub wklejeniu kodu BibTeX
użytkownik klika przycisk "Pobierz". System:

1.  Waliduje dane wejściowe zgodnie z regułami wybranego dostawcy.
2.  Pobiera i normalizuje metadane publikacji.
3.  Tworzy **sesję importu** z pobranymi danymi.
4.  Automatycznie dopasowuje język publikacji.
5.  Automatycznie dopasowuje typ publikacji (charakter formalny, a jeśli jest
    ustawiony w mapowaniu — także typ MNiSW) na podstawie mapowania CrossRef (patrz: konfiguracja Crossref Mapper w instrukcji
    administratora).
6.  Automatycznie dopasowuje autorów do istniejących rekordów w BPP.
7.  Uzupełnia brakujące dyscypliny z danych zgłoszeń publikacji (jeśli istnieje
    pasujące zgłoszenie).

Dostawcy pobierający dane z adresu podanego przez użytkownika (strony WWW,
repozytoria DSpace, Omega-PSIR) łączą się **wyłącznie przez HTTPS na
standardowym porcie 443** — także przy przekierowaniach. Adres zaczynający
się od `http://` (bez numeru portu) jest automatycznie zamieniany na
`https://`; adres z innym portem (np. `:8080`, `:8443`) zostanie odrzucony.

Importer odrzuca też adresy, które:

- zawierają nazwę użytkownika lub hasło (`https://login:haslo@serwer/…`),
- zamiast nazwy serwera podają adres IP (`https://203.0.113.5/…`, także
  IPv6 w nawiasach kwadratowych) albo nazwę bez domeny (`https://intranet/`),
- zawierają odwrotny ukośnik `\`, spacje lub znaki sterujące,
- prowadzą (bezpośrednio albo przez przekierowanie) do serwera, którego
  nazwa wskazuje na adres niepubliczny: sieć wewnętrzną uczelni, ten sam
  serwer, adresy chmury (169.254.169.254) — albo do serwera dostępnego
  tylko przez IPv6.

Te same zasady (HTTPS, port 443, publiczny adres IPv4, sprawdzanie
przekierowań) obowiązują przy zapytaniach do CrossRef, DataCite, PubMed i EPO.
Wszystkie zapytania importera mają limit rozmiaru odpowiedzi (10 MB) i czasu,
nie korzystają z serwera proxy ustawionego w zmiennych środowiskowych, a
identyfikatory (DOI, PBN UID) są sprawdzane przed wstawieniem do adresu —
DOI ze znakami `"`, `?`, `#`, `%`, `\` albo z segmentem `..` jest traktowany
jak nieznany. Wklejany tekst (np. BibTeX) może mieć najwyżej 500 000 znaków.

Przekierowania od dostawców są dodatkowo ograniczone:

- zapytanie z danymi logowania (token EPO, tokeny PBN, hasło) nie przejdzie
  na inny serwer niż ten, do którego zostało wysłane — przekierowanie na
  obcy serwer kończy się błędem, więc token nie trafi do serwera wskazanego
  przez dostawcę;
- usługi z adresem z ustawień (PBN, GROBID) mogą przekierować tylko w obrębie
  tego samego serwera (ten sam schemat, nazwa i port), nigdy do innej usługi
  w sieci wewnętrznej;
- wyszukiwarka repozytorium DSpace uczelni nie śledzi przekierowań.

Repozytorium DSpace uczelni (wyszukiwanie odpowiedników, sprawdzanie adresu
API, sprawdzanie DOI przy imporcie) też jest pytane wyłącznie przez HTTPS na
porcie 443, pod nazwą domenową: adres nazwy jest sprawdzany przy każdym
zapytaniu (publiczny IPv4), chyba że uczelnia ma wpisany „Adres IP serwera
repozytorium” — wtedy połączenie idzie na ten adres. Zapytanie (razem
z rozwiązaniem nazwy w DNS) ma twardy limit czasu; serwer, który odpowiada
po bajcie, zostaje rozłączony. XML z GROBID-a i EPO z deklaracją DTD lub
encji jest odrzucany w każdym kodowaniu (także UTF-16).

Dane pobrane ze źródła — zwłaszcza z dowolnej strony WWW — importer
porządkuje, zanim je zapisze i zacznie dopasowywać autorów:

- strona WWW może mieć najwyżej 5 MB i 200 000 znaczników HTML; większą
  importer odrzuca z komunikatem „Strona jest za duża…”, zanim zacznie ją
  analizować;
- praca może mieć najwyżej 5000 autorów i 200 słów kluczowych; przy większej
  liczbie autorów import kończy się komunikatem, zamiast godzinami
  dopasowywać osoby;
- pola tekstowe są przycinane do długości pól rekordu (tytuł do 2000 znaków,
  tom i numer do 50, strony do 250), a znaki sterujące usuwane; DOI dłuższy
  niż 300 znaków, adres dłuższy niż 1024 znaki czy ISBN i ISSN dłuższy niż
  pole rekordu są pomijane — z długiego napisu typu „1234-5678 (print),
  2345-6789 (online)” importer bierze pierwszy ISSN;
- wartości złego typu (np. tytuł w JSON-LD podany jako obiekt) są pomijane
  i nie zasłaniają danych z innych meta tagów;
- ORCID autora spoza wzorca `0000-0000-0000-000X` jest pomijany, więc nie
  trafi do danych autora przy „Ustaw ORCID” ani „Utwórz autora”;
- odpowiedź CrossRef, która nie jest rekordem pracy (DOI z dodatkowym
  segmentem, np. `…/agency`, trafia w inny zasób API), jest traktowana jak
  nieznany DOI i nie trafia do pamięci podręcznej;
- gdy praca znaleziona w PBN po DOI ma inny tytuł niż importowana, ramka
  „Źródła danych” ostrzega, że rekord zostanie powiązany z tamtą pracą
  w PBN (a identyfikatory osób, ORCID i dyscypliny z niej trafią do
  importu), i podpowiada usunięcie odpowiednika w kroku „Sprawdź w innych
  źródłach” — strona WWW czy plik BibTeX może podać DOI cudzej pracy.

Na stronie głównej importera widoczna jest także lista ostatnich sesji importu
danego użytkownika, umożliwiając kontynuację przerwanych importów.

### Łączenie źródeł danych

W ramach pobierania danych (to samo zadanie w tle, bez osobnego kroku)
system sprawdza drugie źródło i uzupełnia z niego wyłącznie brakujące pola;
danych dostawcy wybranego przez operatora nie nadpisuje.

| Import zaczęty od | Sprawdzane dodatkowo | Co jest dociągane |
|---|---|---|
| CrossRef, DataCite, PubMed, BibTeX, DSpace, strona WWW | PBN: po DOI, a dla książek (typy `book`, `edited-book`, `monograph` itp.) także po ISBN | odpowiednik pracy w PBN, identyfikatory osób w PBN i ORCID autorów, brakujące pola (np. streszczenie, licencja, ISBN) |
| PBN, DataCite, PubMed, BibTeX, DSpace, strona WWW (gdy praca ma DOI) | CrossRef po DOI | brakujące pola (np. streszczenie, strony, licencja, tytuł źródła), ORCID autorów |
| dowolnego źródła, gdy praca ma odpowiednik w PBN | oświadczenia z profilu instytucji w PBN | dyscypliny dopasowanych autorów |
| dowolnego źródła, gdy praca ma DOI, a uczelnia ma ustawiony „Adres API DSpace” | repozytorium DSpace uczelni po DOI | odpowiednik pracy w repozytorium (link „Repozytorium DSpace” na stronie pracy); danych z repozytorium importer nie bierze |

- Zapytania do PBN o pracę (DOI, ISBN) idą danymi aplikacji z rekordu
  uczelni, tylko do odczytu. Bez skonfigurowanego dostępu do PBN
  sprawdzenie jest pomijane, a import działa jak dotąd.
- Oświadczenia z profilu instytucji wymagają osobistego tokenu PBN
  operatora. Gdy operator jest zalogowany do PBN, system pobiera aktualne
  oświadczenia tej jednej pracy (odświeżając lokalną kopię); w przeciwnym
  razie korzysta z lokalnej kopii danych PBN.
- Po ISBN system wiąże pracę automatycznie tylko wtedy, gdy PBN zwraca
  dokładnie jedną książkę o zgodnym tytule. W pozostałych przypadkach
  operator wskazuje odpowiednik w kroku „Sprawdź w PBN”.
- Błąd drugiego źródła nie przerywa importu — ramka „Źródła danych”
  w krokach weryfikacji i autorów podaje wtedy powód.
- Drugie źródło nie może też importu wstrzymać: zapytania do PBN i CrossRef
  w tej roli mają krótki timeout (domyślnie 5 s na połączenie i 15 s na
  odpowiedź) i **jedną próbę**, bez ponawiania. Wartość zmienia ustawienie
  `IMPORTER_DRUGIE_ZRODLO_TIMEOUT` (liczba sekund albo para
  `(połączenie, odpowiedź)`). Synchronizacja z PBN w innych modułach
  zachowuje dotychczasowe, dłuższe limity.
- Praca oznaczona w PBN jako usunięta (`DELETED`) nie jest wiązana — ani
  automatycznie, ani przy ręcznym wyborze w kroku „Sprawdź w PBN”; import
  takiej pracy bezpośrednio z PBN kończy się komunikatem, że praca jest
  usunięta.
- Autorów z dwóch źródeł system łączy po ORCID, a potem po nazwisku
  i imieniu — wyłącznie jednoznacznie. Dwa różne numery ORCID oznaczają
  dwie różne osoby i wykluczają połączenie po nazwisku.
- System zapamiętuje, z której pracy w PBN pochodzą dociągnięte wartości
  (identyfikator osoby, ORCID, dyscyplina). Po zmianie albo usunięciu
  odpowiednika w kroku „Sprawdź w PBN” wartości z poprzedniej pracy są
  wycofywane, a dane nowej — dociągane; automatyczne dopasowania autorów
  oparte na wycofanych identyfikatorach są liczone od nowa, ręczne decyzje
  operatora zostają.
- Oświadczenia pobrane z PBN zastępują lokalną kopię tylko w komplecie:
  jeśli któregoś nie udało się zapisać (np. PBN zwraca błąd przy pobieraniu
  osoby), lokalna kopia zostaje bez zmian, a ramka podaje „z lokalnej kopii
  danych PBN”.
- Zadanie pobierania zapisuje stan sesji tylko wtedy, gdy nadal jest jej
  zadaniem: po „Ponów” albo po uznaniu sesji za zawieszoną poprzednie
  zadanie wycofuje się bez zapisu.
- Gdy odpowiednik w PBN jest już przypisany do innego rekordu BPP, kreator
  pokazuje czerwone ostrzeżenie z odnośnikiem do tego rekordu (kroki
  weryfikacji, autorów, „Sprawdź w PBN” i przegląd); utworzony rekord nie
  zostanie wtedy powiązany z PBN. Dotyczy każdego rodzaju rekordu: praca
  w PBN powiązana z wydawnictwem ciągłym nie zostanie drugi raz powiązana
  z wydawnictwem zwartym.
- Repozytorium DSpace uczelni (DSpace 7 lub nowszy) jest pytane przez
  publiczne API, bez logowania, i dostaje **wyłącznie numer DOI**. Pracę
  uznajemy za odpowiednik tylko wtedy, gdy w repozytorium jest dokładnie
  jeden rekord z tym samym DOI; ramka „Źródła danych” pokazuje wtedy link
  „pokaż w repozytorium”, a przy utworzeniu rekordu w BPP zapisuje się
  odpowiednik w repozytorium (sposób dopasowania „zgodny DOI”) — ten sam,
  który zapisuje wyszukiwanie odpowiedników w module DSpace. Kilka rekordów
  z tym samym DOI — odpowiednik wskazuje się ręcznie w formularzu pracy.
  Bez ustawionego adresu API DSpace sprawdzenie jest pomijane bez
  komunikatu; gdy repozytorium nie odpowiada (ten sam krótki timeout co
  dla PBN i CrossRef), import idzie dalej, a ramka podaje „nie sprawdzono”.
- Patenty (z BibTeX-a i z EPO) nie są sprawdzane w żadnym dodatkowym
  źródle.
- Przycisk „Pobierz z CrossRef” w kroku weryfikacji (zastępuje całą sesję
  danymi z CrossRef) pozostaje dla importów spoza CrossRef: łączenie źródeł
  nie nadpisuje tytułu ani listy autorów, więc to jedyny sposób na
  poprawienie błędnych danych źródła głównego. Jest ukryty, gdy CrossRef
  nie zna numeru DOI.

### Krok 2: Weryfikacja typu publikacji

W tym kroku użytkownik weryfikuje i ewentualnie koryguje:

- **Charakter formalny** -- typ publikacji w systemie BPP (np. artykuł
  w czasopiśmie, książka, rozdział). Jeśli dostępne jest mapowanie CrossRef,
  pole jest wstępnie wypełnione.
- **Typ MNiSW** -- klasyfikacja ministerialna (dawniej „typ KBN”). Wstępnie
  wypełniony, jeśli typ publikacji ma przypisany typ MNiSW w mapowaniu typów
  CrossRef na BPP.
- **Język** -- język publikacji (gdy źródło podaje język ukryty na listach
  wyboru — patrz [Kody języków](ogolna.md#kody-jezykow-crossref)).
- **Rodzaj rekordu** -- czy jest to wydawnictwo zwarte (książka/rozdział),
  ciągłe (artykuł w czasopiśmie) czy patent. Podpowiadany z typu publikacji
  według pola „Jest wydawnictwem zwartym” w mapowaniu typów CrossRef na BPP
  -- także wtedy, gdy typ nie ma tam przypisanego charakteru formalnego
  (wtedy charakter formalny wybiera redaktor).

System automatycznie wykrywa **duplikaty** -- szuka istniejących rekordów
po DOI (z normalizacją) oraz po tytule (dokładne porównanie). Jeśli znaleziono
potencjalne duplikaty, wyświetlane jest ostrzeżenie. Użytkownik może kontynuować
import mimo wykrycia duplikatów.

### Krok 3: Dopasowanie źródła

W zależności od typu wydawnictwa:

**Wydawnictwo ciągłe** (artykuł w czasopiśmie):

- Wymagane jest wskazanie **źródła** (czasopisma) z bazy BPP.
- System próbuje automatycznie dopasować źródło na podstawie nazwy
  czasopisma z danych dostawcy.

**Wydawnictwo zwarte** (książka, rozdział):

- Wymagane jest wskazanie **wydawcy** z bazy BPP lub wpisanie opisu wydawcy.
- System próbuje automatycznie dopasować wydawcę na podstawie nazwy
  z danych dostawcy.

### Krok 4: Dopasowanie autorów

Najważniejszy krok importu. System wyświetla listę autorów z danych dostawcy
wraz z informacją o statusie dopasowania:

- **Dokładne** (zielony) -- automatyczne dokładne dopasowanie do autora w BPP.
- **Luźne** (żółty) -- automatyczne częściowe dopasowanie (np. skrócone imię).
- **Ręczne** (niebieski) -- dopasowanie wykonane ręcznie przez użytkownika.
- **Niedopasowany** (czerwony) -- brak dopasowania; wymaga interwencji.

Dla każdego autora wyświetlane są:

- Imię i nazwisko z danych dostawcy
- ORCID (jeśli dostępny)
- Dopasowany autor, jednostka i dyscyplina w BPP
- Źródło dyscypliny (skąd pochodzi automatycznie wypełniona wartość)

**Edycja dopasowania autora**

Kliknięcie ikony ołówka przy autorze rozwija formularz edycji z polami:

- **Autor w BPP** -- wyszukiwanie autora (autouzupełnianie).
- **Jednostka** -- wyszukiwanie jednostki (autouzupełnianie).
- **Dyscyplina** -- lista rozwijana z dyscyplinami przypisanymi autorowi
  na dany rok.

Po wybraniu autora system automatycznie podpowiada jednostkę i dyscyplinę
na podstawie aktualnych danych w BPP.

**Źródło dyscypliny**

Przy automatycznie wypełnionej dyscyplinie system wyświetla informację
o jej pochodzeniu:

- *(Jedyna dyscyplina autora)* -- autor ma dokładnie jedną dyscyplinę
  na rok publikacji w tabeli `Autor_Dyscyplina`.
- *(Z aplikacji zgłoszeń publikacji)* -- dyscyplina pochodzi z pasującego
  zgłoszenia publikacji (moduł "Zgłoś publikację").
- *(Z oświadczenia w profilu instytucji w PBN)* -- praca jest w PBN,
  a autor ma dla niej oświadczenie w profilu instytucji. Ma pierwszeństwo
  przed „jedyną dyscypliną autora” i przed zgłoszeniem publikacji; nie jest
  przyjmowane, gdy autor ma na rok pracy przypisanie do innej dyscypliny
  albo — nie mając żadnego przypisania na ten rok — nie jest autorem
  uczelni. Oba przypadki system pokazuje przy autorze jako ostrzeżenie
  (z właściwym powodem), a rozbieżność ze zgłoszeniem
  publikacji — jako informację (co jest w PBN, co w drugim źródle, co
  przyjęto).
- *(Wybór użytkownika)* -- dyscyplina została wybrana ręcznie.

**Dopisywanie brakujących dyscyplin autorom**

Ustawienie uczelni **„Importer prac: dopisuj autorom brakujące
dyscypliny”** (moduł redagowania → Uczelnia → sekcja „Podpowiadanie
dyscyplin”, domyślnie zaznaczone) decyduje, co importer robi z autorem
uczelni, który **nie ma przypisanej dyscypliny na rok publikacji**:

| | zaznaczone (domyślnie) | odznaczone |
|---|---|---|
| lista „Dyscyplina” w oknie edycji autora | podpowiada dyscypliny autora z wcześniejszego roku albo typowe dla uczelni | tylko *„Brak przypisania dla roku …”* |
| dyscyplina ze zgłoszenia publikacji | przenoszona do importu | pomijana |
| dyscyplina z oświadczenia w PBN | przyjmowana | pomijana (uwaga przy autorze, liczba w podsumowaniu źródeł) |
| „Utwórz publikację” | przypisuje autorowi wybraną dyscyplinę na rok publikacji (wpis w historii autora) | nie zmienia dyscyplin autora |

Gdy ustawienie jest odznaczone, a autor bez przypisania ma mimo to
wybraną dyscyplinę (np. wybraną przed zmianą ustawienia), wiersz autora
pokazuje czerwoną etykietę **„brak przypisania na rok …”**, a próba
utworzenia pracy kończy się komunikatem z listą takich autorów. Usuń im
dyscyplinę albo przypisz ją w edycji autora („Powiązania
autor-dyscyplina”) lub importem dyscyplin.

Autorów, którzy **mają** przypisanie na rok publikacji, ustawienie nie
dotyczy — dla nich lista zawsze zawiera ich dyscypliny z tego roku.
Formularz zgłaszania publikacji ma własne, niezależne ustawienie (zob.
[Zgłaszanie publikacji](zglaszanie-publikacji.md)).

**Tworzenie autorów dla niedopasowanych**

Jeśli istnieją niedopasowani autorzy, dostępny jest przycisk
"Utwórz autorów dla niedopasowanych". System:

1.  Sprawdza, czy autor ma ORCID -- jeśli tak i istnieje autor z takim ORCID
    w BPP, dopasowuje go.
2.  W przeciwnym razie tworzy nowy rekord autora w BPP.
3.  Przypisuje wszystkich nowych/dopasowanych autorów do **obcej jednostki**
    skonfigurowanej w ustawieniach uczelni.

!!! note

    Operacja wymaga skonfigurowanej "obcej jednostki" w rekordzie uczelni.
    W przypadku jej braku wyświetlany jest komunikat o błędzie.


**Ustawianie ORCID**

Jeśli dostawca dostarczył identyfikator ORCID dla autora, a dopasowany autor
w BPP nie ma jeszcze ORCID, system umożliwia jego ustawienie -- pojedynczo
(przycisk przy autorze) lub grupowo (przycisk "Ustaw ORCIDy").

Warunki ustawienia ORCID:

- Autor importowany ma ORCID od dostawcy.
- Jest dopasowany do autora w BPP.
- Autor w BPP nie ma przypisanego ORCID.
- Ten sam autor BPP nie jest dopasowany wielokrotnie w danej sesji.

### Krok 5: Punktacja

System proponuje punktację MNiSW na podstawie danych źródła (punkty
czasopisma za rok publikacji) albo poziomu wydawcy z wykazu (dla wydawnictw
zwartych) i pokazuje podstawę wyliczenia. Wartość można zmienić albo
zostawić pustą. Dla wydawnictw zwartych sugestia uwzględnia dyscypliny HST
według tych samych progów, które sprawdza liczenie punktów dla dyscyplin
(patrz [Sloty — wydawnictwa HST](../redaktor/sloty.md#wydawnictwa-hst)):
gdy wszystkie dyscypliny autorów są HST, proponowana jest punktacja
zwiększona (np. redakcja u wydawcy z poziomu I: 40 zamiast 20 punktów);
gdy HST mieszają się z innymi dyscyplinami — punktacja bazowa z
ostrzeżeniem.

### Krok 6: Sprawdź w PBN

Krok opcjonalny, dla wszystkich dostawców **poza PBN**. System szuka
importowanej pracy w PBN po DOI, tytule, ISBN i adresie WWW, żeby od razu
wskazać jej odpowiednik i nie utworzyć w PBN duplikatu. Wybrany
odpowiednik można otworzyć w PBN albo wyczyścić. Odpowiednik znaleziony
automatycznie przy pobieraniu danych (patrz
[Łączenie źródeł danych](#łączenie-źródeł-danych)) jest tu już wybrany.
Wyszukiwanie wymaga zalogowania do PBN; bez tego krok można pominąć.

### Krok 7: Przegląd końcowy

Podsumowanie wszystkich danych przed utworzeniem rekordu:

- Metadane publikacji (tytuł, rok, DOI, tom, numer, strony itp.)
- Dopasowane źródło lub wydawca
- Lista autorów z jednostkami i dyscyplinami

Użytkownik potwierdza dane i przechodzi do utworzenia rekordu.

### Krok 8: Utworzenie rekordu

System tworzy rekord publikacji w BPP:

- **Wydawnictwo ciągłe** -- z przypisanym źródłem (czasopismem).
- **Wydawnictwo zwarte** -- z przypisanym wydawcą i danymi ISBN.

Do rekordu dodawani są wszyscy dopasowani autorzy z odpowiednimi jednostkami,
dyscyplinami i typem odpowiedzialności "autor". Autorzy przypisani do obcej
jednostki oznaczani są jako nieafiliowani.

Automatycznie uzupełniana jest punktacja na podstawie danych źródła
dla danego roku (jeśli dostępne).

Rekord otrzymuje adnotację `Dodano przez importer publikacji (nazwa dostawcy)`.

Jeśli w łączeniu źródeł znaleziono pracę w repozytorium DSpace uczelni,
rekord dostaje od razu odpowiednik w repozytorium — link „Repozytorium
DSpace” jest widoczny na stronie pracy.

Na tym etapie oprócz zwykłego zapisu dostępny jest wariant **„Zapisz i wyślij
do PBN”** (nie dla patentów, które do PBN nie trafiają).

Po utworzeniu wyświetlana jest strona potwierdzenia z linkiem do edycji
rekordu w module redagowania.

!!! note "Patenty"

    Dla patentów importer pomija kroki *Dopasowanie źródła* i *Sprawdź w PBN*.

## Powiązanie ze zgłoszeniami publikacji

Importer współpracuje z modułem [Zgłaszanie publikacji](zglaszanie-publikacji.md):

- w zgłoszeniu z DOI lub adresem strony przycisk **„Użyj importera”**
  otwiera importer z danymi zgłoszenia,
- sesja importu jest wiązana ze zgłoszeniem **wyłącznie po DOI** (nigdy po
  tytule); DOI zgłoszenia jest czytany także z pola „strona WWW”, bo
  publiczny formularz zgłoszenia nie ma osobnego pola DOI,
- dyscypliny wpisane przez zgłaszającego są używane w kroku dopasowania
  autorów,
- plik zgłoszenia i jego załączniki są kopiowane do utworzonego rekordu
  jako niejawne elementy repozytorium (rodzaj „pełny tekst”) — tak samo
  jak przy ręcznym dodaniu pracy ze zgłoszenia,
- po utworzeniu rekordu zgłoszenie dostaje automatycznie status
  **„zaimportowany przez importer prac”**; zgłoszenia odesłane autorowi do
  poprawek („wymaga zmian”) nie są wiązane.

## Anulowanie importu

Na każdym etapie importu dostępny jest przycisk "Anuluj", który po potwierdzeniu
oznacza sesję jako anulowaną. Anulowane sesje nie są domyślnie wyświetlane
na liście ostatnich importów — można je pokazać filtrem **„Status”** →
„Anulowano” (opis filtrów listy: [instrukcja redaktora](../redaktor/importer-publikacji.md#lista-sesje-importu-filtry-i-zapamiętany-widok)).

## Kontynuacja przerwanego importu

Jeśli użytkownik przerwie import (np. zamknie przeglądarkę), może go
kontynuować z listy **„Importy w toku / ostatnie”** na stronie głównej
importera. Ta sama lista zawiera rozpoczęte importy wielu prac z BibTeX.
Sesja zostanie wznowiona od ostatniego zapisanego kroku.
