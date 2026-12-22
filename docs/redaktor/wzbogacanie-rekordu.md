# Wzbogacanie rekordu danymi z CrossRef i PBN

Rekord jest już w BPP, a chcesz sprawdzić, czy w CrossRef albo w PBN są
dane, których w nim brakuje albo które się różnią — bez importowania pracy
od nowa. Do tego służą przyciski **„🧩 Wzbogać z CrossRef”** i **„🧩 Wzbogać
z PBN”** w formularzu wydawnictwa ciągłego i zwartego (moduł redagowania,
prawy górny róg, obok „Historia”).

- „Wzbogać z CrossRef” jest widoczny, gdy rekord ma wypełnione pole
  **„DOI”** — CrossRef wyszukuje publikacje po numerze DOI.
- „Wzbogać z PBN” jest widoczny, gdy rekord ma wskazany **„Odpowiednik
  w PBN”**.

Przyciski wymagają uprawnienia do zmiany rekordu — wzbogacić rekord może
każdy, kto może go otworzyć i zmienić w formularzu modułu redagowania
(także w instalacji z kilkoma uczelniami). Są osobną funkcją —
przyciski „Pobierz po DOI” / „Pobierz po ISBN” przy polu „Odpowiednik
w PBN” działają jak dotąd.

## Porównanie: źródło ↔ BPP {#porownanie}

Po kliknięciu otwiera się lista różnic dla tego jednego rekordu. Na górze
jest podsumowanie:

- **„✅ Wszystko się zgadza”** — źródło nie ma nic, czego brakuje
  w rekordzie albo co się od niego różni, albo
- **„Różni się N pól: …”** z nazwami pól.

Niżej tabela, pole po polu: po lewej wartość **w źródle**, po prawej
**w rekordzie BPP**, w środku **„Zmiana po przeniesieniu”** — w tekstach
(tytuł, streszczenie) różnice są zaznaczone na poziomie słów (usuwane
przekreślone na czerwono, dodawane na zielono). W nagłówkach kolumn są
przyciski **„🔗 Otwórz w PBN”** (z CrossRef: **„🔗 Otwórz stronę DOI”**)
i **„🔗 Otwórz w BPP”** — otwierają w nowej karcie publikację w źródle
i stronę rekordu w BPP. Przy każdym polu jest status:

| Status | Znaczenie |
|---|---|
| zgodne | wartość w źródle i w BPP jest ta sama |
| różne | obie strony mają wartość, ale inną |
| brak w BPP | źródło ma wartość, pole w BPP jest puste |
| brak w źródle | pole jest wypełnione tylko w BPP — nie ma czego przenosić |
| nie rozpoznano | źródło podaje język, licencję albo inną wartość Open Access, której nie ma w słowniku BPP |

Różnice w samym zapisie nie są pokazywane jako różnice: kreski w ISSN
i ISBN, wielkość liter w DOI, półpauza zamiast łącznika w zakresie stron,
znaczniki HTML i podwójne odstępy w tytule. ISSN zapisany w BPP w polu
„e-ISSN” (i odwrotnie) oraz adres WWW wpisany w polu wolnego dostępu są
uznawane za zgodne, z dopiskiem, w którym polu jest wartość.

Porównywane pola: tytuł oryginalny, tytuł (z CrossRef — tytuł w języku
oryginału), rok, DOI, tom, nr zeszytu, strony, ISSN, e-ISSN, ISBN, e-ISBN,
adres WWW, język, licencja otwartego dostępu, słowa kluczowe
i streszczenie. Przy porównaniu z PBN dochodzą pozostałe dane otwartego
dostępu: tryb dostępu (w PBN „Sposób udostępnienia”), wersja tekstu, czas
udostępnienia, ilość miesięcy i data udostępnienia (CrossRef ich nie
podaje). Dane ze źródeł są odczytywane tak samo jak w
[importerze publikacji](importer-publikacji.md).

## Przenoszenie wybranych pól {#przenoszenie}

