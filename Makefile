# BPP Makefile
#
# Version Management Workflow:
# ---------------------------
# This project uses CalVer (Calendar Versioning) with the pattern: YYYYMM.BUILD[-TAG[TAGNUM]]
# Example versions: 202510.1274, 202510.1275-dev1, 202510.1275-dev2, 202510.1275
#
# Development Workflow:
#   1. After releasing v202510.1274, start development on next version:
#      make bump-dev
#      This creates: v202510.1275-dev1
#
#   2. During development, build and tag Docker images:
#      docker compose build
#      This tags images as: 202510.1275.dev1 and latest
#
#   3. Ready for release? Remove -dev tag:
#      make bump-release
#      This creates: v202510.1275 (final release version)
#
#   4. Or combine steps 3 and 1 in a single command:
#      make bump-and-start-dev
#      This releases current version and immediately starts next dev cycle
#
# Docker Version:
#   DOCKER_VERSION variable is automatically updated by bumpver
#   Used by both Makefile docker builds and docker-compose.yml
#   Set DOCKER_VERSION environment variable to override for docker-compose

BRANCH=`git branch | sed -n '/\* /s///p'`

.PHONY: help clean distclean csp csp-admin tests test-durations release tests-without-playwright tests-only-playwright docker destroy-test-databases cache-delete buildx-cache-stats buildx-cache-prune buildx-cache-prune-aggressive buildx-cache-prune-registry buildx-cache-export buildx-cache-import buildx-cache-list bump-dev bump-release bump-and-start-dev migrate new-worktree clean-worktree generate-500-page build build-force build-base build-umami build-app-services build-appserver-base build-appserver build-workerserver build-beatserver build-authserver build-denorm-queue build-testserver build-production build-production-force build-all check-not-pushing build-servers docker-images-on-ci check-clean-tree prepare-claude prepare-developer-machine prepare-developer-machine-linux prepare-developer-machine-macos playwright-install playwright-check

.DEFAULT_GOAL := help

##@ Pomoc

help: ## Wyświetl tę listę celów
	@awk 'BEGIN {FS = ":.*?## "; \
		printf "\nUżycie:\n  make \033[36m<cel>\033[0m\n"} \
		/^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } \
		/^[a-zA-Z_][a-zA-Z0-9_-]*:.*?## / { \
			printf "  \033[36m%-32s\033[0m %s\n", $$1, $$2 }' \
		$(MAKEFILE_LIST)

PYTHON=python3

# Platform detection for developer machine setup
OS := $(shell uname -s)
ifeq ($(OS),Darwin)
    YARN_CMD := yarn
else
    YARN_CMD := yarnpkg
endif

##@ Konfiguracja maszyny deweloperskiej

all:	prepare-developer-machine release ## UWAGA: pełna konfiguracja + release (uruchamia release!)

# Właściwa logika (detekcja systemu i dystrybucji, pakiety, uv, Playwright)
# siedzi w bin/prepare-developer-machine/.
PREPARE_DEVELOPER_MACHINE := bin/prepare-developer-machine/prepare.sh

prepare-developer-machine-macos: ## Zainstaluj zależności systemowe na macOS (brew + uv + uv sync + playwright + symlinki)
	$(PREPARE_DEVELOPER_MACHINE) macos

prepare-developer-machine-linux: ## Zainstaluj zależności systemowe na Linuksie (apt/dnf/pacman + uv + uv sync + playwright)
	$(PREPARE_DEVELOPER_MACHINE) linux

prepare-developer-machine: ## Zainstaluj zależności systemowe (auto-detekcja systemu i dystrybucji)
	$(PREPARE_DEVELOPER_MACHINE)

playwright-install: ## Pobierz przeglądarki Playwright dla testów E2E (na Debianie/Ubuntu z --with-deps, sudo)
	$(PREPARE_DEVELOPER_MACHINE) playwright

# Tani check (bez sudo/apt/sieci) przed testami Playwright. Instalacja to krok
# jednorazowy (`make prepare-developer-machine` / `make playwright-install`),
# wiec targety testowe tylko sprawdzaja, czy przegladarka jest na miejscu.
playwright-check: ## Sprawdź, czy przeglądarki Playwright są zainstalowane (nic nie instaluje)
	@$(PREPARE_DEVELOPER_MACHINE) playwright-check

prepare-claude: ## Pokaż instrukcję instalacji wtyczki claude-mem w Claude Code
	@echo "Setting up Claude Code with claude-mem plugin..."
	@echo ""
	@echo "NOTE: claude-mem stores memory data locally in ~/.claude/"
	@echo "      Memory data is machine-specific and cannot be shared."
	@echo ""
	@echo "To install claude-mem:"
	@echo "  1. Open Claude Code"
	@echo "  2. Run: /install-plugin thedotmack/claude-mem"
	@echo "  3. Restart Claude Code"
	@echo ""
	@echo "Current installation status:"
	@if [ -d "$$HOME/.claude/plugins/cache/thedotmack/claude-mem" ]; then \
		echo "  claude-mem: INSTALLED"; \
		ls -1 "$$HOME/.claude/plugins/cache/thedotmack/claude-mem" | head -1 | \
			xargs -I{} echo "  Version: {}"; \
	else \
		echo "  claude-mem: NOT INSTALLED"; \
	fi

##@ Czyszczenie

cleanup-pycs: ## Usuń __pycache__, *.pyc, *.log i pliki tymczasowe
	find . -name __pycache__ -type d -print0 | xargs -0 rm -rf
	find . -name \*~ -print0 | xargs -0 rm -f
	find . -name \*pyc -print0 | xargs -0 rm -f
	find . -name \*\\.log -print0 | xargs -0 rm -f
	rm -rf build __pycache__ *.log

clean-pycache: ## Usuń __pycache__, *.pyc oraz .eggs/.cache
	find . -name __pycache__ -type d -print0 | xargs -0 rm -rf
	find . -name \*pyc -print0 | xargs -0 rm -f
	rm -rf .eggs .cache

