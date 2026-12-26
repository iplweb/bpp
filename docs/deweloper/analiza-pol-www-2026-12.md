# Analiza pól „Adres WWW (płatny dostęp)” i „Adres WWW (wolny dostęp)” (grudzień 2026)

Rekord publikacji ma dwa pola adresu: `www` („Adres WWW (płatny dostęp)”) i
`public_www` („Adres WWW (wolny dostęp)”), każde z własną datą dostępu
(`dostep_dnia`, `public_dostep_dnia`). Pytanie: ile rekordów na instalacjach
klientów ma wypełnione **oba** pola, i czy wystarczy jedno pole „Adres WWW” plus
osobne określenie trybu dostępu (płatny/wolny, licencja OA).

Powód: FD 739 (UAFM). Adres z CrossRef zawsze trafia do pola płatnego, także
gdy praca jest w otwartym dostępie, a redaktorzy przenoszą go ręcznie. Michał
odrzucił automatyczne przenoszenie płatny → wolny na ekranie „Wzbogać z PBN”
(wycięte z PR 1495, streszczenia z CrossRef przy wzbogacaniu). Najpierw dane.

## W skrócie

- **Oba pola naraz wypełnia prawie nikt.** Na 201 136 rekordach (7 instalacji)
  dwa *różne* adresy ma 1 113 rekordów (0,55%), z czego **1 099 na UP Lublin**,
  i to prawie wyłącznie w pracach z lat ≤ 2015. Na pozostałych sześciu
  instalacjach dwa różne adresy ma razem 14 rekordów.
- Ten sam adres w obu polach ma 5 329 rekordów, z czego 5 311 na UP (stare
  rekordy, ≤ 2015). To duplikat, nie dwie informacje.
- **Pole nie mówi, jaki jest dostęp.** Na wszystkich instalacjach w polu
  „wolny dostęp” jest ~13 tys. rekordów bez żadnej informacji OA (głównie
  adres z PBN `publicUri`), a w polu „płatny dostęp” 403 rekordy z licencją
  lub trybem OA (głównie adres z CrossRef; na APOŻ to 153 z 438 rekordów
  z samym adresem płatnym). O tym, czy praca jest w otwartym dostępie,
  mówią pola `openaccess_*`, nie to, które pole adresu jest wypełnione.
- **PBN dostaje zawsze jeden adres**: `publicUri` = `public_www`, a gdy
  puste, `www`. Wybór pola nie zmienia tego, co trafia do PBN, poza
  wspomnianymi 1,1 tys. rekordów UP, gdzie i tak wygrywa `public_www`.
- **Eksporty BibTeX, RIS, CERIF i OAI-PMH czytają tylko `www`.** Rekordy
  z samym adresem „wolnym” (50 644, wszystkie typy razem) wychodzą w nich
  bez adresu.
