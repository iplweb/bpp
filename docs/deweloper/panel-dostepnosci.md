# Panel ułatwień dostępu

Zastępuje zewnętrzny widget UserWay. Wzorem jest panel `plugins/accessibility`
z dspace-plain-frontend (repozytorium APOŻ). Opis dla użytkownika:
[Ułatwienia dostępu](../uzytkownik/ulatwienia-dostepu.md).

## Pliki

| Plik | Rola |
|---|---|
| `src/django_bpp/templates/panel_dostepnosci.html` | przycisk i panel; `wariant="pasek"` (pasek menu) albo `"strona"` |
| `src/django_bpp/templates/top_bar.html` | panel dwa razy, obok pigułki ☀ \| ☾: pasek tytułowy (telefon) i pasek menu (komputer) |
| `src/bpp/templates/browse/ulatwienia_dostepu.html` | strona z otwartym panelem (`bpp:browse_ulatwienia_dostepu`, link w stopce) |
| `src/bpp/static/bpp/js/panel-dostepnosci-start.js` | w `<head>`, ZA arkuszami stylów: ustawienia z `localStorage` jako atrybuty `<html>`, dołącza arkusz wysokiego kontrastu |
| `src/bpp/static/bpp/js/panel-dostepnosci.js` | otwieranie, zamykanie, zapis zmian |
| `src/bpp/static/scss/panel-dostepnosci.scss` | wygląd panelu i ustawienia czytania; ostatni w `{% compress css %}` |
| `src/bpp/static/scss/wysoki-kontrast.scss` | wysoki kontrast; osobny plik, pobierany tylko wtedy, gdy jest włączony |

## Jak to działa

- Każde ustawienie to atrybut `<html>`: `data-kontrast="wysoki"`,
  `data-tekst="1|2|3"`, `data-dostepnosc-odstepy`, `-czcionka`, `-do-lewej`,
  `-linki`, `-fokus`, `-ruch`. Wpis `bpp-dostepnosc` w `localStorage` (JSON)
  jest opisany w `panel-dostepnosci-start.js`. Serwer nic nie wie, więc
  strony w cache są takie same dla wszystkich.
- Kontrast i ruch, dopóki odwiedzający nie zdecyduje, idą za systemem
  (`prefers-contrast: more`, `prefers-reduced-motion: reduce`). Wyłączenie
  zapisuje `"normalny"`.
- Jasne / ciemne to pigułka trybu kolorów (`window.bppTrybKolorow`,
  `tryb-kolorow.js`). Panel ma tylko jej odbicie, ukryte, gdy pigułki nie ma
  (podgląd konfiguratora, przymiarka).
- **Wielkość tekstu** zmienia `font-size` elementu `<html>`: rozmiar bazowy
  motywu (`--bpp-rozmiar-tekstu`, motywy wbudowane 92%) razy 1,125 / 1,25 /
  1,5. Foundation liczy w `rem`, więc strona się zawija. Nie używamy
  `zoom`, bo psułby położenie pasków sticky liczone w `pasek-gorny.js`.
- **Wysoki kontrast** to ta sama warstwa nadpisań co tryb ciemny
  (`bpp-tryb-ciemny()` w `_tryb-ciemny.scss`) z paletą AAA (tekst i linki
  7:1, ramki 3:1). Mixin ma do tego parametry `$min-kontrast` i `$jasny`
  (paleta jasna: akcent przyciemniany zamiast rozjaśniany, jasne tła
  komunikatów). Wersja jasna albo ciemna wynika z widocznego trybu kolorów
  (`data-tryb-kolorow`, `data-tryb-domyslny`, `prefers-color-scheme`).
  Selektory w `:where()` mają specyficzność warstwy ciemnej motywu, więc
  wygrywa kolejność. Dlatego arkusz dołącza skrypt na końcu `<head>`.
  Ma ok. 40 KB po kompresji, stąd osobny plik.
- Panel jest disclosure: link `role="button"` z `aria-expanded` (link, bo
  motywy kolorują `li > a` na pasku; Spację obsługuje skrypt), panel to
  `<form>` z polami w `<fieldset>`. Escape zamyka i wraca fokusem na
  przycisk, kliknięcie obok albo Tab poza panel też zamyka. Bez JS przycisk
  jest ukryty.
- W podglądzie konfiguratora wyglądu (`PODGLAD_MOTYWU`) zapisane ustawienia
  nie są stosowane (`data-podglad` na skrypcie startowym), żeby ramki
  pokazywały sam motyw.
