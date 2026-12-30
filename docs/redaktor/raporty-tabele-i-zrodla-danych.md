# Raporty: tabele, kolumny i źródła danych

Raporty z menu **raporty** (Raport autorów, jednostek, wydziałów, uczelni
i raporty dodane przez uczelnię) składają się z trzech rodzajów definicji,
które edytuje się w module redagowania, w menu **Raporty**:

- **Tabele** — lista kolumn raportu, ich etykiety i domyślne sortowanie,
- **Źródła danych** — zapytania wybierające prace do poszczególnych sekcji,
- **Raporty** — szablon raportu i jego sekcje („Składowe raportu”); każda
  sekcja łączy jedno źródło danych z jedną tabelą.

Model, z którego raport bierze dane, wybiera się **tylko raz — w źródle
danych** (pole „Podstawowy model”). Tabela i sekcja raportu nie mają własnego
pola modelu: tabela stosuje się do modelu źródła danych, z którym została
połączona w sekcji raportu.

To, komu i w którym miejscu menu raport się pokazuje, ustawia się osobno
w **Raporty w menu strony**.

Definicje raportów może zmieniać superużytkownik oraz osoby z grupy
„raporty” (zob. [Grupy uprawnień](../administrator/grupy-uprawnien.md)).

## Źródło danych: model i zapytanie {#zrodlo-danych-model-i-zapytanie}

Moduł redagowania → **Raporty** → **Źródła danych** → **Dodaj** albo wybierz
istniejące źródło.

### Podstawowy model {#podstawowy-model}

Lista zawiera model, z którego buduje się raporty: **rekord** — wszystkie
publikacje (wydawnictwa ciągłe i zwarte, patenty, prace doktorskie
i habilitacyjne). Przy dodawaniu nowego źródła danych jest on od razu wybrany.
Po autorze, jednostce, charakterze formalnym itd. filtruje się w zapytaniu,
w ramach rekordu (np. `autorzy.autor`, skrót `autor`).

Źródło danych zapisane wcześniej z innym modelem działa bez zmian — jego model
pozostaje na liście w formularzu tego źródła i można je normalnie edytować.

### Edytor zapytania {#edytor-zapytania}

Pole **Query** jest edytorem:

- **Kolorowanie składni** — nazwy pól, operatory, `and`/`or`, wartości
  i parametry szablonu (`{{ obiekt.pk }}`, `{% if … %}`) mają różne kolory.
  Znak, którego język zapytań nie zna, jest podkreślony falką.
- **„Formatuj”** — przycisk pod polem. Rozbija zapytanie na wiersze: każdy
  warunek łączony przez `and`/`or` w osobnym wierszu, dłuższe grupy w nawiasach
  z wcięciem. Formatowanie zmienia wyłącznie odstępy i podział na wiersze;
  wartości w cudzysłowach i parametry szablonu zostają nietknięte, więc
  zapytanie wybiera te same prace co przed formatowaniem. Zapytania
  z niedomkniętym cudzysłowem albo nawiasem nie da się sformatować — pod polem
  pojawia się komunikat, a tekst zostaje bez zmian.
- **Podpowiadanie (język DjangoQL)** — w trakcie pisania edytor pokazuje pod
  kursorem listę pól wybranego modelu, potem operatory i wartości. Po wpisaniu
  nazwy powiązania i kropki, np. `charakter_formalny.`, lista pokazuje pola
  powiązanego obiektu (`nazwa`, `skrot`…). Podpowiedź wybiera się strzałkami
  i klawiszem Enter albo kliknięciem; Esc zamyka listę. Poza listą Enter
  wstawia nowy wiersz.
- **Lista pól (język django-dsl)** — pod polem jest rozwijana lista
  **„Dostępne pola”** oraz **„Skróty”** (np. `autor`, `jednostka`,
  `charakter`); kliknięcie nazwy wstawia ją w miejscu kursora.

Zmiana **„Podstawowego modelu”** albo **„Query language”** od razu przełącza
podpowiedzi i kolorowanie — nie trzeba zapisywać formularza. Poprawność
zapytania jest, jak dotąd, sprawdzana przy zapisie.

## Tabela nie ma własnego modelu {#tabela-bez-modelu}

Formularz tabeli (**Raporty** → **Tabele**) nie zawiera pola „Podstawowy
model”. Pole **„Nazwa atrybutu”** kolumny jest sprawdzane względem modelu
źródła danych, z którym tabela jest użyta w raporcie; dla tabeli, która nie
jest jeszcze podpięta do żadnego raportu — względem modelu **rekord**.

Kolejność ma znaczenie tylko w jednym, rzadkim przypadku: gdy tabela ma
służyć źródłu danych o **innym** modelu niż rekord (takie źródła mogły zostać
z wcześniejszych wersji). Nowa tabela, niepodpięta jeszcze do raportu, jest
sprawdzana względem rekordu, więc nazwy atrybutów istniejące tylko w tamtym
modelu zostaną odrzucone. Wtedy: załóż tabelę bez kolumn, wybierz ją w polu
**Tabela** sekcji raportu korzystającej z tego źródła danych, zapisz raport
i dopiero potem dodaj kolumny.

