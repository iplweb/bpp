# Integracja z API POL-on — dla administratora

BPP potrafi pobierać dane instytucji bezpośrednio z API systemu
[POL-on 2](https://polon2.opi.org.pl/) prowadzonego przez OPI:

- pracowników — razem ze szczegółami: dane osobowe (bez PESEL), ORCID,
  stopień/tytuł, zatrudnienia i warunki zatrudnienia (stanowisko, grupa
  stanowisk, wymiar etatu), oświadczenia o dyscyplinach (z udziałami
  procentowymi) i o zaliczeniu do liczby N, stopnie i tytuły, funkcje
  kierownicze, nieobecności (dni w kolejnych latach),
- projekty naukowe,
- patenty i inne formy ochrony własności,
- osiągnięcia artystyczne,
- strukturę uczelni — jednostki organizacyjne z jednostką nadrzędną.
  Wymaga w POL-on roli w module „Instytucje” (podgląd danych instytucji);
  bez niej pobieranie struktury kończy się komunikatem, a reszta danych
  pobiera się normalnie.

Pobrane dane ogląda się w panelu redagowania, w menu **POL-on API**:
osobne listy pracowników (z ORCID, zatrudnieniem i nieobecnościami),
projektów, patentów, osiągnięć artystycznych i jednostek — podobnie jak
dane z PBN.

Pobrane dane BPP wykorzystuje w trzech importach i w porównaniu struktury,
wszystkie **z podglądem zmian przed zapisem**; zapisany import można
[cofnąć](#cofnięcie-importu):

- [**import dyscyplin**](#import-dyscyplin-autorów) — to samo, co import
  z pliku XLSX z POL-on (menu **integracje → import dyscyplin z XLS**), tylko bez pliku,
- [**import autorów**](#import-autorów) — identyfikator POL-on, ORCID,
  tytuł i dane bieżącego zatrudnienia autorów,
- [**import nieobecności**](#import-nieobecności) — to samo, co import
  nieobecności z pliku XLSX z POL-on, tylko bez pliku,
- [**struktura uczelni**](#struktura-uczelni-pol-on-i-bpp) — jednostki
  z POL-on zestawione z jednostkami BPP; powiązanie jednostek
  i dopisanie brakujących.

Projekty, patenty i osiągnięcia artystyczne na razie są
tylko pobierane (podgląd w panelu) — nie zmieniają danych BPP.

Import z pliku XLSX i raport kompletności POL-on działają jak dotąd.

## Wymagania

1. **Konto w MCL OPI** (to samo, którym loguje się do POL-on), z nadanymi
   w instytucji rolami podglądu dla modułów, z których BPP ma pobierać
   dane, np. `*_PODGLAD` dla pracowników, projektów, patentów
   i osiągnięć artystycznych. Role nadaje administrator instytucji
   w POL-on. Brak roli w danym module nie blokuje pozostałych — tylko
   to jedno pobranie kończy się błędem „brak uprawnień”.
2. **Uwierzytelnianie dwuskładnikowe (OTP)** włączone na koncie —
   przy logowaniu potrzebny jest aktualny 6-cyfrowy kod z aplikacji
   uwierzytelniającej.
3. Serwer BPP musi mieć dostęp do `https://mcl.opi.org.pl`
   i `https://polon2.opi.org.pl` (port 443).
4. Klucz szyfrowania sekretów `DJANGO_BPP_FIELD_ENCRYPTION_KEY`
   (ten sam, którym szyfrowane są tokeny PBN) — bez niego token zostanie
   zapisany w bazie jawnie, a `manage.py check` to zgłosi.

## Uprawnienia

Logowanie do POL-on, pobieranie danych i importy są na stronie, w zakładce
**POL-on** w górnym menu (obok **PBN**) — nie trzeba wchodzić do panelu
redagowania. Zakładkę widzi **superużytkownik**; w panelu redagowania
zostaje menu **POL-on API** z podglądem pobranych rekordów, pobrań,
połączeń użytkowników i powiązań uczelni (tylko do odczytu).
Kolumna **POL-on** w menu **integracje** ma trzy części: operacje
pobierające dane z API (połączenie i pobieranie danych, import dyscyplin,
autorów i nieobecności), po kresce **pobrane rekordy**, a pod nagłówkiem
**Import POL-on XLSX (przestarzałe)** — import dyscyplin i nieobecności
z pliku XLSX wyeksportowanego z POL-on.
Pobrane rekordy zawierają dane osobowe pracowników, dlatego modułu nie
ma w żadnej grupie uprawnień; innej osobie można nadać dostęp tylko
ręcznie — przez uprawnienia do modeli `polon_api` na jej koncie
(do logowania, pobierania i importów: „Can add połączenie użytkownika
z POL-on”; do przeglądania rekordów: „Can view rekord z POL-on”).

## Połączenie z POL-on — każdy użytkownik osobno

Do POL-on loguje się **każdy użytkownik BPP osobno, własnym kontem MCL**
— podobnie jak do PBN. Token jest przypisany do konta w BPP; pobieranie,
które zleca użytkownik, idzie jego tokenem, a w historii widać, czyim.

1. W górnym menu wybierz **integracje → połączenie i pobieranie danych**
   (kolumna POL-on).
   Dopóki nie ma połączenia, strona zaczyna się od kroku **Połącz się
   z POL-on** ze stanem („Niepołączone”, „Token wygasł albo został
   unieważniony — zaloguj się ponownie” itd.). Po połączeniu zostaje tylko
   jedna linijka „Połączono z POL-on (prod): *instytucja* → uczelnia *…*”
   z przyciskiem **Szczegóły połączenia** (login, ważność tokena, ponowne
   logowanie, wylogowanie), a niżej pobieranie danych i importy.
2. Kliknij **Zaloguj do POL-on** (albo **Zaloguj ponownie**). Wybierz
   środowisko — **prod** (dane rzeczywiste) albo **demo** (środowisko
   testowe OPI) — uczelnię (gdy w BPP jest ich kilka) i podaj login,
   hasło oraz bieżący kod OTP.
3. Po zalogowaniu BPP pobiera listę instytucji, w których konto ma
   aktywne role, i zostawia tylko te, które odpowiadają uczelni (niżej).
   Jeśli uczelnia jest już sparowana z instytucją albo pasuje tylko jedna,
   zostaje wybrana automatycznie — bez pytania. Wybór pojawia się tylko
   wtedy, gdy uczelnia nie ma jeszcze pary i pasuje kilka instytucji.
4. **Wyloguj z POL-on** usuwa Twój token z BPP (pobrane dane zostają).

BPP **nie zapisuje hasła ani kodu OTP** — służą tylko do jednorazowego
uzyskania tokena. W bazie zostaje wyłącznie zaszyfrowany *token
odświeżania* (offline) i data jego wygaśnięcia.

Superużytkownik widzi listę wszystkich połączeń w panelu redagowania:
**POL-on API → Połączenia użytkowników** (bez tokenów) i może je usuwać.

### Uczelnia a instytucja POL-on

Pobrane rekordy należą do **uczelni**, nie do użytkownika — widzą je
wszyscy uprawnieni. Dlatego uczelnię wiąże się z jedną instytucją POL-on:
robi to **pierwszy użytkownik**, który wybierze instytucję (komunikat
„Uczelnię … powiązano z instytucją POL-on …”). Kolejni użytkownicy muszą
wybrać tę samą instytucję w tym samym środowisku. Jeśli wybiorą inną,
BPP zapisze ich token, ale pokaże ostrzeżenie „… pobieranie zablokowane”
i nie pozwoli pobierać, dopóki nie wybiorą właściwej instytucji.

**Zabezpieczenie przed cudzą instytucją.** Konto MCL może mieć role
w kilku instytucjach (np. w kilku uczelniach). BPP pozwala wybrać dla
uczelni tylko instytucję, która jej odpowiada:

- jeśli PBN zna identyfikator uczelni w POL-on 2 (pole `polonUuid`
  w danych instytucji uczelni w PBN), identyfikator wybranej instytucji
  musi się z nim zgadzać;
- w przeciwnym razie nazwa instytucji w POL-on musi się zgadzać z nazwą
  uczelni w BPP albo z nazwą jej instytucji w PBN (bez znaczenia są
  wielkość liter, polskie znaki i odstępy).

Na liście do wyboru są tylko pasujące instytucje; gdy pasuje jedna,
zostaje wybrana automatycznie. Gdy nie pasuje żadna, BPP pokazuje
komunikat „… nie odpowiada uczelni …” i niczego nie zapisuje. Pobieranie
jest zablokowane także wtedy, gdy wcześniej zapisano niepasującą
instytucję. Jeśli to jednak ta sama uczelnia, popraw nazwę uczelni w BPP
albo powiąż uczelnię z jej instytucją w PBN.

Parę widać w panelu redagowania na stronie uczelni, w zakładce
**POL-on** (oraz w **POL-on API → Uczelnie w POL-on**).

Żeby ją zmienić (np. pierwsze połączenie poszło do środowiska demo, a teraz
ma być produkcja), wystarczy zalogować się do POL-on właściwym środowiskiem
i wybrać instytucję. Użytkownik, który może zmieniać „Uczelnie w POL-on”
(superużytkownik albo uprawnienie do zmiany tego modelu), zobaczy wtedy
ekran **Przepięcie uczelni na inną instytucję POL-on**: obecna i nowa
instytucja ze środowiskiem oraz liczba pobranych rekordów, które zostaną
usunięte (dane z dwóch instytucji albo z produkcji i demo nie mogą się
mieszać). Po **Przepnij i usuń pobrane dane** trzeba pobrać dane od nowa.
Importy dyscyplin i autorów zostają — zmiany zapisane nimi w BPP nie są
cofane. Pozostali użytkownicy widzą komunikat o zablokowanym pobieraniu.

## Odnowienie co 30 dni

Token odświeżania jest ważny **30 dni od ostatniego użycia** — każde
pobranie danych jego tokenem przedłuża jego ważność. Jeśli przez 30 dni
nic nie zostanie pobrane (albo konto zostanie zablokowane, zmieni się
hasło lub OPI unieważni sesję), na stronie **POL-on**
(i przy próbie pobrania) pojawi się komunikat „Token wygasł albo został
unieważniony — zaloguj się ponownie”. Wtedy kliknij **Zaloguj ponownie**
(login, hasło, OTP). Tokeny innych użytkowników działają dalej.

Pole **Token ważny do** pokazuje termin wygaśnięcia; na 5 dni przed nim
status zmienia się na ostrzeżenie.

## Pobieranie danych

- Na stronie: **integracje → połączenie i pobieranie danych → Pobierz dane
  z POL-on**. Pobieranie biegnie w tle Twoim tokenem; postęp widać na tej
  samej stronie — pasek ogólny i wiersz na każdy rodzaj danych (przy
  pracownikach „szczegóły pracowników: 38 z 220, koniec ok. 13:32”),
  odświeżane samo co kilka sekund. Stronę można zamknąć — pobieranie
  biegnie dalej. Po zakończeniu strona przeładuje się sama. Wszystkie
  przebiegi — z kolumną „Użytkownik (czyim tokenem)”
  i ewentualnymi błędami — w panelu redagowania: **POL-on API → Pobrania**.
- Z wiersza poleceń — tokenem wskazanego użytkownika (musi się wcześniej
  zalogować na stronie POL-on):

  ```bash
  python src/manage.py polon_pobierz --uzytkownik LOGIN
  python src/manage.py polon_pobierz --uzytkownik LOGIN --rodzaj pracownik
  ```

Dla pracowników BPP po pobraniu listy pyta jeszcze o szczegóły każdej
osoby (ok. 11 zapytań na pracownika, więc przy dużej uczelni pobieranie
trwa dłużej — nawet ponad godzinę). Bez szczegółów:
`polon_pobierz --rodzaj pracownik --bez-szczegolow`. Brak roli do części
szczegółów (np. warunków zatrudnienia) nie przerywa pobierania — ten
rodzaj jest pomijany, a ostrzeżenie widać przy pobraniu.

Dla jednej uczelni biegnie **tylko jedno pobieranie naraz** — także gdy
zlecają je dwie różne osoby. Drugie zlecenie w tym czasie jest pomijane
z komunikatem „pobieranie już trwa”.

Pobieranie jest powtarzalne: rekord rozpoznawany jest po identyfikatorze
z POL-on, więc ponowne pobranie aktualizuje istniejące rekordy zamiast
tworzyć duplikaty. Data pierwszego pobrania zostaje, data ostatniego się
zmienia.

Rekordy można przeglądać w **POL-on API → Pobrane rekordy** (filtr po
rodzaju, podgląd JSON tylko do odczytu).

### Historia zmian rekordów

Ponowne pobranie nadpisuje rekord, ale poprzednia treść nie ginie:
rekord ma **historię zmian** (przycisk **Historia** na stronie rekordu).
Nowa wersja powstaje **tylko wtedy, gdy dane rekordu albo jego szczegóły
faktycznie się zmieniły** — pobranie bez zmian jedynie przesuwa datę
ostatniego pobrania. Nowy rekord dostaje jedną wersję (razem ze
szczegółami). Opis wersji podaje pobranie i użytkownika, np. „Pobranie
z POL-on nr 12 (pracownicy, 2026-12-11 10:05) — tokenem użytkownika Jan
Kowalski (jkowalski)”.

Na stronie historii można zaznaczyć dwie wersje i **porównać** je (co się
zmieniło w JSON-ie) albo obejrzeć dowolną wcześniejszą wersję. Rekordów
POL-on nie da się edytować ani przywracać ręcznie — źródłem prawdy jest
POL-on, a następne pobranie i tak nadpisze rekord.

Liczbę zmienionych rekordów w danym pobraniu pokazuje kolumna
**Zmienione rekordy** w **POL-on API → Pobrania**.

Gdy serwer POL-on chwilowo nie odpowiada (np. „Read timed out”), BPP
ponawia zapytanie jeszcze dwa razy. Dopiero potem pobieranie danego
rodzaju kończy się błędem, który widać w tabeli pobrań na stronie POL-on;
wtedy kliknij **Pobierz dane z POL-on** jeszcze raz.

## Token odświeżania a kilka procesów

MCL OPI przy każdym odświeżeniu sesji wydaje **nowy** token odświeżania
i unieważnia stary, a użycie starego tokena **odwołuje całą sesję** —
trzeba się wtedy zalogować ponownie z kodem OTP. Dlatego BPP:

- odświeża token pod blokadą wiersza tokena użytkownika w bazie — dwa
  procesy (zadanie w tle, panel, polecenie) nigdy nie odświeżają
  jednocześnie tego samego tokena (tokeny różnych użytkowników są
  niezależne),
- przed odświeżeniem czyta token z bazy ponownie (mógł go właśnie wymienić
  inny proces),
- nowy token zapisuje od razu, zanim wyśle kolejne zapytanie.

Nie kopiuj tokena z BPP do innych narzędzi. Polecenie `polon2` (niżej)
loguje się osobno i ma własną sesję — nie przeszkadza BPP.

## Import dyscyplin autorów

**integracje → import dyscyplin z POL-on** (albo przycisk w kroku 3 strony
POL-on): podaj
rok i kliknij **Przygotuj podgląd zmian**. Import dotyczy uczelni
z Twojego połączenia z POL-on i korzysta z danych już pobranych (najpierw
**Pobierz dane z POL-on**) — sam nie łączy się z API — i otwiera
się na tych samych ekranach, co import z pliku XLSX (integracje →
import dyscyplin z XLS, nazwa pliku „API POL-on”): zakładki „Zmiany”,
„Do sprawdzenia”, „Pominięci”, „Bez zmian” i lista osób z dyscypliną w tym
roku, których nie ma w POL-on, oraz filtr rodzaju zmiany. Nad zakładkami jest
dzień stanu i data pobrania danych. Sam podgląd niczego w BPP nie zmienia.

**Zapis wybranych osób.** Inaczej niż przy pliku XLSX, z podglądu zapisujesz
tylko te osoby, które zaznaczysz:

1. W zakładce „Zmiany” zaznacz osoby w kolumnie **Zapisz**. Na stronie mieści
   się 250 osób. Zapis obejmuje wszystkie zmiany zaznaczonej osoby.
   **Zaznacz wszystkie widoczne** (pod tabelą) pomija osoby, którym import
   usunąłby wpis dyscypliny albo zmienił rodzaj autora z N na inny — te trzeba
   zaznaczyć samodzielnie. Zmiana filtra albo strony czyści zaznaczenie.
2. Kliknij **Zapisz zaznaczone**. BPP pokaże listę osób i zmian; dopiero
   **Tak, zapisz do bazy danych** zmienia dane.
3. Zapisane osoby są na liście oznaczone datą zapisu. Pozostałe możesz zapisać
   później z tego samego podglądu.

BPP zapisuje zmiany pokazane w podglądzie, także gdy w międzyczasie pobrano
nowsze dane z POL-on. W zmienianych wpisach dyscyplin uaktualnia też daty
zatrudnienia, których podgląd nie pokazuje. Jeżeli dane osoby w BPP zmieniły się od
przygotowania podglądu, BPP ją pomija i podaje powód na liście; przygotuj
wtedy nowy podgląd. Każdy zapis można cofnąć osobno przyciskiem
**Cofnij ten zapis** nad zakładkami; osoby przywrócone w całości można potem
zapisać ponownie.

Podglądu przygotowanego w wersji BPP bez zaznaczania osób może nie dać się
zapisać — przygotuj go od nowa.

Dane bierzemy według stanu **na 31 grudnia** wybranego roku, a dla roku
bieżącego — na dziś (raport XLSX jest migawką na dzień wygenerowania).
Uwzględniani są pracownicy zatrudnieni w tym dniu. Pola POL-on → BPP:

| POL-on | BPP (dyscypliny autora w roku) |
|---|---|
| oświadczenie o zaliczeniu do liczby N (dyscypliny) | dyscyplina i subdyscyplina, rodzaj autora **N** |
| oświadczenie o dyscyplinach (pierwsza, druga) | dyscyplina i subdyscyplina (gdy brak oświadczenia N) |
| udział procentowy pierwszej dyscypliny obowiązujący w tym dniu | procent dyscypliny (reszta do 100 — subdyscypliny) |
| warunki zatrudnienia: licznik/mianownik wymiaru (suma umów) | wymiar etatu |
| grupa stanowisk (badawczo-dydaktyczna, badawcza…) | rodzaj autora **B** albo **Z** (wymuszenia grup stanowisk działają jak przy XLSX) |
| okres zatrudnienia | zatrudnienie od/do |
| ORCID | ORCID autora, gdy w BPP pusty |

Autora szukamy najpierw po **identyfikatorze POL-on** (ustawia go import
autorów), potem tak jak przy pliku XLSX (ORCID, imię i nazwisko, tytuł).

**Brak bieżących warunków zatrudnienia.** Gdy zatrudnienie trwa i osoba ma
oświadczenie o dyscyplinach, ale POL-on nie ma na ten dzień żadnych warunków
zatrudnienia (np. delegowanie albo urlop), osoba trafia do zakładki „Pominięci” i import nic u niej nie zmienia: bez
warunków nie wiadomo, jaki ma etat i grupę stanowisk. Osobie bez żadnego
oświadczenia import, jak zawsze, usuwa wpis dyscypliny za ten rok.

**Uproszczone warunki zatrudnienia.** Tak POL-on zapisuje m.in. inne osoby
prowadzące zajęcia. Domyślnie import je pomija (opcja **Pomiń osoby
z uproszczonymi warunkami zatrudnienia** w formularzu) i pokazuje w zakładce
„Pominięci”. Osoba, która ma też zwykłe warunki, nie jest pomijana. Pomijana
osoba, która ma oświadczenie o dyscyplinach w POL-on albo dyscyplinę w BPP za
ten rok, trafia do „Do sprawdzenia” — import nic u niej nie zmienia. Import
autorów ma tę samą opcję; pomija osoby bez oświadczenia o dyscyplinach.

**Niepełne dane.** Jeżeli przy pobieraniu nie udało się odczytać oświadczeń,
zatrudnienia albo warunków zatrudnienia pracownika (np. Twoje konto w POL-on
nie ma do nich uprawnień), a bez nich nie da się ustalić stanu na ten dzień,
wiersz ma komunikat „Niepełne dane z POL-on (nie pobrano: …)”. Import nie
zmienia wtedy niczego u tej osoby — nie usuwa dyscypliny i nie zmienia rodzaju
autora. Uzupełnij uprawnienia w POL-on, pobierz dane jeszcze raz i przygotuj
nowy podgląd.

### Osoby spoza POL-on {#osoby-spoza-polon}

Zakładka **Osoby z dyscypliną w BPP spoza POL-on** pokazuje osoby, które mają
w BPP dyscyplinę za rok importu, a których nie ma wśród zatrudnionych
w POL-on. Zaznacz je, wybierz **Powód** i kliknij pod tabelą:

- **Sprawdzone, zostaw bez zmian** — dane osoby się nie zmieniają. Znika ona
  z listy, także w następnych importach za ten rok. Na listę wraca przyciskiem
  **Przywróć na listę do załatwienia**.
- **Zakończ zatrudnienie…** — BPP poprosi o ostatni dzień pracy każdej osoby
  i wpisze go do wszystkich jej trwających zatrudnień w uczelni. Dyscypliny
  i sloty zostają. Do liczby N osoba liczy się dalej za lata, w których
  pracowała. Zmianę cofa **Cofnij ten zapis** nad zakładkami.

Załatwione osoby są w tabeli **Załatwione** pod listą, z powodem, datą
i nazwą użytkownika.

## Import autorów

**integracje → import autorów** (albo przycisk w kroku 3 strony POL-on) →
**Przygotuj podgląd zmian**. Po przebiegu **Zobacz zmiany**
pokazuje dla każdego pracownika, którego autora w BPP dopasowano, co się
zmieni i uwagi (różnice, których BPP sam nie zmienia). **Zapisz zmiany
do bazy danych** uruchamia import ponownie, tym razem z zapisem; każda
zmiana trafia do historii autora. Ostatnie przebiegi widać w kroku 3 strony POL-on,
a wszystkie — w panelu redagowania: **POL-on API → Importy autorów**.

Dopasowanie: identyfikator POL-on → ORCID → imię, nazwisko i tytuł.
Autora zatrudnionego w innej uczelni (instalacje z kilkoma uczelniami)
oraz autora z innym identyfikatorem POL-on pomijamy. **Nowych autorów
nie tworzymy** — niedopasowani pracownicy są tylko na liście.

Import **uzupełnia wyłącznie puste pola**:

| POL-on | BPP |
|---|---|
| `employeeId` | autor: *Identyfikator pracownika w POL-on* |
| ORCID | autor: ORCID (gdy żaden inny autor go nie ma) |
| aktualny stopień/tytuł | autor: tytuł (ze słownika tytułów) |
| grupa stanowisk | bieżące zatrudnienie autora: grupa pracownicza (ze słownika) |
| wymiar etatu | bieżące zatrudnienie: wymiar etatu (ze słownika) |
| stanowisko | bieżące zatrudnienie: stanowisko (ze słownika) |
| funkcja kierownicza | bieżące zatrudnienie: funkcja (ze słownika) |

„Bieżące zatrudnienie” to powiązanie autora z jednostką uczelni trwające
dziś (jedno, albo jedno oznaczone jako podstawowe miejsce pracy).
POL-on **nie podaje jednostek organizacyjnych**, więc nowych powiązań
autor–jednostka import nie tworzy — brak zatrudnienia w BPP jest tylko
zgłaszany w uwagach. Inne wartości niż w BPP też są tylko zgłaszane;
wyjątek: tytuł zmienia się po zaznaczeniu **Aktualizuj tytuły**.
Wartości spoza słowników BPP są zgłaszane w uwagach (słowników import nie
rozszerza).

## Import nieobecności

**integracje → import nieobecności** w górnym menu (albo przycisk
**Import nieobecności** w kroku „Import do BPP” strony POL-on) →
**Przygotuj podgląd zmian**. Import korzysta z pobranych
szczegółów pracowników (najpierw **Pobierz dane z POL-on**) i otwiera się
na tych samych ekranach, co import nieobecności z pliku XLSX (nazwa pliku
„API POL-on”). Lista wyników ma kolumny **POL-on** (pracownik, rok, dni,
nieobecności w innych instytucjach) i **BPP** (autor, liczba dni w BPP
przed importem) oraz rezultat; **Pokaż tylko zmiany** zostawia wiersze, które
import zmieni. **Zapisz ten import do bazy danych** zapisuje.

| POL-on | BPP |
|---|---|
| nieobecności w instytucji uczelni: rok i liczba dni (`myInstAbsence`) | absencja autora za ten rok (liczba dni) |

- Każdy rok z POL-on to osobny wiersz: brak wpisu w BPP — import go
  tworzy, inna liczba dni — zmienia, ta sama — „W BPP jest identycznie jak
  w POL-on”. Wpisów absencji, których nie ma w POL-on, import **nie usuwa**
  (tak jak import z pliku).
- **Nieobecności w innych instytucjach** (`otherInstAbsences`) są tylko
  pokazywane w kolumnie POL-on, **nie są importowane**. BPP trzyma jedną
  liczbę dni na autora i rok, dotyczącą zatrudnienia w uczelni (tak jak plik
  XLSX z POL-on dla instytucji); nieobecności w innej instytucji dotyczą
  tamtego zatrudnienia.
- Autora szukamy jak w imporcie dyscyplin: identyfikator POL-on, potem
  ORCID, imię i nazwisko, tytuł. Autora zatrudnionego w innej uczelni
  pomijamy; niedopasowani pracownicy są na liście z komunikatem „Nie udało
  się dopasować autora”.

Import nieobecności z pliku XLSX dopasowuje autorów tak samo (także po
drugim imieniu, identyfikatorze PBN i tytule, jeśli plik je ma).

## Struktura uczelni: POL-on i BPP

**POL-on → Struktura uczelni** (przycisk w części „Import do BPP”)
zestawia jednostki organizacyjne pobrane z POL-on z jednostkami uczelni
w BPP — obie strony w kolejności drzewa, w tabeli „POL-on | BPP”. Każdy
wiersz ma jeden ze stanów (filtr **Pokaż**):

| Stan | Znaczenie |
|---|---|
| powiązana (UUID) | jednostka BPP ma zapisany identyfikator tej jednostki POL-on (pole *UUID jednostki w POL-on* na stronie jednostki w redagowaniu) |
| ta sama nazwa — do powiązania | jednostka BPP bez identyfikatora, o tej samej nazwie (bez różnic w wielkości liter, odstępach i polskich znakach); propozycja, nic jeszcze nie zapisano |
| tylko w POL-on | w BPP nie ma odpowiednika |
| tylko w BPP | jednostka BPP bez pary w POL-on (np. jednostki domyślne, „Obca jednostka”, jednostka powiązana z identyfikatorem, którego w POL-on już nie ma) |

Przy jednostkach powiązanych i proponowanych kolumna **Różnice i uwagi**
pokazuje różnice: nazwy, jednostki nadrzędnej (w POL-on i w BPP) oraz
aktywności (jednostka zlikwidowana w POL-on — data likwidacji — a w BPP
aktualna, i odwrotnie). **Różnic BPP sam nie poprawia** — to lista do
przejrzenia; nazwę czy jednostkę nadrzędną zmienia się w redagowaniu
jednostki.

Kolumna **Zmiana w BPP** pozwala wybrać dla jednostki POL-on:

- **powiąż z jednostką BPP** — zapisuje przy wybranej jednostce BPP jej
  identyfikator z POL-on. Propozycje „ta sama nazwa” są wybrane od razu;
  każdą można zmienić na inną jednostkę albo na „bez zmian”,
- **dopisz do BPP jako nową jednostkę** — nowa jednostka uczelni z nazwą
  z POL-on, pod odpowiednikiem jednostki nadrzędnej z POL-on (albo na
  najwyższym poziomie), z identyfikatorem POL-on; jednostka zlikwidowana
  w POL-on powstaje jako nieaktualna. Skrót tworzy się z pierwszych liter
  nazwy — warto go potem poprawić w redagowaniu. Jednostki nadrzędnej
  bez odpowiednika w BPP trzeba najpierw dopisać (można w tym samym
  przebiegu) albo powiązać.

**Podgląd zmian** pokazuje listę wszystkich powiązań i dopisań (oraz
błędy, np. ta sama jednostka BPP wybrana dla dwóch jednostek POL-on,
nazwa zajęta w BPP); nic jeszcze nie zapisuje. **Tak, zapisz zmiany do
bazy danych** sprawdza wszystko ponownie i zapisuje całość albo nic —
jeśli w międzyczasie ktoś zmienił jednostki, zapis jest odrzucany
i trzeba wybrać ponownie. Każda zmiana trafia do historii jednostki.
Zapis wymaga uprawnień do zmiany jednostek (powiązanie) i do dodawania
jednostek (dopisanie).

Pola jednostki z POL-on (`UnitDetailsDto` w specyfikacji
`institutions-api`): `uuid`, `name`, `parentUuid` (jednostka nadrzędna;
jednostki najwyższego poziomu mogą wskazywać samą instytucję),
`status`, `creationDate`, `liquidationDate`. Specyfikacja nie podaje
możliwych wartości `status` — o aktywności rozstrzyga przede wszystkim
data likwidacji.

## Cofnięcie importu

Import dyscyplin z API cofa się zapisami: **Cofnij ten zapis** na liście
wyników przywraca tylko osoby zapisane razem. Reszta tej sekcji dotyczy go tak
samo.

Każdy z importów zapisanych do bazy — dyscyplin, autorów i nieobecności
(z API, a także dyscyplin i nieobecności z plików XLSX) — można cofnąć
przyciskiem **Cofnij ten import** na wyniku importu. Przy zapisie BPP
zapamiętuje dla każdej zmiany stan pól **przed** i **po** (tylko pól, które
zmienił import). Ekran potwierdzenia pokazuje, co jest w BPP teraz i co
będzie po cofnięciu; po **Tak, cofnij ten import** wpisy utworzone przez
import są usuwane, usunięte — odtwarzane, a zmienione pola wracają do
poprzednich wartości. Cofnięcie trafia do historii zmian autora.

Zmiany zrobione **po** imporcie nie są nadpisywane: jeśli pole zmienione
przez import ma dziś inną wartość niż po imporcie (ktoś je poprawił ręcznie
albo innym importem) albo wpis usunięto, ta zmiana jest pokazana jako
**konflikt** i pominięta. Wynik cofnięcia (przywrócone i pominięte, z
powodem) zostaje na tej samej stronie.

Historia wersji (django-reversion) do tego nie wystarcza: dyscypliny,
absencje i zatrudnienia autorów nie są wersjonowane, a przywrócenie wersji
autora cofnęłoby także pola zmienione ręcznie po imporcie. Zapis „przed/po”
siedzi w tabeli `import_polon_zmianazimportu` (moduł
`import_polon.cofanie`). Cofnąć może właściciel importu, raz; nowe pozycje
słowników dopisane przez import autorów zostają.

## Dane osobowe

Przed zapisem do bazy BPP usuwa z pobranych danych **numery PESEL
i numery dokumentów tożsamości** (dowodu, paszportu, karty pobytu) —
BPP ich nie potrzebuje. Rok urodzenia, imiona i nazwiska zostają, bo
posłużą do dopasowania pracowników do autorów. Pełna lista usuwanych pól
jest opisana w pakiecie `polon2-client` (funkcja `strip_identity_data`,
plik
[`polon2_client/identity.py`](https://github.com/iplweb/polon2-client/blob/main/src/polon2_client/identity.py)).

## Klient API: pakiet `polon2-client`

Komunikację z MCL OPI i API POL-on (logowanie z OTP, odświeżanie tokena,
nagłówek `institution`, stronicowanie) BPP robi przez osobny pakiet
Pythona [`polon2-client`](https://github.com/iplweb/polon2-client)
(licencja MIT). W BPP zostaje zapis do bazy, panel i zadania w tle.

Pakiet ma też polecenie `polon2`, którym można sprawdzić konto i role
**poza BPP**, np. na własnym komputerze, zanim zalogujesz się
w panelu:

```bash
uv tool install polon2-client   # z PyPI
polon2 auth login               # login, hasło (niewidoczne), kod OTP
polon2 institutions             # instytucje, w których konto ma role
polon2 people count             # liczba pracowników instytucji
polon2 people disciplines ID    # oświadczenia o dyscyplinach pracownika
polon2 auth logout              # usuwa zapisany token
```

Token jest zapisywany w `~/.config/polon2-client/` (tylko do odczytu
dla właściciela); polecenie nigdy nie wypisuje tokena ani hasła.
