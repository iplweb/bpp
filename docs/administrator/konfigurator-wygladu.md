# Konfigurator wyglądu

Konfigurator wyglądu pozwala ustawić wygląd i kolorystykę stron BPP:
kolory, czcionki, menu, przyciski, stopkę, grafikę w tle i ikonę strony.
Każdą zmianę od razu widać na podglądzie prawdziwych stron tej bazy —
w wersji jasnej i ciemnej, na komputerze, telefonie i tablecie. Gdy wygląd
odpowiada, przycisk **Zastosuj** włącza go dla wszystkich
odwiedzających, bez udziału IPLweb i bez aktualizacji systemu.

## Gdzie go znaleźć i kto ma dostęp

Konfigurator jest pod adresem `/bpp/konfigurator-wygladu/`. Prowadzą do
niego trzy drogi:

- na stronie BPP: menu **redagowanie** → **Konfigurator wyglądu**,

    ![Menu „redagowanie” na stronie BPP z pozycją „Konfigurator wyglądu”](../images/administrator/konfigurator-wygladu/01-menu-redagowanie.png)

- w module redagowania: zakładka **WWW** → **Konfigurator wyglądu**,

    ![Moduł redagowania: menu „WWW” z pozycją „Konfigurator wyglądu”](../images/administrator/konfigurator-wygladu/02-redagowanie-www.png)

- w module redagowania: **Struktura** → **Uczelnia** → pole **Motyw
  kolorystyczny** — pod listą motywów jest link do konfiguratora.

    ![Pole „Motyw kolorystyczny” w danych uczelni z linkiem do konfiguratora wyglądu](../images/administrator/konfigurator-wygladu/03-uczelnia-motyw.png)

Kto ma dostęp:

| Kto | Co może |
|-----|---------|
| superużytkownik | wszystko, także **Zastosuj** |
| obsługa (dostęp do modułu redagowania) w grupie **web** albo **administracja** | oglądać podglądy, próbować ustawień, testować motyw na całej stronie (**Testuj**), zapisywać motywy (**Zapisz…**, **Odłóż**) |
| pozostali | nie widzą linków; adres konfiguratora zwraca „brak dostępu” |

Osoba z grupy „web” może więc przygotować motyw i go zapisać, a
superużytkownik — zastosować. Grupy nadaje się w **Administracja →
Użytkownicy** (patrz [Grupy uprawnień](grupy-uprawnien.md)).

## Jak wygląda konfigurator

Po lewej jest panel ustawień, po prawej podglądy stron.

![Panel ustawień: przyciski akcji, kroki kreatora, wyszukiwarka opcji i gotowe motywy w kroku „Start”](../images/administrator/konfigurator-wygladu/04-panel-ustawien.png)

