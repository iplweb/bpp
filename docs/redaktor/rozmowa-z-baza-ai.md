# Rozmowa z bazą (AI)

Czat z bazą pozwala szukać w BPP zwykłymi zdaniami. Gdy czegoś nie wiadomo,
np. o którego Kowalskiego chodzi, BPP dopyta. Wyniki można potem zawężać
kolejnymi wiadomościami.

!!! note "Wersja BETA"
    Czat działa obok dotychczasowych wyszukiwań i niczego w nich nie zmienia.
    Widzą go redaktorzy (grupa „wprowadzanie danych”) i superużytkownicy,
    gdy uczelnia ma [skonfigurowane AI](#wlaczanie).

## Jak zacząć

1. Zaloguj się i wybierz w menu **„szukaj” → „czatem z bazą (BETA)”**.
2. Za pierwszym razem przeczytaj, co BPP wysyła do AI i co zapisuje, i kliknij
   **„Akceptuję i przechodzę do czatu”**.
3. Kliknij jeden z przykładów albo napisz własne pytanie. **Enter** wysyła,
   **Shift+Enter** zaczyna nowy wiersz.

![Nowa rozmowa: przykładowe pytania, lista dotychczasowych rozmów i pole na wiadomość](../images/redaktor/rozmowa-z-baza/01-start.png)

## O co można pytać

| Czego szukasz | Przykład | Co dostaniesz |
|---|---|---|
| prace osoby | „znajdź prace Kowalskiego” | pytanie, o którą osobę chodzi, potem listę prac |
| prace na temat | „prace o cukrzycy po angielsku” | liczbę prac i najnowsze z nich |
| braki do uzupełnienia | „publikacje z 2024 roku bez DOI” | listę prac do poprawienia |
| osoby | „autorzy bez ORCID, którzy opublikowali coś w 2024 roku” | listę osób |
| ranking | „najczęściej cytowani autorzy od 2022 roku” | przycisk otwierający ranking autorów |
| zestawienie | „ile prac miał każdy wydział w latach 2021–2024” | przycisk otwierający tabelę krzyżową |
| kilka liczb naraz | „suma punktów, suma IF i liczba prac za 100, 140 i 200 punktów dla Kliniki Kardiologii z lat 2021–2026” | gotowe liczby policzone przez BPP (każda praca raz) oraz linki do listy tych prac i do tabeli krzyżowej |
| jak coś zrobić w BPP | „jak scalić zdublowanych autorów”, „gdzie jest ranking autorów”, „co to jest slot” | krótką wskazówkę z drogą w menu i linkiem do dokumentacji |

Gdy do nazwiska pasuje kilka osób, wybierz właściwą z listy. BPP pokazuje przy
nich jednostkę i liczbę prac.

![Pytanie, o którego Kowalskiego chodzi, z listą osób do wyboru](../images/redaktor/rozmowa-z-baza/02-ktora-osoba.png)

Następną wiadomością możesz zawęzić wynik, np. „tylko od 2022”, a potem
„a po angielsku?”. Nie trzeba powtarzać całego pytania.

![Dialog w czacie: trzy kolejne pytania o wydziały, po lewej lista rozmów](../images/redaktor/rozmowa-z-baza/05-dialog-tabele.png)

O rzeczy ocenne, np. „najlepsze prace”, BPP dopyta: według czego wybrać.

![Dialog w czacie: dopytanie o najlepsze prace i wynik po wyborze](../images/redaktor/rozmowa-z-baza/06-dialog-dopytanie.png)

### Pytania o obsługę BPP {#pomoc}

Czat odpowiada też na pytania, jak coś zrobić w BPP i co znaczy dane pojęcie.
Odpowiedź to krótka wskazówka; pod nią BPP dopisuje drogę w menu i link
do właściwej strony, a przy opisach kolejnych kroków link **„Więcej
w dokumentacji”**. Gdy strona jest na Twojej uczelni wyłączona albo wymaga
uprawnień, których nie masz, BPP napisze to zamiast linku.

Tak samo działa to w wyszukiwaniu **„własnymi słowami”**. Wskazówka powstaje
z dokumentacji BPP i nie pochodzi z bazy, więc nie ma przy niej wyników ani
przycisku „Jak szukano”.

## Wyniki

![Wyniki rozmowy: liczba prac, najnowsze pięć, przycisk do pełnej listy i zapytanie](../images/redaktor/rozmowa-z-baza/03-wyniki.png)

- **„Pokaż wszystkie”** otwiera pełną listę, którą można pobrać do pliku.
- **„Otwórz w edytorze zapytań”** pozwala poprawić zapytanie ręcznie.
- **„Jak szukano”** pokazuje zapytanie ułożone przez AI. Zajrzyj tam, zanim
  użyjesz wyników: liczby i prace pochodzą z BPP, ale AI mogło źle zrozumieć
  pytanie.

Czat niczego w bazie nie zmienia ani nie usuwa. Tematu szuka w tytułach
i słowach kluczowych, a nie w treści plików PDF.

Twoje rozmowy są na liście po lewej stronie i można do nich wracać. Pod
odpowiedziami widać liczbę tokenów, czyli jednostek, w których rozliczane jest
AI; przycisk **„Ukryj tokeny”** je chowa.

## Zła odpowiedź lub problem

- Kliknij **„Zła odpowiedź”** pod odpowiedzią. Możesz dopisać, co było nie tak,
  i wysłać to do pomocy BPP.
- Możesz też napisać w rozmowie np. „zgłoś twórcom, że na liście brakuje
  kolumny z autorami”. AI przygotuje treść, a Ty ją sprawdzisz i wyślesz.

Zgłoszenie idzie mailem do pomocy BPP z linkiem do rozmowy. Odpowiedź przyjdzie
na adres e-mail z Twojego konta.

## Co trafia do AI {#dane}

Do dostawcy modelu BPP wysyła wiadomości z rozmowy, ułożone zapytania, liczbę
wyników i opis budowy bazy (nazwy pól i wartości list, np. języki, konferencje,
tytuły książek). Może też dosłać podobne nazwy czasopism, jednostek, wydawców
i konferencji.

BPP **nie wysyła** Twojego loginu, znalezionych prac ani listy osób do wyboru.
Czat niczego w bazie nie doda, nie zmieni ani nie usunie.

Numery PESEL, numery kont i kart, adresy e-mail i adresy IP BPP zasłania przed
wysłaniem: w rozmowie zobaczysz np. `[pesel]`. Oryginał nie jest też zapisywany.
Tak samo działa zwykłe wyszukiwanie AI. Pracy ani osoby nie da się więc szukać
po adresie e-mail. Filtr rozpoznaje PESEL wpisany jako 11 cyfr bez odstępów.
Informacji o zdrowiu i innych danych poufnych nie rozpozna, więc ich nie wpisuj.

## Dla administratora

### Włączanie {#wlaczanie}

Model, klucz API i limity ustawia superużytkownik:
**Uczelnia → zakładka „AI” → „Wyszukiwanie AI”**. Bez skonfigurowanego modelu
w miejscu czatu widać instrukcję konfiguracji.

W tym samym miejscu są dwa pola wyboru: **„Szukanie własnymi słowami”**
i **„Czat z bazą (BETA)”**. Odznaczona funkcja znika z menu „szukaj” w tej uczelni,
a druga działa dalej. Zapisane rozmowy zostają i wracają po ponownym włączeniu.
Ustawienie **„Wyszukiwanie AI” → „wyłączone”** ukrywa obie.

### Limity kosztów {#limity}

BPP sprawdza limity przed każdym pytaniem do modelu. Pytania jednej osoby idą po
kolei: gdy poprzednie jeszcze trwa, następne czeka na nie do 15 sekund, a potem
BPP prosi, żeby spróbować ponownie.

| Limit | Domyślnie | Kogo zatrzymuje |
|---|---|---|
| dzienny na osobę | 2 zł | jedną osobę do końca dnia |
| dzienny | 10 zł | wszystkich do końca dnia |
| miesięczny | 50 zł | wszystkich do końca miesiąca |

Administrator serwera może ustawić inne wartości domyślne. Koszt w złotych widzą
tylko superużytkownicy, pozostali widzą liczbę tokenów.

### Przeglądanie rozmów

Superużytkownik ma w panelu administracyjnym **„Administracja” → „Rozmowy
z AI”** wszystkie rozmowy użytkowników. Użytkownicy wiedzą o tym z informacji,
którą akceptują przed pierwszą rozmową.

- Wyszukiwarka szuka w treści rozmów, loginie i nazwisku.
- Filtr **„co poszło źle”** pokazuje rozmowy ze złą oceną, bez odpowiedzi
  i takie, w których AI poprawiało zapytanie.
- Akcja **„Pobierz zaznaczone rozmowy (JSON, do analizy)”** zapisuje je do pliku.
- **„Oznaczona przez AI”** to nadużycie, np. wulgaryzmy albo sprawy
  niezwiązane z BPP. Administratorzy dostają o nim powiadomienie, jeżeli serwer
  ma włączone monitorowanie błędów.

![Rozmowa w panelu administracyjnym: wiadomości, odpowiedzi, zapytania i koszt](../images/redaktor/rozmowa-z-baza/04-admin-rozmowa.png)

Do rozmów z własnym asystentem, np. Claude lub ChatGPT, służy osobna funkcja:
[Bibliografia w asystencie AI](../uzytkownik/asystent-ai.md).
