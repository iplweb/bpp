# Edycja danych uczelni

## Wejście do ustawień Uczelni

1. Zaloguj się do systemu: na górnej belce nawigacji kliknij **„zaloguj”**,
   a następnie **„logowanie”** (szczegóły: [Logowanie](../uzytkownik/logowanie.md)).

    ![Menu „zaloguj” na górnej belce strony](../images/redaktor/uczelnia/01-zaloguj.png)

2. Po zalogowaniu na górnej belce pojawi się menu **„redagowanie”**. Wybierz
   z niego pozycję **„panel redagowania”** — moduł redagowania otworzy się w nowej
   karcie przeglądarki.

    ![Menu „redagowanie” z pozycją otwierającą moduł redagowania](../images/redaktor/uczelnia/02-menu-redagowanie.png)

3. W module redagowania z górnej belki wybierz **„Struktura”**, a następnie
   **„Uczelnia”**.

    ![Menu „Struktura” w module redagowania z pozycją „Uczelnia”](../images/redaktor/uczelnia/03-menu-struktura.png)

4. W systemie powinien być jeden rekord określający dane uczelni. Kliknij
   nazwę uczelni.

    ![Lista uczelni z zaznaczoną nazwą uczelni](../images/redaktor/uczelnia/04-lista-uczelni.png)

Otworzy się formularz ustawień uczelni. Ustawień jest dużo, więc formularz
jest podzielony na **zakładki**, a każda zakładka na sekcje:

![Zakładki formularza uczelni](../images/redaktor/uczelnia/07-zakladki.png)

