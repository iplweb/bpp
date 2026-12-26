# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working
with code in this repository.

## Project Overview

BPP (Bibliografia Publikacji Pracownikow) is a Polish academic bibliography
management system built with Django. Python >=3.11.5,<3.15 (production and CI: 3.14).

- Architecture: [docs/deweloper/mapa-kodu.md](docs/deweloper/mapa-kodu.md)
- Commands reference: [docs/deweloper/polecenia.md](docs/deweloper/polecenia.md)
- CSS/SCSS build: [docs/deweloper/budowanie-css.md](docs/deweloper/budowanie-css.md)

## Polityka języka

BPP to polski produkt — **nowe** teksty piszemy po polsku:

- komunikaty programu i teksty interfejsu (UI, komunikaty błędów, e-maile),
- komentarze w kodzie i docstringi,
- opisy commitów i pull requestów,
- dokumentacja (`docs/`), newsfragmenty.

Nazwy w kodzie (zmienne, funkcje, klasy) — zgodnie z konwencją danego modułu.

**Nie przepisujemy istniejących tekstów** tylko po to, żeby zmienić język:
angielskie komentarze i commity zostają, dopóki i tak nie zmieniasz danego
fragmentu z innego powodu.

## Pokazywanie ścieżek do plików `.md` (linki `file://`)

Gdy w odpowiedzi pokazujesz ścieżkę do pliku `.md` (spec, dokument w
`docs/`, audyt, notatki), **dodaj obok pełny, widoczny, klikalny wariant
`file://`**. NIE chowaj go pod etykietą markdown typu `[file://](...)` —
pokaż całą ścieżkę jako goły URL.

Repo jest widoczne pod dwiema ścieżkami — `/Users/mpasternak/Programowanie`
to symlink na `/Volumes/SSD/Programowanie` — a każda ma inną transformację:

| Ścieżka | Wariant `file://` |
|---|---|
| `/Volumes/SSD/<reszta>` (kanoniczna, tę zwraca `pwd`) | `file:///Volumes/SSD/<reszta>` — bez zmian |
| `/Users/mpasternak/<reszta>` | `file:///Volumes/mpasternak/<reszta>` |

Przykład:
- `/Volumes/SSD/Programowanie/bpp/docs/foo.md`
- `file:///Volumes/SSD/Programowanie/bpp/docs/foo.md`

Pełna reguła (oba mounty, wyjaśnienie dlaczego `file://` a nie `smb://`)
mieszka w globalnym `~/.claude/CLAUDE.md` — tu jest tylko skrót.

## Critical Rules

- Rozstrzygaj rutynowe niejasności sam; pytaj, gdy dwie sensowne
  interpretacje prowadzą do istotnie różnej pracy
- **NEVER modify existing migration files** in `src/*/migrations/`
- **Max line length: 88 characters** (enforced by ruff)
- **Worktrees NIGDY w `bpp/` (ani w `.claude/worktrees/`).** Wszystkie
  worktree mają lądować jako siostrzane katalogi obok głównego checkoutu,
  tzn. w `~/Programowanie/`. Nazwa: `bpp-<feature-slug>`.
  - ❌ `bpp/.claude/worktrees/<slug>` — zaśmieca repo, łatwo wpada do `find`,
    `grep`, edytora, snapshotów IDE.
  - ✅ `~/Programowanie/bpp-<slug>` — jako siostra `~/Programowanie/bpp`.
  - Ta reguła **nadpisuje** wyjątek z globalnego `~/.claude/CLAUDE.md`,
    który zwalnia harnessowe `.claude/worktrees/…` spod konwencji —
    w tym repo wyjątek nie obowiązuje.
  - Domyślny `EnterWorktree name=<slug>` claude'a tworzy worktree w
    `bpp/.claude/worktrees/` — to nie jest akceptowalne. Zamiast tego:
    ```bash
    git worktree add ~/Programowanie/bpp-<slug> -b worktree-<slug>
    ```
    a potem `EnterWorktree path=~/Programowanie/bpp-<slug>` żeby wejść
    w już-istniejący worktree zamiast tworzyć kolejny.
- **Icons in templates:**
  - Public frontend (Foundation CSS): monochrome Foundation-Icons
    (`<span class="fi-icon"/>`)
  - Django admin (`templates/admin/`): use emoji (no Foundation Icons)
- **Django template comments `{# ... #}` są jedno-liniowe — KAZDA LINIA
  MUSI mieć własne otwarcie `{#` i zamknięcie `#}` na tej samej linii.**
  Po `\n` w środku komentarza parser przestaje go widzieć i tekst wycieka
  do wyrenderowanego HTML-u. Powtarzający się błąd. Reguła:
  - ❌ ZABRONIONE wieloliniowe komentarze typu:
    ```django
    {# linia 1
       linia 2 #}
    ```
  - ✅ ZAWSZE każda linia z osobnym `{# ... #}`:
    ```django
    {# linia 1 #}
    {# linia 2 #}
    ```
  - Alternatywa dla bloków: `{% comment %}...{% endcomment %}` (też OK,
    ale per-line `{# #}` jest preferowane przez użytkownika).

## Python and Django Execution

Każde polecenie Pythona idzie przez `uv run` (`uv run python
src/manage.py shell`, `uv run pytest …`). Gołe `python`/`pytest` trafia
w interpreter spoza `.venv` projektu i widzi inny zestaw pakietów.

## Uruchamianie dev stack-u (preferowane dla agenta)

**Jeśli musisz obejrzeć stronę BPP, uruchomić ją lokalnie albo
sprawdzić jak coś wygląda w przeglądarce — używaj `run-site`,
NIE `docker compose up`.** Dla agenta to znacznie prostsze.

```bash
uv run run-site run
```

`run-site` to zewnętrzny pakiet (`run-site` na PyPI, dawniej wbudowane
`manage.py run_site`). Konfiguracja siedzi w `runsite.toml` w korzeniu
repo. Hooki BPP-specific (PBN token, password_policies cleanup) sa
w `src/django_bpp/runsite_hooks.py`.

Co `run-site run` robi w jednej komendzie:

- startuje PostgreSQL i Redis przez testcontainers (losowe porty,
  bez kolizji z dev-owymi kontenerami `docker compose up db redis`),
- migruje bazę i tworzy superusera `admin`/`admin` (idempotent),
- odpala `runserver` na losowym wolnym porcie (lub `--port`),
- otwiera przeglądarkę z auto-loginem przez `django-dev-helpers`
  (przeskakuje formularz logowania),
