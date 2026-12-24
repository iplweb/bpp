# Nowy rok w BPP — lista kontrolna (dyscypliny, punkty, sloty, oświadczenia)

Co roku w styczniu wraca to samo pytanie: „wpisuję pracę z nowego roku
i BPP nie liczy punktów ani slotów, nie da się wydrukować oświadczenia,
system pisze *rok poza zakresem*”. Zwykle nic się nie zepsuło — po prostu
**dla nowego roku brakuje danych**, które BPP przechowuje osobno na każdy
rok. Ta strona to lista kontrolna: co trzeba przygotować i gdzie to
zrobić.

Przykłady na zrzutach dotyczą roku **2027**: autorka ma dyscypliny
wpisane do 2026 r., czasopismo ma punktację do 2026 r., a w bazie jest już
artykuł z 2027 r.

## Kto może to zrobić

Wszystko poniżej robi redaktor z grupy **„wprowadzanie danych”**
(menu **redagowanie** i **integracje** na stronie BPP i moduł redagowania — menu
**Wprowadzanie danych**). Wyjątek to punkt 1 — górną
granicę lat ustawia program, więc zmienia ją aktualizacja BPP, którą
instaluje administrator systemu.

## Dwie różne przyczyny

BPP liczy punkty i sloty pracy tylko wtedy, gdy spełnione są **oba**
warunki:

1. **Program obsługuje dany rok.** Algorytmy punktów i slotów mają wpisany
   ostatni obsługiwany rok. Obecnie jest to **2026**. Dla pracy z późniejszego
   roku przy zapisie pojawia się komunikat:

    ![Komunikat „Punkty dla dyscyplin … nie będą liczone - rok poza zakresem (2027)” po zapisaniu rekordu](../images/redaktor/nowy-rok/01-rekord-rok-poza-zakresem.png)

    Tego **nie da się naprawić danymi** — granicę podnosi nowa wersja BPP.
    Jeśli widzisz ten komunikat w styczniu, poproś administratora
    o aktualizację BPP do wersji obsługującej nowy rok. Po aktualizacji
    wystarczy ponownie zapisać rekord.

2. **Dane na ten rok są w bazie** — dyscypliny autorów, punktacja
   i dyscypliny czasopism, poziomy wydawców. Te dane redakcja przygotowuje
   sama, opisuje je reszta strony.

## Lista kontrolna

- [ ] BPP zaktualizowane do wersji obsługującej nowy rok (punkt 1 wyżej).
- [ ] **Dyscypliny autorów** na nowy rok — z **rodzajem autora** (np.
  „N”) i wymiarem etatu.
- [ ] **Punktacja czasopism** na nowy rok.
- [ ] **Dyscypliny czasopism** na nowy rok.
- [ ] **Poziomy wydawców** na nowy rok (dla książek i rozdziałów) —
  przycisk „📋 Kopiuj na kolejny rok” na liście wydawców, potem
  sprawdzenie rozbieżności.
