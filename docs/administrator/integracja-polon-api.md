# Integracja z API POL-on — dla administratora

BPP potrafi pobierać dane instytucji bezpośrednio z API systemu
[POL-on 2](https://polon2.opi.org.pl/) prowadzonego przez OPI:

- pracowników — razem ze szczegółami: dane osobowe (bez PESEL), ORCID,
  stopień/tytuł, zatrudnienia i warunki zatrudnienia (stanowisko, grupa
  stanowisk, wymiar etatu), oświadczenia o dyscyplinach (z udziałami
  procentowymi) i o zaliczeniu do liczby N, stopnie i tytuły, funkcje
  kierownicze,
- projekty naukowe,
- patenty i inne formy ochrony własności,
- osiągnięcia artystyczne.

Pobrane dane BPP wykorzystuje w dwóch importach, oba **z podglądem zmian
przed zapisem**:

- [**import dyscyplin**](#import-dyscyplin-autorów) — to samo, co import
  z pliku XLSX z POL-on (Redagowanie → Import POLON), tylko bez pliku,
- [**import autorów**](#import-autorów) — identyfikator POL-on, ORCID,
  tytuł i dane bieżącego zatrudnienia autorów.

Projekty, patenty i osiągnięcia artystyczne na razie są tylko pobierane
(podgląd w panelu) — nie zmieniają danych BPP.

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

Menu **POL-on API** i wszystkie jego ekrany widzi **superużytkownik**.
Pobrane rekordy zawierają dane osobowe pracowników, dlatego modułu nie
ma w żadnej grupie uprawnień; innej osobie można nadać dostęp tylko
ręcznie — przez uprawnienia do modeli `polon_api` na jej koncie.

## Połączenie z POL-on

1. W górnym menu wybierz **POL-on API → Połączenia z POL-on**
   i kliknij **Dodaj** (formularz „Połącz z POL-on”).
2. Wybierz środowisko — **prod** (dane rzeczywiste) albo **demo**
   (środowisko testowe OPI) — i podaj login, hasło oraz bieżący kod OTP.
3. Po zalogowaniu BPP pobiera listę instytucji, w których konto ma
   aktywne role. Jeśli jest jedna — zostaje wybrana automatycznie;
   jeśli kilka — wybierz właściwą.

BPP **nie zapisuje hasła ani kodu OTP** — służą tylko do jednorazowego
uzyskania tokena. W bazie zostaje wyłącznie zaszyfrowany *token
odświeżania* (offline) i data jego wygaśnięcia.

## Odnowienie co 30 dni

Token odświeżania jest ważny **30 dni od ostatniego użycia** — każde
pobranie danych przedłuża jego ważność. Jeśli przez 30 dni nic nie
zostanie pobrane (albo konto zostanie zablokowane, zmieni się hasło lub
OPI unieważni sesję), na stronie połączenia pojawi się komunikat
„Token wygasł albo został unieważniony — zaloguj się ponownie”. Wtedy
otwórz połączenie i kliknij **Zaloguj ponownie** (login, hasło, OTP).

Kolumna **Token ważny do** na liście połączeń pokazuje termin
wygaśnięcia; na 5 dni przed nim status zmienia się na ostrzeżenie.

## Pobieranie danych

- W panelu: otwórz połączenie i kliknij **Pobierz teraz** (albo zaznacz
  połączenie na liście i wybierz akcję **Pobierz teraz dane z POL-on**).
  Pobieranie biegnie w tle; przebiegi i ewentualne błędy widać
  w **POL-on API → Pobrania**.
- Z wiersza poleceń:

  ```bash
  python src/manage.py polon_pobierz            # wszystkie połączone uczelnie
  python src/manage.py polon_pobierz --uczelnia SKRÓT --rodzaj pracownik
  ```

Dla pracowników BPP po pobraniu listy pyta jeszcze o szczegóły każdej
osoby (ok. 11 zapytań na pracownika, więc przy dużej uczelni pobieranie
trwa dłużej — nawet ponad godzinę). Bez szczegółów:
`polon_pobierz --rodzaj pracownik --bez-szczegolow`. Brak roli do części
szczegółów (np. warunków zatrudnienia) nie przerywa pobierania — ten
rodzaj jest pomijany, a ostrzeżenie widać przy pobraniu.

Dla jednego połączenia biegnie **tylko jedno pobieranie naraz** — drugie
zlecenie w tym czasie jest pomijane z komunikatem „pobieranie już trwa”.

Pobieranie jest powtarzalne: rekord rozpoznawany jest po identyfikatorze
z POL-on, więc ponowne pobranie aktualizuje istniejące rekordy zamiast
tworzyć duplikaty. Data pierwszego pobrania zostaje, data ostatniego się
zmienia.

Rekordy można przeglądać w **POL-on API → Pobrane rekordy** (filtr po
rodzaju, podgląd JSON tylko do odczytu).

## Token odświeżania a kilka procesów

MCL OPI przy każdym odświeżeniu sesji wydaje **nowy** token odświeżania
i unieważnia stary, a użycie starego tokena **odwołuje całą sesję** —
trzeba się wtedy zalogować ponownie z kodem OTP. Dlatego BPP:

- odświeża token pod blokadą wiersza połączenia w bazie — dwa procesy
  (zadanie w tle, panel, polecenie) nigdy nie odświeżają jednocześnie,
- przed odświeżeniem czyta token z bazy ponownie (mógł go właśnie wymienić
  inny proces),
- nowy token zapisuje od razu, zanim wyśle kolejne zapytanie.

Nie kopiuj tokena z BPP do innych narzędzi. Polecenie `polon2` (niżej)
loguje się osobno i ma własną sesję — nie przeszkadza BPP.

## Import dyscyplin autorów

**POL-on API → Połączenia z POL-on →** (połączenie) **→ 🎓 Import
dyscyplin**: podaj rok i kliknij **Przygotuj podgląd zmian**. Import
korzysta z danych już pobranych (najpierw **Pobierz teraz**) i otwiera
się na tych samych ekranach, co import z pliku XLSX (Redagowanie →
Import POLON, nazwa pliku „API POL-on”): lista wierszy z wynikiem, filtr
„tylko różnice”, lista autorów z dyscypliną w tym roku, których nie było
w danych, a na końcu przycisk **Zapisz ten import do bazy danych**.
Dopiero ten przycisk zmienia dane.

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

## Import autorów

**POL-on API → Połączenia z POL-on →** (połączenie) **→ 👤 Import
autorów** → **Przygotuj podgląd zmian**. Po przebiegu **Zobacz zmiany**
pokazuje dla każdego pracownika, którego autora w BPP dopasowano, co się
zmieni i uwagi (różnice, których BPP sam nie zmienia). **Zapisz zmiany
do bazy danych** uruchamia import ponownie, tym razem z zapisem; każda
zmiana trafia do historii autora. Listę przebiegów widać w **POL-on API
→ Importy autorów**.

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
**poza BPP**, np. na własnym komputerze, zanim połączy się uczelnię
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