- `django-dev-helpers` zapisuje token + porty do gitignored
  dotfile'ów: `.dev_helpers_token`, `.dev_helpers_port`,
  `.dev_helpers_pg_port`, `.dev_helpers_redis_port` — wszystkie
  ulotne, kasowane na exit; patrz sekcja „Autologin dla agentów" niżej,
- `run-site` zapisuje `.run-site-config` (TOML sidecar z connection URLs),
- drukuje w stdout banner z URL-ami + gotowe snippety curl/psql/redis-cli
  dla agenta.

**Dlaczego to lepsze niż `docker compose up` dla agenta:**

- jeden proces zamiast trzech serwisów (web/celery/db) — łatwiej
  uruchamiać w tle, łatwiej wyciągać port z outputu,
- baseline migracji + admin są gotowe od ręki, bez ręcznego
  `migrate`/`createsuperuser`,
- WebFetch / curl działa od strzału dzięki `.dev_helpers_token` +
  `.dev_helpers_port` (agent składa URL bez parsowania bannera/logów);
  `psql`/`redis-cli` analogicznie przez `.dev_helpers_pg_port`
  + `.dev_helpers_redis_port`,
- testcontainers same się sprzątają na exit (Ctrl-C zamyka stack),
- nie wymaga prebuildu obrazu appserver-a (compose by wymagał).

**Najczęściej używane flagi:**

- `--no-browser` — nie otwieraj browsera (zalecane gdy agent uruchamia
  `run-site` w tle przez `run_in_background=true`),
- `--port 8080` — wymuś konkretny port (default: losowy wolny;
  agent najczęściej i tak czyta port z bannera),
- `--reuse` — persystencja kontenerów PG/Redis między uruchomieniami
  (drugi run nie inicjuje od zera; usuń ręcznie kontenery
  `bpp-runsite-pg`/`bpp-runsite-redis` żeby zrestartować),
- `--no-celery` — pomiń celery worker (szybciej, gdy nie testujesz
  background-jobów),
- `--skip-assets` — pomiń `make assets` (gdy CSS/JS jest aktualny),
- `--from-dump PATH` — odtwórz dump zamiast baseline. Rozpoznawane
  rozszerzenia (`run_site/dumps.py`): `.sql`, `.sql.gz`/`.gz`,
  `.dump`/`.pgdump`/`.pg_dump`; poza tym run-site klasyfikuje plik po
  magic bytes, więc nietypowa nazwa też przejdzie.

**Pobranie portu z bannera (gdy run-site w tle):**

```bash
# Po uruchomieniu w tle, port jest w outpucie:
grep -oE 'http://localhost:[0-9]+' /tmp/run_site.log | head -1
```

Domyślny `docker compose up db redis -d` z Quick Reference jest
dla **rzadszych przypadków**: testy z `PYTEST_TESTCONTAINERS_DISABLE=1`
albo gdy potrzebujesz długożyjącej bazy niezależnie od `run-site`.
Do oglądania samej strony — używaj `run-site`.

## Testowanie PBN lokalnie (kopia bazy klienta)

Token PBN na lokalnej instancji: `uv run bin/run-site-z-backupu.py <backup>
--get-pbn-token-from LOGIN@HOST`, potem `uv run bin/pbn-zaloguj-lokalnie.py
--user LOGIN [--uczelnia SKROT]`. Szczegóły:
[docs/deweloper/testowanie-pbn-lokalnie.md](docs/deweloper/testowanie-pbn-lokalnie.md).

- **Lokalna instancja nie wysyła do PBN sama z siebie**: `settings/local.py`
  ustawia `DJANGO_BPP_PBN_WSTRZYMAJ_AUTOMATY=1` (testy: `False` w
  `settings/test.py`). Nowy automat wysyłający do PBN bez jawnego „wyślij
  ten rekord” musi sprawdzać `pbn_export_queue.bezpiecznik.automaty_wstrzymane()`.
  Odblokowanie: strona kolejki eksportu albo `run-site run --pbn-automaty
  wlacz` (stan w constance; klucz tylko w `local.py` — na produkcji
  przełącznik nie istnieje).
- **Nie uruchamiaj tej ścieżki z `--no-celery`** — pobieranie/import z PBN
  idą przez workera; bezpiecznik wystarcza przy działającym workerze.
- `manage.py` na bazie działającego run-site: `uv run bin/run-site-manage.py
  <komenda>` (`.run-site-env.sh` nie ustawia `DJANGO_BPP_DB_*`).
- Backup `db-backup-*.tar.gz` (katalog `pg_dump -Fd`) podawaj przez
  `bin/run-site-z-backupu.py`, nie wprost do `--from-dump` (run-site
  potrzebowałby klienta PostgreSQL na hoście).
- Powrót z PBN przechwytuje CDP `Fetch`, **nie** `context.route()`
  Playwrighta — `route()` nie widzi skoków przekierowania i żądanie dotarłoby
  do serwera klienta (pilnuje tego test e2e na atrapie PBN).

## Testowanie pull requestów z GitHuba

Gdy user prosi „przetestuj / odpal / pokaż PR #N", **nie przełączaj gałęzi
w głównym checkoucie** (może mieć niezacommitowaną pracę) — użyj:

```bash
make pr PR=856 ARGS="--no-browser"   # w tle (run_in_background=true)
make pr PR=856 DUMP=example          # z danymi: najnowszy backup ~/Backups/*example*/
make pr PR=856 NO_RUN=1              # tylko worktree, np. żeby odpalić testy
make pr-list                         # pobrane PR-y, run-site, backupy do DUMP=
make pr-clean PR=856                 # sprzątanie po teście
```

