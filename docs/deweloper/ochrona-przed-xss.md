# Ochrona przed wstawianiem danych jako HTML

Nazwy, tytuły, nazwiska i słowa kluczowe w BPP pochodzą od redaktorów,
z importów (PBN, Crossref, DataCite, pliki) i od zgłaszających. Każde z tych
pól musi trafić na stronę jako **tekst**. Dwie warstwy pilnują, żeby błędy
tej klasy nie wracały:

1. reguła pre-commit `xss-sinki` (`bin/ci/check-xss-sinki.py`) — statycznie,
   na zmienianych plikach;
2. testy z „trującymi” danymi (`src/integration_tests/xss/`) — w przeglądarce
   i przez klienta Django, na działających stronach.

## Reguła pre-commit `xss-sinki`

Skrypt przegląda pliki `.js`, szablony `.html` (bloki `<script>` jako JS,
resztę jako szablon) i moduły `.py`. Pomija biblioteki obce (vendor,
`*.min.js`, `dist/`), testy, migracje i wygenerowane `500.html`.

| Kod | Co wykrywa | Zamiast tego |
|---|---|---|
| J1 | `innerHTML`/`outerHTML` = coś innego niż stały tekst | `textContent`, budowanie węzłów (`createElement`) |
| J2 | `insertAdjacentHTML` z danymi | `insertAdjacentText`, węzły |
| J3 | jQuery `.html(x)` z danymi (getter `.html()` pominięty) | `.text(x)` |
| J4 | `.append/.prepend/.after/...` ze sklejanym HTML-em | `$('<li>').text(x)` |
| J5 | `$('<a href="' + x + '">')` | `$('<a>').attr('href', x)` |
| J6 | select2 `escapeMarkup: m => m` | domyślne `escapeMarkup` |
| J7 | `document.write` | węzły DOM |
| J8 | DataTables `render`, który zwraca HTML sklejony z danymi | `$.fn.dataTable.render.text()` albo escapowanie |
| J10 | `data-html` na widżecie select2/DAL (etykiety jako HTML) | bez `data-html`; HTML w etykiecie tylko po `escape()` na serwerze |
| T1 | `\|safe`, `{% autoescape off %}` | `safe_tytul`, `safe_opis` (sanityzacja) |
| T2 | `{{ }}` w `<script>` bez `\|escapejs` | `\|escapejs` albo `{{ x\|json_script:"id" }}` |
| T3 | `{{ }}` w `onclick=`, `hx-on`, `@click`, `hx-vals`, `javascript:` | `data-*` + kod w JS, `json_script` |
| T4 | `href="{{ obiekt.www }}"` bez filtra | `{{ obiekt.www\|bezpieczny_url }}` |
| P1 | `mark_safe(...)` z czymś innym niż stały tekst | `format_html`, `escape()` |
| P2 | `format_html(f"...")` lub z szablonem w zmiennej | `format_html("<b>{}</b>", x)` |
| P3 | `HttpResponse` ze sklejanym HTML-em | szablon albo `format_html` |

Liczby pobocznych przypadków (`.pk`, `csrf_token`, `|escapejs`, `|jsonify`,
stałe `gettext("...")`) reguła nie zgłasza.

### Istniejące wystąpienia: baseline

Wszystko, co było w kodzie przy wprowadzeniu reguły, jest zapisane w
`bin/ci/xss-sinki-baseline.json`: plik, kod reguły, odcisk linii (SHA-1
znormalizowanej treści, bez numeru linii) i licznik. Takie miejsca nie
blokują commita, ale:

- **zmiana treści linii** z wpisu baseline (nawet przeformatowanie) robi z niej
  nowe wystąpienie — trzeba ją poprawić albo opatrzyć `xss-ok`;
- **dopisanie drugiej identycznej linii** w tym samym pliku też jest nowe
  (licznik);
- po poprawieniu miejsca skrypt przypomina o odświeżeniu baseline:

```bash
python bin/ci/check-xss-sinki.py --aktualizuj-baseline
```

