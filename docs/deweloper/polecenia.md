# Commands Reference

For detailed architecture, see [mapa-kodu.md](mapa-kodu.md).

## Development Commands

**The development server (appserver) runs through docker-compose** and automatically
restarts when code changes are detected. Never run `manage.py runserver` directly.

```bash
# Check if the server is running:
nc -zv localhost 8000

# View server logs:
docker-compose logs -f appserver

# Start infrastructure services (PostgreSQL, Redis):
docker compose up db redis -d
```

- `uv run python src/manage.py migrate` - Apply database migrations
- `uv run python src/manage.py shell` - Django shell
- `uv run bpp-manage.py` - Alternative management command entry point

## Playwright Testing Setup

**Admin credentials for Playwright tests:**
- Username: `admin`
- Password: `foobar123`
- Reset script: `bin/baza/ustaw-domyslne-haslo-admina.sh`

If login fails during Playwright tests, reset the admin password first:
```bash
bin/baza/ustaw-domyslne-haslo-admina.sh
```
Note: The script requires `expect` to be installed on the system.

## Frontend Build Commands

- `yarn install` - Install Node.js dependencies
- `grunt build` - Build frontend assets using Grunt
- `make assets` - Run both yarn install and grunt build and Django collectstatic

## Testing Commands

- `uv run pytest` - **PRIMARY COMMAND** - Run all tests (configured in pytest.ini)
- `uv run pytest src/app_name/` - Run tests for specific app
- `uv run pytest src/app_name/tests/test_file.py` - Run specific test file
- `uv run pytest src/app_name/tests/test_file.py::test_function_name` - Run specific test
- `uv run pytest -k "test_pattern"` - Run tests matching pattern
- `uv run pytest -v` - Verbose output
- `uv run pytest --ds=django_bpp.settings.local` - Specific Django settings (rarely needed)