Worktree ląduje w `~/Programowanie/bpp-pr-<N>` (gałąź `pr-<N>`), z własnym
`.venv`; ponowne `make pr` dociąga nowe commity autora. Serwer PR-a
słucha na porcie **równym numerowi PR-a** (PR 1388 → http://localhost:1388/;
zajęty → „1” z przodu, np. 11388) — stack PR-a stawiany inaczej (np. przez
`bin/run-site-z-backupu.py` w worktree PR-a) też uruchamiaj z `--port <N>`.
Port i token autologinu czytasz z `.dev_helpers_*` **w worktree PR-a**, nie
w głównym checkoucie. Przed klikaniem przeczytaj opis PR-a (`gh pr view N`) i odpal
testy dotknięte zmianą w worktree PR-a. Szczegóły:
[docs/deweloper/polecenia.md](docs/deweloper/polecenia.md#testowanie-pull-requestów).

## Zrzuty ekranu do dokumentacji i bazy wiedzy

Zrzuty z oznaczeniami (strzałki, ramki, podpisy) do `docs/` i do artykułów
Freshdeska robi **wyłącznie** `bin/zrzuty/docs-screenshots.py` (scenariusz na
artykuł) — nie ręcznie i nie ad hoc innym skryptem. Dane demo motyw
`trylogia` z `--bez-prefiksu`, zwykłe konto `olenka` (nie admin), PNG do
`docs/images/<sekcja>/<scenariusz>/`. Freshdesk linkuje te pliki z GitHub
Pages, więc **nie przenoś/nie zmieniaj nazw** istniejących obrazków.
Każdy wygenerowany zrzut obejrzyj (nakładające się podpisy, niedokończone
animacje menu). Reguły i setup:
[docs/deweloper/zrzuty-ekranu.md](docs/deweloper/zrzuty-ekranu.md).

## Key Commands (Quick Reference)

Full details: [docs/deweloper/polecenia.md](docs/deweloper/polecenia.md)

```bash
# Infrastructure services (when not running locally):
docker compose up db redis -d

# Testing (full suite takes UP TO 10 MINUTES):
uv run pytest
make tests-without-playwright    # fast, no browser tests
```

**Duże przebiegi testów — najpierw sprawdź maszynę, nie zgaduj.**

- Pełna suita: `make tests-without-playwright` — liczbę workerów dobiera
  `--xdist-memory` z wolnego RAM-u. Nie wpisuj na sztywno dużego `-n`; gdy
  wołasz pytest bezpośrednio, dobierz `-n` do tego, co widzisz na maszynie.
- Przed czymś ciężkim sprawdź stan: `pytest-busy` (jeśli jest: kto już
  testuje, wolny RAM, obciążenie, sugerowane `-n`; `--per-worker 650` bez
  Playwrighta), `free -g`, `nproc`, `uptime`, `docker ps`. Liczby w tym pliku
  się starzeją, maszyna mówi prawdę.
- Skala: worker ~600–800 MB (z Playwrightem ~1,1 GB) + 2–3 GB na kontener PG.
  Zmierzone na 64 GB / 32 wątkach przy `-n 16`: bez Playwrighta ~10 GB
  i 90 s, Playwright ~17 GB i 45 s.
- Na maszynach z pluginami pytest-systemd-slice i pytest-busy każdy pytest
  ląduje w `pytest.slice` (limit w % RAM, niższy priorytet CPU/IO), a
  równoległe przebiegi z `-n` czekają na siebie („pytest-busy: waiting…”).
  Nie obchodź tego (`--busy=off`) — czekający przebieg puść w tle i rób
  w tym czasie co innego. `make tests*` wkłada pytest do tego samego
  slice'a przez `bin/ci/memory_guard.sh`.
- Inne ciężkie polecenia (`make assets`, skrypty na dużych dumpach) też
  zamykaj w limicie: `systemd-run --user --scope -q --slice=pytest.slice
  -p MemoryMax=8G -- <polecenie>`. Podgląd: `systemd-cgtop`,
  `systemctl --user status pytest.slice`.

```bash

# Code quality:
ruff format .
ruff check .
pre-commit                       # NEVER add arguments!

# Frontend:
grunt build                      # after SCSS changes
make assets                      # full frontend build

# Celery:
uv run celery -A django_bpp.tasks inspect registered
```

**Pre-commit rules:** When pre-commit produces issues, analyze output
issue-by-issue. Fix each manually with the Edit tool. Do NOT run
`ruff check --fix` or any automated batch fixes.

## Wydania (dwufazowe, CLI)

Wydanie = dwie komendy (szczegóły: docs/deweloper/wydania.md). Preferowane
skróty `make` (owijają `gh workflow run` + od razu `gh run watch`):

```bash
make release-candidate    # Faza 1: zbuduj RC → :staging (nie rusza prod)
# … staging pulluje :staging, testujesz …
make release-promote      # Faza 2: RC → :latest (patch version.py + flavor=release)
```

Flagi: `make release-candidate SKIP_TESTS=1 SKIP_SCAN=1` (awaryjnie),
`make release-promote VERSION=vXXX` (gdy otwartych >1 gałęzi `release/*`).
`WEB=1` (na obu targetach) dodatkowo otwiera stronę runu w Actions w
przeglądarce (`gh run view --web`) obok streamu w konsoli.

Pod spodem to zwykłe `workflow_dispatch`:

```bash
gh workflow run release-candidate.yml --ref dev   # zbuduj RC → :staging
gh workflow run promote.yml                        # RC → :latest (patch-layer na RC)
```

`push:master` NIE buduje już obrazów produkcyjnych — robi to promote
(patch-layer na przetestowanym RC, patrz sekcja niżej).

## Newsfragmenty (towncrier) — dodawaj po każdej zmianie feature/bugfix

Prawie każdy commit feature/fix dodaje newsfragment. Config:
`[tool.towncrier]` w `pyproject.toml`; przy wydaniu kompiluje się do
`HISTORY.md`. **Kanoniczny katalog: `src/bpp/newsfragments/`** — NIE
`changes/newsfragments/` (towncrier go nie czyta → fragment przepada).

Nazwa pliku: `<slug>.<typ>.rst` (albo `.md`), gdzie `<typ>`:
- `feature` → „Usprawnienie"   - `bugfix` → „Naprawione"
- `doc` → „Dokumentacja"        - `removal` → „Usunięto"

Treść po polsku, zwięźle (jedno zdanie/akapit). Numer zgłoszenia w slugu
dla ticketów (np. `fd407.bugfix.rst`); `#443` linkuje się do GitHub Issues.

CI (workflow `Newsfragments`, `bin/ci/check-fd-newsfragments.py`) wymaga
fragmentu `fd<N>.<typ>.rst` dla każdego `FD#<N>` w tytule PR-a. Świadomy
wyjątek: etykieta `bez-newsfragmentu`. Dla ticketów opis ma być dokładny
(co było źle, co jest teraz, gdzie to widać w UI) — trafia do klientów.

## Autologin dla agentów (WebFetch / curl bez logowania)

Gdy user uruchomił `run-site run`, dev stack zapisuje gitignored,
ulotne pliki w korzeniu repo. `django-dev-helpers` (instalowany do
INSTALLED_APPS przez `local.py`) tworzy:

- `.dev_helpers_token` — token autoryzacyjny (chmod 600),
- `.dev_helpers_port` — port runservera (host = zawsze `localhost`),
- `.dev_helpers_pg_port` — port PostgreSQL testcontainera
  (host = zawsze `localhost`, user/pass = `bpp`/`password`,
  baza = `bpp`),
- `.dev_helpers_redis_port` — port Redis testcontainera
  (host = zawsze `localhost`, bez hasła).

`run-site` dodatkowo zapisuje `.run-site-config` (TOML sidecar z
gotowymi connection URL-ami) — uzytkowny gdy chcesz np. `cat
.run-site-config | grep '^url' | tail -1` zamiast skladac URL z paru
dotfile'ow.

Wszystkie istnieją **tylko przez czas życia procesu run-site** i są
kasowane na exit. Jeśli któregoś nie ma — znaczy że dev stack nie
biegnie i nie da się fetchować zalogowanych stron / podpiąć się
do bazy; nie próbuj „obejść" tego logując się przez `/admin/login/`
czy POST-em formularza ani odpalać własnego PG/Redis-a — tylko poproś
usera o uruchomienie `run-site`.

Token uwierzytelnia jako `admin` (superuser) — używaj tylko gdy musisz
zobaczyć stronę wymagającą zalogowania. Do publicznych stron nie ma
sensu, a niepotrzebnie zostawia ślad w `request.user` w logach.

**Pobranie zalogowanej strony przez curl + cookie jar:**

```bash
T=$(cat .dev_helpers_token)
PORT=$(cat .dev_helpers_port)
J=$(mktemp)
curl -sc "$J" -L "http://localhost:$PORT/__autologin__/?token=$T" \
    >/dev/null
curl -sb "$J" "http://localhost:$PORT/<path>"
rm "$J"
```

**Połączenie z bazą PostgreSQL testcontainera (psql, dbshell, etc.):**

```bash
PG_PORT=$(cat .dev_helpers_pg_port)
PGPASSWORD=password psql -h localhost -p "$PG_PORT" -U bpp -d bpp
```

Tej samej kombinacji `host=localhost`, `port=$(cat .dev_helpers_pg_port)`,
`user=bpp`, `password=password`, `dbname=bpp` używaj wszędzie indziej
(SQLAlchemy, pgcli, DataGrip itd.). Nie próbuj odpalać własnego PG —
ten kontener ma już zaimportowany baseline + zmigrowane schema.

**Połączenie z Redis-em testcontainera (redis-cli, debug):**

```bash
REDIS_PORT=$(cat .dev_helpers_redis_port)
redis-cli -p "$REDIS_PORT"
```

**WebFetch tool (Claude Code):** jest bezstanowy — cookie z
auto-loginu nie przeniesie się między kolejnymi wywołaniami.
WebFetcha używaj tylko do publicznych stron. Do zalogowanych
stron użyj snippetu z curl powyżej, ewentualnie spipuj wynik
przez `pandoc -f html -t markdown` jeśli potrzebujesz markdown-a.

**Bezpieczeństwo:** endpoint `/__autologin__/` istnieje tylko gdy
`django-dev-helpers` jest aktywne (INSTALLED_APPS + DJANGO_DEV_HELPERS
dict, lub env var DJANGO_DEV_HELPERS_ENABLED=1 ktory ustawia
`run-site`). Pakiet jest dev-only (extras=dev w pyproject.toml) i
domyslnie no-op w produkcji. Token nie wycieka do gita (gitignore +
ulotny plik). Nie wklejaj zawartości `.dev_helpers_token` do
commitów, do PR-ów, ani do logów które trafią poza maszynę dewelopera.
`.dev_helpers_*_port` zawierają tylko numery portów (nie sekrety) —
można je cytować swobodnie.

## CSP — żadnego JavaScriptu w HTML-u

BPP przechodzi na **ostrą politykę CSP** (bez `'unsafe-inline'`
i `'unsafe-eval'`). Strony publiczne i dla zalogowanych poza `/admin/` są
już z nią zgodne — nie psuj tego. Pełny opis i wzorce:
[docs/deweloper/csp.md](docs/deweloper/csp.md).

- **Zakazane w szablonach, w HTML-u z Pythona i w JS:** `<script>` bez
  `src`, atrybuty `on*=` (`onclick`, `onsubmit`…), `href="javascript:"`,
  `eval`/`new Function`/`setTimeout("kod")`.
- **Zamiast tego:** kod w `src/<app>/static/<app>/js/*.js`, dane z szablonu
  przez `data-*` albo `{{ x|json_script:"id" }}`, zdarzenia przez
  `addEventListener` albo `data-confirm` / `data-submit-on-change`
  (`bpp/js/event-handlers.js`; `data-confirm` na przycisku, nie na
  `<form>`). Fragment htmx: tylko znacznik, kod w pliku na `htmx:load`.
- **Pilnuje tego** hook pre-commit `csp-inline`
  (`bin/ci/check-csp-inline.py`, baseline `bin/ci/csp-inline-baseline.json`
  — tylko maleje, nie dopisuj do niego nowych miejsc). Świadomy wyjątek:
  komentarz `csp-ok: <powód>`; nonce tylko po uzgodnieniu z użytkownikiem.
- **Testy:** `make csp` (strażnik + testy w Chromium pod wymuszaną ostrą
  polityką; wymaga `make assets`), `make csp-admin` (raport z `/admin/`).
  Nowa lub zmieniona strona z JS-em = test w
  `src/integration_tests/test_csp_<modul>.py` (`_wymus_ostra_polityke`,
  wzór `test_csp_pbn.py`).

## CSS/SCSS Rules

Full details: [docs/deweloper/budowanie-css.md](docs/deweloper/budowanie-css.md)

- **NEVER override Foundation's grid classes** (`medium-4`, `large-12`,
  etc.) in SCSS. Change classes in HTML templates instead.
