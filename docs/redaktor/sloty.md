# Obliczanie slotów

## Uwagi ogólne

1.  System przelicza sloty w momencie zapisu rekordu pracy (dla wydawnictwa ciągłego
    lub wydawnictwa zwartego) w momencie naciśniecia przycisku "Zapisz" w module redagowania.
2.  Jeżeli daną pracę uda się dopasować do odpowiedniego algorytmu kalkulacji punktów,
    użytkownik otrzyma komunikat na górze ekranu. Podobnie otrzyma komunikat, jeżeli nie da
    się takiej publikacji dopasować.
    Wyjątek: praca z 0 punktów MNiSW (np. podręcznik, który nie jest monografią
    naukową) nie jest punktowana. Po zapisie system pokazuje żółte ostrzeżenie
    „Praca … ma 0 punktów MNiSW, więc nie jest punktowana — punkty dla dyscyplin
    nie będą liczone”, a nie czerwony błąd dopasowania. Praca, która ma punkty
    większe od zera, ale nie pasuje do żadnej grupy (np. 7 punktów za monografię),
    nadal dostaje czerwony komunikat o błędzie.
3.  Reguły dla poszczególnych typów prac - warunki, które musi spełnić dany rekord, aby
    został włączony algorytm - opisane są poniżej.
4.  W chwili tworzenia niniejszej dokumentacji system powinien liczyć punkty dla prac
    z lat 2017-2021 (dla roku 2021 używany jest identyczny algorytm jak dla 2020)

## Rodzaje autorów

System rozróżnia cztery rodzaje autorów w powiązaniach autor-dyscyplina:

**N - naukowiec w N**
- Wliczany do liczby N (parametr ewaluacyjny)
- Liczone są dla niego sloty
- Standardowy pracownik naukowy zaliczany do ewaluacji

**D - doktorant**
- Nie jest wliczany do liczby N
- Liczone są dla niego sloty
- Osoba na studiach doktoranckich

**B - badawczy**
- Nie jest wliczany do liczby N
- Liczone są dla niego sloty
- Pracownik o charakterze badawczym (np. post-doc, badacz bez etatu naukowego)

**Z - inny lub techniczny**
- Nie jest wliczany do liczby N
- Nie liczą się dla niego sloty
- Pracownik techniczny, administracyjny lub inny niebędący pracownikiem badawczym

### Jak system decyduje o rodzaju autora podczas importu z POLON?

System automatycznie przypisuje każdyemu pracownikowi odpowiedni rodzaj autora podczas importu danych z pliku POLON.
Decyzja opiera się na dwóch kluczowych informacjach: oświadczeniu pracownika o dyscyplinach oraz charakterze jego zatrudnienia.

**Krok 1: Sprawdzenie oświadczenia o dyscyplinach**

System najpierw patrzy na kolumnę **"OSWIADCZENIE_N"** w pliku POLON:

- **Jeżeli pracownik złożył oświadczenie N** (w kolumnie "OSWIADCZENIE_N" wpisano "tak"):
  - System odnotowuje, że pracownik jest zaliczany do liczby N
  - Pobiera dyscypliny z kolumn "DYSCYPLINA_N" i "DYSCYPLINA_N_KOLEJNA"
  - **Pracownik otrzymuje rodzaj: N (naukowiec w N)**
- **Jeżeli pracownik nie złożył oświadczenia N** (kolumna pusta lub inna wartość):
  - System odnotowuje, że pracownik nie jest zaliczany do liczby N
  - Przechodzi do analizy charakteru zatrudnienia

**Krok 2: Analiza charakteru zatrudnienia**

Następnie system sprawdza kolumnę **"GRUPA_STANOWISK"**:

- **Jeżeli pracownik jest zatrudniony na stanowisku badawczym**:

  - "pracownik badawczo-dydaktyczny"
  - "pracownik badawczo-techniczny"

  System odnotowuje charakter badawczy zatrudnienia.

- **W pozostałych przypadkach** (np. pracownik techniczny, administracyjny):

  - System odnotowuje charakter niebadawczy zatrudnienia.

**Krok 3: Przypisanie rodzaju autora - nowe wpisy**

Gdy system tworzy nowy wpis dla pracownika, stosuje następującą kolejność:

