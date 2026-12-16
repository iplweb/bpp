# Integracja z DSpace — dla administratora

BPP potrafi wysyłać rekordy publikacji do zewnętrznego repozytorium
[DSpace](https://dspace.org/) (wspierane wersje 7–10) przez REST API.
Każda uczelnia ma **własną** instalację DSpace, własną konfigurację
i własne kolekcje — eksport jest więc konfigurowany per uczelnia.

Ten rozdział opisuje konfigurację po stronie administratora. Codzienną
wysyłkę rekordów przez redaktora opisuje rozdział
[Eksportowanie do DSpace](../redaktor/eksportowanie-do-dspace.md).

## Wymagania

- Działająca instalacja DSpace 7–10 z włączonym REST API (adres zwykle
  kończy się na `/server/api`).
- Konto użytkownika DSpace z prawem tworzenia itemów w docelowych
  kolekcjach (login + hasło do API).

## Uprawnienia — grupa „eksport do DSpace"

Funkcje eksportu do DSpace w panelu administracyjnym są dostępne dla
**superużytkownika** oraz dla członków grupy **„eksport do DSpace"**:

- akcje **„Wyślij do DSpace"** i **„Wyślij do DSpace w tle"** na listach
  rekordów — dodatkowo wymagane jest prawo edycji danego typu rekordu
  (np. z grupy „wprowadzanie danych"),
- lista kolekcji pobierana na żywo z DSpace przy edycji mapowań
  (ograniczona do uczelni, do których użytkownik ma dostęp),
- **Mapowania DSpace** i **Wysyłki do DSpace** (dziennik wysyłek) — członek
  samej grupy „eksport do DSpace" znajdzie je w menu **DSpace**
  (superużytkownik i osoby z grupą „dane systemowe" — w menu **Dane systemowe**).

Grupa jest tworzona automatycznie przy aktualizacji systemu (migracje),
ale **nikt nie otrzymuje jej automatycznie** — superużytkownik musi ją
nadać wybranym redaktorom w **Administracja → Użytkownicy**.

## 1. Konfiguracja połączenia na obiekcie Uczelnia

Sekcję widzi i zmienia wyłącznie **superużytkownik**. W module
redagowania wybierz z górnego menu **Struktura → Uczelnia**, otwórz obiekt
uczelni, zakładkę **„DSpace”** i sekcję **„Repozytorium DSpace (eksport i linki)"**
(do grudnia 2026 nazywała się „DSpace”). Ustaw:

![Sekcja „Repozytorium DSpace (eksport i linki)” w formularzu uczelni](../images/administrator/integracja-dspace/01-sekcja-dspace.png)


| Pole | Znaczenie |
|---|---|
| **Włącz eksport do DSpace** | Główny przełącznik. Dopóki wyłączony, rekordy tej uczelni nie są wysyłane. |
| **Adres API DSpace** | Pełny adres REST API, np. `https://repozytorium.example.org/server/api`. Ten sam adres wyznacza linki do repozytorium na stronach prac. Redaktor może go też wpisać w formularzu **Wyszukiwanie odpowiedników w DSpace** (podając po prostu adres strony repozytorium) — ale tylko wtedy, gdy uczelnia nie ma zapisanego hasła API DSpace albo adres jest pusty; gdy hasło jest zapisane, adres zmienia wyłącznie superużytkownik, bo zmiana adresu przekierowałaby login i hasło na inny serwer. |
| **Użytkownik API DSpace** | Login konta API. |
| **Hasło API DSpace** | Hasło konta API. Przechowywane w bazie **w postaci zaszyfrowanej**. Zapisanego hasła formularz nie wyświetla — pole zostaje puste; wpisz hasło tylko wtedy, gdy chcesz je zmienić. |
| **Domyślny język dc.language.iso** | Język wpisywany do metadanych Dublin Core, gdy rekord go nie określa (domyślnie `pl`). |
| **Wysyłaj identyfikatory autorów (authority)** | Gdy zaznaczone, każdy autor (`dc.contributor.author`) i redaktor (`dc.contributor.editor`) dostaje w `authority` swój identyfikator z BPP, a gdy ma ORCID — także ORCID: `bpp:123` albo `bpp:123|orcid:0000-0000-0000-000X` (confidence 600). Repozytorium może dzięki temu linkować do strony autora w BPP, np. przez adres `/bpp/autor/orcid/<ORCID>/`, który przekierowuje na stronę autora o tym ORCID. Osoby ze schowaną stroną w BPP idą bez identyfikatora. **Zaznacz dopiero wtedy, gdy oba pola są w DSpace kontrolowane słownikiem** (`authority.controlled.dc.contributor.author = true` i `authority.controlled.dc.contributor.editor = true`) — inaczej DSpace odrzuci cały zapis. Domyślnie odznaczone. |
| **Repozytorium używa handle** | Domyślnie zaznaczone. Odznacz, gdy repozytorium nie korzysta z handle — np. ma zaślepkowy prefiks `123456789` i nie jest zarejestrowane w Handle.net, więc jego „handle” nie są prawdziwymi trwałymi identyfikatorami. BPP nie zapisuje wtedy handle rekordów (ani przy wysyłce, ani przy wyszukiwaniu odpowiedników, ani z linku wpisanego ręcznie), a link do pracy prowadzi przez UUID rekordu: `{adres repozytorium}/items/{UUID}`. Handle zapisany wcześniej jest pomijany i znika przy najbliższej wysyłce rekordu. Samego handle nie da się wtedy wpisać jako linku — trzeba wkleić pełny adres pracy w repozytorium. |
| **Adres IP serwera repozytorium (połączenie bezpośrednie)** | Zwykle puste. Wypełnij, gdy serwer BPP nie łączy się z repozytorium pod jego nazwą, choć oba serwery stoją w jednej sieci — typowo nazwa repozytorium wskazuje na adres publiczny (NAT), a sieć uczelni nie przepuszcza połączeń z wewnątrz na własny adres publiczny (brak „hairpin NAT”); objaw: przekroczony czas połączenia z DSpace. Wpisz wewnętrzny adres IP serwera DSpace (IPv4 lub IPv6, np. `172.16.1.10`). BPP łączy się wtedy z tym adresem, ale nadal przedstawia się nazwą hosta z **Adresu API DSpace** i sprawdza certyfikat TLS wystawiony na tę nazwę. Dotyczy wyłącznie hosta z adresu API (eksport, wyszukiwanie odpowiedników, importer, rejestr pól, kolekcje); linki do repozytorium na stronach prac zostają z nazwą hosta. Adresy prywatne są dozwolone; adresy lokalne (`127.0.0.1`, `::1`), link-local (`169.254.x.x`, `fe80::`) i multicast — nie. Zmiana adresu repozytorium na inny host w formularzu wyszukiwania odpowiedników czyści to pole. Bez sensu, gdy serwer BPP korzysta z serwera proxy HTTP(S) — wtedy nazwę rozwiązuje proxy. |
| **Linki do repozytorium przez hdl.handle.net** | Gdy zaznaczone, link „Repozytorium DSpace” na stronie pracy prowadzi przez globalny resolver `https://hdl.handle.net/<handle>`. Zaznacz tylko wtedy, gdy prefiks handle repozytorium jest zarejestrowany i serwer handle repozytorium jest osiągalny z internetu (sprawdź, czy przykładowy link `https://hdl.handle.net/<handle>` otwiera rekord). Domyślnie odznaczone — link prowadzi przez adres repozytorium (`…/handle/<handle>`), co działa zawsze. |
| **Rejestr pól DSpace** | Kiedy BPP ostatnio pobrało listę pól z rejestru metadanych DSpace i ile ich jest, oraz przycisk **„Autoryzuj ponownie”** (opis niżej). |

### Sprawdzenie połączenia i rejestr pól

Po zapisaniu formularza ze zmienionym adresem API, loginem albo hasłem BPP
loguje się do DSpace i pobiera listę pól z rejestru metadanych
repozytorium. Nad formularzem pojawia się komunikat „Zalogowano do DSpace,
pobrano N pól z rejestru metadanych” albo ostrzeżenie z powodem (np.
„DSpace odrzucił logowanie — sprawdź login i hasło API”). Rejestr jest
w DSpace zwykle publiczny, więc przy odrzuconym logowaniu lista i tak
zostaje pobrana — ale wysyłka prac nie zadziała, dopóki logowanie nie
przejdzie.

Lista pól jest zapisywana w BPP i używana do podpowiedzi i sprawdzania
nazw w tabeli mapowania pól (rozdział 3) — zwykły zapis formularza uczelni
nie łączy się już z DSpace. BPP nie odświeża jej samo: po dodaniu pola
w DSpace (**Rejestry → Metadane**) albo żeby sprawdzić, czy login i hasło
nadal działają, kliknij **„Autoryzuj ponownie”** przy wierszu **„Rejestr
pól DSpace”**. Przycisk używa danych zapisanych w bazie, a niezapisane
zmiany w formularzu przepadają — najpierw zapisz formularz.

!!! note "Bezpieczeństwo hasła"
    Hasło API jest szyfrowane (Fernet) wspólnym kluczem instalacji
    `DJANGO_BPP_FIELD_ENCRYPTION_KEY` — patrz
    [Szyfrowanie sekretów integracji](zaawansowane.md#szyfrowanie-sekretow-integracji).

## 2. Mapowania kolekcji (Charakter formalny → kolekcja DSpace)

W obrębie jednej uczelni o tym, do której **kolekcji** DSpace trafi
rekord, decyduje jego **charakter formalny**. Mapowania definiujesz w
**Dane systemowe → Mapowania DSpace** (członek samej grupy „eksport do
DSpace” — w menu **DSpace → Mapowania DSpace**).

Aby dodać mapowanie (**Dodaj mapowanie DSpace**):

1. **Uczelnia** — gdy w systemie jest tylko jedna uczelnia, jest wybrana
   automatycznie; przy wielu uczelniach podstawiana jest uczelnia
   bieżącego serwisu.
2. **Charakter formalny** — np. „Artykuł", „Monografia".
3. **UUID kolekcji DSpace** — po wybraniu uczelni pole zamienia się w
   **listę kolekcji pobieraną na żywo z DSpace** tej uczelni. Wybierz
   kolekcję z listy zamiast przepisywać UUID ręcznie.
4. **Nazwa kolekcji DSpace** — wypełnia się sama po wybraniu kolekcji
   z listy. BPP pokazuje ją w tabelkach i w podsumowaniu wysyłki, bez
   odpytywania DSpace. Gdy zostanie pusta (UUID wpisany ręcznie, zapis
   sprzed tej zmiany), BPP pobiera nazwę z DSpace przy zapisie — żeby
   uzupełnić nazwę starego mapowania lub reguły, otwórz je i zapisz.

!!! tip "Gdy lista kolekcji się nie pobiera"
    Picker odpytuje DSpace na żywo (z krótkim limitem czasu). Jeśli DSpace
    jest chwilowo nieosiągalny, błędnie skonfigurowany albo zwróci pustą
    listę, pole wraca do zwykłego wpisywania UUID — możesz wtedy wkleić
    identyfikator kolekcji ręcznie; obok pola pojawia się wtedy komunikat,
    np. „Nie udało się pobrać listy kolekcji z DSpace. Wpisz UUID kolekcji
    ręcznie.”. Gdy lista się pobrała, linkiem **„Wpisz UUID ręcznie"** /
    **„Wybierz kolekcję z listy"** przełączasz się między trybami.

    ![Dodawanie mapowania DSpace z ręcznie wpisanym UUID kolekcji](../images/administrator/integracja-dspace/02-mapowanie-dodaj.png)

    UUID kolekcji odczytasz w samym DSpace — jest częścią adresu strony
    kolekcji (`…/collections/<UUID>`).

Reguła routingu: para **(Uczelnia, Charakter formalny)** musi być
unikalna. Jeżeli rekord ma charakter, dla którego **nie ma** mapowania
w danej uczelni, rekord **nie zostanie wysłany** do tej uczelni — redaktor
zobaczy w podsumowaniu wysyłki konkretny powód pominięcia.

## 2a. Reguły kolekcji: rekord w kilku kolekcjach

DSpace pozwala, żeby item był widoczny w kilku kolekcjach naraz: ma jedną
**kolekcję właścicielską** i dowolnie wiele **kolekcji zmapowanych**
(w interfejsie DSpace: „Item Mapper”). Kolekcję właścicielską nadal wyznacza
mapowanie z punktu 2 (charakter formalny). Kolekcje zmapowane wyznaczają
**reguły kolekcji**: **Dane systemowe → Reguły kolekcji DSpace** (członek
samej grupy „eksport do DSpace” — menu **DSpace**).

Reguły danej uczelni widać też w formularzu uczelni, na zakładce **„DSpace”**
(sekcja „Reguły kolekcji DSpace”): lista z nazwą kolekcji docelowej
i przyciskiem **„Przejdź”** do każdej reguły oraz przyciski „Przejdź do reguł kolekcji” i „Dodaj regułę”.

Reguła ma:

| Pole | Znaczenie |
|---|---|
| **Uczelnia** | Jak przy mapowaniach. |
| **Nazwa** | Opis dla ludzi, np. „Prace po angielsku”. |
| **Warunek (zapytanie)** | Zapytanie po rekordach w tej samej składni co strona **„Szukaj zapytaniem”**, np. `jezyk.skrot = "en"` albo `charakter_formalny.skrot = "AC" and rok >= 2020`. Niepoprawne zapytanie blokuje zapis. |
| **UUID kolekcji DSpace** | Kolekcja docelowa — ta sama lista kolekcji pobierana na żywo z DSpace co przy mapowaniach. |
| **Nazwa kolekcji DSpace** | Wypełniana sama, jak przy mapowaniach. |
| **Kolejność**, **Aktywna** | Porządek na liście; nieaktywna reguła nie działa. |

Na stronie reguły pole **„Pasujące rekordy”** pokazuje, ile rekordów
spełnia warunek, z linkiem do ich listy w „Szukaj zapytaniem” — od razu
widać, czy warunek ma sens.

Przykład: kolekcja właścicielska „Artykuły” z mapowania dla charakteru
„Artykuł w czasopiśmie” oraz reguła „Prace po angielsku” z warunkiem
`jezyk.skrot = "en"` i kolekcją „English publications” — artykuł po
angielsku będzie widoczny w obu kolekcjach.

Jak działa wysyłka:

- kolekcje zmapowane rekordu = suma kolekcji wszystkich aktywnych reguł,
  do których rekord pasuje (kolekcja właścicielska jest pomijana),
- przy każdej wysyłce BPP **uzgadnia** mapowania: dodaje brakujące
  i usuwa te, **które sam dodał**, a których reguły już nie wskazują;
  mapowań zrobionych ręcznie w DSpace nie rusza (jeśli reguła wskazuje
  kolekcję, do której item był już zmapowany ręcznie, BPP tylko to
  odnotowuje i potem jej nie odmapuje),
- zmiana reguł obejmuje już wysłane prace przy ich **ponownej wysyłce**
  albo po przeliczeniu przyciskiem **„Zastosuj do wysłanych rekordów”**
  (niżej),
- reguła, której zapytanie przestało działać (np. po zmianie nazw pól),
  jest przy wysyłce pomijana: BPP nie dodaje ani nie usuwa mapowań do jej
  kolekcji i zapisuje ostrzeżenie w logu,
- konto API DSpace musi mieć prawo dodawania itemów do kolekcji docelowych
  reguł (tak jak do kolekcji właścicielskich).

### Zastosuj reguły do rekordów już wysłanych

Nowa albo zmieniona reguła działa przy kolejnych wysyłkach. Żeby od razu
objąć nią prace wysłane wcześniej — bez ponownego wysyłania metadanych —
użyj jednego z przycisków:

- **„🔄 Zastosuj do wysłanych rekordów”** na stronie reguły albo akcja
  **„Zastosuj zaznaczone reguły do wysłanych rekordów”** na liście reguł —
  przelicza rekordy, które pasują do reguły **albo** są już przypięte do
  jej kolekcji (dzięki temu po wyłączeniu lub zawężeniu reguły przypięcia
  znikną),
- **„🔄 Przelicz wszystkie wysłane rekordy uczelni”** nad listą reguł —
  przelicza wszystkie rekordy uczelni wysłane do DSpace; tego użyj po
  **usunięciu** reguły.

Najpierw zobaczysz stronę z liczbą rekordów do przeliczenia; przeliczenie
rusza po potwierdzeniu i biegnie w tle. Każdy rekord jest uzgadniany ze
**wszystkimi aktywnymi regułami uczelni** (przypięcia rekordu to suma
reguł, więc przeliczenie jednej reguły nie zdejmie kolekcji wskazanej
przez inną). Zasady są te same co przy wysyłce: przypięcia zrobione
ręcznie w DSpace zostają.

Wynik — liczbę dodanych i usuniętych przypięć oraz rekordów z błędem —
pokazuje lista **„📋 Przebiegi przeliczeń”** (przycisk nad listą reguł;
odśwież stronę, by zobaczyć postęp). Błąd pojedynczego rekordu nie
przerywa przebiegu; opis ostatniego błędu jest w szczegółach przebiegu.
Przeliczane są tylko prace wysłane z BPP — odpowiedników podpiętych
z wyszukiwania (punkt 5) BPP w DSpace nie zmienia.

## 3. Mapowanie pól BPP → DSpace

Domyślnie BPP wysyła metadane w Dublin Core według stałego mapowania
(tytuł → `dc.title`, rok → `dc.date.issued`, autorzy →
`dc.contributor.author` itd.). Gdy repozytorium uczelni używa innych pól
(np. własnego schematu `local`) albo części danych nie chcecie wysyłać,
zmienisz to w formularzu uczelni, zakładka **„DSpace”**, tabela
**„Mapowanie pól BPP → DSpace”** pod sekcją „Repozytorium DSpace (eksport
i linki)” (widzi ją tylko superużytkownik).

Każdy wiersz to jedno pole BPP z zamkniętej listy:

| Kolumna | Znaczenie |
|---|---|
| **Pole w BPP** | Źródło danych, np. „DOI”, „Autorzy”, „Adres WWW (wolny dostęp)”. Na liście przy każdym polu widać jego domyślne pole DSpace. |
| **Pole w DSpace** | `schemat.element[.kwalifikator]`, np. `dc.identifier.uri`. Po kliknięciu rozwija się lista pól z rejestru metadanych DSpace tej uczelni (zapisanego w BPP — patrz [Sprawdzenie połączenia i rejestr pól](#sprawdzenie-połączenia-i-rejestr-pól)); wpisany tekst ją zawęża. Można też wpisać pole spoza listy — przy zapisie i tak zostanie sprawdzone w rejestrze. |
| **Wysyłaj** | Odznacz, żeby pola w ogóle nie wysyłać (pole DSpace może zostać puste). |

Redaktorzy (typ odpowiedzialności „redaktor” i „redaktor tłumaczenia”) idą osobnym polem źródłowym „Redaktorzy” — domyślnie do `dc.contributor.editor`, nie razem z autorami do `dc.contributor.author`. Uczelnia, która miała wyłączone wysyłanie autorów, ma po aktualizacji wyłączonych także redaktorów.

Zasady:

- **Pole BPP bez wiersza = mapowanie domyślne.** Pusta tabela oznacza
  dokładnie to samo zachowanie co przed wprowadzeniem tej funkcji.
- Pola dodatkowe (e-ISSN, e-ISBN, adresy WWW, PubMed ID, PMC ID, tom,
  numer zeszytu, strony) domyślnie **nie są wysyłane** — dodaj wiersz
  z polem DSpace, żeby je włączyć.
- **Adres pracy w BPP (strona rekordu)** — absolutny adres publicznej
  strony pracy w BPP, z domeną uczelni (`https://<domena uczelni>/…`, ta
  sama strona, którą BPP pokazuje jako stronę rekordu). Dzięki niemu
  w DSpace widać odnośnik zwrotny do BPP. Domyślnie trafia do
  `dc.identifier.bpp`, ale **tylko wtedy, gdy to pole jest w zapisanym
  rejestrze pól DSpace uczelni** — mają je repozytoria wdrażane przez
  IPLWeb, a standardowy DSpace nie (wysłanie nieznanego pola sprawiłoby,
  że DSpace odrzuci rekord). Gdy rejestru nie ma albo nie ma w nim tego
  pola, adres po prostu nie jest wysyłany. Jeśli pole dodano w DSpace
  później, odśwież rejestr przyciskiem **„Autoryzuj ponownie”**. Wiersz
  w tabeli mapowania (np. na `dc.relation.uri`) działa jak dla innych pól.
  Pole `dc.identifier.uri` w DSpace to handle nadawany przez sam DSpace
  (link do rekordu w repozytorium), nie adres w BPP.
- **Dyscypliny (dziedzina::dyscyplina wg klasyfikacji 2022)** — przypięte
  dyscypliny autorów pracy (każda raz, w kolejności autorów), zapisane tak
  jak w słowniku kontrolowanym `dyscypliny` repozytoriów wdrażanych przez
  IPLWeb, czyli pełną ścieżką z dziedziną, np.
  `Dziedzina nauk inżynieryjno-technicznych::inżynieria bezpieczeństwa`.
  Dzięki temu praca wysłana z BPP pojawia się w DSpace w przeglądaniu po
  dziedzinach i dyscyplinach (`/browse/dyscypliny`) tak samo jak opisana
  ręcznie w formularzu. Domyślnie trafia do `dc.subject`, obok słów
  kluczowych (nie zastępuje ich); w DSpace bez tego słownika to po prostu
  dodatkowe słowa kluczowe — jeśli ich nie chcecie, wyłączcie to pole
  w tabeli mapowania. BPP rozpoznaje dyscyplinę po **kodzie** (kod PBN
  zapisany w BPP, np. „1.3” = historia), nie po nazwie, więc stara albo
  zmieniona nazwa w BPP nie przeszkadza. Dyscypliny z klasyfikacji 2018 r.,
  których kontynuacją jest dyscyplina z 2022 r. (automatyka, elektronika
  i elektrotechnika; inżynieria lądowa i transport; weterynaria), trafiają
  pod nazwę z 2022 r.; dyscypliny spoza klasyfikacji 2022 (np. ochrona
  dziedzictwa i konserwacja zabytków) są pomijane.
- Kilka pól BPP może trafić do tego samego pola DSpace — wartości zostaną
  dopisane jedna po drugiej.
- Nie ma szablonów ani sklejania wartości: jedno pole BPP → jedno pole DSpace.

Przy zapisie BPP sprawdza nazwę pola: zawsze jej format, a dodatkowo,
czy pole jest na zapisanej liście pól z rejestru metadanych repozytorium
(pole spoza listy blokuje zapis, bo DSpace odrzuciłby wysyłkę rekordu).
Komunikat błędu podaje, kiedy pobrano listę. Jeśli pole właśnie dodano
w DSpace, odśwież listę przyciskiem **„Autoryzuj ponownie”** w sekcji
„Repozytorium DSpace” i zapisz mapowanie jeszcze raz. Gdy BPP nie ma
jeszcze zapisanej listy, pobiera ją przy pierwszym zapisie mapowania; gdy
DSpace jest wtedy nieosiągalny, mapowanie zapisuje się, a nad formularzem
pojawia się ostrzeżenie, że nazw nie sprawdzono.

Zmiana mapowania zmienia wysyłane metadane, więc rekordy wysłane
wcześniej zostaną zaktualizowane w DSpace przy najbliższej ponownej
wysyłce.

Aktualizacja wysłanego rekordu zastępuje w DSpace wartości pól, którymi
BPP zarządza **w tej pracy**: pól włączonych w mapowaniu, które BPP dla
niej wysłało ostatnio albo wysyła teraz. Pole, którego rekord w BPP już
nie ma (np. skasowane streszczenie), jest w DSpace czyszczone. Pól, których
BPP dla tej pracy nigdy nie wysłało, BPP nie rusza — także wtedy, gdy są
zmapowane dla innych prac. Przykład: `dc.publisher` jest zmapowany dla
książek (wydawca), a bibliotekarz dopisał go w DSpace do artykułu; po
zmianie tytułu artykułu w BPP wydawca w DSpace zostaje. Tak samo zostają
pola spoza mapowania i pola nadawane przez sam DSpace, jak handle
w `dc.identifier.uri`.

### Zmiany wprowadzone w DSpace — konflikt

Przed aktualizacją BPP pobiera bieżące metadane rekordu z DSpace
i porównuje pola, którymi zarządza, z tym, co wysłało ostatnim **udanym**
eksportem (szczegóły wpisu: „Dane wysłane ostatnim udanym eksportem”).
Różnice, które DSpace wprowadza sam (kolejność kluczy, `place`,
`confidence`, brak `language` zamiast pustego), nie są brane pod uwagę.

- **Sprawa czysta** — w żadnym z tych pól DSpace nie różni się od ostatniej
  wysyłki: BPP wysyła rekord jak dotąd (łącznie z czyszczeniem pól, których
  rekord już nie ma).
- **Konflikt** — ktoś zmienił w DSpace pole zarządzane przez BPP (inna
  wartość, język albo authority, dopisana lub usunięta wartość): BPP
  **nie wysyła** rekordu. Wynik eksportu ma status „konflikt ze zmianami
  w DSpace” z listą pól i linkiem do podglądu różnic.

Rekordy z konfliktem znajdziesz na liście wysyłek (**Dane systemowe →
Wysyłki do DSpace**): kolumna i filtr **„Konflikt z DSpace”**. Strona
konfliktu (link w kolumnie, przycisk „⚠️ Konflikt z DSpace — przejrzyj
różnice” w szczegółach wpisu albo link w komunikacie po wysyłce) pokazuje
dla każdego pola: co BPP wysłało ostatnio, co jest obecnie w DSpace i co
BPP chce wysłać. Masz dwie drogi:

1. przenieść potrzebne poprawki z DSpace do BPP — gdy BPP zacznie wysyłać
   to samo, co jest w DSpace, różnic nie będzie albo nadpisanie nic nie
   zepsuje;
2. kliknąć **„Wyślij mimo zmian w DSpace (nadpisz)”** — BPP wysyła rekord
   i zastępuje zmiany z DSpace w polach z tabeli. Przycisk widzi osoba
   z grupy eksportu do DSpace z prawem zmiany rekordu.

Eksporty automatyczne, masowe i wysyłka w tle **nigdy** nie nadpisują
konfliktu — każda kolejna próba sprawdza DSpace od nowa. Gdy zmiany
w DSpace zostaną cofnięte albo BPP przestanie chcieć cokolwiek zmieniać,
konflikt znika sam przy następnej wysyłce.

Rekordy wysłane przed wprowadzeniem tego mechanizmu porównywane są z ostatnio
wysłanymi danymi. Jeśli ich ostatnia wysyłka się nie udała, BPP może zgłosić
konflikt także wtedy, gdy w DSpace nikt nic nie zmieniał — wystarczy wtedy
przejrzeć różnice i potwierdzić nadpisanie.

### Prace ukryte na stronach BPP

Praca o statusie korekty ukrytym dla podglądu (ustawienia uczelni →
„Ukryj status korekty”, kolumna „podgląd” — strona takiej pracy w BPP jest
niedostępna publicznie) **nie jest wysyłana** do DSpace: ani jako nowy
rekord, ani jako aktualizacja. Wynik eksportu ma status „wstrzymano”
z wyjaśnieniem, a w logu serwera pojawia się ostrzeżenie. Jeśli praca jest
już w DSpace, komunikat to mówi (z UUID rekordu) — BPP **nie wycofuje** jej
z repozytorium samo; sprawdź, czy powinna tam być, i w razie potrzeby wycofaj
ją w DSpace.

## 4. Podgląd wysłanych rekordów i link do repozytorium

**Dane systemowe → Wysyłki do DSpace** (lista „Informacje o wysłaniu do
DSpace”) to dziennik wszystkich
prób eksportu (tylko do odczytu). Dla każdego wpisu widać uczelnię,
status, UUID itemu oraz — gdy rekord udało się wysłać — kolumnę
**„Zobacz w repozytorium"** z bezpośrednim linkiem do rekordu w DSpace.

Link budowany jest z **handle** (trwałego identyfikatora) zwracanego przez
DSpace przy tworzeniu itemu, jako `{adres repozytorium}/handle/{handle}`,
gdzie adres repozytorium wyprowadzany jest z **Adresu API DSpace** (po
odcięciu `/server/api`). Rekordy wysłane zanim wdrożono zapisywanie
handle uzupełnią go automatycznie przy najbliższej ponownej wysyłce.
Gdy handle rekordu nie jest znany albo uczelnia odznaczyła **„Repozytorium
używa handle”**, link prowadzi przez UUID itemu:
`{adres repozytorium}/items/{UUID}`.

Ten sam link pojawia się też:

- na stronie edycji rekordu (Wydawnictwa ciągłe/zwarte, Patenty, Prace
  doktorskie/habilitacyjne) — sekcja **„Repozytorium DSpace"**: wiersz
  z nazwą uczelni i klikalnym linkiem z dopiskiem „wysłano z BPP”,
- na **publicznej** stronie szczegółów rekordu — w karcie „Linki
  zewnętrzne" jako **„Repozytorium DSpace"** (etykietę, np. „Repozytorium
  eRIKA”, i miejsce linku na liście ustawia administrator uczelni — patrz
  [Linki zewnętrzne na stronie pracy](../redaktor/uczelnia.md#linki-zewnetrzne)).

Gdy w ustawieniach uczelni zaznaczono **„Linki do repozytorium przez
hdl.handle.net”**, link ma postać `https://hdl.handle.net/{handle}`.

### Kosz: wycofanie z repozytorium

Gdy praca wysłana z BPP trafi do **kosza** (przycisk „Usuń”, akcja masowa,
API), BPP po zapisaniu zmiany **wycofuje** jej rekord w DSpace (withdraw) —
nie kasuje go. Rekord wycofany zachowuje handle, ale znika z wyszukiwania
i przeglądania, a jego metadane widzi tylko administrator repozytorium.
Po **przywróceniu z kosza** BPP przywraca rekord w DSpace (reinstate).
Po usunięciu w adminie pojawia się komunikat „praca zostanie wycofana
z repozytorium DSpace”.

- Dotyczy tylko prac **wysłanych z BPP** (z UUID itemu) do uczelni
  z włączonym eksportem i adresem API. Odpowiedniki (sekcja 5) nie są
  ruszane.
- Wycofanie wymaga konta API z uprawnieniami **administratora** DSpace
  (`PATCH /api/core/items/{uuid}`, ścieżka `/withdrawn`).
- Operacja idzie w tle (Celery). Gdy DSpace nie odpowiada, usunięcie
  w BPP i tak się wykonuje, a próba jest ponawiana kilka razy
  (z rosnącym odstępem, łącznie ok. pół godziny).
- Stan widać na liście wysyłek: kolumna i filtr **„Wycofany
  z repozytorium”**, a w szczegółach wpisu — data wycofania i ostatni
  błąd („Błąd wycofania / przywrócenia”).
- Praca w koszu nie jest wysyłana ponownie (status „pominieto”, powód
  „rekord jest w koszu”).

## 5. Odpowiedniki prac niewysłanych z BPP

Prace, które trafiły do repozytorium inną drogą niż wysyłka z BPP, można
powiązać z rekordami repozytorium hurtowo: **Wyszukiwanie odpowiedników
w DSpace** przeszukuje publiczne (anonimowe) REST API repozytorium po DOI,
a potem po tytule i roku (małe repozytorium pobiera w całości i porównuje
z BPP na miejscu), a redaktor zatwierdza propozycje. Wymaga tylko
**Adresu API DSpace** — nie trzeba włączać eksportu ani podawać loginu
i hasła. Gdy adres API jest zapisany, na zakładce **„DSpace”** formularza
uczelni jest przycisk **„Znajdź linki do prac w repozytorium”**, który
otwiera formularz wyszukiwania z wybraną uczelnią. Szczegóły:
[Linki do repozytorium dla prac niewysłanych z BPP](../redaktor/odpowiedniki-w-repozytorium.md).
