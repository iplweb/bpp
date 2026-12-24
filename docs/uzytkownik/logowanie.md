# Nie mogę się zalogować

Do przeglądania i wyszukiwania w BPP konto nie jest potrzebne. Logowanie
przydaje się do edycji swojej strony autora, pobierania list publikacji
w Wordzie/Excelu i — jeśli uczelnia tak ustawiła — do raportów.

## Gdzie się logować

W górnym menu kliknij **zaloguj → logowanie** (konto w BPP).

![Menu „zaloguj” z pozycją „logowanie”](../images/uzytkownik/logowanie/01-menu-zaloguj.png)

- Jeśli w menu jest **„logowanie instytucjonalne”**, Twoja uczelnia
  używa wspólnego konta (tego samego co do poczty czy systemu uczelnianego).
  Wtedy loguj się nim, a hasło zmieniasz **w systemie uczelni, nie w BPP**.
- **„redagowanie”** to wejście dla redaktorów BPP — autorzy i czytelnicy
  go nie potrzebują.

Konto w BPP zakłada redaktor albo administrator BPP na Twojej uczelni
(zwykle w bibliotece) — samodzielnej rejestracji nie ma.

## Logowanie przez ORCID / konto uczelniane (SSO) {#orcid-sso}

- **„logowanie instytucjonalne”** przenosi Cię na uczelnianą stronę
  logowania (to samo konto co np. do poczty). Po zalogowaniu wracasz do BPP.
- **„logowanie ORCID”** (albo zielony przycisk **„Zaloguj się przez
  ORCID”** pod formularzem) loguje przez Twoje konto ORCID — ale tylko
  wtedy, gdy wcześniej połączyłeś ORCID ze swoim kontem BPP.

**Konto nie jest połączone?** Jeśli masz hasło do BPP, zaloguj się przez
**zaloguj → logowanie BPP**, otwórz **konto → mój profil** i na dole strony
kliknij **„Połącz konto z SSO”** albo **„Połącz konto z ORCID”**. Potwierdź
hasło BPP i zaloguj się na stronie uczelni lub ORCID — od tej pory przycisk
działa. Jeśli hasła do BPP nie masz albo logowanie uczelniane „przechodzi”,
a mimo to zostajesz niezalogowany, napisz do administratora BPP — szczegóły
dla administratora: [Metody logowania](../administrator/metody-logowania.md).

## Nie pamiętam hasła {#nie-pamietam-hasla}

1. Na stronie logowania kliknij **„Zapomniałem/am hasła.”**

    ![Formularz logowania z odnośnikiem „Zapomniałem/am hasła.”](../images/uzytkownik/logowanie/02-logowanie.png)

2. Wpisz **adres e-mail zapisany w Twoim koncie BPP** i kliknij
   **„Zresetuj moje hasło”**.

    ![Formularz resetu hasła z polem „Adres e-mail”](../images/uzytkownik/logowanie/03-reset-hasla.png)

3. Otwórz wiadomość z BPP i kliknij link — ustawisz nowe hasło.

!!! tip "Mail nie przychodzi?"
    Sprawdź folder **spam**. Jeśli i tam go nie ma, konto ma zapisany inny
    adres albo nie ma go wcale — napisz do redaktora BPP. Ze względów
    bezpieczeństwa strona nie mówi, czy podany adres istnieje w bazie.

Nowe hasło musi być **długie** (domyślnie co najmniej 15 znaków), nie może
powtarzać poprzednich haseł ani pochodzić z list haseł, które wyciekły
z innych serwisów. Najłatwiej: kilka przypadkowych słów, np.
`kawa-rower-zegar-sosna`.

## Logowanie dwuskładnikowe (2FA) {#2fa}

Po włączeniu BPP oprócz hasła prosi o kod z telefonu albo klucz sprzętowy.
Samo hasło, nawet wykradzione, nie wystarczy wtedy do zalogowania.

Administrator może wymagać 2FA — wtedy po podaniu hasła BPP od razu otworzy
stronę, na której dodasz aplikację albo klucz (kroki 2 i 3 poniżej).

**Włączenie:**

1. Otwórz **konto → mój profil** i w części **„Logowanie dwuskładnikowe”**
   kliknij **„Włącz logowanie dwuskładnikowe”**. Podaj hasło.
2. Wybierz:
    - **„Sparuj aplikację”** — zeskanuj kod QR w aplikacji (Google
      Authenticator, Microsoft Authenticator, Aegis…) i przepisz kod, który
      pokaże, albo
    - **„Dodaj klucz”** — nazwij klucz (np. YubiKey), włóż go do portu USB
      i dotknij, gdy zacznie migać.
3. Zapisz lub wydrukuj **10 kodów zapasowych**. BPP pokazuje je tylko raz.
   Każdy zastępuje telefon lub klucz przy jednym logowaniu.

Najlepiej mieć i aplikację, i klucz — wtedy utrata jednego nie blokuje konta.
Kluczy może być kilka, najwyżej 20 na koncie.

**Logowanie:** po podaniu hasła BPP samo wybiera sposób:

- masz klucz — przeglądarka od razu o niego poprosi, wystarczy go dotknąć.
  Jeśli nie poprosi, kliknij **„Użyj klucza sprzętowego”**. Nie masz go pod
  ręką? Link pod spodem otwiera pole na kod z aplikacji albo kod zapasowy;
- masz tylko aplikację — wpisz kod w sześć kratek. Po szóstej cyfrze wyśle
  się sam. Kod zapasowy wpiszesz po kliknięciu **„Mam kod zapasowy”**.

**Zgubiony telefon lub klucz:** zaloguj się kodem zapasowym, a potem w profilu
sparuj nowy telefon albo usuń zgubiony klucz. Nie masz też kodów? Napisz do
administratora BPP — może wyłączyć 2FA na Twoim koncie.

**Kod nie działa?** Każdy kod działa raz i zmienia się co 30 sekund. Jeśli
kolejne też są odrzucane, włącz w telefonie automatyczne ustawianie czasu.

## „Konto tymczasowo zablokowane”

Po **10 nieudanych próbach** logowania BPP blokuje logowanie na to konto
z Twojego komputera.

![Strona „Konto tymczasowo zablokowane”](../images/uzytkownik/logowanie/04-blokada.png)

- Blokada znika sama po **godzinie bez prób logowania** — każda kolejna
  próba liczy ten czas od nowa, więc po prostu odczekaj.
- W tym czasie możesz [zresetować hasło](#nie-pamietam-hasla) — po
  ustawieniu nowego zaloguj się, gdy minie godzina.
- Pilna sprawa? Administrator BPP może zdjąć blokadę od razu.

## „Brak powiązania z autorem”

Zalogowałeś się, ale w **konto → mój profil** widzisz ten komunikat:

![Mój profil z komunikatem „Brak powiązania z autorem”](../images/uzytkownik/logowanie/05-brak-powiazania.png)

Twoje konto nie jest połączone z Twoim rekordem autora w bazie, więc nie
możesz edytować swojej strony autora. Napisz do redaktora BPP i podaj swoje
**imię, nazwisko i jednostkę** (albo link do swojej strony autora w BPP)
— powiązanie ustawia redaktor.

Co możesz zrobić po powiązaniu: [Mój profil autora](moj-profil-autora.md).
