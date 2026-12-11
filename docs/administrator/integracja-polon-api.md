# Integracja z API POL-on — dla administratora

BPP potrafi pobierać dane instytucji bezpośrednio z API systemu
[POL-on 2](https://polon2.opi.org.pl/) prowadzonego przez OPI. Obecnie
pobierane są **surowe rekordy** (do podglądu w panelu administracyjnym):

- pracownicy,
- projekty naukowe,
- patenty i inne formy ochrony własności,
- osiągnięcia artystyczne.

Przeniesienie tych danych do autorów, dyscyplin i oświadczeń w BPP będzie
osobną funkcją — na razie nic w danych BPP się nie zmienia.

Ten moduł nie ma związku z **importem z pliku XLSX** eksportowanego
z POL-on (Redagowanie → Import POLON) ani z raportem kompletności POL-on
— one działają bez zmian.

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

Pobieranie jest powtarzalne: rekord rozpoznawany jest po identyfikatorze
z POL-on, więc ponowne pobranie aktualizuje istniejące rekordy zamiast
tworzyć duplikaty. Data pierwszego pobrania zostaje, data ostatniego się
zmienia.

Rekordy można przeglądać w **POL-on API → Pobrane rekordy** (filtr po
rodzaju, podgląd JSON tylko do odczytu).

## Dane osobowe

Przed zapisem do bazy BPP usuwa z pobranych danych **numery PESEL
i numery dokumentów tożsamości** (dowodu, paszportu, karty pobytu) —
BPP ich nie potrzebuje. Rok urodzenia, imiona i nazwiska zostają, bo
posłużą do dopasowania pracowników do autorów. Pełna lista usuwanych pól
jest opisana w kodzie: `src/polon_api/dane_osobowe.py`.