clean: clean-pycache ## Szersze czyszczenie: egg-info, logi, build, dist, staticroot/CACHE, .tox
	rm -f .grunt-build-stamp
	find . -type d -name \*egg-info -print0 | xargs -0 rm -rf
	find . -name \*~ -print0 | xargs -0 rm -f
	find . -name \*.prof -print0 | xargs -0 rm -f
	rm -rf prof/
	find . -name \*\\.log -print0 | xargs -0 rm -f
	find . -name \#\* -not -path './node_modules/*' -print0 | xargs -0 rm -rf
	rm -rf build dist/*django_bpp*whl dist/*bpp_iplweb*whl *.log dist
	rm -rf src/django_bpp/staticroot/CACHE
	rm -rf .tox
	rm -rf *xlsx pbn_json_data/

distclean: clean ## Pełne czyszczenie: + node_modules, staticroot, media, dist, skompilowane CSS
	rm -rf src/django_bpp/staticroot
	rm -rf *backup .pytest-cache
	rm -rf node_modules src/node_modules src/django_bpp/staticroot
	rm -rf .vagrant src/components/bower_components src/media
	rm -rf dist
	rm src/bpp/static/scss/*.css
	rm src/bpp/static/scss/*.map


#yarn:
#	export PUPPETEER_SKIP_CHROME_DOWNLOAD=true PUPPETEER_SKIP_CHROME_HEADLESS_SHELL_DOWNLOAD=true && yarn install  --no-progress --emoji false -s

##@ Frontend / Assety

grunt-build: ## Uruchom `grunt build` (SCSS → CSS, bundling JS)
	grunt build

# grunt build kompiluje WSZYSTKIE SCSS → CSS za jednym odpaleniem.
# Pattern rule $(CSS_TARGETS): $(SCSS_SOURCES) odpalałby grunt N razy
# (raz per out-of-date target). Zamiast tego: jeden stamp file zależy od
# wszystkich SCSS + node_modules; grunt dotyka stampu po zakończeniu.

SCSS_SOURCES := $(wildcard src/bpp/static/scss/*.scss) \
                $(wildcard src/*/static/*/scss/*.scss)

# Źródła JS bundlowane przez `grunt build` (esbuild: główny bundle + cytoscape
# eksploratora powiązań). Stamp musi zależeć też od nich, inaczej zmiana w JS
# (np. src/powiazania_autorow/.../js/powiazania/*.js) nie odpala przebudowy i
# serwowany jest stary bundle. `*.js` NIE schodzi do podkatalogu dist/, więc
# wygenerowane bundle nie stają się własną zależnością (brak pętli rebuildu).
JS_SOURCES := $(wildcard src/bpp/static/bpp/js/*.js) \
              $(wildcard src/powiazania_autorow/static/powiazania_autorow/js/*.js) \
              $(wildcard src/powiazania_autorow/static/powiazania_autorow/js/powiazania/*.js) \
              $(wildcard src/powiazania_autorow/static/powiazania_autorow/js/siec3d/*.js)

# Node modules dependency
NODE_MODULES := node_modules/.installed

# Translation files
PO_FILES := $(shell find src -name "*.po" -type f)
MO_FILES := $(PO_FILES:.po=.mo)

$(NODE_MODULES): package.json yarn.lock
	export PUPPETEER_SKIP_CHROME_DOWNLOAD=true PUPPETEER_SKIP_CHROME_HEADLESS_SHELL_DOWNLOAD=true && $(YARN_CMD) install  --no-progress --emoji false -s
	touch $(NODE_MODULES)

# Sentinel kompletnego builda assetow. Nazwa MUSI byc zgodna ze stala
# SENTINEL_BUILDA w Gruntfile.js — zadanie `stampBuild` na koncu `grunt build`
# odswieza go samo, zeby recznie odpalony `npx grunt build` tez sie liczyl.
CSS_STAMP := .grunt-build-stamp

$(CSS_STAMP): $(SCSS_SOURCES) $(JS_SOURCES) $(NODE_MODULES)
	grunt build
# Redundantne, odkad `grunt build` sam stempluje — zostawione jako
# zabezpieczenie, gdyby ktos wywalil `stampBuild` z Gruntfile'a.
	@touch $(CSS_STAMP)

$(MO_FILES): $(PO_FILES)
	uv run python src/manage.py compilemessages --locale=pl --locale=en --ignore=site-packages

assets: $(CSS_STAMP) $(MO_FILES) ## Zbuduj frontend (CSS + .mo); uruchamia `yarn install` jeśli trzeba

yarn: $(NODE_MODULES) ## Zainstaluj zależności Node.js (yarn install)

production-assets: distclean assets ## Pełny clean + build assetów pod produkcję
# usuń ze staticroot niepotrzebne pakiety (Poetry pyproject.toml exclude
# nie do końca to załatwia...)
	rm -rf src/django_bpp/staticroot/{qunit,sinon}
# axe-core (`shell:copyAxe`) to biblioteka testowa dla bramki axe
# (src/integration_tests/test_wcag_bramka_axe.py) — 580 KB, którego nic
# na produkcji nie ładuje. Ten sam wzorzec jak qunit/sinon wyżej.
	rm -rf src/django_bpp/staticroot/axe
	rm -rf src/django_bpp/staticroot/sitemap-*
	rm -rf src/django_bpp/staticroot/grappelli/tinymce/
	rm -rf src/django_bpp/staticroot/autocomplete_light/vendor/select2/tests/
	rm -rf src/django_bpp/staticroot/vendor/select2/tests/
	rm -rf src/django_bpp/staticroot/rest_framework/docs
	rm -rf src/django_bpp/staticroot/vendor/select2/docs
	rm -rf src/django_bpp/staticroot/scss/*.scss

compilemessages: $(MO_FILES) ## Skompiluj tłumaczenia Django (*.po → *.mo)

# bdist_wheel target removed - no longer using wheel distribution

#upload:
#	twine upload dist/*whl


js-tests: ## Jednostkowe testy JS (vitest): czysta logika modułów BPP
	$(YARN_CMD) install --frozen-lockfile
	npx vitest run

##@ CSP (Content-Security-Policy)

# Szczegóły: docs/deweloper/csp.md. Wymaga `make assets` (testy w Chromium).
CSP_TESTY = src/bpp/tests/test_check_csp_inline.py \
	src/django_bpp/tests/test_csp_ostra_polityka.py \
	src/integration_tests/xss/test_csp_bez_inline.py \
	$(wildcard src/integration_tests/test_csp_*.py)

csp: ## CSP: strażnik statyczny + testy ostrej polityki (anonim, zalogowany)
	python3 bin/ci/check-csp-inline.py --wszystkie
	python3 bin/ci/check-csp-inline.py --podsumowanie
	$(XDIST_GUARD) uv run pytest -n $(or $(CSP_N),4) $(CSP_TESTY)

csp-admin: ## CSP: skan /admin/ pod ostrą polityką w Chromium → csp-skan-admin.json
	BPP_CSP_SKAN_ADMIN=1 BPP_CSP_SKAN_WYNIK=$(CURDIR)/csp-skan-admin.json \
		$(XDIST_GUARD) uv run pytest -s src/integration_tests/test_csp_skan_admin.py

##@ Dokumentacja

# cel: live-docs
# Uruchom mkdocs serve (live-reload docs)
live-docs: ## Uruchom mkdocs serve na porcie 8080 (live-reload docs)
	# Zaleznosci docsow trzymamy poza glownym dev-extras (uzywane tylko
	# lokalnie i na Read the Docs) — instalujemy ad-hoc:
	uv pip install -r docs/requirements.txt
	uv run mkdocs serve --dev-addr 127.0.0.1:8080

##@ Microsoft Auth

enable-microsoft-auth: ## Włącz django_microsoft_auth (dla testów integracyjnych)
	echo MICROSOFT_AUTH_CLIENT_ID=foobar > ~/.env.local
	echo MICROSOFT_AUTH_CLIENT_SECRET=foobar >> ~/.env.local
	uv pip install django_microsoft_auth

disable-microsoft-auth: ## Wyłącz django_microsoft_auth
	rm -f ~/.env.local
	uv pip uninstall django_microsoft_auth

##@ Testy

# CI dzieli suite na shardy o ~rownym CZASIE wg `.test_durations`
# (bin/ci/podziel-testy.py); pytest-split sluzy juz tylko do ZAPISU czasow.
# Plik odswiezamy lokalnie: gdy STORE_DURATIONS=1, oba przebiegi ponizej dopisuja swoje
# czasy do `.test_durations`. pytest-split MERGE'uje (bez --clean-durations
# zaden przebieg nie kasuje testow drugiego), wiec `not playwright` +
# `playwright` skladaja sie na komplet. Domyslnie OFF — szybka iteracja
# (`make tests-without-playwright`) nie brudzi pliku. `make tests` i
# `make test-durations` wlaczaja zapis przez target-specific STORE_DURATIONS.
STORE_DURATIONS ?=
# Liczba workerow xdist dla suity Playwright — patrz komentarz przy
# `tests-only-playwright`. Poza CI: `auto`, ktore pytest-xdist-memory liczy
# z RAM-u (patrz XDIST_MEMORY nizej). Na CI: rdzenie wydajnosciowe -> nproc
# -> hw.ncpu -> 4.
_cpu_workers = $(shell sysctl -n hw.perflevel0.logicalcpu 2>/dev/null || nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)
PLAYWRIGHT_WORKERS ?= $(if $(CI),$(_cpu_workers),auto)
_store_durations = $(if $(STORE_DURATIONS),--store-durations --durations-path .test_durations,)
# Po zapisie zaokraglij+posortuj plik (maly, stabilny diff). `&&` —
# normalizujemy tylko po udanym przebiegu; przy STORE_DURATIONS pustym
# rozwija sie do `true` (no-op).
_normalize_durations = $(if $(STORE_DURATIONS),&& uv run python bin/testy/normalize_test_durations.py,)

# Liczba workerow xdist. Na maszynie interaktywnej ograniczeniem jest RAM,
# nie CPU (`-n auto` na 14 rdzeniach / 14 GB zamrozil laptopa), wiec poza CI
# `-n auto` liczy plugin pytest-xdist-memory: kazdy przebieg mierzy szczyt
# pamieci workera (razem z Chromium/Daphne i kontenerem PG) i zapisuje go
# w `.pytest-xdist-memory.json` osobno dla kazdego `-m`; kolejne `-n auto`
# bierze tyle workerow, ile miesci sie w aktualnie wolnym RAM-ie. Podsumowanie
# na koncu przebiegu pokazuje rachunek. Nadpisanie: `XDIST_N=6`.
XDIST_N ?= auto
# Twardy limit pamieci (systemd-run, tylko Linux, poza CI): przekroczenie
# zabija pytest zamiast wpedzac maszyne w swap. Pusty na macOS / CI.
# Wylaczenie: `XDIST_GUARD=`.
XDIST_GUARD ?= $(if $(CI),,$(shell bin/ci/memory_guard.sh 2>/dev/null))
# Opcje pytest-xdist-memory (poza CI). Bez cgroup-owego XDIST_GUARD (macOS)
# wlaczamy watchdog pluginu: slabsza gwarancja (reaguje co 2 s), ale
# przenosna. Kontener PG testcontainers wlicza sie do workera (pytest.ini).
XDIST_MEMORY ?= $(if $(CI),,--xdist-memory $(if $(XDIST_GUARD),,--xdist-memory-watchdog))

tests-without-playwright: ## Szybkie testy bez Playwright (xdist -n wg RAM, maxfail=50)
	$(XDIST_GUARD) uv run pytest -n $(XDIST_N) $(XDIST_MEMORY) -m "not playwright" --maxfail 50 $(_store_durations) $(_normalize_durations)

tests-without-playwright-with-microsoft-auth: ## tests-without-playwright z aktywnym Microsoft Auth
	$(XDIST_GUARD) uv run pytest -n $(XDIST_N) $(XDIST_MEMORY) -m "not playwright" --maxfail 50

tests-with-microsoft-auth: enable-microsoft-auth tests-without-playwright-with-microsoft-auth disable-microsoft-auth ## Włącz MS Auth, uruchom testy, wyłącz

# Walidacja endpointu CERIF względem openaire-cris-validator (euroCRIS).
#
# Celowo POZA domyślną suitą: wymaga DZIAŁAJĄCEGO endpointu pod adresem URL.
# Testy w src/cerif_export/tests/test_serializery.py walidują ładunek
# względem vendorowanych XSD i biegną offline — ten target jest krokiem
# dodatkowym, sprawdzającym całość protokołu tak, jak zrobi to zespół
# agregacji OpenAIRE przy rejestracji.
#
# Wcześniej target budował walidator mavenem przy KAŻDYM wywołaniu: upstream
# (EuroCRIS) nie publikuje binariów, więc trzeba było mieć u siebie JDK,
# Mavena, cache ~/.m2 i dwa klony — ~550 MB narzędzi, żeby wyprodukować
# 4,7 MB JAR-a, a `mvn clean` kasował gotowy artefakt przed każdym buildem.
# Teraz artefakt pobieramy z forka, który buduje go raz, na CI:
# https://github.com/iplweb/openaire-cris-validator
#
# Wymagania: JRE 17+ ALBO Docker. Mavena i JDK nie trzeba.
#
# Oba tory uruchamiają walidator z katalogiem roboczym ustawionym na cache,
# NIE na korzeń repo: walidator zapisuje pobrane odpowiedzi OAI-PMH do
# WZGLĘDNEGO katalogu data/ (CRISValidator:
# `new FileLoggingConnectionStreamFactory("data")`), więc uruchomiony stąd
# zasypałby repo setkami nieśledzonych plików. Tor javowy dostaje `cd`,
# dockerowy — montowanie tej samej ścieżki na /work/data.
#
# Użycie:  make cerif-validate URL=https://twoja-instancja/cerif-oai/
CERIF_VALIDATOR_VERSION ?= v2.1.1-iplweb.1
# Poza drzewem repo celowo: `make clean` robi `rm -rf .cache` (patrz
# clean-pycache), więc cache w .cache/ znikałby przy każdym sprzątaniu.
# W $(HOME) przeżywa clean i jest współdzielony między worktree — na tym
# hoście zwykle biega ich kilka naraz.
CERIF_VALIDATOR_CACHE ?= $(HOME)/.cache/bpp/cerif-validator
CERIF_VALIDATOR_IMAGE ?= iplweb/cerif-validator
# Przypięta suma pobieranego JAR-a. Pusta = weryfikacja spada na .sha256
# z release'u (słabsza, patrz komentarz przy regule pobierania).
# Przy podbiciu CERIF_VALIDATOR_VERSION trzeba podbić RÓWNIEŻ to — inaczej
# pobranie nowej wersji zostanie odrzucone jako niezgodne z sumą.
CERIF_VALIDATOR_SHA256 ?= e077bb69007b7b45020b652d0d8040a26b5879198adfa2bac74eabe01f13cc28

_cerif_asset = openaire-cris-validator-$(CERIF_VALIDATOR_VERSION)-jar-with-dependencies.jar
_cerif_jar = $(CERIF_VALIDATOR_CACHE)/$(_cerif_asset)
_cerif_url = https://github.com/iplweb/openaire-cris-validator/releases/download/$(CERIF_VALIDATOR_VERSION)/$(_cerif_asset)
# Tag obrazu = tag gita bez wiodącego "v" (Docker nie dopuszcza go w naszej
# konwencji nazewniczej); v2.1.1-iplweb.1 -> 2.1.1-iplweb.1
_cerif_image_tag = $(patsubst v%,%,$(CERIF_VALIDATOR_VERSION))

# Pobranie do pliku tymczasowego + mv, żeby przerwany transfer nie zostawił
# w cache'u obciętego JAR-a, który przy kolejnym wywołaniu wyglądałby na
# gotowy artefakt i wywalał się dopiero w JVM.
$(_cerif_jar):
	@mkdir -p "$(CERIF_VALIDATOR_CACHE)"
	@echo "Pobieram walidator euroCRIS $(CERIF_VALIDATOR_VERSION)..."
	@curl -fL --retry 3 --progress-bar --proto '=https' --tlsv1.2 \
	  -o "$@.tmp" "$(_cerif_url)" || { \
	  rm -f "$@.tmp"; \
	  echo ""; \
	  echo "Nie udało się pobrać walidatora z:"; \
	  echo "  $(_cerif_url)"; \
	  echo "Sprawdź, czy release $(CERIF_VALIDATOR_VERSION) istnieje:"; \
	  echo "  https://github.com/iplweb/openaire-cris-validator/releases"; \
	  exit 1; }
	@# Sumę pobieramy z tego samego release'u, więc NIE jest to kotwica
	@# zaufania — łapie obcięty transfer i przypadkowo podmieniony asset,
	@# nie skompromitowane wydanie. Realny gate to CERIF_VALIDATOR_SHA256
	@# (przypięty w gicie, przechodzi przez code review) — jeśli ustawiony,
	@# ma pierwszeństwo.
	@expected="$(CERIF_VALIDATOR_SHA256)"; \
	if [ -z "$$expected" ]; then \
	  expected=$$(curl -fsL --retry 3 --proto '=https' "$(_cerif_url).sha256" \
	              2>/dev/null | cut -d' ' -f1); \
	fi; \
	if [ -n "$$expected" ]; then \
	  actual=$$(shasum -a 256 "$@.tmp" 2>/dev/null | cut -d' ' -f1); \
	  if [ "$$actual" != "$$expected" ]; then \
	    rm -f "$@.tmp"; \
	    echo "Suma SHA-256 się nie zgadza — pobrany plik odrzucony."; \
	    echo "  oczekiwano: $$expected"; \
	    echo "  otrzymano:  $$actual"; \
	    exit 1; \
	  fi; \
	else \
	  echo "OSTRZEŻENIE: brak sumy SHA-256 do weryfikacji artefaktu."; \
	fi
	@mv "$@.tmp" "$@"

dspace-test-up: ## Jednorazowy DSpace (sam REST, port 18080) do ręcznych testów eksportu BPP → DSpace
	bin/dspace-test.sh up

dspace-test-status: ## Adres, login i UUID kolekcji testowego DSpace
	bin/dspace-test.sh status

dspace-test-down: ## Zatrzymaj testowy DSpace i usuń jego dane
	bin/dspace-test.sh down

cerif-validate: ## Waliduj endpoint CERIF (URL=...) walidatorem euroCRIS
	@test -n "$(URL)" || { \
	  echo "Podaj URL, np. make cerif-validate URL=https://host/cerif-oai/"; \
	  exit 1; }
	@# Sama obecność `java` w PATH nie wystarcza: JAR ma target 17, więc na
	@# JRE 8/11 (wciąż typowe) wywali się UnsupportedClassVersionError —
	@# komunikatem, którego nikt nie mapuje na "zainstaluj nowszą Javę".
	@# Za stara java jest traktowana jak jej brak i spada na Dockera.
	@java_ok=0; \
	if command -v java >/dev/null 2>&1; then \
	  v=$$(java -version 2>&1 | sed -n '1s/.*version "\([0-9]*\).*/\1/p'); \
	  if [ -n "$$v" ] && [ "$$v" -ge 17 ] 2>/dev/null; then \
	    java_ok=1; \
	  elif [ -n "$$v" ]; then \
	    echo "Znaleziono Javę $$v, walidator wymaga 17+ — próbuję Dockera."; \
	  else \
	    echo "java jest w PATH, ale nie działa (stub macOS?) — próbuję Dockera."; \
	  fi; \
	fi; \
	if [ "$$java_ok" = 1 ]; then \
	  $(MAKE) --no-print-directory "$(_cerif_jar)" && \
	  ( cd "$(CERIF_VALIDATOR_CACHE)" && java -jar "$(_cerif_jar)" "$(URL)" ); \
	elif command -v docker >/dev/null 2>&1; then \
	  echo "Używam obrazu $(CERIF_VALIDATOR_IMAGE):$(_cerif_image_tag)"; \
	  host=$$(printf '%s' "$(URL)" | sed -E 's#^[a-zA-Z]+://([^/:]+).*#\1#'); \
	  addhost=""; \
	  lc() { printf '%s' "$$1" | tr 'A-Z' 'a-z'; }; \
	  host_lc=$$(lc "$$host"); \
	  self_lc=$$(lc "$$(hostname)"); \
	  self_short_lc=$$(lc "$$(hostname -s)"); \
	  case "$$host_lc" in \
	    localhost|127.0.0.1|0.0.0.0|::1) \
	      addhost="--add-host=$$host:host-gateway"; \
	      echo "UWAGA: '$$host' w kontenerze wskazuje na sam kontener —"; \
	      echo "       mapuję na bramę hosta. Serwer MUSI słuchać na 0.0.0.0;"; \
	      echo "       przy bindzie tylko na 127.0.0.1 połączenie będzie odrzucone."; \
	      ;; \
	    "$$self_lc"|"$$self_short_lc") \
	      ip=$$(getent hosts "$$host" 2>/dev/null | awk '{print $$1; exit}'); \
	      [ -n "$$ip" ] || ip=$$(dscacheutil -q host -a name "$$host" 2>/dev/null \
	                             | awk '/^ip_address:/{print $$2; exit}'); \
	      [ -n "$$ip" ] || ip=$$(ping -c1 -t1 "$$host" 2>/dev/null \
	                             | sed -n '1s/.*(\([0-9.]*\)).*/\1/p'); \
	      case "$$ip" in \
	        ""|127.*) \
	          addhost="--add-host=$$host:host-gateway"; \
	          echo "UWAGA: '$$host' nie rozwiązuje się na adres widoczny z kontenera"; \
	          echo "       — mapuję na bramę hosta."; \
	          ;; \
	        *) \
	          addhost="--add-host=$$host:$$ip"; \
	          echo "Mapuję '$$host' -> $$ip w kontenerze."; \
	          ;; \
	      esac; \
	      ;; \
	  esac; \
	  mkdir -p "$(CERIF_VALIDATOR_CACHE)/data"; \
	  docker run --rm $$addhost \
	    -v "$(CERIF_VALIDATOR_CACHE)/data:/work/data" \
	    "$(CERIF_VALIDATOR_IMAGE):$(_cerif_image_tag)" "$(URL)"; \
	else \
	  echo "Potrzebny JRE 17+ albo Docker. Zainstaluj jedno z:"; \
	  echo "  brew install openjdk@17          # macOS"; \
	  echo "  brew install --cask docker       # macOS, wariant kontenerowy"; \
	  echo "  apt install openjdk-17-jre       # Debian/Ubuntu"; \
	  exit 1; \
	fi