- After changing SCSS files, run `grunt build`.
- For scroll-to-element, use `window.bpp.scrollToVisible(element)` -
  never `scrollIntoView` alone (sticky headers obscure content).

## Common File Locations

- Main models: `src/bpp/models/`
- Abstract models/mixins: `src/bpp/models/abstract/`
- Admin interfaces: `src/bpp/admin/`
- Admin helpers/mixins: `src/bpp/admin/helpers/`
- API (`/api/v1/`): serializery `src/api_v1/serializers/`, viewsety
  `src/api_v1/viewsets/`, routing `src/api_v1/urls.py`, model uprawnień
  (np. `MoznaUzywacZapytania`) `src/api_v1/permissions.py`
- Context processors: `src/bpp/context_processors/`
- Templates: `templates/` directories in each app
- Static files: `src/*/static/` directories
- Test files: `src/*/tests/` directories or `test_*.py` files
- Management commands: `src/bpp/management/commands/`
- Migrations (including SQL): `src/*/migrations/`
- Frontend assets: `src/bpp/static/` and build via Grunt
- Config: `pytest.ini`, `pyproject.toml`, `package.json`, `Gruntfile.js`
- Generated: `src/bpp/static/500.html` - auto-generated (DO NOT EDIT),
  edit `src/bpp/templates/50x.html` instead

