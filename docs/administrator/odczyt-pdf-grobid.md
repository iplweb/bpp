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
  autorów uczelni rozpoznanych w BPP wpisuje w kroku „Autorzy” (z aktualną
  jednostką i — gdy autor ma na rok pracy jedną — dyscypliną). Przy
  dostępie ograniczonym plik od razu trafia do zgłoszenia jako załącznik
  (patrz [Jak zgłosić nową publikację](../uzytkownik/zgloszenie-publikacji.md)).

Gdy w pliku jest DOI, importer i formularz zgłoszeń same dociągają brakujące
dane z CrossRef i PBN
([łączenie źródeł danych](importer-publikacji.md#łączenie-źródeł-danych)).
Do CrossRef i PBN trafia tylko numer DOI — nigdy plik. PBN sprawdzany jest
dostępem aplikacji uczelni (jak w importerze); bez skonfigurowanego dostępu
do PBN zostaje sam CrossRef.

### Autorzy w formularzu zgłoszeń

Formularz szuka osób z pliku w BPP tymi samymi regułami co importer
(identyfikator osoby w PBN, ORCID, imiona i nazwisko), ale ostrzej, bo nie
ma redaktora, który poprawi złe dopasowanie:

- wpisuje tylko autora dopasowanego jednoznacznie — jednego kandydata,
  zgodnego co najmniej co do pierwszego imienia i nazwiska (sam inicjał
  nie wystarcza),
- tylko **autorów uczelni** — osoby spoza uczelni zgłaszający dodaje sam,
- autor z innym identyfikatorem PBN niż osoba w pliku to inna osoba.

Zgłaszający widzi wpisanych autorów i może ich zmienić albo usunąć.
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
