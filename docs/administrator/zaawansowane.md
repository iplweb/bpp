# Ustawienia zaawansowane

W tej sekcji dokumentacji znajdują się zaawansowane ustawienia serwera. Instrukcje te przeznaczone
są dla administratorów systemu operacyjnego Linux na którym działa system BPP.

## Konfiguracja systemu BPP

Konfiguracja od wersji 202209 wzwyż powinna odbywać się przez plik `.env` umieszczony
w katalogu domowym użytkownika, z którego konta uruchamiany jest serwer BPP. Zmienne
konfiguracyjne będą stopniowo migrować do tego formatu.

[Przykładowy plik .env.example w repozytorium kodu na GitHub](https://github.com/iplweb/bpp/blob/dev/.env.example)

[Plik django_bpp/settings/base.py repozytorium kodu na GitHub](https://github.com/iplweb/bpp/blob/dev/src/django_bpp/settings/base.py)

Zmienne można nadpisać.

Jeżeli zainstalujemy BPP korzystając z pakietu [bpp-on-ansible](https://github.com/iplweb/bpp-on-ansible) ,
to utworzy on domyślny plik `.env`. Za zmienne odpowiada plik [config.yml](https://github.com/iplweb/bpp-on-ansible/blob/develop/ansible/roles/bpp-site/tasks/config.yml#L13).

## Poczta wychodząca (e-mail) {#poczta-wychodzaca}

BPP wysyła maile: powiadomienia o zgłoszeniach publikacji, zwroty zgłoszeń do
poprawy, resety haseł oraz komunikaty dla administratorów. Serwer pocztowy
i nadawcę ustawia się w pliku `.env`:

| Zmienna | Znaczenie |
|---|---|
| `EMAIL_URL` | serwer SMTP, np. `smtp+tls://login:haslo@smtp.example.edu.pl:587` |
| `DEFAULT_FROM_EMAIL` | nadawca maili do użytkowników, np. `BPP <bpp@example.edu.pl>` |
| `SERVER_EMAIL` | nadawca maili do administratorów |
| `EMAIL_REPLY_TO` | dokąd trafiają odpowiedzi, np. `Biblioteka <biblioteka@example.edu.pl>`; puste: do nadawcy |

`EMAIL_REPLY_TO` nie zmienia maili, które mają już własny adres odpowiedzi (np.
powiadomienie o zgłoszeniu publikacji: odpowiedź trafia do zgłaszającego), ani
wysyłanych przez `EMAIL_URL_<SKRÓT>` (niżej).

Bez `EMAIL_URL` BPP próbuje wysyłać przez `127.0.0.1:25` i maile nie wychodzą.

### Osobny nadawca i serwer dla każdej uczelni

W instalacji obsługującej kilka uczelni (`DJANGO_BPP_HOSTNAMES`) każdą zmienną
można ustawić osobno dla uczelni, dopisując do nazwy **skrót uczelni** (pole
„Skrót” w formularzu uczelni) wielkimi literami. Polskie znaki są zamieniane
na łacińskie, a znaki inne niż litery i cyfry na `_`:

```
DEFAULT_FROM_EMAIL_ABC=BPP <bpp@abc.edu.pl>
SERVER_EMAIL_ABC=BPP <bpp@abc.edu.pl>
EMAIL_URL_ABC=smtp+tls://abc-edu-pl.mail.protection.outlook.com:25
```

Mail idzie w imieniu uczelni, której strona obsługuje daną czynność (np. strony,
na której złożono zgłoszenie albo poproszono o reset hasła). Gdy dla uczelni
nie ma zmiennej z jej skrótem, obowiązuje ustawienie ogólne. Ustawiaj
`EMAIL_URL_<SKRÓT>` razem z `DEFAULT_FROM_EMAIL_<SKRÓT>`: serwer pocztowy
uczelni zwykle przyjmuje tylko nadawców z jej domeny.

Niepoprawny `EMAIL_URL_<SKRÓT>` (np. bez nazwy serwera) zatrzymuje start
aplikacji z komunikatem wskazującym zmienną — tak samo jak niepoprawny
`EMAIL_URL`. Gdy w adresie nie ma portu, BPP przyjmuje 587 dla `smtp+tls`,
465 dla `smtp+ssl` i 25 dla `smtp`. Jeśli dwie uczelnie mają skróty dające
ten sam sufiks (np. `UL-LEK` i `UL LEK`), ustawienia z tym sufiksem są
pomijane i obie uczelnie korzystają z ustawień ogólnych.

Komunikaty o błędach systemu, które nie dotyczą konkretnej uczelni, zawsze
wychodzą z ustawień ogólnych.

Sprawdzenie (z kontenera aplikacji):

```bash
python src/manage.py sendtesttemplatedemail --uczelnia ABC ktos@example.com
```

## Szyfrowanie sekretów integracji {#szyfrowanie-sekretow-integracji}

Sekrety integracji zapisywane w bazie danych — token aplikacji PBN, tokeny
PBN użytkowników, hasło Clarivate, sekret klienta ORCID i hasło API DSpace —
są szyfrowane (Fernet) kluczem podanym w zmiennej środowiskowej
`DJANGO_BPP_FIELD_ENCRYPTION_KEY`.

Wygenerowanie klucza:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# albo bez Pythona:
openssl rand -base64 32 | tr '+/' '-_'
```

Klucz wpisz do pliku `.env` (instalacje przez `bpp-deploy` generują go
automatycznie). Dawna zmienna `DSPACE_CREDENTIALS_KEY` jest nadal
obsługiwana — wartości nią zaszyfrowane pozostają czytelne, a gdy nie ma
`DJANGO_BPP_FIELD_ENCRYPTION_KEY`, to ona służy do szyfrowania.

Zachowanie:

- **Brak klucza** — system działa, ale sekrety są zapisywane jawnie;
  `manage.py check` zgłasza ostrzeżenie `bpp.W101`.
- **Dodanie klucza do działającej instalacji** — nowe zapisy są
  szyfrowane, a już zapisane wartości jawne zaszyfruje polecenie
  (idempotentne, można je uruchamiać wielokrotnie):

  ```bash
  python src/manage.py zaszyfruj_sekrety
  ```

  Wartości jawne pozostają do tego czasu czytelne. Ostrzeżenie `bpp.W104`
  (`manage.py check --database default`) przypomina o niezaszyfrowanych
  wartościach.
- **Rotacja klucza** — w zmiennej można podać kilka kluczy rozdzielonych
  przecinkami: pierwszy szyfruje, pozostałe służą tylko do odczytu.
  Ustaw `DJANGO_BPP_FIELD_ENCRYPTION_KEY="nowy,stary"`, uruchom
  `python src/manage.py zaszyfruj_sekrety --rotuj`, a po jego zakończeniu
  usuń stary klucz z konfiguracji.

!!! warning "Kopia zapasowa klucza"
    Klucz trzeba archiwizować razem z plikiem `.env` (i oddzielnie od
    kopii bazy danych). **Po utracie klucza zaszyfrowanych sekretów nie da
    się odczytać** — system traktuje je jak puste (ostrzeżenie `bpp.W103`).
    Trzeba wtedy ponownie wpisać w module Redagowania (Uczelnia) token
    aplikacji PBN, hasło Clarivate, sekret ORCID i hasło DSpace, a
    użytkownicy muszą jednorazowo ponownie zalogować się do PBN.

## Polityka haseł

Polityka haseł użytkowników logujących się loginem i hasłem (nie dotyczy
logowania przez Microsoft i ORCID) idzie za zaleceniami NIST SP 800-63B:
liczy się długość hasła, a nie wymogi „cyfra + znak specjalny", i nie ma
cyklicznego wymuszania zmiany hasła.

- hasło ma co najmniej 15 znaków; nie musi zawierać cyfr, wielkich liter ani
  znaków specjalnych — dobrze sprawdza się kilka słów albo całe zdanie,
- odrzucane są hasła z listy słabych haseł (bez reguł złożoności):
  - popularne hasła, hasła podobne do loginu lub adresu e-mail,
  - hasła złożone głównie z własnych danych konta — imienia, nazwiska,
    loginu, adresu e-mail — także przestawionych i z dopiskami (np.
    `przykladowska-zofia`, `ZofiaPrzykladowska1990` dla Zofii Przykładowskiej);
    po wycięciu tych danych musi zostać co najmniej 6 liter,
  - powtórzenia jednego znaku, hasła z mniej niż 5 różnymi znakami, proste
    sekwencje (`12345…`, `abcde…`, `qwerty…`, także malejąco) oraz więcej
    niż 3 jednakowe znaki z rzędu,
  - hasła zawierające słowa związane z serwisem: „bpp”, „bibliografia”,
    nazwę lub skrót uczelni, nazwę domeny serwisu i słowa z
    `DJANGO_BPP_PASSWORD_CONTEXT_WORDS` (bez rozróżniania wielkości liter
    i polskich znaków; słowa krótsze niż 3 znaki są pomijane),
  - hasła łatwe do odgadnięcia według oceny
    [zxcvbn](https://github.com/dwolfhub/zxcvbn-python) liczonej na
    serwerze (bez wysyłania hasła): złożone z popularnych haseł i słów,
    powtórzeń, sekwencji, sąsiednich klawiszy, dat lub danych konta —
    także w przeróbkach typu `P@ssw0rd`; oprócz angielskich słowników
    zxcvbn sprawdzane są polskie pospolite słowa, imiona, nazwiska
    i nazwy miejscowości
    (pakiet [zxcvbn-pl](https://pypi.org/project/zxcvbn-pl/), także bez
    polskich znaków i w formach odmienionych, np. `wrocławiu`, `kowalskiego`) — hasło z kilku słów nadal jest dobre, ale jedno
    pospolite słowo, imię lub nazwisko z cyframi (np. `słoneczko123456`,
    `Malgorzata12345`) już nie,
  - hasła znane z wycieków danych — sprawdzane w serwisie
    [Have I Been Pwned](https://haveibeenpwned.com/Passwords) metodą
    k-anonimowości: do serwisu trafia tylko 5 pierwszych znaków skrótu
    SHA-1 hasła, nigdy samo hasło,
- nie można wrócić do żadnego z 12 ostatnich haseł.

Istniejące krótsze hasła pozostają ważne — nowa długość obowiązuje przy
najbliższej zmianie lub resecie hasła.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DJANGO_BPP_PASSWORD_MIN_LENGTH` | `15` | minimalna długość hasła |
| `DJANGO_BPP_PASSWORD_DURATION_SECONDS` | `0` | co ile sekund wymuszać zmianę hasła; `0` = nigdy (np. `2592000` = 30 dni) |
| `DJANGO_BPP_USE_PASSWORD_HISTORY` | `true` | czy pamiętać poprzednie hasła |
| `DJANGO_BPP_PASSWORD_HISTORY_COUNT` | `12` | ile poprzednich haseł pamiętać |
| `DJANGO_BPP_PASSWORD_CONTEXT_WORDS` | (puste) | dodatkowe słowa zakazane w hasłach, rozdzielone przecinkami (np. skrót uczelni i nazwa miasta: `abc,miasto`) |
| `DJANGO_BPP_PASSWORD_CHECK_PWNED` | `true` | sprawdzanie haseł w Have I Been Pwned; `false` wyłącza |
| `DJANGO_BPP_PASSWORD_MIN_ZXCVBN_SCORE` | `3` | minimalna ocena siły hasła wg zxcvbn (0–4); `0` wyłącza |

Sprawdzanie wycieków wymaga, żeby serwer aplikacji mógł łączyć się
z `api.pwnedpasswords.com` na porcie 443 (HTTPS). Gdy serwis jest
niedostępny (brak wyjścia do internetu, przekroczony czas 3 s, błąd po
stronie serwisu), hasło **zostaje przyjęte**, a w logu pojawia się
ostrzeżenie — awaria zewnętrznego serwisu nie blokuje zmiany haseł.
W sieciach bez dostępu do internetu warto ustawić
`DJANGO_BPP_PASSWORD_CHECK_PWNED=false`, żeby uniknąć opóźnienia przy
każdej zmianie hasła.

### Wymuszenie zmiany hasła

Żeby wymusić zmianę hasła przy najbliższym wejściu na stronę (np. po
podejrzeniu wycieku haseł albo żeby wszyscy przeszli na 15-znakowe hasła):

```bash
python src/manage.py wymus_zmiane_hasel --dry-run   # podgląd: kogo obejmie
python src/manage.py wymus_zmiane_hasel             # wszyscy z hasłem BPP
python src/manage.py wymus_zmiane_hasel --username jan --username ewa
python src/manage.py wymus_zmiane_hasel --grupa "wprowadzanie danych"
```

Komenda obejmuje aktywne konta z hasłem BPP — konta logujące się wyłącznie
przez Microsoft lub ORCID nie są ruszane. Uruchomienie drugi raz jest
bezpieczne. Wymuszenie dla pojedynczego użytkownika można też dodać i usunąć
w panelu administracyjnym („Enforced password changes").

## Przeliczenie zapisanej punktacji dyscyplin i slotów {#przeliczenie-punktacji-dyscyplin}

Punkty dla dyscyplin i sloty (PKd, PKdAut, slot) są liczone przy zapisie rekordu
i przechowywane w bazie — z nich korzystają raporty slotów, metryki ewaluacyjne
i optymalizacja.

Gdy nowa wersja BPP zmienia sposób liczenia (np. poprawka FD#618: zaokrąglanie
√(k/m) i k/m do czterech miejsc i minimum 10% także dla slotów), **BPP sam
przelicza zapisane wartości w tle** — nie trzeba niczego uruchamiać. Przeliczenie
zleca worker Celery kilka chwil po starcie nowej wersji, raz na zmianę (kolejne
restarty go nie powtarzają). Obejmuje wszystkie prace z autorami przypisanymi do
dyscyplin. Strona działa normalnie w trakcie; w dużej bazie trwa to od
kilkunastu minut do około godziny.

- Kiedy i ile prac zlecono: panel administracyjny → **Wersje przeliczeń**.
- Ile jeszcze zostało: `python src/manage.py denorm_show_dirtyinstances_count`
  (liczba rekordów w kolejce przeliczeń, łącznie z bieżącymi zmianami).
- Wymagane: działające kontenery `workerserver` (kolejka `denorm`)
  i `denorm-queue` — w standardowej instalacji (bpp-deploy) są zawsze.

Po przeliczeniu warto ponownie wygenerować metryki ewaluacyjne i wyniki
optymalizacji, jeśli były liczone wcześniej.

Przeliczenie można też uruchomić ręcznie (np. bez działającego Celery):

```bash
python src/manage.py przelicz_punktacje_dyscyplin --dry-run   # ile rekordów
python src/manage.py przelicz_punktacje_dyscyplin
```

Domyślnie komenda przelicza tylko artykuły, monografie i rozdziały, które mają
slot mniejszy niż 1 (liczone z √(k/m) albo k/m). `--wszystkie` przelicza
wszystkie rekordy, `--od-roku`/`--do-roku` zawężają lata. Każdy rekord jest
przeliczany w osobnej transakcji: komendę można przerwać i uruchomić ponownie.
Orientacyjnie 25–60 ms na rekord.

## Limity eksportu publikacji autora dla niezalogowanych

Eksport publikacji autora do BibTeX/RIS jest generowany w tle przez
Celery. Niezalogowani użytkownicy (poza weryfikacją ALTCHA) podlegają
dwóm limitom, które ustawia się zmiennymi środowiskowymi:

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_IP_NA_GODZINE` | `10` | ile nowych eksportów może zlecić niezalogowany użytkownik z jednego adresu IP w ciągu godziny; `0` = bez limitu |
| `DJANGO_BPP_EKSPORT_AUTORA_LIMIT_ANON_W_KOLEJCE` | `20` | ile eksportów zleconych przez niezalogowanych może jednocześnie czekać lub być generowanych; `0` = bez limitu |

- Ponowne zlecenie tego samego eksportu w ciągu kilku minut trafia do już
  istniejącego zadania i nie zużywa limitu.
- Po przekroczeniu limitu na IP strona eksportu pokazuje komunikat
  (HTTP 429); po zapełnieniu kolejki — „Za dużo eksportów w toku, spróbuj
  za kilka minut” (HTTP 503). Nowe zadanie nie jest wtedy tworzone.
- Do limitu kolejki nie wliczają się zadania zakończone, zakończone
  błędem ani starsze niż godzina (np. zawieszone po restarcie workera).
- Adres IP klienta jest ustalany tak samo jak przy blokadzie logowania
  i formularzu zgłoszeń publikacji (ostatni wpis `X-Forwarded-For`
  dopisany przez nginx). Licznik startów trzymany jest w cache (Redis).
- Limity nie dotyczą zalogowanych użytkowników — mają one własny,
  stały limit startów, a redakcja nie ma limitu.

## Weryfikacja (captcha) raportów dla niezalogowanych {#captcha-raportow}

Raport z menu **raporty** dostępny dla wszystkich domyślnie wymaga od
niezalogowanych przejścia weryfikacji ALTCHA — ustawia się to poziomem
dostępu w definicji raportu (zob.
[Weryfikacja (captcha) dla niezalogowanych](../redaktor/raporty-tabele-i-zrodla-danych.md#captcha-dla-niezalogowanych)).

- Weryfikacja jest wymagana przy **każdym** wygenerowaniu raportu i każdym
  eksporcie. Serwer nie zapisuje jej wyniku w sesji — nie ma ciasteczka,
  które automat mógłby zdobyć raz i używać z wielu adresów IP.
- Każde rozwiązanie działa tylko raz: użyte wyzwanie jest zapamiętywane
  w cache (Redis) do końca jego ważności (20 minut).
- Wymagany jest klucz `ALTCHA_HMAC_KEY` (ten sam co dla formularza zgłoszeń
  publikacji; `bpp-deploy` generuje go sam, ręcznie: `openssl rand -hex 32`).
  Bez klucza weryfikacja **nie wyświetla się** (raport z poziomem „po
  weryfikacji” jest wtedy dostępny od razu), a panel nie pozwoli wybrać
  tego poziomu w definicji raportu.
- Weryfikacja działa tylko na stronie serwowanej przez **https** (wymóg
  przeglądarek) — na stronie po zwykłym http niezalogowany nie przejdzie
  weryfikacji; ustaw wtedy raportowi poziom „bez weryfikacji”.
- Weryfikacja to dowód pracy liczony w przeglądarce: zatrzymuje automaty,
  które nie wykonują JavaScriptu, a pozostałym każe wykonać obliczenie przed
  każdym raportem i każdym plikiem. Nie zastępuje limitów ruchu na serwerze
  WWW przy ataku wymierzonym w konkretną instalację.

## Weryfikacja (captcha) w formularzu zgłoszeń publikacji {#captcha-zgloszen}

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `ZGLOS_CAPTCHA_ENABLED` | `False` | czy niezalogowany przechodzi weryfikację ALTCHA na początku formularza zgłoszenia publikacji |
| `ZGLOS_CAPTCHA_WAZNOSC_MIN` | `30` | ile minut od przejścia weryfikacji niezalogowany może wysłać zgłoszenie; zakres 1–60 (wartości spoza zakresu są przycinane) |

- Czas liczy się od rozwiązania weryfikacji. Gdy upłynie przed wysłaniem
  zgłoszenia, formularz wraca do pierwszego kroku z komunikatem i prosi
  o ponowną weryfikację; wpisane dane zostają — wystarczy potwierdzić
  kolejne kroki.
- Zalogowani nie przechodzą weryfikacji.

### Adres IP klienta za reverse proxy

Blokada logowania, limity formularzy i limit wyszukiwania w API ustalają
adres klienta z nagłówka `X-Forwarded-For`. Każde proxy przed BPP dopisuje
na końcu nagłówka adres, od którego dostało połączenie, więc wiarygodny jest
tylko wpis dopisany przez najdalsze zaufane proxy.

Zmienna `DJANGO_BPP_TRUSTED_PROXY_COUNT` mówi, ile takich proxy stoi przed
BPP (domyślnie `1` — nginx z bpp-deploy). Ustaw `2` tylko wtedy, gdy przed
nginx stoi jeszcze jedno proxy lub load balancer, który sam dopisuje adres
klienta do `X-Forwarded-For`. Za duża wartość pozwala klientowi podać dowolny
adres i obejść limity. `0` oznacza, że BPP przyjmuje połączenia bez proxy
i nagłówek jest ignorowany.

## Konfiguracja LDAP (ActiveDirectory)

Konfiguracja LDAP (ActiveDirectory) odbywa się za pomocą zmiennych środowiskowych lub
konfiguracyjnych `AUTH_LDAP_SERVER_URI`, `AUTH_LDAP_BIND_DN`, `AUTH_LDAP_BIND_PASSWORD` oraz
`AUTH_LDAP_USER_SEARCH`. Pełny opis (wszystkie zmienne, dopasowanie kont, typowe problemy):
[Metody logowania](metody-logowania.md#ldap-active-directory).

## Content-Security-Policy (CSP)

BPP wysyła nagłówek Content-Security-Policy, który mówi przeglądarce, skąd
strona może ładować skrypty, style, obrazy i ramki. Domyślnie działa w trybie
**Report-Only** (`Content-Security-Policy-Report-Only`). Przeglądarka tylko
zgłasza naruszenia (w konsoli narzędzi deweloperskich i opcjonalnie pod adres
raportów), ale **niczego nie blokuje**.

Zmienne środowiskowe (plik `.env`):

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DJANGO_BPP_CSP_ENABLED` | `true` | wysyłanie nagłówka CSP |
| `DJANGO_BPP_CSP_REPORT_ONLY` | `true` | `true` — tylko raportowanie, `false` — wymuszanie |
| `DJANGO_BPP_CSP_POLICY` | (pusta) | własna polityka; pusta = polityka domyślna z `src/django_bpp/csp.py` |
| `DJANGO_BPP_CSP_REPORT_URI` | (pusta) | adres, na który przeglądarki wysyłają raporty naruszeń |

Domyślna polityka dopuszcza zasoby z własnej domeny. Z zewnątrz dopuszcza
tylko Google Analytics, widget wsparcia
Freshworks/Freshdesk i wysyłkę błędów do Rollbara. Gdy ustawisz
`SENTRY_CLIENT_DSN`, BPP sam dopisze do `connect-src` serwer GlitchTip z tego
DSN; do własnej polityki (`DJANGO_BPP_CSP_POLICY`) musisz go dopisać ręcznie.
Do `connect-src` (domyślnej i własnej polityki, jeśli ma tę dyrektywę) BPP
dopisuje też adres WebSocketów własnej domeny (`wss://<domena>`, przy HTTP
`ws://`). Nowe przeglądarki zaliczają go do `'self'`, ale starsze Safari nie
i blokowały kanał powiadomień.
Domeny [znaczka Altmetric](altmetric.md) oraz
[znaczków Dimensions, PlumX i scite](znaczki-metryk.md) BPP dopisuje tylko
w odpowiedziach stron publikacji, na których dany znaczek jest wyświetlany.
Na razie polityka zawiera też
`'unsafe-inline'` i `'unsafe-eval'`, bo szablony używają skryptów i stylów
inline. Strony publiczne są już z tego wyczyszczone, patrz
[Strony publiczne bez skryptów inline](#strony-publiczne-bez-skryptow-inline).

Blok reguł pobierania z wyprzedzeniem (`<script type="speculationrules">`,
patrz [Szybsze przechodzenie między stronami](ogolna.md#pobieranie-z-wyprzedzeniem))
to także skrypt inline — domyślnie dopuszcza go `'unsafe-inline'`. Jeżeli
w swojej polityce usuniesz `'unsafe-inline'` z `script-src`, dopisz tam
`'inline-speculation-rules'`, inaczej przeglądarka zignoruje reguły.
Firefox i Safari tego słowa nie znają (nie obsługują reguł pobierania
z wyprzedzeniem) i piszą w konsoli o „nieprawidłowym hoście” — to tylko
ostrzeżenie, resztę polityki stosują normalnie.

### Raporty ostrej polityki (GlitchTip)

Obecna polityka zawiera `'unsafe-inline'` i `'unsafe-eval'`, więc nie chroni
przed wstrzyknięciem skryptu. Żeby kiedyś je usunąć, trzeba wiedzieć, które
strony jeszcze z nich korzystają. Dlatego BPP dokłada do części odpowiedzi
drugą, **ostrą** politykę, zawsze w trybie tylko raportowania
(`Content-Security-Policy-Report-Only`). Niczego nie blokuje i nie zmienia
działania strony. Przeglądarka sprawdza stronę względem obu polityk
i o każdym naruszeniu ostrej wysyła raport.

Ostra polityka to polityka obowiązująca (domyślna albo
`DJANGO_BPP_CSP_POLICY`, z dodatkami typu Altmetric), w której:

- `script-src` nie ma `'unsafe-inline'` ani `'unsafe-eval'`, za to ma
  `'inline-speculation-rules'` (reguły pobierania z wyprzedzeniem) — tylko
  na stronach, które te reguły zawierają; panel `/admin/` ich nie ma, więc
  Firefox nie ostrzega tam o nieznanym słowie,
- `style-src` zostaje bez zmian, razem z `'unsafe-inline'`. Atrybuty
  `style="…"` są w wielu szablonach i bibliotekach, więc raporty o nich
  zagłuszyłyby raporty o skryptach. Wstrzyknięty styl jest też dużo mniej
  groźny niż wstrzyknięty skrypt.

Kiedy BPP wysyła ostrą politykę:

- tylko na stronach HTML i poza panelem administracyjnym. Domyślnie pomijane
  są ścieżki zaczynające się od `/admin/`, `/admin-dashboard/`,
  `/admin_tools/`, `/grappelli/` i `/api/`,
- tylko w wylosowanej części odpowiedzi, domyślnie 5%. Każda strona ze
  skryptem inline wygeneruje raport, więc pełny ruch szybko zapchałby
  GlitchTip,
- tylko gdy jest adres raportów. Jest nim `DJANGO_BPP_CSP_REPORT_URI`, a gdy
  jest pusty, endpoint bezpieczeństwa GlitchTip wyliczony z
  `SENTRY_CLIENT_DSN`: `https://<host>/api/<projekt>/security/?sentry_key=<klucz>`.
  Bez adresu raportów ostrej polityki nie ma.

Gdy obowiązująca polityka też jest w trybie Report-Only, obie polityki są
w jednym nagłówku `Content-Security-Policy-Report-Only`, rozdzielone
przecinkiem. Specyfikacja CSP traktuje to jak dwa osobne nagłówki. Przy
trybie wymuszającym obowiązująca polityka jest w
`Content-Security-Policy`, a ostra w `Content-Security-Policy-Report-Only`.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DJANGO_BPP_CSP_OSTRA_RAPORTUJ` | `true` | `false` wyłącza ostrą politykę i jej raporty |
| `DJANGO_BPP_CSP_RAPORT_PROCENT` | `5` | procent odpowiedzi z ostrą polityką (`0`–`100`, może być ułamek, np. `0.5`) |
| `DJANGO_BPP_CSP_RAPORT_PROCENT_ADMIN` | `25` | to samo dla panelu administracyjnego (panel jest zgodny z ostrą polityką, raportów jest mało, więc odsetek jest wyższy — rzadko otwierane formularze też ją dostają; `0` wyłącza) |
| `DJANGO_BPP_CSP_PREFIKSY_ADMINA` | `/admin/,/admin-dashboard/,/admin_tools/,/grappelli/` | ścieżki panelu administracyjnego, rozdzielone przecinkami |
| `DJANGO_BPP_CSP_OSTRA_POMIJAJ_PREFIKSY` | `/api/` | ścieżki bez ostrej polityki, rozdzielone przecinkami |

Zmiany w `.env` działają po restarcie serwera aplikacji.

**Jak czytać raporty w GlitchTip.** Raporty trafiają do projektu, do którego
należy `SENTRY_CLIENT_DSN`, jako zgłoszenia typu CSP. Tytuł ma postać
`Blocked '<dyrektywa>' from '<domena>'`, np.
`Blocked 'script-elem' from 'example.com'` dla skryptu z domeny spoza
polityki. Przy skryptach inline i ewaluacji kodu domeny nie ma
(`Blocked 'script-elem' from ''`, `Blocked 'script' from ''`). GlitchTip
grupuje zgłoszenia po tytule, więc wszystkie skrypty inline ze wszystkich
stron lądują w jednym zgłoszeniu. Które to strony i skrypty, widać dopiero
w poszczególnych zdarzeniach: adres strony (`document_uri`), zablokowany
zasób (`blocked_uri`: `inline`, `eval` albo adres), naruszona dyrektywa
(`effective_directive`), początek skryptu (`script_sample`) i numer wiersza.
Raporty wywołane przez rozszerzenia przeglądarki (`chrome-extension`,
`moz-extension`) można zignorować.

Raporty idą przez dyrektywę `report-uri`. BPP nie dodaje `report-to`
z nagłówkiem `Reporting-Endpoints`: GlitchTip przyjmuje raporty tylko
w formacie `report-uri`, a przeglądarki obsługujące `report-to` pomijają
wtedy `report-uri`. Raporty z Chrome by przepadły.

#### Strony publiczne bez skryptów inline {#strony-publiczne-bez-skryptow-inline}

Strony publiczne nie mają już skryptów inline, atrybutów `on…=` ani linków
`javascript:`. Chodzi o strony dostępne bez logowania (także oglądane po
zalogowaniu): stronę główną, przeglądanie uczelni, jednostek, autorów,
źródeł, wydawców i lat, stronę rekordu, ranking autorów, raport autorów
(formularz i wynik), wyszukiwarkę, logowanie i zgłaszanie publikacji,
a także baner odliczania do przerwy technicznej (BPP nadpisuje szablon
`django_countdown/countdown_banner.html` z pakietu django-countdown). Kod jest w plikach statycznych
(`src/bpp/static/bpp/js/`), a dane strony trafiają do niego przez atrybuty
`data-*` albo bloki JSON (`json_script`). Pilnuje tego test
`src/integration_tests/xss/test_csp_bez_inline.py`. Pobiera on strony
publiczne (lista `STRONY_PUBLICZNE` w `src/integration_tests/xss/strony.py`)
jako niezalogowany i jako administrator i nie przepuszcza nowego skryptu
inline. Sprawdza też warianty, których nie opisuje sam adres: wyniki
wyszukiwarki po wysłaniu formularza (każdy typ raportu), formularz
odtworzony z sesji i kolejne kroki kreatora zgłoszeń. Nową stronę publiczną
dopisz do tej listy.

Drugi test, `src/integration_tests/test_csp_ostra_w_przegladarce.py`,
otwiera w Chromium strony autora, źródła, uczelni, logowania i raportu
autorów z ostrą polityką w trybie **wymuszającym**. Sprawdza, że przeglądarka
nie zgłosiła naruszenia ani błędu JavaScriptu i że działają funkcje
przeniesione do plików (pasek ciasteczek, menu prac, baner skrótu
wyszukiwania, pole autora w formularzu raportu, licznik przerwy). Wyłapuje
to, czego nie widać w samym HTML-u: `eval`, handlery wstawiane przez
`innerHTML`, skrypty dokładane w locie.

Pozostałe wyjątki na stronach publicznych (zostaną w raportach ostrej
polityki):

| Skrypt | Gdzie | Dlaczego zostaje |
|---|---|---|
| `<script type="speculationrules">` | każda strona | to nie kod; ostra polityka dopuszcza go przez `'inline-speculation-rules'` |
| `<script type="application/ld+json">` i bloki `json_script` | m.in. rekordy, lata, komunikaty | bloki danych: przeglądarka ich nie wykonuje, CSP ich nie blokuje |

#### Narzędzia dla zalogowanych (poza panelem administracyjnym)

Strony modułów dla zalogowanych redaktorów (ewaluacja, importy, PBN,
deduplikatory, raport slotów, oświadczenia, zapytania DjangoQL, profil
autora i inne spoza `/admin/`) sprawdza ten sam test,
`test_strona_zalogowanych_bez_skryptow_inline`. Lista stron to
`STRONY_ZALOGOWANE` w `src/integration_tests/xss/strony.py`. Strony, które
mają jeszcze skrypty inline, są tam oznaczone `SKRYPTY_INLINE` (oczekiwany
błąd, `strict=True`). Gdy strona zostanie wyczyszczona, test każe zdjąć
oznaczenie, więc lista znanych naruszeń może się tylko kurczyć. Nową stronę
modułu dopisz do tej listy.

Wyczyszczone są już m.in. listy importów i raportów slotów (pusta lista
przekierowuje na formularz po stronie serwera), potwierdzenia w
deduplikatorze źródeł i przemapowaniu prac (`data-confirm`) i wydruki
oświadczeń (`bpp/js/wydruk-automatyczny.js`). Ostra polityka obejmuje też
pozostałe strony modułów. Panel administracyjny też jest z nią zgodny
i dostaje ją częściej (`DJANGO_BPP_CSP_RAPORT_PROCENT_ADMIN`, domyślnie
25%): każdy raport z adresem zaczynającym się od `/admin/` to miejsce do
poprawienia przed wymuszeniem ostrej polityki.

Żaden szablon, także w tych narzędziach i w panelu administracyjnym, nie
używa już składni htmx, którą htmx wykonuje przez `Function()`, czyli dla
CSP przez `eval`: atrybutów `hx-on`, filtrów zdarzeń w `hx-trigger` (np.
`change[target.name]`, `every 30s[…]`), `js:` w `hx-vals` ani `hx-vars`.
Zamiast nich szablon podaje w `hx-trigger` własne zdarzenie, które wysyła
skrypt strony (`htmx.trigger(...)`), a odpowiedź obsługuje nasłuch
`htmx:afterRequest`. Pilnuje tego test
`src/bpp/tests/test_htmx_bez_eval_w_szablonach.py`. Raport
`Blocked 'script' from ''` z `blocked_uri` = `eval` bez pliku i numeru
wiersza, który przychodzi tylko od jednego użytkownika, pochodzi zwykle
z rozszerzenia jego przeglądarki.

### Przejście na tryb wymuszający

1. Zostaw tryb Report-Only na co najmniej kilka dni zwykłej pracy. Ustaw
   `DJANGO_BPP_CSP_REPORT_URI` na adres zbierający raporty, np. własny
   kolektor albo usługę typu report-uri.com. Możesz też przejrzeć konsolę
   przeglądarki na najczęściej używanych stronach: publicznej, wyszukiwania,
   rekordu, panelu administracyjnego i raportów.
2. Jeżeli raporty wskazują zasoby potrzebne do działania strony (np. własny
   skrypt statystyk), dopisz ich domeny. Pełną politykę ustawisz w
   `DJANGO_BPP_CSP_POLICY`. Za punkt wyjścia weź `DOMYSLNA_POLITYKA`
   z `src/django_bpp/csp.py`.
3. Ustaw `DJANGO_BPP_CSP_REPORT_ONLY=false` i zrestartuj serwer aplikacji.
   Nagłówek zmieni się na `Content-Security-Policy`, a przeglądarki zaczną
   blokować zasoby spoza polityki.
4. Po przełączeniu sprawdź najważniejsze strony. W razie problemów wróć do
   `DJANGO_BPP_CSP_REPORT_ONLY=true`. Nie musisz wyłączać CSP całkowicie.

Jeżeli serwer WWW (np. nginx) sam ustawia nagłówek CSP, wyłącz nagłówek
z aplikacji: `DJANGO_BPP_CSP_ENABLED=false`.

## Logowanie przez Microsoft (Office 365 / Entra ID)

Logowanie kontem Microsoft wymaga opcjonalnego pakietu `django_microsoft_auth`
(`uv sync --extra office365`) i włącza się po ustawieniu w pliku `.env`
zmiennych `MICROSOFT_AUTH_CLIENT_ID` oraz `MICROSOFT_AUTH_CLIENT_SECRET`.

| Zmienna | Opis |
|---------|------|
| `MICROSOFT_AUTH_CLIENT_ID` | Identyfikator aplikacji zarejestrowanej w Entra ID. |
| `MICROSOFT_AUTH_CLIENT_SECRET` | Sekret tej aplikacji. |
| `MICROSOFT_AUTH_TENANT_ID` | **Zalecany.** Identyfikator katalogu (GUID) albo jego domena, np. `uczelnia.onmicrosoft.com`. |
| `MICROSOFT_AUTH_LINK_BY_EMAIL` | Domyślnie `False`. Patrz niżej. |
| `MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING` | Domyślnie `False`. Dotyczy tylko trybu bez konkretnego katalogu. Patrz niżej. |
| `MICROSOFT_AUTH_UPN_JAKO_EMAIL` | Domyślnie `False`. Konto bez adresu e-mail dopasowuj po UPN. Patrz niżej. |
| `MICROSOFT_AUTH_EXTRA_SCOPES` | Dodatkowe zakresy OAuth (opcjonalnie). |

### Zalecany konkretny katalog (tenant)

Zalecamy ustawienie `MICROSOFT_AUTH_TENANT_ID` na katalog uczelni. Wtedy BPP
przyjmuje wyłącznie tokeny wystawione przez ten katalog i sprawdza claimy
`iss` i `tid` tokenu. Identyfikator katalogu znajdziesz w portalu Azure:
*Microsoft Entra ID → Przegląd → Identyfikator dzierżawy*.

Jeżeli ustawiono `MICROSOFT_AUTH_CLIENT_ID`, a `MICROSOFT_AUTH_TENANT_ID` jest
pusty albo ma wartość `common`, `organizations` lub `consumers`, BPP
**uruchomi się normalnie**, ale logowanie działa w trybie wielokatalogowym:

- przez logowanie Microsoft przejdą konta z dowolnego katalogu Entra ID
  (dla `common` i `consumers` także prywatne konta Microsoft), o ile
  rejestracja aplikacji w Entra ID na to pozwala; BPP nie sprawdza, z którego
  katalogu pochodzi token,
- logują się **wyłącznie konta Microsoft już powiązane** z kontem BPP;
  BPP nie zakłada nowych kont i nie wiąże kont po adresie e-mail (także
  zwykłych kont bez uprawnień), bo w tym trybie adresu e-mail z tokenu nie da
  się zweryfikować; użytkownik niepowiązanego konta zobaczy komunikat
  „Konto Microsoft nie jest powiązane z kontem w BPP — skontaktuj się
  z administratorem”, a administrator może powiązać konto ręcznie w module
  administracyjnym (*Microsoft accounts*),
- `MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING=True` przywraca w tym trybie
  zakładanie nowych kont i wiązanie po e-mailu według zasad opisanych niżej
  (konta z uprawnieniami lub hasłem lokalnym nadal nie są wiązane
  automatycznie) — używaj tylko świadomie,
- `manage.py check` zgłasza ostrzeżenie `bpp.W201`, a superuser po każdym
  zalogowaniu widzi komunikat z tą samą podpowiedzią.

Aby usunąć ostrzeżenie i przywrócić zwykłe zakładanie oraz wiązanie kont,
ustaw `MICROSOFT_AUTH_TENANT_ID` (GUID albo domena katalogu) i zrestartuj
serwer aplikacji.

### Wiązanie kont Microsoft z istniejącymi kontami BPP {#wiazanie-kont-microsoft}

Przy pierwszym logowaniu kontem Microsoft BPP szuka użytkownika o tym samym
adresie e-mail (bez rozróżniania wielkości liter). Token bez adresu e-mail
oraz adres pasujący do więcej niż jednego użytkownika powodują odrzucenie
logowania. Domyślnie (`MICROSOFT_AUTH_LINK_BY_EMAIL=False`) **nie**
powiąże automatycznie konta Microsoft z istniejącym użytkownikiem, który:

- ma uprawnienia administracyjne (`is_staff` lub `is_superuser`), albo
- ma ustawione lokalne hasło do BPP.

Takie logowanie zostanie odrzucone. Administrator może powiązać konto ręcznie
w module administracyjnym (*Microsoft accounts*), albo — jeżeli adresy e-mail
w katalogu są w pełni zaufane — ustawić `MICROSOFT_AUTH_LINK_BY_EMAIL=True`.
Przy skonfigurowanym konkretnym katalogu zwykłe konta bez hasła lokalnego oraz
nowi użytkownicy są wiązani/zakładani automatycznie, jak dotychczas (w trybie
wielokatalogowym — patrz wyżej).

#### Konta bez adresu e-mail (UPN zamiast e-maila)

Konto Microsoft 365 bez skrzynki pocztowej nie ma adresu e-mail, więc token
nie zawiera claimu `email` i BPP domyślnie odrzuca jego pierwsze logowanie
(komunikat „Konto Microsoft nie ma adresu e-mail…”). Takie konto można
powiązać ręcznie albo ustawić `MICROSOFT_AUTH_UPN_JAKO_EMAIL=True`. Wtedy,
gdy token nie ma adresu e-mail, BPP używa w jego miejsce nazwy logowania
(UPN, claim `preferred_username`, np. `jan.kowalski@uczelnia.edu.pl`):

- tylko przy skonfigurowanym konkretnym katalogu (`MICROSOFT_AUTH_TENANT_ID`);
  w trybie wielokatalogowym ustawienie nie działa,
- tylko gdy UPN ma postać adresu e-mail; inaczej logowanie jest odrzucane
  jak dotąd,
- dopasowanie przebiega według zasad opisanych wyżej (bez rozróżniania
  wielkości liter; odmowa przy kilku pasujących kontach i — bez
  `MICROSOFT_AUTH_LINK_BY_EMAIL` — przy kontach z uprawnieniami lub hasłem
  lokalnym),
- nowo zakładane konto dostaje UPN jako adres e-mail; jeżeli pod tym adresem
  nie ma skrzynki, powiadomienia e-mail z BPP do tej osoby nie dojdą,
- adres e-mail w tokenie, gdy jest, zawsze ma pierwszeństwo przed UPN.

Włączaj tę opcję, gdy UPN-y w katalogu uczelni są zarządzane przez uczelnię
i odpowiadają adresom wpisanym przy kontach w BPP.

Konta Microsoft **już powiązane** z użytkownikiem BPP logują się bez zmian.
Po aktualizacji użytkownicy zalogowani przez Microsoft muszą jednorazowo
zalogować się ponownie (zmieniła się nazwa backendu uwierzytelniania).
