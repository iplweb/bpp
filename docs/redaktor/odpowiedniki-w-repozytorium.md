# Linki do repozytorium dla prac niewysłanych z BPP

Na publicznej stronie pracy, w karcie „Linki zewnętrzne”, może być link
**„Repozytorium DSpace”** do tej samej pracy w repozytorium uczelnianym.
Prace wysłane do repozytorium z BPP dostają go automatycznie (patrz
[Eksportowanie do DSpace](eksportowanie-do-dspace.md)). Wiele prac trafiło
jednak do repozytorium inną drogą — dla nich BPP potrafi **odszukać
odpowiednik w repozytorium** i zapisać do niego link. Niczego przy tym nie
wysyła do repozytorium ani nie zmienia w nim.

## Wymagania

- Repozytorium DSpace w wersji **7 lub nowszej** z publicznym REST API
  (adres kończy się na `/server/api`). Wyszukiwanie odbywa się
  **anonimowo** — BPP znajdzie tylko rekordy widoczne dla każdego
  czytelnika repozytorium. Repozytoria DSpace 6 i starsze nie są
  obsługiwane.
- Uczelnia ma ustawiony **Adres API DSpace** (Struktura → Uczelnia →
  sekcja „DSpace”, patrz [Integracja z DSpace](../administrator/integracja-dspace.md)).
  Do wyszukiwania odpowiedników **nie** trzeba włączać eksportu ani podawać
  loginu i hasła do API.
- Superużytkownik albo członkostwo w grupie **„eksport do DSpace”**.

## 1. Uruchom wyszukiwanie

W menu **DSpace** (albo **Dane systemowe**) wybierz **Wyszukiwanie
odpowiedników w DSpace**, kliknij **„Dodaj”**, wybierz uczelnię i zapisz.
Wyszukiwanie działa w tle dla wszystkich prac w BPP (wydawnictwa ciągłe
i zwarte, patenty, prace doktorskie i habilitacyjne), które nie mają
jeszcze linku do repozytorium tej uczelni. Przy dużej bazie trwa to
nawet kilka godzin; odświeżaj listę, żeby zobaczyć postęp (kolumna
„Postęp”).

Każda praca jest szukana tak:

1. **po DOI** — gdy w repozytorium jest rekord z tym samym DOI, propozycja
   jest **pewna**,
2. gdy po DOI nic nie pasuje albo praca nie ma DOI — **po tytule i roku**:
   rekord w repozytorium z identycznym tytułem (bez względu na wielkość
   liter i interpunkcję) i tym samym rokiem to propozycja
   **prawdopodobna**.

Gdy kilka rekordów repozytorium pasuje do jednej pracy, wszystkie trafiają
na listę jako prawdopodobne — wybierasz właściwy.

## 2. Przejrzyj propozycje

Na liście wyszukiwań kliknij **„Przejrzyj propozycje”**. Każdy wiersz
pokazuje pracę w BPP (link do jej formularza), tytuł, rok i DOI rekordu
w repozytorium, link do niego oraz pewność. Filtrami po prawej zawęzisz
listę do pewnych albo prawdopodobnych propozycji.

## 3. Zastosuj

- **Pewne** — na liście wyszukiwań zaznacz przebieg i wybierz akcję
  **„Zastosuj wszystkie pewne dopasowania (zgodny DOI)”**.
- **Prawdopodobne** — na liście propozycji sprawdź każdą (otwórz rekord
  w repozytorium), zaznacz właściwe i wybierz akcję **„Zastosuj
  zaznaczone propozycje”**. Dla jednej pracy można zaznaczyć tylko jedną
  propozycję. Błędne odrzuć akcją **„Odrzuć zaznaczone propozycje”**.

Po zastosowaniu link pojawia się od razu na publicznej stronie pracy
(„Linki zewnętrzne” → „Repozytorium DSpace”) i na stronie edycji rekordu
(sekcja „Repozytorium DSpace”). Pozostałe propozycje dla tej samej pracy
zostają oznaczone jako odrzucone.

Wyszukiwanie można uruchamiać ponownie (np. po dodaniu prac do
repozytorium) — prace, które mają już link, są pomijane.

## Lista odpowiedników

**Odpowiedniki w DSpace** to lista wszystkich zapisanych powiązań. Można
tu poprawić handle albo adres rekordu w repozytorium (sposób dopasowania
zmieni się wtedy na „wpisany ręcznie”) albo usunąć błędne powiązanie —
link zniknie ze strony pracy.

## Jak wygląda link

Link powstaje z **handle** rekordu (np. `11315/31255`):

- domyślnie przez adres repozytorium:
  `https://repozytorium.example.org/handle/11315/31255` — działa zawsze,
- gdy administrator zaznaczy w ustawieniach uczelni **„Linki do
  repozytorium przez hdl.handle.net”** — przez globalny resolver
  `https://hdl.handle.net/11315/31255`.

Gdy rekord nie ma handle, link prowadzi bezpośrednio do strony rekordu
w repozytorium (`…/items/<UUID>`). Jeśli praca została też wysłana do
repozytorium z BPP, pokazywany jest link z wysyłki — zawsze jeden link na
uczelnię.