1. Zaznacz pola, które chcesz przenieść (pole wyboru przy nazwie pola;
   przycisk **„☑️ Zaznacz wszystkie różnice”** zaznacza wszystkie naraz).
   Pole wyboru bywa też przy polu „zgodnym” — wtedy przeniesienie tylko
   porządkuje rekord (opis przy polu mówi, co zrobi — np. ustawienie
   języka streszczenia).
   Takich pól przycisk „Zaznacz wszystkie różnice” nie zaznacza.
2. Kliknij **„⬇️ Przenieś zaznaczone pola do BPP”** na dolnej belce.

Zmieniają się **tylko zaznaczone pola** — do bazy zapisywane są wyłącznie
one (i data ostatniej zmiany rekordu); reszta rekordu zostaje bez zmian.
Samo otwarcie porównania niczego w rekordzie nie zmienia. Po zatwierdzeniu
wracasz do porównania i widzisz stan po zmianie.

- **Słowa kluczowe**: przeniesienie **dopisuje brakujące** słowa; słowa
  wpisane w rekordzie ręcznie zostają. Dane z PBN są porównywane osobno dla
  pola „Słowa kluczowe” i „Słowa kluczowe -- język angielski” — angielskie
  słowa z PBN trafiają do pola angielskiego. CrossRef nie dzieli słów na
  języki, więc są porównywane ze wszystkimi słowami rekordu, a brakujące
  trafiają do pola „Słowa kluczowe”. Słowa dłuższego niż 100 znaków (w polu
  angielskim: 255) nie da się przenieść — zwykle to kilka słów sklejonych
  w źródle w jedno; wpisz je ręcznie.
- **Streszczenie**: każde streszczenie ze źródła to osobny wiersz, z nazwą
  języka (PBN podaje streszczenia w kilku językach — porównywane są
  wszystkie). „Zgodne”, gdy rekord ma streszczenie o tym samym tekście;
  „różne”, gdy ma inne w tym samym języku; „brak w BPP”, gdy w tym języku
  nie ma żadnego. Przeniesienie **dodaje** streszczenie jako kolejne, we
  właściwym języku; streszczenia już wpisane w rekordzie zostają.
  Znaczniki (np. `<jats:p>` w streszczeniach z CrossRef) i nagłówek
  „Abstract” nie mają znaczenia przy porównaniu tekstu. W BPP streszczenie
  z CrossRef zostaje takie, jak w CrossRef; znaczniki JATS są usuwane
  dopiero przy wysyłce do PBN (indeks górny i potęgi we wzorach zostają
  zapisane jako znaki w indeksie górnym, np. „10³”, a ułamki jako „1/2”,
  żeby nie zmienić liczb).
  Wyjątki dla streszczenia w rekordzie **bez określonego języka** (typowo
  skopiowanego wcześniej z CrossRef):

    - ma ten sam tekst — wiersz jest „zgodny”, ale z polem wyboru:
      przeniesienie ustawia mu język; tekst w BPP się nie zmienia. Pola
      nie ma, gdy treść jest wyraźnie w innym języku niż podany przez
      źródło (np. angielski tekst, który PBN zwraca jako polski),
    - ma inny, ale bardzo podobny tekst (np. ta sama praca z CrossRef
      i z PBN, różniąca się drobiazgami) w języku streszczenia ze źródła
      (język wykrywany z treści) — wiersz „różne”, a przeniesienie
      **zastępuje** to streszczenie wersją ze źródła i ustawia mu język,
      zamiast dokładać drugie.

    Streszczenie bez języka w innym języku (np. polskie, gdy źródło ma
    angielskie) zostaje bez zmian, podobnie jak bardzo krótkie (poniżej
    ok. 100 znaków), którego języka nie da się wiarygodnie rozpoznać —
    przeniesienie dodaje wtedy streszczenie ze źródła obok. Tak samo,
    gdy teksty nie są do siebie podobne (np. krótki opis zamiast
    streszczenia, streszczenie dwujęzyczne) — nic nie jest zastępowane.

    Zastąpienie streszczenia robi się tylko na tym ekranie — strzałka
    „← ustaw” w komparatorze publikacji PBN streszczenia bez języka nie
    zastępuje, tylko odsyła tutaj.
