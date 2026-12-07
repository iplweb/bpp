# Odczyt danych z plików PDF (GROBID) — opcja

BPP potrafi odczytać metadane pracy prosto z jej pliku PDF: tytuł, autorów
z afiliacjami, DOI, rok, czasopismo, streszczenie i słowa kluczowe. Korzystają
z tego dwa miejsca:

- **Importer publikacji** — kafelek **„Plik PDF”**; plik można też upuścić
  w dowolnym miejscu strony importera
  (patrz [Importer publikacji](importer-publikacji.md#plik-pdf)),
- **Zgłoś publikację** (tylko dla zalogowanych — niezalogowany zgłaszający,
  także gdy uczelnia przyjmuje zgłoszenia bez logowania, wypełnia dane
  ręcznie, a PDF może tylko dołączyć jako plik) — w kroku „Dane”
  przeciągnięty albo wybrany PDF
  uzupełnia puste pola: tytuł, rok, DOI, a przy rozdziale tytuł książki;
  w kroku „Autorzy” wpisuje wszystkich autorów z pliku, w kolejności
  z pliku: autorów uczelni rozpoznanych w BPP (z aktualną jednostką i —
  gdy autor ma na rok pracy jedną — dyscypliną), a pozostałe osoby jako
  autorów spoza BPP (imiona, nazwisko, ORCID, afiliacja z pliku). Przy
  dostępie ograniczonym plik od razu trafia do zgłoszenia jako załącznik
  (patrz [Jak zgłosić nową publikację](../uzytkownik/zgloszenie-publikacji.md)).
- **Asystent AI** (Claude, ChatGPT i inne klienty MCP) — narzędzie
  `analizuj_pdf`: redaktor wkleja PDF i prosi „wrzuć to do bazy”, a asystent
  zamiast przepisywać dane z pliku „na oko” wysyła go do GROBID-a i od razu
  dostaje dopasowanie autorów, czasopisma i możliwych duplikatów z bazą
  (patrz [Asystent AI](../uzytkownik/asystent-ai.md#redagowanie-przez-asystenta)).
  Na instalacjach bez GROBID-a asystent w ogóle nie widzi tego narzędzia.

Gdy w pliku jest DOI, importer i formularz zgłoszeń same dociągają brakujące
dane z CrossRef i PBN
([łączenie źródeł danych](importer-publikacji.md#łączenie-źródeł-danych)).
Do CrossRef i PBN trafia tylko numer DOI — nigdy plik. PBN sprawdzany jest
dostępem aplikacji uczelni (jak w importerze); bez skonfigurowanego dostępu
do PBN zostaje sam CrossRef.

### Autorzy w formularzu zgłoszeń

Do kroku „Autorzy” trafia **cała lista autorów z pliku**, w kolejności
z pliku. Formularz szuka osób z pliku w BPP tymi samymi regułami co importer
(identyfikator osoby w PBN, ORCID, imiona i nazwisko), ale ostrzej, bo nie
ma redaktora, który poprawi złe dopasowanie. Jako **autora z BPP** wpisuje
osobę tylko wtedy, gdy:

- dopasowanie jest jednoznaczne — jeden kandydat, zgodny co najmniej co do
  pierwszego imienia i nazwiska (sam inicjał nie wystarcza),
- to **autor uczelni** (FD#640),
- identyfikator PBN autora nie różni się od identyfikatora osoby w pliku
  (inny identyfikator to inna osoba),
- osoba jest wśród pierwszych 50 autorów pliku (dalszych w BPP nie
  szukamy — przy pracach z setkami autorów to zbędne zapytania).

Każda inna osoba (także autor z BPP spoza uczelni i drugie dopasowanie do
tego samego autora) trafia do zgłoszenia jako **autor spoza BPP**: imiona,
nazwisko, ORCID i afiliacja z pliku, bez jednostki i dyscypliny. Do
zgłoszenia wpisujemy najwyżej 300 osób z pliku.

Lista z pliku jest **narzucona**: zgłaszający nie zmienia kolejności, nie
usuwa osób z pliku i nie poprawia danych autorów spoza BPP — może wybrać
dyscyplinę autorom z bazy (i jednostkę, gdy nie dało się jej ustalić). Osobę
spoza bazy z pliku może wskazać w bazie („To autor z uczelni — wskaż
w bazie”; zostaje na swoim miejscu listy), a pod listą dopisać autorów z bazy
BPP (tylko z bazy; dopisane wiersze można usuwać). Pilnuje tego serwer, nie
tylko interfejs: pola zablokowane biorą wartości z listy zapamiętanej
w sesji, wierszy nie może być mniej niż osób w pliku, a dopisany wiersz musi
wskazywać autora z bazy. Zgłoszenie musi mieć co najmniej jednego autora uczelni wybranego z bazy —
same osoby spoza BPP nie wystarczą. Autorów spoza BPP redaktor widzi na
stronie zgłoszenia (👤, z ORCID i afiliacją); po kliknięciu osoby dodaje ją
jako nowego autora (formularz autora w oknie popup, z danymi ze zgłoszenia)
albo wskazuje istniejącego autora (podpowiedź kandydatów, bez automatycznego
wiązania). Zmiana trafia do historii zgłoszenia. Do **„Dodaj wyd.
ciągłe/zwarte”** ze zgłoszenia trafiają tylko autorzy z BPP — niedopasowanych
wymienia komunikat nad formularzem. Importer publikacji bierze listę autorów ze
źródła (DOI, strona WWW), a nie ze zgłoszenia, i tam dopasowuje albo
zakłada autorów — autorzy spoza BPP ze zgłoszenia niczego w nim nie
zmieniają.
Czasopisma, streszczenia i słów kluczowych formularz zgłoszeń nie zapisuje
(nie ma na nie pól) — redaktor dostaje je z importera przy dodawaniu pracy.

## To opcja — domyślnie wyłączona

Odczyt wykonuje **GROBID** (<https://github.com/kermitt2/grobid>, licencja
Apache 2.0) — osobny kontener obok BPP. Bez niego BPP działa jak dotąd:
kafelka „Plik PDF” nie ma, a formularz zgłoszeń nie proponuje uzupełniania
danych z PDF.

Pliki nie opuszczają serwera: BPP wysyła je do kontenera GROBID w sieci
wewnętrznej Dockera, a GROBID nie łączy się z żadną usługą zewnętrzną
(konsolidację z CrossRef wykonuje BPP, z własną pamięcią podręczną).

## Wymagania serwera

GROBID trzyma w pamięci modele do rozpoznawania struktury dokumentu, więc
**potrzebuje stale ok. 3,5 GB RAM** — niezależnie od tego, ile plików
przetwarza. Kontener ma twardy limit **4 GB**.

| | Wymaganie |
|---|---|
| Wolny RAM na serwerze BPP | **co najmniej 4 GB** ponad to, co zużywa BPP z bazą |
| Serwer z bazą w Dockerze (typowy) | w praktyce **12–16 GB RAM** łącznie |
| CPU | bez znaczenia — pierwszy plik po starcie ~15 s, kolejne ~1 s |
| Dysk | obraz ~0,5 GB (`grobid/grobid:0.9.1-crf`) |

Na serwerze z 8 GB RAM i bazą PostgreSQL w Dockerze GROBID zabrałby pamięć,
którą baza wykorzystuje na pamięć podręczną — BPP zwolni. Na takim serwerze
opcji nie włączaj.

Używamy wariantu `-crf` obrazu GROBID. Wariant `-full` (modele deep
learning) jest dokładniejszy, ale ma ~15 GB i bez karty graficznej działa
wolno — w BPP się nie opłaca.

## Włączenie (bpp-deploy)

Dwa kroki, w dwóch różnych plikach `.env` — szczegóły w dokumentacji
[bpp-deploy](https://iplweb.github.io/bpp-deploy/konfiguracja/architektura/):

1. **Uruchom kontener** — w pliku `.env` w katalogu repozytorium
   `bpp-deploy` dodaj profil `grobid`:

    ```
    COMPOSE_PROFILES=grobid
    ```

    (gdy masz już inne profile, rozdziel je przecinkiem, np.
    `COMPOSE_PROFILES=html2docx,grobid`).

2. **Wskaż go BPP** — w pliku `.env` w katalogu konfiguracji
   (`$BPP_CONFIGS_DIR`):

    ```
    DJANGO_BPP_GROBID_URL=http://grobid:8070
    ```

Potem `make up`. Samo ustawienie adresu bez kontenera nie psuje BPP —
odczyt PDF zgłosi wtedy „Usługa odczytu PDF (GROBID) jest niedostępna”.

Opcjonalnie: `DJANGO_BPP_GROBID_TIMEOUT` — ile sekund BPP czeka na odpowiedź
GROBID-a (domyślnie 60).

## Wyłączenie

Usuń `DJANGO_BPP_GROBID_URL` z `.env` konfiguracji i profil `grobid`
z `COMPOSE_PROFILES`, potem `make up`. Rozpoczęte wcześniej importy z PDF
można dokończyć — dane są już w sesji importu.

## Co GROBID odczytuje, a czego nie

Odczytuje stronę tytułową: tytuł, autorów (z afiliacjami i ORCID, jeśli są
w pliku), DOI, rok, tytuł czasopisma, ISSN, tom, numer, strony, wydawcę,
streszczenie, słowa kluczowe, język.

Nie odczytuje:

- **skanów bez warstwy tekstowej** — importer pokaże komunikat, że nie
  rozpoznał tytułu,
- **typu pracy** — przy nagłówku z czasopismem importer zakłada artykuł,
  w pozostałych przypadkach typ wybiera redaktor,
- **licencji i dokładnej daty wydania** (tylko rok),
- **serii wydawniczych** typu „Working Papers 2026/3” — źródło wybiera
  redaktor.

Zdarza się, że nazwa instytucji (np. „Google Research”) trafi na listę
autorów — redaktor usuwa taki wpis w kroku dopasowania autorów. Dlatego
dane z PDF zawsze warto przejrzeć; najlepsze wyniki daje PDF z DOI.

## Pliki przesłane do importera

Importer zapisuje przesłane PDF-y na serwerze
(`MEDIA_ROOT/protected/importer_publikacji_pdf/`, katalog niedostępny
publicznie), bo odczyt wykonuje zadanie w tle. **Plików nic nie kasuje
samo** — decyduje o tym administrator.

Lista plików jest w module redagowania: **Importer publikacji → Sesje
importu**, przycisk **„📄 Pliki PDF”** nad listą. Widać tam nazwę pliku,
rozmiar, datę przesłania i sesję importu (ze statusem), a plik można
pobrać. Do kasowania są trzy akcje:

- **Skasuj pliki zakończonych importów** — pliki, których import jest
  zakończony, anulowany albo zakończony błędem, oraz pliki bez sesji,
- **Skasuj pliki starsze niż N dni** (domyślnie 30),
- **Skasuj zaznaczone**.

Skasowanie pliku nie zmienia zaimportowanych danych. W imporcie, który
jeszcze trwa, ponowne pobranie danych zgłosi wtedy brak pliku — trzeba go
przesłać jeszcze raz. Kasować może użytkownik z uprawnieniem do usuwania
sesji importu; samo uprawnienie do przeglądania pozwala oglądać i pobierać.

Formularz zgłoszeń niczego w tym katalogu nie zapisuje — plik trafia do
zgłoszenia zwykłą drogą, jako załącznik, i zostaje przy zgłoszeniu.