**Alternative make commands (internally use `uv run pytest`):**
- `make tests-without-playwright` - Tests excluding Playwright with parallelization (fast).
  Poza CI `-n auto` liczy plugin [pytest-xdist-memory](https://github.com/iplweb/pytest-xdist-memory)
  z wolnego RAM-u: każdy przebieg mierzy szczyt pamięci workera (z procesami
  potomnymi i kontenerem PG) i zapisuje go w `.pytest-xdist-memory.json`
  (gitignored, osobno dla każdego `-m`); podsumowanie `xdist-memory` na końcu
  przebiegu pokazuje rachunek. Na Linuksie test leci pod `systemd-run ...
  MemoryMax` (`bin/ci/memory_guard.sh`), żeby przekroczenie zabiło pytest, a nie
  zamroziło maszynę; scope trafia do `pytest.slice` (ten sam, którego używa
  plugin [pytest-systemd-slice](https://github.com/mpasternak/pytest-systemd-slice),
  więc plugin nie przenosi przebiegu i limit zostaje w mocy); na macOS zamiast tego watchdog pluginu. Nadpisanie:
  `XDIST_N=6`; wyłączenie limitu: `XDIST_GUARD=`; wyłączenie pluginu:
  `XDIST_MEMORY=`.
- `make xdist-bench` - Benchmark liczby workerów na TEJ maszynie
  (`bin/testy/xdist_bench.py`): pełna suita bez Playwright kolejno z kilkoma `-n`
  (domyślnie z liczby rdzeni, np. 8,12,16,20,24,32 na 16C/32T), najlepsze
  zapisuje w `.pytest-xdist-bench.json` (gitignored; klucz: hostname + model
  CPU, osobno dla każdego `-m`). „Najlepsze" = najmniej workerów w granicy 3%
  od najszybszego (różnice poniżej to szum). Od tej pory `-n auto` =
  min(RAM wg pytest-xdist-memory, wynik benchmarku) — hook
  `pytest_xdist_auto_num_workers` w `conftest.py`, podsumowanie w sekcji
  `xdist-bench` na końcu przebiegu. Po co: powyżej liczby rdzeni fizycznych
  kolejne workery trafiają na wątki SMT już zajętych rdzeni i suita nie
  przyspiesza (Ryzen 9950X: 16, 22 i 24 workery = ~38 s), a zjadają RAM.
  Opcje: `XDIST_BENCH_CANDIDATES=12,16,20`, `XDIST_BENCH_REPEAT=2`;
  Playwright: `make xdist-bench-playwright`; podgląd: `make xdist-bench-show`.
  Reset: usuń plik. Jawne `-n N`/`XDIST_N=N` omija limit.
  Benchmark mierzy też pamięć: podczas każdego przebiegu co 0,5 s próbkuje
  szczyt RSS procesów pytest (kontroler + workery) oraz szczyt przyrostu
  zajętej pamięci systemu względem stanu sprzed przebiegu — ten obejmuje też
  kontenery testcontainers (Postgres per worker), więc to on służy do
  wymiarowania. `make xdist-bench-show` pokazuje szczyt RAM przy każdym `-n`
  i sekcję „Wymagania”: model `RAM ≈ stała + N MB na worker`, ile RAM-u
  trzeba przy najszybszym `-n` (z 2 GB zapasu) i ile workerów — z jakim
  czasem — zmieści 8/16/32/64/128 GB RAM. Mierz na spokojnej maszynie:
  przyrost pamięci systemu łapie też inne procesy uruchomione w tym czasie
  (np. równoległe sesje testów).
- `make tests-only-playwright` - Only Playwright tests with parallelization (slow).
  Nic nie instaluje — tylko sprawdza (`make playwright-check`), czy przeglądarki
  są na dysku; instalacja to jednorazowe `make playwright-install`. Poza CI `-n`
  liczy pytest-xdist-memory z osobnego profilu `-m playwright` (worker +
  Chromium + Daphne), z limitem CPU do rdzeni wydajnościowych; nadpisanie:
  `PLAYWRIGHT_WORKERS=4`.
- `make tests` - Full test suite
- `make full-tests` - Complete test suite

**Test execution notes:**
- Full test suite takes **UP TO 10 MINUTES** - never use timeout restrictions
- Tests use `--reuse-db` option by default for faster execution
- plugin [pytest-gc-steward](https://github.com/iplweb/pytest-gc-steward)
  (`pytest.ini`: `gc_steward_freeze`, `gc_steward_every = 25`) robi
  `gc.freeze()` + `gc.collect()` co 25 testów — response test clienta Django
  jest w cyklu referencji i bez tego na Pythonie 3.14.0–3.14.4 worker puchł
  do ~1,8 GB. Raport, co zbiera GC (typy / testy / moduły):
  `uv run pytest --gc-report gc.json <ścieżki>`. Wyłączenie: `-p no:gc_steward`.
- Tests automatically rerun on TimeoutError, ElementClickInterceptedException,
  ElementDoesNotExist, and TimeoutException
- Default Django settings: `django_bpp.settings.local` (configured in pytest.ini)
- Test fixtures available in `src/conftest.py` and subdirectories

## Celery Commands

- `uv run celery -A django_bpp.tasks` always, for example:
  `uv run celery -A django_bpp.tasks inspect registered`

## Code Quality Commands

- `ruff format .` - Format Python code
- `ruff check .` - Lint Python code and check import sorting
- `ruff check --fix .` - Auto-fix linting issues where possible

**Pre-commit:**
- `pre-commit` - Run pre-commit hooks (**NEVER add arguments like --all-files**)
- When pre-commit produces issues: analyze output issue-by-issue, fix each manually
  with the Edit tool. Do NOT run `ruff check --fix` or any automated batch fixes.

## Maintenance Commands

- `make clean` - Clean build artifacts and cache files
- `make distclean` - Deep clean including node_modules and staticroot
- `bumpver bump` - Bump version (configured in pyproject.toml)
- `make destroy-test-databases` - Remove all test databases
- `make js-tests` - Run JavaScript/QUnit tests
- `make docker` - Build all Docker containers
- `make bdist_wheel` - Build distribution wheel for production
- `make generate-500-page` - Generate static 500.html page (auto-generated, DO NOT EDIT)
  - `src/bpp/static/500.html` is auto-generated from `src/bpp/templates/50x.html`
  - To modify the error page, edit `src/bpp/templates/50x.html` and run
    `make generate-500-page`

## Cache stron publicznych dla anonimów

Gotowe strony HTML dla niezalogowanych (`bpp.views.cache_publiczny`) mają
dzienne liczniki w Redisie. Na serwerze klienta:

```bash
python src/manage.py cache_publiczny_statystyki          # ostatnie 7 dni
python src/manage.py cache_publiczny_statystyki --dni 30
```

Pierwsza tabela: per host ile żądań anonimów dostało gotową stronę (HIT),
a ile trzeba było wyrenderować (MISS). Druga: które modele unieważniały cały
cache i ile razy. Unieważnienie jest wspólne dla wszystkich uczelni na
serwerze, więc gdy któryś model kasuje cache setki razy dziennie, HIT% spada
wszystkim — to sygnał do zawężenia unieważniania. Na dev/test (DummyCache)
polecenie nie ma czego pokazać.

## Running a local script on a client's server

```bash
bin/bpp-remote-shell bpp.example.edu.pl my_script.py --some-arg value
```

Streams a local Python script over SSH into the Django shell of a remote
deployment (`docker compose exec -T appserver python src/manage.py shell`
in `~/bpp-deploy`). Script arguments land in `sys.argv`. Nothing is copied
to the server and no secrets leave it — useful for anything that needs the
client's settings, e.g. calling PBN with the institution's app token and a
user's PBN session (both encrypted with the server's key). Override the
deploy path / service with `BPP_REMOTE_DEPLOY_PATH` / `BPP_REMOTE_SERVICE`.

## Git Worktree Setup

```bash
git worktree add -b feature/my-feature ../bpp-feature dev
cd ../bpp-feature
```

Worktree działa out-of-the-box — testy używają `testcontainers_bpp`
(własne kontenery na losowych portach), więc nie potrzebują
`docker compose up db redis`. Jeśli chcesz uruchomić dev-server
w worktree, pamiętaj że porty 5432/6379/8000 są współdzielone z
innymi worktree — odpalaj dev-stack tylko w jednym na raz.

## Testowanie pull requestów

Do ręcznego przeklikania PR-a z GitHuba (cudzego albo własnego z innej
maszyny) nie przełączaj gałęzi w głównym checkoucie — użyj:

```bash
make pr PR=856                      # pobierz PR, przygotuj worktree, uruchom run-site
make pr PR=856 ARGS="--no-celery"   # dodatkowe flagi dla `run-site run`
make pr PR=856 DUMP=example         # na najnowszym backupie z ~/Backups/*example*/
make pr PR=856 DUMP=~/x.sql.gz      # ... albo na konkretnym pliku dumpa
make pr PR=856 DUMP=demo            # ... albo na gotowej bazie demo (Trylogia)
make pr PR=856 DUMP=none            # goła baza mimo ustawionego BPP_PR_DUMP
make pr PR=856 NO_RUN=1             # tylko przygotuj worktree, bez run-site
make pr-list                        # worktree PR-ów, backupy do DUMP=, otwarte PR-y
make pr-clean PR=856                # usuń worktree i gałąź pr-856 [FORCE=1]
```

Co robi `make pr` (`bin/pr-worktree.sh`):

1. `git fetch origin pull/<N>/head` — działa też dla PR-ów z forków.
2. Tworzy worktree `~/Programowanie/bpp-pr-<N>` na gałęzi `pr-<N>`
   (siostra głównego checkoutu, zgodnie z regułą o worktree). Gdy worktree
   już istnieje, resetuje go do najnowszego commita PR-a — czyli ponowne
   `make pr PR=<N>` dociąga poprawki autora. Odmawia, jeśli w worktree są
   lokalne zmiany.
3. Pokazuje tytuł PR-a (przez `gh`, jeśli jest), listę zmienionych plików
   względem `dev` i ostrzega, gdy PR zawiera migracje.
4. `node_modules` klonuje z głównego checkoutu (APFS `cp -c`, bez kosztu
   miejsca), o ile PR nie zmienia `package.json`/`yarn.lock`; inaczej
   `make assets` zrobi `yarn install`.
5. `uv sync --frozen` — każdy worktree ma własne `.venv` (wspólne `.venv`
   przez symlink psuje editable install głównego checkoutu).
6. `uv run run-site run --port <N>` — serwer na porcie równym numerowi
   PR-a (PR 1388 → http://localhost:1388/); gdy zajęty — ta sama liczba
   z „1” z przodu (8088 → 18088), a gdy i ten jest zajęty (albo numer
   PR-a < 1024) — port losowy. Jawne `ARGS="--port …"` ma
   pierwszeństwo. Bazy i Redis to świeże testcontainers na losowych
   portach, więc można to odpalić obok własnego dev-stacka, a baza po
   migracjach PR-a nie przecieka nigdzie dalej. `make assets` robi hook
   run-site.

**Dane do testowania.** Bez `DUMP` run-site stawia gołą bazę z baseline.
`DUMP=<host>` bierze najnowszy `db-backup-*` (`.tar.gz` z `pg_dump -Fd`,
`.pg_dump`, `.sql.gz`…) z katalogu `~/Backups/*<host>*/` — run-site sam
rozpakowuje te formaty i po odtworzeniu stosuje migracje (także te z PR-a),
więc przy okazji widać, czy przechodzą na prawdziwych danych. Żeby zawsze
startować z danymi, ustaw raz w `~/.zshrc` np. `export BPP_PR_DUMP=example`
(mały, w miarę świeży backup); `DUMP=none` wymusza wtedy gołą bazę.
Inny katalog backupów: `BPP_BACKUPS_DIR`.

Celowo **bez** `--reuse`: kontenery `--reuse` mają stałe nazwy, więc
schemat po migracjach jednego PR-a trafiłby do następnego.

Testy dotknięte przez PR odpalasz zwyczajnie w jego worktree, np.
`cd ~/Programowanie/bpp-pr-856 && uv run pytest src/integration_tests/...`.

## Changelog Management

- `towncrier create <name>.feature.rst` - Create feature changelog entry (in Polish)
- `towncrier create <name>.bugfix.rst` - Create bugfix changelog entry (in Polish)
- `towncrier create <name>.removal.rst` - Create removal changelog entry (in Polish)
- Changelog fragments are stored in `src/bpp/newsfragments/`
- Use Polish language for all changelog entries