- [ ] Prace z nowego roku wpisane **przed** uzupełnieniem danych —
  dyscypliny przy autorach uzupełnione (patrz
  [niżej](#prace-wpisane-przed-uzupełnieniem-danych)), a prace, które już je
  miały, przeliczone w nocy albo zapisane ponownie.

!!! info "Przycisk „📋 Kopiuj na kolejny rok”"
    Dwie rzeczy można przepisać z poprzedniego roku jednym przyciskiem
    **„📋 Kopiuj na kolejny rok”** w module redagowania:

    - **dyscypliny autorów** — **Wprowadzanie danych → Powiązania autorów
      z dyscyplinami** (patrz [Sposób 4](#sposób-4-kopiowanie-z-poprzedniego-roku)
      niżej),
    - **poziomy wydawców** — **Wprowadzanie danych → Wydawcy** (patrz sekcja
      [„Poziomy wydawców”](#poziomy-wydawców) niżej).

    Obie funkcje działają tak samo: wybierasz rok źródłowy i docelowy,
    oglądasz **podgląd** (ile wpisów powstanie, ile zostanie pominiętych,
    gdzie są rozbieżności) i dopiero przycisk **„Zastosuj”** zapisuje
    zmiany. Wpisów, które już istnieją w roku docelowym, BPP **nigdy nie
    nadpisuje**. Przypisania zmieniają się co roku (oświadczenia
    pracowników, decyzje wydawnicze), więc kopia to punkt wyjścia — po niej
    sprawdź zmiany. Punktacji i dyscyplin czasopism nie kopiuje się w ten
    sposób — wczytuje się je z wykazu ministerialnego (patrz niżej).

## Dyscypliny autorów

Bez dyscypliny autora na dany rok nie da się przypisać dyscypliny
w rekordzie pracy. W formularzu pracy, w polu **Dyscyplina naukowa**
przy autorze, zamiast listy dyscyplin zobaczysz:

![Lista „Dyscyplina naukowa” przy autorze w rekordzie z 2027 r. pokazuje „Brak przypisania dla roku 2027”](../images/redaktor/nowy-rok/02-rekord-brak-przypisania.png)

### Sposób 1: import z POL-on (zalecany)

Dyscypliny, rodzaj autora i wymiar etatu najlepiej wczytać z eksportu
POL-on: menu **integracje → import dyscyplin z XLS** (albo bez pliku, z API POL-on:
**integracje → import dyscyplin z POL-on**), w formularzu podajesz **rok**,
którego dotyczy plik. Szczegóły:
[Import z POL-on i liczba N](import-polon-liczba-n.md).

Kiedy po imporcie przeliczają się prace autorów:

- **Nowy wpis na ten rok** (autor nie miał jeszcze dyscypliny w tym roku,
  tak jest zwykle na początku roku): prace autora od razu się nie
  przeliczają. Sloty i punkty przeliczą się przy nocnym przeliczaniu
  (codziennie wieczorem) albo po ponownym zapisie rekordu.
- **Zmiana rodzaju autora** albo **usunięcie wpisu**: wszystkie prace autora
  z tego roku przeliczają się same, w tle.
- **Zmiana dyscypliny lub subdyscypliny**: BPP zamienia ją w pracach z tego
  roku, w których autor miał dotychczasową dyscyplinę, i te prace przeliczają
  się same, w tle. Prace, w których autor nie miał dyscypliny, zostają bez
  zmian.
- **Zmiana samego procentu albo wymiaru etatu**: prace przeliczą się przy
  nocnym przeliczaniu albo po ponownym zapisie rekordu.

Pozostałe importy i raporty z tej strony są w menu **redagowanie**:

![Menu „redagowanie”: import list ministerialnych, import dyscyplin, rozbieżności dyscyplin autorów](../images/redaktor/nowy-rok/05-menu-operacje.png)

### Sposób 2: ręcznie, przy autorze

1. W module redagowania (menu **redagowanie → redagowanie**) wybierz
   **Wprowadzanie danych → Autorzy** i otwórz autora.
2. Przewiń do sekcji **„Powiązania autor-dyscyplina”**. Jest tam po
   jednym wierszu na rok. W pustym wierszu na dole wpisz **Rok** (np. 2027),
   wybierz **Rodzaj autora**, wpisz **Wymiar etatu**, **Dyscyplinę
   naukową** i **Procent dyscypliny** (oraz ewentualnie subdyscyplinę
   z procentem). Kolejny pusty wiersz dodasz linkiem **„Dodaj
   kolejne(go)(-ną)(-ny) powiązanie autor-dyscyplina”**.
3. Kliknij **„Zapisz”**.

![Sekcja „Powiązania autor-dyscyplina” u autora: wiersze 2020–2026 i nowy wiersz na 2027](../images/redaktor/nowy-rok/03-autor-dyscypliny.png)

W wierszach już zapisanych pole **Rok** jest zablokowane — żeby
„przenieść” dyscyplinę na nowy rok, dodaj **nowy** wiersz, nie zmieniaj
starego.

!!! warning "Rodzaj autora jest obowiązkowy dla slotów"
    Sloty liczą się tylko dla autorów, którzy w danym roku mają rodzaj
    **N** (pracownik naukowy w liczbie N), **B** (pracownik badawczy spoza
    N) albo **D** (doktorant). Wiersz bez rodzaju autora (albo z rodzajem
    **Z**) pozwala przypisać dyscyplinę w pracy, ale **sloty dla tego
    autora nie powstaną**.

### Sposób 3: import dyscyplin z pliku

**redagowanie → import dyscyplin** → **„dodaj nowy plik”**. Wskazujesz plik
XLS (wzór pod przyciskiem **„pobierz plik wzorcowy”**) i **Rok** — domyślnie
podpowiada się bieżący rok, sprawdź go. Następnie przypisujesz kolumny pliku
(nazwisko, imię, ORCID, dyscyplina, procent…), oglądasz podgląd i dopiero
wtedy zatwierdzasz zmiany.

![Formularz importu dyscyplin: plik i rok](../images/redaktor/nowy-rok/06-import-dyscyplin.png)

!!! warning "Import dyscyplin nie ustawia rodzaju autora"
    Plik importu dyscyplin nie ma kolumn **rodzaj autora** ani **wymiar
    etatu**. Nowe wiersze utworzone tym importem mają te pola puste — po
    imporcie uzupełnij je (ręcznie albo importem z POL-on), inaczej
    sloty się nie policzą (patrz ramka wyżej).

### Sposób 4: kopiowanie z poprzedniego roku

Gdy dyscypliny pracowników na nowy rok są w większości takie same jak
w poprzednim (a eksportu z POL-on na nowy rok jeszcze nie ma), można je
przepisać jednym przyciskiem:

1. W module redagowania wybierz **Wprowadzanie danych → Powiązania
   autorów z dyscyplinami** i kliknij **„📋 Kopiuj na kolejny rok”**
   (w prawym górnym rogu listy).
2. Sprawdź **Rok źródłowy** (domyślnie bieżący) i **Rok docelowy**
   (domyślnie następny).
3. W polu **„Rodzaje autora do skopiowania”** zostaw zaznaczone tylko te
   rodzaje, które chcesz przepisać (na start zaznaczone są wszystkie):
   **N** — pracownik w liczbie N, **B** — pracownik badawczy spoza N,
   **D** — doktorant, **Z** — inny zatrudniony. Np. samo **N** kopiuje
   pracowników w liczbie N bez doktorantów. Gdy zaznaczone są wszystkie
   rodzaje, kopiowane są też wiersze bez rodzaju autora; przy zawężeniu
   — nie. Kliknij **„Pokaż podgląd”**.
4. Podgląd pokazuje, ile wpisów **zostanie utworzonych**, ile zostanie
   **pominiętych**, bo w roku docelowym jest już identyczny wpis, oraz
   listę **rozbieżności** — autorów, którzy mają już wpis w roku
   docelowym, ale inny. Rozbieżności nie są zmieniane; przy każdej jest
   link do autora i do wpisu w roku docelowym, żeby je poprawić ręcznie.
5. Lista **„Zostaną utworzone”** jest pełna: pierwsze 200 osób widać od
   razu, kolejne doczytują się same, gdy przewiniesz listę w dół. Przy każdej
   osobie jest pole wyboru — **odznacz** osoby, których nie chcesz
   kopiować. Liczba na przycisku „Zastosuj” zmienia się na bieżąco.
6. Kliknij **„Zastosuj”**. Zaznaczone wpisy są zapisywane naraz; po
   zapisie wracasz na listę przypisań nowego roku z podsumowaniem (także
   ile osób pominięto jako odznaczone).

Kopiowany jest cały wiersz, jak w sekcji „Powiązania autor-dyscyplina”
u autora: **rodzaj autora**, **wymiar etatu**, **dyscyplina** z procentem
i **subdyscyplina** z procentem. Daty zatrudnienia z POL-on nie są
przepisywane — dotyczą konkretnego roku. Autorzy w koszu są pomijani.
Prace z roku docelowego, w których skopiowany autor ma już wybraną
dyscyplinę, przeliczają się same, w tle (sloty mogą pojawić się
z kilkuminutowym opóźnieniem). Prace wpisane wcześniej **bez** dyscypliny
przy autorze trzeba nadal uzupełnić — patrz [Prace wpisane przed
uzupełnieniem danych](#prace-wpisane-przed-uzupełnieniem-danych).

Żeby skopiować tylko wybrane osoby, zaznacz ich wiersze na liście (np. po
filtrze roku i dyscypliny) i wybierz akcję **„📋 Kopiuj zaznaczone na
kolejny rok”** — dalej jest ten sam formularz i podgląd, ograniczony do
zaznaczonych autorów.

!!! warning "Po kopii sprawdź zmiany w oświadczeniach"
    Kopia przepisuje stan z poprzedniego roku „jak jest”. Pracownik, który
    złożył nowe oświadczenie (inna dyscyplina, inny procent, zmiana etatu,
    odejście z uczelni), będzie miał w nowym roku **stare** dane, dopóki
    ich nie poprawisz. Po kopii sprawdź zmiany w oświadczeniach albo —
    gdy POL-on ma już dane za nowy rok — wykonaj **import z POL-on** za ten
    rok: import porówna dane i poprawi różnice.

### Sprawdzenie: lista wszystkich przypisań

W module redagowania **Wprowadzanie danych → Powiązania autorów
z dyscyplinami** pokazuje przypisania wszystkich autorów.
Kliknij **„Filtruj”** i wybierz rok — porównaj liczbę wyników dla
starego i nowego roku. Przycisk **„Eksport”** zapisze listę do Excela.
Kolumna **„Link do autora”** (👤 **przejdź do autora**) otwiera kartę
autora w module redagowania — ten sam link jest na formularzu edycji
pojedynczego przypisania, tuż pod polem **„Autor”**.

![Lista „Powiązania autor-dyscyplina” z kolumną „Rok” i przyciskiem „Eksport”](../images/redaktor/nowy-rok/04-lista-autor-dyscyplina.png)

Plik z eksportu za poprzedni rok to wygodny punkt wyjścia: po poprawkach
(zmiana roku, zmiany dyscyplin) można go wczytać przez **import
dyscyplin**. Pamiętaj wtedy o ostrzeżeniu o rodzaju autora.

## Punktacja i dyscypliny czasopism

Punkty pracy w czasopiśmie wpisuje się w rekordzie, ale BPP podpowiada je
z **punktacji źródła na rok rekordu**. Jeśli czasopismo nie ma punktacji
na nowy rok, przycisk **„Uzupełnij punktację”** w rekordzie pokaże
okienko **„Brak danych o punktacji tego źródła dla wpisanego roku.”**

### Sposób 1: import wykazu ministerialnego (zalecany)

**redagowanie → import list ministerialnych**. Podaj **Rok** wykazu
i plik XLSX z wykazem czasopism. Zaznaczone **Importuj dyscypliny**
i **Importuj punktacje** wpisują punkty i dyscypliny czasopism na ten
rok. Bez zaznaczenia **Zapisz zmiany do bazy** import jest tylko
podglądem — najpierw obejrzyj wynik, potem uruchom go ponownie z tym
polem zaznaczonym.

![Formularz importu list ministerialnych: rok, opcje importu, „Zapisz zmiany do bazy”](../images/redaktor/nowy-rok/09-import-list-ministerialnych.png)

!!! tip "Gdy wykaz na nowy rok jeszcze nie wyszedł"
    Ministerstwo często publikuje wykaz później niż w styczniu. Do tego
    czasu możesz zaimportować dotychczasowy wykaz jako **nowy rok**
    (w polu **Rok** wpisz nowy rok) — punktacja i dyscypliny czasopism
    zostaną wpisane na nowy rok w obecnym kształcie. Gdy wyjdzie nowy
    wykaz, zaimportuj go na ten sam rok: import porówna dane i poprawi
    różnice.

Gdy uczelnia korzysta z integracji z PBN, punkty i dyscypliny pojedynczych
czasopism można też uzgodnić z PBN w **PBN → komparator źródeł PBN**.

### Sposób 2: ręcznie, przy źródle

1. W module redagowania **Wprowadzanie danych → Źródła**, otwórz
   czasopismo.
2. Sekcja **„Punktacja źródła”**: w pustym wierszu wpisz **Rok** i **Punkty
   MNiSW** (oraz inne wskaźniki, jeśli je prowadzicie).

    ![Sekcja „Punktacja źródła”: wiersze 2024–2026 i nowy wiersz na 2027](../images/redaktor/nowy-rok/07-zrodlo-punktacja.png)

3. Sekcja **„Przypisanie dyscyplin do źródła”** jest domyślnie zwinięta —
   kliknij jej nagłówek. Każda dyscyplina czasopisma to osobny wiersz
   z rokiem.

    ![Sekcja „Przypisanie dyscyplin do źródła”: po jednym wierszu na rok i dyscyplinę](../images/redaktor/nowy-rok/08-zrodlo-dyscypliny.png)

4. Kliknij **„Zapisz”**.

### Z poziomu rekordu pracy

W formularzu wydawnictwa ciągłego, w zakładce **„Punktacja i ewaluacja”**,
w sekcji **„Punktacja”**:

- **„Uzupełnij punktację”** wpisuje do rekordu punktację źródła za rok
  rekordu (najpierw musi być wypełnione **Źródło** i **Rok**),
- **„Dodaj punktację do źródła”** działa odwrotnie — zapisuje punkty
  wpisane w rekordzie jako punktację źródła na rok rekordu. Gdy punktacja
  na ten rok już istnieje, BPP zapyta **„Punktacja dla tego roku już
  istnieje. Nadpisać?”**

![Przyciski „Uzupełnij punktację” i „Dodaj punktację do źródła” w rekordzie](../images/redaktor/nowy-rok/10-rekord-uzupelnij-punktacje.png)

Dyscypliny czasopism nie blokują liczenia slotów, ale z nich korzystają
raport **redagowanie → rozbieżności dyscyplin źródeł** i moduły optymalizacji
ewaluacji — brak dyscyplin na nowy rok to fałszywe „rozbieżności”.

## Poziomy wydawców

Punkty monografii i rozdziałów zależą od **poziomu wydawcy w danym roku**
(**Wprowadzanie danych → Wydawcy**, sekcja **„poziomy wydawcy”**:
rok + poziom I lub II). Bez
wpisu na nowy rok wydawca jest traktowany jak wydawca bez poziomu.
Najprościej skopiować poziomy z poprzedniego roku i poprawić tylko te, które
się zmieniły:

1. Otwórz **Wprowadzanie danych → Wydawcy** i kliknij w prawym górnym rogu
   **„📋 Kopiuj na kolejny rok”**.
2. Wybierz **rok źródłowy** (domyślnie bieżący) i **rok docelowy**
   (domyślnie następny), kliknij **„Pokaż podgląd”**.
3. Podgląd pokazuje, ile poziomów zostanie utworzonych, ile pominiętych,
   bo w roku docelowym jest już taki sam poziom, oraz listę
   **rozbieżności** — wydawców, którzy w roku docelowym mają już **inny**
   poziom (nazwa wydawcy prowadzi do jego formularza). Nic nie jest jeszcze
   zapisane.
4. Kliknij **„📋 Zastosuj”**. Poziomy zapisują się jednocześnie, a
   komunikat nad listą wydawców podsumowuje, ile utworzono i ile pominięto.

Kopiowanie **nigdy nie zmienia** poziomów już wpisanych na rok docelowy —
rozbieżności popraw ręcznie w formularzu wydawcy. Aliasy wydawców są
pomijane (poziom ma tylko wydawca docelowy), podobnie wydawcy z kosza. Rok docelowy musi być inny niż
źródłowy. Funkcja jest dostępna dla administratora (superużytkownika) i
członków grupy „wprowadzanie danych”. Skopiowane poziomy sprawdź z wykazem
wydawnictw na nowy rok — wykaz może się zmienić.

## Prace wpisane przed uzupełnieniem danych

Prace z nowego roku wpisane, zanim pojawiły się dyscypliny autorów, nie
mają dyscyplin przy autorach i nie mają slotów. Po uzupełnieniu danych:

- **redagowanie → rozbieżności dyscyplin autorów** pokazuje rekordy, w których
  dyscyplina przy autorze różni się od dyscypliny autora w danym roku (lub
  jej brak). Zaznacz rekordy i wybierz akcję **„Ustaw pierwszą dyscyplinę
  autora jako dyscyplinę rekordu”** (albo drugą — dla autorów z dwiema
  dyscyplinami).
- Po tej akcji sloty przeliczają się same, w tle — rekordów nie trzeba
  ponownie zapisywać.
- Prace, przy których autor ma już dyscyplinę, przeliczają się przy
  zapisie rekordu i przy nocnym przeliczaniu (codziennie wieczorem). Jeśli
  po imporcie z POL-on nowych wpisów wyniki są potrzebne wcześniej, otwórz
  i zapisz rekord.

## Oświadczenia

Ikona drukarki do wydruku oświadczenia jest w tabeli **„Punkty i sloty
autorów”** na stronie pracy. Ta tabela pojawia się **dopiero, gdy praca
ma policzone sloty** — dlatego dla pracy z nowego roku bez danych (albo
z roku poza zakresem programu) nie ma czego wydrukować. Po uzupełnieniu
danych i zapisaniu rekordu ikona się pojawi.

Masowy wydruk **ewaluacja → wydruk oświadczeń 2022-25** obejmuje tylko
okres ewaluacji 2022–2025 — prac z 2026 r. i późniejszych tam nie ma.

## Co może pójść nie tak

| Co widzisz | Dlaczego | Co zrobić |
|---|---|---|
| Po zapisie rekordu: *Punkty dla dyscyplin dla "…" nie będą liczone - rok poza zakresem (2027)* | Ta wersja BPP nie obsługuje jeszcze tego roku. | Aktualizacja BPP (administrator), potem ponowny zapis rekordu. |
| *Brak przypisania dla roku 2027* na liście dyscyplin przy autorze | Autor nie ma dyscypliny na ten rok. | Dodaj dyscyplinę autorowi (POL-on, ręcznie, import dyscyplin albo „📋 Kopiuj na kolejny rok”). |
| Przy zapisie rekordu, przy dyscyplinie autora: *Autor nie ma przypisania na dany rok do takiej dyscypliny.* | Dyscyplina wybrana w pracy nie jest dyscypliną autora w roku pracy (np. zmieniono rok rekordu). | Popraw dyscyplinę w pracy albo dyscypliny autora na ten rok. |
| Okienko: *Brak danych o punktacji tego źródła dla wpisanego roku.* | Czasopismo nie ma punktacji na rok rekordu. | Import wykazu ministerialnego albo punktacja wpisana przy źródle. |
| Po zapisie rekordu: *Nie można obliczyć punktów dla dyscyplin dla "…": punkty MNiSW rekordu (…) i rok (…) nie pozwalają na dopasowanie tego rekordu do jakiejkolwiek grupy* | Punkty w rekordzie nie pasują do progów punktowych (np. zostały 0 lub puste). | Wpisz punkty (przycisk **„Uzupełnij punktację”**). |
| Dyscyplina przypisana, punkty są, ale slotów brak | Autor nie ma na ten rok **rodzaju autora** N/B/D (częste po imporcie dyscyplin z pliku), nie afiliuje albo dyscyplina jest odpięta. | Uzupełnij rodzaj autora w „Powiązania autor-dyscyplina”, zapisz rekord. |
| W raporcie slotów: *Upewnij się, że ta wartość jest mniejsza lub równa 2026.* | Raporty slotów nie przyjmują lat spoza obsługiwanego zakresu. | Jak w pierwszym wierszu — aktualizacja BPP. |
| Brak ikony drukarki (oświadczenia) na stronie pracy | Praca nie ma policzonych slotów. | Usuń przyczynę braku slotów (wiersze wyżej). |

## Zobacz też

- [Import z POL-on i liczba N](import-polon-liczba-n.md) — wczytywanie
  dyscyplin, rodzaju autora i wymiaru etatu z POL-on.
- [Sloty](sloty.md) — reguły liczenia slotów i rodzaje autorów.
- [Autorzy](autorzy.md) — redagowanie autorów.
- [Punkty i sloty](../uzytkownik/punkty-i-sloty.md) — gdzie użytkownik
  widzi punkty i sloty.
