# PBN: wysyłanie prac, kolejka i porównanie z BPP

Przewodnik dla redaktorów, którzy wysyłają prace z BPP do Polskiej
Bibliografii Naukowej (PBN). Po kolei: **jak zalogować się do PBN z poziomu
BPP, jak wysłać jedną pracę albo wiele naraz, jak czytać kolejkę eksportu
i co zrobić z komunikatem o błędzie** — a na koniec, jak sprawdzić, czego
brakuje po stronie BPP albo PBN.

Konfigurację integracji (adres API, aplikacja i token w PBN, konto do
operacji w tle) robi administrator — opisuje ją strona
[Integracja z PBN API](../administrator/integracja-pbn.md).

## Zanim zaczniesz {#zanim-zaczniesz}

**Uprawnienia.** Potrzebujesz konta z dostępem do modułu redagowania i grupy
**„wprowadzanie danych”**. Dopiero wtedy w górnym menu widać pozycję
**PBN**.

**Menu PBN pojawia się tylko wtedy, gdy uczelnia ma włączoną integrację**
(„Czy używać integracji z PBN?” w ustawieniach uczelni). Przyciski
**„Zapisz i wyślij do PBN”** w formularzu pracy wymagają drugiego
ustawienia — „Włącz opcjonalną aktualizację przy edycji”. Jeśli ich nie
widzisz, poproś administratora.

**Konto w PBN.** Wysyłasz prace **swoim** kontem PBN — z rolą, która
pozwala dodawać publikacje instytucji. Wyjątek: administrator może
w Twoim koncie BPP ustawić pole „przedstawiaj w PBN jako” — wtedy prace
zlecone **w tle** idą kontem wskazanej osoby i to ona musi być
zalogowana do PBN.

![Menu „integracje”: autoryzacja, import i pobieranie danych, kolejka eksportu, komparatory](../images/redaktor/pbn-wysylka-i-synchronizacja/01-menu-pbn.png)

Pierwsza kolumna menu **integracje** to praca z danymi PBN (autoryzacja,
import, pobieranie, wysyłka, kolejka), druga — narzędzia do porównywania
BPP z PBN, trzecia — POL-on.

## 1. Zaloguj się do PBN („autoryzuj PBN API”) {#autoryzacja}

BPP nie zna Twojego hasła do PBN. Zamiast tego raz na jakiś czas
**autoryzujesz** BPP — PBN wydaje wtedy przepustkę (token), z którą BPP
wysyła prace w Twoim imieniu.

1. Menu **integracje** → **autoryzuj PBN API**.
2. Zostaniesz przeniesiony na stronę logowania PBN. Zaloguj się swoim
   kontem PBN i potwierdź dostęp dla aplikacji BPP.
3. PBN odeśle Cię z powrotem do BPP, na stronę, z której zaczynałeś.
   U góry pojawi się komunikat **„Autoryzacja w PBN API przeprowadzona
   pomyślnie.”**

Jeśli adres autoryzacji otworzysz z zakładki albo wpiszesz go ręcznie,
BPP najpierw pokaże stronę pośrednią — kliknij **„Przejdź do logowania
w PBN”**:

![Strona „Za chwilę zalogujesz się w PBN” z przyciskiem „Przejdź do logowania w PBN”](../images/redaktor/pbn-wysylka-i-synchronizacja/02-autoryzacja.png)

**Jak długo to działa?** BPP uznaje autoryzację za ważną przez
**24 godziny**. Potem autoryzuj się ponownie. Gdy przepustka wygaśnie,
a w kolejce czekają zlecone przez Ciebie prace, na każdej stronie BPP
zobaczysz niebieski komunikat **„W kolejce na wysłanie do PBN czeka …
wyedytowanych przez Ciebie rekord(y/ów), ale nie jesteś zalogowany/a do
PBN. Kliknij tutaj, aby autoryzować się w PBN.”** Wystarczy kliknąć
odnośnik.

!!! tip "Prace czekające na autoryzację ruszą same"
    Prace, które w kolejce czekały na Twoje zalogowanie (status
    „Oczekuje na autoryzacje uzytkownika”), BPP wysyła ponownie
    **automatycznie** zaraz po udanej autoryzacji.

## 2. Wyślij jedną pracę {#jedna-praca}

Otwórz pracę w module redagowania (wydawnictwo ciągłe albo zwarte). Na
dolnym pasku, obok zwykłego „Zapisz”, są dwa przyciski:

![Dolny pasek formularza: „Zapisz i wyślij do PBN w tle” i „Zapisz i wyślij do PBN”](../images/redaktor/pbn-wysylka-i-synchronizacja/03-przyciski-wyslij.png)

| Przycisk | Co się dzieje | Kiedy wybrać |
|---|---|---|
| **Zapisz i wyślij do PBN** | BPP zapisuje pracę i od razu wysyła ją do PBN. Czekasz na odpowiedź, wynik widzisz w komunikatach u góry formularza. | Gdy chcesz od razu wiedzieć, czy się udało, i poprawić błąd na miejscu. |
| **Zapisz i wyślij do PBN w tle** | BPP zapisuje pracę i dopisuje ją do **kolejki eksportu**. Wysyłka odbywa się na serwerze, możesz pracować dalej. | Gdy PBN odpowiada wolno, gdy wysyłasz wiele prac po kolei albo gdy nie jesteś teraz zalogowany do PBN. |

### Wysyłka od razu — czytanie komunikatów

Po kliknięciu **„Zapisz i wyślij do PBN”** formularz otwiera się ponownie,
a nad nim pojawiają się komunikaty:

![Komunikaty po wysyłce: powód odmowy wysyłki, przypomnienie o autoryzacji](../images/redaktor/pbn-wysylka-i-synchronizacja/04-komunikaty-wysylki.png)

- **zielony** „Dane w PBN dla rekordu … zostały zaktualizowane” — sukces;
  obok są odnośniki „Kliknij tutaj, aby otworzyć w PBN” i „Otwórz widok
  wysłanych danych”,
