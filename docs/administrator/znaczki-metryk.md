# Znaczki metryk na stronie publikacji (Dimensions, PlumX, scite)

Oprócz [znaczka Altmetric](altmetric.md) BPP może pokazywać na publicznej
stronie publikacji trzy kolejne znaczki metryk z serwisów zewnętrznych:

| Znaczek | Kto go dostarcza | Co pokazuje |
|---|---|---|
| **Dimensions** | Digital Science | liczbę cytowań w bazie Dimensions; po najechaniu także cytowania z ostatnich 2 lat i wskaźniki RCR/FCR |
| **PlumX** („Plum Print”) | Elsevier | pięć kategorii: użycie, zapisy (np. Mendeley), wzmianki, media społecznościowe, cytowania |
| **scite** (Smart Citations) | Research Solutions | ile cytowań publikację potwierdza, ile jej przeczy, a ile tylko o niej wspomina |

Wszystkie znaczki (razem z Altmetric) stoją obok siebie w osobnej karcie
**„Cytowania i wzmianki”**, pod kartą „Linki zewnętrzne” (to inna karta niż
„Metryki” z punktacją). Na wąskim ekranie zawijają się
do kolejnych wierszy. Gdy żaden serwis nie ma danych o publikacji, karta się
nie pokazuje (bez pustej ramki).

Znaczki mówią po angielsku: żaden z serwisów nie ma wersji polskiej (PlumX
ma tylko angielską i hiszpańską, Altmetric, Dimensions i scite — tylko
angielską).

## Kiedy znaczek się pojawia

- Uczelnia włączyła dany znaczek. Każdy włącza się **osobno** i każdy jest
  domyślnie **wyłączony**.
- Rekord ma **DOI**. Te trzy serwisy szukają publikacji wyłącznie po DOI —
  sam identyfikator PubMed nie wystarcza (w przeciwieństwie do Altmetric).
- Serwis ma jakieś dane o publikacji. Bez cytowań / metryk znaczek się nie
  pokazuje.

Znaczków nie ma na listach publikacji (wyniki wyszukiwania, strona autora,
jednostki) — tylko na stronie pojedynczego rekordu.

## Jak włączyć

1. W module redagowania otwórz **Uczelnia** i wybierz swoją uczelnię
   (patrz [Edycja danych uczelni](../redaktor/uczelnia.md)).
2. Otwórz zakładkę **„Rekord”**, sekcja **„Strona rekordu”**.
3. Zaznacz wybrane opcje:
    - **„Pokazuj znaczek Dimensions na stronie rekordu”**,
    - **„Pokazuj znaczek PlumX na stronie rekordu”**,
    - **„Pokazuj znaczek scite na stronie rekordu”**.

    Dla PlumX wybierz też **„Wygląd znaczka PlumX”**: kwiatek „Plum Print”
    ze szczegółami po najechaniu (domyślnie), mały znaczek, podsumowanie
    z liczbami w kategoriach albo pełną listę metryk. Pod listą widać
    podgląd wybranego wyglądu (zrzut znaczka przykładowej publikacji);
    zmienia się od razu po wybraniu innej opcji.
4. Zapisz. Publiczne strony odświeżą się od razu (zapis uczelni czyści
   pamięć podręczną stron).

Żaden z tych znaczków nie wymaga klucza API ani konfiguracji w BPP. Przed
włączeniem **sprawdź jednak warunki korzystania** — opisane niżej.

## Warunki korzystania — przeczytaj przed włączeniem

Znaczki są usługami firm trzecich i podlegają ich warunkom. BPP tylko
wstawia ich kod na stronę; **za zgodność z warunkami odpowiada uczelnia,
która znaczek włącza.** Stan warunków na grudzień 2026 r. (mogą się zmienić —
sprawdź u źródła):

### Dimensions

