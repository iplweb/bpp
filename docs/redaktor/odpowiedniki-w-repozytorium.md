# Linki do repozytorium dla prac niewysłanych z BPP

**Gdzie to jest:** menu **Dane systemowe → Wyszukiwanie odpowiedników
w DSpace** (członkowie samej grupy „eksport do DSpace” mają je w menu
**DSpace → Wyszukiwanie odpowiedników w DSpace**); ręczny link — na dole
formularza edycji pracy, w sekcji „Repozytorium DSpace”.

Na publicznej stronie pracy, w karcie „Linki zewnętrzne”, może być link
**„Repozytorium DSpace”** do tej samej pracy w repozytorium uczelnianym.
Prace wysłane do repozytorium z BPP dostają go automatycznie (patrz
[Eksportowanie do DSpace](eksportowanie-do-dspace.md)). Wiele prac trafiło
jednak do repozytorium inną drogą — dla nich link można:

- **wpisać ręcznie** w formularzu pracy (pojedyncze prace), albo
- **odszukać automatycznie** dla wszystkich prac naraz — BPP przeszukuje
  repozytorium i proponuje powiązania do zatwierdzenia.

W żadnym z tych przypadków BPP niczego nie wysyła do repozytorium ani nie
zmienia w nim.

## Ręczny link w formularzu pracy

Otwórz pracę do edycji (wydawnictwo ciągłe lub zwarte, patent, praca
doktorska albo habilitacyjna) i przewiń na dół formularza, do sekcji
**„Repozytorium DSpace”**. Sekcja to lista par **uczelnia — link do pracy
w jej repozytorium**: wszystkie znane linki tej pracy, niezależnie od
tego, skąd się wzięły. To te same linki, które widać na publicznej stronie
pracy. Przy jednej uczelni w systemie jest to w praktyce jedno pole
z nazwą uczelni.

- **Praca wysłana z BPP** — w wierszu uczelni jest gotowy, klikalny link
  z dopiskiem „wysłano z BPP”, bez pola do wpisania. Tego linku nie
  zmienia się w formularzu pracy (wyznacza go wysyłka do repozytorium);
  ma on też pierwszeństwo przed linkiem wpisanym wcześniej w BPP.
- **Link wpisany ręcznie albo znaleziony automatycznie** — pole jest
  wypełnione adresem, a pod nim widać, skąd link pochodzi („wpisany
  ręcznie” albo „znaleziony automatycznie: zgodny DOI / zgodny tytuł
  i rok”) i odnośnik „Otwórz w repozytorium”. Adres można zmienić albo
  usunąć.
- **Brak linku** — pole jest puste; wklej w nie adres tej pracy
  z repozytorium, np.:
    - `https://repozytorium.uczelnia.pl/items/<UUID>` — adres skopiowany
      z paska przeglądarki na stronie pracy w repozytorium,
    - `https://repozytorium.uczelnia.pl/handle/11315/31255`,
    - `https://hdl.handle.net/11315/31255`,
    - albo sam handle `11315/31255` (wymaga ustawionego adresu
      repozytorium uczelni — inaczej z samego handle nie da się zbudować
      linku; nie działa, gdy repozytorium nie używa handle).

Zapisz rekord. Link od razu pojawia się na publicznej stronie pracy.
Żeby link usunąć, wyczyść pole i zapisz. Wpisany link zastępuje
powiązanie znalezione wcześniej automatycznie (sposób dopasowania zmienia
się na „wpisany ręcznie”). Ręczny link nie wymaga skonfigurowanego API
DSpace ani żadnych dodatkowych uprawnień — wystarczy prawo do edycji
rekordu. Wpisać lub zmienić można link uczelni, w której serwisie
pracujesz; linki innych uczelni (w instalacji z kilkoma uczelniami) są
tylko do odczytu. Użytkownik, który może pracę tylko oglądać, widzi same
linki.

Wyszukiwanie linków dla wszystkich prac naraz (opisane niżej) uruchamia
się z menu albo przyciskiem **„Znajdź linki do prac w repozytorium”** na
zakładce **„DSpace”** formularza uczelni (superużytkownik; przycisk jest
widoczny, gdy uczelnia ma zapisany adres API DSpace).

## Automatyczne wyszukiwanie — wymagania

