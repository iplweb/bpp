# Adresy stron rekordów

Każda publikacja ma publiczną stronę pod adresem ze **slugiem** — krótkim
tekstem z tytułu, który dobrze wygląda w wynikach wyszukiwarek:

```
/bpp/rekord/differential-expression-of-tgf-b1-tgf-b2-and-tgf-b3-across-who-grades-6-9340/
```

- początek tytułu: najwyżej 70 znaków, ucięty na granicy słowa, małymi
  literami, polskie znaki zamienione na łacińskie (`ż` → `z`, `ł` → `l`),
  bez znaków interpunkcyjnych,
- na końcu dwie liczby: typ rekordu (artykuł, książka, patent, …) i jego
  numer. To one jednoznacznie wskazują rekord.

Rekord bez tytułu (albo z tytułem z samych znaków specjalnych) ma adres
złożony z samych liczb, np. `/bpp/rekord/6-9340/`.

Slug zależy **tylko od tytułu**. Zmiana autorów, źródła czy wydawnictwa
nadrzędnego nie zmienia adresu strony. Zmiana tytułu — zmienia.

## Dawne adresy działają dalej

Każdy adres, pod którym rekord był kiedykolwiek dostępny, przekierowuje
(kod HTTP 301, „przeniesiono na stałe”) na bieżący adres:

- dawny, długi slug (cały tytuł, nazwa źródła, nazwiska autorów, wielkie
  litery) — sprzed wersji z krótkimi adresami,
- slug sprzed zmiany tytułu,
- ten sam adres zapisany inną wielkością liter,
- adresy techniczne `/bpp/rekord/<typ>,<numer>/` i najstarsze
  `/bpp/<typ>/<numer>/`.

Przekierowanie zachowuje parametry adresu (np. `?utm_source=…`).
Wyszukiwarki po przekierowaniu 301 przenoszą pozycję strony na nowy adres.

Na stronie rekordu jest znacznik `<link rel="canonical">` z bieżącym
adresem, a mapa strony (`/sitemap.xml`) podaje wyłącznie bieżące adresy.
Gdy jeden serwer obsługuje kilka uczelni, każda ma w swojej domenie własną
mapę: tylko jej autorzy, jednostki i publikacje. Mapy odświeżają się raz na
dobę, w nocy.
Bieżący adres trafia też do eksportu do repozytorium DSpace
(`dc.identifier.bpp`) i do REST API.

## Przeliczenie adresów po aktualizacji

Po aktualizacji do wersji z krótkimi adresami BPP sam przelicza adresy
wszystkich publikacji — w tle, przez kolejkę denorm, po starcie workera
Celery (przeliczenie `slugi_rekordow`, widoczne w **Administracja → Wersje
przeliczeń**). Nic nie trzeba uruchamiać ręcznie. Do czasu przeliczenia
rekord działa pod dotychczasowym adresem. Rekordy w koszu zostają przy
dawnym adresie.

## Ile osób wchodzi na dawne adresy

**Administracja → Dawne adresy stron** (`/admin/bpp/staryslug/`) to lista
dawnych adresów: autorów, jednostek, źródeł, wydawców i publikacji. Przy
każdym:

- **Liczba wejść** — ile razy ktoś (osoba albo robot wyszukiwarki) wszedł
  na dawny adres i został przekierowany,
- **Ostatnie wejście** — kiedy to było ostatnio,
- **Obecny adres** — link do bieżącej strony.

Lista jest posortowana od najczęściej używanych. Filtry z prawej:
„były wejścia / bez wejść”, typ obiektu, data ostatniego wejścia. Dzięki
temu widać, czy stare linki (z wyszukiwarek, repozytoriów, zakładek,
cytowań) są jeszcze w użyciu.

Liczone są wejścia na adresy zapamiętane w historii — czyli te, które BPP
zmienił od chwili wprowadzenia historii. Adres jeszcze starszy (np. sprzed
kilku zmian tytułu w dawnych wersjach BPP) też przekierowuje, ale nie jest
liczony.

Wpisów nie da się tu edytować ani usuwać — zakłada je i liczy system.
