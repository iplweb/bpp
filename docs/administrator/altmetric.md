# Znaczek Altmetric na stronie publikacji

[Altmetric](https://www.altmetric.com/) śledzi, ile uwagi publikacja naukowa
zebrała poza czasopismami: w mediach, na blogach, w Wikipedii, w dokumentach
politycznych i w sieciach społecznościowych. Wynik pokazuje jako kolorowy
„pączek” z liczbą (Altmetric Attention Score). Po najechaniu na znaczek widać
podsumowanie, a kliknięcie otwiera szczegóły na stronie Altmetric.

BPP może wyświetlać ten znaczek na publicznej stronie publikacji, w karcie
„Cytowania i wzmianki”, pod kartą „Linki zewnętrzne”.

Obok niego mogą stać znaczki Dimensions, PlumX i scite — patrz
[Znaczki metryk (Dimensions, PlumX, scite)](znaczki-metryk.md).

## Kiedy znaczek się pojawia

- Uczelnia włączyła opcję (domyślnie jest **wyłączona**).
- Rekord ma DOI albo identyfikator PubMed. Altmetric szuka publikacji po DOI;
  gdy rekord ma tylko PubMed ID, szuka po nim.
- Altmetric zna jakieś wzmianki o tej publikacji. Publikacje bez wzmianek
  nie pokazują pustego znaczka, miejsce zostaje puste.

Znaczka nie ma na listach publikacji (wyniki wyszukiwania, strona autora,
jednostki) — tylko na stronie pojedynczego rekordu.

## Jak włączyć

1. W module redagowania otwórz **Uczelnia** i wybierz swoją uczelnię
   (patrz [Edycja danych uczelni](../redaktor/uczelnia.md)).
2. Otwórz zakładkę **„Rekord”**.
3. Zaznacz **„Pokazuj znaczek Altmetric na stronie rekordu”**.
4. Opcjonalnie wybierz **„Wygląd znaczka Altmetric”**:
    - **„Pączek”** — mały (domyślnie), średni albo duży; kolorowy krąg
      z liczbą w środku,
    - **znaczek poziomy z wynikiem** — zwykły, wąski albo mały; pasuje do
      znaczków Dimensions, PlumX i scite w karcie „Cytowania i wzmianki”,
    - **kolorowy pasek** — mały, średni albo duży; małe paski nie pokazują
      liczby,
    - **sam tekst** — link z wynikiem, w kroju i kolorze linków strony.

    Pod listą widać podgląd wybranego kształtu (zrzut znaczka przykładowej
    publikacji); zmienia się od razu po wybraniu innej opcji.
5. Zapisz. Publiczne strony odświeżą się od razu (zapis uczelni czyści
   pamięć podręczną stron).

Znaczek Altmetric w tej postaci jest bezpłatny i nie wymaga konta ani
klucza API.

## Prywatność

Znaczek jest **zewnętrznym skryptem**. Gdy opcja jest włączona, przeglądarka
osoby oglądającej stronę publikacji łączy się z serwerami Altmetric
(`d1bxh8uas1mnw7.cloudfront.net`, `embed.altmetric.com`, `api.altmetric.com`,
`badges.altmetric.com`, `cdn.altmetric.com`). Altmetric dostaje przy tym
m.in. adres IP odwiedzającego, informacje o przeglądarce, adres oglądanej
strony i identyfikator publikacji.

Dlatego:

- skrypt ładuje się **tylko na stronach publikacji, na których jest znaczek**
  (rekord z DOI lub PubMed ID); inne strony BPP nie łączą się z Altmetric;
- przy wyłączonej opcji nic nie jest pobierane z Altmetric;
- jeżeli uczelnia publikuje informację o przetwarzaniu danych / politykę
  cookies, warto dopisać tam Altmetric (Digital Science) jako dostawcę
  treści zewnętrznych.

## Content-Security-Policy

Domeny Altmetric **nie** są w domyślnej polityce CSP. BPP dopisuje je do
nagłówka (dyrektywy `script-src` i `style-src`) tylko w odpowiedziach ze
znaczkiem, więc pozostałe strony mają politykę bez zmian. Obrazki znaczka
mieszczą się w domyślnym `img-src https:`.

Jeżeli używasz własnej polityki (`DJANGO_BPP_CSP_POLICY`, patrz
[Konfiguracja zaawansowana](zaawansowane.md#content-security-policy-csp)),
BPP dopisze domeny Altmetric do dyrektyw `script-src` i `style-src`, o ile
są w niej zapisane. Gdy Twoja polityka ich nie ma (opiera się tylko na
`default-src`), dopisz domeny ręcznie.

Skrypt Altmetric próbuje też wysyłać raporty o własnych błędach do serwisu
Sentry firmy Altmetric. BPP tego celowo nie dopuszcza — znaczek działa bez
tego, a w konsoli przeglądarki może pojawić się zgłoszenie naruszenia CSP.