## Static files contract (Docker)

Obraz produkcyjny `iplweb/bpp_appserver` nie generuje staticow na starcie od
zera — robi to w **build stage** i shipuje gotowe pliki, zeby runtime mogl
wystartowac bez `node_modules` (~300+ MB oszczednosci).

Kontrakt miedzy obrazem a deploymentem:

- **Build**: `docker/bpp_base/Dockerfile` (builder stage) robi
  `collectstatic` do `/app/staticroot.baked/`. Katalog jest COPY-owany do
  runtime stage i pozostaje tam jako read-only source of truth.
- **Runtime ENV**: `STATIC_ROOT=/app/staticroot` (default) — ale deployment
  moze to override'owac (np. bpp-deploy ustawia `STATIC_ROOT=/staticroot`
  i mountuje named volume w tym miejscu).
- **Entrypoint** (`docker/appserver/entrypoint-appserver.sh`, Phase 2):
  kopiuje `cp -rf /app/staticroot.baked/. "$STATIC_ROOT/"`. `-f` zawsze
  nadpisuje pliki istniejace w `.baked` (poprzednio bylo `-ru`, ale `-u`
  skipowal kopiowanie gdy mtime na volume byl pozniejszy niz mtime
  `grunt build` w obrazie — typowy przypadek miedzy szybko nastepujacymi
  deployami → stary CSS przezywal restart). Pliki spoza `.baked`
  (tenant-specific custom branding wgrany post-deploy) i tak nie sa
  ruszane, bo cp nie kasuje plikow spoza zrodla. **Runtime nie uruchamia
  `collectstatic`** — wynik bylby dokladnie taki sam jak `.baked` (bez
  `node_modules` YarnFinder zwraca pusta liste, wiec nowych plikow by
  nie znalazl), wiec cp wystarcza.
- **Fallback**: jesli `.baked` nie istnieje w obrazie (stary tag sprzed
  wprowadzenia kontraktu), entrypoint degraduje do tradycyjnego
  `collectstatic` — zachowuje backward compat z obrazami pre-contract.

Deployment (`bpp-deploy`) nie musi nic robic — mountuje named volume na
`$STATIC_ROOT` i nginx go serwuje. Przy upgrade obrazu entrypoint sam
zalewa volume nowymi plikami z `.baked`.

Jesli zmieniasz to: pamietaj ze `.baked` i `$STATIC_ROOT` to DWIE rozne
rzeczy. Do `.baked` (w obrazie) pisze tylko `collectstatic` na buildzie.
Do `$STATIC_ROOT` (volume/katalog runtime) pisze `cp -rf` z entrypointa
+ ewentualne tenant tooling; runtime `collectstatic` leci wylacznie
w fallbacku, gdy `.baked` w obrazie nie istnieje.

## Docker image publishing (staging-tag + Trivy gate)

Workflow `.github/workflows/build-docker-images.yml` jest silnikiem builda:
buduje obrazy do tagu `sha-<short_sha>`, skanuje je Trivy i dopiero potem
przepina manifest pod kanoniczny tag podany przez wywolujacego. Produkcyjny
`:latest` nie powstaje juz na pushu do `master` — robi to wylacznie
`.github/workflows/promote.yml` z gotowego RC.

Workflow nie uruchamia sie automatycznie na pushach ani PR-ach. Ma tylko dwa
wejscia: `workflow_call` z `release-candidate.yml` oraz reczny
`workflow_dispatch` (najwygodniej `make docker-images-on-ci` na wypchnietym,
czystym branchu). Kazde uruchomienie przechodzi bezposrednio do jobu `docker`.

**Dlaczego nie prosty „build → push → scan"?**
Docker Hub nie ma mechanizmu „un-push". Jesli Trivy znajdzie CRITICAL
CVE dopiero po pushu, obraz juz jest publicznie dostepny pod tagiem
wersji (`:2025.12.1`, `:latest`) i deployment moze go pullnac, zanim
ktokolwiek zobaczy raport. Gate po pushu jest dekoracyjny.

**Gdzie się buduje:** input `builder` (w `release-candidate.yml` i tutaj).
Domyślnie `github` — zwykły runner GitHuba (repo publiczne, minuty darmowe)
z cache'em warstw w Docker Hub pod `iplweb/bpp_<obraz>:buildcache` (jeden
tag na obraz, nadpisywany co build; świeżość pilnują GIT_SHA, tygodniowy
BUILD_CACHE_EPOCH i digesty obrazów FROM). `cloud` = Docker Build Cloud
(płatne minuty, opcja zapasowa). Obrazy w obu przypadkach lądują w Docker Hub.

**Faza 1 — Build → staging tag**
Bake pushuje do tagu `sha-<short_sha>` (np. `sha-abc1234`). Tag jest
publiczny technicznie, ale niekanoniczny — zadna dokumentacja, zadne
deployment scripty nie referencuja `sha-*`, wiec w praktyce nikt go
nie pullnie.

**Faza 2 — Trivy gate**
Skan staging tagu. Polityka:
- **CRITICAL** (z dostepnym fix-em) → hard fail, workflow sie wywala,
  promocja sie NIE wykonuje. Kanoniczny tag wersji nigdy nie powstaje.
- **HIGH** → raport w GitHub Step Summary, nie blokuje. Wiekszosc HIGH
  to szum (DoS w build-time libach, CVE w `wheel`/`jaraco.context`
  z minimalnym realnym impaktem).
- **`--ignore-unfixed`** → pomijamy CVE bez fixa (nic nie da sie z tym
  zrobic).
- Skipowane false-positivy: `autobahn/wamp/cryptosign.py` (przykladowy
  klucz w docstringu), `slapdtest/certs/` (test fixtures python-ldap),
  `site-packages/anthropic/` (`service_account` w docstringach; CVE pakietu
  nadal sprawdzane przez `dist-info`).

