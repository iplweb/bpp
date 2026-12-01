# Podwójne kliknięcie: blokada drugiego wysłania

`bpp/js/blokada-wysylania.js` (ładowany na stronach publicznych i w module
redagowania) blokuje drugie wysłanie **każdego** formularza POST, także
wysyłanego przez `form.submit()`. Nowy formularz nie wymaga niczego.

| Oznaczenie | Na czym | Skutek |
|---|---|---|
| — | formularz POST | blokada do zmiany strony, najdłużej 60 s |
| `data-pobieranie` | formularz eksportu | plik pobiera skrypt, strona zostaje |
| `data-pobieranie="pole"` | raport z wyborem formatu | jak wyżej, chyba że `pole` = `html` (wtedy zwyczajnie) |
| `zwraca_plik = True` | funkcja akcji na liście redagowania | jak `data-pobieranie` |
| `data-odpowiedz-plik` | formularz zwykły, który może odpowiedzieć plikiem | „Przygotowuję…” do odpowiedzi serwera |
| `data-bez-blokady` | formularz lub przycisk | bez blokady (wyszukiwarki) |
| `data-jedno-klikniecie` | link GET zmieniający dane | drugie kliknięcie nie działa |

Pozostałe akcje na listach redagowania są traktowane jak `data-odpowiedz-plik`.

Przyciski wysyłające AJAX-em pilnują się same (wyłączenie na czas żądania);
powtórkę żądania htmx w toku odrzuca ten sam skrypt.

## Pobieranie pliku skryptem

Skrypt wysyła formularz przez `fetch` z nagłówkiem `X-BPP-Pobieranie` i zapisuje
plik pod nazwą z `Content-Disposition`. Blokada trwa do końca pobierania.

| Odpowiedź | Skutek |
|---|---|
| plik | zapis, odblokowanie |
| zerwane połączenie (także w połowie), status ≥ 400 | „Błąd, pliku nie pobrano”, strona i zaznaczenia zostają |
| 401, 403, wygasła sesja | jak wyżej, z prośbą o ponowne zalogowanie |
| strona HTML (walidacja, komunikat po przekierowaniu) | przejście do niej bez powtarzania POST-u |

Strona HTML po POST: `django_bpp.pobieranie.PobieranieMiddleware` chowa treść
w sesji, a przy najbliższym wejściu na ten sam adres oddaje ją zamiast wywołać
widok (jednorazowo, 60 s, najwyżej 3 strony po 2 MB). Komunikaty Django są już w niej.
Większa strona nie jest chowana: użytkownik zobaczy ten adres od nowa, bez jej treści.

Przekierowanie na logowanie middleware zamienia na 401 — logowania zewnętrznego
(inna domena) skrypt inaczej by nie zobaczył.

Ograniczenia:

- cały plik jest przed zapisem w pamięci przeglądarki; eksporty listy są limitowane
  (`BPP_MAX_ALLOWED_EXPORT_ITEMS`), ale nowy eksport setek MB lepiej zrobić linkiem,
- połączenie HTTP/1.1 bez `Content-Length` i bez `chunked` zerwane w połowie wygląda
  jak poprawny koniec (aplikacja i nginx takich odpowiedzi nie wysyłają),
- na początek odpowiedzi czekamy 330 s; samo pobieranie limitu nie ma.

## Zwykłe wysłanie, odpowiedź-plik

1. skrypt dokłada do wysyłanego formularza pole `bpp_odpowiedz` z losowym tokenem
   (tylko na czas wysłania),
2. gdy odpowiedź nie zastąpi strony (załącznik, 204),
   `django_bpp.odpowiedz_plik.OdpowiedzPlikMiddleware` ustawia ciasteczko
   `bpp_odp_<token>` o wartości `plik` albo `blad` (status ≥ 400),
3. skrypt co 200 ms sprawdza ciasteczka, zdejmuje blokadę i kasuje swoje.

Strona ani przekierowanie ciasteczka nie dostają: blokada zostaje do zmiany strony,
choćby ta wczytywała się wolno.

Po 330 s bez zmiany strony i bez ciasteczka (nginx czeka na aplikację 300 s) formularz
się odblokowuje i pokazuje „Nie dostaliśmy odpowiedzi serwera…”. Przy wyłączonych
ciasteczkach blokada trwa 3 s. Zmieniając `proxy_read_timeout` w bpp-deploy, zmień też
`CZEKAJ_NA_SERWER_MS`.

Middleware nie czyta treści żądania: pole bierze tylko z formularza, który
sparsował już ktoś inny (CSRF, widok). Token jest w nazwie ciasteczka, więc karty
i formularze się nie mylą.
