# Skrypty `bin/`

W korzeniu `bin/` leżą narzędzia, które deweloper uruchamia ręcznie na co
dzień. Reszta jest pogrupowana w podkatalogach według tego, do czego służy
i kto ją uruchamia.

| Katalog | Co zawiera | Kto uruchamia |
|---|---|---|
| `bin/` | `run-site-z-backupu.py`, `run-site-manage.py`, `pbn-zaloguj-lokalnie.py`, `pr-worktree.sh` (`make pr`), `review-branches.sh`, `demo-dump.py`, `show-settings.sh`, `bpp-remote-shell`, `make-doomsday-archive.sh`, `prepare-developer-machine/` | deweloper |
| `bin/ci/` | kontrole i generatory: `check-*.py`, `xss-sinki-baseline.json`, `bpp-version.py`, `ci-motyw-kompilator.sh`, `third-party-licenses.py`, `scan-deps.sh`, `memory_guard.sh` | CI, pre-commit, Makefile, Dockerfile — ręcznie rzadko |
| `bin/zrzuty/` | zrzuty ekranu do `docs/` i bazy wiedzy Freshdesk: `docs-screenshots.py` (uruchamia scenariusze), `docs-screenshots-wszystko.py`, `docs-screenshots-galeria.py`, `zrzuty-motywow.py` | deweloper, przy dokumentacji |
| `bin/zrzuty/scenariusze/` | scenariusze zrzutów, jeden plik na artykuł; nowy scenariusz: plik tutaj i wpis w `rejestr.py` | `docs-screenshots.py` (nie uruchamiać wprost) |
| `bin/zrzuty/narzedzia/` | wspólne moduły scenariuszy: oznaczenia, kadry, logowanie, formularze, dane demo | importują je scenariusze |
| `bin/zrzuty/dane/` | skrypty przygotowujące dane demo pod scenariusz zrzutów (`<scenariusz>.py`, uruchamiane przez `manage.py shell <`) | `docs-screenshots-wszystko.py` albo ręcznie |
| `bin/baza/` | lokalna baza PostgreSQL: odtwarzanie dumpa (`odtworz.sh`), czyszczenie, konto admina, sekwencje, ostatnie migracje SQL | deweloper |
| `bin/testy/` | pomiary suity testów: `xdist_bench.py`, czasy testów dla shardów CI, `coverage_for_ai.py` | Makefile (`make xdist-bench` itd.) |
| `bin/css/` | audyt trybu ciemnego (`tryb-ciemny-*.py`) | deweloper, przy zmianach SCSS |

Zasady:

- Nowy skrypt trafia do katalogu według tego, kto go uruchamia. Jeśli woła go
  automat (CI, pre-commit, Makefile), idzie do `bin/ci/` albo `bin/testy/`.
- Skrypt w podkatalogu liczy korzeń repo jako `Path(__file__).resolve().parents[2]`
  (w powłoce `"$(dirname "$0")/../.."`), nie `parent.parent`.
- Polecenia Pythona uruchamiamy przez `uv run`, nie gołym `python`.
- Skrypty jednorazowe (import danych dla jednego klienta, raport na jedno
  zgłoszenie) nie zostają w repo po wykonaniu zadania.