# Chromium i Daphne konkuruja o zasoby przy `-n auto`, ktore bierze WSZYSTKIE
# rdzenie logiczne. Na Apple Silicon oznacza to doliczenie rdzeni
# energooszczednych (E-cores) — a te sa za wolne, zeby uciagnac wlasna
# instancje Chromium + Daphne, wiec dokladaja tylko rywalizacje o pamiec i I/O.
# Zmierzone na 12P+4E (154 testy): -n auto/16 ~94 s, -n 10 ~94 s, -n 8 ~89 s,
# -n 12 ~87 s. Stad domyslnie tyle workerow, ile rdzeni WYDAJNOSCIOWYCH.
# Na laptopie waskim gardlem jest RAM (worker + Chromium + Daphne to
# wielokrotnosc zwyklego workera), wiec poza CI -n liczy pytest-xdist-memory
# z osobnego profilu dla `-m playwright` (limit CPU: rdzenie wydajnosciowe),
# a przebieg leci pod XDIST_GUARD. Przed pierwszym pomiarem plugin zaklada
# 1900 MB na workera (zmierzone: 1380 MB + PG 465 MB).
# Nadpisanie: `make tests-only-playwright PLAYWRIGHT_WORKERS=8`.
tests-only-playwright: playwright-check ## Tylko testy Playwright (wolne; -n wg RAM-u)
	$(XDIST_GUARD) uv run pytest -n $(PLAYWRIGHT_WORKERS) $(XDIST_MEMORY) $(if $(XDIST_MEMORY),--xdist-memory-performance-cores --xdist-memory-default-worker 1900) -m "playwright" $(_store_durations) $(_normalize_durations)