Feature branche NIE sa skanowane — to +3.5 min na pipeline, a ich tagi
sa jawnie tymczasowe (nie release).

**Faza 3 — Promote staging → canonical** (`publish-docker-images.yml`)
W `release-candidate.yml` obrazy budują się i skanują równolegle z testami, a ta
faza czeka na wszystko: zielone testy, skan zależności i Trivy.
`docker buildx imagetools create -t <canonical> <staging>` kopiuje
manifest w rejestrze. Nie rebuilduje, nie re-pushuje warstw — tylko
zapisuje metadane z referencja do istniejacych layers. ~sek per obraz.
Przy `release-candidate.yml` dodatkowo przepina kanal `:staging`. Tak
powstaja tagi RC (`:<wersja>rcN`, `:staging`) — obrazy RC sa
**staging-flavored** (`BPP_BUILD_FLAVOR=staging`), zeby deployment `:staging`
pokazywal w stopce wersje rcN + git SHA.

**Faza 4 — Promote RC → produkcja (patch-layer, `promote.yml`)**
Kanoniczny `:latest`/`:<wersja>` NIE powstaje przez imagetools — bo kopia
manifestu bit-w-bit odziedziczylaby zapieczona w RC wersje rcN (stopka,
panel admina, Rollbar `code_version`). Zamiast tego `promote.yml` naklada
cienki patch-layer na przetestowany obraz RC (`docker/promote-patch/
Dockerfile`): podmienia `src/django_bpp/version.py` na finalny (bez sufiksu
rc), kasuje zapieczony `version.pyc` i ustawia `BPP_BUILD_FLAVOR=release`
(stopka chowa "atrakcje", pokazuje czysta wersje). Warstwy bazowe pozostaja
tymi samymi przetestowanymi warstwami RC (dedup w rejestrze; push doklada
tylko 2 malutkie warstwy). Aplikacja czyta wersje przez `PYTHONPATH=/app/src`
(`uv sync --no-install-project`), wiec podmiana jednego pliku wystarcza.

**Zastrzezenie o rejestrze:**
Raz pushniety digest (nawet pod staging tagiem) zyje w Docker Hub do
momentu recznego DELETE. Staging-tag pattern chroni przed *odkryciem*
zlego obrazu (kanoniczny tag nie powstaje), nie przed jego *istnieniem*.
Dla pelnej izolacji potrzebne bylo by prywatne staging registry +
kopiowanie czystych obrazow do public — niepotrzebne przy obecnej skali.

**Staging tagi akumuluja sie** w Docker Hub jako `sha-*`. Obecnie nie
sa czyszczone — zostaja dla mozliwosci rollbacku po SHA. Jesli lista
staje sie za dluga, dopisz krok DELETE przez Docker Hub API lub cron
usuwajacy tagi starsze niz N dni.

## External Services

### Freshdesk Support
- **Domain**: `iplweb.freshdesk.com`
- **Ticket URL format**: `https://iplweb.freshdesk.com/a/tickets/{ticket_id}`

## Tests

**ALWAYS use pytest conventions - NEVER create unittest.TestCase tests.**

- Standalone functions, no classes (e.g. `test_module_functionality()`)
- Use `@pytest.mark.django_db` for tests using database
- Use `model_bakery.baker.make` for creating database objects
- Fixtures in `src/conftest.py` and subdirectories
- Full suite timeout: at least 600000ms (10 minutes)
- **Fałszywe hasła, tokeny i dane osobowe w testach — tak, żeby GitGuardian
  nie podnosił alarmu.** Skaner na PR-ach łapie literał przypisany do pola
  typu `password`/`token`/`secret` (np. `{"password": "tajne1"}`), a alarm
  zostaje w historii commitów i nie da się go zamknąć poprawką kodu.
  - ✅ Sklejaj wartość z kawałków: `"password": "taj" + "ne1"`,
    `PESEL = "4405140" + "1359"`. Przy testach czyszczenia danych
    (Sentry/GlitchTip) to i tak konieczne: pełna wartość nie może wystąpić
    w kodzie źródłowym ramki, którego czyszczenie celowo nie rusza.
  - ✅ Pojedyncza linia, której nie da się skleić: komentarz `# ggignore`
    na jej końcu (np. `src/django_bpp/tests/test_password_validation.py`).
  - `.gitguardian.yaml` służy tylko do wyciszania alarmu, który już padł
    (`ggshield secret ignore --last-found`) — nie do pisania nowych testów.

### Uruchamiaj testy LOKALNIE — nie spychaj wszystkiego na CI

Testy odpalaj lokalnie. Brakujący warunek wstępny (`make assets`,
`make playwright-install`) wykonaj, zamiast pomijać test. Jedyny powód, by
czegoś nie odpalić, to fizyczny brak możliwości (np. nie działa Docker dla
testcontainers) — wtedy powiedz to wprost.

- **Praca nad zdalnym branchem / w PR:** lokalne `make tests` **równolegle**
  z czekaniem na CI jest zalecane — szybszy feedback, nie marnujesz rundy CI.
- Pełne `make tests` przerywa się na pierwszym błędnym kroku (`make` zwraca
  Error 1), więc gdy `tests-without-playwright` padnie, kroki
  `tests-only-playwright` i `js-tests` się NIE wykonają. Po naprawie Pythona
  dokończ pozostałe kroki albo ponów całe `make tests`.

### Testy Playwright (`src/integration_tests/`) lokalnie

Testy przeglądarkowe (np. `test_global_search.py`) **da się** odpalić
lokalnie — testcontainery same stawiają PostgreSQL + Redis, a fixture
`channels_live_server` startuje Daphne. Trzeba tylko mieć zbudowany
frontend i przeglądarki Playwright:

```bash
make assets              # zbuduj CSS/JS + .mo — BEZ tego live server
                         # nie wyrenderuje strony i `page.goto` timeoutuje
make playwright-install  # jednorazowo: pobierz przeglądarki Playwright
uv run pytest src/integration_tests/test_global_search.py::test_global_search_user
```

- Pierwszy run bywa wolny (cold start testcontainerów) i `page.goto`
  potrafi raz timeoutnąć — **ponów**, kolejne są szybkie (~2 s/test).
- `--count=N` (pytest-repeat) powtarza test N razy — przydatne do
  łapania timing-flake'ów Playwrighta.