- **czerwony** „Rekord … NIE został wysłany do PBN. Ci autorzy mają w tej
  pracy przypiętą dyscyplinę i afiliują, ale nie mają ani odpowiednika
  w PBN, ani identyfikatora ORCID …” — praca **nie** poszła, bo
  oświadczenie wymienionych osób by przepadło. Pod komunikatem jest lista
  autorów z odnośnikami do ich formularzy; co zrobić — w punkcie
  [Autor bez odpowiednika w PBN i bez ORCID](#autor-bez-identyfikatora),
- **niebieski** „Autor … nie ma odpowiednika w PBN — jego oświadczenie
  zostanie wysłane z identyfikatorem ORCID” — tylko informacja, praca
  została wysłana,
- **żółty** „Rekord … nie zostanie wysłany do PBN: …” — praca **nie**
  poszła; po dwukropku jest powód (na obrazku: język pracy nie ma
  odpowiednika w PBN). Sposoby naprawy — w tabeli
  [Komunikat → co zrobić](#komunikaty),
- **niebieski** — przypomnienie o autoryzacji (punkt 1).

### Autor bez odpowiednika w PBN i bez ORCID {#autor-bez-identyfikatora}

Oświadczenie o dyscyplinie PBN przypisuje do **osoby**, więc BPP musi mu
podać, o kogo chodzi: przez **Odpowiednik w PBN** autora albo przez jego
**Identyfikator ORCID**. Jeżeli autor ma w pracy przypiętą dyscyplinę,
afiliuje w jednostce uczelni, a nie ma ani jednego, ani drugiego — BPP
**nie wysyła tej pracy wcale** i pokazuje listę takich autorów. (Dawniej
praca szła do PBN bez oświadczenia tej osoby, z samym żółtym ostrzeżeniem,
które łatwo było przeoczyć.)

Co zrobić — do wyboru:

1. kliknij autora na liście i w jego formularzu ustaw **Odpowiednik
   w PBN** — najprościej przyciskiem
   [„Pobierz z PBN”](autorzy.md#pobierz-z-pbn); przy wielu autorach
   zaznacz ich na liście autorów i użyj akcji **„Pobierz odpowiedniki
   z PBN (w tle)”** albo **importera autorów PBN** z menu **integracje**, albo
2. wpisz autorowi **Identyfikator ORCID** — wtedy oświadczenie pójdzie
   z ORCID-em; PBN przypisze je do osoby, jeśli zna ten ORCID,
3. jeżeli ta osoba **nie powinna** być oświadczana w tej pracy — w pracy,
   w wierszu tego autora, odepnij dyscyplinę albo popraw afiliację.

Potem wyślij pracę ponownie. To samo dotyczy wysyłki w tle, akcji „Wyślij
do PBN” na liście prac i [wysyłki samych oświadczeń](oswiadczenia.md):
w kolejce eksportu taka praca trafia do **błędów merytorycznych**, a na
stronie wpisu jest ta sama lista autorów z odnośnikami.

Zatrzymanie nie zależy od ustawienia uczelni „Wysyłaj prace bez
oświadczeń”. Praca, w której **nikt** nie ma przypiętej dyscypliny, jest
wysyłana jak dotąd (przy włączonym ustawieniu — bez oświadczeń).

Administrator może to zatrzymanie wyłączyć ustawieniem uczelni **Wysyłaj
prace, gdy autor nie ma identyfikatora w PBN** (zob.
[konfiguracja PBN](../administrator/konfiguracja-pbn.md)). Praca jest wtedy
wysyłana **bez oświadczeń** takich autorów, a po wysyłce — obok zielonego
komunikatu o sukcesie — pojawia się żółte ostrzeżenie „UWAGA: oświadczenia
rekordu … w PBN są NIEPEŁNE. Z 10 autorów z przypiętą dyscypliną do PBN
trafiło 5 oświadczeń, pominięto 5” z listą pominiętych autorów
i odnośnikami do ich formularzy. Przy wysyłce w tle to samo ostrzeżenie
jest na stronie wpisu w kolejce eksportu (ramka „Oświadczenia w PBN są
niepełne”), a przy [wysyłce samych oświadczeń](oswiadczenia.md) —
w logu przy danej pracy. Po uzupełnieniu autora wyślij pracę ponownie, żeby
dosłać brakujące oświadczenia.

Administrator może sprawdzić, ilu prac i autorów to dotyczy, poleceniem
`python src/manage.py pbn_oswiadczenia_bez_identyfikatora` (opcje
`--rok-od`, `--rok-do`, `--uczelnia-id`, `--szczegoly`); polecenie niczego
nie zmienia i nie łączy się z PBN.

#### Importer autorów PBN: „ten autor ma już przypisany inny profil PBN” {#importer-inny-profil-pbn}

Importer autorów PBN pokazuje naukowców PBN, których nie ma jeszcze w BPP,
i podpowiada pasującego autora BPP (po ORCID, identyfikatorach albo po
imieniu i nazwisku). Jeżeli podpowiedziany autor jest już powiązany
z **innym** profilem w PBN, nie da się go powiązać drugi raz — autor w BPP
ma jeden **Odpowiednik w PBN**. Importer pokazuje wtedy żółtą ramkę
„Możliwe dopasowanie: … — ten autor ma już przypisany inny profil PBN”
z numerem tego profilu, bez przycisku **Powiąż**. Takich naukowców nie
liczy też **Powiąż wszystkich z dopasowaniem** ani **Utwórz wszystkich bez
dopasowania**; w statystykach są osobno, jako „Dopasowani do autora z innym
profilem PBN”.

Co zrobić:

- **to ta sama osoba** — w PBN istnieje zdublowany profil; zgłoś w PBN
  scalenie obu profili, a do tego czasu pomiń nowy profil przyciskiem
  **Ignoruj**,
- **to inna osoba o tym samym nazwisku** — kliknij **Utwórz w BPP**.

Jeżeli do **jednego** autora bez profilu PBN pasuje **kilka** profili PBN,
**Powiąż wszystkich z dopasowaniem** nie wiąże żadnego z nich i wymienia je
w podsumowaniu. Właściwy profil wybierz przyciskiem **Powiąż** przy jednym
z nich; pozostałe zostaną potem oznaczone żółtą ramką jak wyżej.

Przyciski zbiorcze działają na liście, którą widać na stronie: po wpisaniu
nazwiska w **Szukaj** obejmują tylko wyniki wyszukiwania, a przy wyłączonym
**Pokaż naukowców ze wszystkich instytucji** — tylko pracowników uczelni.

#### Autor zatrudniony w uczelni według PBN, a w BPP „spoza uczelni” {#autor-pbn-jednostka-domyslna}

PBN (i POL-on) podaje zatrudnienie naukowca tylko na poziomie uczelni, bez
wydziału ani jednostki. Autor utworzony w BPP z profilu PBN (krok **Import
autorów** w imporcie z PBN albo **Utwórz w BPP** / **Utwórz wszystkich bez
dopasowania** w importerze autorów PBN) trafia więc do **jednostki
domyślnej** uczelni, w której PBN podaje bieżące zatrudnienie (np.
„Jednostka Domyślna UAFM”), z datami rozpoczęcia i zakończenia pracy z PBN. Właściwą
jednostkę ustawia potem import kadrowy (**Import pracowników**) albo
redaktor w formularzu autora.

Starsze wersje BPP nie robiły tego przypisania: autor bez prac wyglądał na
autora spoza uczelni („Autor spoza uczelni” na jego stronie), choć w PBN był
pracownikiem. Takie rekordy uzupełnia polecenie administratora
`python src/manage.py przypisz_autorow_pbn_do_jednostki_domyslnej`
(bez `--wykonaj` tylko pokazuje listę; `--uczelnia SKRÓT` zawęża do jednej
uczelni). Autorzy, którzy mają już jakiekolwiek przypisanie do jednostki
uczelni (także zakończone), nie są ruszani; przypisanie tylko do jednostki
obcej nie wystarcza. Podgląd pokazuje też wiersz „aktualna jednostka: X → Y”
przy autorach, którym przypisanie zmieni aktualną jednostkę — np. osobie
z jednostką innej uczelni, którą PBN podaje jako zatrudnioną także tutaj.

### Tom i numer zeszytu artykułu („Numer czasopisma” w PBN) {#numer-czasopisma}

Przy artykule BPP wysyła do PBN tom i numer zeszytu z pól **„Tom”**
i **„Nr zeszytu”** (gdy są puste, odczytuje je z pola **„Informacje”**).
Jeśli praca ma wypełnione pole **„Nr zeszytu”**, BPP wypełnia w PBN także
**„Numer czasopisma”** w sekcji **„Źródło”** (numer, tom i rok), więc nie
trzeba go dodawać w PBN ręcznie. Numeru odczytanego z „Informacji” BPP do
„Numeru czasopisma” nie bierze: odczyt tego pola bywa niecelny (np. z „2023
vol. 12 100234” wychodzi numer „100234”, a to numer artykułu), a błędny
numer założyłby w PBN zły zeszyt. Żeby „Numer czasopisma” się wypełnił,
wpisz numer w pole „Nr zeszytu”.

Gdy pole „Nr zeszytu” jest puste, „Numer czasopisma” w PBN zostaje pusty,
a tom trafia do PBN jak dotąd („Numer tomu” w danych podstawowych). Tak
jest np. w czasopismach publikujących w trybie ciągłym: artykuł ma tylko
tom i numer artykułu (np. `e01726178`), a zeszytów nie ma.
Crossref oznacza takie artykuły numerem zeszytu „0”. BPP traktuje „0”
jak brak numeru: nie wpisują go importer publikacji (z Crossrefu i z PBN),
import z PBN ani przycisk „Uzupełnij strony, tom, nr zeszytu”, a z prac, które
już go mają, nie jest wysyłany do PBN.

Gdy pole **„Strony”** jest puste, BPP wysyła do PBN strony odczytane z pola
**„Szczegóły”**. Numer artykułu wpisany tam w całości (np. `e01726178`, tak
wpisuje go importer publikacji z Crossrefu) trafia do PBN jako „Strony od–do”
bez zmian, razem z literą na początku. Za numer artykułu BPP uznaje tylko
pojedynczą wartość „e” + cyfry. Zakres z literami (np. `e79-e82`, `S12-S19`)
to strony i trafia do PBN w całości; zapis typu `s12` to strona 12.
PBN nie ma osobnego pola na numer artykułu. W samym BPP to nie są strony,
więc przycisk „Uzupełnij strony, tom, nr zeszytu” w formularzu pracy nie
wpisuje numeru artykułu do pola „Strony” — zostawia je puste.

### W PBN jest mniej autorów niż w BPP {#mniej-autorow-w-pbn}

BPP wysyła do PBN **wszystkich** autorów pracy — także tych, którzy nie
mają odpowiednika w PBN (idą jako samo imię i nazwisko). Zaraz po udanej
wysyłce BPP pobiera z PBN zapisany rekord i porównuje liczbę autorów. Gdy
PBN zapisał ich mniej, obok zielonego komunikatu o sukcesie pojawia się
żółte ostrzeżenie:

> UWAGA: PBN zapisał 4 z 6 wysłanych autorów — w PBN brakuje 2.
> Prawdopodobnie brakuje: …

Liczby są pewne; nazwiska to wskazówka (dopasowanie po imieniu i nazwisku,
a PBN może zapisać osobę pod inną pisownią). Co zrobić: otwórz pracę w PBN
i sprawdź listę autorów, wymienionym autorom ustaw w BPP **Odpowiednik
w PBN** i wyślij pracę ponownie. Przy wysyłce w tle to samo ostrzeżenie
jest w komunikacie wpisu w kolejce eksportu.

#### Mniej autorów w profilu instytucji {#mniej-autorow-w-profilu-instytucji}

Częstszy przypadek: sam rekord publikacji w PBN ma komplet autorów, a mniej
widać ich dopiero w **profilu instytucji** — czyli tam, gdzie uczelnia
składa oświadczenia. BPP sprawdza po wysyłce także profil instytucji
i ostrzega osobnym komunikatem:

> UWAGA: w profilu instytucji w PBN jest 1 z 3 wysłanych autorów — brakuje 2.
> Prawdopodobnie brakuje: …

Profil instytucji bywa aktualizowany przez PBN z opóźnieniem albo wskazuje
inną wersję pracy niż bieżąca, więc tuż po pierwszej wysyłce ostrzeżenie
może być przejściowe.

Sprawdzenie działa przy wysyłce z formularza rekordu, akcją „Wyślij do
PBN” i z kolejki eksportu. Gdy PBN nie zwróci wpisu pracy z profilu
instytucji, BPP niczego nie porównuje (nie sięga po dane pobrane wcześniej).

Porównanie liczy razem autorów, redaktorów i tłumaczy. BPP niczego przy
tym w PBN nie poprawia — tylko pokazuje różnicę.

### Praca jest już w PBN — przycisk „Pobierz z PBN” {#pobierz-po-isbn-doi}

Jeżeli praca (albo książka, z której pochodzi rozdział) jest już w PBN, nie
wysyłaj jej drugi raz — powiąż ją z istniejącym rekordem. Przy pustym polu
**Odpowiednik w PBN** (zakładka **Identyfikatory i linki**, pod DOI) jest
jeden przycisk **„🔎 Pobierz z PBN”** (dawniej osobne „Pobierz po DOI” i „Pobierz po ISBN”). Nie wybierasz, według czego
szukać — BPP próbuje po kolei wszystkiego, co jest w formularzu:

1. **DOI**,
2. **Adres WWW** i **Publiczny adres WWW** (porównanie z adresem pracy
   w PBN; `http://`/`https://` i końcowy ukośnik nie mają znaczenia; sam
   adres strony wydawcy, bez ścieżki do pracy, nie jest brany pod uwagę),
3. **ISBN** i **E-ISBN** (wydawnictwa zwarte).

Każdy identyfikator jest szukany najpierw w danych z PBN już pobranych do
BPP i w pracach BPP, które mają ustawiony odpowiednik — to trwa chwilę.
Jeżeli tam nic nie ma, BPP pyta serwer PBN: o DOI tak, jak je wpisano,
i małymi literami (adres `https://doi.org/` przed DOI nie przeszkadza),
o ISBN bez myślników i z myślnikami, w odmianie 13- i 10-cyfrowej. Po
adresie WWW serwer PBN szukać nie pozwala, więc adres jest sprawdzany tylko
w danych pobranych do BPP.

Wynik pojawia się **pod przyciskiem** (bez wyskakujących okienek):

| Co widzisz | Co to znaczy |
|---|---|
| ✅ „Znaleziono po: DOI … Wstawiono: …” | rekord wskazany jednoznacznie — jest już w polu **Odpowiednik w PBN**. **Zapisz pracę**, żeby go zachować |
| 👉 lista rekordów z przyciskami **„Wybierz”** | BPP coś znalazło, ale nie ma pewności (kilka rekordów, inny tytuł albo inny rodzaj niż w formularzu) — wybierz właściwy; przy każdym jest tytuł, rok i rodzaj w PBN. Lista ma najwyżej 10 pozycji: najpierw rekordy o zgodnym tytule, potem z rokiem z formularza |
| ℹ️ „Nie udało się znaleźć odpowiednika w PBN (sprawdzono: …)” | pod żadnym z wymienionych identyfikatorów PBN tej pracy nie zna |
| ℹ️ „Uzupełnij DOI, adres WWW lub ISBN…” | formularz nie ma żadnego identyfikatora, po którym da się szukać |

BPP wstawia rekord bez pytania tylko wtedy, gdy nie ma żadnej wątpliwości:

- **rodzaj rekordu się zgadza** — artykuł w BPP z artykułem w PBN, książka
  z książką, rozdział z rozdziałem. Rodzaj pracy BPP bierze z formularza
  (wydawnictwo ciągłe to artykuł; w zwartym decyduje **Charakter formalny**
  i to, czy wskazano **Wydawnictwo nadrzędne**), **oraz**
- **DOI** wskazuje dokładnie jeden rekord albo rekord znaleziony po
  **adresie WWW / ISBN** ma **ten sam tytuł** co praca w formularzu.

W każdym innym przypadku — także gdy rodzaju nie da się ustalić (np. nowe
wydawnictwo zwarte bez wybranego charakteru formalnego) — rekord trafia na
listę do wyboru. Jeżeli jedyną przeszkodą jest nieustalony rodzaj pracy,
pod listą zobaczysz podpowiedź 💡: **„Wybierz »Charakter formalny«, żeby BPP
mogło samo wstawić pasujący rekord”** (wybierz charakter i kliknij przycisk
ponownie) albo — gdy charakter jest wybrany, ale nie jest ani książką, ani
rozdziałem — wyjaśnienie, że w takim przypadku rekord zawsze wybierasz
ręcznie. Rekordy **usunięte w PBN** są pomijane. Przycisk niczego
nie zapisuje — zmiana
trafia do bazy dopiero, gdy zapiszesz pracę. Gdy praca **ma już**
odpowiednik w PBN, przycisku nie ma (wraca po wyczyszczeniu pola).

Jeśli pod wynikiem jest dopisek o logowaniu do PBN — BPP przeszukało tylko
dane już pobrane; zaloguj się do PBN (menu **integracje → autoryzuj PBN API**) i kliknij
jeszcze raz, żeby sprawdzić także serwer PBN. Dopisek **„Serwer PBN nie
odpowiada”** znaczy to samo z innego powodu: BPP czeka na PBN najwyżej
kilkadziesiąt sekund i pokazuje wynik z danych już pobranych — spróbuj
ponownie później.

Ten sam przycisk jest w formularzu **autora** (patrz
[Autorzy](autorzy.md#pobierz-z-pbn)), **źródła** (szuka po ISSN, E-ISSN
i nazwie) oraz **wydawcy** (po nazwie) — tam BPP szuka w słownikach PBN
pobranych do BPP, a pozycje z wykazu ministerialnego pokazuje pierwsze (⭐).

!!! warning "Rozdział i książka mają ten sam ISBN"

    Rozdział nosi ISBN książki, więc po samym ISBN BPP znajdzie zwykle
    **książkę** — podobnie, gdy rozdziałowi wpisano DOI książki albo
    zatytułowano go jak cały tom. Dlatego rekord `BOOK` nigdy nie jest
    wstawiany rozdziałowi sam, tylko trafia na listę do wyboru. Nie wybieraj rekordu `BOOK` jako
    odpowiednika rozdziału. Rozdział wprowadź z **wydawnictwem nadrzędnym**
    (książką), książce ustaw odpowiednik w PBN, a rozdział wyślij do PBN —
    albo, jeśli rozdział już jest w PBN, wybierz rekord `CHAPTER`.

### Odpowiedniki dla wielu prac naraz {#pobierz-odpowiedniki-grupowo}

Na liście **wydawnictw ciągłych** i **wydawnictw zwartych** zaznacz prace
i z listy akcji wybierz **„Pobierz odpowiedniki z PBN (w tle)”**. BPP dla
każdej zaznaczonej pracy bez odpowiednika robi to samo, co przycisk
„Pobierz z PBN”, ale w tle — możesz pracować dalej. To jest **pobieranie**:
do PBN nic nie jest wysyłane.

- Po zleceniu zobaczysz komunikat z odnośnikiem **„zobacz postęp
  i raport”**. Strona odświeża się sama; po zakończeniu dostaniesz
  powiadomienie. Wszystkie swoje zlecenia znajdziesz w module redagowania,
  w menu **Wprowadzanie danych → Pobieranie odpowiedników z PBN**.
- Jednym zleceniem można objąć najwyżej **500 prac** bez odpowiednika —
  przy większej liczbie zawęź listę filtrami (np. rokiem) i powtórz.
- Prace, które mają już odpowiednik, są pomijane.

Raport dzieli prace na grupy:

| Grupa | Co się stało |
|---|---|
| ✅ Znaleziono i ustawiono odpowiednik | praca dostała odpowiednik (w raporcie: po czym); w **Historii** pracy jest wpis „PBN UID ustawiony automatycznie (grupowo) po: …” |
| 👉 Do ręcznego wyboru | kilku kandydatów albo dopasowanie niepewne (inny tytuł, inny albo nieustalony rodzaj rekordu — np. ISBN lub DOI książki przy rozdziale; praca zmieniona w trakcie wyszukiwania) — **niczego nie ustawiono**; otwórz pracę z raportu i wybierz przyciskiem „Pobierz z PBN”. Gdy jedynym powodem jest charakter formalny, który nie mówi, czy praca jest książką, czy rozdziałem, raport to dopisuje |
| ⚠️ Odpowiednik przypisany do innego rekordu | znaleziony rekord PBN ma już inna praca w BPP (także w koszu) — to zwykle duplikat; niczego nie ustawiono |
| ❌ Nie znaleziono odpowiednika | PBN nie zna pracy pod sprawdzonymi identyfikatorami |
| ✏️ Brak danych do wyszukania | praca nie ma DOI, adresu WWW ani ISBN — uzupełnij |
| 🔌 Błąd połączenia z PBN | serwer PBN nie odpowiedział — zleć akcję ponownie dla tych prac |

Gdy zadanie zostanie przerwane (np. restart serwera) i przez 15 minut nie ma
postępu, strona zlecenia pokaże **„Zlecenie zostało przerwane”** i przycisk
**„🔁 Ponów zlecenie”** — dotychczasowy raport zostaje, zadanie dokończy
pozostałe prace.

Żeby BPP mogło pytać serwer PBN, musisz być **zalogowany do PBN** (menu
**integracje → autoryzuj PBN API**) w chwili zlecania. Bez tego zadanie przeszuka tylko
dane już pobrane do BPP, a raport to zaznaczy („tylko w lokalnej kopii
danych z PBN”).

### Wysyłka w tle

Po **„Zapisz i wyślij do PBN w tle”** zobaczysz komunikat **„Utworzono
zlecenie wysyłki rekordu … w tle do PBN. Kliknij tutaj, aby śledzić
stan.”** Odnośnik prowadzi do wpisu w kolejce eksportu (punkt 4).

![Komunikat „Utworzono zlecenie wysyłki rekordu … w tle do PBN” z odnośnikiem „Kliknij tutaj, aby śledzić stan”](../images/redaktor/pbn-wysylka-i-synchronizacja/05-wyslij-w-tle.png)

Jeśli ta praca już czeka w kolejce, BPP nie doda jej drugi raz — pokaże
**„Rekord … jest już w kolejce do eksportu do PBN.”**

## 3. Wyślij wiele prac naraz {#wiele-prac}

1. W module redagowania otwórz listę **wydawnictw ciągłych** albo
   **zwartych** i zawęź ją (filtr, wyszukiwanie), np. do jednego roku.
2. Zaznacz prace w pierwszej kolumnie.
3. Na dolnym pasku wybierz akcję **„Wyślij do PBN w tle”** i kliknij
   **„Wykonaj”**.

![Lista wydawnictw ciągłych: zaznaczone prace, akcja „Wyślij do PBN w tle”, przycisk „Wykonaj”](../images/redaktor/pbn-wysylka-i-synchronizacja/06-akcja-zbiorcza.png)

BPP potwierdzi: **„Zakolejkowano N rekordów do wysyłki do PBN. Proces
przebiega w tle.”** Prace pojawią się w kolejce eksportu po chwili.

| Akcja | Limit | Uwagi |
|---|---|---|
| **Wyślij do PBN w tle** | do **2000** prac naraz | zalecana; prace już czekające w kolejce są pomijane |
| **Wyślij do PBN** | do **10** prac naraz | wysyła od razu, jedna po drugiej — przy większej liczbie BPP odmówi: „Możesz wysłać maksymalnie 10 rekordów naraz.” |

## 4. Kolejka eksportu do PBN {#kolejka}

Menu **integracje** → **kolejka eksportu do PBN** pokazuje każdą pracę wysyłaną
w tle: kto ją zlecił, kiedy, ile było prób i jak się skończyło.

![Kolejka eksportu do PBN: przyciski zbiorczej ponownej wysyłki i filtry statusów](../images/redaktor/pbn-wysylka-i-synchronizacja/07-kolejka-lista.png)

### Statusy

Przyciski filtrów u góry liczą wpisy w każdym stanie; ikona w kolumnie
**Status** mówi to samo dla pojedynczej pracy.

| Filtr (ikona w kolumnie Status) | Znaczenie | Co zrobić |
|---|---|---|
| **Zakonczone pomyslnie** (ptaszek) | praca jest w PBN | nic |
| **Bledy merytoryczne** (trójkąt) | PBN albo BPP odrzuciły **dane pracy** (brak DOI, brak oświadczeń, autor z dyscypliną bez odpowiednika w PBN i bez ORCID, błąd walidacji w PBN) | popraw pracę i wyślij ponownie |
| **Bledy techniczne** (krzyżyk) | awaria po drodze (np. błąd serwera PBN, brak uprawnień konta) | wyślij ponownie; jeśli wraca — zgłoś (patrz niżej) |
| **W trakcie/oczekujace** (zegar) | zlecona, wysyłana albo czeka na ponowienie | poczekaj |
| w tym: (kłódka) | czeka, aż zlecający **zaloguje się do PBN** | autoryzuj się (punkt 1) |
| **Wykluczone** (kółko z minusem) | tego rodzaju pracy BPP celowo nie wysyła (ustawienie charakteru formalnego, praca bez punktów przy wyłączonym eksporcie PK=0) | to nie błąd; zmienić może tylko administrator |

BPP **sam ponawia** wysyłkę, gdy przyczyna jest przejściowa: po
zablokowaniu pracy w PBN — po kilku minutach, przy pracach serwisowych
PBN — po kilku godzinach. Błędów merytorycznych nie ponawia — czekają na
Ciebie.

### Przyciski zbiorcze

Nad filtrami (widać tylko te, które mają coś do zrobienia):

- **Obudz wysylke (N)** — wysyła wpisy, których nikt jeszcze nie
  podjął,
- **Wyslij ponownie bledy techniczne (N)** — ponawia wszystkie błędy
  techniczne,
- **Wyslij oczekujace (N)** — ponawia wpisy czekające na autoryzację
  (najpierw się zaloguj),
- pod filtrami **Wyslij widoczne rekordy** — ponawia to, co jest akurat
  na liście (do 100 wpisów); najpierw zawęź listę filtrem, rokiem albo
  wyszukiwaniem w tytule.

**Odswiezaj co 5 sekund** odświeża tabelę bez przeładowania strony.

### Czytanie błędu

Pod każdą pracą zakończoną błędem lista pokazuje skrót powodu:

![Lista błędów w kolejce: wykluczenie, błąd HTTP 500, brak oświadczeń, brak DOI/WWW, zduplikowany ISBN, błąd walidacji PBN](../images/redaktor/pbn-wysylka-i-synchronizacja/08-kolejka-bledy.png)

Kliknij wiersz (albo **Szczegoly**), aby otworzyć pełny opis:

![Szczegóły wpisu kolejki: powód błędu, „Edytuj w admin”, „Wyslij do PBN”](../images/redaktor/pbn-wysylka-i-synchronizacja/09-kolejka-szczegoly.png)

1. **Przeczytaj powód.** Przy błędzie od PBN widać „Blad po stronie PBN
   -- kod …” i **Szczegoly bledu** — nazwę pola i komunikat PBN (na
   obrazku: brak daty udostępnienia w otwartym dostępie).
2. **Popraw pracę** — **Edytuj w admin** otwiera jej formularz.
3. **Wyślij ponownie** — przycisk **Wyslij do PBN** na stronie
   szczegółów (albo „Zapisz i wyślij do PBN w tle” w formularzu pracy).

Niżej na stronie szczegółów:

- **Wyslane dane JSON** — dokładnie to, co poszło do PBN; przyciski
  „JSON wyslanych danych” (kopiuje) i „Pobierz plik JSON”,
- **Zgloszenie do helpdesku PBN** — kopiuje do schowka gotową treść
  zgłoszenia z opisem błędu i wysłanymi danymi; wklej ją w e-mail do
  pomocy technicznej PBN, gdy błąd leży po ich stronie,
- **Prompt dla AI** — kopiuje opis problemu do wklejenia w czat AI,
- **Historia komunikatow** — wszystkie próby wysyłki po kolei,
- **Usun z kolejki** — usuwa wpis (pracy nie usuwa, ani w BPP, ani
  w PBN).

## 5. Import, pobieranie danych i komparatory {#import-pobieranie-komparatory}

Te narzędzia działają w drugą stronę — **z PBN do BPP** — i łatwo je
pomylić.

| | **Import z PBN** | **Pobieranie danych z PBN** |
|---|---|---|
| Co robi | **tworzy w BPP** rekordy na podstawie PBN: prace, autorów, źródła, wydawców, oświadczenia | odświeża **lokalną kopię** danych PBN przechowywaną w BPP (publikacje i oświadczenia instytucji, osoby, źródła) |
| Czy zmienia rekordy BPP | dodaje tylko te prace, których w BPP jeszcze nie ma (bez powiązanego odpowiednika w PBN); **istniejących nie nadpisuje** | nie — zmienia tylko kopię danych PBN |
| Jak często | jednorazowo (np. przy wdrożeniu BPP) albo „Aktualizacja” — rzadko, świadomie | regularnie, przed każdym porównaniem; strona ostrzega, gdy dane mają ponad 7 dni |
| Wymaga autoryzacji w PBN | tak | tak |

### Import z PBN

**integracje** → **Import z PBN**. Do wyboru są trzy gotowe zestawy:
**Wszystko**, **Aktualizacja** (autorzy, publikacje, oświadczenia
i opłaty) i **Tylko źródła** (źródła i ich punktacja). Bez aktywnej
autoryzacji strona pokazuje „Brak aktywnej sesji PBN” z przyciskiem
**Zaloguj się do PBN**. Postęp i wynik widać w **Historii importów**.

![Import z PBN: ostrzeżenie „Brak aktywnej sesji PBN” i zestawy „Wszystko”, „Aktualizacja”, „Tylko źródła”](../images/redaktor/pbn-wysylka-i-synchronizacja/10-import-z-pbn.png)

!!! warning "Import tworzy nowe rekordy"
    Praca z PBN, której BPP nie powiązał z istniejącym rekordem, zostanie
    dodana jako nowa — to może dać duplikat pracy wprowadzonej wcześniej
    ręcznie. Na bieżącej bazie częściej potrzebujesz **pobierania danych**
    i **komparatorów**, a importu — po uzgodnieniu z administratorem.

### Pobieranie danych z PBN

**integracje** → **pobieranie danych z PBN** („PBN Downloader”). Trzy niezależne
przyciski: **Pobierz publikacje z PBN**, **Pobierz osoby z PBN**,
**Pobierz zrodla z PBN**. Każde pobieranie może potrwać kilka minut;
status (data, użytkownik, ewentualny błąd) widać pod przyciskiem.

![PBN Downloader: przycisk „Pobierz publikacje z PBN” i status pobierania](../images/redaktor/pbn-wysylka-i-synchronizacja/11-pobieranie-danych.png)

### Komparatory — czego brakuje po której stronie

Komparatory porównują BPP z **lokalną kopią** PBN — najpierw pobierz
świeże dane, inaczej wyniki będą nieaktualne (strony same o tym
ostrzegają).

| Narzędzie (menu integracje) | Na co odpowiada |
|---|---|
| **komparator PBN** | przegląd za wybrany okres ewaluacji: ile prac **nigdy nie wysłano** do PBN, prace **w PBN nieistniejące w BPP**, prace i autorzy **skasowani w PBN**, a nadal powiązani w BPP, źródła skasowane w PBN, liczba rozbieżności dyscyplin; każdy kafelek ma przycisk **„Pokaż w module redagowania”** z gotową listą |
| **komparator publikacji PBN** | prace powiązane z PBN, których **dane się różnią** (tytuł, rok, DOI, ISBN, ISSN, WWW, liczba autorów; dodatkowe pola do wyboru); tabela „Wartość w BPP / Wartość w PBN”, eksport do XLSX |
| **komparator źródeł PBN** | czasopisma z inną **punktacją** albo **dyscyplinami** niż w PBN; „Ustaw punkty wg PBN” przepisuje punkty z PBN |
| **komparator udziałów PBN** („Problemy PBN”) | rozbieżności **dyscyplin** autorów w pracach między BPP a oświadczeniami w PBN oraz oświadczenia z PBN, którym w BPP brakuje autora, powiązania autora z pracą albo samej pracy |
| **źródła skasowane w PBN** | źródła usunięte w PBN, do przemapowania na aktualne (zob. [Przemapowanie źródeł](przemapowanie-zrodel.md)) |

![Komparator PBN: sekcja „Publikacje - rozbieżności między PBN a BPP”](../images/redaktor/pbn-wysylka-i-synchronizacja/12-komparator-pbn.png)

Komparator PBN, komparator publikacji, komparator źródeł i komparator
udziałów („Problemy PBN”) mają pod ścieżką nawigacji **pasek „Okres
ewaluacji”** (2022–2025 albo 2026–2030; domyślnie okres bieżący). Wybrany
okres wyznacza lata, dla których strona liczy dane, jest zapamiętywany
i widać go w adresie strony, więc link można komuś wysłać. W komparatorze
publikacji, źródeł i udziałów pola **„Rok od” / „Rok do”** są domyślnie
wypełnione latami wybranego okresu — można wpisać w nie własny zakres.
Kliknięcie innego okresu na pasku przywraca lata tego okresu i wraca na
pierwszą stronę listy (pozostałe filtry zostają).

W instalacji BPP obsługującej więcej niż jedną uczelnię „Problemy PBN”
pokazują tylko oświadczenia instytucji bieżącej uczelni. Uczelnia musi mieć
w tym celu ustawiony identyfikator PBN — administrator robi to w module
redagowania: **Uczelnia** → pole **„Odpowiednik w PBN”**. Bez niego zamiast
listy pojawia się komunikat, że nie da się ustalić, które oświadczenia
dotyczą tej uczelni. W instalacji z jedną uczelnią nic nie trzeba ustawiać.

W takiej instalacji także **komparator PBN** i **komparator publikacji PBN**
pokazują tylko rekordy uczelni, pod której adresem pracujesz (nad listą
widać napis „Pokazuję tylko rekordy uczelni …”):

- praca BPP należy do uczelni, gdy ma co najmniej jednego autora
  z jednostki tej uczelni — prace wspólne kilku uczelni widać u każdej
  z nich;
- publikacja i naukowiec z PBN należą do uczelni, gdy PBN wiąże je z jej
  instytucją (oświadczenie, publikacja instytucji, zatrudnienie) albo gdy
  ich odpowiednik w BPP należy do uczelni.

Kafelki komparatora PBN prowadzą do list w module redagowania z włączonym
filtrem **„uczelnia: tylko …”** (po prawej stronie listy), więc lista
pokazuje te same rekordy co licznik. Źródła skasowane w PBN, zduplikowani
autorzy i komparator źródeł są wspólne dla wszystkich uczelni.

Komparator publikacji pokazuje **gotowe wyniki ostatniego przeliczenia** —
nad listą widać „Stan na …” (datę przeliczenia). Przycisk **Przelicz
porównanie** uruchamia w tle porównanie **wszystkich** prac powiązanych
z PBN (bez limitu liczby prac) z lokalną kopią danych PBN; na stronie postępu
widać pasek z liczbą porównanych prac, a po zakończeniu wraca się do listy.
Do czasu zakończenia lista pokazuje poprzednie wyniki. Zmiany wprowadzone
w BPP i dane pobrane z PBN po przeliczeniu pojawią się dopiero po kolejnym
przeliczeniu. Lista jest stronicowana, a filtry (lata, typ, wyszukiwana
fraza, wybór porównywanych pól) i eksport do XLSX obejmują całość wyników,
nie jedną stronę. Przeliczenie niczego nie wysyła do PBN. Jeśli dane
którejś pracy mają w PBN nietypową postać, nad listą pojawia się „Nie udało
się porównać: N” — pozostałe prace i pola są porównane. Przeliczanie
przerwane (np. restartem serwera) strona rozpoznaje po kilku minutach bez
postępu i pozwala uruchomić je ponownie; dotychczasowe wyniki zostają.
Komparatory źródeł i udziałów mają przycisk **Przebuduj** — przelicza
rozbieżności po pobraniu nowych danych.

### Komparator publikacji PBN — jak porównywane są pola {#komparator-publikacji-pola}

Komparator publikacji porównuje pola tak samo jak
[„Wzbogać z PBN”](wzbogacanie-rekordu.md) w formularzu rekordu — to jedna
reguła porównywania, więc oba narzędzia pokazują te same różnice. Dla
pojedynczej pracy z listy wygodniej użyć „Wzbogać z PBN”: tam wybrane pola
można od razu przenieść do BPP.

| Pole | Co jest różnicą, a co nie |
|---|---|
| Tytuł | znaczniki HTML, encje (`&amp;`), podwójne odstępy i kropka na końcu nie są różnicą (po żadnej stronie); wielkość liter jest |
| Rok, Tom, Numer zeszytu | różnicą jest także wartość wpisana tylko po jednej stronie; tom jest porównywany także dla wydawnictw zwartych |
| DOI | liczy się sam numer — adres `https://doi.org/…` i wielkość liter nie są różnicą |
| Strony | zakres stron z PBN; półpauza zamiast łącznika i odstępy wokół niego nie są różnicą |
| ISSN, ISBN | kreski, odstępy i wielkość znaku kontrolnego „X” nie są różnicą; numer wpisany w BPP w polu e-ISSN / e-ISBN (albo odwrotnie) jest zgodny; numer, który ma tylko jedna strona, jest różnicą — osobno dla „ISSN” i „e-ISSN”, „ISBN” i „e-ISBN” |
| URL/WWW | adres z PBN wpisany w BPP w którymkolwiek z pól adresu (płatny / wolny dostęp) jest zgodny; końcowy „/” nie jest różnicą; adres w BPP przy braku adresu w PBN jest różnicą |
| Język | kod języka z PBN jest zamieniany na język ze słownika BPP (język powiązany z językiem PBN w „Dane systemowe → Języki”); kod spoza słownika jest pokazany wprost |
| Słowa kluczowe | porównywane są zbiory słów — kolejność i wielkość liter nie mają znaczenia; osobno słowa języka głównego („Słowa kluczowe”) i angielskie („Słowa kluczowe (ang.)”); słowa podane w PBN jednym ciągiem są dzielone po przecinku albo średniku |
| Streszczenie | każde streszczenie z PBN osobno, z nazwą języka: zgodne, gdy rekord ma streszczenie o tym samym tekście (znaczniki HTML bez znaczenia); inne w tym samym języku albo brak w tym języku to różnica |

Liczba autorów, wydawca, konferencja, miejsce wydania, seria i punkty są
porównywane jak wcześniej. Wartości dłuższe niż 300 znaków (streszczenia)
są na liście skracane.

## Komunikat → co zrobić {#komunikaty}

Najczęstsze komunikaty z formularza pracy i z kolejki eksportu (w kolejce
ten sam powód bywa poprzedzony nazwą błędu, np. `DOIorWWWMissing:`).

| Komunikat (fragment) | Przyczyna | Co zrobić |
|---|---|---|
| „Najpierw wykonaj autoryzację w PBN API …” | nie jesteś zalogowany do PBN | **integracje** → **autoryzuj PBN API** |
| „Brak dostępu z powodu nieprawidłowego tokena -- wymagana autoryzacja w PBN” / w kolejce „Użytkownik bez autoryzacji w PBN, spróbuję po zalogowaniu do PBN.” | autoryzacja wygasła | autoryzuj się ponownie; wpisy z kolejki ruszą same |
| „Brak dostępu -- najprawdopodobniej użytkownik nie posiada odpowiednich uprawnień po stronie PBN/POLON” / w kolejce „Brak uprawnień …” | Twoje konto PBN nie ma uprawnień do publikacji instytucji | poproś osobę zarządzającą kontami PBN w uczelni o nadanie roli |
| „Musi być DOI lub adres WWW” | praca nie ma DOI ani adresu WWW | uzupełnij DOI albo WWW |
| „Język rekordu "…" nie ma określonego odpowiednika w PBN” | język nie jest powiązany ze słownikiem PBN | zgłoś administratorowi (słownik języków) albo, jeśli język jest błędny, popraw go w pracy |
| „Nie wyślę rekordu artykułu lub rozdziału bez zadeklarowanych oświadczeń autorów (dyscyplin).” | żaden autor nie ma w tej pracy dyscypliny | uzupełnij dyscypliny autorów w pracy; wysyłkę prac bez oświadczeń może włączyć administrator |
| „Rekord … NIE został wysłany do PBN. Ci autorzy mają w tej pracy przypiętą dyscyplinę i afiliują, ale nie mają ani odpowiednika w PBN, ani identyfikatora ORCID …” / w kolejce „… oświadczenia nie mogą zostać wysłane, bo autor nie ma ani odpowiednika w PBN, ani ORCID: …” | oświadczenia wymienionych autorów nie da się przypisać do osoby w PBN, więc BPP nie wysyła pracy | w formularzu autora ustaw **Odpowiednik w PBN** (pomoże **importer autorów PBN**) albo wpisz **Identyfikator ORCID** i wyślij pracę ponownie; jeśli osoba nie powinna być oświadczana — odepnij jej dyscyplinę albo popraw afiliację w pracy. Szczegóły: [Autor bez odpowiednika w PBN i bez ORCID](#autor-bez-identyfikatora) |
| „UWAGA: w profilu instytucji w PBN jest … z … wysłanych autorów — brakuje …” | praca została wysłana, ale profil instytucji w PBN pokazuje mniej autorów niż rekord w BPP (sam rekord publikacji może mieć komplet) | otwórz pracę w profilu instytucji i sprawdź listę autorów. Szczegóły: [Mniej autorów w profilu instytucji](#mniej-autorow-w-profilu-instytucji) |
| „UWAGA: PBN zapisał … z … wysłanych autorów — w PBN brakuje …” | praca została wysłana z kompletem autorów, ale PBN zapisał ich mniej | otwórz pracę w PBN i sprawdź listę autorów; wymienionym autorom ustaw **Odpowiednik w PBN** i wyślij pracę ponownie. Szczegóły: [W PBN jest mniej autorów niż w BPP](#mniej-autorow-w-pbn) |
| „UWAGA: oświadczenia rekordu … w PBN są NIEPEŁNE. Z … autorów z przypiętą dyscypliną do PBN trafiło … oświadczeń, pominięto …” | praca została wysłana, ale bez oświadczeń wymienionych autorów (nie mają ani odpowiednika w PBN, ani ORCID); uczelnia ma włączone „Wysyłaj prace, gdy autor nie ma identyfikatora w PBN” | w formularzu autora ustaw **Odpowiednik w PBN** albo wpisz **Identyfikator ORCID** i wyślij pracę ponownie. Szczegóły: [Autor bez odpowiednika w PBN i bez ORCID](#autor-bez-identyfikatora) |
| „Autor … nie ma odpowiednika w PBN — jego oświadczenie zostanie wysłane z identyfikatorem ORCID …” | informacja: autor ma ORCID, ale nie jest powiązany z osobą w PBN | nic; jeśli oświadczenia tej osoby nie widać potem w PBN, ustaw autorowi **Odpowiednik w PBN** |
| „Wygląda na to, że wydawnictwo nadrzędne tego rekordu nie posiada odpowiednika w PBN …” | rozdział, którego książka nie jest jeszcze w PBN | najpierw wyślij książkę (albo ustaw jej **Odpowiednik w PBN**), potem rozdział |
| „Rekord … został odrzucony przez PBN z powodu błędów walidacji danych: …” / w kolejce „Blad po stronie PBN -- kod 400” | PBN nie przyjął danych; lista pod spodem mówi, które pole | popraw wskazane pole, np. `openAccess.releaseDate` „Data udostępnienia w otwartym dostępie jest wymagana!” — uzupełnij dane otwartego dostępu |
| `NOT_UNIQUE_PUBLICATION_ISBN_ISMN` „Publikacja o identycznym ISBN już istnieje!” | ta książka już jest w PBN (także: rozdział z ISBN-em książki wysyłany jako osobna książka) | nie wysyłaj jej drugi raz — powiąż pracę z istniejącą w PBN (pole **Odpowiednik w PBN**, przycisk [„Pobierz z PBN”](#pobierz-po-isbn-doi)); rozdział wprowadź z wydawnictwem nadrzędnym |
| „… obiekt po stronie serwera PBN jest zablokowany. Spróbuj ponownie za jakiś czas.” / w kolejce „Zasób zablokowany w PBN (HTTP 423), ponawiam wysyłkę za kilka minut...” | ktoś (albo inny proces) właśnie zmienia tę pracę w PBN | poczekaj; kolejka ponowi sama |
| „Po stronie PBN trwają prace serwisowe …” / „Prace serwisowe w PBN, spróbuję za kilka godzin” | przerwa techniczna PBN | poczekaj; kolejka ponowi sama |
| „Identyczne dane rekordu … zostały wgrane do PBN w dniu … Nie aktualizuję w PBN API.” | od ostatniej wysyłki nic się nie zmieniło | nic — praca jest aktualna; aby mimo to wysłać, zmień coś w pracy albo poproś administratora o usunięcie wpisu o wysłanych danych |
| „Eksport prac z PK=0 jest wyłączony w konfiguracji.” / „Wykluczone: Eksport prac bez punktów PK wyłączony w konfiguracji.” | artykuł lub rozdział bez punktów, a uczelnia nie wysyła takich prac | uzupełnij punkty, jeśli praca je ma; inaczej to zamierzone |
| „Rekord … nie będzie eksportowany do PBN zgodnie z ustawieniem dla charakteru formalnego.” / „Wykluczone: Charakter formalny tego rekordu nie jest ustawiony jako wysyłany do PBN …” | ten charakter formalny nie jest wysyłany do PBN | sprawdź, czy charakter formalny pracy jest właściwy; zmiana ustawienia — administrator |
| „Wystąpił błąd HTTP z PBN, załączam traceback” (np. HTTP 500) | awaria po stronie PBN | **Wyslij ponownie bledy techniczne**; jeśli błąd wraca — **Zgloszenie do helpdesku PBN** |
| „Rekord … jest już w kolejce do eksportu do PBN.” | praca czeka już w kolejce | sprawdź jej stan w kolejce |
| „Możesz wysłać maksymalnie 10 rekordów naraz.” | za dużo zaznaczonych prac dla wysyłki od razu | użyj akcji **„Wyślij do PBN w tle”** (do 2000) |

## Co może pójść nie tak {#co-moze-pojsc-nie-tak}

- **Nie ma kolumn PBN w menu „integracje”** — konto nie jest w grupie „wprowadzanie danych”
  albo uczelnia nie ma włączonej integracji z PBN.
- **Nie ma przycisków „Zapisz i wyślij do PBN”** — wyłączone
  „Włącz opcjonalną aktualizację przy edycji” w ustawieniach uczelni.
- **Po autoryzacji: „Nie można zakończyć autoryzacji w PBN API -
  nie znaleziono aktualnej autoryzacji rozpoczętej w tej sesji …”** —
  logowanie w PBN trwało dłużej niż 10 minut albo zaczęto je w innym
  oknie. Kliknij ponownie **„autoryzuj PBN API”**.
- **„Bez możliwości autoryzacji - błąd odpowiedzi z serwera
  autoryzacyjnego …”** albo **„Nie można autoryzować zalogowania do PBN
  - …”** — problem z konfiguracją aplikacji w PBN; zgłoś administratorowi.
- **Praca zlecona w tle długo „W trakcie/oczekujace”** — sprawdź, czy nie
  ma kłódki (autoryzacja); jeśli nie, kliknij **Obudz wysylke**.
- **Komparator pokazuje „Dane PBN nieaktualne”** — uruchom pobieranie
  danych z PBN i odczekaj, aż się skończy.

## Zobacz też {#zobacz-tez}

- [Integracja z PBN API](../administrator/integracja-pbn.md) — konfiguracja
  po stronie administratora,
- [Wydawnictwa](wydawnictwa.md) — m.in. dlaczego nie można usunąć pracy
  z wpisanym „Odpowiednikiem w PBN”,
- [Autorzy](autorzy.md) — identyfikatory autora, w tym ORCID.