- Repozytorium DSpace w wersji **7 lub nowszej** z publicznym REST API
  (adres `…/server/api`). Wyszukiwanie odbywa się
  **anonimowo** — BPP znajdzie tylko rekordy widoczne dla każdego
  czytelnika repozytorium. Repozytoria DSpace 6 i starsze nie są
  obsługiwane.
- Adres repozytorium — wpisujesz go wprost w formularzu wyszukiwania
  (pole **„Adres repozytorium DSpace”**, patrz niżej). Do wyszukiwania
  odpowiedników **nie** trzeba włączać eksportu ani podawać loginu i hasła
  do API.
- Superużytkownik albo członkostwo w grupie **„eksport do DSpace”**.

## 1. Uruchom wyszukiwanie

W menu **DSpace** (albo **Dane systemowe**) wybierz **Wyszukiwanie
odpowiedników w DSpace** (u góry listy jest krótki opis działania
automatu), kliknij **„Dodaj”**, wybierz uczelnię, wpisz **adres
repozytorium DSpace** i zapisz.

W polu adresu wystarczy adres strony repozytorium, np.
`https://repozytorium.uczelnia.pl` — BPP sam dopisze `/server/api`
(można też wkleić adres API albo dowolnej podstrony repozytorium).
Przed uruchomieniem BPP sprawdza, czy pod tym adresem odpowiada API
DSpace 7 lub nowszego, i zapamiętuje adres w ustawieniach uczelni (w sekcji
„Repozytorium DSpace (eksport i linki)”), więc przy kolejnym wyszukiwaniu
pole jest już wypełnione. Gdy uczelnia ma zapisane **hasło** API DSpace
(do eksportu prac), adres może zmienić tylko superużytkownik — dla
pozostałych pole jest wtedy tylko do odczytu, a wyszukiwanie korzysta
z zapisanego adresu.
Zaznacz **„Od razu zastosuj pewne dopasowania (zgodny DOI)”**, jeśli
propozycje pewne mają zostać zapisane jako linki bez ręcznego
zatwierdzania — zrobi to BPP sam po zakończeniu przebiegu (pomija prace,
które w międzyczasie dostały link, np. wpisany ręcznie). Propozycje
prawdopodobne zawsze czekają na przejrzenie. Domyślnie opcja jest
wyłączona; kolumna **„Pewne od razu”** na liście pokazuje, czy przebieg
miał ją włączoną i ile pewnych dopasowań zastosowano.

Dla jednej uczelni naraz może trwać tylko **jedno** wyszukiwanie. Gdy
poprzednie jeszcze oczekuje albo trwa, formularz pokaże błąd z linkiem do
trwającego przebiegu, a u góry listy widać komunikat „trwa wyszukiwanie
z … — poczekaj na koniec”. Przebieg, który nie zakończył się w ciągu
doby (np. po awarii procesu w tle), nie blokuje nowego — przy
uruchomieniu kolejnego zostaje oznaczony jako błąd „Przerwane…”, a jego
dotychczasowe propozycje można dalej przejrzeć.

Wyszukiwanie działa w tle dla wszystkich prac w BPP (wydawnictwa ciągłe
i zwarte, patenty, prace doktorskie i habilitacyjne), które nie mają
jeszcze linku do repozytorium tej uczelni. Przy dużej bazie trwa to
nawet kilka godzin; odświeżaj listę, żeby zobaczyć postęp (kolumna
„Postęp”).

Każda praca jest szukana tak:

1. **po DOI** — gdy w repozytorium jest rekord z tym samym DOI, propozycja
   jest **pewna**,
2. gdy po DOI nic nie pasuje albo praca nie ma DOI — **po tytule i roku**:
   rekord w repozytorium z identycznym tytułem (bez względu na wielkość
   liter i interpunkcję) i tym samym rokiem to propozycja
   **prawdopodobna**.

Gdy kilka rekordów repozytorium pasuje do jednej pracy, wszystkie trafiają
na listę jako prawdopodobne — wybierasz właściwy.

