# Instrukcja dla administratora

Co pokazuje strona startowa modułu redagowania („Panel Sterowania”) i jakie dane o kliknięciach w menu oraz logowaniach przy tym zapisuje, opisuje strona [Pulpit administratora](panel-administracyjny.md).

## Konfiguracja sposobu prezentacji danych dla użytkowników niezalogowanych

### Ustawienia globalne - rekord uczelni

- po zainstalowaniu systemu, gdy baza danych jest pusta, potrzebujesz
  utworzyć obiekt „Uczelnia” za pomocą funkcji Redagowanie ➡ Struktura ➡ Uczelnia
  (jak do niego dojść — patrz [Edycja danych uczelni](../redaktor/uczelnia.md)),
- w tym rekordzie ustawisz ikonę favicon (pole „Ikona ulubionych (favicon)”,
  czyli zmniejszoną ikonę strony wyświetlaną w pasku adresu przeglądarki oraz
  na urządzeniach przenośnych), a na zakładce „Wygląd”, w sekcji
  „Logo i nawigacja” — logo uczelni
  („Logo na stronę WWW”, „Logo wektorowe (SVG)”), kadr i wygląd logo
  na pasku menu, osobne logo na ciemny pasek oraz grafikę w tle stron
  (patrz [Konfigurator wyglądu](konfigurator-wygladu.md#logo-uczelni-na-pasku-menu)),
- na zakładce „Redakcja”, w sekcji „Opcje edycji”, ustawisz domyślną wartość pola „Afiliuje” dla
  powiązań autorów z pracami (wydawnictwo ciągłe, zwarte, patent),
- na zakładce „Redakcja”, w sekcji „Opcje edycji”, polem „Formularze edycji
  publikacji podzielone na zakładki” włączysz albo wyłączysz zakładki
  w formularzach edycji publikacji dla całej uczelni. Każdy użytkownik może to
  zmienić dla siebie w profilu — patrz
  [Zakładki formularza](../redaktor/wydawnictwa.md#zakladki-formularza).

Sposoby logowania (konta BPP, LDAP/Active Directory, Keycloak, Microsoft,
ORCID) i ich konfigurację opisuje strona [Metody logowania](metody-logowania.md).

#### Kolejność i zakres wyświetlanych wydziałów

- wydziały to jednostki najwyższego poziomu w strukturze uczelni. Ich listę
  otworzysz funkcją Redagowanie ➡ Struktura ➡ Wydziały; szczegóły wydziału
  zobaczysz, klikając jego nazwę,
- wydział (jak każda jednostka) może być wyświetlany lub nie — decyduje o tym
  pole „Widoczna” w formularzu jednostki,
- jednostki ukrytej (bez zaznaczonego pola „Widoczna”) nie ma na listach
  jednostek podrzędnych. Gość i zwykły zalogowany użytkownik, który wejdzie
  pod jej stary adres, trafi na stronę najbliższej widocznej jednostki
  nadrzędnej, a gdy takiej nie ma — na listę jednostek. Redaktorzy (grupa
  „wprowadzanie danych”) i superużytkownicy nadal widzą stronę ukrytej
  jednostki,
- kolejność wydziałów i jednostek ustala opcja „Sortuj jednostki
  alfabetycznie” w sekcji „Jednostki i wydziały” (zakładka „Wygląd”)
  rekordu uczelni. Gdy jest
  odznaczona, obowiązuje kolejność ustalona ręcznie — jednostki na liście
  Redagowanie ➡ Struktura ➡ Jednostki przestawia się, przeciągając je
  myszą,
- pozostałe części serwisu dla użytkowników niezalogowanych wyświetlają
  dane w formacie kolumnowym, posortowane alfabetycznie.

#### Kafel „Wydziały” zamiast „Jednostki” na stronie głównej

Na stronie głównej, w sekcji „Przeglądaj bazę publikacji”, domyślnie jest
kafel **„Jednostki”**, prowadzący do indeksu wszystkich jednostek uczelni
(wydziałów, katedr, zakładów itd.). Uczelnia z wydziałami może zamiast niego
pokazać kafel **„Wydziały”**:

1. otwórz Redagowanie ➡ Struktura ➡ Uczelnia i kliknij swoją uczelnię,
2. na zakładce „Wygląd”, w sekcji „Strona główna”, zaznacz pole **„Kafel „Wydziały” zamiast
   „Jednostki” na stronie głównej”**,
3. zapisz rekord.

Kafel prowadzi do indeksu wydziałów (adres `/bpp/wydzialy/`) — listy
widocznych jednostek najwyższego poziomu **tej** uczelni; w instalacji
z kilkoma uczelniami każda widzi tylko swoje wydziały. Nazwa kafla to
nazwa wydziału w liczbie mnogiej, zgodna z nazewnictwem ustawionym
w systemie (np. „Instytuty”, jeśli wydział nazywa się u Was „instytut”).
Pozostałe kafle, menu „przeglądaj” i indeks jednostek (`/bpp/jednostki/`)
się nie zmieniają. Opcja jest domyślnie wyłączona.

#### Liczniki na stronie głównej

Strona główna może pokazywać liczniki — „baza w liczbach”: ile jest
publikacji, autorów, jednostek, czasopism itd. Domyślnie ich nie ma. Żeby
je włączyć:

1. otwórz Redagowanie ➡ Struktura ➡ Uczelnia i kliknij swoją uczelnię,
2. na zakładce „Wygląd”, w sekcji „Strona główna”, w polu
   **„Liczniki na stronie głównej”** zaznacz liczniki, które chcesz pokazać,
3. zapisz rekord.

Do wyboru:

| Licznik | Co liczy |
|---|---|
| Publikacje (wszystkie rekordy) | wszystkie rekordy uczelni: artykuły, książki, rozdziały, patenty, prace doktorskie i habilitacyjne |
| Artykuły (wydawnictwa ciągłe) | rekordy typu „wydawnictwo ciągłe” |
| Książki i rozdziały (wydawnictwa zwarte) | rekordy typu „wydawnictwo zwarte” |
| Prace doktorskie | prace doktorskie |
| Prace habilitacyjne | prace habilitacyjne |
| Autorzy z uczelni | autorzy z co najmniej jedną pracą zapisaną na jednostkę uczelni (bez jednostek obcych i bez autorów ukrytych w indeksie); prowadzi do indeksu autorów |
| Jednostki (widoczne) | widoczne jednostki uczelni — tyle, ile pokazuje indeks jednostek; prowadzi do indeksu jednostek |
| Czasopisma (źródła z pracami uczelni) | czasopisma, w których ukazała się co najmniej jedna praca uczelni; prowadzi do indeksu źródeł |
| Wydawcy (z pracami uczelni) | wydawcy co najmniej jednej pracy uczelni; prowadzi do indeksu wydawców |
| Zakres lat (od–do) | rok najstarszego i najnowszego rekordu; prowadzi do przeglądania wg lat |

Liczniki pokazują się zawsze w tej kolejności, niezależnie od kolejności
zaznaczania. Licznik z wartością 0 (np. prace habilitacyjne, gdy w bazie
żadnej nie ma) nie jest pokazywany. Liczby dotyczą tylko tej uczelni
(w instalacji z kilkoma uczelniami każda widzi swoje) i pomijają rekordy
o statusach korekty ukrytych w kanale „podgląd” (tabela **„Ukryj status
korekty”** w tym samym rekordzie uczelni). Są liczone z pamięci podręcznej
strony głównej, więc po dodaniu rekordów mogą się zaktualizować
z opóźnieniem do godziny. Odznaczenie wszystkich liczników je ukrywa.

**Jak liczniki wyglądają** (karty, pasek, jedno zdanie, liczby w kafelkach
itd.), ustawia się w konfiguratorze wyglądu: krok „Kształt”, sekcja
„Liczniki na stronie głównej” — patrz
[Konfigurator wyglądu](konfigurator-wygladu.md#krok-kształt). Bez motywu
z konfiguratora liczniki mają wygląd „Karty”.

Na angielskiej wersji strony liczniki są po angielsku („2,452 publications”,
„The database covers …”), z tych samych liczb.

#### Ukrywanie autorów na stronach jednostek

Aby ukryć autora na liście autorów na stronie jednostki (np. doktoranta albo
osobę, która nie jest pracownikiem danej jednostki):

1. otwórz autora: Redagowanie ➡ Wprowadzanie danych ➡ Autorzy, wyszukaj go
   i kliknij,
2. w sekcji **„Widoczność”** odznacz pole **„Pokazuj na stronie jednostki”**,
3. zapisz rekord.

![Sekcja „Widoczność” w formularzu autora z zaznaczonym polem „Pokazuj na stronie jednostki”](../images/administrator/ogolna/01-pokazuj-na-stronie-jednostki.png)

Pole „Pokazuj na stronie jednostki” obejmuje wszystkie listy autorów na
stronie jednostki (obecni i byli pracownicy, autorzy publikacji) oraz
kierownika wyświetlanego w nagłówku strony.

W tej samej sekcji ukryjesz autora także w rankingu, w indeksie autorów,
w wyszukiwaniu i w API, a nawet całą jego stronę. Pole „Pokazuj
w wyszukiwaniu” dotyczy wyszukiwarki w górnym pasku strony oraz podpowiedzi
w polu „Nazwisko i imię” w formularzu Wyszukaj. Celowo NIE dotyczy raportów
(raport slotów, raporty autora) ani formularza „Zgłoś nową publikację” —
tam ukrytego autora nadal można wybrać, żeby mógł zgłosić własną pracę albo
zostać wskazany przez współautora. Redakcja (użytkownicy z uprawnieniami do
wprowadzania danych) zawsze widzi wszystkich autorów.

Ukrycie autora jest widoczne na stronach publicznych od razu po zapisaniu
rekordu — także wtedy, gdy kilku autorów ukrywasz naraz akcją „Ukryj
wybranych autorów na stronach jednostek i w rankingu” na liście autorów.
To samo dotyczy akcji zmiany statusu korekty na listach publikacji.

##### Ukrywanie autorów naraz (akcje na liście autorów)

Na liście autorów (Redagowanie ➡ Wprowadzanie danych ➡ Autorzy) zaznacz
autorów i wybierz akcję z listy „Akcja”:

- **„Ukryj wybranych autorów na stronach jednostek i w rankingu”** /
  **„Pokaż wybranych autorów na stronach jednostek i w rankingu”** —
  zmieniają tylko pola „Pokazuj na stronie jednostki” i „Pokazuj
  w rankingu”; pozostałe ustawienia widoczności zostają bez zmian,
- **„Ukryj wybranych autorów wszędzie (strony jednostek, ranking,
  wyszukiwanie, indeks, API, strona autora)”** — odznacza wszystkie pola
  sekcji „Widoczność”: „Pokazuj na stronie jednostki”, „Pokazuj
  w rankingu”, „Pokazuj w wyszukiwaniu”, „Pokazuj w indeksie autorów”,
  „Pokazuj w API” i „Pokazuj stronę autora”. Autor znika ze wszystkich
  publicznych miejsc, a jego strona przestaje istnieć,
- **„Pokaż wybranych autorów wszędzie (…)”** — zaznacza z powrotem
  wszystkie te pola.

Wszystkie cztery akcje są dostępne dla użytkowników, którzy mogą edytować
autorów. Każda zmiana trafia do „Historii” autora (przycisk „Historia” na
stronie edycji autora) z wpisem „Ukryto na stronach jednostek i w rankingu
(akcja masowa)”, „Pokazano na stronach jednostek i w rankingu (akcja
masowa)”, „Ukryto wszędzie (akcja masowa)” albo „Pokazano wszędzie (akcja
masowa)”, więc w razie pomyłki można przywrócić poprzedni stan
pojedynczego autora. Wpis dostają tylko autorzy, u których coś się
faktycznie zmieniło. Pole „Pokazuj sieć powiązań” nie jest przez te akcje
zmieniane — sieć powiązań autora ze schowaną stroną i tak nie jest
pokazywana.

Jedną akcją można zmienić najwyżej 2000 autorów — przy większym
zaznaczeniu akcja niczego nie zmienia i prosi o zawężenie listy filtrami.

##### Zmiana statusu korekty wielu publikacji naraz

Na listach wydawnictw ciągłych, wydawnictw zwartych i prac doktorskich
akcje **„Ustaw status korekty: przed korektą”**, **„Ustaw status
korekty: w trakcie korekty”** i **„Ustaw status korekty: po korekcie”**
zmieniają status wszystkich zaznaczonych rekordów. Każdy zmieniony rekord
dostaje w swojej „Historii” wpis, np. „Ustawiono status korekty: po
korekcie (akcja masowa)” — z nazwą użytkownika i datą. Publikacje mają
zapisywane wersje, więc z „Historii” każdego rekordu można wrócić do stanu
sprzed akcji (każdy rekord ma własną wersję — przywrócenie jednego nie
zmienia pozostałych). Akcje wymagają uprawnienia do edycji publikacji;
jedną akcją można zmienić najwyżej 5000 rekordów (przy większej liczbie
zawęź listę filtrami, np. po roku i statusie).

Ustawienia widoczności są zapisane na autorze, a nie na jego powiązaniu
z uczelnią. W instalacji z kilkoma uczelniami ukrycie autora (zarówno
w formularzu, jak i akcjami na liście) działa więc na stronach WSZYSTKICH
uczelni, w których autor występuje.

#### Zakres indeksu autorów {#zakres-indeksu-autorow}

Indeks autorów (Przeglądanie ➡ Autorzy) pokazuje osoby wybrane w rekordzie
uczelni (Redagowanie ➡ Struktura ➡ Uczelnia, edycja rekordu, zakładka
**„Wygląd”**, sekcja **„Autorzy i przeglądanie danych”**):

- **„W indeksie autorów pokazuj pracowników jednostek uczelni”** — zaznacz
  uczelnie, których pracowników ma pokazywać indeks. Pracownik to osoba,
  która jest lub była przypisana do zwykłej jednostki tej uczelni albo ma ją
  jako jednostkę aktualną. Jednostka obca się tu nie liczy.
- **„W indeksie autorów pokazuj autorów z jednostek obcych uczelni”** —
  zaznacz uczelnie, których autorów z jednostki obcej (pole „Obca jednostka”)
  ma pokazywać indeks. To zwykle współautorzy spoza uczelni: BPP przypisuje
  im jednostkę obcą przy zapisie pracy.
- **„Pokazuj w indeksie autorów osoby bez przypisania do żadnej jednostki”**.
- **„Ukryj w indeksie autorów byłych pracowników”** (domyślnie wyłączone) —
  pracownikiem jest wtedy tylko osoba, której **aktualna jednostka** to
  zwykła jednostka zaznaczonej uczelni albo która ma do takiej jednostki
  **trwające przypisanie** (bez daty zakończenia pracy albo z datą dzisiejszą
  lub późniejszą). Kto ma wszystkie przypisania do jednostek uczelni
  zakończone, znika z indeksu. Opcja nie dotyczy osób bez żadnego przypisania (o nich decyduje
  poprzednia opcja) ani autorów z jednostek obcych: były pracownik, któremu
  BPP przypisało jednostkę obcą, jest pokazywany, jeśli jego uczelnia jest
  zaznaczona na liście „…autorów z jednostek obcych uczelni”.

Pracownik, któremu przypisano też jednostkę obcą, jest pokazywany, jeśli
jego uczelnia jest zaznaczona na pierwszej liście.

Przy jednej uczelni każda lista ma jedną pozycję: zaznaczona uczelnia
w pierwszej liście pokazuje jej pracowników, w drugiej — autorów obcych.
Na serwerze z kilkoma uczelniami (np. federacja uczelni na jednej bazie)
każda uczelnia ustawia zakres swojej strony osobno. Możesz zaznaczyć samą
siebie albo całą federację. Nowo dodana uczelnia ma zaznaczoną siebie.
Do list innych uczelni dopisz ją ręcznie.

Pole **„Pokazuj skrót uczelni przy autorach”** dopisuje skrót uczelni
aktualnej jednostki autora, np. „Kowalski Jan (UAFM)”. Skrót widać
w indeksie autorów i w podpowiedziach wyszukiwarki w górnym pasku.

Ustawienia dotyczą tylko indeksu autorów. Wyszukiwarka, ranking i strony
jednostek mają własne zasady widoczności (patrz [Ukrywanie autorów na
stronach jednostek](#ukrywanie-autorów-na-stronach-jednostek)).

#### Ukrywanie lub wyświetlanie raportów na stronie głównej

Celem konfiguracji sposobu wyświetlania strony głównej jak i innych elementów
serwisu, skorzystaj z opcji Redagowanie ➡ Struktura ➡ Uczelnia, a następnie na zakładce
„Wygląd” wyedytuj ustawienia dotyczące pokazywania różnych opcji: ranking
autorów, liczba cytowań w rankingu i raporty slotów (sekcja „Rankingi i raporty
slotów”). Status korekty i tabelę slotów na stronie pracy ustawisz na
zakładce „Rekord”. Opcja „Zgłoś nową publikację” jest na zakładce „Redakcja”, w sekcji
„Zgłaszanie publikacji”. Część ustawień to
pola wyboru „pokazuj / nie pokazuj”, a część pozwala wybrać, komu dany
element jest widoczny: **zawsze**, **tylko dla zalogowanych**, **tylko dla
zespołu** albo **nigdy**.

![Zakładka „Wygląd” rekordu uczelni: ustawienia widoczności elementów serwisu](../images/administrator/ogolna/02-strona-wizualna.png)

#### Szybsze przechodzenie między stronami (pobieranie z wyprzedzeniem) {#pobieranie-z-wyprzedzeniem}

Pole **„Przyspieszaj przechodzenie między stronami (pobieranie
z wyprzedzeniem)”** w sekcji „Logo i nawigacja” (zakładka „Wygląd”)
rekordu uczelni jest domyślnie
zaznaczone. Gdy odwiedzający zatrzyma kursor na linku do innej strony bazy
(autor, publikacja, jednostka, źródło, wydawca, rok) na ok. 0,2 s, przeglądarka
pobiera tę stronę zawczasu — po kliknięciu otwiera się ona niemal od razu.
Działa w przeglądarkach opartych na Chromium (Chrome, Edge, Opera); pozostałe
przeglądarki ignorują to ustawienie.

Z wyprzedzeniem pobierane są tylko publiczne strony przeglądania (adresy
`/bpp/…`), nigdy eksporty i pliki do pobrania (BibTeX, RIS, XLSX, PDF, CSV),
wydruki, raporty, wyszukiwarka, moduł redagowania ani logowanie i wylogowanie.
Pobranie z wyprzedzeniem nie oznacza też powiadomień jako przeczytanych.

Każde takie pobranie to dodatkowe zapytanie do serwera, także wtedy, gdy
odwiedzający ostatecznie nie kliknie linku. Jeżeli serwer jest słaby lub
mocno obciążony (strony ładują się wolno przy wielu odwiedzających naraz),
odznacz to pole.

#### Komunikat na stronie głównej {#komunikat-na-stronie-glownej}

W rekordzie uczelni (Redagowanie ➡ Struktura ➡ Uczelnia), w pierwszej
sekcji pod polem „Tytuł strony głównej”, jest pole **„Komunikat na stronie
głównej”**. Wpisany tam tekst pokazuje się na stronie głównej w wyróżnionej
ramce, pod tytułem i nazwą uczelni, wszystkim odwiedzającym — także
niezalogowanym. Przykład: „Baza jest na bieżąco uzupełniana. Dane
z lat poprzedzających 2026 r. nie są kompletne.”

Tekst można formatować (pogrubienie, odnośniki). Aby usunąć komunikat,
wyczyść pole i zapisz rekord uczelni — puste pole oznacza brak ramki.

Do dłuższych lub zmieniających się informacji służą
[aktualności](#aktualnosci-na-stronie-glownej) — pokazują się na liście
aktualności, od najnowszej. Komunikat zostaje na stałe na górze strony,
dopóki go nie usuniesz.

#### Aktualności na stronie głównej {#aktualnosci-na-stronie-glownej}

Aktualności to krótkie wpisy (artykuły) z datą, wyświetlane na stronie
głównej w sekcji **„Aktualności”**. Strona główna pokazuje **5 najnowszych**
opublikowanych wpisów, od najnowszego według pola „Opublikowany dnia”.
Każdy wpis ma też własną podstronę z pełną treścią (klik w tytuł).

**Komunikat czy aktualność?**

| | Komunikat na stronie głównej | Aktualności |
|---|---|---|
| Gdzie się ustawia | Redagowanie ➡ Struktura ➡ Uczelnia, pole „Komunikat na stronie głównej” | Redagowanie ➡ WWW ➡ Blog (albo przyciski na stronie głównej) |
| Jak wygląda | jedna wyróżniona ramka na samej górze strony głównej | lista wpisów z datą w sekcji „Aktualności” |
| Ile naraz | jeden tekst | wiele wpisów, na stronie głównej 5 najnowszych |
| Kto może zmieniać | grupa „struktura” (rekord uczelni) | grupa „web” |
| Do czego | stała, ważna informacja dla wszystkich, np. „Baza jest uzupełniana, dane sprzed 2026 r. nie są kompletne” | ogłoszenia z datą: nowe funkcje, terminy, przerwy techniczne, zmiany zasad |

**Kto może zarządzać aktualnościami.** Superużytkownik i osoby z grupą
uprawnień **„web”** (patrz [Grupy uprawnień](grupy-uprawnien.md); ta grupa
pozwala też edytować szablony stron i favicony, więc nadawaj ją rozważnie).
Takie osoby po zalogowaniu widzą na stronie głównej sekcję „Aktualności”
zawsze — także pustą, z napisem „Brak opublikowanych aktualności.” — oraz
dwa przyciski nad listą wpisów:

- **„Zarządzaj aktualnościami”** — otwiera listę wszystkich wpisów
  (w nowej karcie przeglądarki),
- **„Dodaj artykuł”** — otwiera od razu formularz nowego wpisu.

Ta sama lista jest dostępna w module redagowania: **Redagowanie ➡ WWW ➡
Blog**. Pozostali odwiedzający (także niezalogowani) widzą sekcję
„Aktualności” tylko wtedy, gdy jest w niej co najmniej jeden opublikowany
wpis.

##### Dodawanie wpisu

1. Kliknij „Dodaj artykuł” na stronie głównej (albo przycisk „Dodaj
   Artykuł” nad listą wpisów).
2. Wypełnij pola formularza:
    - **Tytuł** — tytuł wpisu, widoczny na liście aktualności.
    - **Treść artykułu** — treść wpisu. Pole przyjmuje **HTML**: akapity
      ujmij w `<p>…</p>`, pogrubienie to `<strong>…</strong>`, odnośnik
      `<a href="https://…">…</a>`. Zwykły tekst bez znaczników też się
      wyświetli, ale bez podziału na akapity.
    - **Stan** — **szkic** albo **opublikowany**. Nowy wpis ma domyślnie
      stan **szkic**, czyli **nie jest widoczny** na stronie głównej. Żeby
      się pokazał, wybierz „opublikowany”.
    - **Opublikowany dnia** — data i godzina wpisu (domyślnie: teraz).
      Wyświetla się przy wpisie i decyduje o kolejności na liście. Data
      **nie wstrzymuje** publikacji — opublikowany wpis z datą
      w przyszłości widać od razu.
    - **Slug** — fragment adresu podstrony wpisu. Wypełnia się sam podczas
      wpisywania tytułu; musi być niepowtarzalny (jeśli taki adres już
      istnieje, formularz pokaże błąd — dopisz np. rok).
    - **Strony** — w instalacji z jedną uczelnią **zostaw puste** (wpis
      jest wtedy widoczny wszędzie). W instalacji obsługującej kilka
      uczelni pod różnymi adresami zaznacz serwis, na którym wpis ma się
      pokazać.
3. Kliknij **„Zapisz”**. Zmiana jest widoczna na stronie głównej od razu.

**Skrót na stronie głównej.** Na liście aktualności wpis jest pokazywany
w skrócie — domyślnie dwa pierwsze akapity (bloki tekstu oddzielone pustą
linią). Możesz sam wskazać, gdzie kończy się skrót: wstaw w treści,
**w osobnej linii**, znacznik

```html
<!-- tutaj -->
```

Tekst przed znacznikiem trafi na stronę główną, a pod wpisem pojawi się
odnośnik „Czytaj więcej” prowadzący do pełnej treści. (Podpowiedź pod
polem „Treść artykułu” mówi o tym samym, po angielsku: „Use the split
marker…”.)

##### Wersja angielska wpisu {#aktualnosci-wersja-angielska}

Na [angielskiej wersji strony](#wersja-angielska) wpisy pokazują się według
dwóch pól formularza i sekcji **„Tłumaczenia artykułu”** pod nimi:

- **Język** — język tytułu i treści wpisanych w formularzu (domyślnie
  polski).
- **Pokazuj w innych językach, gdy brak tłumaczenia** (domyślnie
  zaznaczone) — gdy wpis nie ma tłumaczenia na język strony, pokaż tekst
  oryginalny. Odznacz, jeśli wpis ma się pokazywać **tylko** w swoim języku.
- **Tłumaczenia artykułu** (przycisk dodawania pod sekcją) — język,
  tytuł, **własny slug** (adres wpisu w tym języku, np. `new-website`)
  i treść. Znacznik skrótu `<!-- tutaj -->` działa tak samo.

| Ustawienie | Wersja polska strony | Wersja angielska strony |
|---|---|---|
| Język polski, pole zaznaczone, bez tłumaczenia (domyślnie) | po polsku | po polsku |
| Język polski + tłumaczenie angielskie | po polsku | po angielsku, pod angielskim adresem |
| Język polski, pole odznaczone, bez tłumaczenia | po polsku | brak wpisu |
| Język angielski, pole odznaczone | brak wpisu | po angielsku |

Adres wpisu w innym języku niż wyświetlany przekierowuje na adres w języku
strony (np. polski slug w wersji angielskiej → angielski slug), więc link
skopiowany z jednej wersji działa w drugiej. Slug tłumaczenia nie może
powtarzać sluga innego wpisu.

##### Edycja wpisu

- Na liście wpisów (przycisk „Zarządzaj aktualnościami” albo
  Redagowanie ➡ WWW ➡ Blog) kliknij tytuł wpisu, popraw pola i kliknij
  „Zapisz”.
- Albo otwórz wpis na stronie (klik w tytuł na stronie głównej) i kliknij
  **„Edytuj artykuł”** pod tytułem — widoczne dla grupy „web”.

Lista wpisów ma kolumny „Tytuł”, „Stan”, „Utworzono” i „Opublikowany
dnia”, wyszukiwarkę (po tytule i treści) oraz filtr po stanie. Przycisk
„Historia” w formularzu wpisu pokazuje jego wcześniejsze wersje.

##### Ukrywanie i usuwanie wpisu

- **Ukrycie bez usuwania** — otwórz wpis, zmień „Stan” na **szkic**
  i zapisz. Wpis znika z listy aktualności na stronie głównej, ale zostaje
  w module redagowania i można go później ponownie opublikować.
  Uwaga: podstrona wpisu-szkicu nadal otwiera się pod swoim bezpośrednim
  adresem (np. zapamiętanym w zakładkach) — jeśli treść ma zniknąć
  całkowicie, usuń wpis.
- **Usunięcie** — otwórz wpis, kliknij **„Usuń”** na dole formularza
  i potwierdź. Kilka wpisów naraz: na liście zaznacz je, z listy akcji
  wybierz „Usuń wybrane(-nych) Artykuły” i kliknij „Wykonaj”.

#### Ukrywanie lub wyświetlanie formularzy wyszukiwania

Gdy stworzysz formularz wyszukiwania w opcji Wyszukaj, możesz go zapisać. W ten
sposób formularz będzie dostępny w późniejszym czasie. Podczas zapisywania formularza
(opcja ta dostępna jest jedynie dla zalogowanych użytkowników) masz możliwość
określenia, czy chcesz, aby ten formularz widoczny był również dla innych
osób.

Jeżeli chcesz później schować lub pokazać takie formularze, skorzystaj z opcji
Redagowanie ➡ Administracja ➡ Formularze wyszukiwania. Kliknij nazwę takiego
formularza, następnie zaznacz lub odznacz opcję „Publiczny” i zapisz rekord.

#### Układ podstrony autora (profil autora) {#układ-podstrony-autora-profil-autora}

W rekordzie uczelni (Redagowanie ➡ Struktura ➡ Uczelnia, edycja rekordu) znajduje
się zakładka **„Profil”** z sekcją **„Profil autora (podstrona)"**. Zawiera ona **kafelkowy
edytor układu** publicznych podstron autorów (patrz
[opis strony autora w instrukcji użytkownika](../uzytkownik/przegladanie-i-wyszukiwanie.md#strona-autora)).
Ustawienie jest **globalne dla całej uczelni** — obowiązuje na podstronach
wszystkich autorów.

Podstrona autora to ciąg **pasów**: sekcja na całą szerokość albo kilka
sekcji obok siebie. Edytor to jedna lista kafelków w kolejności, w jakiej
sekcje pojawią się na stronie:

1. **przeciągnij** kafelek uchwytem ⠿ (ang. *drag and drop*), aby zmienić
   kolejność,
2. **odznacz pole wyboru** przy nazwie sekcji, aby ją ukryć,
3. przy każdym kafelku wybierz **szerokość**: „⅓ — obok sąsiadów”,
   „½ — obok sąsiada”, „⅔ — obok sąsiada” albo „cała szerokość” — **kolejne
   sekcje węższe od całej stają obok siebie, dopóki mieszczą się w pasie**
   (np. „½” + „½”, „⅓” + „⅔”, „⅔” + „⅓” albo „⅓” + „⅓” + „⅓”); sekcja, która
   już się nie mieści, zaczyna następny pas, a sekcja „cała szerokość”
   zajmuje własny pas. Na telefonie i wąskich ekranach każda sekcja zajmuje
   całą szerokość, jedna pod drugą,
4. dla sekcji listowych ustaw **limit** liczby pozycji (5, 10, 20, 30 lub 50;
   domyślnie listy prac mają 5 pozycji, współautorzy — 10).

Na koniec zapisz rekord uczelni.

![Kafelkowy edytor układu podstrony autora w sekcji „Profil autora (podstrona)”](../images/administrator/ogolna/03-profil-autora-kafelki.png)

Strona sama dba o to, by nie powstawały puste miejsca:

- sekcja bez danych (np. autor bez zdjęcia i biogramu, bez cytowań) **nie
  pokazuje się**, a sekcje, które zostały przez to w niepełnym pasie,
  rozciągają się proporcjonalnie na cały pas (samotna „½” albo „⅔” zajmuje
  cały pas, dwie „⅓” — po połowie),
- **wykresy w latach** są wyjątkiem: domyślnie zajmują cały pas (trzy obok
  siebie), ale gdy tuż przed nimi został niepełny pas (np. samotna sekcja
  „½” albo „⅓”), zajmują wolne miejsce obok (w połówce lub węższej części —
  jeden pod drugim, w niższej wersji),
- **wykresy w latach** pokazują się dopiero autorom z co najmniej 10 pracami
  z co najmniej 3 różnych lat; przy mniejszym dorobku sekcja znika jak każda
  pusta sekcja, a afiliacja dobiera sobie w parę następną sekcję „½”. Karta
  afiliacji, która została na cały pas, układa swoją treść w kolumny.

!!! tip
    **Pusty układ oznacza układ domyślny** — system pokaże rozsądny,
    wbudowany zestaw sekcji: podsumowanie dorobku, zdjęcie z biogramem obok
    afiliacji i identyfikatorów, wykresy, statystyki obok współautorów,
    osiągnięcia z RAD-on, wyszukiwarkę prac, raport obok eksportu i listy
    prac parami. Nie trzeba niczego konfigurować, jeśli taki układ wystarcza.

Dostępne sekcje to m.in.: podsumowanie dorobku, zdjęcie i biogram,
afiliacja i identyfikatory, wykresy w latach, statystyki wg charakteru
formalnego, najczęstsi współautorzy, cytowania, metryki ewaluacyjne,
osiągnięcia (RAD-on), wyszukiwarka prac, raport autora, eksport publikacji,
najlepsze prace (wg punktacji oraz wg Impact Factor), najnowsze artykuły,
najnowsze książki i rozdziały, ostatnio edytowane, a także domyślnie
wyłączone: udział dyscyplin, najczęstsze źródła, punkty/sloty w latach
i wyróżnione publikacje.

!!! note "Instalacja z kilkoma uczelniami: profil pokazuje pełny dorobek"
    Gdy w jednej instalacji BPP działa kilka uczelni (każda pod własnym
    adresem), część stron publicznych — m.in. przeglądanie, OAI-PMH i API —
    pokazuje tylko prace przypisane do uczelni, pod której
    adresem się je ogląda. **Podstrona autora i eksport jego publikacji
    (BibTeX, RIS) są celowym wyjątkiem:** pokazują **pełny dorobek autora**,
    także prace afiliowane wyłącznie w innej uczelni tej samej instalacji.

    Powód: podstrona autora opisuje osobę, a nie uczelnię — autor
    pracujący w dwóch uczelniach (albo zmieniający miejsce pracy) ma
    widzieć i eksportować cały swój dorobek pod jednym adresem, a liczby
    w podsumowaniu, wykresach i eksporcie są spójne niezależnie od tego,
    przez którą uczelnię wszedł oglądający.

    Prace o statusach korekty ukrytych przez uczelnię nadal nie są
    pokazywane (ani na podstronie, ani w eksporcie). W instalacji z jedną
    uczelnią ta uwaga nie ma znaczenia.

#### Ukrywanie historii zatrudnienia, metryk i raportu za 4 lata {#ukrywanie-elementow-podstrony-autora}

W tej samej sekcji **„Profil autora (podstrona)”** są trzy ustawienia
widoczności. Każde z nich pozwala wybrać, komu dany element jest widoczny:
**zawsze**, **tylko dla zalogowanych** (każdy zalogowany użytkownik),
**tylko dla zespołu** (konta z dostępem do panelu redagowania) albo
**nigdy**. Domyślnie wszystkie mają wartość **zawsze**, czyli podstrona
wygląda tak jak dotychczas.

- **„Pokazuj historię zatrudnienia na podstronie autora”** — sekcja
  „Historia zatrudnienia” w karcie afiliacji (jednostki z latami pracy
  i funkcją). Ustawienie nie ukrywa pola „Aktualna jednostka”.
- **„Pokazuj metryki ewaluacyjne na podstronie autora”** — sekcja
  „Metryki ewaluacyjne” z przyciskami „Metryka dla …”. Nawet przy
  ustawieniu **zawsze** widzą ją wyłącznie osoby z uprawnieniami do
  ewaluacji oraz sam autor na własnej stronie — to ustawienie może ją tylko
  dodatkowo ukryć (np. **nigdy**, gdy dane z poprzednich lat są niepełne
  i metryki dawałyby fałszywy obraz dorobku; **tylko dla zespołu** ukryje
  je przed autorami). Metryki nadal są dostępne w menu **ewaluacja →
  metryki ewaluacyjne**.
- **„Pokazuj przycisk „Raport za ostatnie 4 lata” na podstronie
  autora”** — tylko ten jeden przycisk w sekcji „Raport autora”. Przyciski
  „Raport za rok …” i „Raport szczegółowy…” zostają. Całą sekcję „Raport
  autora” ukryjesz, odznaczając ją w edytorze układu.

!!! note "Jedno miejsce zatrudnienia — bez sekcji „Historia zatrudnienia”"
    Gdy autor ma tylko jedno miejsce zatrudnienia i jest nim jego aktualna
    jednostka, sekcja „Historia zatrudnienia” się nie pokazuje — jednostkę
    widać w polu „Aktualna jednostka” tuż nad nią. Sekcja pojawia się, gdy
    miejsc zatrudnienia jest co najmniej dwa (albo gdy jedyne miejsce
    w historii to inna jednostka niż aktualna).

W tej samej sekcji ustawisz **kolejność i widoczność identyfikatorów** (ORCID, PBN, Web
of Science, Scopus, Google Scholar, portal uczelni…) na stronie autora —
patrz [Kolejność i widoczność identyfikatorów na stronie autora](../redaktor/uczelnia.md#kolejnosc-identyfikatorow).
Nazwę linku do profilu w portalu uczelni (np. „Portal Pracowników”) zmienia
się w słowniku **„Typy identyfikatorów autorów”** (Dane systemowe) — to nazwa
typu „Profil w portalu uczelni”.

#### Wersja angielska strony (przełącznik języka) {#wersja-angielska}

Publiczna część serwisu ma wersję angielską. Przełącznik to przycisk na
pasku górnym, obok przełącznika jasnego/ciemnego trybu (w menu na telefonie
— w tym samym miejscu). Domyślnie to **flaga z kodem języka pod nią**: na
stronie polskiej flaga brytyjska i „EN”, na angielskiej — polska i „PL”;
kliknięcie przełącza na ten język. Wybór zapamiętuje przeglądarka
odwiedzającego (na rok), a po przełączeniu wraca on na tę samą stronę. Bez
wyboru strona jest po polsku, także dla przeglądarek ustawionych na
angielski. Przełącznik jest zawsze widoczny i nie wymaga konfiguracji.
Wygląd przycisku (m.in. sam kod w ramce, globus z kodem, „PL | EN”, nazwa
języka słownie, lista rozwijana) i flagę języka angielskiego (brytyjska,
amerykańska albo pół na pół) można zmienić w konfiguratorze wyglądu — patrz
[Przełącznik języka](konfigurator-wygladu.md#przelacznik-jezyka).

W wersji angielskiej nazwa systemu to **Bibliography of Staff Publications
(BPP)**. Po angielsku są: menu górne i stopka, okno szybkiego wyszukiwania
i jego wyniki, pasek zgody na ciasteczka, strona główna z poradami, strony
i indeksy autorów, jednostek, źródeł i wydawców (także wykresy „w latach”),
strona publikacji, przeglądanie według lat, wyszukiwarka precyzyjna (nazwy
pól i operatory, wyniki), ranking autorów, strona raportów i formularze
raportów, strony błędów, panel i strona ułatwień dostępu, strona licencji
(same teksty licencji zostają w oryginale), strona **/mcp** (podłączanie asystenta AI) i ekran zgody przy
logowaniu asystenta.

Po zalogowaniu (poza panelem redagowania) po angielsku są też: menu górne
z narzędziami (ewaluacja, integracje, redagowanie, konto), profil
użytkownika, zmiana hasła, raporty slotów, zgłaszanie publikacji, liczba N,
kolejka eksportu do PBN, wydruk oświadczeń, rozbieżności, importy list
i dyscyplin, deduplikator źródeł i publikacji. Duże narzędzia redakcyjne
(komparatory PBN, deduplikator autorów, metryki i optymalizacja ewaluacji,
importy pracowników, publikacji, POLON i punktacji źródeł) mają po angielsku
menu, okruszki (ścieżkę nad treścią strony) i podpowiedzi w polach
wyszukiwania, a ich treść jest na razie po polsku. Liczba N nazywa się po
angielsku **„N number”** (jak w angielskich materiałach o ewaluacji).

##### Angielskie nazwy jednostek, uczelni i słowników {#nazwy-angielskie}

Nazwy z bazy można podać po angielsku. W formularzu w panelu druga zakładka
to **„EN”** z polem „Nazwa angielska” (a gdzie słownik ma skrót — także
„Skrót angielski”). Formularz bez zakładek dostaje dwie: „Ogólne” i „EN”.
Zakładkę mają:

- **Struktura → Uczelnia** — poza nazwą angielską także:
  - **„Nazwa angielska w dopełniaczu”** — do nagłówka strony głównej
    i podpisu logo, np. „Medical Institute's”. Puste pole = forma
    utworzona z nazwy angielskiej (dopisane „'s”, a po końcowym „s” sam
    apostrof);
  - **„Tytuł strony głównej po angielsku”** i **„Komunikat na stronie
    głównej po angielsku”** — puste pole = tekst polski;
- **Wydziały** i **Jednostki** (jednostka ma też **„Opis po angielsku”**,
  widoczny na jej stronie; puste pole = opis polski);
- słowniki w **Dane systemowe**: Charaktery formalne, Typy MNiSW, Języki,
  Tytuły, Funkcje w jednostce, Typy odpowiedzialności, Dyscypliny naukowe,
  Rodzaje jednostek oraz słowniki Open Access (tryby dostępu wydawnictw
  ciągłych i zwartych, czasy udostępnienia, licencje, wersje tekstu).

Puste pole = na stronie angielskiej pokazuje się nazwa polska. Panel
redagowania zawsze pokazuje nazwy polskie. W wyszukiwarce precyzyjnej
wartości słowników na listach wyboru też są po angielsku; zapisane wcześniej
zapytania działają w obu wersjach.

Przy aktualizacji systemu migracja uzupełnia angielskie nazwy (i skróty)
słowników systemowych: charakterów formalnych, typów MNiSW, typów
odpowiedzialności, funkcji w jednostce, słowników Open Access, rodzajów
jednostek, dyscyplin (oficjalne nazwy angielskie wg kodu), języków (wg kodu
BCP 47) i typowych tytułów. Wypełnia **tylko puste pola** — niczego, co
wpisano w panelu, nie zmienia. Pozycje dodane przez uczelnię (np. własne
tytuły w rodzaju „dr hab. inż. arch.”) zostają puste — na stronie angielskiej
widać dla nich nazwę polską; tłumaczenie można dopisać w zakładce „EN”.

**Tytuł naukowy przy nazwisku.** W zakładce „EN” tytułu są dwa pola:
**„Skrót EN przed nazwiskiem”** (np. „Prof.”) i **„Skrót EN po nazwisku”**
(np. „PhD, DSc”). Na stronie angielskiej autor wygląda wtedy tak:
„Prof. Jan Kowalski, PhD, DSc” (puste pole jest pomijane). Gdy oba pola
są puste, po imieniu i nazwisku stoi polski skrót: „Jan Kowalski, dr hab.
inż. arch.”. Migracja wpisuje: „PhD” dla doktorów (także „dr n. …”),
„PhD, DSc” dla doktorów habilitowanych, „Prof.” przed i „PhD, DSc” po dla
„prof. dr hab.”, „Prof.” dla profesora, „MSc”, „MSc Eng.”, „MSN”, „MD”,
„DDS”, „DVM” dla magistrów i lekarzy. Strona polska (i opisy
bibliograficzne) bez zmian: „Kowalski Jan, prof. dr hab.”.

Czego przełącznik **nie** zmienia:

- **panelu redagowania** — zostaje po polsku, także gdy ktoś wybrał
  angielski na stronie publicznej;
- **pozostałych danych z bazy** — tytuły prac, nazwy źródeł i wydawców,
  nazwiska i aktualności na stronie głównej pokazują się tak, jak je
  wpisano. Wyjątek: na stronie publikacji w wersji angielskiej
  angielskie streszczenie wyświetla się jako pierwsze;
- treści raportów zdefiniowanych w panelu (nagłówki i opisy wpisane przy
  raporcie) — pokazują się tak, jak je wpisano.

Nazwy struktury („jednostka”, „wydział”, „uczelnia”) ustawione w słowniku
rzeczowników wersja angielska zastępuje angielskimi odpowiednikami
(np. *unit*, *faculty*, *department* dla „katedra” i „zakład”); nazwy spoza
tej listy pokazuje bez zmian.

#### Tłumaczenia z panelu {#tlumaczenia-z-panelu}

Gdy na stronie angielskiej jakiś napis interfejsu jest nieprzetłumaczony
(widać polski tekst) albo przetłumaczony źle, można wpisać własne
tłumaczenie bez czekania na aktualizację systemu: **WWW → Tłumaczenia (wersja
angielska)** (`/admin/bpp/tlumaczenie/`).

- **Dodaj tłumaczenie**: w polu „Tekst źródłowy (po polsku)” wpisz napis
  dokładnie tak, jak występuje w programie — podpowiedzi pokazują znane
  napisy razem z ich obecnym tłumaczeniem. W „Tłumaczenie angielskie”
  wpisz swoją wersję. Napisy z liczbą (np. „%(liczba)s prac”) mają też
  pole na formę mnogą.
- Zmienne w nawiasach, np. `%(rok)s`, muszą zostać w tłumaczeniu — w ich
  miejsce program wstawia wartości. Znaczniki HTML można zostawić tylko
  te, które są w tekście źródłowym; innych system nie przyjmie.
- **Teksty bez tłumaczenia angielskiego** (przycisk nad listą) pokazuje
  napisy, które nie mają jeszcze tłumaczenia; przy każdym jest przycisk
  „Dodaj tłumaczenie” z wypełnionym tekstem źródłowym. Opcja „pokaż także
  przetłumaczone” pozwala poprawić istniejące tłumaczenie.
- Tłumaczenie z panelu ma pierwszeństwo przed wbudowanym. Odznaczenie
  „Aktywne” (albo akcja „Wyłącz zaznaczone tłumaczenia”) przywraca
  tłumaczenie wbudowane. Zmianę widać na stronie po kilku sekundach.

Ograniczenia:

- Działa tylko dla **napisów interfejsu** przygotowanych do tłumaczenia
  (menu, przyciski, nagłówki, komunikaty). **Nie obejmuje danych z bazy**:
  tytułów prac, nazw jednostek, źródeł czy wydawców — angielskie nazwy
  słowników wpisuje się w ich zakładkach „EN”.
- Napisy w skryptach przeglądarki, które pojawiają się od razu przy
  wczytaniu strony, mogą jeszcze pokazać tłumaczenie wbudowane; napisy
  pokazywane później (po kliknięciu, w oknach) biorą tłumaczenie z panelu.

Tłumaczenia może wpisywać administrator oraz użytkownicy z grupą
„web” (ta sama, która zarządza stroną WWW: blogiem, szablonami, favicon).

#### Google Search Console {#google-search-console}

Google Search Console pokazuje, jak Google widzi stronę BPP, i przyjmuje mapę
strony. Żeby potwierdzić, że strona należy do uczelni:

1. W Search Console dodaj usługę typu „Prefiks adresu URL” z adresem BPP
   i wybierz metodę weryfikacji „Plik HTML”.
2. Skopiuj nazwę pliku, np. `google1234567890abcdef.html`. Pliku nie trzeba
   pobierać ani nigdzie wgrywać.
3. W module redagowania otwórz rekord uczelni, w sekcji „Integracje Google”
   wklej ją w pole „Kod weryfikacyjny Google Search Console” i zapisz.
4. W Search Console naciśnij „Weryfikuj”, a potem w „Mapy witryn” prześlij
   `sitemap.xml`.

Jeżeli kod jest już ustawiony na serwerze (zmienna
`DJANGO_BPP_GOOGLE_VERIFICATION_CODE`), pole może zostać puste. Gdy podano oba
kody, działają oba. Kodu nie usuwaj po weryfikacji, bo Google sprawdza go co
jakiś czas.

## Ukrywanie nieużywanych pozycji słowników

!!! question "Mam 46 języków na liście, a używam trzech. Co zrobić?"

    Wejdź w **Dane systemowe → Języki**, nie zaznaczaj żadnego wiersza,
    z listy akcji wybierz **„Ukryj wszystkie nieużywane (bez
    zaznaczania)…”**, obejrzyj podgląd i kliknij „Tak, ukryj”. Na listach
    wyboru zostaną języki, których używasz. Rekordy się nie zmienią,
    a operację można cofnąć. Akcja nie robi wyjątków dla pozycji takich
    jak „inny” czy „brak danych”: nieużywane też zostaną ukryte. Jeśli chcesz
    je zachować, pokaż je potem akcją „Pokaż zaznaczone”.

Słowniki takie jak **Języki**, **Charaktery formalne**, **Typy MNiSW**
i **Charakter PBN** (menu „Dane systemowe”) mają często setki
pozycji, z których uczelnia używa kilkunastu — reszta tylko wydłuża listy
wyboru przy wprowadzaniu rekordów.

Na liście każdego z tych słowników jest filtr **„używane w rekordach”**
(wartości „używane” / „nieużywane”). Pozycja jest „używana”, gdy wskazuje
na nią cokolwiek w bazie: publikacja (także przez pole „Język
alternatywny” czy „Język oryginalny”), patent, praca dyplomowa, rekord
w koszu, konfiguracja itp. Podrzędne pozycje w drzewie charakterów
formalnych nie czynią nadrzędnej „używaną”.

Te same informacje widać od razu w kolumnie **„Używane”** (można po niej
sortować). Słownik języków ma dodatkowo kolumnę **„Liczba publikacji”** —
ile wydawnictw ciągłych, zwartych, prac doktorskich i habilitacyjnych
wskazuje na język polem „Język”, „Język alternatywny” lub „Język
oryginalny” (także rekordy w koszu). Kliknij nagłówek, żeby posortować
języki od najczęściej albo najrzadziej używanych. Język może mieć
0 publikacji i nadal być „używany” — np. jako język źródła, streszczenia
albo dodatkowego tytułu.

Na tych listach są cztery akcje:

- **„Ukryj wszystkie nieużywane (bez zaznaczania)…”** — najprostsza droga:
  wybierz ją z listy akcji i kliknij „Wykonaj”, nie zaznaczając żadnego
  wiersza. System pokaże **podgląd**: listę pozycji, które zostaną ukryte
  (żaden rekord na nie nie wskazuje), oraz tych, które pozostaną widoczne,
  bo są używane. Nic się nie zmienia, dopóki nie klikniesz „Tak, ukryj”.
  Zatwierdzenie dotyczy dokładnie listy z podglądu: pozycja dodana do
  słownika w międzyczasie nie zostanie ukryta, a pozycja, która po
  wyświetleniu podglądu zaczęła być używana, zostanie pominięta (komunikat
  poda, ile takich było).
- **„Ukryj nieużywane spośród zaznaczonych…”** — to samo, ale tylko dla
  zaznaczonych wierszy; także z podglądem i potwierdzeniem. Można
  bezpiecznie zaznaczyć całą listę — używane pozycje zostaną pominięte.
- **„Ukryj zaznaczone”** — chowa wszystkie zaznaczone, także używane (bez
  podglądu). Jeśli wśród nich są używane, komunikat to zaznaczy.
- **„Pokaż zaznaczone”** — z powrotem pokazuje zaznaczone pozycje na
  listach wyboru. Tak cofa się każde ukrycie: wybierz filtr „Widoczny:
  Nie” (języki) albo „Ukryj na listach wyboru: Tak” (pozostałe słowniki),
  zaznacz pozycje i uruchom tę akcję.

Ukrycie odznacza „Widoczny” (języki) albo zaznacza „Ukryj na listach
wyboru” (pozostałe słowniki). Ukryta pozycja znika z list wyboru przy
wprowadzaniu i redagowaniu rekordów, ale zostaje w bazie i **nie psuje
istniejących rekordów**: rekord, który już ma ukryty język (albo ukryty typ
MNiSW), nadal pokazuje go w formularzu i daje się zapisać bez zmiany tej
wartości. Ukryta pozycja jest wtedy na liście wyboru tylko w tym jednym
rekordzie; innej ukrytej pozycji wybrać się w nim nie da. Dotyczy to pól
„Język”, „Język alternatywny”, „Język oryginalny”, „Typ MNiSW/MEiN”
i „Charakter formalny” w wydawnictwach ciągłych i zwartych, pracach
doktorskich i habilitacyjnych, a także języka streszczenia, dodatkowego
tytułu i języka źródła.

Każda zmiana trafia do „Historii” pozycji (przycisk „Historia”
w formularzu słownika) z wpisem „Ukryto nieużywaną pozycję słownika (akcja
masowa)”, „Ukryto pozycję słownika (akcja masowa)” albo „Pokazano pozycję
słownika (akcja masowa)” — z nazwą użytkownika i datą. Słowniki nie mają
zapisywanych wersji, więc pomyłkę cofa się akcją „Pokaż zaznaczone”, nie
przyciskiem przywracania. Akcje wymagają uprawnienia do edycji danego
słownika.

Administrator serwera może ukryć nieużywane języki także z wiersza poleceń:
`manage.py ukryj_nieuzywane_jezyki` (z `--dry-run` tylko wypisuje, co
zostałoby ukryte). Polecenie stosuje tę samą definicję „nieużywanego”
języka co akcja w panelu.

## Kody języków a pobieranie danych z CrossRef {#kody-jezykow-crossref}

Gdy BPP pobiera opis publikacji z CrossRef (importer publikacji), język pracy przychodzi jako kod dwuliterowy
(ISO 639-1), np. `en`, `de`, `uk`. BPP szuka go w słowniku **Dane systemowe
→ Języki** kolejno w:

1. polu **„Skrót nazwy języka wg API CrossRef”** — dowolny poprawny kod
   języka małymi literami, np. `de` (dawniej dało się tu wybrać tylko `en`,
   `es` albo `pl`). Kod musi być unikalny w słowniku;
2. polu **„Kod języka wg BCP 47”** — np. `pl`, `en`, `en-GB`. Region jest
   pomijany, więc `en-GB` pasuje do `en`;
3. języku PBN powiązanym z językiem BPP (kolumna „Pbn uid”) — jego kodzie
   dwu- lub trzyliterowym. Dzięki temu język dociągnięty z PBN działa od
   razu, zanim ktokolwiek uzupełni mu kody.

Języki **widoczne mają pierwszeństwo** przed ukrytymi, niezależnie od pola.
Jeśli kod pasuje wyłącznie do języka ukrytego, system wybiera ten język
w nowym rekordzie i uprzedza, że był ukryty — w importerze publikacji pod
polem „Język” w kroku „Klasyfikacja”. **Zapisanie rekordu w tym języku z powrotem pokazuje
go na listach wyboru** (język jest od tej chwili używany), z wpisem
w „Historii” języka. Samo otwarcie formularza niczego nie zmienia; jeśli
źródło się myli, wybierz inny język — ukryty pozostanie ukryty.

Jeśli ukryte języki mają pozostawać ukryte także wtedy, wyłącz w danych
uczelni (**Struktura → Uczelnia**, zakładka **„Redakcja”**, sekcja **„Opcje edycji”**) pole
**„Ustawiaj status „widoczny” językom ukrytym, gdy tworzony jest rekord
z nimi”** (domyślnie włączone). Rekord dostanie wtedy język ze źródła,
a sam język nie wróci na listy wyboru.

### Skąd biorą się kody

Języki założone w BPP na podstawie PBN mają skrót trzyliterowy (ISO 639-2,
np. `ukr`, `ces`) i taki sam kod trafił automatycznie do pola „Kod języka
wg BCP 47”. Przy aktualizacji BPP kody zostały uzupełnione jednorazowo;
to samo można w każdej chwili powtórzyć akcją **„Uzupełnij kody CrossRef
z PBN (bez zaznaczania)…”** na liście języków — np. po dociągnięciu nowych
języków z PBN. Akcja najpierw pokazuje **podgląd** (język, stary → nowy
kod), a zapisuje dopiero po kliknięciu „Tak, uzupełnij kody”. Zasady:

- kod dwuliterowy pochodzi z powiązanego języka PBN, a gdy go brak —
  z polskiej nazwy języka („węgierski” → `hu`);
- **„Kod języka wg BCP 47”** jest zmieniany tylko wtedy, gdy jest pusty
  albo trzyliterowy i taki sam jak skrót języka (czyli wpisał go automat).
  Kodów wpisanych ręcznie (np. `pt-BR`) akcja nie rusza;
- **„Skrót nazwy języka wg API CrossRef”** jest wypełniany tylko, gdy jest
  pusty. Jeżeli ten sam kod pasuje do kilku języków (np. dwa wpisy
  „czeski”), dostaje go jedyny używany w publikacjach, a gdy to nie
  rozstrzyga — jedyny widoczny. Gdy nadal nie wiadomo, skrót nie jest
  nadawany nikomu (podgląd wymienia takie języki w sekcji o kolizjach),
  a dopasowanie idzie po kodzie BCP 47;
- każda zmiana trafia do „Historii” języka.

Zmiana kodu BCP 47 z trzyliterowego na dwuliterowy (np. `ukr` → `uk`) jest
widoczna także poza importem: ten kod trafia do atrybutu `lang` przy
tytułach obcojęzycznych na stronach publicznych oraz do `xml:lang`
w eksporcie CERIF/OpenAIRE. Kod dwuliterowy jest tam poprawną (zalecaną
przez BCP 47) postacią.

Filtr **„dwuliterowy kod dla CrossRef: jest / brak”** na liście języków
pokazuje, których języków nie da się dopasować do CrossRef. Wiele języków
nie ma kodu dwuliterowego w ogóle (ISO 639-1 obejmuje ok. 180 języków) —
dla nich „brak” jest stanem poprawnym; filtr warto łączyć z filtrem
„używane w rekordach”.

## Sposób kalkulacji dyscyplin

1.  Dyscyplina i subdyscyplina naukowa przypisana autorowi na dany rok zawiera się w rekordzie `Autor_Dyscyplina`.
2.  Dyscyplina naukowa którą autor deklaruje dla danej publikacji jest określana przez bibliotekarza
    każdorazowo dla powiązania autora do rekordu.
3.  Zachowanie systemu podczas zmiany przypisań dyscyplin na dany rok opisuje niniejsza instrukcja
    w części [Zachowanie procedur utrzymujących integrację danych (triggerów) dla przypisań autora do dyscypliny](#zachowanie-procedur-utrzymujących-integrację-danych-triggerów-dla-przypisań-autora-do-dyscypliny).
4.  Od wersji oprogramowania `1.0.30-dev3` system nie domniemuje automatycznie dyscypliny
    dla danego przypisania autora do rekordu w przypadku braku takiej informacji. Innymi słowy,
    **pole "Dyscyplina" przy powiązaniu autora z rekordem musi być wypełnione**. Jeżeli jest puste,
    system nie bierze takiego autora pod uwagę przy kalkulacji dyscypliny. Zatem:
5.  Dyscyplina dla danego autora przy przypisaniu do rekordu istniejącego musi być explicte wpisana.
6.  Dyscyplina naukowa dla nowych rekordów: system podczas wpisywania nowego rekordu, po wybraniu
    imienia i nazwiska autora przy powiązaniu autora do rekordu będzie starał się podpowiedzieć dyscyplinę
    dla danego roku - w sytuacji, gdy autor ma wpisaną jedną.
7.  W sytuacji gdy autor ma wpisane dwie dyscypliny dla danego roku, system nie podpowiada dyscypliny,
    pozostawiając to do decyzji bibliotekarza.

## Zachowanie procedur utrzymujących integrację danych (triggerów) dla przypisań autora do dyscypliny

### Założenia

1.  przypisanie autora do dyscypliny (rekord `Autor_Dyscyplina`) na dany rok musi mieć główną dyscyplinę;
2.  pole subdyscyplina może być puste,
3.  procenty udziału dyscypliny i subdyscypliny, zsumowane, nie mogą przekroczyć 100%

### Zachowanie

1.  **dopisanie dyscypliny** (utworzenie rekordu `Autor_Dyscyplina`) na dany rok **nie powoduje** żadnych
    zmian w rekordach powiązanych; jeżeli autor miał jakieś przypisania do rekordów, pole "Dyscyplina"
    pozostaje w nich puste tzn ma nadal

    Rekordy te można będzie za pomocą zapytania bazodanowego przypisać do zadanych dyscyplin,
    jeżeli taka jest wola i decyzja redaktora / osób odpowiedzialnych za merytoryczną zawartość bazy
    danych.

2.  **zmiana dyscypliny lub subdyscypliny** na **inną** powoduje zmianę dyscypliny przypisanej dla
    powiązań autor + rekord dla danego roku, dla danego autora - we wszystkich rekordach, które
    mają „starą” dyscyplinę lub subdyscyplinę - na nową

3.  **zmiana subdyscypliny** na **pustą** powoduje zmianę dyscypliny przypisanej dla
    powiązań autor + rekord dla danego roku, dla danego autora - we wszystkich rekordach, które
    mają „starą” subdyscyplinę - na pustą.

4.  **usunięcie przypisania** autora do dyscypliny (rekord `Autor_Dyscyplina`) powoduje ustawienie
    wartości pustej (`NULL`) dla danego roku, dla danego autora - we wszystkich rekordach, do
    których przypisany jest dany autor.

## Pola "... ogólny" ("typ ogólny", "charakter ogólny" itp)

W kilku miejscach systemu możemy natknąć się na pola nazwane w sposób
"... ogólny", "... dla eksportu", "... dla slotów" itp.

Przykładowo,
charakter formalny dla rekordów (Redagowanie➡Dane systemowe➡Charaktery formalne)
ma takie pola w chwili pisania tej dokumentacji:

- charakter PBN
- charakter dla slotów
- rodzaj dla PBN
- nazwa w PRIMO

Podobnie typ odpowiedzialności autora, czyli rekord określający czy osoba
przypisana do rekordu jest jego autorem czy np. redaktorem bądź tłumaczem
(Redagowanie➡Dane systemowe➡Typy odpowiedzialności) posiada:

- ogólny typ odpowiedzialności

Tego typu pola wydają się w pewnym sensie dublować informacje zawarte już w innych
polach rekordu.

Przykładowo typ odpowiedzialności "autor korespondencyjny" może mieć
pozornie zdublowaną informację "autor" jako typ ogólny. Podobnie, charakter formalny
"książka w języku polskim" może mieć pozornie zdublowaną informację "charkater dla slotów"
równe "książka".

Tego typu zapis danych jest jednak jak najbardziej celową i świadomą decyzją ze strony autorów
oprogramowania BPP.

Dzięki temu możemy sobie pozwolić na dowolnie zapisaną
nazwę danego charakteru formalnego bądź odpowiedzialności autora. W ten sposób
nie musimy np zmieniać informacji historycznej w systemie, bądź dokładać sobie
pracy w razie importu danych z zewnętrznych źródeł. Nazwa charakteru bądź typu odpowiedzialności
może byc w takim układzie dowolna.

System jednak potrzebuje wiedzieć dokładnie na potrzeby obliczeń, raportów i eksportu
danych, czy np. tekstowe określenie "autor korespondencyjny" czy "redaktor korespondencyjny wydania polskiego"
to autor, tłumacz czy redaktor - i właśnie dla takiego celu stworzone zostały pola
"... ogólne". Pola z charakterem "ogólnym" danego rekordu zawiera kilka rodzajów typów, odgórnie
zdefiniowanych w kodzie programu, które to potem w tym kodzie są wykorzystywane - na
potrzeby procedur liczących, raportujących, eksportujących dane itp.

## Konfiguracja rodzaju i kolejności wyświetlanych kolumn w module redagowania

Na listach w module redagowania (np. Wprowadzanie danych ➡ Wydawnictwa ciągłe,
Wydawnictwa zwarte, Autorzy) można wybrać, które kolumny są widoczne i w jakiej
kolejności. Służy do tego przycisk **„Kolumny”** w prawym górnym rogu listy:

![Przycisk „Kolumny” nad listą wydawnictw ciągłych](../images/administrator/ogolna/04-przycisk-kolumny.png)

Otworzy się okno „Konfiguruj kolumny”:

1. Wybierz, czego dotyczy zmiana: **„Mój osobisty układ”** (tylko Twoje
   konto) albo **„Domyślne globalne”** (układ dla wszystkich użytkowników,
   którzy nie mają osobistego układu). Wybór układu globalnego widzi tylko
   superużytkownik — pozostali użytkownicy zawsze zapisują układ osobisty.
2. Przeciągnij wiersz za uchwyt ⠿ po lewej stronie, aby zmienić kolejność
   kolumn (ang. *drag and drop*).
3. Zaznacz lub odznacz pole wyboru, aby pokazać lub ukryć kolumnę.
4. Kliknij **„Zapisz”**.

![Okno „Konfiguruj kolumny”: wybór układu, uchwyt przeciągania, pola wyboru i przycisk „Zapisz”](../images/administrator/ogolna/05-okno-kolumn.png)

Gdy masz osobisty układ, przy przycisku „Kolumny” widać gwiazdkę ★.
Przycisk **„Usuń osobisty układ”** w tym samym oknie przywraca układ
globalny.

Zapisane układy (globalne i osobiste) superużytkownik przejrzy w opcji
Redagowanie ➡ Administracja ➡ Kolumny w module redagowania:

![Menu „Administracja” z pozycją „Kolumny w module redagowania”](../images/administrator/ogolna/06-menu-kolumny.png)

!!! note

    Niektóre kolumny w kodzie programu ustawione są jako *zawsze* *widoczne* i nie będą
    dostępne do edycji. Nie będzie można zmienić ich kolejności ani ich schować.


!!! note

    Im więcej kolumn wybranych, tym więcej danych musi przetworzyć system. Im mniej
    - tym tabele będą wyświetlały się szybciej.


## Uzupełnianie pustych dat oświadczeń PBN w rekordach publikacji

W systemie BPP może wystąpić sytuacja, gdy rekordy powiązań autorów z publikacjami
(Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor) nie mają wypełnionych dat oświadczeń
potrzebnych do prawidłowej integracji z PBN. System udostępnia procedury do automatycznego
wypełnienia tych dat oraz wysłania oświadczeń do PBN.

#### Procedura uzupełniania dat oświadczeń

1.  **Wypełnienie pustych dat oświadczeń**

    Pierwszym krokiem jest uruchomienie procedury, która automatycznie ustawi daty oświadczeń
    na podstawie daty utworzenia rekordu publikacji:

    ``` bash
    python src/manage.py ustaw_daty_oswiadczenia_pbn
    ```

    Ta procedura:

    - Wyszukuje wszystkie rekordy powiązań autor-publikacja z pustymi datami oświadczeń
    - Uwzględnia tylko publikacje z rokiem wydania >= 2022
    - Ustawia datę oświadczenia na datę utworzenia nadrzędnego rekordu publikacji
    - Aktualizuje rekordy w tabelach `Wydawnictwo_Ciagle_Autor` i `Wydawnictwo_Zwarte_Autor`

    !!! note

        Przed właściwym uruchomieniem procedury zaleca się wykonanie testu za pomocą opcji `--dry-run`,
        aby sprawdzić, które rekordy zostaną zaktualizowane:

        ``` bash
        python src/manage.py ustaw_daty_oswiadczenia_pbn --dry-run
        ```


2.  **Autoryzacja w systemie PBN**

    Przed wysyłaniem oświadczeń należy się upewnić, że system jest autoryzowany w PBN.
    W przypadku braku autoryzacji należy wykonać procedurę logowania opisaną w dokumentacji
    konfiguracji PBN.

3.  **Aktualizacja danych lokalnych przed pierwszym importem**

    Przed pierwszym wysłaniem oświadczeń do PBN należy upewnić się, że dane lokalne publikacji
    są aktualne i zsynchronizowane z systemem PBN. W tym celu należy pobrać publikacje z profilu
    instytucji za pomocą API v2:

    ``` bash
    python src/manage.py pbn_pobierz_publikacje_z_instytucji_v2
    ```

    Ta procedura:

    - Pobiera wszystkie publikacje z profilu instytucji w systemie PBN
    - Synchronizuje dane lokalne z danymi w PBN
    - Zapewnia spójność przed wysyłką oświadczeń

4.  **Wysyłanie oświadczeń do PBN**

    Po uzupełnieniu dat oświadczeń można przystąpić do ich wysłania do systemu PBN:

    ``` bash
    python src/manage.py pbn_wyslij_oswiadczenia_instytucji --year 2023
    ```

    Opcje dostępne przy wysyłaniu oświadczeń:

    - `--year <rok>` - wysyła oświadczenia dla wszystkich publikacji z określonego roku
    - `--dry-run` - tryb testowy, pokazuje co zostałoby wysłane bez faktycznej wysyłki
    - `<model>:<id>` - wysyła oświadczenie dla konkretnej publikacji (np. `wydawnictwo_ciagle:123`)

    !!! warning

        Podczas wysyłania publikacji do PBN, jeżeli w API v2 PBN znajdą się publikacje,
        których nie ma w lokalnej bazie danych, zostaną one automatycznie pobrane,
        a ich nazwy wypisane na standardowym wyjściu programu.


#### Przykład kompletnej procedury

``` bash
# 1. Test uzupełniania dat (opcjonalnie)
python src/manage.py ustaw_daty_oswiadczenia_pbn --dry-run

# 2. Uzupełnienie dat oświadczeń
python src/manage.py ustaw_daty_oswiadczenia_pbn

# 3. Aktualizacja danych lokalnych (przed pierwszym importem)
python src/manage.py pbn_pobierz_publikacje_z_instytucji_v2

# 4. Wysłanie oświadczeń dla publikacji z 2023 roku
python src/manage.py pbn_wyslij_oswiadczenia_instytucji --year 2023
```

!!! note

    Wszystkie powyższe operacje wymagają prawidłowej konfiguracji integracji z PBN
    oraz autoryzacji użytkownika w systemie PBN. Szczegóły konfiguracji znajdują
    się w dokumentacji [konfiguracja PBN](konfiguracja-pbn.md).


## Konfiguracja mapowania charakterów CrossRef API na charaktery formalne BPP

System BPP umożliwia integrację z CrossRef API do pobierania danych publikacji.
Aby prawidłowo zaimportować dane z CrossRef, konieczne jest skonfigurowanie mapowania
między charakterami formalnej publikacji używanymi przez CrossRef API a charakterami
formalnymi zdefiniowanymi w systemie BPP.

### Dostępne charaktery CrossRef API

System CrossRef API wykorzystuje następujące typy charakterów publikacji:

- `journal-article` - artykuły w czasopismach
- `proceedings-article` - artykuły w materiałach konferencyjnych
- `book` - książki
- `book-chapter` - rozdziały w książkach
- `edited-book` - książki redagowane
- `proceedings` - materiały konferencyjne
- `monograph` - monografie
- `reference-book` - książki referencyjne/podręczniki
- `book-series` - serie książkowe
- `book-set` - zestawy książek
- `book-section` - sekcje książek
- `book-part` - części książek
- `dissertation` - dysertacje/prace doktorskie
- `posted-content` - treści opublikowane online (preprints, itp.)
- `peer-review` - recenzje
- `other` - inne typy publikacji

### Konfiguracja mapowania w module Redagowania

Aby skonfigurować mapowanie charakterów CrossRef na charaktery formalne BPP:

1.  **Wejście do modułu administracyjnego**

    Zaloguj się jako administrator i przejdź do modułu Redagowania pod adresem `/admin/`

2.  **Przejście do konfiguracji mapowania**

    W sekcji "Dane systemowe" znajdź i kliknij opcję **"Crossref Mapper"**

3.  **Przeglądanie istniejących mapowań**

    Wyświetli się lista wszystkich dostępnych charakterów CrossRef API wraz z ich
    aktualnymi mapowaniami na charaktery formalne BPP:

4.  **Konfiguracja mapowania**

    Dla każdego charakteru CrossRef:

    1)  Kliknij na rekord, który chcesz skonfigurować
    2)  W polu "Charakter formalny bpp" wybierz odpowiedni charakter z listy rozwijanej
    3)  Opcjonalnie w polu "Typ MNiSW" wybierz typ MNiSW, który importer ma
        ustawiać pracom tego typu CrossRef (np. `journal-article` → „PO”);
        puste pole oznacza, że typ MNiSW wybiera redaktor przy imporcie
    4)  Zapisz zmiany przyciskiem "Zapisz"

    Typ MNiSW z mapowania jest podpowiadany w kroku „Klasyfikacja” importera
    publikacji. Redaktor zawsze może go zmienić.

### Ważne zasady mapowania

!!! warning

    **Jeden rodzaj CrossRef może mieć tylko jedno mapowanie na charakter formalny systemu BPP.**
    System nie pozwoli na przypisanie tego samego charakteru CrossRef do dwóch różnych
    charakterów formalnych BPP.


!!! note

    - Mapowanie jest opcjonalne - charaktery CrossRef mogą pozostać bez przypisania
    - Rekordy bez mapowania będą wyświetlane jako "\[brak zamapowania\]"
    - Zmiana mapowania wpłynie na wszystkie przyszłe importy z CrossRef API


### Przykłady typowych mapowań

Poniżej przedstawiono sugerowane mapowania dla typowych charakterów:

- `journal-article` → "Artykuł w czasopiśmie"
- `book` → "Książka"
- `book-chapter` → "Rozdział w książce"
- `edited-book` → "Książka redagowana"
- `proceedings-article` → "Artykuł w materiałach konferencyjnych"
- `proceedings` → "Materiały konferencyjne"

!!! note

    Dokładne nazwy charakterów formalnych mogą się różnić w zależności od konfiguracji
    danej instancji systemu BPP. Należy dopasować mapowanie do charakterów formalnych
    zdefiniowanych w danej uczelni.


### Weryfikacja poprawności mapowania

Po skonfigurowaniu mapowań zaleca się przeprowadzenie testowego importu -
wykonaj próbny import publikacji z CrossRef API aby sprawdzić, czy
charaktery są poprawnie przypisywane
