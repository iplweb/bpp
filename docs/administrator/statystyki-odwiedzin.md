# Statystyki odwiedzin (Umami)

BPP zlicza odsłony stron publicznych programem [Umami](https://umami.is/).
Umami działa na tym samym serwerze co BPP, więc dane nie trafiają do firm
trzecich. Licznik jest **domyślnie włączony** w instalacjach, w których
bpp-deploy uruchomił Umami.

## Gdzie oglądać statystyki

Moduł redagowania → **Administracja** → **Statystyki odwiedzin (Umami)** albo
wprost adres `/umami/`. Dostęp mają tylko **superużytkownicy** BPP, bez
osobnego hasła — tak jak do Grafany. Wylogowanie z BPP zamyka też panel.

Wszyscy superużytkownicy korzystają z jednego konta Umami. Nie zmieniaj w nim
hasła ani nie włączaj logowania dwuskładnikowego: BPP loguje się na nie samo
i panel przestałby się otwierać.

## Co jest liczone

Tylko odsłony osób **niezalogowanych** i tylko na stronach publicznych: strona
główna i artykuły uczelni, publikacje, autorzy, jednostki, wydziały, źródła,
wydawcy, lata, osiągnięcia artystyczne, ranking autorów, formularz
wyszukiwania, licencje.

Nie są liczone: panel administracyjny, logowanie i zmiana hasła, zgłaszanie
publikacji, wyniki wyszukiwania i wszystkie inne strony spoza tej listy.

Umami dostaje: ścieżkę i tytuł strony, domenę, adres strony odsyłającej spoza
BPP, język i rozdzielczość ekranu. Przeglądarkę, system i przybliżone położenie
(kraj, region, miasto) ustala z nagłówków i adresu IP; samego adresu IP nie
zapisuje. Parametry adresów (np. wyszukiwane frazy) są odcinane, a poprzednia
strona BPP nie jest przekazywana. Licznik nie używa ciasteczek, dlatego działa
niezależnie od zgody na ciasteczka.

W instalacji z kilkoma uczelniami statystyki rozróżnia się w Umami po domenie
(filtr „Hostname”).

## Jak wyłączyć

- **Dla jednej uczelni:** moduł redagowania → **Uczelnia** → zakładka
  **„Integracje”** → odznacz „Licz odsłony stron publicznych”.
- **Dla całej instalacji:** `DJANGO_BPP_UMAMI_ENABLED=0` w pliku `.env`.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DJANGO_BPP_UMAMI_ENABLED` | `true` | zliczanie odsłon |
| `DJANGO_BPP_UMAMI_WEBSITE_ID` | (pusta) | identyfikator strony w Umami; pusty = nic nie jest liczone |
| `DJANGO_BPP_UMAMI_SCRIPT_URL` | `/_licznik/s.js` | adres skryptu Umami; odsłony idą na `api/send` w tym samym katalogu |

Adres skryptu powinien być w domenie BPP. Skrypt z innej domeny wymaga
dopisania jej do własnej [polityki CSP](zaawansowane.md#content-security-policy-csp).

## Akapit do polityki prywatności

Administratorem danych jest uczelnia. Propozycja tekstu, do sprawdzenia przez
inspektora ochrony danych:

> Zliczamy odsłony stron publicznych programem Umami, który działa na serwerze
> Bibliografii Publikacji Pracowników. Program nie używa plików cookies i nie
> zapisuje adresów IP. Zapisuje adres i tytuł otwartej strony, stronę
> odsyłającą, rodzaj przeglądarki, systemu i urządzenia, język oraz
> przybliżone położenie (kraj, region, miasto). Dane służą wyłącznie do
> statystyk korzystania z serwisu i nie są przekazywane firmom trzecim.
