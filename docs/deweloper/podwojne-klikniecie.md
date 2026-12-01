# Podwójne kliknięcie: blokada drugiego wysłania

`bpp/js/blokada-wysylania.js` (ładowany na stronach publicznych i w module
redagowania) blokuje drugie wysłanie **każdego** formularza POST, także
wysyłanego przez `form.submit()`. Nowy formularz nie wymaga niczego.

| Atrybut | Na czym | Skutek |
|---|---|---|
| — | formularz POST | blokada do zmiany strony, najdłużej 60 s |
| `data-odpowiedz-plik` | formularz, który może zwrócić plik | „Przygotowuję…” do odpowiedzi serwera |
| `data-bez-blokady` | formularz lub przycisk | bez blokady (wyszukiwarki) |
| `data-jedno-klikniecie` | link GET zmieniający dane | drugie kliknięcie nie działa |

Akcje na listach redagowania są traktowane jak `data-odpowiedz-plik`.

Przyciski wysyłające AJAX-em pilnują się same (wyłączenie na czas żądania);
powtórkę żądania htmx w toku odrzuca ten sam skrypt.

## Odpowiedź-plik

Przy pobieraniu pliku strona się nie przeładowuje, więc sygnał musi dać serwer:

1. skrypt dokłada do wysyłanego formularza pole `bpp_odpowiedz` z losowym tokenem
   (tylko na czas wysłania),
2. `django_bpp.odpowiedz_plik.OdpowiedzPlikMiddleware` ustawia na odpowiedzi
   ciasteczko `bpp_odp_<token>`,
3. skrypt co 200 ms sprawdza ciasteczka, zdejmuje blokadę i kasuje swoje.

| Wartość | Kiedy | Skutek |
|---|---|---|
| `plik` | załącznik, 204 | odblokowanie od razu |
| `strona` | odpowiedź zastąpi stronę (też strona błędu) | nic; po 3 s odblokowanie, gdyby strona nie przyszła |
| `blad` | status ≥ 400 jako załącznik | odblokowanie i „Błąd, pliku nie pobrano” |
| `dalej-…` | przekierowanie | czekanie na odpowiedź pod docelowym adresem, limit od nowa |

Brak ciasteczka przez 330 s (nginx czeka na aplikację 300 s) odblokowuje formularz
i pokazuje „Nie dostaliśmy odpowiedzi serwera…”. Przy wyłączonych ciasteczkach
blokada trwa 3 s. Zmieniając `proxy_read_timeout` w bpp-deploy, zmień też
`CZEKAJ_NA_SERWER_MS`.

Middleware nie czyta treści żądania: pole bierze tylko z formularza, który
sparsował już ktoś inny (CSRF, widok). Dlatego widok `csrf_exempt`, który nie
sięga po `request.POST`, sygnału nie wyśle.

Token jest w nazwie ciasteczka, więc karty i formularze się nie mylą. Wyjątek: dwa
jednoczesne raporty o **identycznym** adresie po przekierowaniu — pierwsza odpowiedź
odblokowuje oba formularze.