- Żeby pominąć browser-testy w ogóle: `make tests-without-playwright`.

### Testcontainers

Testy używają plugin-ow `pytest-testcontainers` + `pytest-testcontainers-django`
(zewnetrzne pakiety na PyPI; dawniej wewnetrzny `src/testcontainers_bpp/`),
ktore domyślnie startują na losowych portach **własne** kontenery PostgreSQL
(stockowy `postgres:18.6`) i Redis. Dev-owe `docker compose up db redis`
**nie jest wymagane** do uruchomienia testów i nie koliduje z nimi.
Konfiguracja jest w `[tool.pytest-testcontainers-django]` w `pyproject.toml`.

- Wymaganie: działający Docker daemon.
- **Tuning serwera testowego** (fsync=off, shared_buffers=1GB, jit=off,
  locki…) siedzi w `docker/test-db/test-fast.sql`: pierwszy skrypt init,
  `ALTER SYSTEM` → `postgresql.auto.conf`. Ten sam plik montuje CI
  (`docker-compose.test.yml`). Skrypty init lecą **tylko na pustym
  PGDATA** — kontener z `REUSE` nie zobaczy zmian w tym pliku, dopóki go
  nie usuniesz (`docker rm -f` po nazwie). Spec + pomiary:
  `docs/deweloper/spec-testcontainers-pg-szybciej-2026-11.md`.
- Testy nie potrzebują `plpython3u` (usunięty w migracji 0442), ale
  **budowa baseline od zera** tak (migracje 0001–0439) — dlatego
  `PG_BASELINE["REBUILD_IMAGE"]` zostaje na zamrożonym
  `iplweb/bpp_dbserver:psql-16.13` (repo `bpp-dbserver` zarchiwizowane).
- Plugin wstrzykuje `DJANGO_BPP_DB_PORT` i `DJANGO_BPP_REDIS_PORT`
  (i hosty/hasła) do `os.environ` **przed**
  załadowaniem Django settings, oraz `DJANGO_BPP_SKIP_DOTENV=1`, żeby
  `.env` nie nadpisał wstrzykniętych wartości.
- **Django ↔ PG przez Unix socket** (`postgres_connect = "auto"`): na
  Linuksie z natywnym Dockerem `DJANGO_BPP_DB_HOST` to katalog
  `/tmp/tcpg-*` z socketem PG (nie `localhost`), a `DJANGO_BPP_DB_PORT`
  to 5432 — omija `docker-proxy`, pełna suita ~12% szybsza. Na macOS
  i w trybie `REUSE` plugin zostaje przy porcie TCP. Kod, który składa
  URL bazy z hosta i portu, musi to uwzględniać (libpq: host z `/` na
  początku = katalog socketu).
- Wyłączenie (gdy sam odpaliłeś usługi przez docker-compose):
  `PYTEST_TESTCONTAINERS_DISABLE=1 uv run pytest` lub flag `--no-testcontainers`.
- Reuse kontenerów między runs (znacznie szybciej):
  `PYTEST_TESTCONTAINERS_REUSE=1`. Domyślnie kontenery są ulotne —
  plugin jawnie je zatrzymuje w `pytest_unconfigure` (+ `atexit`
  jako safety net), Ryuk to ostatnia linia obrony. Przy restarcie
  Docker Desktop albo `SIGKILL` na pytest cleanup może zawieść;
  wtedy `make clean-testcontainers` usuwa osierocone kontenery.
  **UWAGA (host współdzielony):** `make clean-testcontainers` usuwa
  **wszystkie** kontenery pasujące do wzorca — także **cudze,
  wciąż działające** (równoległy przebieg pytest z innego worktree,
  aktywne stacki `run-site`). Na maszynie, gdzie biegnie kilka rzeczy
  naraz, **nie odpalaj go w ciemno** — najpierw `docker ps` i usuń
  po nazwie/ID tylko własne osierocone kontenery. To ta sama zasada,
  co „celuj po PID / po ścieżce worktree, nie `pkill`": komenda
  zbiorcza jest wygodna, ale na współdzielonym hoście ubija cudzą
  pracę.
- **PUŁAPKA `REUSE`: fałszywe czerwone w testach danych referencyjnych.**
  Reużyty kontener zachowuje bazę między przebiegami, ale słowniki
  seedowane przez `post_migrate` (`seed_slowniki`, seed instytucji) NIE
  są przy kolejnym uruchomieniu odtwarzane — schema jest już zmigrowana,
  więc `post_migrate` nie leci. Tymczasem teardown `TransactionTestCase`
  (`_fixture_teardown` → `TRUNCATE`) potrafi je w trakcie przebiegu
  zmieść. Efekt: PIERWSZY przebieg na świeżym kontenerze przechodzi,
  a KOLEJNE na tym samym kontenerze sypią testami sprawdzającymi
  obecność słowników — np. `bpp/tests/test_seed_instytucji.py`,
  `cerif_export/tests/test_mapowania.py`. Wygląda jak regresja w kodzie,
  a jest stanem bazy.
  - **Zanim ogłosisz regresję — powtórz BEZ `REUSE`.** Jeśli wtedy
    przechodzi, to był stan kontenera, nie Twoja zmiana.
  - Kontenery są nazywane PER GAŁĄŹ
    (`bpp_iplweb-tc-{psql,redis}-<gałąź>-<hash>-master`), więc to NIE
    jest kolizja z cudzym worktree — to carry-over między Twoimi
    własnymi przebiegami. Reset: `docker rm -f` po tych dwóch nazwach
    (tylko swoich — patrz UWAGA wyżej).
- **PUŁAPKA `--timeout 90`: zimny start wygląda jak złamana asercja.**
  Pierwszy przebieg w świeżym worktree płaci jednorazowy koszt zimnego
  startu — kontener plus pierwsze renderowanie strony (zmierzone: 47 s
  setupu i 95 s na jednym `client.get("/")`). Test, który przekroczy
  `--timeout 90` z `pytest.ini`, ląduje w podsumowaniu jako zwykły
  `FAILED`, więc łatwo wziąć go za regresję w kodzie.
  - **Zanim ogłosisz regresję — zerknij na `--durations` i powtórz sam
    test.** Czas ocierający się o 90 s to timeout, nie asercja; kolejny
    przebieg schodzi do sekund.
  - Auto-retry tego NIE łapie i nie da się go dopisać bezkarnie.
    pytest-timeout podnosi `Failed`, a `--only-rerun` dopasowuje regex
    do stringa `"{TypeName}: {value}"`, czyli tutaj
    `"Failed: Timeout >90.0s"` — czego na liście w `pytest.ini` nie ma.
    Dopisanie wzorca włączyłoby reruny, ale pytest-timeout NIE uzbraja
    timera ponownie przy rerunie (sprawdzone: `sleep(3)` pod
    `--timeout 1` przechodzi w drugiej próbie), więc zawieszony test
    przestałby umierać po 90 s i wisiałby do timeoutu całego joba.
  - Reruny są tu celowo markerowe, nie globalne: `flaky(reruns=1)`
    dostają wyłącznie testy z fikstur `page`/`admin_page`/`zrodla_page`
    (`src/fixtures/conftest.py`). Testy jednostkowe nie są ponawiane
    z rozmysłem — ich niedeterminizm to bug do naprawy.
