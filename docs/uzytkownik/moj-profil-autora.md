# Mój profil autora — samodzielna edycja strony autora

Każdy autor ma w BPP publiczną
[stronę autora](przegladanie-i-wyszukiwanie.md#strona-autora). Część danych
na niej — **zdjęcie, biogram, numer telefonu, linki do profili w innych
serwisach** oraz
**wyróżnione publikacje** — autor może uzupełnić **sam**, po zalogowaniu,
bez pośrednictwa redaktora.

## Kto może edytować

Edycja jest dostępna dla zalogowanego użytkownika, którego **konto jest
powiązane z rekordem autora**. Autor edytuje wyłącznie **własną** stronę.

Powiązanie zwykle tworzy się samo: przy wejściu na stronę „Mój profil” system
próbuje dopasować konto do autora — najpierw po adresie e-mail, potem po
imieniu i nazwisku (o ile dopasowanie jest jednoznaczne). Jeśli to się nie
uda, powiązanie ustawia redaktor (patrz
[instrukcja redaktora — powiązanie konta z autorem](../redaktor/autorzy.md#powiązanie-konta-użytkownika-z-autorem)).

## Jak wejść do edycji

1. Zaloguj się do BPP.
2. Na górnej belce rozwiń menu **„konto”** (ikona ludzika) i wybierz
   **„mój profil”**. W starszych wersjach BPP to menu nazywało się
   **„wyloguj”**.

    ![Menu „konto” na górnej belce z pozycją „mój profil”](../images/uzytkownik/moj-profil-autora/01-menu-konto.png)

3. Jeśli konto jest powiązane z autorem, zobaczysz ramkę **„Powiązany autor”**
   z odnośnikiem do Twojej strony autora oraz przyciskiem
   **„Edytuj swoją stronę”** — kliknij go.

    ![Ramka „Powiązany autor” z przyciskiem „Edytuj swoją stronę”](../images/uzytkownik/moj-profil-autora/02-profil-edytuj.png)

Strona edycji ma adres `/bpp/profil/edycja/`.

!!! note
    Jeśli zamiast ramki „Powiązany autor” widzisz komunikat, że konto nie
    jest powiązane z autorem — poproś redaktora BPP w swojej uczelni
    o ustawienie powiązania.

## Co można zmienić

![Formularz edycji profilu: zdjęcie, biogram, profile w innych serwisach z przyciskami zapisu](../images/uzytkownik/moj-profil-autora/03-formularz-edycji.png)

Strona ma cztery części — **zdjęcie**, **biogram**, **kontakt** i **profile
w innych serwisach**. Przycisk **„Zapisz zmiany”** jest pod każdą z nich, ale zawsze
zapisuje **wszystkie** zmiany na stronie.

Przycisk **„Podgląd strony”** otwiera na tej samej stronie okienko z Twoją stroną
autora, razem ze zmianami, których jeszcze nie zapisano. Notatka u góry okienka
przypomina, że to tylko podgląd — niczego nie zapisuje.

Obok formularza (na telefonie: pod nim) jest wspólny **podgląd na żywo**
zdjęcia i biogramu. Jeśli czegoś nie da się zapisać, nad formularzem i przy
polu pojawia się **czerwony komunikat** z opisem błędu, a wpisane zmiany
i wybrane zdjęcie zostają na stronie.

### Zdjęcie

Wgraj plik ze zdjęciem (do **5 MB**). Po wybraniu pliku pojawia się edytor
kadru — to, co widać w ramce, będzie Twoim zdjęciem:

- wybierz **kształt kadru**: **„Kwadrat”** (400 × 400 pikseli) albo
  **„Portret (3:4)”** (400 × 533 pikseli, typowe zdjęcie legitymacyjne);
  zdjęcie zapisuje się w formacie WebP, a na stronie autora ma ten sam
  kształt co ramka,
- **przesuń** zdjęcie myszą, palcem, przyciskami ze strzałkami albo
  strzałkami na klawiaturze (gdy ramka jest zaznaczona),
- zmień **powiększenie** suwakiem lub klawiszami `+` i `-`,
- **obróć** zdjęcie o 90° przyciskiem „Obróć”.

![Edytor kadru: zdjęcie w kwadratowej ramce, suwak powiększenia i przyciski](../images/uzytkownik/moj-profil-autora/04-kadr-zdjecia.png)

Wybór kadru jest **opcjonalny**: edytor zaczyna od środka zdjęcia, a przycisk
**„Kadruj automatycznie”** wyłącza ręczny wybór (zdjęcie zostanie wtedy
przycięte do kwadratu, do środka). Przy nowym pliku edytor proponuje kształt
obecnego zdjęcia; zmiana kształtu nie przesuwa środka kadru. Zmiany
zapisuje dopiero przycisk **„Zapisz zmiany”**.

Kadr można poprawić **w każdej chwili, bez ponownego wgrywania pliku** —
przyciskiem **„Popraw kadr zapisanego zdjęcia”**. System przechowuje w tym celu
oryginał (zmniejszony do 2000 pikseli, bez danych o miejscu wykonania
zdjęcia). Nie jest on publiczny: widzisz go Ty i redaktorzy, którzy mogą
edytować Twój profil. Oryginał znika po zaznaczeniu „Wyczyść” albo wgraniu
innego zdjęcia. Przy poprawianiu kadru można też zmienić jego kształt
(np. kwadrat na portret). Dla zdjęć wgranych w starszych wersjach BPP oryginału
nie ma — kadr można wtedy tylko zawęzić. Zdjęcia zapisane wcześniej zostają
kwadratowe, dopóki nie zmienisz kadru.

Na stronie autora zdjęcie można kliknąć, aby je powiększyć.

### Biogram

Krótka nota o sobie, wyświetlana obok zdjęcia na stronie autora.

- **Tytuł sekcji** to nagłówek nad biogramem na stronie autora. Wybierz go
  z listy podpowiedzi („Biogram”, „O mnie”, „Nota biograficzna”,
  „Zainteresowania naukowe”) albo wpisz własny. Puste pole oznacza „Biogram”.
- **Edytor** działa jak w edytorze tekstu: pogrubienie, kursywa, nagłówki,
  listy, linki i tabele są na pasku nad treścią.
- **Podgląd na żywo** pokazuje od razu, jak biogram będzie wyglądał na stronie.
- **Skróty jak w Markdownie** działają przy pisaniu w edytorze: `**tekst**`
  pogrubia, `*tekst*` pochyla, `##` i spacja na początku wiersza robi
  nagłówek (`###` — mniejszy), `-` i spacja zaczyna listę. Wklejony tekst
  ze znakami Markdowna nie jest zamieniany — sformatuj go przyciskami.
- Na stronie autora tekst biogramu jest **wyjustowany** (z dzieleniem
  wyrazów), nagłówki są pogrubione.

Ze względów bezpieczeństwa z biogramu usuwane są skrypty i niebezpieczne
znaczniki; linki dostają atrybut `nofollow`.

### Kontakt {#kontakt}

Pole **„Telefon”** na Twój własny numer telefonu, np. `+48 81 448 60 00`.
Numer pojawia się na Twojej stronie autora w sekcji „Kontakt”. Kto go widzi
(wszyscy, tylko zalogowani albo nikt), ustala administrator w ustawieniach
uczelni. Żeby usunąć numer ze strony, wyczyść pole i zapisz zmiany.

Numer do pokoju lub katedry w konkretnej jednostce wpisuje redaktor przy
Twoim powiązaniu z tą jednostką — patrz
[Numery telefonów](../redaktor/autorzy.md#numery-telefonow).

### Profile w innych serwisach

Po jednym polu na każdy serwis ze słownika, który prowadzi administrator:
**Web of Science** (ResearcherID), **Scopus** (Author ID), **Google
Scholar**, **profil w portalu uczelni** (np. PPM), **Ludzie Nauki**, **Most
Wiedzy**, **OpenAlex**, **ResearchGate** i inne. Puste pole usuwa
identyfikator z Twojej strony.
W polach identyfikatorów można wkleić **cały adres profilu** skopiowany
z przeglądarki — system sam wyciągnie z niego identyfikator i sprawdzi jego
format. Np. z adresu
`https://scholar.google.com/citations?user=qc6CJjYAAAAJ&hl=pl` zapisze się
`qc6CJjYAAAAJ`, z `https://www.scopus.com/authid/detail.uri?authorId=7004212771`
— `7004212771`, a z `https://openalex.org/authors/A5088850408` — `A5088850408`.
Adres z portalu Ludzie Nauki można wkleić tak, jak pokazuje go przeglądarka,
także z zakodowanymi polskimi literami (np. `przemys%C5%82aw…`): w polu
zapisze się identyfikator z polskimi literami, a link na stronie autora
prowadzi do tego samego profilu.

ORCID i PBN ustawia redaktor w rekordzie autora — tu ich nie ma. Kolejność
identyfikatorów na Twojej stronie ustala administrator uczelni.

Po wpisaniu zmian kliknij **„Zapisz zmiany”**.

## Wyróżnione publikacje

Pod formularzem edycji jest przycisk **„Zarządzaj wyróżnionymi
publikacjami”** (adres `/bpp/profil/edycja/wybrane-publikacje/`). Można tam:

- wyszukać i **dodać** prace — wyszukiwarka podpowiada **wyłącznie Twoje
  prace**,
- **usuwać** je,
- **zmieniać kolejność** strzałkami.

!!! note
    Wyróżnione publikacje pojawiają się na stronie autora tylko wtedy, gdy
    uczelnia włączyła tę sekcję w układzie strony autora (patrz
    [instrukcja administratora — układ podstrony autora](../administrator/ogolna.md#układ-podstrony-autora-profil-autora)).

## Metryki jednostek (dla kierowników) {#metryki-jednostek}

Jeśli kierujesz jednostką (albo administrator dał Ci wgląd w wybrane
jednostki), na stronie **Mój profil** zobaczysz blok **„Metryki jednostek”**
z listą Twoich jednostek. Przy każdej: **„PDF”** pobiera zestawienie,
**„podgląd”** otwiera je w przeglądarce. Co jest w zestawieniu i jak je
czytać — [Metryki jednostek](../redaktor/metryki-jednostek.md).

## Czego nie zmienisz samodzielnie

Pozostałe dane na stronie autora — m.in. jednostka i historia zatrudnienia,
dyscypliny, stopnie naukowe, ORCID i powiązanie z PBN, a także sama lista
publikacji i ich punktacja — prowadzi **redaktor BPP** w module redagowania.
W razie błędów w tych danych zgłoś je redaktorowi swojej uczelni.