# Benchmark liczby workerow xdist na tej maszynie (bin/testy/xdist_bench.py):
# kolejne przebiegi z roznym -n, najlepszy wynik laduje w
# `.pytest-xdist-bench.json` (gitignored) i od tej pory przycina `-n auto`
# (hook w conftest.py: min(RAM, bench)). Wolne -- pelna suita na kazde -n.
# Opcje: XDIST_BENCH_CANDIDATES=12,16,20  XDIST_BENCH_REPEAT=2
XDIST_BENCH_CANDIDATES ?=
XDIST_BENCH_REPEAT ?= 1
_xdist_bench_opts = $(if $(XDIST_BENCH_CANDIDATES),--candidates $(XDIST_BENCH_CANDIDATES),) --repeat $(XDIST_BENCH_REPEAT)

xdist-bench: ## Zmierz najlepsze -n dla testów bez Playwright i zapisz per maszyna
	uv run python bin/testy/xdist_bench.py --marker "not playwright" $(_xdist_bench_opts)

xdist-bench-playwright: playwright-check ## Zmierz najlepsze -n dla testów Playwright i zapisz per maszyna
	uv run python bin/testy/xdist_bench.py --marker "playwright" $(_xdist_bench_opts)

xdist-bench-show: ## Pokaż zapisane wyniki xdist-bench dla tej maszyny
	uv run python bin/testy/xdist_bench.py --show

uv-sync: ## uv sync --all-extras (synchronizacja zależności Pythona)
	uv sync --no-install-project --all-extras

# Target-specific STORE_DURATIONS=1 jest dziedziczone przez prerekwizyty
# (GNU Make), wiec pelny `make tests` odswieza `.test_durations` przy okazji
# (oba przebiegi dopisuja, pytest-split merge'uje). Standalone
# `make tests-without-playwright` pozostaje OFF — bez churnu w pliku.
tests: STORE_DURATIONS = 1
tests: clean-pycache uv-sync tests-without-playwright tests-only-playwright js-tests ## Pełny test suite (Playwright + JS) + odśwież .test_durations
	uv run python bin/testy/prune_test_durations.py

# Sam regen `.test_durations` bez js-tests — pelny przebieg pytest (oba
# markery) z zapisem czasow. Uzyj gdy chcesz tylko odswiezyc plik splitu
# CI (np. po dodaniu wolnych testow) bez reszty `make tests`.
# Na koniec oba targety wycinaja z pliku wpisy testow, ktorych juz nie ma
# (pytest-split merge'uje i sam ich nie usuwa) — bin/testy/prune_test_durations.py.
test-durations: STORE_DURATIONS = 1
test-durations: clean-pycache uv-sync tests-without-playwright tests-only-playwright ## Regeneruj .test_durations (split CI), bez js-tests
	uv run python bin/testy/prune_test_durations.py

# Wygeneruj raport pokrycia w formacie zoptymalizowanym pod AI/LLM:
# sortowany od najgorszego, z zakresami linii missing, bez śmieci
# (migrations, tests, __init__.py). Wyjście leci na stdout — agent pipuje
# do swojego kontekstu albo zapisuje (`make coverage-ai > /tmp/cov.txt`).
# Domyślnie pomija playwright (długie). Override: COVERAGE_PYTEST_ARGS='-m ""'.
COVERAGE_PYTEST_ARGS ?= -m "not playwright"
COVERAGE_THRESHOLD ?= 90
COVERAGE_LIMIT ?= 30

coverage-ai: ## Raport pokrycia dla AI (sortowane ascending, top N najgorszych)
	@rm -f .coverage .coverage.* coverage.json
	uv run pytest -n auto $(COVERAGE_PYTEST_ARGS) \
		--cov=src --cov-branch --cov-report=
	uv run coverage json -o coverage.json --quiet
	@echo ""
	@uv run python bin/testy/coverage_for_ai.py \
		--threshold $(COVERAGE_THRESHOLD) \
		--limit $(COVERAGE_LIMIT)

# Same as `tests` but forces a full DB rebuild from scratch instead of
# reusing the schema produced by the baseline + delta migrate. Use when
# you suspect schema corruption or need to validate migrations from zero.
tests-fresh: destroy-test-databases tests ## Jak `tests`, ale od zera (destroy-test-databases + tests)

# ---------------------------------------------------------------------------
# baseline.sql: naprawa search_path po dumpie (triggery hstore-w-WHEN)
# ---------------------------------------------------------------------------
# pg_dump utwardza naglowek zrzutu linia:
#     SELECT pg_catalog.set_config('search_path', '', false);
# czyli ustawia PUSTY search_path na cala sesje restore. To ochrona dodana po
# CVE-2018-1058 (zeby obiekt w cudzym schemacie nie przeslonil wbudowanego
# podczas restore). pg_dump kwalifikuje wszystkie obiekty schematem, wiec pusty
# search_path jest NORMALNIE nieszkodliwy.
#
# Przestaje byc nieszkodliwy w momencie, gdy CREATE TRIGGER ma klauzule WHEN
# porownujaca kolumne typu `hstore` operatorem IS DISTINCT FROM. Nasze triggery
# denorma robia dokladnie to (np. `WHEN (old.legacy_data IS DISTINCT FROM
# new.legacy_data)` na kolumnach hstore). IS DISTINCT FROM rozwija sie do
# operatora `hstore = hstore`, ktory zyje w schemacie `public` (rozszerzenie
# instalowane przez CREATE EXTENSION hstore WITH SCHEMA public). Klauzula WHEN
# jest parsowana i rozwiazywana na operatory JUZ przy CREATE TRIGGER (niezaleznie
# od check_function_bodies), wiec z pustym search_path operator jest niewidoczny
# i load pada:
#     ERROR: operator does not exist: public.hstore = public.hstore
# PostgreSQL 16 to (czasem) przepuszczal, 17/18 juz nie — a i klient psql potrafi
# to odrzucic na 16. django-pg-baseline laduje baseline.sql przez
# `psql -f ... -v ON_ERROR_STOP=1` w JEDNEJ transakcji, wiec JEDEN taki blad
# przerywa caly load -> kazdy django_db_setup pada -> kontener testowej bazy
# nigdy nie staje sie gotowy (ContainerStartError widoczny pod -n auto to
# wlasnie to, objawiajace sie jako ubity kontener PG).
#
# Upstreamowe komendy baseline_update / baseline_rebuild NIE przepisuja
# naglowka, wiec latamy to tutaj, zaraz po dumpie: przywracamy `public` do
# search_path na czas restore. To dokladnie to samo, co bpp-deploy robi przy
# ladowaniu (scripts/pg-collation-migrate-3-load.sh) — tyle ze tam filtrem
# strumieniowym, a my zapisujemy poprawke do commitowanego pliku, bo testowy
# loader (django-pg-baseline) nie ma takiego hooka. Bezpieczne: kazdy obiekt w
# dumpie jest kwalifikowany schematem, wiec `public` w search_path wplywa tylko
# na niekwalifikowane lookupy operatorow, jak `hstore =`. Edycja in-place jest
# przenosna (bez `sed -i`, ktore rozni sie GNU vs BSD): przez plik tymczasowy.
#
# UWAGA: to sie NIE utrwala w django-pg-baseline — kazdy kolejny
# baseline_update/rebuild znowu wyprodukuje pusty search_path, dlatego ten
# post-krok MUSI zostac w obu targetach ponizej.
define fix-baseline-search-path
	@if grep -q "set_config('search_path', '', false)" baseline-sql/baseline.sql; then \
		sed "s/set_config('search_path', '', false)/set_config('search_path', 'public', false)/" \
			baseline-sql/baseline.sql > baseline-sql/baseline.sql.tmp \
			&& mv baseline-sql/baseline.sql.tmp baseline-sql/baseline.sql; \
		echo ">> search_path naprawiony: '' -> 'public' (triggery hstore-w-WHEN sie wczytaja)"; \
	else \
		echo ">> UWAGA: nie znalazlem set_config('search_path','',false) w naglowku dumpu."; \
		echo ">>        Format pg_dump sie zmienil? Sprawdz baseline-sql/baseline.sql recznie"; \
		echo ">>        (patrz dlugi komentarz nad rebuild-baseline)."; \
	fi
