# Pierwszy miesiąc z BPP — od czego zacząć

BPP jest zainstalowany i skonfigurowany (patrz
[Pierwsze uruchomienie](../administrator/pierwsze-uruchomienie.md)). Ta
strona to lista kolejnych kroków dla biblioteki — w kolejności, w jakiej
warto je wykonać. Przy każdym kroku jest miejsce w menu BPP i link do
szczegółowej instrukcji.

Nazwy menu z małej litery (**operacje**, **ewaluacja**, **raporty**,
**redagowanie**, **PBN**) to górne menu strony BPP po zalogowaniu. Menu
**PBN** widać tylko wtedy, gdy uczelnia ma włączoną integrację z PBN.

## 1. Konta dla zespołu {#konta}

Załóż konta osobom z biblioteki i dopisz je do grup:

- **„wprowadzanie danych”** — redagowanie prac, autorów, źródeł; menu
  **operacje** i **PBN**,
- **„generowanie raportów”** — raporty niedostępne dla wszystkich
  (np. raporty slotów),
- **„zgłoszenia publikacji”** — osoby, które dostają e-mailem
  powiadomienia o nowych zgłoszeniach prac od autorów.

Tabela „kto potrzebuje jakich grup” jest w instrukcji dodawania
użytkowników.

Konta zakłada superużytkownik albo osoba z grupy „administracja”.

**Gdzie:** moduł redagowania, menu **Administracja → Użytkownicy**
(albo na stronie BPP: **redagowanie → Użytkownicy**).

Szczegóły: [Dodawanie i blokowanie użytkowników](../administrator/dodawanie-uzytkownika.md),
[Grupy uprawnień](../administrator/grupy-uprawnien.md).

## 2. Pracownicy i jednostki z pliku {#import-pracownikow}

Wczytaj listę pracowników z arkusza XLSX, np. z eksportu z systemu
kadrowego. BPP dopasuje osoby do istniejących autorów, dopisze jednostki
i daty zatrudnienia. Na stronie importu jest plik wzorcowy do pobrania.

**Gdzie:** **operacje → import pracowników i jednostek**.

Szczegóły: [Import pracowników](../administrator/import-pracownikow.md).

## 3. Dyscypliny i liczba N z POL-on {#import-polon}

Wczytaj zestawienie z POL-on: dyscypliny, rodzaj autora i wymiar etatu na
dany rok. Za pierwszym razem uruchom import bez opcji **„Zapisz zmiany do
bazy”** — wtedy jest tylko podglądem i niczego nie zmienia.

**Gdzie:** **operacje → import z POLON**.

Szczegóły: [Import danych z POL-on i liczba N](import-polon-liczba-n.md#import-krok-po-kroku).

## 4. Dorobek z PBN {#import-z-pbn}

Zaloguj się do PBN z poziomu BPP (**PBN → autoryzuj PBN API**) i pobierz
dorobek uczelni: prace, autorów, źródła i oświadczenia. Import dodaje tylko
prace, których w BPP jeszcze nie ma — istniejących rekordów nie nadpisuje.
Praca wprowadzona wcześniej ręcznie, której BPP nie powiązał z PBN, może
jednak wrócić jako duplikat (patrz krok 5).

**Gdzie:** **PBN → Import z PBN**.

Szczegóły: [PBN: import, pobieranie danych i komparatory](pbn-wysylka-i-synchronizacja.md#import-pobieranie-komparatory).

## 5. Duplikaty {#duplikaty}

Po imporcie ta sama osoba albo to samo czasopismo bywa w bazie dwa razy.
Deduplikatory wyszukują podejrzane pary, a redaktor decyduje, co scalić.

**Gdzie:** **operacje → deduplikator autorów**, **deduplikator źródeł**,
**deduplikator publikacji**.

Szczegóły: [Duplikaty autorów i źródeł](duplikaty.md),
[Duplikaty publikacji](duplikaty-publikacji.md).

## 6. Rozbieżności dyscyplin {#rozbieznosci}

Sprawdź prace, w których dyscyplina przy autorze nie zgadza się
z dyscypliną przypisaną mu na rok pracy. Takie prace nie są liczone
w ewaluacji tak, jak powinny.

**Gdzie:** **operacje → rozbieżności dyscyplin autorów**.

Szczegóły: [Rozbieżności dyscyplin](rozbieznosci-dyscyplin.md#rozbieznosci-autorow).

## 7. Zgłoszenia prac przez autorów {#zgloszenia}

Poinformuj pracowników o formularzu **„Zgłoś publikację”** (przycisk na
stronie głównej BPP). Każde zgłoszenie przychodzi e-mailem do osób z grupy
„zgłoszenia publikacji” (a gdy jest pusta — do redaktorów), które je
sprawdzają i dopisują pracę albo zwracają zgłoszenie do
poprawki.

**Gdzie:** **redagowanie → Zgłoszenia publikacji**.

Szczegóły: [Jak zgłosić nową publikację](../uzytkownik/zgloszenie-publikacji.md)
(instrukcja dla autorów), [Obsługa zgłoszeń publikacji](obsluga-zgloszen.md).

## 8. Oświadczenia {#oswiadczenia}

Wydrukuj oświadczenia autorów: dla jednej pracy — ze strony tej pracy,
dla wielu prac naraz — z osobnej strony wydruku. Do PBN oświadczenia
trafiają razem z pracą.

**Gdzie:** **ewaluacja → wydruk oświadczeń**.

Szczegóły: [Oświadczenia autorów i ich wysyłka do PBN](oswiadczenia.md).

## 9. Wysyłka do PBN {#wysylka-do-pbn}

Wyślij do PBN jedną pracę albo wiele prac naraz i sprawdź wynik
w kolejce eksportu. Przy komunikacie o błędzie instrukcja podpowiada, co
poprawić w rekordzie.

**Gdzie:** w formularzu pracy przyciski **„Zapisz i wyślij do PBN”**
i **„Zapisz i wyślij do PBN w tle”**; na liście wydawnictw akcja
**„Wyślij do PBN w tle”**; wynik w **PBN → kolejka eksportu do PBN**.

Szczegóły: [PBN: wysyłanie prac, kolejka i porównanie](pbn-wysylka-i-synchronizacja.md#jedna-praca).

## 10. Raporty i ewaluacja {#raporty}

Listy prac do Worda i Excela, ranking autorów, punkty i sloty, metryki
ewaluacyjne autorów i jednostek.

**Gdzie:** menu **raporty** i **ewaluacja**.

Szczegóły: [Raporty krok po kroku](../uzytkownik/raporty-krok-po-kroku.md),
[Metryki ewaluacyjne autorów](metryki-ewaluacyjne.md).

## Co roku w styczniu

Na początku każdego roku trzeba przygotować dane na nowy rok: dyscypliny
autorów, punktację i dyscypliny czasopism. Lista kontrolna:
[Nowy rok w BPP](nowy-rok.md).