Także „Składowe raportu” nie mają pola modelu. Sekcja z **„Dane z”**
ustawionym na „wszystkie rekordy oprócz pasujących do źródeł danych raportu”
(w domyślnych raportach „4.3. Inne”) pokazuje po prostu wszystko, czego nie
wybrało żadne źródło danych tego raportu.

Tabele i raporty założone wcześniej działają bez zmian.

## Zmiana etykiety kolumny {#zmiana-etykiety-kolumny}

1. Moduł redagowania → **Raporty** → **Tabele** → wybierz tabelę.
2. W sekcji **Kolumny** zmień pole **Etykieta** wybranej kolumny (np.
   z „Typ MNiSW” na „Typ pracy”) i zapisz tabelę.

Nowa etykieta jest widoczna od razu — przy najbliższym wygenerowaniu raportu,
bez restartu serwera — w nagłówku tabeli na ekranie oraz w plikach pobranych
przyciskami **„pobierz jako MS Word”** i **„pobierz jako XLSX”**.

Warto wiedzieć:

- Jedna tabela bywa użyta w wielu raportach i sekcjach (domyślna tabela
  „Publikacje autorów” obsługuje wszystkie raporty zakładane przez system).
  Zmiana etykiety trafia do **wszystkich** raportów korzystających z tej
  tabeli. Jeśli etykieta ma się różnić tylko w jednym raporcie, najpierw
  [sklonuj tabelę](#klonowanie-tabeli).
- Zmiana etykiety nie zmienia danych w kolumnie ani sortowania: sortowanie
  („Informacje o sortowaniu kolumn”) wskazuje kolumnę, a nie jej nazwę.
- Kolumna z zaznaczonym **„Wyłączaj z eksportu”** (domyślnie „Lp”) nadal nie
  trafia do plików Word i Excel, niezależnie od etykiety.
- Etykiety kolumn w jednej tabeli powinny być różne — dwie kolumny o tej samej
  etykiecie pokażą się w raporcie jako jedna.

## Nazwy pól punktów i typu MNiSW w zapytaniach {#nazwy-pol-mnisw}

W zapytaniach źródeł danych (**Raporty** → **Źródła danych**) punkty i typ
MNiSW można zapisać nową nazwą — `punkty_mnisw`, `typ_mnisw` — albo
dawną: `punkty_kbn`, `typ_kbn`. Obie działają tak samo w obu językach zapytań
(django-dsl i DjangoQL), np. `punkty_mnisw > 0 AND NOT typ_mnisw = "PW"`.
Istniejących źródeł danych nie trzeba poprawiać.

Te same nowe nazwy działają w tabelach raportów (**Raporty** → **Tabele**
→ sekcja **Kolumny**):

- w polu **Atrybut** kolumny — `punkty_mnisw`, `typ_mnisw`, także ze
  ścieżką, np. `typ_mnisw.nazwa`. Kolumna wyświetla się, sortuje po
  kliknięciu w nagłówek i eksportuje do MS Word i XLSX tak samo jak
  z dawną nazwą,
- w polu **Szablon** kolumny — `{{ record.punkty_mnisw }}`,
  `{{ record.typ_mnisw }}`, `{{ record.typ_mnisw.nazwa }}`.

Kolumn z dawnymi nazwami (`punkty_kbn`, `typ_kbn`) nie trzeba zmieniać.

## Klonowanie tabeli {#klonowanie-tabeli}

Żeby przygotować nową tabelę na podstawie istniejącej, nie trzeba przepisywać
kolumn:

1. Moduł redagowania → **Raporty** → **Tabele** → otwórz tabelę, którą chcesz
   skopiować.
2. Kliknij **„Klonuj”** u góry formularza.

System tworzy kopię o nazwie z dopiskiem „(kopia)” — kolejne kopie tej samej
tabeli dostają „(kopia 2)”, „(kopia 3)”… — i od razu otwiera jej formularz.
Kopia ma te same kolumny, w tej samej kolejności i z tymi samymi ustawieniami
(szablon, sortowanie, eksport, podsumowania), oraz to samo domyślne sortowanie.
Wystarczy zmienić w niej to, czym ma się różnić.

- Oryginalna tabela zostaje bez zmian, a raporty dalej z niej korzystają.
- Kopia nie jest podpięta do żadnego raportu. Żeby jej użyć, wybierz ją w polu
  **Tabela** odpowiedniej sekcji raportu (**Raporty** → raport → „Składowe
  raportu”).
- Klonować może osoba, która ma prawo dodawania tabel.

Tak samo działa **„Klonuj”** w formularzu raportu (**Raporty** → **Raporty**):
kopia raportu ma te same sekcje, wskazujące te same tabele i źródła danych,
i dostaje nieaktywną pozycję w **Raporty w menu strony**.

## Edycja źródła danych z otwartego raportu {#edycja-zrodla-danych-z-raportu}

Poprawiając zapytanie, nie trzeba szukać źródła danych na liście ani
generować raportu od nowa:

1. Wygeneruj raport „w przeglądarce”.
2. Pod przyciskami pobierania rozwiń **„Źródła danych tego raportu”**. Lista
   pokazuje sekcje raportu w kolejności, a przy każdej odnośnik
   **„edytuj źródło danych”** z nazwą źródła.
3. Kliknij odnośnik, popraw zapytanie i kliknij **„Zapisz”**.

Po zapisaniu system wraca do tego samego raportu — dla tego samego autora
(jednostki, wydziału), tych samych lat i opcji — i generuje go ponownie,
więc efekt zmiany widać od razu. W formularzu źródła danych jest też odnośnik
**„Wróć do raportu”**, jeśli chcesz wrócić bez zapisywania.

- Listę widzą tylko osoby, które mogą zmieniać źródła danych w module
  redagowania; pozostali użytkownicy raportu jej nie zobaczą. Nie pojawia się
  też na wydruku.
- **„Zapisz i kontynuuj edycję”** zostawia w formularzu źródła danych (powrót
  do raportu nadal będzie możliwy); niepoprawne zapytanie także zostawia
  w formularzu, z komunikatem błędu.
- Jeżeli raport w ogóle się nie generuje („Nie udało się wygenerować
  raportu” — niepoprawne zapytanie w jednym ze źródeł danych), ta sama lista
  jest na stronie z komunikatem, od razu rozwinięta.
- Jedno źródło danych może być użyte w kilku raportach — zmiana zapytania
  dotyczy ich wszystkich.
- Sekcje bez własnego źródła danych — zbierające prace, które nie trafiły do
  żadnej innej sekcji (w domyślnych raportach „4.3. Inne”) — nie mają
  odnośnika.
- Formularz **Źródła danych** otwarty zwyczajnie, z menu, działa jak dotąd
  i po zapisaniu wraca na listę źródeł danych.

Przycisk **„otwórz do edycji”** nad raportem, jak dotąd, otwiera w nowej
karcie definicję raportu (szablon i sekcje).

## Weryfikacja (captcha) dla niezalogowanych {#captcha-dla-niezalogowanych}

Raport dostępny dla wszystkich może pobrać każdy — także automat, który
w krótkim czasie generuje tysiące raportów, sortowań i eksportów, obciążając
serwer. Dlatego pole **„Poziom dostępu”** raportu ma dwa warianty dostępu
publicznego:

| Poziom dostępu | Osoba niezalogowana |
|---|---|
| **Wszyscy — niezalogowani po weryfikacji (captcha)** | widzi raport i pobiera eksport po krótkiej weryfikacji |
| **Wszyscy — niezalogowani bez weryfikacji** | widzi raport od razu |

Raport publiczny jest domyślnie **za weryfikacją**: tak zakłada się „Raport
autorów” w nowej instalacji, a przy aktualizacji wszystkie raporty dostępne
dotąd dla wszystkich przeszły na ten poziom. Żeby to zmienić:

1. Moduł redagowania → **Raporty** → **Raporty w menu strony** → wybierz
   raport (np. „Raport autorów”).
2. W sekcji **„Uprawnienia i widoczność”** wybierz **„Poziom dostępu”**
   i zapisz.

Poziom ustawia się osobno dla każdego raportu.

Jak działa poziom „po weryfikacji”:

- **Osoba niezalogowana** — zamiast raportu widzi najpierw stronę
  „sprawdzamy, czy po drugiej stronie jest człowiek”. Weryfikacja liczy się
  sama w przeglądarce (zwykle kilka sekund), po czym pojawia się przycisk
  **„Pokaż raport”** (albo **„Pobierz plik”**, gdy weszła odnośnikiem do
  eksportu).
- Weryfikacja jest wymagana **za każdym razem**: każde wyświetlenie raportu,
  każda zmiana sortowania i każdy eksport do Worda lub XLSX to osobna
  weryfikacja — także przy wejściu wprost z adresu lub zakładki. Serwer nie
  zapamiętuje, że ktoś już ją przeszedł, a jedno rozwiązanie działa tylko
  raz; dzięki temu automat nie może przejść weryfikacji raz i korzystać
  z niej z tysięcy adresów.
- **Osoby zalogowane** nie przechodzą weryfikacji — dla nich nic się nie
  zmienia.
- Formularz raportu (wybór autora i lat) pozostaje dostępny bez weryfikacji.

Weryfikacja (ALTCHA) działa w całości na serwerze BPP i w przeglądarce
użytkownika: nie korzysta z usług firm trzecich i nie wysyła nigdzie danych
użytkownika. Wymaga włączonej obsługi JavaScript.

Weryfikacja wymaga klucza `ALTCHA_HMAC_KEY` ustawionego na serwerze. Bez
niego weryfikacja się nie wyświetla (raport działa jak „bez weryfikacji”),
a panel nie pozwoli wybrać poziomu „po weryfikacji” — pojawi się komunikat
o braku klucza. Zgłoś to wtedy administratorowi serwera — zob.
[Konfiguracja zaawansowana](../administrator/zaawansowane.md#captcha-raportow).
