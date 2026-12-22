# Nakładki okolicznościowe w konfiguratorze wyglądu — projekt

Data: 2026-12-22. Stan: zaakceptowany.

## Cel

Uczelnia może na pewien czas zaznaczyć na stronie BPP żałobę, święta albo
własną okazję (jubileusz, konferencję), a po tym czasie strona sama wraca
do zwykłego wyglądu.

Nakładka **nie jest motywem**. Dokłada do obecnego wyglądu mały, gotowy
arkusz CSS i grafikę. Nie zmienia kolorów uczelni, nie wymaga kompilacji
i nie trafia do historii motywów. Działa z motywem z konfiguratora
i z każdym motywem wbudowanym.

## Zakres pierwszej wersji

| Rodzaj | Wygląd | Kiedy |
|---|---|---|
| `zaloba` | strona w szarościach, kir przy logo, opcjonalny komunikat | tylko ręcznie; data końca obowiązkowa, domyślnie 3 dni łącznie z dniem włączenia |
| `boze_narodzenie` | choinka na pasku menu; lampki mienią się do 5 s po wejściu | co roku 20.12–27.12 |
| `nowy_rok` | nowy rok cyframi i fajerwerki na pasku menu; błyskają do 5 s po wejściu | co roku 31.12–2.01 |
| `wielkanoc` | bazie i pisanki na pasku menu | co roku od Wielkiego Czwartku do Poniedziałku Wielkanocnego |
| `wlasna` | grafika uczelni, opcjonalny komunikat | daty od–do wpisane przez uczelnię |

Poza zakresem: święta państwowe i inauguracja roku (na razie przez
„Własną”; kolejne rodzaje da się dołożyć bez zmiany modelu), gotowe
nakładki innych wyznań (także „Własna”), moduł redagowania,
wydruki, ruch dłuższy niż 5 s, statyczna strona błędu 500.

## Zasady

- Po aktualizacji BPP **wszystko jest wyłączone**.
- Święta: uczelnia raz zaznacza „Włączaj co roku”. Może zacząć wcześniej
  i skończyć później (liczba dni).
- Naraz widać **jedną** nakładkę: żałoba, potem „Własna”, potem święta.
  Przy dwóch tego samego stopnia wygrywa ta, która zaczęła się później.
- Dni liczone są w strefie `Europe/Warsaw`, pierwszy i ostatni włącznie.
- Każda uczelnia w instalacji wielouczelnianej ma własne ustawienia.

## Model

`OkolicznoscWygladu` w `src/bpp/models/okolicznosc_wygladu.py`:

| Pole | Opis |
|---|---|
| `uczelnia` | FK |
| `rodzaj` | jeden z pięciu powyżej |
| `wlaczona` | domyślnie nie |
| `poczatek`, `koniec` | daty; wymagane dla `zaloba` i `wlasna`, puste dla świąt |
| `dni_wczesniej`, `dni_dluzej` | 0–14; tylko święta |
| `nazwa` | tylko `wlasna`, do rozpoznania na liście |
| `komunikat`, `komunikat_en` | do 200 znaków, zwykły tekst; `zaloba` i `wlasna` |
| `grafika` | tylko `wlasna`; walidacja `waliduj_logo` (SVG, PNG, JPG, WebP, GIF) |
| `zmienil`, `zmieniono` | kto i kiedy |

Warunkowa unikalność (`uczelnia`, `rodzaj`) dla wszystkich rodzajów poza
`wlasna`. Brak wiersza znaczy „wyłączona”, więc migracja nie dodaje danych.

## Wybór nakładki

`src/bpp/okolicznosci.py`:

- `okres(okolicznosc, rok)` — daty od–do. Wielkanoc z
  `dateutil.easter.easter` (`python-dateutil` już jest w zależnościach):
  2027 → 25–29 marca, 2028 → 13–17 kwietnia.
- `aktywna(uczelnia, dzis)` — nakładka na dany dzień albo `None`. Dla świąt
  sprawdza okres z bieżącego i poprzedniego roku oraz następnego, bo Nowy
  Rok przechodzi przez granicę lat.

Nie ma zadania Celery: o nakładce decyduje data w chwili żądania, więc nic
nie może „zapomnieć” jej zdjąć. Lista włączonych okoliczności uczelni leży
w cache, kasowana przy zapisie i usunięciu.

### Cache stron publicznych

`bpp.views.cache_publiczny` trzyma strony anonimów 10 minut, więc bez zmian
nakładka znikałaby po północy z opóźnieniem. Dlatego:

