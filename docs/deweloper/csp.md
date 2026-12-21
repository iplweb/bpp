# CSP — JavaScript bez `'unsafe-inline'`

BPP wysyła nagłówek Content-Security-Policy (`src/django_bpp/csp.py`).
Docelowa, **ostra** polityka (`zaostrz_polityke`) nie ma `'unsafe-inline'`
ani `'unsafe-eval'` w `script-src`. Dziś jest wysyłana jako `Report-Only`
dla części odpowiedzi (`BPP_CSP_RAPORT_PROCENT`, w panelu
`/admin/` osobno: `BPP_CSP_RAPORT_PROCENT_ADMIN`), a naruszenia trafiają do
GlitchTipa (projekt `bpp-frontend`). Strony publiczne, strony dla
zalogowanych i panel `/admin/` są już z nią zgodne.

## Panel `/admin/` (grappelli)

BPP używa grappelli z forka bez skryptów inline (`[tool.uv.sources]`
w `pyproject.toml`; konfiguracja przez `data-*`, opis w `docs/javascripts.rst`
forka). Dlatego `admin/base.html` BPP **rozszerza** szablon grappelli
(`{% extends "admin/base.html" %}` — loader sięga po plik z dalszego
katalogu) i nadpisuje tylko bloki, do których BPP coś dokłada; nie trzymamy
kopii szablonów grappelli. Kod BPP panelu jest w `bpp/js/admin-*.js`:

- `admin-baza.js` — nagłówek `X-CSRFToken` dla `$.ajax` (token
  z `#bpp-admin-csrf[data-csrf]`, ciasteczko `csrftoken` jest HttpOnly)
  i zamykanie komunikatów `a.close`,
- `admin-session-security.js` — ostrzeżenie o wygasającej sesji
  (ustawienia z `data-*` elementu `<script id="bpp-session-security">`),
- `admin-pokaz-strone.js`, `admin-szybkie-wyszukiwanie.js`,
  `admin-log-menu.js`, `admin-lista.js`, `admin-otworz-wypelnione.js`…

Przyciski formularzy z `admin/*_button_handler.html` czytają dane
(adresy API) z `data-*` swojego `<script>` przez `document.currentScript` —
dlatego ładujemy je synchronicznie, bez `defer`/`async` i poza
`{% compress %}`. Menu django-admin-tools ma własną kopię
`admin_tools/menu/menu.html` bez skryptu inline.

**Zasada dla nowego kodu (ludzie i agenci): żadnego JavaScriptu w HTML-u.**

## Czego przeglądarka NIE wykona pod ostrą polityką

| Kod | Wzorzec | Zamiast tego |
|---|---|---|
| C1 | `<script>…</script>` bez `src` w szablonie albo w HTML-u z Pythona | plik `static/<app>/js/<nazwa>.js` + `<script src="{% static … %}" defer>` |
| C2 | atrybuty `onclick=`, `onchange=`, `onsubmit=`, `onload=`…, `setAttribute('onclick', …)` | `addEventListener` w pliku `.js`; gotowe atrybuty z `bpp/js/event-handlers.js` |
| C3 | `href="javascript:…"` | `<button type="button">` + obsługa w pliku `.js` |
| C4 | `eval`, `new Function`, `setTimeout("kod")` | funkcja zamiast napisu |

Ostra polityka ma też `form-action 'self'`: formularz może wysłać dane
(także przez przekierowanie po wysłaniu) tylko do BPP. Wyjątki są dwa
i tylko na swoich stronach (`dopusc_wysylke_formularza` w `csp.py`, adres
z ustawień uczelni): strona pośrednia autoryzacji PBN (`pbn_api_root`)
i łączenie konta z ORCID (`orcid_base_url`). Nowy formularz kierujący na zewnątrz = najpierw rozmowa, nie
kolejny wyjątek.

Nie dotyczy: `<script type="application/json">` / `json_script` (dane,
nie kod), `<script type="speculationrules">` (polityka ma
`'inline-speculation-rules'`), przypisanie funkcji `el.onclick = function…`.

## Wzorce

**Dane z szablonu do skryptu** — nigdy przez `{{ … }}` w `<script>`:

```django
<div id="moj-modul-konfiguracja" hidden
     data-url-statusu="{% url "app:status" obj.pk %}"
     data-limit="{{ limit }}"></div>
{{ wykres|json_script:"moj-modul-dane" }}
<script src="{% static 'app/js/moj-modul.js' %}" defer></script>
```

```js
var konf = document.getElementById('moj-modul-konfiguracja').dataset;
var dane = JSON.parse(document.getElementById('moj-modul-dane').textContent);
fetch(konf.urlStatusu) // data-url-statusu → dataset.urlStatusu
```

**Gotowe atrybuty** (`src/bpp/static/bpp/js/event-handlers.js`, w bundlu):

- `data-confirm="Na pewno?"` — pytanie przed akcją. Stawiaj na
  **przycisku/linku**, nie na `<form>` (na formularzu reaguje na każde
  kliknięcie w jego wnętrzu).
- `data-submit-on-change` — wysyła formularz po zmianie pola.
- `data-open-url="…"` — otwiera adres w nowym oknie.

