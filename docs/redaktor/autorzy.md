# Edycja danych autorów

## Pole *Aktualna jednostka* dla autora {#pole-aktualne-miejsce-pracy-dla-autora}

Pole *Aktualna jednostka* w formularzu autora (**Redagowanie ➡ Wprowadzanie
danych ➡ Autorzy**) jest tylko do odczytu — nie wpisuje się go ręcznie.
System wylicza je z miejsc pracy autora, wpisanych w tabeli
**„Powiązania autor-jednostka”** niżej w tym samym formularzu:

![Pole „Aktualna jednostka” w formularzu autora](../images/redaktor/autorzy/01-aktualna-jednostka.png)

![Tabela „Powiązania autor-jednostka”: zakończone miejsce pracy i podstawowe miejsce pracy](../images/redaktor/autorzy/02-miejsca-pracy.png)

W przykładzie powyżej autorka zakończyła pracę w pierwszej jednostce, a z
dwóch bieżących miejsc pracy jedno ma ustawione *Podstawowe miejsce pracy*
na „Tak” — to ono staje się aktualną jednostką.

!!! note

    Pole *Aktualna jednostka* używane jest w raportach oraz do
    podpowiadania jednostki przy dopisywaniu autora do rekordu publikacji.


Algorytm ustalania aktualnej jednostki działa w sposób następujący:

1.  pod uwagę brane są tylko miejsca pracy, w których autor nie zakończył
    pracy (data zakończenia pracy jest pusta lub późniejsza niż dzisiejsza);
2.  pierwszeństwo ma miejsce pracy z atrybutem *Podstawowe miejsce pracy*
    ustawionym na „Tak”;