1. **Przyciski akcji** — przyklejone na górze panelu, widoczne także przy
   przewijaniu: **Zastosuj**, **Zapisz…**, **Testuj**, **Reset** (opis
   w części [Zapisywanie, testowanie i
   zastosowanie](#zapisywanie-testowanie-i-zastosowanie)).
2. **Kroki kreatora** — ustawienia są podzielone na kroki, od ogólnych do
   szczegółowych: **Start**, **Układ**, **Kolory**, **Czcionki**,
   **Kształt**, **Szczegóły**, **Okoliczności**. Każdy krok można kliknąć w dowolnej
   kolejności.
3. **Szukaj opcji** — wpisz fragment nazwy (np. „cień”, „logo”, „stopka”),
   a konfigurator pokaże pasujące opcje ze wszystkich kroków, także
   okoliczności (np. „żałoba”, „święta”). Polskie znaki
   nie są wymagane; **Esc** czyści pole.
4. **Gotowe motywy** — kafelki ze zrzutem strony głównej. Kliknięcie od
   razu wczytuje motyw.

W krokach część opcji jest zawsze widoczna, a pozostałe są w zwijanych
sekcjach. Ustawienia, których jeszcze nie zastosowano, przeglądarka pamięta
także po zamknięciu karty — można wrócić do pracy później.

### Podglądy

![Pasek podglądów: rodzaj ekranu, Anonim/Zalogowany, liczba stron, wersja jasna/ciemna i Inspektor](../images/administrator/konfigurator-wygladu/05-podglady.png)

- **Komputer / Telefon / Tablet** (ikony) — rodzaj ekranu.
- **Anonim / Zalogowany** — strona tak, jak widzi ją niezalogowany
  odwiedzający, albo tak, jak widzi ją zalogowana obsługa (z przyciskami
  edycji).
- **1 / 4 / Wszystkie** — ile stron pokazać naraz. Domyślnie jedna, wybrana
  z listy obok (strona główna, wyszukiwarka, autor, publikacja, jednostka,
  raporty, strona ze wszystkimi rodzajami komunikatów, przycisków i pól
  formularza). Każda strona to osobne zapytanie do serwera, więc przy kilku
  stronach podglądy wczytują się **po kolei** — na każdej ramce widać, czy
  się wczytuje, czy czeka w kolejce.
- **☀ / ☾ / obie** — wersja jasna, ciemna albo obie obok siebie.
- **Inspektor** — opisany niżej.

Podglądy są „żywe”: można w nie klikać i przechodzić między stronami.
Po każdej zmianie podgląd przebudowuje się, zwykle w ciągu 1–2 sekund —
w tym czasie jest lekko przyciemniony i rozmyty, a nad nim przesuwa się
pasek postępu.

![Zakładka „Telefon”: podgląd strony w widoku telefonu](../images/administrator/konfigurator-wygladu/10-telefon.png)

### Inspektor: co ustawia ten element?

Kliknij **Inspektor** (ikona celownika), a potem dowolny element na
podglądzie (np. pasek menu, przycisk, stopkę). Konfigurator przejdzie do
właściwego kroku, rozwinie sekcje i podświetli opcje, które ten element
ustawiają, a pasek stanu je wymieni („Ten element ustawiają: …”). Gdy
elementu nie da się zmienić konfiguratorem, pojawi się „Tego elementu
konfigurator nie zmienia.”. Ponowne kliknięcie **Inspektor** wyłącza ten
tryb.

![Inspektor: po kliknięciu paska menu na podglądzie podświetlona jest opcja „Kolor paska menu”, a pasek stanu wymienia wszystkie opcje paska](../images/administrator/konfigurator-wygladu/09-inspektor.png)

### Powrót do wartości domyślnej

Przy każdej opcji, która różni się od wartości domyślnej, pojawia się
przycisk **↺ domyślne**. Przywraca tylko tę jedną opcję.

## Co można ustawić

### Krok „Start”

- **Wczytaj motyw** — **Zapisane w tej bazie** (motywy zapisane przyciskiem
  **Zapisz…**, z datą; **Usuń zaznaczony motyw** usuwa wybrany) i **Gotowe
  motywy** (patrz [Gotowe motywy](#gotowe-motywy)). Motyw ustawia wszystko
  naraz: kolory, czcionki, kształt, menu.
- **Kolorystyka** — gotowe zestawy kolorów. Zmieniają tylko kolory;
  czcionki, kształt i menu zostają.
- **Historia i cofanie zmian** oraz **Eksport i import (plik)** — opisane
  niżej.

### Krok „Układ”

| Ustawienie | Opis |
|------------|------|
| Szerokość treści | jak szeroko rozkłada się treść stron na dużych monitorach: **Standardowa (1200 px)** — domyślna, jak dotąd; **Szeroka (1600 px)**. Przy szerokiej, gdy okno komputera jest węższe niż 1600 px, treść zachowuje boczny margines około 2,5% szerokości okna (np. 38 px na laptopie 1536 px), żeby nie dochodziła do krawędzi ekranu. Na ekranach węższych od wybranej szerokości nic się nie zmienia. Okna dialogowe zostają w szerokości standardowej. Przy szerokiej podgląd „Komputer” pokazuje ekran Full HD (1920 px) zamiast 1280 px, żeby było widać różnicę |
| Położenie paska menu | u góry z pozycjami do lewej albo na środku. Kafelki z dopiskiem „wkrótce” (pływający pasek, dok, menu na dole, po lewej, po prawej, duży panel) to zapowiedź — nie da się ich jeszcze wybrać |
| Pasek ścieżki (okruszki) pod menu | **Osobny, jasnoszary**, **Osobny, własny kolor** albo **Połączony z menu** (w kolorze paska menu) |
| Linia między menu a okruszkami | przy „Połączony z menu”: brak, ciągła, przerywana albo kropkowana, w wybranym kolorze |
| Cień pod paskiem menu | brak, delikatny, wyraźny, mocny. Gdy pod menu jest pasek ścieżki, cień pada spod niego — wspólny dla obu pasków |
| Ikony w menu | małe ikonki obok pozycji menu (tak/nie) |
| Strzałki przy rozwijanych pozycjach menu | tak/nie |
| Zaokrąglone rozwijane menu | tak/nie |

### Krok „Kolory”

| Ustawienie | Opis |
|------------|------|
| Tryb kolorów | **Jasny**, **Ciemny** albo **Automatyczny (jak w systemie odwiedzającego)** — patrz [Tryb jasny i ciemny](#tryb-jasny-i-ciemny) |
| Kolor paska menu | tło górnego paska; kolor napisów na pasku dobiera się sam |
| Kolor główny | przyciski, linki i wyróżnienia |
| Kolor dodatkowy | przyciski drugorzędne, np. „Pokaż wszystkie” |
| Tło strony | **Białe**, **Jasnoszare** (białe karty na szarym tle) albo **Własny kolor** (białe karty na kolorowym tle — pojawia się pole **Kolor tła strony**; wybierz jasny odcień) |
| Tło treści | **Pełne**, **Półprzezroczyste** albo **Przezroczyste** — dwa ostatnie odsłaniają tło strony i grafikę w tle; menu, okienka i pola formularzy zawsze zostają pełne |
| Przyciski | **Różne kolory** (zależnie od rodzaju przycisku; osobne kolory przycisków potwierdzenia, ostrzegawczych i usuwania) albo **Wszystkie w kolorze głównym**. Przyciski usuwania i operacji nieodwracalnych zawsze zostają czerwone |
| Komunikaty | kolory komunikatów u góry strony: **Informacja**, **Sukces**, **Ostrzeżenie**, **Błąd**. Jasne tło i czytelny tekst wyliczają się z wybranego koloru |
| Kolor stopki | przy stopce we własnym kolorze (krok „Szczegóły”) |
| Kolor wykresów | słupki i linie wykresów „w latach” na stronach autorów, jednostek i źródeł; domyślnie taki sam jak kolor główny |

Kolor wpisuje się w polu tekstowym jako kod (np. `#1f3a5f`) albo wybiera
próbnikiem po lewej stronie pola.

![Krok „Kolory”: kod koloru paska menu i przycisk „↺ domyślne” przy kolorze głównym](../images/administrator/konfigurator-wygladu/07-kolory.png)

### Krok „Czcionki”

Na górze kroku są kafelki z gotowymi parami czcionek (tekst + nagłówki).
Pod nimi:

| Ustawienie | Opis |
|------------|------|
| Czcionka tekstu | czcionka całej strony |
| Czcionka nagłówków | osobna czcionka nagłówków albo „Taka sama jak tekst” |
| Nazwa czcionki z Google Fonts | pojawia się po wybraniu „Inna z Google Fonts (wpisz nazwę niżej)” |
| Wielkość tekstu | **Standardowa** albo **Większa** |
| Nagłówki | **Zwykłe** albo **Pogrubione** |
| Skąd pobierać czcionki z internetu | **Bunny Fonts (zalecane)** albo **Google Fonts** — pojawia się tylko przy czcionce z internetu |

Czcionki:

- **Lokalne** — systemowa (Helvetica, Arial), Inter, Lato, Open Sans,
  Roboto, Source Sans Pro. Są zapisane na serwerze BPP i nie wymagają
  łączenia się z zewnętrznymi serwisami.
- **Z internetu** (na liście z dopiskiem „z internetu”) — ok. 35
  popularnych czcionek z polskimi znakami, np. Montserrat, Poppins, IBM Plex
  Sans, Lora, Merriweather, Playfair Display, Roboto Slab, EB Garamond, oraz
  cztery zaprojektowane z myślą o czytelności (dopisek „zwiększona
  czytelność”): Atkinson Hyperlegible Next, Lexend, Andika, Inclusive Sans.
- **Dowolna z Google Fonts** — wybierz „Inna z Google Fonts (wpisz nazwę
  niżej)” i wpisz nazwę dokładnie tak, jak na fonts.google.com (np.
  „Red Hat Display”). Sprawdź na podglądzie polskie znaki: nie każda
  czcionka je ma. Czcionek o stałej szerokości (do kodu) nie można wybrać.

Czcionki z internetu są domyślnie pobierane z **Bunny Fonts** —
europejskiej kopii Google Fonts, która nie zbiera danych odwiedzających.
To zalecany wybór ze względu na RODO.

![Krok „Czcionki”: czcionka z internetu i wybór źródła czcionek (Bunny Fonts albo Google Fonts)](../images/administrator/konfigurator-wygladu/08-czcionka.png)

### Krok „Kształt”

| Ustawienie | Opis |
|------------|------|
| Rogi przycisków, pól i kart | kanciaste, lekko zaokrąglone, mocno zaokrąglone albo przyciski okrągłe („pigułki”) |
| Styl przycisków | pełne płaskie, z obrysem (wypełniają się po najechaniu), pełne z cieniem, z gradientem (lekko wypukłe), trójwymiarowe (wciskają się po kliknięciu), miękkie (jasne tło w kolorze przycisku) |
| Napisy na przyciskach | zwykłe, WIELKIE LITERY albo pogrubione |
| Cień przycisku dostępności | brak, delikatny, wyraźny, mocny |

**Kafle na stronie głównej** („Przeglądaj bazę publikacji”):

| Ustawienie | Opis |
|------------|------|
| Kafle | jasne z kolorowymi ikonami, jasne z ikonami w kolorze głównym, przezroczyste z obrysem, wypełnione kolorem głównym, gradient w kolorze głównym, jasny gradient z odcieniem koloru głównego |
| Efekt pod kursorem | brak, **światło za kursorem** (jasna plama podąża za myszą) albo **przestrzenny** (kafel przechyla się w stronę kursora) |
| Kolor światła pod kursorem | przy włączonym efekcie; domyślnie dobierany do kafla |
| Faktura kafli | gładkie, drobne ziarno, papier albo ukośne kreski |
| Cień albo blask kafli | brak, cień, mocny cień, **blask** (poświata dookoła kafla) albo blask tylko po najechaniu |
| Kolor blasku | przy blasku; domyślnie taki sam jak kolor główny |

Efekty pod kursorem działają tylko przy myszy; na telefonie kafle są
zwykłe. Odwiedzający, którzy mają w systemie włączone ograniczenie animacji,
nie zobaczą przechylania.

![Krok „Kształt”: kafle z gradientem, światłem pod kursorem i blaskiem](../images/administrator/konfigurator-wygladu/15-kafle.png)

**Liczniki na stronie głównej** — wygląd liczników („baza w liczbach”).
Które liczniki pokazać (publikacje, autorzy, jednostki, czasopisma, lata…),
wybiera się w danych uczelni, w polu „Liczniki na stronie głównej” — patrz
[Instrukcja dla administratora](ogolna.md#liczniki-na-stronie-głównej). Bez wybranych
liczników ta opcja niczego nie zmienia.

| Wygląd liczników | Opis |
|------------------|------|
| **Karty** (domyślnie) | równe karty w siatce (na telefonie dwie kolumny); karta z indeksem (autorzy, jednostki, czasopisma, wydawcy, lata) jest linkiem i unosi się po najechaniu |
| Liczby w kafelkach „Przeglądaj bazę publikacji” | liczba autorów, jednostek, czasopism, wydawców i zakres lat trafiają do kafli, nad kaflami jedno zdanie o publikacjach; bez osobnej sekcji |
| Pasek w kolorze głównym | wąski pas w kolorze głównym, liczby rozdzielone kreskami; na telefonie przewija się w bok |
| Jedno zdanie | np. „Baza obejmuje 2 452 publikacje z lat 2003–2027, w tym 1 330 artykułów… Znajdziesz w niej 164 autorów, 43 jednostki…”, liczby pogrubione i klikalne |
| Duża liczba publikacji | łączna liczba publikacji na pierwszym planie, pasek proporcji artykuły / książki i rozdziały (gdy oba liczniki są wybrane), obok krótka lista pozostałych |
| Pigułki | zaokrąglone etykiety w rzędzie, każda z ikoną |

Napisy są odmieniane („1 publikacja”, „3 publikacje”, „12 publikacji”).
Kolory i zaokrąglenia liczników biorą się z motywu, działa też tryb ciemny.

**Importer publikacji** — przyciski i kafle wyboru źródła danych w kreatorze
importu (menu „Wprowadzanie danych” → „Importer publikacji”):

| Ustawienie | Opis |
|------------|------|
| Przyciski i kafle importera publikacji | **neutralny obrys, bez kolorów** (domyślnie: akcja główna wyróżniona mocniejszym obrysem i pogrubionym napisem, ikony kafli w kolorze tekstu), obrys w kolorze głównym, główna akcja wypełniona kolorem głównym (reszta z obrysem) albo jak w całym serwisie (różne kolory) |

Przyciski usuwania i anulowania importu zawsze zostają czerwone. Motywy
gotowe (niebieski, zielony…) mają w importerze neutralny obrys.

### Krok „Szczegóły”

| Ustawienie | Opis |
|------------|------|
| Logo BPP na pasku menu | szare (kolorowe po najechaniu; na ciemnym pasku zawsze kolorowe), zawsze pomarańczowe, w kolorze napisów paska, ukryte |
| Logo uczelni na pasku menu | włącza małe logo uczelni przed napisem (zmniejszane do wysokości paska); samo logo ustawia się w danych uczelni, patrz niżej; żeby pokazać je **zamiast** logo BPP, ustaw „Logo BPP na pasku menu: Ukryte” |
| Napis obok logo | „BPP”, własny skrót (do 20 znaków) albo bez napisu |
| Ikona menu na telefonie | trzy paski, dwa paski, trzy paski różnej długości, trzy kropki |
| Po otwarciu menu na telefonie | ikona zmienia się w „X” albo zostaje bez zmian |
| Napis przy ikonie menu | „Menu”, własny napis (do 20 znaków) albo bez napisu |
| Przełącznik języka | wygląd odnośnika do wersji angielskiej (na stronie angielskiej — do polskiej), patrz niżej |
| Flaga języka angielskiego | brytyjska (domyślnie), amerykańska albo pół brytyjska, pół amerykańska (po przekątnej); pole widać tylko przy wyglądach z flagą |
| Stopka | jasnoszara, w kolorze paska menu, własny kolor albo **ukryta** |
| Grafika w tle | patrz niżej |
| Ikona strony (favicon) | patrz niżej |

Kolor tekstu i linków na pasku ścieżki i w stopce dobiera się sam.

#### Przełącznik języka {#przelacznik-jezyka}

Przełącznik stoi na pasku menu obok przełącznika trybu jasny/ciemny i
ikony ułatwień dostępu (na telefonie — na pasku z napisem „Menu”). Prowadzi
do drugiej wersji językowej. Do wyboru (sekcja „Przełącznik języka” w kroku
„Szczegóły”):

| Wygląd | Opis |
|--------|------|
| **Flaga nad kodem języka** (domyślnie) | mała flaga, pod nią „EN” (na stronie angielskiej: flaga polska i „PL”) |
| Sam kod języka w ramce | „EN” w prostokątnej ramce |
| Flaga i kod w ramce, jak przycisk | flaga i „EN” w jednej ramce |
| Globus i kod języka | ikona globusa i „EN” |
| Oba języki obok siebie: „PL \| EN” | oba kody w ramce, bieżący wypełniony, drugi jest odnośnikiem |
| Nazwa języka słownie z małą flagą | podkreślone „English” (na stronie angielskiej „Polski”) |
| Ikona dwóch dymków z kodami języków | dwa nakładające się dymki z „PL” i „EN” |
| Kod na plakietce w kolorze głównym | „EN” na kanciastej plakietce w kolorze głównym motywu |
| Lista rozwijana: globus i bieżący język | globus, „PL” i strzałka; po najechaniu, stuknięciu albo przejściu klawiszem Tab rozwija się pozycja „English” z flagą |
| Flaga i kod, oddzielone kreską | flaga i „EN”, pionowa kreska oddziela je od przełącznika trybu kolorów |

Motywy wbudowane i motywy sprzed tej opcji mają wygląd domyślny i flagę
brytyjską. Kolor napisów i ramek przełącznika to kolor napisów paska menu,
także w trybie ciemnym.

#### Logo uczelni na pasku menu

W konfiguratorze jest tylko przełącznik, miniatura obecnego logo
i odnośnik **„Kliknij tutaj, żeby zmienić logo, jego kadr i wygląd w danych
uczelni”** (otwiera się w nowej karcie). Logo nie jest częścią motywu, więc
**Zastosuj**, **Zapisz** i przymiarka nie wysyłają pliku z logo.

Logo wgrywa się i ustawia w funkcji Redagowanie ➡ Struktura ➡ Uczelnia,
zakładka „Wygląd”, sekcja „Logo i nawigacja”:

- na pasku jest **„Logo wektorowe (SVG)”**, a gdy go nie ma — **„Logo na
  stronę WWW”** (PNG, JPG),
- **Kadr** — zaznacz myszą fragment logo albo przesuń suwaki „Obetnij
  z lewej / prawej / góry / dołu”; **Obetnij puste marginesy** zaznacza
  samą treść logo. Logo SVG nie jest wycinane: BPP zawęża jego obszar widoku
  (viewBox), więc zostaje ostre w każdym rozmiarze. Logo bitmapowe jest
  wycinane i zapisywane jako PNG. Pliku SVG bez atrybutu viewBox i bez
  wymiarów w pikselach nie da się przyciąć,
- **Usuń białe tło** — białe tło przy krawędziach staje się przezroczyste
  (w SVG: biały prostokąt pod całym rysunkiem),
- **Kształt** — prostokąt, lekko albo mocno zaokrąglone rogi, koło
  (kwadratowy środek logo),
- **Logo na ciemnym pasku menu** — bez osobnego pliku: bez zmian, biała
  sylwetka albo odwrócone kolory. Działa na ciemnym kolorze paska
  i w trybie ciemnym,
- **Logo na ciemny pasek menu** — osobny plik (np. biała wersja logo),
  pokazywany na ciemnym pasku i w trybie ciemnym zamiast głównego logo.
  Ma takie same ustawienia jak główne logo: własny kadr (z tym samym
  edytorem), usuwanie białego tła i kształt.

Pod ustawieniami głównego logo jest podgląd na jasnym i na ciemnym pasku,
pod ustawieniami logo na ciemny pasek — podgląd na ciemnym pasku. Zmiany
widać na stronie od razu po zapisaniu uczelni — bez ponownego **Zastosuj**.

Motywy zapisane przed tą zmianą miały logo w ustawieniach motywu.
Aktualizacja BPP przeniosła logo z zastosowanego motywu do danych uczelni
(o ile uczelnia nie miała tam już swojego logo) i włączyła przełącznik.

#### Grafika w tle

Sam obrazek wgrywa się w danych uczelni (Redagowanie ➡ Struktura ➡
Uczelnia, zakładka „Wygląd”, sekcja „Logo i nawigacja”, pole **„Grafika
w tle stron”**): PNG, JPG, WebP, GIF albo SVG, do 5 MB. Strona pobiera go
jako zwykły plik, więc nie obciąża CSS-a motywu. W konfiguratorze jest
przełącznik **„Grafika w tle stron”**, miniatura obecnego obrazka
i odnośnik do danych uczelni. Po włączeniu przełącznika pojawiają się
opcje:

- **Położenie** — jeden z rogów, góra lub dół (środek), środek ekranu,
  powtarzany (kafelki) albo cały ekran,
- **Wielkość** — mały, średni, duży (nie dotyczy „Cały ekran”),
- **Widoczność** — pełna, wyraźna, słaba, ledwo widoczna.

Najlepiej sprawdzają się ornamenty i logo z przezroczystym tłem, w rogu,
z widocznością „słaba” albo „ledwo widoczna”, żeby nie przeszkadzały
w czytaniu. Grafika nie jest drukowana. Żeby była widoczna także pod
treścią, ustaw w kroku „Kolory” **Tło treści: Półprzezroczyste**.

Pod polem z plikiem jest podgląd na uproszczonej, pomniejszonej makiecie
strony (pasek menu z logo uczelni, nagłówek, kafle, wiersze treści,
stopka) — w wersji jasnej i w trybie ciemnym. Nowy plik widać na makiecie
od razu po wybraniu, jeszcze przed zapisem. Makieta używa położenia,
wielkości i widoczności z zastosowanego motywu; gdy w motywie grafika
w tle jest wyłączona, pokazuje ustawienia domyślne i podpowiada, żeby
włączyć ją w konfiguratorze.

Nowy obrazek widać na stronie od razu po zapisaniu uczelni. Grafikę w tle
zapisaną dotąd w zastosowanym motywie aktualizacja BPP przeniosła do danych
uczelni.

#### Zmiana obrazków w danych uczelni przy otwartym konfiguratorze

Odnośniki do danych uczelni otwierają się w nowej karcie. Po zapisaniu
uczelni konfigurator w pierwszej karcie sam pobiera nowe logo, grafikę
w tle i ikonę i odświeża miniatury oraz podgląd stron — bez przeładowania
i bez utraty niezapisanych zmian. Robi to zaraz po zapisie (jeśli obie
karty są w tej samej przeglądarce) i przy każdym powrocie na kartę
konfiguratora. Przycisk **Odśwież obrazki z danych uczelni** (przy logo,
grafice w tle i ikonie strony) robi to samo na żądanie.

#### Ikona strony (favicon)

Ikonka na karcie przeglądarki i w zakładkach: PNG (najlepiej kwadrat, co
najmniej 64×64 px) albo ICO, do 1 MB. Wgrywa się ją w danych uczelni (pole
**„Ikona ulubionych (favicon)”**, na pierwszej zakładce) i działa od razu
po zapisaniu uczelni, bez **Zastosuj**. Konfigurator pokazuje obecną ikonę
na makiecie karty przeglądarki i ma odnośnik do tego pola.

### Ułatwienia dostępu

Przycisk z ludzikiem na pasku menu, obok przełącznika ☀ | ☾, otwiera
[panel ułatwień dostępu](../uzytkownik/ulatwienia-dostepu.md). Jest przy
każdym motywie i nie ma ustawień w konfiguratorze. Przejmuje kolor napisów
paska menu, a wysoki kontrast z panelu działa na każdym motywie. Dawne
opcje przycisku UserWay (włączony, kolor, cień) zostały usunięte razem
z widgetem.

### Krok „Okoliczności”: żałoba, święta, własna okazja {#okolicznosci}

Okoliczność to dodatek do obecnego wyglądu na kilka dni: ozdoba na pasku
menu w miejscu logo BPP (logo uczelni zostaje) i, przy żałobie oraz własnej okazji, komunikat nad treścią. Kolory
i motyw uczelni się nie zmieniają. Po ostatnim dniu dodatek sam znika.

| Okoliczność | Co widać | Kiedy |
|-------------|----------|-------|
| **Żałoba** | strona czarno-biała, kir na pasku menu, opcjonalny komunikat | od–do, konfigurator proponuje trzy dni od dziś |
| **Boże Narodzenie** | choinka, której lampki mienią się przez chwilę po wejściu na stronę | co roku 20–27 grudnia |
| **Nowy Rok** | nowy rok cyframi i fajerwerki, które rozbłyskują przez chwilę po wejściu na stronę | co roku od 31 grudnia do 2 stycznia |
| **Wielkanoc** | bazie i pisanki | co roku od Wielkiego Czwartku do Poniedziałku Wielkanocnego |
| **Własne** (np. jubileusz, konferencja) | własna grafika na pasku menu, komunikat albo jedno i drugie | od–do |

Domyślnie wszystkie są wyłączone.

![Krok „Okoliczności” z rozwiniętym Bożym Narodzeniem: „Włączaj co roku”, „Zapisz” i „Pokaż na podglądzie”; na podglądzie choinka w miejscu logo BPP](../images/administrator/konfigurator-wygladu/16-okolicznosci.png)

- **Zapisz** przy okoliczności działa **od razu na stronie**, bez
  **Zastosuj**. Okoliczności nie są częścią motywu, więc nie ma ich
  w zapisanych motywach, historii ani w pliku.
- **Włączaj co roku** — święta wystarczy zaznaczyć raz. Polami **Zacznij
  wcześniej** i **Skończ później** można je wydłużyć, każde do 14 dni.
- **Pokaż na podglądzie** — pokazuje okoliczność niezależnie od daty,
  także wyłączoną. Strona się od tego nie zmienia. Zmiany w polach widać na podglądzie po zapisaniu.
- **Wyłącz teraz** (na górze kroku, gdy coś jest na stronie) zdejmuje
  okoliczność od razu. Święta wyłączone w ten sposób nie włączą się też
  w następnych latach.

    ![Na górze kroku „Okoliczności” informacja, co jest teraz na stronie i do kiedy, z przyciskiem „Wyłącz teraz”](../images/administrator/konfigurator-wygladu/18-wylacz-teraz.png)

- Naraz widać jedną okoliczność: najpierw żałobę, potem własną, na końcu
  święta.

Żałobę może włączyć i wyłączyć każdy, kto ma dostęp do konfiguratora.
Święta i własne okazje zmienia tylko superużytkownik.

Przy żałobie odwiedzający widzą bez koloru wszystkie strony. Osoby
z dostępem do modułu redagowania widzą tak stronę główną, a na pozostałych
mają kolory, kir i komunikat: w ich narzędziach kolor przycisków ma
znaczenie. Jak stronę widzą odwiedzający, pokazuje podgląd **Anonim**. Okoliczności nie ma
w module redagowania ani na wydrukach.

![Strona główna podczas żałoby: bez koloru, kir na pasku menu w miejscu logo BPP i komunikat nad treścią](../images/administrator/konfigurator-wygladu/17-zaloba.png)

## Czytelność jest pilnowana automatycznie

- Kolor napisów na pasku menu i na przyciskach dobiera się sam: biały albo
  czarny, zależnie od tego, który jest lepiej widoczny.
- Za jasny kolor główny (biały napis na przycisku byłby słabo widoczny)
  jest oznaczony jako błąd, z podanym kontrastem. Konfigurator od razu
  proponuje najbliższy ciemniejszy odcień, który spełnia wymagania
  dostępności (WCAG AA, kontrast 4,5:1) — wystarczy kliknąć **Użyj
  czytelnego odcienia**.
- Dopóki są błędy, podgląd jest wyszarzony i rozmyty, a na nim stoi
  czerwona karta: co jest źle i gdzie to poprawić (krok › sekcja › pole).
  Kliknięcie nazwy pola przenosi do niego; przy kolorach jest też przycisk
  **Użyj czytelnego odcienia**.
- Ustawień z błędami nie da się testować, zapisać ani zastosować — karta
  mówi wtedy, co najpierw poprawić.

![Za jasny kolor główny: komunikat o kontraście przy polu i czerwona karta na rozmytym podglądzie](../images/administrator/konfigurator-wygladu/06-czytelnosc.png)

## Gotowe motywy

Kafelki **Gotowe motywy** w kroku „Start” to punkty wyjścia, które potem
można dowolnie zmieniać:

- **Domyślny konfiguratora**,
- odpowiedniki dotychczasowych motywów BPP: niebieski, zielony,
  pomarańczowy, bursztynowo-granatowy (VIZJA), pomarańczowo-granatowy
  (MWSL), czerwono-błękitny,
- gotowe style: klasyczny akademicki, nowoczesny minimalistyczny, nocny,
  medyczny (turkusy), techniczny, humanistyczny ciepły, wysoki kontrast,
  pastelowy, uczelniany granatowo-złoty, przyrodniczy, redakcyjny,
  energiczny.

Część dotychczasowych motywów ma kolor główny za jasny dla wymogów
dostępności; po wczytaniu konfigurator zaznaczy to od razu i zaproponuje
czytelny odcień.

## Zapisywanie, testowanie i zastosowanie

| Przycisk | Co robi | Kto |
|----------|---------|-----|
| **Zastosuj** | zapisuje ustawienia i włącza je na stronie dla wszystkich odwiedzających | superużytkownik |
| **Zapisz…** | zapisuje motyw w tej bazie pod podaną nazwą; strona się nie zmienia. Motyw pojawia się w kroku „Start” → **Zapisane w tej bazie** (z datą). Ta sama nazwa nadpisuje wcześniejszy zapis | każdy z dostępem |
| **Testuj** | otwiera stronę w nowej karcie z motywem widocznym **tylko dla Ciebie** (przymiarka) | każdy z dostępem |
| **Odłóż** | zapisuje ustawienia jako motyw czekający na zastosowanie; konfigurator wczyta je przy następnym otwarciu, a na górze panelu pojawi się informacja „Jest zapisany, jeszcze niezastosowany motyw” | widoczny zamiast **Zastosuj**, gdy nie masz prawa stosowania motywu albo kompilator motywów jest chwilowo niedostępny |
| **Reset** | wczytuje do edytora ustawienia, które są teraz na stronie (porzuca niezastosowane zmiany) | każdy z dostępem |

Gdy kompilator motywów jest chwilowo niedostępny, konfigurator wyświetla
ostrzeżenie, a przycisków **Zastosuj** i **Testuj** nie ma — motyw można
wtedy odłożyć i zastosować później.

### Testowanie na całej stronie (przymiarka)

**Testuj** włącza ustawienia z edytora na wszystkich stronach BPP — ale
tylko w Twojej sesji. Odwiedzający dalej widzą obecny wygląd. Na górze
każdej strony jest pasek „Przymierzasz motyw” z linkiem **Wróć do
konfiguratora** i przyciskiem **Zakończ przymiarkę**. Przymiarka kończy się
sama po dobie. Moduł redagowania nie jest objęty motywem.

![Strona w trybie przymiarki: żółty pasek „Przymierzasz motyw” nad menu](../images/administrator/konfigurator-wygladu/11-przymiarka.png)

### Zastosowanie

**Zastosuj** prosi o potwierdzenie, buduje motyw na serwerze (kilka sekund)
i przełącza uczelnię na motyw „Własny (z konfiguratora wyglądu)”. Zmianę
widzą od razu wszyscy odwiedzający.

![Po kliknięciu „Zastosuj”: komunikat „Zastosowano. Nowy wygląd widzą już wszyscy odwiedzający.”](../images/administrator/konfigurator-wygladu/12-zastosowano.png)

Po każdym zastosowaniu przebudowywana jest także statyczna strona błędu,
którą serwer pokazuje, gdy BPP chwilowo nie działa — odwiedzający widzą
wtedy również wygląd uczelni.

Żeby wrócić do jednego z wbudowanych motywów, wybierz go w module
redagowania: **Uczelnia** → **Motyw kolorystyczny**. Własny motyw zostaje na
tej liście jako „Własny (z konfiguratora wyglądu)” i można do niego wrócić
w każdej chwili.

!!! note "Po aktualizacji BPP"
    Przy aktualizacji BPP motyw przebudowuje się sam z zapisanych ustawień,
    więc obejmuje także nowe strony i elementy. Gdyby to się nie udało,
    konfigurator wyświetli przypomnienie („Motyw zbudowano w wersji BPP …”)
    — wystarczy wtedy kliknąć **Zastosuj** jeszcze raz.

## Historia i cofanie zmian

Sekcja **Historia i cofanie zmian** (krok „Start”) pokazuje 10 ostatnich zastosowanych
motywów: kiedy, kto, próbki koloru paska i koloru głównego oraz tryb
kolorów. Wersja, która jest teraz na stronie, ma dopisek „(na stronie
teraz)”.

- **Wczytaj** przy wybranej wersji wstawia ją do edytora. Żeby przywrócić ją
  na stronie, kliknij **Zastosuj**.
- Jeśli uczelnia przed konfiguratorem miała jeden z wbudowanych motywów BPP
  (np. zielony), jest też przycisk **Wróć do motywu sprzed konfiguratora:
  …** — działa od razu, bez budowania motywu. Ustawienia z konfiguratora
  zostają w historii.

![Sekcja „Historia i cofanie zmian”: lista zastosowanych wersji z przyciskami „Wczytaj” i „Wróć do motywu sprzed konfiguratora”](../images/administrator/konfigurator-wygladu/14-historia.png)

## Tryb jasny i ciemny

Każdy wygląd strony ma **wersję jasną i ciemną**. Wersja ciemna
**powstaje automatycznie** z ustawień wersji jasnej: jasne tła zamieniają
się w ciemne (z zachowaniem odcienia), ciemny tekst w jasny, a kolory
przycisków, paska menu i wykresów zostają. Nie ma osobnych ustawień dla
wersji ciemnej. Do wysokiego kontrastu służy gotowy motyw „Wysoki kontrast”.

Ustawienie **Tryb kolorów** decyduje, co odwiedzający widzi, zanim sam
coś wybierze:

- **Jasny** — wersja jasna, także gdy odwiedzający ma w systemie tryb
  ciemny,
- **Automatyczny** — wersja zgodna z ustawieniami systemu odwiedzającego,
- **Ciemny** — wersja ciemna.

Niezależnie od tego ustawienia odwiedzający zawsze może przełączyć się na
drugą wersję przełącznikiem ze słońcem i księżycem (☀ | ☾) na pasku menu —
na komputerze po prawej stronie paska, na telefonie na pasku obok ikony
menu (widoczny bez otwierania menu). Podświetlona połowa pokazuje wersję
widoczną teraz. Przełącznik działa jak jeden przycisk: każde kliknięcie,
w słońce albo w księżyc, przełącza na drugą wersję. Wybranie wersji innej niż
domyślna jest zapamiętywane (podświetlenie dostaje wtedy obwódkę), następne
kliknięcie wraca do ustawienia strony. Wybór
pamięta przeglądarka (bez logowania). Ten sam przełącznik mają wszystkie
motywy wbudowane. W podglądach konfiguratora i przy przymiarce
przełącznika nie ma (tam wersję pokazuje konfigurator).

![Strona po zastosowaniu motywu w trybie automatycznym: przełącznik jasny/ciemny na pasku menu](../images/administrator/konfigurator-wygladu/13-strona-po-zmianie.png)

## Eksport i import (plik)

Sekcja **Eksport i import (plik)** (krok „Start”) zapisuje bieżące ustawienia jako plik
`.json` (do katalogu pobranych plików przeglądarki), wczytuje je z powrotem
albo kopiuje do schowka — np. żeby przenieść motyw do innej bazy BPP albo
wysłać go do IPLweb. Opis i nazwa pliku są opcjonalne. Do zapisania motywu
w tej samej bazie wygodniej użyć **Zapisz…**. Z takiego pliku IPLweb
może też przygotować motyw wbudowany w system (opis dla programistów:
[Budowanie CSS](../deweloper/budowanie-css.md#motywy-z-konfiguracji)).

## Przykłady krok po kroku

### Granatowy pasek, kolor uczelni, czcionka z internetu, tryb automatyczny

1. Otwórz konfigurator (menu **redagowanie** → **Konfigurator wyglądu**).
2. Krok **Start** → kafelek **Domyślny konfiguratora** — czysty punkt
   wyjścia.
3. Krok **Kolory**:
    - **Tryb kolorów**: **Automatyczny (jak w systemie odwiedzającego)**,
    - **Kolor paska menu**: wpisz `#1f3a5f` (granat),
    - **Kolor główny**: wpisz kolor z księgi znaku uczelni, np. `#8a1538`.
      Jeśli pojawi się komunikat o za słabym kontraście, kliknij **Użyj
      czytelnego odcienia**.
4. Krok **Czcionki**: **Czcionka tekstu** → **Montserrat (z internetu)**;
   **Skąd pobierać czcionki z internetu** zostaw na **Bunny Fonts
   (zalecane)**.
5. Sprawdź podglądy: wersję jasną i ciemną (przycisk „obie”), potem ikonę
   telefonu.
6. Kliknij **Zastosuj** i potwierdź.

### Najpierw przetestować, potem zastosować

1. Ustaw wygląd w konfiguratorze.
2. Kliknij **Testuj** — w nowej karcie otworzy się strona z Twoim motywem.
   Przejdź po kilku stronach (autor, publikacja, wyszukiwarka, raporty);
   odwiedzający nadal widzą stary wygląd.
3. Wróć do konfiguratora linkiem **Wróć do konfiguratora** na żółtym pasku,
   popraw, co trzeba, i w razie potrzeby przetestuj jeszcze raz.
4. Gdy wszystko pasuje, kliknij **Zastosuj**, a na karcie z przymiarką —
   **Zakończ przymiarkę**.

Jeśli nie jesteś superużytkownikiem: zamiast kroku 4 kliknij **Odłóż**
(albo **Zapisz…** pod własną nazwą) i poproś superużytkownika
o zastosowanie motywu.

### Cofnąć zmianę z historii

1. Otwórz konfigurator; w kroku **Start** rozwiń sekcję **Historia
   i cofanie zmian**.
2. Przy wersji, do której chcesz wrócić (data i próbki kolorów pomagają ją
   znaleźć), kliknij **Wczytaj** — ustawienia trafią do edytora, podglądy
   się odświeżą.
3. Kliknij **Zastosuj**.

Żeby wrócić do wbudowanego motywu sprzed konfiguratora, kliknij **Wróć do
motywu sprzed konfiguratora: …** — wtedy punkt 3 nie jest potrzebny.