1.  **Jeżeli pracownik złożył oświadczenie N** → rodzaj autora = **N**
2.  **Jeżeli nie złożył oświadczenia N, ale pracuje na stanowisku badawczym** → rodzaj autora = **B**
3.  **W pozostałych przypadkach** → rodzaj autora = **Z**

**Krok 4: Aktualizacja istniejących wpisów**

Gdy system aktualizuje już istniejącego pracownika:

- **Jeżeli pracownik złożył oświadczenie N**:
  - Zawsze ustawia rodzaj autora na **N** (nawet jeżeli wcześniej był D, B lub Z)
  - Nawet doktorant staje się naukowcem w N
- **Jeżeli pracownik nie złożył oświadczenia N**:
  - **Gdy wcześniej był N** → zmienia na **Z**
  - **Gdy wcześniej był Z i pracuje badawczo** → zmienia na **B**
  - **Gdy wcześniej był B i nie pracuje badawczo** → zmienia na **Z**
  - **Doktorantów (D) pozostawia bez zmian**

**Przykłady w praktyce**

- **Pracownik badawczo-dydaktyczny z oświadczeniem N**:
  - Oświadczenie N: "tak"
  - Stanowisko: "pracownik badawczo-dydaktyczny"
  - **Wynik**: Rodzaj autora = **N** (oświadczenie N ma pierwszeństwo)
- **Pracownik techniczny bez oświadczenia N**:
  - Oświadczenie N: puste
  - Stanowisko: "pracownik techniczny"
  - **Wynik**: Rodzaj autora = **Z**
- **Post-doc bez oświadczenia N**:
  - Oświadczenie N: puste
  - Stanowisko: "pracownik badawczo-techniczny"
  - **Wynik**: Rodzaj autora = **B**

**Co warto wiedzieć?**

- Oświadczenie N ma **najwyższy priorytet** - ważniejsze niż rodzaj zatrudnienia
- System **ignoruje wielkość liter** przy sprawdzaniu pól
- Wszystkie zmiany rodzaju autora są **zapisywane w logu**
- Po zmianie rodzaju autora system **aktualizuje powiązania** z publikacjami
- **Doktoranci są chronieni** - ich rodzaj autora nigdy nie jest zmieniany

## Progi algorytmu

- w kodzie oprogramowania opracowane są niniejsze procedury obliczające punkty,
- obliczenia dokonywane są wewnętrznie z precyzją zmiennoprzecinkową, następnie
  prezentowane są zaokrąglone z dokładnością do 4 miejsc po przecinku,
- w poniższych wzorach matematycznych litery oznaczają:
  - PK: punkty MNiSW, wcześniej zwane *punkty KBN*
  - k: liczba autorów/redaktorów dla rekordu z danej dyscypliny, którzy mają w powiązaniu rekordu
    z autorem wybraną daną dyscyplinę oraz zaznaczone pole *Afiliuje* na *tak*,
  - m: liczba wszystkich autorów rekordu.
- wartości √(k/m) i k/m są zaokrąglane do **czterech miejsc po przecinku** (połówki w górę)
  **zanim** zostaną pomnożone przez punkty — zgodnie z § 13 ust. 6 rozporządzenia w sprawie
  ewaluacji jakości działalności naukowej („Wartości liczb √k/m i k/m ustala się z dokładnością
  do czterech miejsc po przecinku”). Przykład: redakcja monografii za 20 pkt, 6 redaktorów,
  1 z danej dyscypliny: √(1/6) = 0,4082, więc PKd = 20 × 0,4082 = 8,1640 (a nie 8,1650,
  co wyszłoby z niezaokrąglonego pierwiastka). Tak samo dla k/m: artykuł za 20 pkt,
  7 autorów, 1 z danej dyscypliny: k/m = 1/7 = 0,1429, więc PKd = 20 × 0,1429 = 2,8580
  (a nie 2,8571, co wyszłoby z dzielenia 20 / 7). Wyniki (punkty, sloty) zapisywane są
  z dokładnością do czterech miejsc po przecinku.

### Próg nr 1

Punkty PKd dla rekordu, dla danej dyscypliny:

$$
PK_{d} = PK
$$

Punkty PKdAut dla rekordu, dla autora z danej dyscypliny:

$$
PKd_{Aut} = \frac{ PKd}{k}
$$