endef

# Regenerate baseline-sql/baseline.sql by spinning up an isolated
# postgres (via testcontainers), running migrate, dumping, and writing
# baseline.meta.json. Commit the refreshed files to git.
rebuild-baseline: ## Regeneruj baseline.sql OD ZERA (pełny reset; duży diff)
	DJANGO_BPP_SKIP_DOTENV=1 uv run python src/manage.py baseline_rebuild
	$(fix-baseline-search-path)
	@echo ""
	@echo "Baseline regenerated. Files:"
	@ls -lh baseline-sql/baseline.sql baseline-sql/baseline.meta.json
	@echo ""
	@echo "Don't forget to commit:"
	@echo "    git add baseline-sql/baseline.sql baseline-sql/baseline.meta.json"

# Update baseline-sql/baseline.sql IN PLACE: load the existing baseline
# into an isolated postgres, apply pending migrations, dump back. Preserves
# auto-increment IDs and the existing dump representation, so the diff is
# just the delta of the new migrations -- no full auth/* table churn (column
# reordering, IDENTITY-vs-serial) that the from-scratch `rebuild-baseline`
# produces. This is the usual way to refresh the baseline after adding
# migrations; reach for `rebuild-baseline` only for a full reset.
baseline-update: ## Zaktualizuj baseline.sql IN-PLACE (load+migrate+dump; mały diff)
	DJANGO_BPP_SKIP_DOTENV=1 uv run python src/manage.py baseline_update
	$(fix-baseline-search-path)
	@echo ""
	@echo "Baseline updated in place. Files:"
	@ls -lh baseline-sql/baseline.sql baseline-sql/baseline.meta.json
	@echo ""
	@echo "Don't forget to commit:"
	@echo "    git add baseline-sql/baseline.sql baseline-sql/baseline.meta.json"

# Run tests against pre-existing docker-compose containers (no testcontainers).
tests-no-containers: ## Testy przeciwko istniejącym kontenerom docker-compose (bez testcontainers)
	$(XDIST_GUARD) uv run pytest --no-testcontainers -n $(XDIST_N) $(XDIST_MEMORY) -m "not playwright" --maxfail 50

# Stop reusable testcontainers (bpp-tc-pg, bpp-tc-redis).
tests-stop-containers: ## Zatrzymaj i usuń reużywalne testcontainers (bpp-tc-*)
	-docker stop bpp-tc-pg bpp-tc-redis 2>/dev/null
	-docker rm bpp-tc-pg bpp-tc-redis 2>/dev/null
	@echo "Testcontainers stopped and removed."

# Remove ALL orphaned testcontainers (including Ryuks from crashed pytest runs).
clean-testcontainers: ## Usuń wszystkie osierocone testcontainers (PG/Redis/Ryuk + reuse bpp-tc-*)
	@echo "Removing all containers labeled org.testcontainers=true ..."
	-@docker ps -aq --filter "label=org.testcontainers=true" | xargs -r docker rm -f
	-@docker rm -f bpp-tc-pg bpp-tc-redis 2>/dev/null || true
	@echo "Done."

# Run tests with ephemeral containers (destroyed after run).
tests-ephemeral: ## Testy w efemerycznych testcontainers (usuwane po teście)
	PYTEST_TESTCONTAINERS_REUSE=0 $(XDIST_GUARD) uv run pytest -n $(XDIST_N) $(XDIST_MEMORY) -m "not playwright" --maxfail 50

tests-in-docker: ## Testy w pełni w Dockerze (docker-compose.test.yml)
	docker compose -f docker-compose.test.yml build test-runner
	docker compose -f docker-compose.test.yml up -d db redis
	docker compose -f docker-compose.test.yml run --rm test-runner \
		uv run pytest -n auto -m "not playwright" --maxfail 50
	docker compose -f docker-compose.test.yml down

tests-in-docker-interactive: ## tests-in-docker z interaktywnym bashem w kontenerze
	docker compose -f docker-compose.test.yml build test-runner
	docker compose -f docker-compose.test.yml up -d db redis
	docker compose -f docker-compose.test.yml run --rm test-runner bash

tests-in-docker-down: ## Zatrzymaj i usuń środowisko tests-in-docker (wraz z volume)
	docker compose -f docker-compose.test.yml down -v

destroy-test-databases: ## Drop wszystkich baz testowych (local Postgres)
	-./bin/baza/drop-test-databases.sh

full-tests: destroy-test-databases tests-with-microsoft-auth destroy-test-databases tests-without-playwright tests-only-playwright js-tests ## Ekstremalnie pełny test suite (drop DB + MS Auth + Playwright + JS)


##@ PBN — integracja

integration-start-from-match: ## PBN integrator od etapu 15 (matching)
	python src/manage.py pbn_integrator --enable-all --start-from-stage=15

integration-start-from-download: ## PBN integrator od etapu 12 (pobieranie)
	python src/manage.py pbn_integrator --enable-all --start-from-stage=12

integration-start-from-match-single-thread: ## integration-start-from-match bez multiprocessingu
	python src/manage.py pbn_integrator --enable-all --start-from-stage=15 --disable-multiprocessing

restart-pbn-from-download: remove-pbn-integracja-publikacji-dane integration-start-from-download ## Wymaż dane integracji i zacznij od pobierania

##@ Wersjonowanie i release

upgrade-version: ## git-flow release + bumpver + towncrier (podbij wersję i zamknij release branch)
	$(eval CUR_VERSION=v$(shell ./bin/ci/bpp-version.py))
	$(eval NEW_VERSION=$(shell bumpver test $(CUR_VERSION) 'vYYYY0M.BUILD[-TAGNUM]' |head -1|cut -d: -f2))
	git flow release start $(NEW_VERSION)
	uv run bumpver update --commit
	-uv run towncrier build --draft > /tmp/towncrier.txt
	-uv run towncrier build --yes
	-git add uv.lock
	-git commit -F /tmp/towncrier.txt
	@afplay /System/Library/Sounds/Funk.aiff
	GIT_MERGE_AUTOEDIT=no git flow release finish "$(NEW_VERSION)" -p -m "Release $(NEW_VERSION)"

uv-lock: ## uv lock + commit uv.lock
	uv lock
	-git commit -m "Update lockfile" uv.lock

# Defense-in-depth do Dependabot cooldown (.github/dependabot.yml). Gdy
# manualnie odpalasz `uv lock` (np. po dodaniu nowej dep) - ten target
# wymusza wykluczenie pakietow opublikowanych w ostatnich 3 dniach.
# Chroni przed atakami typu LiteLLM (zlosliwa wersja przez ~2.5h zanim
# PyPI quarantine zadziala). Praktyka #2 z pypi-security-best-practices.
#
# Wyjatki (--exclude-newer-package <pkg>=<future date>): pakiety in-house
# *-iplweb publikowane przez ten sam team co BPP. Cooldown na nie nie ma
# sensu (jakby konto bylo skompromitowane, atakujacy uderzylby tez tutaj),
# a swieze releasy sa czesto load-bearing.
#
# Override cutoff przez env var: make uv-lock-cooldown CUTOFF=2026-04-20T00:00:00Z
uv-lock-cooldown: ## uv lock z 3-dniowym cooldownem (defense-in-depth)
	@CUTOFF=$${CUTOFF:-$$(date -u -v-3d +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '3 days ago' +%Y-%m-%dT%H:%M:%SZ)}; \
	FAR=2099-01-01T00:00:00Z; \
	echo "Excluding packages newer than $$CUTOFF (in-house *-iplweb exempt)"; \
	uv lock --exclude-newer "$$CUTOFF" \
		--exclude-newer-package "django-denorm-iplweb=$$FAR" \
		--exclude-newer-package "django-password-policies-iplweb=$$FAR" \
		--exclude-newer-package "MOAI-iplweb=$$FAR" \
		--exclude-newer-package "django_redis_iplweb=$$FAR" \
		--exclude-newer-package "pymed-iplweb=$$FAR" \
		--exclude-newer-package "django-dbtemplates-iplweb=$$FAR"

