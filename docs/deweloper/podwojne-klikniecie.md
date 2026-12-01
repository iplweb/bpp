# Podwójne kliknięcie: blokada drugiego wysłania

`bpp/js/blokada-wysylania.js` (ładowany na stronach publicznych i w module
redagowania) blokuje drugie wysłanie **każdego** formularza POST, także
wysyłanego przez `form.submit()`. Nowy formularz nie wymaga niczego.

| Oznaczenie | Na czym | Skutek |
|---|---|---|
| — | formularz POST | blokada do zmiany strony, najdłużej 60 s |
| `data-pobieranie` | formularz eksportu, przycisk, link `<a>` (też GET) | plik pobiera skrypt, strona zostaje |
| `data-pobieranie="pole"` | raport z wyborem formatu | jak wyżej, chyba że `pole` = `html` (wtedy zwyczajnie) |
| `zwraca_plik = True` | funkcja akcji na liście redagowania | jak `data-pobieranie` |
| `eksport_daje_plik = True` | ModelAdmin, którego link „Eksport” daje plik od razu | jak `data-pobieranie` |
| `data-bez-blokady` | formularz lub przycisk | bez blokady (wyszukiwarki) |
| `data-jedno-klikniecie` | link GET zmieniający dane | drugie kliknięcie nie działa |

Przyciski wysyłające AJAX-em pilnują się same (wyłączenie na czas żądania);
powtórkę żądania htmx w toku odrzuca ten sam skrypt.

## Pobieranie pliku skryptem

Skrypt wysyła formularz (albo pobiera adres linku) przez `fetch` z nagłówkiem `X-BPP-Pobieranie` i zapisuje
plik pod nazwą z `Content-Disposition`. Blokada trwa do końca pobierania.

| Odpowiedź | Skutek |
|---|---|
| plik | zapis, odblokowanie |
| zerwane połączenie (także w połowie), status ≥ 400 | „Błąd, pliku nie pobrano”, strona i zaznaczenia zostają |
| 401, 403, wygasła sesja | jak wyżej, z prośbą o ponowne zalogowanie |
| strona HTML (walidacja, komunikat po przekierowaniu) | przejście do niej bez powtarzania POST-u |

Ctrl/Shift/środkowy klik w link, „otwórz w nowej karcie” i brak JavaScriptu: zwykły
link. Adres się nie zmienia — filtry i zapytanie z listy zostają.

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
- pliki już gotowe, podawane przez nginx (X-Accel, załączniki), zostają zwykłymi linkami.