Slot dla autora:

$$
slot_{Aut} = \frac {1}{k}
$$

Slot dla dyscypliny:

$$
slot_{d} = 1
$$

Slot dla dyscypliny nie będzie liczony jeżeli nie ma żadnych autorów w danej dyscyplinie, tzn
gdy żaden z autorów nie jest afiliowany na jednostki uczelni.

### Próg nr 2

Punkty PKd dla rekordu, dla danej dyscypliny:

$$
PK_{d} = PK * \sqrt  { \frac{k}{m} }
$$

Zakładamy, że mnożnik z powyższego przykładu (pierwiastek kwadratowy z k/m) nie będzie mniejszy, jak 0.1. Jeżeli będzie mniejszy,
to zostanie użyta wartość 0.1, chyba, że wszyscy autorzy z danej dyscypliny nie będą mieli afiliacji, wówczas zostanie użyta
wartość 0.

Punkty PKdAut dla rekordu, dla autora z danej dyscypliny:

$$
PKd_{Aut} = \frac{ PKd}{k}
$$

Slot dla autora:

$$
slot_{Aut} = \max \left( \sqrt  { \frac{k}{m} }, 0.1 \right) * \frac {1}{k}
$$

Slot dla dyscypliny:

$$
slot_{d} = \max \left( \sqrt  { \frac{k}{m} }, 0.1 \right)
$$

Slot (udział jednostkowy) wynika z punktów już podniesionych do minimum 10%, zgodnie
z § 16 ust. 2 rozporządzenia (U = P/Pc × 1/k). Przykład: artykuł za 70 pkt, 150 autorów,
1 z danej dyscypliny: √(1/150) = 0,0816 < 0,1, więc PKd = 7,0000, a slot dyscypliny
i slot autora wynoszą 0,1000 (a nie 0,0816). Przy 2 autorach z dyscypliny slot
każdego z nich to 0,0500.

### Próg nr 3

Punkty PKd dla rekordu, dla danej dyscypliny:

$$
PK_{d} = PK * \frac{k}{m}
$$

Zakładamy, że mnożnik z powyższego przykładu (wynik dzielenia k/m) nie będzie mniejszy, jak 0.1. Jeżeli będzie mniejszy,
to zostanie użyta wartość 0.1, chyba, że wszyscy autorzy z danej dyscypliny nie będą mieli afiliacji, wówczas zostanie użyta
wartość 0.

Punkty PKdAut dla rekordu, dla autora z danej dyscypliny:

$$
PKd_{Aut} = \frac{ PKd}{k}
$$

Slot dla autora:

$$
slot_{Aut} = \max \left( \frac{k}{m}, 0.1 \right) * \frac {1}{k}
$$

Slot dla dyscypliny:

$$
slot_{d} = \max \left( \frac{k}{m}, 0.1 \right)
$$

Tak jak w progu 2, slot wynika z punktów podniesionych do minimum 10%: np. 20 pkt,
12 autorów, 1 z dyscypliny: k/m = 0,0833, więc PKd = 2,0000, a slot 0,1000.

## Wydawnictwa ciągłe

1.  Charakter formalny rekordu nie ma znaczenia
2.  Dla zakresu lat 2017-2018, punkty MNiSW muszą wynosić odpowoednio:
    - powyżej 30 dla progu 1. algorytmu
    - 20 lub 25 dla progu 2. algorytmu
    - poniżej 20 i powyżej zera dla progu 3. algorytmu
3.  Dla zakresu lat 2019-2021, punkty MNiSW muszą wynosić odpowiednio:
    - 200, 140, 100 dla progu 1. algorytmu
    - 70 lub 40 dla progu 2. algorytmu
    - mniejsze lub równe jak 20 ale powyżej zera dla progu 3. algorytmu

## Wydawnictwa zwarte

1.  Charakter formalny rekordu ma znaczenie, a konkretnie pole charakteru formalnego określające
    "Charakter dla slotów". To pole może przyjmować wartości: książka, rozdział, referat. W
    zależności od wartości pola "charakter dla slotów" rekord dopasowywany będzie do
    odpowiednich grup.