##@ GitHub Actions

gh-run-watch: ## `gh run watch` — obserwuj najnowszy run CI
	gh run watch

gh-run-watch-docker-images: ## Obserwuj najnowszy run workflow "Docker - oficjalne obrazy"
	gh run watch $$(gh run list --workflow="Docker - oficjalne obrazy" --limit=1 --json databaseId --jq '.[0].databaseId')

gh-run-watch-docker-images-alt: ## Alternatywna wersja gh-run-watch-docker-images (pipe)
	gh run list --workflow="Docker - oficjalne obrazy" --limit=1 --json databaseId --jq '.[0].databaseId' | xargs gh run watch

docker-images-on-ci: ## Wyślij build "Docker - oficjalne obrazy" na CI i obserwuj go
	@BRANCH=$$(git rev-parse --abbrev-ref HEAD); \
	UPSTREAM=$$(git rev-parse --abbrev-ref --symbolic-full-name "@{u}" 2>/dev/null || true); \
	if [ -z "$$UPSTREAM" ]; then \
		echo "BŁĄD: Gałąź $$BRANCH nie ma upstreamu. Wypchnij ją najpierw na remote."; \
		exit 1; \
	fi; \
	if [ -n "$$(git status --porcelain)" ]; then \
		echo "BŁĄD: Working tree zawiera niezcommitowane zmiany. Zcommituj lub stashuj je przed wysłaniem buildu na CI."; \
		exit 1; \
	fi; \
	if [ "$$(git rev-parse HEAD)" != "$$(git rev-parse "$$UPSTREAM")" ]; then \
		echo "BŁĄD: Lokalna gałąź $$BRANCH nie jest zsynchronizowana z $$UPSTREAM."; \
		echo "      Wypchnij zmiany przed wysłaniem buildu na CI."; \
		exit 1; \
	fi; \
	echo "Wysyłam build Docker - oficjalne obrazy na CI dla gałęzi: $$BRANCH"; \
	gh workflow run build-docker-images.yml --ref "$$BRANCH"; \
	echo "Czekam na pojawienie się runu..."; \
	sleep 3; \
	RUN_ID=$$(gh run list --workflow="Docker - oficjalne obrazy" --branch="$$BRANCH" --limit=1 --json databaseId --jq '.[0].databaseId'); \
	if [ -z "$$RUN_ID" ]; then \
		echo "BŁĄD: Nie udało się znaleźć nowego runu workflow."; \
		exit 1; \
	fi; \
	echo "Obserwuję run ID: $$RUN_ID"; \
	gh run watch "$$RUN_ID"

##@ Wersjonowanie i release

sleep-3: ## `sleep 3` (helper używany w pipeline release)
	sleep 3

##@ Django — zarządzanie

generate-500-page: ## Wygeneruj statyczną stronę 500.html z szablonu 50x.html
	uv run python src/manage.py generate_500_page

.PHONY: pomoc-ai
pomoc-ai: ## Odśwież indeks dokumentacji dla pytań do AI (po zmianie docs/)
	python3 bin/zbuduj-indeks-pomocy.py

.PHONY: third-party-licenses
third-party-licenses: $(NODE_MODULES) ## Wygeneruj THIRD_PARTY_LICENSES.txt i stronę licencji w docs/
	uv sync --frozen --extra ldap --extra office365 --inexact
	uv run --no-sync python bin/ci/third-party-licenses.py \
		--docs docs/o-projekcie/licencje-zewnetrzne.md

##@ Wersjonowanie i release

scan-deps: ## Skan zaleznosci (SBOM + OSV/Grype/Trivy) - blokuje przy HIGH/CRITICAL
	./bin/ci/scan-deps.sh

new-release: scan-deps uv-lock upgrade-version sleep-3 gh-run-watch-docker-images ## Pełny pipeline release'u (skan deps + uv-lock + bumpver + watch CI)

check-clean-tree: ## Zawołaj błąd, jeśli working tree brudne (pre-release guard)
	@if [ -n "$$(git status --porcelain)" ]; then \
		echo "Error: Working tree is dirty. Commit or stash changes before releasing."; \
		exit 1; \
	fi

release: check-clean-tree full-tests new-release ## Pełny release (tree clean + full-tests + new-release)

.PHONY: release-candidate release-promote
release-candidate: ## Faza 1: utnij kandydata (RC → :staging) i obserwuj run [SKIP_TESTS=1 SKIP_SCAN=1 WEB=1]
	@BRANCH=$$(git rev-parse --abbrev-ref HEAD 2>/dev/null); \
	if [ "$$BRANCH" != "dev" ]; then \
		echo "BŁĄD: RC tnie kandydata z 'dev' (--ref dev), a lokalnie jesteś na '$$BRANCH'."; \
		echo "      Przełącz się:  git switch dev && git pull  — potem ponów."; \
		exit 1; \
	fi; \
	if [ -z "$$SKIP_SCAN" ]; then \
		echo "==> Lokalny gate CVE (./bin/ci/scan-deps.sh) — HIGH/CRITICAL zatrzyma RC przed CI..."; \
		./bin/ci/scan-deps.sh || { echo "BŁĄD: lokalny skan CVE znalazł HIGH/CRITICAL — przerywam przed RC (SKIP_SCAN=1 by pominąć awaryjnie)."; exit 1; }; \
	else \
		echo "==> SKIP_SCAN=1 — pomijam lokalny skan CVE (awaryjnie)."; \
	fi; \
	FLAGS=""; \
	if [ -n "$$SKIP_TESTS" ]; then FLAGS="$$FLAGS -f skip_tests=true"; fi; \
	if [ -n "$$SKIP_SCAN" ]; then FLAGS="$$FLAGS -f skip_scan=true"; fi; \
	DISPATCHED_AT=$$(date -u +%Y-%m-%dT%H:%M:%SZ); \
	echo "Odpalam release-candidate.yml (--ref dev)$$FLAGS ..."; \
	if ! gh workflow run release-candidate.yml --ref dev $$FLAGS; then \
		echo "BŁĄD: Nie udało się uruchomić workflow. Nie szukam runu."; \
		exit 1; \
	fi; \
	echo "Czekam na run utworzony po $$DISPATCHED_AT..."; \
	RUN_ID=""; \
	RUN_JQ="[.[] | select(.createdAt >= \"$$DISPATCHED_AT\")]"; \
	ATTEMPT=0; \
	while [ "$$ATTEMPT" -lt 30 ] && [ -z "$$RUN_ID" ]; do \
		if ! RUN_ID=$$(gh run list \
			--workflow=release-candidate.yml \
			--branch=dev \
			--event=workflow_dispatch \
			--limit=20 \
			--json databaseId,createdAt \
			--jq "$$RUN_JQ | first | .databaseId // empty"); then \
			echo "BŁĄD: Nie udało się pobrać listy runów workflow."; \
			exit 1; \
		fi; \
		if [ -z "$$RUN_ID" ]; then sleep 2; fi; \
		ATTEMPT=$$((ATTEMPT + 1)); \
	done; \
	if [ -z "$$RUN_ID" ]; then \
		echo "BŁĄD: Przez 60 s nie pojawił się run utworzony przez ten dispatch."; \
		exit 1; \
	fi; \
	echo "Obserwuję run ID: $$RUN_ID"; \
	if [ -n "$$WEB" ]; then gh run view "$$RUN_ID" --web; fi; \
	gh run watch "$$RUN_ID"

release-promote: ## Faza 2: promuj kandydata do produkcji (:latest, bez rebuildu) i obserwuj run [VERSION=vXXX WEB=1]
	@FLAGS=""; \
	if [ -n "$$VERSION" ]; then FLAGS="-f version=$$VERSION"; fi; \
	echo "Odpalam promote.yml$$FLAGS ..."; \
	gh workflow run promote.yml $$FLAGS; \
	echo "Czekam na pojawienie się runu..."; \
	sleep 3; \
	RUN_ID=$$(gh run list --workflow=promote.yml --limit=1 --json databaseId --jq '.[0].databaseId'); \
	if [ -z "$$RUN_ID" ]; then \
		echo "BŁĄD: Nie udało się znaleźć nowego runu workflow."; \
		exit 1; \
	fi; \
	echo "Obserwuję run ID: $$RUN_ID"; \
	if [ -n "$$WEB" ]; then gh run view "$$RUN_ID" --web; fi; \
	gh run watch "$$RUN_ID"

set-version-from-vcs: ## Ustaw wersję bumpver na podstawie git describe
	$(eval CUR_VERSION_VCS=$(shell git describe | sed s/\-/\./ | sed s/\-/\+/))
	bumpver update --no-commit --set-version=$(CUR_VERSION_VCS)

# Version management targets for development workflow
bump-dev: ## Podbij wersję do kolejnego -devN (tag=dev)
	@echo "Bumping to next development version..."
	uv run bumpver update --tag dev --tag-num
	@echo "New development version created. Build with: docker compose build"

