# Osiągnięcia artystyczne

BPP przechowuje osiągnięcia artystyczne pracowników — filmy, spektakle,
koncerty, nagrania, wystawy, dzieła plastyczne, realizacje
konserwatorskie — opisane tak jak w formularzu osiągnięcia artystycznego
w POL-on. Osiągnięcia pokazują się w profilu autora i w raporcie autora.

**Osiągnięć artystycznych BPP nie wysyła do POL-on ani do PBN** i nie
liczy ich do ewaluacji naukowej (slotów, punktów). Moduł służy do
gromadzenia dorobku artystycznego w jednym miejscu z publikacjami.

## Włączenie modułu

Administrator włącza zgłaszanie w **Struktura → Uczelnia → Zgłaszanie
publikacji → Pokazuj opcję 'Zgłoś osiągnięcie artystyczne'**:

- **nigdy** (domyślnie) — przycisku i pozycji menu nie ma; redaktor nadal
  może wpisywać osiągnięcia w module redagowania,
- **tylko dla zalogowanych** — przycisk na stronie głównej i pozycje
  „zgłoś osiągnięcie artystyczne” / „moje osiągnięcia artystyczne”
  w menu **konto** widzi każdy zalogowany,
- **zawsze** — przycisk widzą też niezalogowani (po kliknięciu BPP prosi
  o zalogowanie — formularz zawsze wymaga konta).

## Jakie dane opisują osiągnięcie

Pola odpowiadają formularzowi POL-on:

| Pole w BPP | W POL-on |
|---|---|
| Tytuł | tytuł osiągnięcia |
| Dyscyplina | dyscyplina (sztuki filmowe i teatralne, sztuki muzyczne, sztuki plastyczne i konserwacja dzieł sztuki) |
| Rodzaj osiągnięcia, Typ osiągnięcia | rodzaj i typ ze słownika POL-on — lista rodzajów zależy od dyscypliny, lista typów od rodzaju |
| Rok i kraj realizacji | rok i kraj realizacji |
| Rok i kraj pierwszego upublicznienia | rok i kraj pierwszego upublicznienia |
| Zasięg | ogólnopolski / międzynarodowy |
| Nazwa wydawcy / producenta | nazwa wydawcy |
| Charakterystyka osiągnięcia | charakterystyka |
| Autorzy (z typem: pracownik / doktorant / nieznany, dyscypliną autora i datą oświadczenia) | autorzy osiągnięcia |
| Nagrody i wyróżnienia (nazwa konkursu, rok, kraj, instytucja, charakterystyka) | nagrody i wyróżnienia |
| Prestiżowe kolekcje i miejsca o szczególnym znaczeniu dla kultury | kolekcje i miejsca |

Trzeba podać co najmniej rok realizacji albo rok pierwszego upublicznienia
oraz co najmniej jednego autora.

Poza tym:

- **Materiały dodatkowe** — adresy rekordów w repozytorium (np. w eRIKA),
  w których są zdjęcia, nagrania, recenzje. Można wkleić pełny adres
  strony albo sam handle (np. `20.500.12345/678`); handle BPP zamienia na
  link `https://hdl.handle.net/…`. Linków może być kilka.
- **Widoczne publicznie** — odznaczone: osiągnięcie nie pokazuje się na
  publicznej stronie autora. W raporcie autora zostaje, ale widzą je tylko
  zespół redakcji i sam autor (konto powiązane z autorem i potwierdzone).

## Zgłoszenie od pracownika

Pracownik wypełnia formularz **Zgłoś osiągnięcie artystyczne** (przycisk
na stronie głównej albo menu **konto**). Zgłoszenie trafia do bazy ze
statusem **„zgłoszone — czeka na akceptację”** i nie jest nigdzie
widoczne publicznie. E-mail o nowym zgłoszeniu dostają osoby z grupy
**„zgłoszenia publikacji”** (gdy grupa jest pusta — redaktorzy z grupy
„wprowadzanie danych”).

Swoje zgłoszenia i ich statusy pracownik widzi w **konto → moje
osiągnięcia artystyczne**. Zgłoszenie „zgłoszone” albo „zwrócone” może
tam poprawić (link **popraw**).

## Akceptacja przez redaktora

W module redagowania: **Wprowadzanie danych → Osiągnięcia artystyczne**.
Filtr **Status** pokazuje zgłoszenia czekające na akceptację.

1. Otwórz zgłoszenie, sprawdź i popraw dane (autorzy, rodzaj, typ,
   nagrody, linki).
2. Zmień **Status**:
   - **zaakceptowane** — osiągnięcie pojawi się w profilu autora
     i w raporcie; zgłaszający dostanie e-mail z linkiem,
   - **zwrócone do zgłaszającego** — wpisz w **Uwagi redaktora dla
     zgłaszającego**, co poprawić; zgłaszający dostanie je e-mailem
     z linkiem do poprawy,
   - **odrzucone** — także z uzasadnieniem w uwagach.
3. Kilka zgłoszeń naraz zaakceptujesz akcją **„Zaakceptuj zaznaczone
   zgłoszenia”** na liście.

Osiągnięcia wpisane od razu przez redaktora (przycisk **Dodaj**) mają
status „zaakceptowane”. Akcje **„Pokazuj publicznie…” / „Ukryj na
publicznej stronie autora”** zmieniają widoczność wielu pozycji naraz.
Każda zmiana trafia do **Historii** rekordu (z autorami, nagrodami,
kolekcjami i linkami).

## Słowniki POL-on

Rodzaje i typy osiągnięć, zasięgi i kraje pochodzą z publicznych słowników
modułu osiągnięć artystycznych POL-on (dostępnych bez logowania). BPP ma
ich kopię z grudnia 2026 r. Administrator może je odświeżyć poleceniem:

```bash
manage.py odswiez_slowniki_osiagniec_artystycznych
```

Pozycji, która zniknęła z POL-on, BPP nie kasuje — odznacza **Aktualny**
(nie jest już podpowiadana, zapisane osiągnięcia ją zachowują).

Redaktor może dopisać własny rodzaj albo typ (**Wprowadzanie danych →
Osiągnięcia artystyczne: rodzaje / typy**). Wartość dopisana w BPP nie ma
kodu POL-on; rodzaj bez kodu dyscypliny jest dostępny dla każdej
dyscypliny. Zasięgi i kraje są w **Dane systemowe**.

## Profil i raport autora

- **Profil autora** — sekcja **„Osiągnięcia artystyczne”** (zaakceptowane
  i widoczne publicznie, najnowsze na górze). Administrator ustawia jej
  miejsce i liczbę pozycji tak jak innych sekcji profilu. Autor bez
  osiągnięć artystycznych tej sekcji nie ma.
- **Raport autora** (np. „Raport za rok …” ze strony autora) — pod tabelami
  publikacji dochodzi lista **„Osiągnięcia artystyczne”** zrealizowanych
  albo upublicznionych w wybranych latach. Jest też w plikach MS Word
  i XLSX (w XLSX jako osobny arkusz).