Według [strony znaczków Dimensions](https://badge.dimensions.ai/) znaczki
i Metrics API są **bezpłatne dla instytucji akademickich**, ale instytucja
musi się najpierw **zarejestrować** (podać podstawowe dane) i może je
umieszczać na stronach otwartych dla wszystkich i niekomercyjnych (reklamy
są dopuszczalne). Odpowiedź API Dimensions sama zastrzega, że użycie przez
niezarejestrowaną organizację nie jest autoryzowane. Pełne warunki:
[Dimensions Metrics API & Badges terms](https://dimensions.ai/policies/terms/metrics/).

### PlumX

Warunki widżetu PlumX („PlumX Metrics Artifact Widget Terms of Use”, na
[stronie dokumentacji widżetów](https://plumx.elsevier.com/plum/developers/widgets))
dają ograniczoną, odwołalną licencję na wyświetlanie widżetu na własnych
stronach i zastrzegają, że **widżetu nie wolno używać w celach
komercyjnych** bez pisemnej zgody Elsevier (strony z reklamami są
dopuszczalne). Elsevier może zmienić warunki bez uprzedzenia. Strona
[PlumX — integracja](https://www.elsevier.com/insights/metrics/plumx/integrate)
pisze, że widżet jest bezpłatny m.in. dla niekomercyjnych czasopism open
access i repozytoriów „na wniosek i po akceptacji”.

BPP używa **nowej wersji widżetu** (`<plumx-widget>`, skrypt
z `plumx.elsevier.com`). Stara dokumentacja na `plu.mx` ma zostać wyłączona
1 lutego 2027 r.

### scite

[scite](https://scite.ai/badge) pisze, że znaczek jest bezpłatny **„do
użytku osobistego albo dla prac, których jesteś autorem”**. Organizacje mogą
go używać, ale scite prosi je o kontakt
(customersupport@researchsolutions.com) z opisem, jak znaczek będzie
używany. **Uczelnia włącza znaczek scite na własną odpowiedzialność —
przed włączeniem napisz do scite i uzyskaj zgodę.**

## Prywatność

Każdy znaczek to **zewnętrzny skrypt**. Gdy jest włączony, przeglądarka
osoby oglądającej stronę publikacji łączy się z serwerami danego serwisu,
który dostaje m.in. adres IP odwiedzającego, informacje o przeglądarce,
adres oglądanej strony i DOI publikacji:

| Znaczek | Serwery |
|---|---|
| Dimensions | `badge.dimensions.ai`, `metrics-api.dimensions.ai` |
| PlumX | `plumx.elsevier.com`, `api.plu.mx` |
| scite | `cdn.scite.ai`, `api.scite.ai` (oraz Google Fonts — czcionka IBM Plex) |

Dlatego:

- skrypt serwisu ładuje się **tylko na stronach publikacji z jego
  znaczkiem** (rekord z DOI); inne strony BPP się z nim nie łączą,
- przy wyłączonej opcji nic nie jest pobierane z danego serwisu,
- jeżeli uczelnia publikuje informację o przetwarzaniu danych / politykę
  cookies, warto dopisać tam włączone serwisy jako dostawców treści
  zewnętrznych.

## Content-Security-Policy

Domeny serwisów **nie** są w domyślnej polityce CSP. BPP dopisuje je tylko
w odpowiedziach ze znaczkiem danego serwisu (przy kilku znaczkach — domeny
wszystkich), więc pozostałe strony mają politykę bez zmian:

| Znaczek | `script-src` | `connect-src` | inne |
|---|---|---|---|
| Dimensions | `https://badge.dimensions.ai` | `https://badge.dimensions.ai`, `https://metrics-api.dimensions.ai` | `style-src https://badge.dimensions.ai` |
| PlumX | `https://plumx.elsevier.com` | `https://api.plu.mx` | — |
| scite | `https://cdn.scite.ai` | `https://api.scite.ai` | `font-src https://cdn.scite.ai` |

Skąd te domeny: Dimensions pobiera konfigurację (`config.json`) i liczby
cytowań przez `fetch`/XHR oraz dociąga własny arkusz stylów; PlumX i scite
pobierają dane przez `fetch`, a style wstrzykują inline (mieści je
`'unsafe-inline'` w `style-src`). Obrazki mieszczą się w domyślnym
`img-src https:`. scite importuje czcionkę z Google Fonts, którą domyślna
polityka już dopuszcza; bez niej znaczek też działa.

Jeżeli używasz własnej polityki (`DJANGO_BPP_CSP_POLICY`, patrz
[Konfiguracja zaawansowana](zaawansowane.md#content-security-policy-csp)),
BPP dopisze domeny tylko do dyrektyw, które w niej są. Gdy Twoja polityka
ich nie ma (opiera się tylko na `default-src`), dopisz domeny ręcznie;
PlumX i scite potrzebują też `'unsafe-inline'` w `style-src`.