bump-release: ## Zdejmij -dev z wersji (tag=final)
	@echo "Creating release version (removing -dev tag)..."
	uv run bumpver update --tag final
	@echo "Release version created. You may want to run: make bump-dev"

bump-and-start-dev: ## Release bieżącej + od razu nowy cykl dev
	@echo "Releasing current version and starting next development cycle..."
	uv run bumpver update --tag final
	@echo "Released. Now bumping to next dev version..."
	uv run bumpver update --tag dev --tag-num
	@echo "Ready for development. Build with: docker compose build"

.PHONY: check-git-clean
check-git-clean: ## Wyrzuć błąd jeśli `git diff` pokazuje zmiany
	git diff --quiet

test-package-from-vcs: check-git-clean uv-sync set-version-from-vcs ## Przetestuj uv build z wersją z VCS (reset --hard po!)
	uv build
	ls -lash dist
	git reset --hard

##@ Testowanie pull requestów z GitHuba

# Każdy PR dostaje własny worktree ~/Programowanie/bpp-pr-<N> (siostra
# głównego checkoutu) z własnym .venv i node_modules, a run-site stawia mu
# świeżą bazę na losowych portach — testowanie PR-a nie rusza bieżącej
# gałęzi, niezacommitowanej pracy ani bazy innych PR-ów. Ponowne
# `make pr PR=<N>` dociąga nowe commity autora. Logika: bin/pr-worktree.sh,
# opis: docs/deweloper/polecenia.md (sekcja „Testowanie pull requestów").
.PHONY: pr pr-list pr-clean

pr: ## Pobierz PR do worktree bpp-pr-N i uruchom run-site [PR=856 DUMP=host|plik|demo|none NO_RUN=1 ARGS=...]
	@test -n "$(PR)" || { echo "Użycie: make pr PR=<numer> [DUMP=host|plik|none] [NO_RUN=1] [ARGS=...]"; exit 2; }
	bin/pr-worktree.sh start $(PR) $(if $(NO_RUN),--no-run) $(if $(DUMP),--dump "$(DUMP)") -- $(ARGS)

pr-list: ## Pokaż worktree PR-ów (+ działające run-site), backupy do DUMP= i otwarte PR-y
	@bin/pr-worktree.sh list

pr-clean: ## Usuń worktree bpp-pr-N i gałąź pr-N [PR=856 FORCE=1]
	@test -n "$(PR)" || { echo "Użycie: make pr-clean PR=<numer> [FORCE=1]"; exit 2; }
	bin/pr-worktree.sh clean $(PR) $(if $(FORCE),--force)

##@ Dane demo

demo: ## Uruchom run-site na gotowej bazie demo (Trylogia) z GitHub Release [ARGS=...]
	uv run python bin/demo-dump.py uruchom $(ARGS)

demo-dump-opublikuj: ## Zbuduj bazę demo z bieżącego commita i wyślij do GitHub Release
	uv run python bin/demo-dump.py opublikuj

.PHONY: demo demo-dump-opublikuj

##@ Różne

loc: clean ## Pokaż statystyki liczby linii (pygount)
	pygount -N ... -F "...,staticroot,migrations,fixtures" src --format=summary


DOCKER_VERSION=202612.1439

# Cache configuration for docker buildx bake
# - local: use local cache (default for local builds)
# - registry: use Docker Hub registry cache (for CI/CD)
#
# Usage:
#   make build                                    # lokalny obraz dev (compose)
#   make build-production                         # obrazy produkcyjne
#   make build-all                                # jedno i drugie
#   DOCKER_CACHE_TYPE=registry make build-production   # z cache w rejestrze
#   PUSH_TO_REGISTRY=true make build-production        # build i push do rejestru
DOCKER_CACHE_TYPE ?= local

# Platform detection: use ARM64 on Apple Silicon, AMD64 otherwise
ARCH := $(shell uname -m)
ifeq ($(ARCH),arm64)
DOCKER_PLATFORM ?= linux/arm64
else
DOCKER_PLATFORM ?= linux/amd64
endif

# Build arguments for docker buildx bake
# Use --file to explicitly use only docker-bake.hcl (avoids merge with docker-compose.yml)
# Variables are passed via environment, platform via --set
# --allow grants filesystem access to cache directory (avoids interactive prompt)
BAKE_ARGS = --file docker-bake.hcl --set '*.platform=$(DOCKER_PLATFORM)' --allow=fs.read=/tmp --allow=fs.write=/tmp

# Export variables for bake (HCL variables read from environment)
export DOCKER_VERSION
export CACHE_TYPE := $(DOCKER_CACHE_TYPE)
# Use environment GIT_SHA if provided (e.g., from CI), otherwise compute from git
GIT_SHA ?= $(shell git rev-parse --short HEAD)
export GIT_SHA

ifeq ($(PUSH_TO_REGISTRY),true)
export PUSH := true
endif

##@ Docker build (buildx bake)

# Podział celów build wynika z prostego rachunku: lokalnie uruchamiamy DOKŁADNIE
# JEDEN budowany obraz. `docker-compose.yml` stawia wszystkie pięć serwisów
# aplikacyjnych (appserver/celerybeat/workerserver/workerserver-status/
# denorm-queue) na `bpp_testserver:dev`. Pozostałe obrazy, które umie zbudować
# bake — base + appserver + workerserver + beatserver + authserver +
# denorm-queue — nie są przez compose referowane ani razu; to artefakty pod
# Docker Hub. Reszta stacka (dbserver, redis, html2docx, monitoring) jest
# pullowana, nie budowana.
#
# Dlatego `make build` = obraz dev i tylko on. Publikowaniem zajmuje się
# `make build-branch` (Docker Build Cloud) albo CI; do lokalnego sprawdzenia,
# czy obrazy produkcyjne wciąż się budują, jest `build-production`, a stary
# sens `make build` (wszystko naraz) siedzi pod `build-all`.
#
# Historia, dla potomnych: przez długi czas `bpp_testserver:dev` w ogóle nie
# miał targetu w docker-bake.hcl. `make build` kończył się wtedy na zielono,
# nie tknąwszy ani jednego obrazu, który developer faktycznie uruchamia —
# odświeżał wyłącznie te, których lokalnie nie odpala nikt. Obraz starzał się
# w nieskończoność, a compose bind-mountuje świeże `./src` na jego stary
# `/opt/venv`, więc świeży kod spotykał wczorajsze zależności (objaw:
# ModuleNotFoundError na pakiecie dodanym do pyproject.toml po zbudowaniu
# obrazu). Cel `build`, który nie buduje tego, co uruchamiasz, jest gorszy niż
# brak celu — nie zgłasza się, tylko cicho kłamie.

# Push do rejestru dotyczy WYŁĄCZNIE obrazów produkcyjnych. `bpp_testserver:dev`
# nie ma tagu w rejestrze (docker-bake.hcl wymusza output=type=docker), więc
# `PUSH_TO_REGISTRY=true make build` nie pushnąłby niczego — cicho zbudowałby
# obraz lokalny i wyszedł z zerem. Wolimy się wywalić z instrukcją.
check-not-pushing:
	@if [ "$(PUSH_TO_REGISTRY)" = "true" ]; then \
	    echo >&2 "BŁĄD: PUSH_TO_REGISTRY=true nie ma sensu dla tego celu —"; \
	    echo >&2 "      buduje wyłącznie lokalny obraz bpp_testserver:dev,"; \
	    echo >&2 "      który nigdy nie trafia do rejestru."; \
	    echo >&2 "Użyj: PUSH_TO_REGISTRY=true make build-production"; \
	    exit 1; \
	fi

# Domyślny cel developerski: obraz, którym compose uruchamia stack lokalnie.
build: check-not-pushing ## Zbuduj lokalny obraz dev (bpp_testserver:dev) — ten, którego używa docker-compose.yml
	docker buildx bake $(BAKE_ARGS) testserver

build-force: check-not-pushing ## Rebuild lokalnego obrazu dev, ignorując cache
	docker buildx bake $(BAKE_ARGS) testserver --no-cache

# Nazwa jawna — do użycia tam, gdzie „build" jest zbyt ogólne (dokumentacja,
# komentarze w Dockerfile/compose).
build-testserver: build ## Alias do `build` (jawna nazwa obrazu)

# Obrazy produkcyjne: base + pięć serwisowych (grupa `default` w bake).
# Lokalnie NIE są uruchamiane przez docker-compose.yml — to materiał na Docker
# Hub. Sensowne zastosowania: sanity-check, że wciąż się budują, oraz
# `PUSH_TO_REGISTRY=true make build-production`.
build-production: ## Zbuduj obrazy produkcyjne (base + 5 serwisów) — lokalnie NIE uruchamiane
	docker buildx bake $(BAKE_ARGS)

build-production-force: ## Rebuild obrazów produkcyjnych, ignorując cache
	docker buildx bake $(BAKE_ARGS) --no-cache

# Stary sens `make build` — zachowany, żeby nikomu nie zniknął odruch z palców.
build-all: build build-production ## Wszystko naraz: obraz dev + obrazy produkcyjne (dawne `make build`)

# Build only the base image
build-base: ## Zbuduj tylko obraz `base`
	docker buildx bake $(BAKE_ARGS) base

build-umami: ## Zbuduj lokalnie obraz panelu statystyk (Umami pod /umami/)
	docker/umami/zbuduj.sh