- Rekomendacja: **jedno pole „Adres WWW”**; dostęp opisują istniejące pola
  OpenAccess. Szczegóły i warunki w sekcji [Propozycja](#propozycja).

## Dane

Kopie zapasowe baz produkcyjnych wszystkich siedmiu instalacji BPP
z inwentarza `iplweb-hosts` (`bpp-test.umlub.pl` i
`publikacje-test.up.lublin.pl` to serwery testowe, pominięte). Niczego nie
pobierano z serwerów: kopie były lokalnie (`~/Backups/…`, część zaszyfrowana
w `~/Backups/dropbox/…`).

| Instalacja | Kopia z dnia |
|---|---|
| APOŻ (`bpp.apoz.edu.pl`) | 17.12.2026 |
| IHiT (`bpp.ihit.waw.pl`) | 04.12.2026 |
| IPIS PAN (`bpp.ipispan.edu.pl`) | 04.12.2026 |
| PIWet (`bpp.piwet.pulawy.pl`) | 04.12.2026 |
| UAFM (`nauka.uafm.edu.pl`) | 04.12.2026 |
| UMLub (`bpp.umlub.pl`) | 04.12.2026 |
| UP Lublin (`publikacje.up.lublin.pl`) | 04.12.2026 |

Pola `www`/`public_www` mają (przez `ModelZWWW`): wydawnictwa ciągłe,
wydawnictwa zwarte, prace doktorskie i habilitacyjne (dziedziczą po
`Wydawnictwo_Zwarte_Baza`) oraz patenty. Pola OpenAccess (`openaccess_licencja`,
`openaccess_tryb_dostepu` itd.) mają tylko wydawnictwa ciągłe i zwarte.
Liczone są rekordy spoza kosza (`deleted_at IS NULL`).

### Kategorie

| Kategoria | Znaczenie |
|---|---|
| tylko płatny | `www` niepuste, `public_www` puste |
| tylko wolny | `public_www` niepuste, `www` puste |
| oba identyczne | ten sam tekst w obu polach; w tabelach doliczone „równoważne”: ten sam adres po pominięciu `http`/`https`, `www.`, końcowego `/`, wielkości liter i `dx.doi.org` → `doi.org` (4 rekordy na UP) |
| oba różne | dwa różne adresy |
| żadne | oba pola puste |
| OA | rekord ma licencję OA lub tryb dostępu OA |

## Wyniki

### Wszystkie typy rekordów razem

| Instalacja | rekordów | tylko płatny | tylko wolny | oba identyczne | oba różne | żadne |
|---|--:|--:|--:|--:|--:|--:|
| APOŻ | 2 452 | 438 | 762 | 4 | 1 | 1 247 |
| IHiT | 2 220 | 395 | 1 250 | 0 | 1 | 574 |
| IPIS PAN | 550 | 68 | 374 | 0 | 3 | 105 |
| PIWet | 1 922 | 2 | 1 783 | 0 | 2 | 135 |
| UAFM | 6 243 | 276 | 5 350 | 2 | 4 | 611 |
| UMLub | 124 407 | 10 598 | 26 611 | 12 | 3 | 87 183 |
| UP Lublin | 63 342 | 3 574 | 14 514 | 5 311 | 1 099 | 38 844 |
| **razem** | **201 136** | **15 351** | **50 644** | **5 329** | **1 113** | **128 699** |

### Według typu rekordu

Pominięte typy bez rekordów (np. patenty poza UMLub i UP).

| Instalacja | typ | razem | tylko płatny | tylko wolny | identyczne | różne | żadne |
|---|---|--:|--:|--:|--:|--:|--:|
| APOŻ | ciągłe | 1 330 | 355 | 488 | 4 | 1 | 482 |
| APOŻ | zwarte | 1 121 | 83 | 274 | 0 | 0 | 764 |
| APOŻ | doktorskie | 1 | 0 | 0 | 0 | 0 | 1 |
| IHiT | ciągłe | 1 822 | 393 | 1 114 | 0 | 1 | 314 |
| IHiT | zwarte | 398 | 2 | 136 | 0 | 0 | 260 |
| IPIS PAN | ciągłe | 399 | 57 | 285 | 0 | 3 | 54 |
| IPIS PAN | zwarte | 151 | 11 | 89 | 0 | 0 | 51 |
| PIWet | ciągłe | 1 704 | 2 | 1 634 | 0 | 2 | 66 |
| PIWet | zwarte | 218 | 0 | 149 | 0 | 0 | 69 |
| UAFM | ciągłe | 3 970 | 256 | 3 551 | 2 | 4 | 157 |
| UAFM | zwarte | 2 273 | 20 | 1 799 | 0 | 0 | 454 |
| UMLub | ciągłe | 66 925 | 7 441 | 19 258 | 10 | 3 | 40 213 |
| UMLub | zwarte | 54 900 | 3 144 | 7 134 | 2 | 0 | 44 620 |
| UMLub | doktorskie | 2 083 | 4 | 43 | 0 | 0 | 2 036 |
| UMLub | habilitacyjne | 39 | 0 | 0 | 0 | 0 | 39 |
| UMLub | patenty | 460 | 9 | 176 | 0 | 0 | 275 |
| UP Lublin | ciągłe | 37 329 | 2 851 | 11 299 | 4 967 | 1 030 | 17 182 |
| UP Lublin | zwarte | 25 665 | 691 | 3 059 | 344 | 37 | 21 534 |
| UP Lublin | habilitacyjne | 140 | 1 | 24 | 0 | 0 | 115 |
| UP Lublin | patenty | 208 | 31 | 132 | 0 | 32 | 13 |

### Oba pola według roku publikacji

Liczba rekordów z oboma polami (identyczne / różne). Poza UP i UMLub
wszystko poniżej 5 rekordów na przedział.

| Instalacja | do 2015 | 2016–2020 | od 2021 |
|---|--:|--:|--:|
| UP Lublin | 5 310 / 1 093 | 0 / 6 | 1 / 0 |
| UMLub | 5 / 3 | 4 / 0 | 3 / 0 |
| pozostałe razem | 0 / 2 | 0 / 0 | 6 / 9 |

Na UP to spuścizna dawnej praktyki wprowadzania danych (sprzed 2016); od
2016 r. nikt na żadnej instalacji nie wypełnia obu pól w zauważalnej skali.

### Co jest w rekordach z dwoma różnymi adresami

UP Lublin (1 099 rekordów):

| Na czym polega różnica | rekordów | z OA |
|---|--:|--:|
| ta sama domena, inna ścieżka | 586 | 299 |
| wolny = PDF/pobieranie, płatny = strona | 312 | 277 |
| różne domeny | 127 | 80 |
| płatny = PDF/pobieranie, wolny = strona | 71 | 60 |
| jedno z pól to doi.org | 3 | 1 |

Najczęstsze pary domen (płatny → wolny) z przykładowymi rekordami
(`c` = wydawnictwo ciągłe, `z` = zwarte, `p` = patent, liczba = id):

| płatny | wolny | rekordów | z OA | przykłady |
|---|---|--:|--:|---|
| medycynawet.edu.pl | medycynawet.edu.pl | 217 | 21 | c36383, c35965, c35652 |
| degruyter.com | degruyter.com | 82 | 82 | c36665, c36337, c36223 |
| ir.ptir.org | ir.ptir.org | 31 | 31 | c36149, c35866, c35865 |
| ipu.uprp.pl | grab.uprp.pl | 26 | 0 | p28850, p24491, p24490 |
| pttz.org | pttz.org | 25 | 25 | c35993, c35430, c34013 |
| onlinelibrary.wiley.com | onlinelibrary.wiley.com | 24 | 6 | c36457, c35941, c35554 |
| pan-ol.lublin.pl | pan-ol.lublin.pl | 23 | 23 | c35497, c35496, c35495 |
| vetpol.org.pl | vetpol.org.pl | 23 | 22 | c36588, c36554, c36453 |
| ptz.icm.edu.pl | ptz.icm.edu.pl | 21 | 21 | c35959, c35958, c34543 |
| sciencedirect.com | sciencedirect.com | 19 | 1 | c36079, c35867, c34909 |

Z przejrzanej próbki 30 losowych par: w typowym rekordzie UP pole „płatne”
zawiera **stronę numeru czasopisma, archiwum albo stronę główną
czasopisma** (spis treści), a pole „wolne” **konkretny artykuł lub jego
PDF**. Czyli pola znaczyły tam „adres ogólny” i „adres tej pracy”, nie
„płatny” i „wolny”. Wyjątek z dwiema sensownymi informacjami to patenty
(32 rekordy): Wiadomości Urzędu Patentowego (`ipu.uprp.pl`) i wpis
w rejestrze (`grab.uprp.pl`, `regserv.uprp.pl`).

Pozostałe instalacje (14 rekordów, przejrzane wszystkie):

- ten sam artykuł pod dwiema postaciami adresu, zwykle adres z CrossRef
  w jednym polu i adres z PBN w drugim (APOŻ c8898: `link.springer.com/10.1007/…`
  i `…/article/10.1007/…`; IHiT c1132; UAFM c8936; PIWet c9882);
- PDF i strona tego samego artykułu (UMLub c33647, c28435, c78650);
- strona wydawcy lub EBSCO i ResearchGate (UAFM c8996, c8988, c9154);
- strona główna czasopisma i artykuł (PIWet c9878);
- **dwa adresy, które wyglądają na dwie różne prace** (IPIS PAN c2652,
  c2797, c2801: różne czasopisma, różne DOI), więc pewnie błąd przy
  wprowadzaniu, do sprawdzenia przez IPIS. W dwóch z nich adres ma
  doklejony znacznik unikalności `#bpp-auto-url-…`.

### Pola OpenAccess a wypełnione pole adresu

Tylko wydawnictwa ciągłe i zwarte. „Z OA” = licencja lub tryb dostępu OA.

| Instalacja | z OA | OA: adres tylko w wolnym | OA: adres tylko w płatnym | OA: oba | OA: bez adresu | tylko płatny: z OA / razem |
|---|--:|--:|--:|--:|--:|--:|
| APOŻ | 203 | 36 | **153** | 4 | 10 | 153 / 438 |
| IHiT | 451 | 415 | 12 | 0 | 24 | 12 / 395 |
| IPIS PAN | 227 | 166 | 36 | 2 | 23 | 36 / 68 |
| PIWet | 573 | 557 | 0 | 0 | 16 | 0 / 2 |
| UAFM | 1 607 | 1 553 | 2 | 0 | 52 | 2 / 276 |
| UMLub | 23 261 | 22 972 | 116 | 11 | 162 | 116 / 10 585 |
| UP Lublin | 13 081 | 11 572 | 84 | 1 243 | 182 | 84 / 3 542 |

I w drugą stronę: rekordy z adresem tylko w polu „wolny dostęp”, ale **bez**
licencji i trybu OA:

| APOŻ | IHiT | IPIS PAN | PIWet | UAFM | UMLub | UP Lublin |
|--:|--:|--:|--:|--:|--:|--:|
| 726 z 762 | 835 z 1 250 | 208 z 374 | 1 226 z 1 783 | 3 797 z 5 350 | 3 420 z 26 392 | 2 786 z 14 358 |

Najczęstsze domeny z samym adresem „płatnym” przy rekordach z OA: APOŻ —
mdpi.com (64), zeszytynaukowe-sgsp.pl (34), linkinghub.elsevier.com (7),
link.springer.com (7), nature.com (7). MDPI to wydawca wyłącznie OA, więc
etykieta „płatny dostęp” jest tu po prostu nieprawdziwa. To jest przypadek
z FD 739.

Bez OA pole „płatne” to głównie serwisy wydawców (sciencedirect.com,
onlinelibrary.wiley.com, link.springer.com, tandfonline.com,
ashpublications.org), ale też **katalogi bibliotek** (katalogi.bn.org.pl:
784 rekordy na UMLub, katalog.nukat.edu.pl: 110 na UP) i strony wydawnictw
książkowych (pzwl.pl, sigma-not.pl). Pole „wolne” bez OA to w większości
adresy przyjęte z PBN (`publicUri`) i strony instytucji (np. na APOŻ
kursy-szkolenia.sgsp.edu.pl: 126, czasopismologistyka.pl: 53).

Drobne: na APOŻ 34 adresy w polu „wolnym” nie mają schematu (`www.…`,
`piz.san.edu.pl/…`), więc nie są klikalne. Z innych instalacji ten
przypadek nie był liczony osobno.

## Skąd adresy trafiają do pól

| Źródło | Pole |
|---|---|
| CrossRef (formularz, „Pobierz z CrossRef”), `crossref_bpp/admin/helpers.py` | `www` (adres `resource.primary.URL`) |
| Importer publikacji (`importer_publikacji/views/publikacja.py`) | `www` |
| Wzbogacanie rekordu (`importer_publikacji/wzbogacanie/pola.py`) | z PBN → `public_www`, z innych źródeł → `www`; drugie pole jest sprawdzane jako „alternatywa” |
| Import z PBN (`pbn_integrator/importer/{articles,books,chapters}.py`) | `public_www` (z `publicUri`) |
| Zgłoszenie publikacji (`bpp/admin/zglos_publikacje_helpers.py`) | `public_www` |
| Redaktor ręcznie | dowolne |

Czyli o polu decyduje **źródło danych**, nie dostęp do pracy.

## Gdzie pola są czytane

| Miejsce | Co czyta |
|---|---|
| PBN, `pbn_api/adapters/wydawnictwo.py` (`_build_public_uri`) | `publicUri` = `public_www`, potem `www`, dla rozdziału bez adresu — adres książki (też `public_www`, potem `www`) |
| PBN: brak DOI i adresu | błąd „Musi być DOI lub adres WWW” — wystarcza dowolne z dwóch pól |
| PBN: data OA (`_build_open_access_release_date`) | po polach OA fallback `public_dostep_dnia`, potem `dostep_dnia` |
| PBN: `openAccess` (licencja, wersja, czas) | tylko pola `openaccess_*`, **nie** zależy od pola adresu |
| Strona rekordu (`browse/praca_tabela*.html`) | jeden adres: `public_www`, a gdy puste, `www` |
| Linki zewnętrzne na stronie rekordu, metadane cytowań (`citation_*`) | `public_www`, potem `www` |
| Wyszukiwanie „Strona WWW ustawiona”, kompletność POLON | któreś z dwóch |
| Unikalność adresu (`poszukaj_duplikatu_pola_www_i_ewentualnie_zmien`, `#bpp-auto-url`) | oba pola, krzyżowo |
| Porównanie z CrossRef (`crossref_bpp/core.py`) | oba pola |
| Pobieranie odpowiedników z PBN (`pbn_integrator/pobieranie_odpowiednikow.py`) | oba pola |
| API v1 (`api_v1/serializers/*`) | oba pola osobno (`www`, `dostep_dnia`, `public_www`, `public_dostep_dnia`) |
| DSpace (`dspace_api/pola.py`) | oba do wyboru w mapowaniu, domyślnie nie wysyłane |
| **BibTeX** (`bpp/export/bibtex.py`), **RIS** (`bpp/export/ris.py`) | **tylko `www`** |
| **CERIF** (`cerif_export/cerif/publication.py`, `patent.py`) | **tylko `www`** |
| **OAI-PMH** (`bpp/views/oai.py`, `dc:source`) | **tylko `www`** |

Poza czterema eksportami z ostatnich wierszy wszystko, co pokazuje albo
wysyła *jeden* adres, i tak robi „wolny, a jak go nie ma, to płatny”.
Rozróżnienie wykorzystują naprawdę tylko API v1 (oddaje oba pola)
i formularze. Te cztery eksporty gubią adres w rekordach z samym
`public_www` (razem 50 644 rekordy wszystkich typów). To błąd niezależny
od decyzji niżej.

## Wnioski

1. W obecnych danych **etykiety „płatny/wolny dostęp” nie opisują dostępu**.
   Pole wybiera źródło danych (CrossRef → płatne, PBN → wolne). Informacja
   o dostępie jest w polach OpenAccess i z polem adresu zgadza się tylko
   wtedy, gdy adres przyszedł z PBN.
2. **Dwa różne adresy w jednym rekordzie to margines**: 1 113 rekordów na
   201 tys., w 99% stare rekordy UP Lublin (adres numeru + adres artykułu)
   i 32 patenty UP (biuletyn + rejestr).
3. Dla PBN i dla strony rekordu połączenie pól **nic nie zmienia**: oba już
   teraz biorą jeden adres w kolejności `public_www` → `www`.
4. Dla redaktorów dwa pola to koszt bez zysku: FD 739 to ręczne przenoszenie
   adresu tylko po to, żeby etykieta się zgadzała, a import z dwóch źródeł
   rozkłada ten sam rodzaj adresu do dwóch różnych pól.

## Propozycja

**Jedno pole „Adres WWW” + dostęp opisany polami OpenAccess**, które już są
(licencja, tryb dostępu, wersja tekstu, czas udostępnienia). Nie trzeba
nowego pola „tryb dostępu”: rekord z licencją lub trybem OA jest w wolnym
dostępie; brak informacji OA = dostęp nieokreślony (nie „płatny”).
Ustawienie konfiguracyjne „jedno pole / dwa pola” odradzam: koszt utrzymania
obu wariantów w kilkunastu miejscach z tabeli wyżej, a żadna instalacja
nie potrzebuje dziś dwóch pól.

Warunki i kolejność, gdyby to robić:

1. **Najpierw, niezależnie od decyzji:** BibTeX, RIS, CERIF i OAI-PMH niech
   biorą `public_www or www` (jak PBN i strona rekordu). Mała zmiana, od
   razu dodaje adres ~50 tys. rekordom w eksportach.
2. **Migracja danych:** zostaje jedno pole; wartość = `public_www`, a gdy
   puste, `www` (ta sama kolejność co PBN, więc nic nie zmienia się w tym,
   co już wysłano). Daty: `public_dostep_dnia`, a gdy pusta, `dostep_dnia`.
   Identyczne pary (5 329) łączą się same.
3. **1 113 rekordów z dwoma różnymi adresami** (prawie wszystkie UP): drugi
   adres trzeba gdzieś zachować. Do wyboru: (a) dodatkowe pole „Inny adres
   WWW” bez znaczenia dla eksportów, (b) dopisanie do adnotacji, (c) lista do
   akceptacji UP, zanim cokolwiek zmienimy. Hurtowa zmiana danych klienta,
   więc najpierw podgląd i akceptacja klienta.
4. **API v1** oddaje oba pola. Dla zgodności przez jakiś czas dalej zwracać
   `www` i `public_www` (np. oba z tą samą wartością albo `public_www` tylko
   przy rekordach z OA) i zapowiedzieć zmianę w dokumentacji API.
5. Przy okazji przegląd miejsc z tabeli „Gdzie pola są czytane”: unikalność
   adresu, porównanie z CrossRef, wzbogacanie, odpowiedniki PBN, mapowanie
   DSpace, widok `Rekord` (`bpp/models/cache/rekord.py`, SQL-owy union
   z kolumnami obu pól).

Wariant minimalny (gdyby jednak zostawić dwa pola): zmienić etykiety na
neutralne, np. „Adres WWW” i „Adres WWW (inny)”, i zrobić tylko punkt 1.
FD 739 by to załatwiło (etykieta przestaje kłamać), bez migracji.

Dla UAFM (FD 739): na UAFM „płatne” pole z licencją OA mają tylko 2 rekordy,
a z 276 rekordów z samym adresem płatnym 257 ma DOI. W praktyce: adresy
z CrossRef idą do PBN tak samo jak „wolne” (`publicUri` bierze oba), więc
przenoszenie ręczne nic nie zmienia w PBN.

## Jak powtórzyć

Zapytania: `bin/analiza-pol-www.sql`. Działają na żywej bazie (tylko
odczyt; tworzą widok tymczasowy):

```bash
uv run python src/manage.py dbshell < bin/analiza-pol-www.sql
```

Na kopii zapasowej (katalog `pg_dump -Fd` albo `db-backup-*.tar.gz`):
`bin/analiza-pol-www.py` odtwarza w jednorazowym kontenerze
`postgres:18.6` tylko 8 potrzebnych tabel (`pg_restore -t`), uruchamia
zapytania, drukuje tabele Markdown i usuwa kontener.

```bash
mkdir -p ~/.cache/analiza-www/ipis
rbw get "ipl-backups gpg" | gpg --batch -q --pinentry-mode loopback \
    --passphrase-fd 0 -d ~/Backups/dropbox/ipis/db-backup-….tar.gz.gpg \
    | tar xz -C ~/.cache/analiza-www/ipis
systemd-run --user --scope -q --slice=pytest.slice -p MemoryMax=4G -- \
    python3 -I bin/analiza-pol-www.py --nazwa ipis \
    --json ~/.cache/analiza-www/ipis.json \
    ~/.cache/analiza-www/ipis/db-backup-…
rm -rf ~/.cache/analiza-www/ipis
```

`--probka PLIK` zapisuje dodatkowo 40 losowych par „oba różne” z pełnymi
adresami, do przejrzenia na miejscu. Nie wklejać ich do dokumentów: ścieżki
adresów często zawierają tytuł pracy albo nazwisko autora.

Kopii nie rozpakowywać do katalogu tymczasowego sesji (`/tmp` to tmpfs,
czyli RAM): największa (UMLub) ma ~0,9 GB.