- CI (`docker-compose.test.yml`) ma `PYTEST_TESTCONTAINERS_DISABLE=1` —
  usługi dostarcza tam docker-compose. Dlatego pułapka zimnego startu
  dotyczy przebiegów lokalnych, nie CI.

### Baseline bazy (django-pg-baseline) — refresh po migracjach

Świeże bazy (testy + świeże instalacje) ładują `baseline-sql/baseline.sql`
(snapshot schematu + dane referencyjne), a potem stosują **tylko migracje PO
punkcie baseline**. Po dodaniu migracji zmieniającej schemat **odśwież baseline**:

```bash
make baseline-update     # IN-PLACE: load baseline + migrate + dump → MAŁY diff
                         # (delta nowych migracji). DOMYŚLNY sposób po migracji.
make rebuild-baseline    # OD ZERA: pełny reset, DUŻY diff (churn auth/* itd.).
                         # TYLKO gdy walidujesz schemat od zera / korupcja.
```

**ZAWSZE używaj targetów `make` — NIE gołego `manage.py`.** Target `make`
robi krok, którego komenda Django NIE robi: post-processing
`fix-baseline-search-path`, który zamienia w nagłówku dumpu pusty
`search_path` (`''`, utwardzenie pg_dump po CVE-2018-1058) na `'public'`.
Bez tego triggery denorm z klauzulą `WHEN` porównującą kolumny `hstore`
(`IS DISTINCT FROM` → operator `public.hstore = public.hstore`) nie widzą
operatora przy `CREATE TRIGGER`, a `django-pg-baseline` ładuje baseline pod
`ON_ERROR_STOP=1` w jednej transakcji → jeden błąd wywala CAŁY load →
`django_db_setup` pada → kontener testowej bazy nigdy nie wstaje
(`ContainerStartError`). `django-pg-baseline` NIE utrwala tej poprawki, więc
KAŻDA regeneracja gołym `manage.py baseline_update`/`baseline_rebuild`
odtwarza buga. Szczegóły mechanizmu: komentarz nad `rebuild-baseline`
w `Makefile` + commit `ef40b2b61`.

(Gołe komendy — TYLKO gdy wiesz, że sam dokładasz `fix-baseline-search-path`:
`DJANGO_BPP_SKIP_DOTENV=1 uv run python src/manage.py baseline_update`
/ `baseline_rebuild`.)

- Reguła: **prawie zawsze `baseline-update`** (delta); `rebuild-baseline` to
  ostateczność — łatwo wyprodukować gigantyczny, zaszumiony diff.
- Wymaga Dockera + extra: `uv sync --extra baseline-rebuild` (spina własny PG
  przez testcontainers, obraz `iplweb/bpp_dbserver`).
- Commituj **oba** pliki: `baseline-sql/baseline.sql` + `baseline-sql/baseline.meta.json`.
- **Nie** odświeżaj baseline w równoległych feature-branchach (konflikt nie do
  rozwiązania na jednym wielkim pliku) — rób to **raz, przy scalaniu**.
- `baseline-update` jest jednocześnie walidacją: stosuje wszystkie zaległe
  migracje na czystym kontenerze — jak któraś (np. `DROP EXTENSION`) padnie,
  zobaczysz to tu, zanim trafi do CI.

### Czytanie checków CI na PR-ach — co NAPRAWDĘ testuje

Check kończący się w <1 min ze statusem „success" jest zwykle SKIPNIĘTY,
nie przetestowany. Zanim napiszesz „zielono / działa", sprawdź, że oba realne
gejty (niżej) mają `conclusion: success`; dopóki któryś jest `in_progress`,
powiedz że CI jeszcze biegnie.

- **Dekoracyjne / pomocnicze (NIE walidują całego kodu):** `Docs`,
  `Lint changed files`, `Check baseline freshness`, CodeQL/GitGuardian.
  Szybkie, pomocnicze — nie są dowodem poprawności.
- `Docker - oficjalne obrazy` nie jest checkiem PR-a. Uruchamia się tylko
  ręcznie albo jako część `release-candidate.yml`; zielony wynik oznacza, że
  obrazy rzeczywiście zostały zbudowane i opublikowane.
- **REALNE gejty PR-a (czekaj na ZIELEŃ tych dwóch):**
  - **`Build test-runner image`** — buduje obraz testowy; tu wychodzą błędy
    assetów / grunt / esbuild (np. „Could not resolve <entry>"), Dockerfile,
    deps. Kilka minut.
  - **`Tests (sharded)` (3.1x, 0..N)** — właściwa suita pytest na ~12
    shardach (do ~10 min). PR jest zielony **dopiero gdy WSZYSTKIE shardy**
    przejdą — jeden in_progress = nie przeszło.
- `mergeStateStatus: UNSTABLE` = mergeowalny (brak konfliktów), ale CI nadal
  biegnie / jakiś check pending — to NIE znaczy „testy przeszły".

## Exception Handling

**NEVER write bare `except: pass` or `except Exception: pass`.**
Every except block MUST either log, re-raise, or return a meaningful error.

```python
# GOOD - catch specific, expected exceptions:
try:
    do_something()
except SpecificExpectedException as e:
    handle_expected_case(e)

# GOOD - if you must catch broad, show full traceback:
try:
    do_something()
except Exception:
    traceback.print_exc()
    raise

# GOOD - report to Rollbar for background tasks:
try:
    do_something()
except Exception:
    rollbar.report_exc_info()
    raise
```

Narrow exception type + comment explaining WHY is acceptable:
```python
try:
    os.remove(tmp_file)
except FileNotFoundError:
    pass  # File already cleaned up, not an error
```