Baseline ma tylko maleć. Nie dopisuj do niego nowych miejsc przez
`--aktualizuj-baseline` — nowe miejsce popraw albo opisz `xss-ok`.
Po przeglądzie z grudnia 2026 baseline jest pusty: każde wcześniejsze
wystąpienie zostało poprawione albo opisane komentarzem `xss-ok`.

### Świadomy wyjątek

Jeśli wartość jest na pewno bezpieczna (stały szablon, wynik sanityzacji,
`escape()` tuż wyżej), dopisz w tej samej linii albo w linii bezpośrednio
nad nią komentarz z powodem (min. 10 znaków):

```js
el.innerHTML = sanitize(html); // xss-ok: sanitize() przepuszcza tylko b/i/sup/sub
```

```django
{# xss-ok: opis_bibliograficzny_cache składany z escapowanych pól #}
{{ rekord.opis_bibliograficzny_cache|safe }}
```

```python
return mark_safe(wynik)  # xss-ok: każdy fragment przeszedł przez escape()
```

Zamiast `xss-ok:` można napisać `bezpieczne-html:`. Sam znacznik bez powodu
jest błędem.

### Uruchamianie

```bash
python bin/ci/check-xss-sinki.py PLIK...        # tak woła pre-commit
python bin/ci/check-xss-sinki.py --wszystkie    # całe repo (krok w CI)
python bin/ci/check-xss-sinki.py --pokaz        # lista wszystkich trafień, z baseline
```

W CI krok „XSS: nowe wstawki danych jako HTML” w jobie „Lint changed files”
(`.github/workflows/tests.yml`) sprawdza całe repo, a test
`src/bpp/tests/test_check_xss_sinki.py::test_cale_repo_zgodne_z_baseline`
robi to samo lokalnie.

## Testy z „trującymi” danymi

Katalog `src/integration_tests/xss/`:

- `ladunki.py` — ładunki i tracker. Każde zatrute pole dostaje ładunek
  z własnym numerem, który woła `window.__x(N)`; raport mówi, które pole
  wykonało się na której stronie. Ładunek zamyka też atrybut (`"`, `'`) i blok
  `<script>`, więc sprawdza kilka kontekstów naraz.
- `conftest.py` — fikstura `trujace_dane`: uczelnia, wydział, jednostka,
  autor, źródło, wydawca, dyscyplina, konferencja, seria, słowo kluczowe,
  prace ciągła i zwarta. Pola zwykłego tekstu ustawiane przez
  `QuerySet.update()` (z pominięciem walidacji — jak stare rekordy i importy),
  tytuł przez `save()` (sanityzacja).
- `strony.py` — lista stron jako dane (`Strona(nazwa, url, rola, ...)`).
  Nową stronę dopisuje się jedną linią.
- `test_xss_przegladarka.py` — Playwright: każda strona z listy plus
  scenariusze interaktywne (podpowiedzi w wyszukiwarce, autouzupełnianie
  w adminie). Po każdym kroku: brak wywołań `__x`, brak okien dialogowych,
  brak wstrzykniętych `img[src=x]`/`svg[onload]`.
- `test_xss_html_serwera.py` — bez przeglądarki: te same strony i wszystkie
  listy/formularze zarejestrowane w adminie przez klienta Django; w HTML-u
  odpowiedzi nie może być surowego `onerror=__x(`.
- meta-test sprawdza, że tracker naprawdę wykrywa wykonanie ładunku (chroni
  przed fałszywą zielenią, np. po włączeniu CSP w testach).

Strona, która znajdzie wykonanie ładunku, a której poprawka jest w toku,
dostaje w `strony.py` `xfail="..."` (przeglądarka) albo `xfail_serwer="..."`
(HTML z serwera), z `strict=True`: po poprawce test zacznie przechodzić
i trzeba zdjąć oznaczenie.

Parametr `?page=` z tekstem zamiast liczby odrzuca middleware (HTTP 444),
dlatego odbite ładunki idą w `?q=` i `?search=`.

```bash
uv run pytest src/integration_tests/xss/
```

Testy przeglądarkowe wymagają `make assets` i `make playwright-install`
(patrz [Polecenia](polecenia.md)).