- **OpenAccess: data udostępnienia** to jeden wiersz dla pełnej daty
  albo samego miesiąca i roku (np. „11.2026”), zależnie od tego, co podaje
  PBN. Przeniesienie ustawia tę postać, którą ma PBN, a drugą czyści —
  rekord nie może mieć naraz pełnej daty oraz miesiąca i roku.
- **Adres WWW** trafia do pola „Adres WWW (płatny dostęp)”. Adresu
  w serwisie doi.org nie da się przenieść — numer DOI ma swoje pole.
- Wartości, której BPP nie przyjmie (np. za długiej), nie da się zaznaczyć;
  przy polu jest wyjaśnienie.
- Jeżeli między otwarciem porównania a zatwierdzeniem zmieniły się dane
  w źródle **albo sam rekord** (np. pole poprawił w tym czasie inny
  redaktor), takie pole nie jest przenoszone — pojawia się komunikat
  i trzeba sprawdzić porównanie jeszcze raz. Cudza poprawka nie zostanie
  po cichu nadpisana.

## Z kiedy są dane i jak je odświeżyć {#odswiezanie}

Otwarcie porównania **nie łączy się** za każdym razem ze źródłem — nad
tabelą widać, z kiedy są pokazywane dane, i przycisk odświeżenia:

- **CrossRef**: „Dane pobrane z CrossRef (data)”. BPP pamięta odpowiedź
  CrossRef do 14 dni; pierwsze otwarcie dla danego DOI pobiera dane od
  razu. **„🔄 Odśwież z CrossRef”** pobiera je ponownie.
- **PBN**: „Dane z lokalnej kopii PBN z (data)” — kopii pobieranej przy
  synchronizacji z PBN. **„🔄 Odśwież z PBN”** pobiera aktualny stan tej
  jednej publikacji (wszystkie wersje) i zapisuje go w lokalnej kopii.
  Jeśli jesteś zalogowany do PBN, przy okazji sprawdza też, która wersja
  jest przypięta na profilu instytucji; bez logowania pokazuje o tym
  komunikat, a oznaczenie zostaje takie, jak przy ostatniej wysyłce do PBN.

Odświeżenie to jedno krótkie zapytanie. Gdy źródło nie odpowiada, zostają
dane pobrane wcześniej, a na górze strony jest o tym komunikat.

