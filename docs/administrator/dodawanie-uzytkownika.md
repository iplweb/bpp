# Dodawanie i blokowanie użytkowników

Ta strona opisuje, jak założyć konto nowej osobie, nadać jej uprawnienia,
pomóc z hasłem i zablokować konto osobie, która kończy współpracę.

## Kto może zakładać konta

Konta zakłada **superużytkownik** albo osoba, która ma dostęp do modułu
redagowania i należy do grupy **„administracja”**. Osoba z grupy
„administracja” nie może nadać statusu superużytkownika ani zmieniać kont
superużytkowników — także ich blokować. To robi wyłącznie superużytkownik.

Jeśli uczelnia korzysta z logowania instytucjonalnego (LDAP, Keycloak,
Microsoft 365), konto może powstać samo przy pierwszym logowaniu. Wtedy
wystarczy nadać mu uprawnienia. Zobacz
[Metody logowania](metody-logowania.md).

## Krok 1: login i hasło

1. W module redagowania wybierz z górnego menu **Administracja →
   Użytkownicy**.

    ![Menu Administracja z pozycją Użytkownicy](../images/administrator/dodawanie-uzytkownika/01-menu-administracja.png)

2. Kliknij **Dodaj użytkownik**. Sprawdź najpierw na liście, czy ta osoba nie
   ma już konta.

    ![Lista użytkowników z przyciskiem „Dodaj użytkownik”](../images/administrator/dodawanie-uzytkownika/02-dodaj-uzytkownika.png)

3. Wpisz login (**Nazwa użytkownika**), np. pierwszą literę imienia
   i nazwisko, oraz dwa razy to samo hasło. Pole **Uwierzytelnianie oparte na
   haśle** zostaw tak, jak jest. Kliknij **Zapisz i kontynuuj edycję**.
   Najlepiej wpisz login małymi literami: przy logowaniu hasłem BPP **wielkość
   liter w loginie ma znaczenie** (`jkowalski` i `JKowalski` to różne konta).

    ![Formularz nowego konta: login, hasło, potwierdzenie hasła i przycisk „Zapisz i kontynuuj edycję”](../images/administrator/dodawanie-uzytkownika/03-login-i-haslo.png)