**Fragmenty htmx**: skrypt we fragmencie podmienianym przez htmx się nie
wykona. Fragment ma mieć tylko znacznik (np. `<span hidden
data-odswiez-strone-po="15">`), a kod w pliku dołączonym do strony
głównej obsługuje go na `htmx:load` (i przy pierwszym wczytaniu), raz na
element. Nie używamy `htmx.config.inlineScriptNonce` — stempluje nonce
każdemu skryptowi, także wstrzykniętemu.

**HTML z Pythona** (`format_html`, `messages`, widgety, `list_display`):
bez `onclick`; adresy powrotu itp. składaj na serwerze
(np. `request.get_full_path()`).

**Nonce** — tylko wyjątkowo, gdy konstrukcji nie da się przenieść do pliku;
taki przypadek uzgadniamy, a nie dodajemy po cichu.

## Narzędzia

| Polecenie | Co sprawdza | Kiedy |
|---|---|---|
| `pre-commit` (hook `csp-inline`) | nowe C1–C4 w zmienianych plikach, wobec baseline | przy każdym commicie (też w CI: „Lint changed files”) |
| `python3 bin/ci/check-csp-inline.py --podsumowanie` | ile miejsc zostało (poza adminem / admin) | szybki stan, sekundy |
| `python3 bin/ci/check-csp-inline.py --pokaz [PLIK…]` | lista wszystkich trafień z numerami linii | przed porządkami w danym module |
| `make csp` | strażnik statyczny + testy HTML (`xss/test_csp_bez_inline.py`) + testy w Chromium pod **wymuszaną** ostrą polityką (`integration_tests/test_csp_*.py`) | regularnie / przed wydaniem; wymaga `make assets` |
| `make csp-admin` | skan `/admin/` w Chromium: każda lista, formularz dodawania i przykładowe edycje → `csp-skan-admin.json` | postęp porządków w panelu |

Baseline (`bin/ci/csp-inline-baseline.json`) tylko maleje. Po usunięciu
starego skryptu inline: `python3 bin/ci/check-csp-inline.py
--aktualizuj-baseline` i commit razem z poprawką. **Nie dopisuj nowych
miejsc do baseline** — po to jest komentarz wyjątku.

Świadomy wyjątek (np. biblioteka wymaga kodu w stronie): komentarz
`csp-ok: <powód min. 10 znaków>` w tej samej linii albo bezpośrednio nad nią,
np. `{# csp-ok: grappelli czyta konfigurację z globalnej zmiennej #}`.

### Czego strażnik statyczny nie widzi

Działa na tekście, więc nie złapie kodu składanego w locie (np. HTML
z `on*` sklejany w JS z kilku zmiennych) ani zachowania bibliotek. To łapią
testy w Chromium: `_wymus_ostra_polityke(page)` z
`integration_tests/test_csp_ostra_w_przegladarce.py` podmienia nagłówek na
ostrą politykę, a `_sprawdz_brak_naruszen(page, bledy)` sprawdza zdarzenia
`securitypolicyviolation` i błędy JS. Nowa strona z JS-em = nowy test
w `src/integration_tests/test_csp_<modul>.py` (wzór: `test_csp_pbn.py`)
oraz wpis w `src/integration_tests/xss/strony.py` (`STRONY_ZALOGOWANE`).
Gałęzie szablonu zależne od stanu (skan w toku, ostrzeżenie przed zapisem)
trzeba wyrenderować w teście osobno — strona z listy pokazuje tylko stan
domyślny.

Na CI obraz testowy nie ma `node_modules`: Plotly i Chart.js zastępują tam
atrapy (`ATRAPY_BIBLIOTEK` w tym samym module). Nowa biblioteka z
`node_modules` używana przez stronę pod testem = nowa atrapa.

## Prompt dla agenta (do wklejenia w brief)

> To repozytorium ma ostrą politykę CSP (bez `'unsafe-inline'`
> i `'unsafe-eval'`, `docs/deweloper/csp.md`). Nie dodawaj JavaScriptu do
> HTML-u: żadnego `<script>` bez `src`, atrybutów `on*=`, `href="javascript:"`,
> `eval`/`new Function`. Kod do `src/<app>/static/<app>/js/*.js`, dane z
> szablonu przez `data-*` albo `json_script`, zdarzenia przez
> `addEventListener` albo `data-confirm`/`data-submit-on-change`
> z `event-handlers.js`. Fragmenty htmx: znacznik we fragmencie, kod
> w pliku na `htmx:load`. Przed commitem: `pre-commit` (hook `csp-inline`)
> musi przejść; nie dopisuj wpisów do `bin/ci/csp-inline-baseline.json`.
> Dla nowej lub zmienionej strony z JS-em dodaj test w Chromium pod
> wymuszaną ostrą polityką (`_wymus_ostra_polityke`, wzór
> `src/integration_tests/test_csp_pbn.py`) i uruchom `make csp`. Gdy
> czegoś naprawdę nie da się przenieść do pliku — zatrzymaj się i opisz
> przypadek zamiast dodawać nonce albo `csp-ok`.