# Build app services only (requires base image to exist)
build-app-services: ## Zbuduj tylko app-services (wymaga istniejącego `base`)
	docker buildx bake $(BAKE_ARGS) app-services

# Individual build targets (for debugging or specific rebuilds)
build-appserver-base: ## Alias do build-base (buduje base dla appservera)
	docker buildx bake $(BAKE_ARGS) base

build-appserver: ## Zbuduj tylko appserver
	docker buildx bake $(BAKE_ARGS) appserver

build-workerserver: ## Zbuduj tylko workerserver
	docker buildx bake $(BAKE_ARGS) workerserver

build-beatserver: ## Zbuduj tylko beatserver
	docker buildx bake $(BAKE_ARGS) beatserver

build-authserver: ## Zbuduj tylko authserver
	docker buildx bake $(BAKE_ARGS) authserver

build-denorm-queue: ## Zbuduj tylko denorm-queue
	docker buildx bake $(BAKE_ARGS) denorm-queue

# Alias for backward compatibility — celowo wskazuje na `build-all`, nie na
# `build`: historycznie oznaczał „zbuduj wszystkie serwery", a `build` zawęził
# się do samego obrazu dev.
build-servers: build-all ## Alias do `build-all` (kompatybilność wsteczna)

# =============================================================================
# Budowanie obrazów z brancha na Docker Build Cloud
# =============================================================================
#
# Użycie:
#   git push
#   make build-branch
#
# Obrazy trafiają na Docker Hub z tagiem = sanityzowana nazwa brancha.
# Tag "latest" NIE jest ustawiany (tylko buildy z mastera mają "latest").
#
# Na serwerze docelowym:
#   export DOCKER_VERSION=feature-nowe-zglos-publikacje
#   docker compose pull && docker compose up -d
#
# =============================================================================
# UWAGA: Celowo budujemy TYLKO dla platformy linux/amd64 (x86_64).
#
# Wszystkie nasze serwery produkcyjne działają na architekturze x86_64,
# więc nie ma potrzeby budowania obrazów ARM. Budowanie na dwie platformy
# trwa dłużej i zużywa więcej zasobów Docker Build Cloud.
#
# Jeśli w przyszłości pojawi się potrzeba budowania również na ARM
# (np. dla serwerów ARM lub lokalnego testowania na Apple Silicon),
# wystarczy zmienić BRANCH_BUILD_PLATFORM na linux/amd64,linux/arm64
# — wtedy Docker Build Cloud zbuduje obrazy na obie platformy
# automatycznie.
# =============================================================================
CLOUD_BUILDER = cloud-iplweb-bpp
BRANCH_BUILD_PLATFORM = linux/amd64

build-branch: ## Zbuduj i wypchnij obrazy z aktualnego brancha do Docker Hub (linux/amd64)
	$(eval BRANCH_TAG := $(shell git rev-parse --abbrev-ref HEAD \
	    | sed 's/[^a-zA-Z0-9._-]/-/g' \
	    | tr '[:upper:]' '[:lower:]'))
	@echo "========================================"
	@echo "Building branch: $(BRANCH_TAG)"
	@echo "Builder: $(CLOUD_BUILDER)"
	@echo "Platform: $(BRANCH_BUILD_PLATFORM)"
	@echo "========================================"
	DOCKER_VERSION=$(BRANCH_TAG) TAG_LATEST=false PUSH=true \
	    docker buildx bake \
	    --builder=$(CLOUD_BUILDER) \
	    --file docker-bake.hcl \
	    --set '*.platform=$(BRANCH_BUILD_PLATFORM)' \
	    --allow=fs.read=/tmp \
	    --allow=fs.write=/tmp

##@ Docker buildx cache

buildx-cache-stats: ## Pokaż `docker buildx du` (rozmiar cache)
	docker buildx du

buildx-cache-prune: ## Wyczyść cache buildx (ostrożnie)
	docker buildx prune

buildx-cache-prune-aggressive: ## Wyczyść cache buildx, zostaw tylko 5GB
	docker buildx prune --keep-storage 5GB

buildx-cache-prune-registry: ## Instrukcja usuwania cache z Docker Hub (manual)
	@echo "Note: Registry caches on Docker Hub must be pruned manually."
	@echo "Use 'docker rmi iplweb/bpp_*:cache' to remove local copies of registry caches."

buildx-cache-export: ## Wyeksportuj build cache do /tmp/docker-buildx-cache-backup
	@echo "Exporting build cache to local directory..."
	mkdir -p /tmp/docker-buildx-cache-backup
	docker buildx build --cache-to=type=local,dest=/tmp/docker-buildx-cache-backup,mode=max --load --target=scratch -f- . <<< "FROM scratch"

buildx-cache-import: ## Zaimportuj build cache z /tmp/docker-buildx-cache-backup
	@echo "Importing build cache from local directory..."
	if [ -d /tmp/docker-buildx-cache-backup ]; then \
		echo "Cache backup found at /tmp/docker-buildx-cache-backup"; \
	else \
		echo "No cache backup found. Run 'make buildx-cache-export' first."; \
		exit 1; \
	fi

buildx-cache-list: ## Wypisz znane nazwy cache'y rejestru na Docker Hub
	@echo "Registry caches on Docker Hub:"
	@echo "  - iplweb/bpp_base:cache"
	@echo "  - iplweb/bpp_appserver:cache"
	@echo "  - iplweb/bpp_workerserver:cache"
	@echo "  - iplweb/bpp_beatserver:cache"
	@echo "  - iplweb/bpp_denorm_queue:cache"

##@ Docker compose

compose-restart: ## Restart stacka docker-compose (stop + rm + up --force-recreate)
	docker compose stop
	docker compose rm -f
	docker compose up --force-recreate

compose-dbshell: ## Bash w kontenerze bazy danych (docker compose exec db bash)
	docker compose exec db /bin/bash


##@ Celery

celery-worker-run: ## Uruchom celery worker (pool=threads, concurrency=0)
	uv run celery -A django_bpp.celery_tasks worker --pool=threads --concurrency=0

celery-purge: ## Wyczyść kolejki denorm i celery (purge -f)
	DJANGO_SETTINGS_MODULE=django_bpp.settings.local uv run celery -A django_bpp.celery_tasks purge -Q denorm,celery -f

celery-worker-normal: ## Worker solo dla normalnych kolejek
	uv run celery --app=django_bpp.celery_tasks worker --concurrency=1 --loglevel=INFO  -P solo --without-gossip --without-mingle --without-heartbeat

celery-worker-denorm: ## Worker solo tylko dla kolejki denorm
	uv run celery --app=django_bpp.celery_tasks worker -Q denorm --concurrency=1 --loglevel=INFO  -P solo --without-gossip --without-mingle --without-heartbeat

##@ Django — zarządzanie

denorm-queue: ## Uruchom `manage.py denorm_queue`
	uv run python src/manage.py denorm_queue

migrate: ## Uruchom `manage.py migrate`
	uv run python src/manage.py migrate

cache-delete: ## `manage.py clear_cache` — wyczyść cache Django
	python src/manage.py clear_cache

##@ Celery

docker-celery-inspect: ## Wykonaj celery inspect (active, active_queues, stats) na workerserver
	docker compose exec workerserver uv run celery -A django_bpp.celery_tasks inspect active
	docker compose exec workerserver uv run celery -A django_bpp.celery_tasks inspect active_queues
	docker compose exec workerserver uv run celery -A django_bpp.celery_tasks inspect stats | grep max-concurrency

##@ Docker compose

refresh: build ## Rebuild + restart całego stacka compose + prune
	docker system prune -f
	docker compose down
	docker compose up -d
	docker system prune -f

##@ Django — zarządzanie

remove-denorms: ## Opróżnij tabelę denorm_dirtyinstance
	echo "DELETE FROM denorm_dirtyinstance;" | uv run python src/manage.py dbshell

##@ Czyszczenie

clean-docker-cache: ## Wyczyść cały cache Docker buildera i volumy (agresywne!)
	docker builder prune
	docker builder prune --all
	docker system prune -a --volumes
	rm -rf /tmp/.buildx-cache*

##@ Django — zarządzanie

invalidate: ## Unieważnij cały cache template fragments (`manage.py invalidate all`)
	uv run src/manage.py invalidate all

##@ Docker compose

prune-orphan-volumes: ## docker volume prune -f
	docker volume prune -f

open-docker-volume: prune-orphan-volumes ## Wybierz volume przez fzf i wejdź do niego shellem
	@VOLUME=$$(docker volume ls --format '{{.Name}}' | fzf --prompt="Select volume: ") && \
	docker run --rm -it -v "$$VOLUME":/volume -w /volume alpine:latest /bin/sh -c "ls -las; exec /bin/sh"

open-all-docker-volumes:  prune-orphan-volumes ## Zamontuj wszystkie volumy kontekstu w alpinie
	@MOUNTS=$$(docker volume ls --format '{{.Name}}' | grep "^$(CONTEXT_NAME)_" | while read vol; do \
		name=$${vol#$(CONTEXT_NAME)_}; \
		echo "-v $$vol:/volumes/$$name"; \
	done | tr '\n' ' ') && \
	docker run --rm -it $$MOUNTS -w /volumes alpine:latest /bin/sh -c "ls -las; exec /bin/sh"