Hasło musi spełniać reguły wypisane pod polem, m.in. mieć co najmniej
15 znaków ([polityka haseł](zaawansowane.md#polityka-haseł)). Najłatwiej użyć
kilku niezwiązanych ze sobą słów.

!!! warning "Nie wybieraj „Wyłączone”"
    Konto z wyłączonym uwierzytelnianiem hasłem nie może zalogować się
    hasłem ani użyć odnośnika „Zapomniałem/am hasła”. Wybierz tę opcję tylko
    dla osób, które logują się wyłącznie przez logowanie instytucjonalne.

## Krok 2: dane i uprawnienia

Po zapisaniu otwiera się pełny formularz konta.

1. W sekcji **Informacje osobiste** wpisz imię, nazwisko i **adres e-mail**.
   Adres jest potrzebny: na niego przychodzi odnośnik do ustawienia hasła,
   nim też wypełnia się pole „Email” w formularzu zgłoszenia publikacji.

    ![Sekcja „Informacje osobiste” z polem „Adres e-mail”](../images/administrator/dodawanie-uzytkownika/04-dane-osobowe.png)

2. W sekcji **Uprawnienia** zaznacz **W zespole**, jeśli osoba ma wchodzić do
   modułu redagowania. Na liście **Dostępne grupy** kliknij grupę
   i strzałką w prawo przenieś ją do **Wybrane grupy**.

    ![Sekcja „Uprawnienia”: pole „W zespole” i wybrane grupy konta](../images/administrator/dodawanie-uzytkownika/05-uprawnienia.png)

3. W sekcji **Dostęp do uczelni** wskaż uczelnię. Puste pole oznacza dostęp
   do wszystkich uczelni w tej instalacji.

    ![Sekcja „Dostęp do uczelni” z wybraną uczelnią](../images/administrator/dodawanie-uzytkownika/06-dostep-do-uczelni.png)

4. Kliknij **Zapisz**. Konto pojawi się na liście razem z grupami.

    ![Lista użytkowników z nowym kontem](../images/administrator/dodawanie-uzytkownika/07-konto-na-liscie.png)

### Jakie grupy wybrać

| Osoba | W zespole | Grupy |
|---|---|---|
| Wprowadza i poprawia publikacje | tak | „wprowadzanie danych” |
| Obsługuje też zgłoszenia publikacji | tak | „wprowadzanie danych”, „zgłoszenia publikacji” |
| Ogląda raporty | nie | „generowanie raportów” |
| Zakłada konta innym osobom | tak | „administracja” i grupy potrzebne do jej pracy |
| Zgłasza publikacje i edytuje swój profil | nie | żadna |

Gdy nowa osoba ma mieć **takie same uprawnienia jak ktoś inny**, sprawdź na
liście użytkowników kolumnę **Lista grup** tej drugiej osoby i przepisz te
same grupy. Porównaj też pole „W zespole” i kolumnę „Status
superużytkownika”.

Grupy „administracja”, „web”, „dane systemowe” i „raporty” dają w praktyce
uprawnienia administratora. Zanim je nadasz, przeczytaj
[Grupy uprawnień](grupy-uprawnien.md).

### Powiązanie z autorem

Jeśli osoba jest autorem publikacji, jej konto zwykle samo połączy się
z rekordem autora przy pierwszym wejściu na „Mój profil”. Gdy się to nie uda,
wskaż autora w sekcji **Powiązanie z autorem** — zobacz
[Powiązanie konta użytkownika z autorem](../redaktor/autorzy.md#powiązanie-konta-użytkownika-z-autorem).

## Krok 3: hasło nowej osoby

Najbezpieczniej, gdy nowa osoba **sama ustawi hasło** i nikt inny go nie zna:

1. Przekaż jej adres strony BPP i login, dokładnie tak, jak go zapisano
   (wielkość liter ma znaczenie). Hasła z kroku 1 nie wysyłaj.
2. Na stronie logowania niech kliknie **„Zapomniałem/am hasła.”** i wpisze
   adres e-mail podany w koncie.
3. Dostanie wiadomość z odnośnikiem do ustawienia hasła. Jeśli jej nie widać,
   niech sprawdzi spam i poprosi o sprawdzenie adresu w koncie.

Jeśli wiadomości z systemu nie dochodzą, przekaż hasło tymczasowe z kroku 1
telefonicznie lub osobiście i poproś o zmianę zaraz po zalogowaniu. Administrator
serwera sprawdzi konfigurację poczty — zobacz
[Poczta wychodząca](zaawansowane.md#poczta-wychodzaca).
Superużytkownik może **wymusić zmianę hasła** przy najbliższym wejściu na
stronę — zobacz
[Wymuszenie zmiany hasła](zaawansowane.md#wymuszenie-zmiany-hasła).

Gdy ktoś później zapomni hasła, a reset e-mailem zawodzi, otwórz jego konto
i przy polu **Hasło** kliknij **Zresetuj hasło**.

## Blokowanie konta

Konta osoby, która kończy współpracę, **nie usuwaj — zablokuj je**. Historia
jej zmian zostanie w systemie.

1. Otwórz **Administracja → Użytkownicy** i kliknij login tej osoby.
2. W sekcji **Uprawnienia** odznacz **Aktywny** i kliknij **Zapisz**.

    ![Sekcja „Uprawnienia” z odznaczonym polem „Aktywny”](../images/administrator/dodawanie-uzytkownika/08-dezaktywacja.png)

Od tej chwili osoba nie zaloguje się ani nie zresetuje hasła. Ponowne
zaznaczenie **Aktywny** przywraca konto.

Blokada po wielu nieudanych próbach logowania to co innego: zdejmuje ją
akcja **„Odblokuj logowanie”** na liście użytkowników.