**Małe repozytorium — pobierane w całości.** Na początku automat liczy
pozycje w repozytorium. Gdy pobranie całego repozytorium (po 100 pozycji na
zapytanie) wymaga mniej zapytań niż szukanie każdej pracy z BPP osobno —
np. 3000 prac w BPP, a 100 pozycji w repozytorium — automat pobiera
repozytorium w całości i porównuje je z pracami w BPP na miejscu. Reguły
dopasowania są te same, a wyszukiwanie trwa sekundy zamiast godzin.
Wybrany sposób i liczba pozycji repozytorium są widoczne na stronie
przebiegu („Sposób wyszukiwania”, „Pozycji w repozytorium”).

## 2. Przejrzyj propozycje

Na liście wyszukiwań kliknij **„Przejrzyj propozycje”**. Każdy wiersz
pokazuje pracę w BPP (link do jej formularza), tytuł, rok i DOI rekordu
w repozytorium, link do niego oraz pewność. Filtrami po prawej zawęzisz
listę do pewnych albo prawdopodobnych propozycji.

### Eksport do Excela

Porównanie można przekazać do sprawdzenia poza BPP (np. bibliotece):
kliknij **„Eksport”** w prawym górnym rogu listy propozycji. Plik XLSX
zawiera **wszystkie** propozycje pasujące do bieżących filtrów
i wyszukiwania (nie tylko widoczną stronę) — np. po wejściu z linku
„Przejrzyj propozycje” są to propozycje tego przebiegu czekające na
decyzję. Kolumny: tytuł, rok i DOI pracy w BPP, adres pracy w BPP (strona
publiczna i formularz redagowania), tytuł, rok i DOI rekordu
w repozytorium, jego handle i adres, pewność dopasowania, decyzja oraz
numer propozycji (pozwala odnaleźć wiersz na liście). Link „Eksport”
pokazuje się, gdy lista ma mniej niż 20 000 pozycji; plik tylko się
pobiera — decyzje zapisuje się nadal akcjami na liście.

## 3. Zastosuj

- **Pewne** — na liście wyszukiwań zaznacz przebieg i wybierz akcję
  **„Zastosuj wszystkie pewne dopasowania (zgodny DOI)”**.
- **Prawdopodobne** — na liście propozycji sprawdź każdą (otwórz rekord
  w repozytorium), zaznacz właściwe i wybierz akcję **„Zastosuj
  zaznaczone propozycje”**. Dla jednej pracy można zaznaczyć tylko jedną
  propozycję. Błędne odrzuć akcją **„Odrzuć zaznaczone propozycje”**.

Po zastosowaniu link pojawia się od razu na publicznej stronie pracy
(„Linki zewnętrzne” → „Repozytorium DSpace”) i na stronie edycji rekordu
(sekcja „Repozytorium DSpace”). Pozostałe propozycje dla tej samej pracy
zostają oznaczone jako odrzucone.

Wyszukiwanie można uruchamiać ponownie (np. po dodaniu prac do
repozytorium) — prace, które mają już link, są pomijane.

## Lista odpowiedników

**Odpowiedniki w DSpace** to lista wszystkich zapisanych powiązań (ręcznych
i znalezionych automatycznie). Nowe powiązanie dodaje się w formularzu
pracy (sekcja „Repozytorium DSpace”). Na liście można poprawić handle albo
adres rekordu w repozytorium (sposób dopasowania
zmieni się wtedy na „wpisany ręcznie”) albo usunąć błędne powiązanie —
link zniknie ze strony pracy.

## Jak wygląda link

Link powstaje z **handle** rekordu (np. `11315/31255`):

- domyślnie przez adres repozytorium:
  `https://repozytorium.example.org/handle/11315/31255` — działa zawsze,
- gdy administrator zaznaczy w ustawieniach uczelni **„Linki do
  repozytorium przez hdl.handle.net”** — przez globalny resolver
  `https://hdl.handle.net/11315/31255`.

Gdy repozytorium uczelni nie używa handle (ustawienie uczelni
**„Repozytorium używa handle”** odznaczone), BPP handle nie zapisuje ani
nie pokazuje, a link zawsze prowadzi do strony rekordu przez UUID
(`…/items/<UUID>`).

Gdy rekord nie ma handle, link prowadzi bezpośrednio do strony rekordu
w repozytorium (`…/items/<UUID>`) — także dla linku wpisanego ręcznie
jako `…/items/<UUID>`. Jeśli praca została też wysłana do
repozytorium z BPP, pokazywany jest link z wysyłki — zawsze jeden link na
uczelnię.