| Zakładka | Co w niej jest |
|---|---|
| **Ogólne** | nazwa, skrót, strona (domena), motyw kolorystyczny, favicon, tytuł i komunikat strony głównej, obca jednostka; „Struktura uczelni”; „Deklaracja dostępności” |
| **Wygląd** | „Logo i nawigacja”, „Strona główna”, „Jednostki i wydziały”, „Autorzy i przeglądanie danych”, „Rankingi i raporty slotów”, „Wyszukiwanie i formularze”; ukrywanie statusu korekty |
| **Rekord** | „Strona rekordu”: kolejność linków zewnętrznych, nazwa i podpis linku do repozytorium uczelni (np. „Repozytorium eRIKA”), opcje wyświetlania pracy |
| **Profil** | układ podstrony autora (edytor kafelków), [kolejność i widoczność identyfikatorów na stronie autora](#kolejnosc-identyfikatorow) i opcje podstrony |
| **Druk** | [marginesy, czcionka i orientacja wydruków](#wydruki) |
| **Redakcja** | „Opcje edycji”, „Podpowiadanie dyscyplin”, „Zgłaszanie publikacji” |
| **Ewaluacja** | przydzielanie slotów, liczby N uczelni |
| **PBN** | „PBN API” |
| **AI** | „Wyszukiwanie AI” (tylko superużytkownik): [włączanie osobno wyszukiwania i czatu](rozmowa-z-baza-ai.md#wlaczanie), model, klucz API i limity kosztów, także [dzienny na osobę](rozmowa-z-baza-ai.md#limity); „Serwer MCP dla asystentów AI (/mcp)” |
| **DSpace** | „Repozytorium DSpace (eksport i linki)”, „Mapowanie pól BPP → DSpace” |
| **Udostępnianie danych** | „REST API (/api/v1/)”, „OAI-PMH dla Primo (/oai/)”, „Eksport CERIF / OpenAIRE (/cerif-oai/)” |
| **Integracje** | „Scopus”, „Clarivate Analytics API”, „ORCID”, „Integracje Google”, „Statystyki odwiedzin” |
| **Adnotacje** | adnotacje i data ostatniej zmiany rekordu |

Status korekty ukryty w kanale „multiwyszukiwarka” (zakładka **Wygląd**)
chowa prace przed gośćmi i przed zwykłymi zalogowanymi użytkownikami. Widzą
je tylko redaktorzy (grupa „wprowadzanie danych”) i superużytkownicy.

- Kliknij zakładkę, aby ją otworzyć. Między zakładkami można też
  przechodzić strzałkami w lewo i w prawo.
- Wszystkie zakładki są częścią jednego formularza. Przycisk **„Zapisz”**
  zapisuje zmiany ze wszystkich zakładek naraz.
- **„Zapisz i kontynuuj edycję”** wraca na zakładkę, na której pracujesz.
  Adres strony zawiera nazwę zakładki (np. `…/change/#tab-wydruki`), więc
  można go zapisać w zakładkach przeglądarki albo komuś wysłać.
- Jeśli zapis się nie uda, otworzy się zakładka z błędem. Jest oznaczona na
  czerwono znakiem **„!”**.

Użytkownicy końcowi, a nawet administratorzy, nie będą tu zaglądać zbyt
często, ale mimo to doradzamy rozwagę w edycji ustawień obiektu uczelnia.

!!! tip "Szybkie przejście do konkretnego ustawienia"
    Nie musisz przeszukiwać zakładek. Wpisz fragment nazwy ustawienia
    w [wyszukiwanie globalne](wyszukiwanie-redagowanie.md#wyszukiwanie-globalne)
    na górze modułu redagowania, np. `pokazuj raport autora`. Pasujące
    pola pojawią się w grupie **„Ustawienia uczelni”** (wielkość liter
    i polskie znaki nie mają znaczenia). Po kliknięciu otworzy się
    formularz uczelni na właściwej zakładce, przewinięty do tego pola,
    a samo pole na chwilę zostanie podświetlone.

!!! note "Sekcje integracji widzi tylko superużytkownik"
    Sekcje **„PBN API”**, **„Clarivate Analytics API”**, **„ORCID”**
    i **„Repozytorium DSpace (eksport i linki)”** są widoczne w formularzu
    wyłącznie dla superużytkownika. Inni użytkownicy edytujący rekord
    uczelni ich nie widzą: nie mają zakładki **„PBN”**, a na zakładce
    **„Integracje”** widzą tylko pozostałe sekcje. Zapis formularza nie
    zmienia tych ustawień.
    Adres repozytorium potrzebny tylko do wyszukiwania odpowiedników prac
    w repozytorium można też wpisać w formularzu **Wyszukiwanie
    odpowiedników w DSpace** — patrz
    [Linki do repozytorium](odpowiedniki-w-repozytorium.md).

## Linki zewnętrzne na stronie pracy: kolejność i etykiety {#linki-zewnetrzne}

Karta **„Linki zewnętrzne”** na stronie pracy zbiera linki do tej samej
pracy w innych miejscach: repozytorium uczelni, DOI, strona WWW,
[surowe dane badawcze](wydawnictwa.md#dane-badawcze), PubMed, PMC, profil
instytucji w PBN i PBN. Kolejność tych linków ustawisz sam,
na zakładce **„Rekord”**:

- **Kolejność linków zewnętrznych** — lista kafelków, po jednym na każdy
  rodzaj linku. Przeciągnij kafelek za uchwyt ⠿, aby przesunąć link wyżej
  lub niżej. Odznacz **„pokazuj”**, aby dany rodzaj linku w ogóle nie
  pojawiał się na stronach prac (np. „Profil instytucji w PBN”, który
  i tak widzą tylko zalogowani i który wymaga logowania do PBN).
- **Etykieta linku do repozytorium** — nazwa linku do pracy w repozytorium
  uczelni, np. `Repozytorium eRIKA`. Puste pole = „Repozytorium DSpace”.
- **Podpis pod etykietą linku do repozytorium** — mniejszy tekst pod
  etykietą, np. nazwa repozytorium. Puste pole = nazwa uczelni.

Zmiany widać od razu po zapisaniu formularza — otwórz dowolną pracę,
która ma kilka linków, i sprawdź wynik. Praca pokazuje tylko te linki,
które ma (np. link DOI tylko wtedy, gdy w rekordzie wpisano DOI); gdy
żadnego linku nie ma albo wszystkie są ukryte, karta znika.

Kolejność domyślna w nowych instalacjach: repozytorium uczelni, DOI,
strona WWW, surowe dane badawcze, PubMed, PMC, profil instytucji, PBN. Uczelnie, które
korzystały z BPP przed grudniem 2026, zachowały dotychczasową kolejność
(PBN na górze, repozytorium na dole; nowy link „Surowe dane badawcze”
trafił u nich na sam koniec) — możesz ją zmienić w każdej chwili.

Wygląd karty bierze się z motywu strony: ikony, przycisk „Otwórz” i
wyróżniony link do repozytorium uczelni (z ikoną domku) mają kolor główny
motywu, a zaokrąglenie rogów — z opcji **„Rogi przycisków, pól i kart”**
[konfiguratora wyglądu](../administrator/konfigurator-wygladu.md). Karta działa też w trybie
ciemnym. Nazwa linku i przycisk „Otwórz” to zwykłe linki: można je otworzyć
w nowej karcie albo skopiować ich adres z menu przeglądarki.

## Kolejność i widoczność identyfikatorów na stronie autora {#kolejnosc-identyfikatorow}

Sekcja **„Identyfikatory”** na stronie autora pokazuje ORCID, PBN, profile
w serwisach ze słownika (Web of Science, Scopus, Google Scholar, portal
uczelni, Most Wiedzy…), numer w systemie kadrowym (tylko zalogowanym) i BPP
ID. Ich kolejność i widoczność ustawisz na zakładce **„Profil”**, w polu
**„Kolejność identyfikatorów na stronie autora”**:

- lista kafelków zawiera **wszystkie** identyfikatory — także ORCID, PBN,
  system kadrowy i BPP ID (podpisane „pole autora”). Przeciągnij kafelek za
  uchwyt ⠿, aby zmienić kolejność,
- odznacz **„pokazuj”** przy kafelku, aby dany identyfikator w ogóle nie
  pojawiał się na stronach autorów tej uczelni (np. numer w systemie
  kadrowym albo BPP ID). Gdy autorowi nie zostanie żaden widoczny
  identyfikator, sekcja „Identyfikatory” znika,
- zmiany zapisuje przycisk **„Zapisz”** formularza uczelni,
- skąd bierze się ustawienie, mówi napis nad listą:
    - **„Kolejność jak w słowniku”** — uczelnia nie ma własnego ustawienia:
      kolejność idzie za słownikiem **„Typy identyfikatorów autorów”** (Dane
      systemowe; tam też przeciąga się wiersze), a wszystkie identyfikatory
      są widoczne. Zmiana w słowniku od razu zmienia kolejność u tej uczelni,
    - **„Uczelnia ma własne ustawienie”** — uczelnia zmieniła kolejność albo
      schowała jakiś identyfikator. Wygrywa ustawienie z tej listy;
      przeciąganie w słowniku tej uczelni już nie zmienia. Typy dodane do
      słownika później trafiają na koniec listy jako widoczne,
- przycisk **„Przywróć ustawienie ze słownika”** układa kafelki jak
  w słowniku i zaznacza wszystkie „pokazuj”; po zapisaniu formularza
  uczelnia znów idzie za słownikiem.

W instalacji z kilkoma uczelniami każda uczelnia ma własne ustawienie —
strona autora pokazuje identyfikatory tak, jak ustawiła uczelnia, pod której
adresem jest oglądana. Na stronie autora widać tylko identyfikatory, które
autor ma.

Nazwy identyfikatorów (np. „Profil w portalu uczelni” → „Portal
Pracowników”) zmienia się w słowniku **„Typy identyfikatorów autorów”** —
patrz [Profile w innych serwisach](autorzy.md#profile-w-innych-serwisach).

## Wydruki: marginesy, czcionka i orientacja raportu {#wydruki}

Zakładka **„Wydruki”** formularza uczelni decyduje o tym, jak wyglądają
wydruki stron serwisu — także plik PDF zapisany z okna drukowania
przeglądarki („Zapisz jako PDF”).

- **Margines górny / dolny / lewy / prawy wydruku** — marginesy kartki na
  wszystkich wydrukach serwisu, domyślnie `2cm`. Wpisz liczbę z jednostką,
  z kropką: np. `2cm`, `15mm`, `0.5cm` (zapis z przecinkiem, `0,5cm`, jest
  przez przeglądarkę pomijany). Mniejszy margines to szerszy wiersz tekstu
  na kartce. Wydruki sprzed września 2026 miały w praktyce margines
  `0.5cm` — jeśli wolisz tamten wygląd, wpisz tę wartość we wszystkie
  cztery pola. Te same marginesy trafiają do eksportu wyników wyszukiwania
  do Worda.
- **Wielkość czcionki wydruku wyników wyszukiwania (pt)** — wielkość tekstu
  raportu z wyszukiwania (lista i tabela) na wydruku, domyślnie `9`
  (tak drukował się raport przed wrześniem 2026). Dozwolone 6–16; mniejsza
  czcionka mieści więcej tekstu w wierszu tabeli i zmniejsza liczbę stron.
- **Orientacja kartki wydruku wyników wyszukiwania** —
  „wybór w oknie drukowania” (domyślnie: orientację wybiera osoba drukująca),
  „pionowa (portret)” albo „pozioma (pejzaż)”. Przy ustawieniu pionowym lub
  poziomym przeglądarka drukuje raport w tej orientacji (niektóre, np.
  Chrome, chowają wtedy wybór orientacji w oknie drukowania). Ustawienie jest
  też domyślną orientacją eksportu do Worda — w menu „Eksport” zawsze można
  wybrać „MS Word (portret)” albo „MS Word (pejzaż)”.

!!! tip "Tabela drukuje się ciasno?"
    Raport w formie tabeli ma kilka kolumn (IF, PK, charakter, typ), więc
    przy wąskiej kartce opis pracy łamie się w wiele krótkich wierszy.
    Najwięcej miejsca daje orientacja pozioma; pomaga też mniejsza czcionka
    i mniejsze marginesy.

Zmiany obowiązują od razu po zapisaniu formularza (odśwież stronę z wynikami
przed drukowaniem).

## Integracja z Web Of Science

Na zakładce **„Integracje”**, w sekcji „Clarivate Analytics API”, możemy uzupełnić nazwę
użytkownika i hasło do Clarivate Analytics API. W ten sposób będziemy mogli
zaciągać liczbę cytowań dla rekordów i autorów.

!!! warning "Licencja"
    Po wpisaniu danych dostępowych BPP pobiera liczbę cytowań przyciskiem
    „Pobierz z Web of Science” w rekordzie oraz sam, co kilka dni. Upewnij się,
    że umowa uczelni z Clarivate pozwala na takie pobieranie, przechowywanie
    i publikowanie tych wartości.

## Integracja z PBN

Jeżeli w PBN uzyskaliśmy rolę „Menedżer aplikacji”, możemy utworzyć token
aplikacji i wpisać te dane do BPP na zakładce **„PBN”** (sekcja **„PBN API”**): zaznacz „Czy używać
integracji z PBN?”, uzupełnij „Adres API w PBN”, „Nazwa aplikacji w PBN”
i „Token aplikacji w PBN”, wskaż „Użytkownik BPP dla PBN API” i zapisz rekord.
Umożliwi to autoryzowanie użytkownika loginem w PBN (na głównej stronie, menu
**PBN ➡ autoryzuj PBN API**), a następnie wysyłanie prac do PBN przy ich zapisywaniu.
W ten sposób dane publikacji wpisujemy tylko raz (do BPP), a ręczne ich
wysyłanie do PBN nie jest potrzebne. Więcej: [Konfiguracja PBN](../administrator/konfiguracja-pbn.md).

![Sekcja „PBN API” w formularzu uczelni](../images/redaktor/uczelnia/05-pbn-api.png)

Zapisany token nie jest później wyświetlany w formularzu. Aby go nie zmieniać,
zostaw pole „Token aplikacji w PBN” puste.

## Obca jednostka

W systemie BPP powinna znajdować się jedna i wyłącznie jedna *Obca jednostka*.

Jest to taka jednostka, do której trafiają autorzy, którzy afiliują na jednostkę nie będącą w strukturach uczelni.

Autor przypisany wyłącznie do *Obcej jednostki* jest w publicznej części
serwisu traktowany jako **autor spoza uczelni**: zamiast pełnej strony autora
widać prostą stronę informacyjną z listą jego prac współautorskich (patrz
[Autor spoza uczelni](../uzytkownik/przegladanie-i-wyszukiwanie.md#autor-spoza-uczelni)).
Wystarczy jedno przypisanie (także zakończone) do innej jednostki uczelni, by
autor miał pełną stronę. Bez wskazanej *Obcej jednostki* ten mechanizm nie
działa — wszyscy autorzy mają pełne strony jak dotąd.

Aby określić *Obcą jednostkę*, otwórz rekord uczelni (Redagowanie ➡ Struktura ➡ Uczelnia, jak opisano
wyżej), wybierz jednostkę w polu *Obca jednostka* (na końcu pierwszej części formularza) i zapisz rekord.

![Pole „Obca jednostka” w formularzu uczelni](../images/redaktor/uczelnia/06-obca-jednostka.png)

!!! note

    warto, aby *Obca jednostka* miała odznaczone [Pole *Skupia pracowników*](jednostki.md#pole-skupia-pracowników) oraz [Pole *Zarządzaj automatycznie*](jednostki.md#pole-zarządzaj-automatycznie)
