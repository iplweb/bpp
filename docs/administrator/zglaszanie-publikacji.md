# Zgłaszanie publikacji

## Proces

!!! note

    Jednym z założeń systemu BPP jest najwyższa jakość danych przechowywanych w bazie. Pracownicy
    naukowi instytucji mogą zgłaszać swoje publikacje, jednak nie jest to proces jednoznaczny z dopisaniem
    pracy do bazy. Zgłoszenia publikacji mogą być przeglądane i weryfikowane przez bibliotekarzy i w następnej
    kolejności mogą do bazy zostać dopisane. Bez założenia loginu i przypisania uprawnień pracownik naukowy
    nie jest w stanie dopisywać żadnych rekordów do bazy.


Moduł "zgłoś publikację" umożliwia zgłaszanie publikacji użytkownikom nie mającym loginu do systemu, np
pracownikom naukowym uczelni.

![Przycisk „Masz nową publikację? Zgłoś ją do bazy!” na stronie głównej](../images/uzytkownik/zgloszenie-publikacji/01-strona-glowna.png)

Formularz ma kilka kroków: **Rodzaj** (artykuł, książka / monografia,
rozdział, inne), **Dostęp** (otwarty — zgłaszający poda link albo DOI;
ograniczony — dołączy plik PDF), **Dane** (tytuł, rok, link lub DOI,
e-mail), **Autorzy** (autor z bazy z jednostką i dyscypliną albo autor
spoza BPP wpisany tekstem) i — zależnie od rodzaju pracy i ustawień
uczelni — **Płatności**. Aktualne zrzuty ekranu i opis
krok po kroku: [Jak zgłosić nową publikację](../uzytkownik/zgloszenie-publikacji.md).

Jak redaktor obsługuje zgłoszenia (lista, import, zwrot do autora, usuwanie):
[Obsługa zgłoszeń publikacji](../redaktor/obsluga-zgloszen.md).

## Uprawnienia

Listę zgłoszeń widzą osoby z grupy **„zgłoszenia publikacji”** (i superużytkownicy).
Do dopisywania prac na podstawie zgłoszeń (importer, ręczne dodanie rekordu) potrzebna jest
dodatkowo grupa **„wprowadzanie danych”**. Grupy nadajemy w Redagowanie -> Administracja -> Użytkownicy.

## Powiadamianie redaktorów

Po wysłaniu zgłoszenia system wysyła e-mail do osób obsługujących zgłoszenia.
Adresatów wybiera w tej kolejności: obsługujący zgłoszenia dla wydziału autora
(Redagowanie -> Administracja -> Obsługa zgłoszeń prac - wydziały), a gdy ich nie
ma, wszyscy z grupy "zgłoszenia publikacji", a gdy ta grupa jest pusta, wszyscy
z grupy "wprowadzanie danych".

Szczegóły, przykłady i konfiguracja dla instalacji obsługującej kilka uczelni:
[Powiadomienia o zgłoszeniach publikacji](powiadomienia-o-zgloszeniach.md).

## Zwracanie zgłoszenia

W przypadku, gdyby zgłoszenie wymagało poprawek, po wejściu w nie w module redagowania (Redagowanie -> Wprowadzanie danych
-> Zgłoszenia publikacji -> tytuł zgłoszenia) szukamy przycisku "Zwróć do autora", który znajduje się na belce nad
formularzem. Po kliknięciu możemy wpisać powód zwrócenia zgłoszenia. Autor otrzyma e-mail z powodem zwrócenia
zgłoszenia oraz z linkiem do edycji zgłoszenia. Gdy je zatwierdzi, redaktorzy otrzymają powiadomienie wg reguł jak wyżej.
Szczegóły: [Obsługa zgłoszeń publikacji](../redaktor/obsluga-zgloszen.md).

## Wyłączanie formularza i wymaganie zalogowania

W [edycji danych uczelni](../redaktor/uczelnia.md) opcja **„Pokazuj opcję 'Zgłoś nową publikację'”**
decyduje, komu pokazywać przycisk zgłaszania na stronie głównej: **„zawsze”**, **„tylko dla
zalogowanych”** albo **„nigdy”**. Opcja jest na zakładce **„Redakcja”**, w sekcji **„Zgłaszanie publikacji”**.

![Opcja „Pokazuj opcję 'Zgłoś nową publikację'” na zakładce „Redakcja” danych uczelni](../images/administrator/zglaszanie-publikacji/01-widocznosc-przycisku.png)

Ta opcja steruje tylko widocznością przycisku. Żeby **wymagać zalogowania** przed wypełnieniem
formularza (także gdy ktoś wejdzie na niego bezpośrednim linkiem), zaznacz w tej samej sekcji
**„Zgłaszanie publikacji”** (1 na zrzucie poniżej) pole **„Wymagaj zalogowania użytkownika dla formularza zgłaszania
publikacji”** — niezalogowani zostaną przekierowani na stronę logowania. Przy włączonej
integracji z [LDAP (ActiveDirectory)](zaawansowane.md#konfiguracja-ldap-activedirectory)
użytkownicy logują się kontem sieci intranet — nie trzeba każdemu zakładać loginu i hasła.

## Dyscypliny autorów bez przypisania na rok publikacji

Ustawienie uczelni **„Formularz zgłaszania prac: podpowiadaj dyscypliny
autorom bez przypisania”** (moduł redagowania → Uczelnia → sekcja
„Podpowiadanie dyscyplin”, domyślnie zaznaczone) decyduje, co formularz
pokazuje dla autora uczelni, który **nie ma przypisanej dyscypliny na rok
publikacji**:

- **zaznaczone** — lista „Dyscyplina” podpowiada jego dyscypliny
  z wcześniejszego roku (a gdy nie miał ich nigdy — typowe dla uczelni);
  zgłaszający może wybrać jedną z nich jako **propozycję dla redakcji**;
- **odznaczone** — lista pokazuje tylko *„Brak przypisania dla roku …”*,
  a formularz przyjmuje wyłącznie dyscyplinę przypisaną autorowi na rok
  publikacji; autorowi bez przypisania pole zostaje puste.

Wysłanie zgłoszenia nigdy nie zmienia dyscyplin autora. Przypisanie na rok
publikacji może założyć dopiero importer publikacji przy zatwierdzaniu
zgłoszenia — o tym decyduje osobne ustawienie **„Importer prac: dopisuj
autorom brakujące dyscypliny”** (zob. [Importer
publikacji](importer-publikacji.md)). Ustawienia są niezależne: można np.
nie pozwalać zgłaszającym proponować dyscyplin, a redakcji — pozwolić
przypisywać je w importerze.

## Wymaganie wpisania informacji o opłatach za publikację

To, czy formularz pyta o opłaty, ustawiamy osobno dla każdego rodzaju pracy. W [edycji danych
uczelni](../redaktor/uczelnia.md), w sekcji **„Zgłaszanie publikacji”**, są pola
**„Wymagaj informacji o opłatach: artykuł”**, **„… monografia”**, **„… rozdział”**
i **„… inne”** (2 na zrzucie). Dla rodzajów bez zaznaczonego pola krok płatności jest
pomijany. Domyślnie formularz pyta o opłaty za artykuły i monografie.

![Sekcja „Zgłaszanie publikacji” w danych uczelni: wymaganie zalogowania i pytania o opłaty](../images/administrator/zglaszanie-publikacji/02-zglaszanie-publikacji.png)