- `_klucz()` dostaje składnik „pk aktywnej nakładki” (pusty, gdy jej nie
  ma),
- model trafia do `MODELE_INWALIDUJACE_CACHE_PUBLICZNY`, żeby włączenie
  żałoby było widać od razu.

## Wyświetlanie

`bpp_configuration` (procesor kontekstu) oddaje `OKOLICZNOSC`. Szablony:

- `bare.html`: atrybut `data-okolicznosc="<rodzaj>"` na `<html>` i arkusz
  `scss/okolicznosci.css`, tylko gdy nakładka jest aktywna. Zwykły dzień
  nie kosztuje ani bajta. Nowy plik SCSS dochodzi w `Gruntfile.js`.
- `top_bar.html`: ozdoba jako `<img alt="">` w miejscu logo BPP (logo
  uczelni zostaje), pomijana przez czytniki ekranu.
- `base.html`: komunikat nad treścią, jako zwykły tekst. Na wersji
  angielskiej `komunikat_en`, a gdy pusty — `komunikat`.

Grafiki wbudowane: własne pliki SVG w `src/bpp/static/bpp/images/okolicznosci/`.
Bez JavaScriptu, więc bez wpływu na ostrą CSP.

### Szarości przy żałobie

`filter: grayscale(1)` musi stać na `<html>`, nie na `<body>` ani na
kontenerze treści: filtr na innym elemencie zmienia punkt odniesienia dla
`position: fixed` i rozjechałby przyklejone paski i okna.

Szarości widzą anonimowi i zwykli zalogowani. **Obsługa (`is_staff`)
widzi bez koloru tylko stronę główną**, a na pozostałych ma kir i komunikat,
bo używa tam narzędzi (importer, usuwanie), w których czerwony przycisk coś
znaczy.

### Dostępność

- Ozdoba nie zasłania treści i nie zmienia wysokości paska. Gdy pasek się
  nie mieści, menu zwija się jak dotąd (`top-bar-zwijanie.js`).
- Przy wysokim kontraście (`data-kontrast="wysoki"`) ozdoby znikają,
  a kir i komunikat zostają.
- Wersja jasna i ciemna; na wydruku nakładki nie ma.

## Konfigurator

Nowy krok **Okoliczności** po „Szczegółach”: karta na każdy rodzaj
z przełącznikiem, najbliższym terminem („w 2027: 25–29 marca”)
i przyciskiem **Pokaż na podglądzie**. Pod spodem lista „Własnych”.

- Każda karta ma **własny przycisk „Zapisz”**, który działa od razu, bez
  „Zastosuj”; okoliczności nie wchodzą do eksportu motywu. Ekran mówi to
  wprost.
- Podgląd niezależny od daty: parametr `podglad_okolicznosci=<rodzaj>`,
  działa tylko razem z trybem podglądu i tylko dla osób z dostępem do
  konfiguratora.
- Święta i „Własną” zapisuje superużytkownik (jak „Zastosuj”). **Żałobę
  włącza i wyłącza każdy z dostępem do konfiguratora**, także grupy „web”
  i „administracja”: bywa pilna, a superużytkownik może być nieosiągalny.
- Gdy nakładka jest aktywna, konfigurator pokazuje „Teraz na stronie:
  Żałoba, do 25.12” z przyciskiem **Wyłącz teraz**.

## Testy

- Okresy: Wielkanoc 2027 i 2028, Nowy Rok 31.12 i 1.01, dni graniczne,
  przesunięcia, północ w Warszawie a UTC.
- Pierwszeństwo: żałoba w czasie Bożego Narodzenia, dwie „Własne” naraz.
- Izolacja uczelni; zmiana doby i zapis widoczne mimo cache stron.
- Domyślnie: HTML bez śladu nakładki.
- Obsługa bez szarości; podgląd niedostępny dla anonima; zapis bez
  uprawnień daje 403.
- Playwright: przyklejony pasek przy szarościach, telefon i komputer,
  strażnik CSP dla nowego kroku (`make csp`).

## Etapy

1. Model, okresy, cache, żałoba na stronie i krok w konfiguratorze.
2. Boże Narodzenie, Nowy Rok, Wielkanoc.
3. „Własna” z grafiką.
4. Dokumentacja (`docs/administrator/konfigurator-wygladu.md`), zrzuty,
   newsfragment.

Całość jednym PR-em; pierwszy sprawdzian automatu na produkcji to Wielkanoc
2027, więc wydanie powinno wyjść przed 25 marca 2027.
