# Powiadomienia o zgłoszeniach publikacji

Po każdym nowym zgłoszeniu publikacji (formularz „Zgłoś publikację”) oraz po
poprawieniu zgłoszenia zwróconego do autora BPP wysyła e-mail „Zgłoszenie
publikacji z dnia …” do osób, które obsługują zgłoszenia. Odpowiedź na ten
e-mail trafia do zgłaszającego (nagłówek „Odpowiedz do”).

Ta strona opisuje, **kto** dostaje to powiadomienie i jak to ustawić.

## Kto dostaje powiadomienie

System wybiera adresatów w tej kolejności i zatrzymuje się na pierwszym kroku,
który daje choć jeden adres:

1. **Obsługujący zgłoszenia dla wydziału autora.** System bierze autorów
   zgłoszenia w kolejności z formularza i szuka pierwszego, który ma podaną
   jednostkę skupiającą pracowników. Wydział (najwyższa jednostka w drzewie)
   tej jednostki decyduje o adresatach: dostają powiadomienie wyłącznie osoby
   przypisane do tego wydziału (patrz niżej).
2. **Grupa „zgłoszenia publikacji”.** Jeśli do wydziału nikt nie jest
   przypisany albo zgłoszenie nie ma autora z jednostką, powiadomienie dostają
   wszyscy użytkownicy z tej grupy.
3. **Grupa „wprowadzanie danych”.** Jeśli grupa „zgłoszenia publikacji” jest
   pusta, powiadomienie dostają wszyscy redaktorzy, czyli wszyscy z grupy
   „wprowadzanie danych”.

Pomijane są konta bez adresu e-mail oraz z adresem `brak@email.pl`.

!!! warning "Konta nieaktywne też dostają powiadomienia"

    Przy grupach (kroki 2 i 3) system nie sprawdza, czy konto jest aktywne.
    Osoba, która nie powinna już dostawać powiadomień, musi zostać usunięta
    z grupy, a nie tylko mieć wyłączone konto.

!!! note "Grupa to też uprawnienia"

    Grupa „zgłoszenia publikacji” daje dostęp do modułu zgłoszeń w redagowaniu
    (menu „Zgłoszenia publikacji”, przeglądanie i edycja zgłoszeń). Zabranie
    komuś grupy, żeby przestał dostawać e-maile, odbiera mu też ten dostęp.
    Jeśli ktoś ma obsługiwać zgłoszenia, ale nie dostawać wszystkich
    powiadomień, zostaw mu grupę i ustaw obsługujących dla wydziałów.

## Obsługujący zgłoszenia dla wydziałów

Redagowanie → Administracja → **Obsługa zgłoszeń prac - wydziały**
(`/admin/zglos_publikacje/obslugujacy_zgloszenia_wydzialow/`).

Każdy wpis to para: użytkownik i wydział (jednostka najwyższego poziomu).
Jedna osoba może obsługiwać wiele wydziałów, a jeden wydział może mieć wielu
obsługujących. Wydział, do którego ktoś jest przypisany, dostaje
powiadomienia **tylko** dla tych osób; grupa „zgłoszenia publikacji” nie jest
wtedy powiadamiana.

Przykład: autor zgłoszenia pracuje w Katedrze X na Wydziale Prawa, a do
Wydziału Prawa przypisana jest p. Kowalska. Powiadomienie dostaje tylko
p. Kowalska.

Gdy pierwszych autorów przypisano do obcej jednostki, a dalszy autor ma
jednostkę Wydziału X, powiadomieni zostaną obsługujący Wydziału X. Jeśli
zgłoszenia prac bez autorów z uczelni też mają trafiać do konkretnej osoby,
przypisz ją do wydziału obcej jednostki (np. „Obca jednostka”).

## Instalacja dla kilku uczelni

W instalacji, w której pracuje kilka uczelni, grupy są wspólne dla wszystkich.
Bez obsługujących dla wydziałów powiadomienie o zgłoszeniu z jednej uczelni
dostają wszyscy członkowie grupy „zgłoszenia publikacji” ze wszystkich uczelni.

Żeby każda uczelnia dostawała tylko swoje zgłoszenia, przypisz obsługujących do
**wszystkich** wydziałów każdej uczelni (także „Jednostka domyślna” i „Obca
jednostka” danej uczelni). Grupa „zgłoszenia publikacji” zostaje wtedy tylko
zapasowym adresatem dla zgłoszeń, w których nie podano jednostki autora.

## Jak sprawdzić, kto dostanie powiadomienie

1. Sprawdź, czy wydział autora ma obsługujących: Redagowanie → Administracja →
   Obsługa zgłoszeń prac - wydziały, filtr po wydziale.
2. Jeśli nie ma: sprawdź członków grupy „zgłoszenia publikacji”
   (Redagowanie → Administracja → Użytkownicy, filtr „grupy”).
3. Jeśli ta grupa jest pusta: członków grupy „wprowadzanie danych”.

Powiadomienie jest wysyłane przez skonfigurowany serwer poczty instalacji. Jeśli
nikt go nie dostaje, sprawdź najpierw, czy BPP w ogóle wysyła e-maile (np.
reset hasła).