2.  Pole "typ odpowiedzialności" dla osób powiązanych z danym rekordem ma znaczenie. Jeżeli
    wszystkie powiązane osoby będą miały typ "redaktor", taki rekord będzie traktowany jako redakcja,
    jeżeli "autor" - to autorstwo i tak dalej.
3.  Charakter dla slotów = refereat:
    - punkty MNiSW = 15 oraz powiązanie z zewnętrzną bazą danych - nazwa bazy danych
      dowolna, skrót nazwy bazy danych równy "WOS". Powiązanie z zewnętrzną baza danych
      można dodać dla każdego rekordu, korzystając z formularza na końcu strony edycji
      rekordu - próg 3. algorytmu,
    - punkty MNiSW 200, 140, 100 - próg 1. algorytmu,
    - punkty MNiSW 70, 40 - próg 2. algorytmu,
    - punkty MNiSW równe 20:
      - gdy wydawca na dany rok ma poziom równy 1: próg 2. algorytmu
      - gdy wydawca nieokreślony lub inny poziom: próg 3. algorytmu
    - punkty MNiSW równe 50 i poziom wydawcy równe 2: próg 1. algorytmu
    - punkty MNiSW równe 5: próg 3. algorytmu
4.  Charakter dla slotów = książka lub rozdział:
    - poziom wydawcy równy 2 oraz:

      - autorstwo + książka + punkty MNiSW = (200 lub 100), lub
      - redakcja + książka + punkty MNiSW = (100 lub 50), lub
      - rozdział + punkty MNiSW = (50 lub 25)

      ... da w rezultacie próg 1. algorytmu

    - poziom wydawcy równy 1 oraz:

      - autorstwo + książka + punkty MNiSW = (80 lub 40 lub 100), lub
      - redakcja + książka + punkty MNiSW = (20 lub 10), lub
      - rozdział + punkty MNiSW = (20 lub 10)

      ... da w rezultacie próg 2. algorytmu

    - poziom wydawcy inny lub bez określenia wydawcy oraz:

      - książka + autorstwo + punkty MNiSW = (20 lub 10), lub
      - książka + redakcja + punkty MNiSW = (5 lub 2.5), lub
      - rozdział + punkty MNiSW = (5 lub 2.5)

      ... da w rezultacie próg 3. algorytmu.

    - warunek "książka" lub "rozdział" dopasowywany jest z uwzględnieniem
      pola "charakter dla slotów" dla danego charakteru formalnego rekordu,

    - warunek "autorstwo" lub "redakcja" dopasowywany jest uwzględniając
      pole "typ odpowiedzialności" przy powiązaniu osoby z rekordem, a konkretnie
      jego pod-pole "typ ogólny". Jeżeli będzie tam wartość "autor" lub
      "redaktor", system postąpi odpowiednio do wartości pola. Jeżeli rekord
      będzie posiadał jednocześnie autorów oraz redaktorów lub też rekord
      nie będzie posiadał ani autorów, ani redaktorów, system wyświeli komunikat
      o braku możliwości obliczenia slotów.

## Wydawnictwa HST

Dla dyscyplin będących w grupie HST (nauki humanistyczne, nauki społeczne, teologia):

- jeżeli publikacja zawiera wyłącznie takie dyscypliny, należy zwiększyć punktację PK
  w sposób przewidziany w ustawie (czyli zamiast 80 punktów PK wpisujemy od razu 120),
- jeżeli publikacja zawiera dyscypliny HST oraz dyscypliny "zwykłe", wpisujemy punktację bazową;
  system w takim przypadku zwiększy o 1.5x punktację bazową dla dyscyplin HST przy obliczeniach
  punktacji za slot.

Wartości zwiększone dla publikacji wyłącznie z dyscyplinami HST:

| Rodzaj | Wydawca poziom II | Wydawca poziom I | Wydawca spoza wykazu |
|---|---|---|---|
| Monografia (autorstwo) | 300 (zamiast 200) | 120 (zamiast 80) | 20 |
| Redakcja monografii | 150 (zamiast 100) | 40 (zamiast 20) | 10 (zamiast 5) |
| Rozdział | 75 (zamiast 50) | 20 | 5 |

Te same progi podpowiada importer publikacji w kroku „Punktacja”.

W ten sposób może dochodzić do rozbieżności w raportach, gdy zbierana (sumowana) jest punktacja PK całego rekordu
nie zaś punktacja slotu.