Każde przeniesienie zostawia wpis w [historii rekordu](wydawnictwa.md#historia-zmian)
(przycisk „Historia”): kto, kiedy i które pola, np. „Wzbogacono z CrossRef:
pola Strony, Nr zeszytu”. Zmianę można tam porównać z poprzednią wersją
i cofnąć.

## Autorzy {#autorzy}

Pod tabelą pól jest porównanie list autorów: kogo **brakuje w BPP**, kto
jest **tylko w BPP** i kto jest **w innej kolejności**. Osoby są
dopasowywane kolejno po identyfikatorze w PBN, po ORCID, a na końcu po
nazwisku i imieniu; przy każdej osobie widać, jak ją dopasowano. Osoby
z **różnymi** numerami ORCID (albo identyfikatorami PBN) i osoby o różnych
pełnych imionach (Jan i Jerzy) nigdy nie są uznawane za tę samą — nawet
przy tym samym nazwisku i inicjale. Gdy źródło podaje sam inicjał, a w
rekordzie jest kilku autorów o tym nazwisku i inicjale, osoba dostaje
wynik **„do sprawdzenia”** — rozstrzygnij to w formularzu rekordu.
„Do sprawdzenia” dostaje też osoba, której nazwisko i pełne imię się
zgadzają, ale PBN podaje inny identyfikator osoby niż zapisany u autora
w BPP. Jeśli w BPP jest osobny rekord autora z identyfikatorem podanym
przez PBN, wiersz pokazuje go z linkiem do **deduplikatora autorów** —
zwykle to ten sam człowiek zapisany w BPP dwa razy; po scaleniu
(zob. [Duplikaty autorów](duplikaty.md)) osoba będzie zgodna. Przy pracach
z bardzo długą listą autorów pokazywane są same różnice.

### Dodawanie brakujących autorów {#brakujacy-autorzy}

Dodanie autora wymaga wskazania jednostki i dyscypliny, dlatego brakujące
osoby dodaje się w kroku „Autorzy” [importera publikacji](importer-publikacji.md)
— tym samym, co przy imporcie nowej pracy:

1. W tabeli autorów, w kolumnie **„Akcja”**, kliknij **„➕ Dodaj”** przy
   brakującej osobie. Gdy brakuje kilku osób, nad tabelą i pod nią jest też
   **„➕ Dodaj wszystkich brakujących (N)”** (do 100 osób naraz; przy
   większej liczbie dodawaj po jednej albo zaimportuj pracę importerem).
2. Otwiera się krok „Autorzy” z wybraną osobą (albo wszystkimi brakującymi) i informacją,
   że trafią do **istniejącego rekordu** — nowy rekord nie powstanie. Dla
   każdej osoby dopasuj autora, jednostkę i dyscyplinę (albo utwórz nowego
   autora), tak jak przy imporcie. Osobę, której nie chcesz dodawać, usuń
   z listy przyciskiem „Usuń”.
3. Kliknij **„Dodaj autorów do rekordu”**. Wracasz do porównania.

„Wróć do porównania bez dodawania” na górze kroku „Autorzy” porzuca
dodawanie (niczego nie zapisuje). Dodani autorzy trafiają **na koniec listy autorów** rekordu — kolejność
popraw w formularzu rekordu. W historii rekordu zostaje wpis „Dodano
autorów z CrossRef (kreator importera publikacji): …”. Osoby, która już
jest na liście autorów rekordu, nie da się dodać drugi raz.

Przycisk widzą osoby z dostępem do importera publikacji (grupa
„wprowadzanie danych”). Gdy brakuje więcej niż 100 osób, dodaj autorów
w formularzu rekordu albo zaimportuj pracę importerem. Kolejność autorów
poprawia się w formularzu rekordu (przycisk „✏️ Wróć do rekordu”).

### Usuwanie autorów, których nie ma w źródle {#nadmiarowi-autorzy}

Autor z wynikiem **„tylko w BPP”** jest w rekordzie, a w źródle go nie ma —
np. dopisany przez pomyłkę albo zdublowany. Takiego autora można usunąć
z rekordu wprost z porównania:

1. W tabeli autorów, w kolumnie **„Akcja”**, zaznacz **„usuń z rekordu”**
   przy autorach do usunięcia. Pole wyboru mają tylko autorzy „tylko
   w BPP” — nie mają go autorzy zgodni ani „do sprawdzenia” (przy
   niepewnym dopasowaniu łatwo usunąć kogoś, kto w źródle jest zapisany
   inaczej; to rozstrzygnij w formularzu rekordu).
   Przy kilku takich autorach **„☑️ Zaznacz wszystkich nadmiarowych”**
   zaznacza ich naraz (drugie kliknięcie odznacza).
2. Kliknij **„🗑️ Usuń zaznaczonych autorów z rekordu”** — jest nad tabelą
   i pod nią, po prawej (nieaktywny, dopóki nikogo nie zaznaczysz) —
   i potwierdź.

Komunikat o wyniku dodawania i usuwania autorów pojawia się nad tabelą
autorów, a strona sama się do niej przewija.

Usunięcie razem z jego dyscypliną i afiliacją trafia do historii rekordu
(„Usunięto autorów nieobecnych w PBN: …”). Stamtąd można je cofnąć.
Jeśli od otwarcia porównania ktoś zmienił rekord i zaznaczony autor
przestał być nadmiarowy, nie zostanie usunięty, a strona o tym powie.

## PBN: wersje publikacji i odtwarzanie ze starszej wersji {#wersje-pbn}

PBN przechowuje historię wersji każdej publikacji. W porównaniu z PBN nad
tabelą jest lista **„Wersje tej publikacji w PBN”**: data każdej wersji
i oznaczenia **„najnowsza w PBN”** oraz **„przypięta na profilu
instytucji”**. Wersję przypiętą BPP zna z ostatniej wysyłki rekordu do PBN
(albo z „Odśwież z PBN” po zalogowaniu do PBN); jeśli rekordu jeszcze nie
wysyłano — z danych profilu instytucji pobranych przy synchronizacji z PBN.

- Domyślnie porównanie pokazuje wersję **przypiętą na profilu instytucji**,
  a gdy profil żadnej nie wskazuje — **najnowszą**.
- Gdy wersja przypięta i najnowsza to dwie różne wersje, na górze strony
  jest ostrzeżenie z datami obu.
- **„Porównaj z tą wersją”** przy dowolnej wcześniejszej wersji pokazuje
  różnice między nią a obecnym rekordem BPP.

Tak odtwarza się dane rekordu, który został zepsuty (nadpisany ręcznie,
złym importem albo scaleniem), a w PBN jest jego wcześniejsza, poprawna
wersja: wybierz tę wersję, zaznacz pola i zatwierdź. Wpis w historii
rekordu ma wtedy postać „Odtworzono z PBN, wersja z dnia 10.01.2023, 11:00:
pola Tytuł oryginalny”.

Porównanie korzysta z lokalnej kopii danych PBN; przycisk „🔄 Odśwież
z PBN” pobiera aktualne dane tej publikacji (sam odczyt — zob.
[wyżej](#odswiezanie)). Jeśli spodziewasz się nowej wersji w PBN, a nie ma
jej na liście — odśwież. **Do PBN nic nie jest wysyłane** — ani przy
porównaniu, ani przy odświeżaniu, ani przy przenoszeniu pól. Zmieniony
rekord wysyłasz do PBN tak jak zwykle (zob.
[PBN: wysyłanie prac](pbn-wysylka-i-synchronizacja.md)).

PBN nie podaje, kto utworzył daną wersję — na liście jest tylko data.

## Co może pójść nie tak {#co-moze-pojsc-nie-tak}

| Komunikat | Co zrobić |
|---|---|
| „Rekord nie ma numeru DOI…” | Uzupełnij pole „DOI” w rekordzie i zapisz go. |
| „CrossRef nie ma danych dla DOI …” | Sprawdź numer DOI; nie każdy DOI jest zarejestrowany w CrossRef (np. DataCite). |
| „Rekord nie ma odpowiednika w PBN…” | Wskaż „Odpowiednik w PBN” w rekordzie i zapisz go. |
| „Nie udało się pobrać aktualnych danych z PBN…” / „…z CrossRef…” | Porównanie pokazuje dane pobrane wcześniej; spróbuj odświeżyć później. |
| „Uczelnia nie ma skonfigurowanego dostępu do PBN.” | Odświeżanie z PBN wymaga danych dostępowych PBN w ustawieniach uczelni; porównanie z lokalną kopią działa bez nich. |
| „Nie przeniesiono, bo rekord albo dane w źródle zmieniły się od podglądu…” | Otwórz porównanie jeszcze raz i zaznacz pola ponownie. |
| „Nic nie zmieniono: od otwarcia porównania zmienił się numer DOI / odpowiednik w PBN…” | Ktoś w międzyczasie zmienił DOI albo odpowiednik w PBN rekordu — porównanie dotyczyło innej publikacji. Otwórz je jeszcze raz. |
| „Nie ma już takiej wersji tej publikacji w PBN…” | Wybierz inną wersję z listy. |
| „Tego języka / tej licencji / tej wartości nie ma w słowniku…” | Dopisz pozycję w słowniku BPP albo ustaw pole ręcznie w rekordzie. |