3.  w drugiej kolejności jednostka, która skupia pracowników uczelni, wygrywa
    z jednostką obcą (patrz [Obca jednostka](uczelnia.md#obca-jednostka));
4.  dalej decyduje najpóźniejsza data rozpoczęcia pracy, a potem najpóźniejsza
    data zakończenia pracy;
5.  gdy i to nie rozstrzyga (np. daty rozpoczęcia i zakończenia pracy są
    puste), system wybierze to powiązanie, które do systemu BPP zostało
    dopisane najpóźniej (jego numer ID jest największy).

!!! warning

    Dany autor może mieć tylko jedno powiązanie oznaczone jako *Podstawowe miejsce pracy*.

### Autor zatrudniony na dwóch uczelniach (federacja)

Na serwerze z kilkoma uczelniami ta sama osoba może pracować na dwóch z nich
naraz, np. w Uniwersytecie VIZJA (podstawowe miejsce pracy) i w UAFM. Aktualna
jednostka wskazuje wtedy tylko jedną z nich. Dlatego:

- przy dopisywaniu autora do pracy BPP podpowiada jego jednostkę **na uczelni,
  dla której wprowadzana jest praca** (strona UAFM — jednostka w UAFM), a
  aktualną jednostkę tylko wtedy, gdy na tej uczelni autor nie jest zatrudniony;
- po imporcie z PBN prace afiliowane do danej uczelni trafiają do jednostki
  autora na tej uczelni, nie do jednostki z podstawowego miejsca pracy;
  jednostek już wpisanych w pracach import nie zmienia;
- gdy autor w PBN nie afiliuje pracy do uczelni, dla której była importowana
  (import wpisuje mu jednostkę obcą), a pracuje tylko na jednej uczelni
  Federacji, dostaje jednostkę z tej uczelni. Gdy pracuje na kilku, jednostka
  obca zostaje — wtedy jednostkę wybiera redaktor.

W jednej pracy autor ma zawsze jedną jednostkę. Praca afiliowana do obu
uczelni należy w BPP do jednej z nich — tę, którą wybierze redaktor.

### Przypisanie wielu autorów do jednostki naraz {#przypisz-do-jednostki}

Gdy trzeba przenieść grupę osób do jednej jednostki (np. zleceniowców
z „Jednostki Domyślnej” do jednostki „Wykładowcy Współpracujący”), nie trzeba
edytować każdego autora osobno:

1.  na liście autorów (**Redagowanie ➡ Wprowadzanie danych ➡ Autorzy**)
    zaznacz osoby (filtry, np. po aktualnej jednostce, pomagają je wybrać),
2.  z listy akcji wybierz **„Przypisz wybranych autorów do jednostki
    (podstawowe miejsce pracy)”** i kliknij **Wykonaj**,
3.  wskaż **Jednostkę**, datę **Rozpoczął pracę** (domyślnie dzisiejsza)
    i zdecyduj, czy zaznaczyć **„Zakończ dotychczasowe przypisania do innych
    jednostek tej samej uczelni dzień przed tą datą”**,
4.  kliknij **Pokaż podgląd zmian** — dla każdego autora zobaczysz jego
    obecną aktualną jednostkę i przypisania, które zostaną zakończone.
    Nic nie jest jeszcze zapisane,
5.  kliknij **Tak, przypisz** — dopiero wtedy zmiany trafiają do bazy
    i do historii każdego autora.

Każdy autor dostaje przypisanie do wybranej jednostki od podanej daty jako
*Podstawowe miejsce pracy*, więc ta jednostka staje się jego aktualną
jednostką. Jeśli autor ma już w tej jednostce trwające przypisanie, nowe nie
powstaje — istniejące staje się podstawowym miejscem pracy.

Opcja zakończenia dotyczy tylko jednostek tej samej uczelni, do której należy
wybrana jednostka. Przypisania do jednostki obcej i do jednostek innych
uczelni (serwer z kilkoma uczelniami) zostają bez zmian. *Podstawowe miejsce
pracy* jest jednak jedno na autora: osoba pracująca też na innej uczelni
dostanie aktualną jednostkę z wybranej — podgląd pokazuje to w kolumnie
„Aktualna jednostka teraz”.

Autor, którego przypisania nie da się zakończyć dzień przed wybraną datą
(bo zaczyna się w tej dacie lub później), jest pomijany w całości; podgląd
podaje powód.

Strona autora z jednostki, której nie chcesz pokazywać jako profilu
pracownika (np. zleceniowcy), może zostać schowana: odznacz w formularzu
autora *Pokazuj w wyszukiwaniu*, *Pokazuj w indeksie autorów* i *Pokazuj
stronę autora* albo użyj na liście autorów akcji **„Ukryj wybranych autorów
wszędzie”**. Autor zostaje w bazie i w opisach prac, ale jego nazwisko nie
jest linkowane, a strona autora nie istnieje.

## Profil autora (zdjęcie, biogram, linki do profili)

Dane prezentowane na publicznej
[stronie autora](../uzytkownik/przegladanie-i-wyszukiwanie.md#strona-autora) —
**zdjęcie, biogram, linki do profili w innych serwisach** i **wyróżnione
publikacje** — można uzupełnić na dwa sposoby:

- **autor sam**, po zalogowaniu — patrz
  [Mój profil autora](../uzytkownik/moj-profil-autora.md),
- **redaktor** w module redagowania — opisane niżej. Przydatne, gdy autor nie
  edytuje swoich danych samodzielnie albo nie ma konta w BPP.

Obie drogi zapisują te same pola rekordu autora — zmiana zrobiona w jednym
miejscu jest od razu widoczna w drugim.

### Edycja w module redagowania

Tabela **Redagowanie ➡ Wprowadzanie danych ➡ Profile autorów** pokazuje
wszystkich autorów wraz z tym, co mają na swojej stronie: miniaturę zdjęcia,
początek biogramu, uzupełnione profile zewnętrzne i liczbę wyróżnionych prac.
Filtry **„Biogram”** i **„Zdjęcie”** (uzupełnione / puste) pozwalają znaleźć
autorów, których strony wymagają uzupełnienia. Kliknięcie autora otwiera
formularz z samą treścią strony:

| Sekcja formularza | Pola |
|---|---|
| **Zdjęcie** | zdjęcie z wyborem kadru |
| **Biogram** | tytuł sekcji, edytor wizualny |
| **Kontakt** | telefon autora |
| **Strona WWW** | strona WWW autora |
| **Profile w innych serwisach** (tabela na dole) | identyfikatory w serwisach ze słownika: Web of Science (ResearcherID), Scopus (Author ID), Google Scholar, profil w portalu uczelni, Ludzie Nauki, Most Wiedzy, OpenAlex, ResearchGate i inne |

Tabelę widzi każdy, kto może oglądać rekordy autorów, a zmienia — kto może je
zmieniać. Autorów dodaje się i usuwa w tabeli **Autorzy**. Przycisk „Historia”
prowadzi do wspólnej [historii zmian autora](#historia-zmian-autora-i-przywracanie-poprzedniej-wersji).

Te same pola są też w pełnym formularzu (**Autorzy**): w zwijanej sekcji
**„Profil na podstronie autora”** i w tabeli **„Profile w innych serwisach”**;
tam również ORCID. Wyróżnione prace i ich kolejność — tabela **„Wybrane
publikacje autora”** na dole — zmienia superużytkownik albo sam autor.

Zasady:

- **zdjęcie** (do 5 MB) jest **kwadratowe** albo **portretowe (3:4)** — kształt
  wybiera się przyciskami „Kwadrat” / „Portret (3:4)” nad ramką edytora,
  osobno dla każdego zdjęcia. Po wybraniu pliku można je przesunąć,
  powiększyć i obrócić w ramce, a bez tego jest przycinane do środka, do
  kwadratu. Na stronie autora i w liście „Profile autorów” zdjęcie ma kształt
  wybranego kadru; zdjęcia zapisane wcześniej zostają kwadratowe. System
  skaluje je i zapisuje w formacie WebP. Przycisk **„Popraw kadr
  zapisanego zdjęcia”** otwiera edytor z przechowywanym oryginałem (niepubliczny,
  do 2000 pikseli, bez metadanych). Zdjęcia wgrane w starszych wersjach BPP nie
  mają oryginału — kadr można wtedy tylko zawęzić, a ciasny będzie mniej ostry,
- **biogram** edytuje się wizualnie (pogrubienie, nagłówki, listy, linki,
  tabele); kod HTML jest pod przyciskiem „Kod źródłowy”. Przy pisaniu
  działają też skróty jak w Markdownie (`**tekst**` — pogrubienie, `##`
  i spacja — nagłówek, `-` i spacja — lista). Na stronie autora biogram jest
  wyjustowany. Ten sam edytor ma autor na stronie „Mój profil”. Skrypty
  i niebezpieczne znaczniki są usuwane,
- **tytuł sekcji biogramu** to nagłówek nad biogramem na stronie autora;
  można wybrać gotowy („Biogram”, „O mnie”, „Nota biograficzna”,
  „Zainteresowania naukowe”) albo wpisać własny. Puste pole oznacza
  „Biogram”. Ten sam wybór ma autor na stronie „Mój profil”,
- w polach **profili w innych serwisach** można wkleić cały adres profilu —
  system sam wyciągnie identyfikator.

### Profile w innych serwisach (Web of Science, Scopus, Google Scholar, Most Wiedzy…) {#profile-w-innych-serwisach}

Poza stałymi polami (ORCID, PBN, numer w systemie kadrowym) autor może mieć
identyfikatory w dowolnych serwisach zdefiniowanych w słowniku
**„Typy identyfikatorów autorów”** (menu **Dane systemowe**). Na start słownik
zawiera **Web of Science ResearcherID**, **Scopus Author ID**, **Google
Scholar**, **Profil w portalu uczelni**, **Ludzi Nauki**, **Most Wiedzy**,
**OpenAlex** i **ResearchGate** — kolejne serwisy administrator dopisuje sam,
bez aktualizacji systemu.

!!! note "Dawne pola Web of Science, Scopus, Google Scholar i portalu uczelni"
    Wcześniej Web of Science, Scopus, Google Scholar i adres
    profilu w portalu uczelni były osobnymi polami autora, a nazwę linku do
    portalu uczelni ustawiało się w konfiguracji uczelni. Przy aktualizacji
    wszystkie wpisane wartości zostały przeniesione do słownika. Nazwa typu
    „Profil w portalu uczelni” to dawna etykieta z konfiguracji uczelni (jeśli
    była ustawiona; przy kilku uczelniach z różnymi etykietami — „Profil
    w portalu uczelni”). Zmienia się ją teraz w słowniku.

Każdy typ ma:

- **Nazwę** — etykietę kafla na stronie autora i pola w formularzach,
- **Szablon adresu profilu** ze znacznikiem `{id}` w miejscu identyfikatora,
  np. `https://mostwiedzy.pl/pl/{id}`. Znacznik może też stać w parametrze
  adresu, np. `https://scholar.google.com/citations?user={id}` — wtedy
  z wklejonego adresu brany jest tylko ten parametr, a pozostałe (np.
  `&hl=pl`) są pomijane. Puste pole oznacza, że przy autorze wpisuje się cały
  adres profilu,
- **Wzorzec identyfikatora** (opcjonalnie) — wyrażenie regularne, do którego
  musi pasować identyfikator, np. `\d{6,15}` dla Scopus. Błędny identyfikator
  nie zostanie zapisany. Wzorzec pomaga też wyciągnąć identyfikator z innej
  podstrony tego samego serwisu,
- **Podpowiedź** — tekst pomocy przy polu (np. przykładowy identyfikator);
  pokazuje się też przy błędnym identyfikatorze.

#### Wpisy systemowe: ORCID, PBN, system kadrowy, BPP ID

Na liście typów są też cztery **wpisy systemowe**: **ORCID**, **PBN**,
**System kadrowy** i **BPP ID** (kolumna „Rodzaj”: „systemowy”). Ich
wartości pochodzą z pól autora, z których korzysta system (integracja z PBN
i ORCID, import pracowników), więc nie wpisuje się ich w tabeli „Profile
w innych serwisach”. Wpis w słowniku służy tylko do ustalenia nazwy
wyświetlanej na stronie autora i miejsca na liście. Wpisów systemowych nie
da się usunąć. Numer w systemie kadrowym widzą tylko zalogowani.

#### Kolejność na stronie autora

Kolejność kafli na stronie autora i pól w formularzach ustawia się,
przeciągając wiersze na liście typów (uchwyt po lewej stronie wiersza) —
razem z wpisami systemowymi. Nowy typ trafia na koniec listy.

Uczelnia może ustawić **własną kolejność** na stronie autora: **Struktura →
Uczelnia → zakładka „Profil”**, pole „Kolejność identyfikatorów na stronie
autora” (patrz [Edycja danych uczelni](uczelnia.md#kolejnosc-identyfikatorow)).
Wtedy na stronach autorów tej uczelni wygrywa kolejność uczelni, a kolejność
ze słownika obowiązuje tam, gdzie uczelnia własnej nie ustawiła. Tam też
uczelnia może schować wybrane identyfikatory (pole „pokazuj” przy kafelku).

Identyfikatory wpisuje się w tabeli **„Profile w innych serwisach”** na dole
formularza autora (**Autorzy** i **Profile autorów**): wybierz serwis i wpisz
identyfikator albo wklej cały adres profilu. Gdy adres pasuje do szablonu,
system zapisze sam identyfikator; gdy nie pasuje (np. angielska wersja
strony), zapisze cały adres i kafel będzie prowadził wprost do niego. Autor
może mieć jeden identyfikator w danym serwisie. Typu, którego używa
choćby jeden autor, nie da się usunąć ze słownika — także akcją „Usuń
zaznaczone” na liście. System pokazuje wtedy ekran z listą identyfikatorów
autorów, które blokują usunięcie; wpisane identyfikatory zostają. Ile osób
używa danego typu, widać w kolumnie „Liczba autorów” na liście słownika.
Typ bez wpisów można usunąć. Usuwać pozycje słownika mogą tylko osoby
z grupy „administracja”. Używany typ można przemianować lub zmienić mu
szablon adresu (zmiana od razu obejmie wszystkich autorów), a żeby schować
go ze stron autorów bez usuwania, odznacz „pokazuj” przy jego kafelku
w polu „Kolejność identyfikatorów na stronie autora” (formularz uczelni,
zakładka „Profil”).
Autor wpisuje te identyfikatory też sam, na stronie „Mój profil”.

!!! note "Dawne pole „Opis”"
    Pole „Opis” (z przełącznikiem „Pokazuj opis”) zostało usunięte —
    zastępuje je biogram. Jeśli autor miał wpisany opis, jego treść
    przeniesiono do pola **„Adnotacje”** (pole wewnętrzne, niewidoczne na
    stronie WWW). Treść, którą chcesz opublikować, przenieś do biogramu.

### Numery telefonów {#numery-telefonow}

BPP przechowuje trzy rodzaje numerów telefonów:

| Numer | Gdzie się go wpisuje | Gdzie jest widoczny |
|---|---|---|
| **Telefon autora** (jego własny numer) | pole **„Telefon”** w formularzu autora (tabela **Autorzy**, obok e-maila i WWW, albo **Profile autorów**, sekcja „Kontakt”) albo sam autor na stronie [Mój profil autora](../uzytkownik/moj-profil-autora.md#kontakt) | strona autora, sekcja „Kontakt” |
| **Telefon autora w jednostce** (np. do pokoju lub katedry) | kolumna **„Telefon w jednostce”** w tabeli powiązań autora z jednostkami — w formularzu autora albo w formularzu jednostki | strona autora, sekcja „Kontakt”, jako „Telefon w jednostce *nazwa jednostki*” |
| **Telefon jednostki** (ogólny, np. sekretariatu) | pole **„Telefon”** w formularzu jednostki (**Struktura ➡ Jednostki**) | strona jednostki, pod jej nazwą |

Na stronie autora pokazywane są telefony tylko z **trwających** powiązań
z jednostkami — numer z zakończonego zatrudnienia znika sam, gdy minie data
w kolumnie „Zakończył pracę”. Autor pracujący w kilku jednostkach może mieć
przy każdej z nich inny numer.

Telefon autora i telefon autora w jednostce to **dane osobowe**. To, kto je
widzi na stronie autora, ustala opcja **„Pokazuj numery telefonów autorów”**
w [ustawieniach uczelni](uczelnia.md) (zakładka „Wygląd”, sekcja
„Autorzy i przeglądanie danych”): *zawsze*,
*tylko dla zalogowanych* (domyślnie), *tylko dla zespołu* albo *nigdy*.
Ogólny telefon jednostki widać na stronie jednostki zawsze. W API telefon
autora dostają, tak jak jego e-mail, wyłącznie użytkownicy z uprawnieniem
do wprowadzania danych.

### Skrót ze strony autora (administrator)

Administrator (superużytkownik) ma na górze strony autora przycisk **„Edytuj
profil autora (biogram etc.)”**. Otwiera on formularz tego autora z tabeli
**Profile autorów**.

### Powiązanie konta użytkownika z autorem {#powiązanie-konta-użytkownika-z-autorem}

Autor może edytować swoją stronę tylko wtedy, gdy jego **konto w BPP jest
powiązane z rekordem autora**. Zwykle dzieje się to samo — przy wejściu na
stronę „Mój profil” system dopasowuje konto do autora po adresie e-mail,
a gdy to się nie uda, po imieniu i nazwisku (tylko przy jednoznacznym
dopasowaniu i tylko do autora niepowiązanego jeszcze z innym kontem).

Gdy dopasowanie automatyczne zawiedzie (np. inny e-mail w koncie niż
w rekordzie autora, albo dwóch autorów o tym samym nazwisku), powiązanie
ustawia się ręcznie: **Redagowanie ➡ Administracja ➡ Użytkownicy**, wybierz
konto, w sekcji **„Powiązanie z autorem”** wskaż autora i zapisz.

## Odpowiednik autora w PBN — przycisk „Pobierz z PBN” {#pobierz-z-pbn}

Pole **Odpowiednik w PBN** w formularzu autora wskazuje osobę z PBN, do
której trafiają oświadczenia autora. Gdy pole jest puste, obok niego jest
przycisk **„🔎 Pobierz z PBN”** (znika, gdy autor ma odpowiednik). Po
kliknięciu BPP ustala odpowiednik samo:

1. **Autor ma ORCID** (liczy się wartość z formularza, także jeszcze
   niezapisana) — BPP szuka osoby z tym ORCID w danych z PBN pobranych do
   BPP, a gdy jej tam nie ma, pyta serwer PBN i pobiera znalezioną osobę.
2. **Autor nie ma ORCID** albo ORCID niczego nie wskazał — BPP szuka po
   **imieniu i nazwisku** (z poprzednimi nazwiskami) oraz po **autorach
   prac**, które ten autor ma w BPP z ustawionym odpowiednikiem w PBN.

Wynik pojawia się pod przyciskiem:

- ✅ **wskazanie jednoznaczne** — zgodny ORCID albo imię i nazwisko
  potwierdzone przez publikacje — osoba jest od razu wstawiona w pole.
  **Zapisz autora**, żeby zachować odpowiednik;
- 👉 **kilku kandydatów albo wskazanie niepewne** (np. samo imię
  i nazwisko) — BPP pokazuje listę z przyciskami **„Wybierz”**. Na
  samej górze jest osoba ze **zgodnym ORCID** (jeśli taka jest), po niej,
  z gwiazdką ⭐, osoby z **profilu instytucji w PBN** (pracownicy uczelni
  znani PBN), a na końcu pozostałe osoby o tym nazwisku. Przy każdej widać, co za nią przemawia (zgodny ORCID, liczba
  wspólnych prac, ORCID zapisany w PBN);
- ⚠️ **„już przypisany do: …”** — ta osoba PBN jest odpowiednikiem innego
  autora w BPP. To zwykle zdublowany autor: zamiast wybierać, scal autorów
  (patrz [Duplikaty autorów i źródeł](duplikaty.md));
- ℹ️ **nie znaleziono** — PBN nie zna takiej osoby pod tym ORCID ani
  imieniem i nazwiskiem.

BPP nie wstawia też nikogo samo, gdy pod ORCID autora PBN ma **kilka
profili** albo gdy wskazana osoba ma w PBN **inny ORCID** niż autor.
Przy niedostępnym serwerze PBN zobaczysz kandydatów z danych już
pobranych i dopisek „Serwer PBN nie odpowiada”.

Samo imię i nazwisko nigdy nie wystarcza do wstawienia odpowiednika bez
pytania — osoby o tym samym nazwisku to częsty przypadek, a błędne
powiązanie skierowałoby oświadczenia do innej osoby.

### Wielu autorów naraz

Na liście autorów zaznacz osoby i wybierz akcję **„Pobierz odpowiedniki
z PBN (w tle)”**. Zadanie działa w tle i ustawia odpowiednik **tylko**
przy wskazaniach jednoznacznych (każde z wpisem w historii autora);
pozostałych autorów wymienia w raporcie z powodem: do ręcznego wyboru,
możliwy duplikat autora, nie znaleziono. Raport i postęp: odnośnik
w komunikacie po zleceniu albo menu **Wprowadzanie danych → Pobieranie
odpowiedników z PBN**. Jednym zleceniem można objąć najwyżej 500 autorów bez
odpowiednika.

## Wyróżnione publikacje autora

Autor może wskazać i uszeregować **wyróżnione prace**, które pojawią się na
jego [stronie autora](../uzytkownik/przegladanie-i-wyszukiwanie.md#strona-autora)
— pod warunkiem, że uczelnia włączyła sekcję „Wybrane publikacje” w układzie
podstrony (patrz
[układ podstrony autora](../administrator/ogolna.md#układ-podstrony-autora-profil-autora)).

Najwygodniej edytuje ją sam autor — z wyszukiwarką własnych prac (patrz
[Mój profil autora](../uzytkownik/moj-profil-autora.md#wyróżnione-publikacje)).
Redaktor może to zrobić w tabeli **„Wybrane publikacje autora”** na dole
formularza autora, ale tam wskazuje się pracę technicznie — typem rekordu
(np. wydawnictwo ciągłe) i jego numerem ID — oraz kolejnością.

## Historia zmian autora i przywracanie poprzedniej wersji

Każda zmiana rekordu autora jest zapisywana jako **wersja** — zarówno edycja
w module redagowania, jak i samodzielna edycja profilu przez autora na stronie
(biogram, zdjęcie, linki do profili w serwisach zewnętrznych, wyróżnione
publikacje). Wersja obejmuje dane autora i jego wyróżnione publikacje.

Historię otwiera przycisk **„Historia”** w prawym górnym rogu formularza
autora. Przy każdej wersji widać **kto i kiedy** wprowadził zmianę oraz
**co zmieniono** (np. „Samodzielna edycja profilu przez stronę: Biogram,
Zdjęcie” albo „…: wyróżniono pracę »Tytuł«”). Kliknięcie daty pokazuje
autora w stanie z tej wersji (tylko do podglądu, bez edycji), a przycisk
**„♻️ Przywróć tę wersję”** na dole strony przywraca ten stan (samo
przywrócenie także trafia do historii, więc da się je cofnąć). Dwie wersje
można też **porównać**: zaznacz wersję starszą (lewe kółko) i nowszą (prawe kółko),
a potem kliknij „Porównaj zaznaczone wersje” — zobaczysz tylko pola, które
się zmieniły.

Uwagi:

- Pierwsza wersja autora, który nie był edytowany od włączenia wersjonowania,
  powstaje automatycznie tuż przed pierwszą zmianą (komentarz „Stan sprzed
  pierwszej zarejestrowanej zmiany”) — dzięki temu i tę zmianę można cofnąć.
- Zmiany sprzed włączenia wersjonowania widać pod spodem, w tabeli
  **„Wcześniejsza historia”** — tam jest tylko informacja kto i kiedy, bez
  możliwości przywrócenia.
- Przywrócenie wersji **nie cofa** miejsc pracy, dyscyplin ani absencji
  (zmiany w nich widać w historii, ale poprawia się je ręcznie w tabelach
  formularza) — przypisania dyscyplin wpływają na ewaluację, a miejsca pracy
  mogą należeć do innej uczelni. Aktualna jednostka jest po przywróceniu
  przeliczana z bieżących miejsc pracy. Nie zmieniają się też dane wyliczane
  (liczba udziałów dla autora za rok).
- Odzyskiwanie usuniętych autorów jest dostępne tylko dla superużytkownika.
