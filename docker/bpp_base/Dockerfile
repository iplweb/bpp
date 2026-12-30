# syntax=docker/dockerfile:1

# Build arguments for version flexibility
ARG PYTHON_VERSION=3.14
ARG NODEJS_VERSION=24
ARG DEBIAN_VERSION=trixie
# Pandoc installed via COPY --from= zamiast apt-get, bo apt-owy pandoc
# ciagnie pandoc-data i transitive deps (~300 MB). Osobny pinned tag
# pozwala trzymac pandoc w stabilnej warstwie cache, niezaleznej od
# rebuildow bpp. Update pandoc = zmiana tego jednego arg.
ARG PANDOC_VERSION=3.5
# pip z obrazu python:* bywa stary (3.12-slim: 25.0.1) i zostaje w obrazie
# produkcyjnym — podbijamy go jawnie do wersji bez znanych CVE. uv w
# COPY --from= ponizej jest wpisany literalnie (0.13.5), bo BuildKit nie
# rozwija ARG w `COPY --from=image:${VAR}`; podbijaj go razem z pinem
# `version:` w setup-uv we wszystkich workflow-ach, z uv.lock oraz z parą
# UV_VERSION + UV_INSTALLER_SHA256 w bin/prepare-developer-machine/lib.sh.
ARG PIP_VERSION=26.2.2

##############################################################################
# PANDOC-SRC: pinned pandoc binary source
# Oddzielny stage bo BuildKit nie rozwija zmiennych w `COPY --from=image:${VAR}`.
##############################################################################
FROM pandoc/core:${PANDOC_VERSION}-ubuntu AS pandoc-src

##############################################################################
# BASE: shared foundation for builder and test-runner
##############################################################################
FROM python:${PYTHON_VERSION}-${DEBIAN_VERSION} AS base

ARG NODEJS_VERSION
ARG BUILD_CACHE_EPOCH=manual
ARG PIP_VERSION

RUN python -m pip install --no-cache-dir --upgrade "pip==${PIP_VERSION}"

ENV DEBIAN_FRONTEND=noninteractive

# MALLOC_ARENA_MAX ogranicza liczbę aren glibc malloc. Domyślnie glibc tworzy do
# 8*CPU aren, co przy wielowątkowych procesach Pythona z rozszerzeniami C
# (numpy, pandas, psycopg2, lxml, openpyxl, Pillow, weasyprint) prowadzi do
# silnej fragmentacji i rozdęcia RSS — zwolniona pamięć rzadko wraca do OS.
# Ograniczenie do 2 aren typowo ścina RSS o 20-40% na proces (web + każdy
# prefork-child Celery) kosztem nieznacznie większej kontencji alokatora.
# Dziedziczone przez stage `testserver` (dev). Stage `runtime` (prod) ustawia
# to samo osobno, bo nie wywodzi się z `base`.
ENV MALLOC_ARENA_MAX=2

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN echo "Dependency cache epoch: ${BUILD_CACHE_EPOCH}" && \
    sed -i s/http/https/g /etc/apt/sources.list.d/debian.sources

COPY docker/bpp_base/build.txt /tmp/
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked,id=apt-cache \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked,id=apt-lists \
    apt-get update && \
    xargs -a /tmp/build.txt apt-get install -y && \
    curl -fsSL \
        https://deb.nodesource.com/setup_${NODEJS_VERSION}.x \
        | bash - && \
    apt-get install -y nodejs

##############################################################################
# LOCK-PINS: wyciaga z pyproject.toml + uv.lock TYLKO to, czego potrzebuja
# etapy testowe, jako male pliki tekstowe. Sam ten etap przebudowuje sie przy
# kazdej zmianie pyproject.toml/uv.lock (to tanie: zero sieci, ~1 s), ale
# BuildKit liczy cache `COPY --from=lock-pins` po TRESCI kopiowanego pliku —
# wiec gdy wynik jest bajt-w-bajt taki sam, etapy ponizej zostaja CACHED:
#  - test-venv.txt — `uv export` (wszystkie extras + grupy, z hashami): zmiana
#    komentarza / konfiguracji ruff, towncrier, pytest w pyproject.toml nie
#    przebudowuje testowego venv-a,
#  - playwright.txt — sama wersja Playwrighta: przegladarki pobieraja sie
#    ponownie tylko przy podbiciu Playwrighta, nie przy kazdej zmianie locka,
#  - assets.txt — paczki Pythona, z ktorych esbuild bierze pliki JS
#    (importy `.venv/lib/python/site-packages/...` w bundle-entry.js): Grunt
#    nie zalezy od calego venv-a. Dodajac w bundle-entry.js import z nowej
#    paczki, dopisz ja tutaj (inaczej esbuild padnie z "Could not resolve").
# Etap NIE jest uzywany przez obrazy produkcyjne (builder/runtime).
##############################################################################
FROM base AS lock-pins

WORKDIR /lock
COPY pyproject.toml uv.lock docker/bpp_base/lock-pins.py ./
RUN mkdir /pins && \
    python lock-pins.py uv.lock playwright > /pins/playwright.txt && \
    python lock-pins.py uv.lock \
        django-autocomplete-light django-channels-broadcast \
        django-cookie-law django-session-security > /pins/assets.txt && \
    uv export --quiet --frozen --all-extras --all-groups --no-emit-project \
        --no-editable --no-header --no-annotate \
        --output-file /pins/test-venv.txt

##############################################################################
# BUILDER: production build (bakes source into image)
##############################################################################
FROM base AS builder

WORKDIR /app

COPY pyproject.toml uv.lock yarn.lock package.json ./

# R4: `--no-dev` blokuje grupe [dependency-groups].dev (testowe deps,
# ruff, ipython, playwright, run-site, vulture itd.). Wczesniej dev byl
# extras-em i `--all-extras --no-extra=dev` ciagal jeszcze
# `baseline-rebuild`; po migracji dev->dependency-group wymieniamy tylko
# realnie potrzebne extras produkcji (ldap, office365).
RUN --mount=type=cache,target=/root/.cache/uv,id=uv-cache \
    uv sync --frozen --no-dev --no-install-project \
        --no-editable --extra ldap --extra office365

# R6: pygad deklaruje matplotlib jako twardą dep dla funkcji rysowania
# zbieżności algorytmu genetycznego (plot_fitness), których BPP nie używa.
# matplotlib jest importowane lazy wewnątrz tych funkcji, więc usunięcie go
# nie psuje `import pygad`. Oszczędność: ~38 MB (matplotlib + contourpy +
# kiwisolver + cycler). fonttools zostaje — używa go weasyprint i pyphen.
RUN --mount=type=cache,target=/root/.cache/uv,id=uv-cache \
    uv pip uninstall --python /app/.venv/bin/python \
        matplotlib contourpy kiwisolver cycler

RUN --mount=type=cache,target=/root/.npm,id=npm-cache \
    --mount=type=cache,target=/root/.yarn,id=yarn-cache \
    npx yarn install --dev --ignore-optional && \
    npx yarn add grunt

# ---- Static assets for grunt build ----
# These COPYs are separate from the main COPY . . so that grunt build
# is cached when only Python code changes (saves ~1-2 min on hotfixes).
# When adding a new SCSS task to Gruntfile.js, add a COPY here too.
COPY Gruntfile.js ./
# Theme and admin SCSS
COPY src/bpp/static/scss/ src/bpp/static/scss/
COPY src/bpp/static/bpp/scss/ src/bpp/static/bpp/scss/
# JS for esbuild bundle
COPY src/bpp/static/bpp/js/ src/bpp/static/bpp/js/
# Notifications JS jest teraz dostarczane przez pakiet django-channels-broadcast
# (zainstalowany przez uv) — collectstatic w runtime stage zaciągnie pliki
# z venv-a. Stara apka src/notifications/ usunięta na dev w commicie
# 048c2cfa2 (refactor: usun src/notifications/ — dostarczane przez
# django-channels-broadcast).
# JS for esbuild bundle eksploratora powiązań (cytoscape-entry + moduły ES)
COPY src/powiazania_autorow/static/powiazania_autorow/js/ \
     src/powiazania_autorow/static/powiazania_autorow/js/
# App-specific SCSS (keep alphabetical)
COPY src/bpp_setup_wizard/static/bpp_setup_wizard/scss/ \
     src/bpp_setup_wizard/static/bpp_setup_wizard/scss/
COPY src/deduplikator_autorow/static/deduplikator_autorow/scss/ \
     src/deduplikator_autorow/static/deduplikator_autorow/scss/
COPY src/deduplikator_zrodel/static/deduplikator_zrodel/scss/ \
     src/deduplikator_zrodel/static/deduplikator_zrodel/scss/
COPY src/ewaluacja_dwudyscyplinowcy/static/ewaluacja_dwudyscyplinowcy/scss/ \
     src/ewaluacja_dwudyscyplinowcy/static/ewaluacja_dwudyscyplinowcy/scss/
COPY src/ewaluacja_liczba_n/static/ewaluacja_liczba_n/scss/ \
     src/ewaluacja_liczba_n/static/ewaluacja_liczba_n/scss/
COPY src/ewaluacja_optymalizuj_publikacje/static/ewaluacja_optymalizuj_publikacje/scss/ \
     src/ewaluacja_optymalizuj_publikacje/static/ewaluacja_optymalizuj_publikacje/scss/
COPY src/komparator_publikacji_pbn/static/komparator_publikacji_pbn/scss/ \
     src/komparator_publikacji_pbn/static/komparator_publikacji_pbn/scss/
COPY src/pbn_downloader_app/static/pbn_downloader_app/scss/ \
     src/pbn_downloader_app/static/pbn_downloader_app/scss/
COPY src/pbn_export_queue/static/pbn_export_queue/scss/ \
     src/pbn_export_queue/static/pbn_export_queue/scss/
COPY src/pbn_import/static/pbn_import/scss/ \
     src/pbn_import/static/pbn_import/scss/
COPY src/pbn_komparator_zrodel/static/pbn_komparator_zrodel/scss/ \
     src/pbn_komparator_zrodel/static/pbn_komparator_zrodel/scss/
COPY src/przemapuj_prace_autora/static/przemapuj_prace_autora/scss/ \
     src/przemapuj_prace_autora/static/przemapuj_prace_autora/scss/
COPY src/przemapuj_zrodla_pbn/static/przemapuj_zrodla_pbn/scss/ \
     src/przemapuj_zrodla_pbn/static/przemapuj_zrodla_pbn/scss/

RUN npx grunt build-non-interactive

# Licencje składników zewnętrznych (/app/THIRD_PARTY_LICENSES.txt w obrazie).
# Generator biegnie TU, póki są pełne node_modules (rollbar i sass z
# devDependencies też trafiają do staticów) i gotowy venv, więc plik
# opisuje dokładnie to, co obraz zawiera — nie może się zestarzeć.
# Wynik ląduje poza drzewem, które nadpisuje `COPY . .` niżej.
# `uv export` w generatorze czyta pyproject.toml + uv.lock z /app.
COPY bin/ci/third-party-licenses.py bin/ci/
COPY licenses/ licenses/
RUN mkdir -p /app/.third-party && \
    /app/.venv/bin/python bin/ci/third-party-licenses.py \
        --output /app/.third-party/THIRD_PARTY_LICENSES.txt

RUN rm -rf node_modules

RUN --mount=type=cache,target=/root/.npm,id=npm-cache \
    --mount=type=cache,target=/root/.yarn,id=yarn-cache \
    npx yarn install --prod

# ---- Full source code (busts cache on any code change) ----
# Generated CSS/JS files are gitignored, so COPY won't overwrite them.
ARG GIT_SHA=unknown
RUN echo "Building from git commit: ${GIT_SHA}"

COPY . .

# Indeks dokumentacji, z którego AI odpowiada na pytania o obsługę BPP: obraz
# produkcyjny nie zawiera docs/, więc fragmenty zapisujemy tu do src/.
RUN /app/.venv/bin/python bin/zbuduj-indeks-pomocy.py

RUN /app/.venv/bin/python src/manage.py compilemessages -v0 -l pl -l en --traceback

# R5: collectstatic wymaga `node_modules` przez YarnFinder — uruchamiamy
# go teraz, w builder stage, aby staticroot był pre-populowany, a runtime
# mógł shipować tylko `/app/staticroot.baked` zamiast 300+ MB node_modules.
# Zapisujemy do `.baked` (nie `/app/staticroot`), bo runtime `STATIC_ROOT`
# moze byc overridowane przez deployment (np. bpp-deploy mountuje named
# volume na `/staticroot`). Entrypoint appservera kopiuje `.baked → $STATIC_ROOT`
# przy starcie — kontrakt opisany w CLAUDE.md (sekcja "Static files contract").
# collectstatic nie potrzebuje DB ani Redisa; wystarczy dummy SECRET_KEY.
# UWAGA: musi biec PRZED R2 — src/import_pracownikow/static/.../przyklad.xlsx
# to symlink do src/import_pracownikow/tests/testdata.xlsx; collectstatic
# rozwiązuje symlink (kopiuje treść) i dopiero potem możemy usunąć tests/.
# R11: --ignore sinon --ignore qunit wycina test-only biblioteki JS
# (sinon/pkg/sinon.js + qunit/qunit/*) z production staticroot. Dev flow
# jest nietknięty, bo używamy collectstatic tylko w buildzie obrazu.
# R14: --ignore '*.map' wycina source maps (~8 MB rozsianych po
# foundation-sites, tone, djangoql, rest_framework, bpp/js/dist, ...).
# Source maps sluza tylko browser devtools podczas debugowania JS/CSS;
# w prod 404 na .map pojawia sie w konsoli gdy user otworzy devtools —
# bez wplywu na dzialanie aplikacji.
# R17: --ignore axe wycina axe-core (`shell:copyAxe` w Gruntfile.js, ~580 KB
# axe.min.js), skopiowany do statykow WYLACZNIE dla bramki dostepnosci Playwright
# (src/integration_tests/test_wcag_bramka_axe.py) i przez `build-non-interactive`
# trafiajacy takze do tego stage'a. Nic na produkcji go nie laduje — sam wzorzec
# co sinon/qunit powyzej.
RUN DJANGO_BPP_SECRET_KEY=build-time-only-not-used \
    DJANGO_BPP_BUILD_STAGE=1 \
    STATIC_ROOT=/app/staticroot.baked \
    /app/.venv/bin/python src/manage.py collectstatic \
        --noinput -v0 --traceback \
        --ignore sinon --ignore qunit --ignore axe --ignore '*.map'

# R16: prekompresja gzip dla `gzip_static on` po stronie nginksa (bpp-deploy,
# defaults/webserver/_bpp-locations.conf). Ta dyrektywa jest tam wlaczona od
# dawna, ale BEZ plikow `.gz` jest MARTWA i nie zglasza tego niczym — nginx
# po prostu cicho spada na `gzip on` i kompresuje kazdy plik OD NOWA przy
# kazdym cache-missie. Najwieksze assety to plotly.min.js (4.4 MB),
# three-bundle.js (1.9 MB) i cytoscape-bundle.js (886 KB) — wszystkie trzy
# ladowane w szablonach przez {% static %} POZA blokami {% compress %},
# czyli serwowane wprost stad, a nie z CACHE/ compressora.
#
# Pomiar na 202608.1399rc5: 1813 plikow, 2 s buildu, +12.5 MB do obrazu.
#
# Dlaczego build-time, a nie runtime: entrypoint-appserver.sh robi `cp -rf`
# z `.baked` do $STATIC_ROOT, wiec `.gz` powstaje w tym samym kroku co plik
# zrodlowy i JEST Z NIM ZAWSZE ZGODNY. Gdyby generowac je pozniej, na
# wolumenie, mielibysmy klasyczna pulapke `gzip_static`: nginx serwuje `x.js.gz`
# NIE POROWNUJAC mtime z `x.js`, wiec nieaktualny `.gz` = wieczne serwowanie
# starego JS-a, bez sladu w logach.
#
# `-size +1000c` odpowiada `gzip_min_length 1000` z konfiguracji nginksa.
# Kompresujemy WYLACZNIE formaty tekstowe — woff/woff2/png/jpg/webp sa juz
# skompresowane i `.gz` tylko zajalby miejsce nic nie dajac.
# Drugi `find` kasuje `.gz`, ktory wyszedl nie mniejszy od oryginalu (nginx
# serwowalby WIEKSZY plik klientom deklarujacym gzip). Na obecnym drzewie
# takich przypadkow jest 0, ale to zabezpieczenie na przyszle assety.
RUN find /app/staticroot.baked -type f -size +1000c \
        \( -name '*.js' -o -name '*.css' -o -name '*.svg' -o -name '*.json' \
           -o -name '*.xml' -o -name '*.txt' -o -name '*.html' \) \
        -exec gzip -9 -k -f {} + && \
    find /app/staticroot.baked -type f -name '*.gz' -exec sh -c \
        'for g; do o="${g%.gz}"; if [ -f "$o" ] && [ "$(stat -c%s "$g")" -ge "$(stat -c%s "$o")" ]; then rm -f "$g"; fi; done' _ {} +

RUN rm -rf /app/node_modules

# R2: testy i pytest-only fixture package nie są potrzebne w produkcji.
# UWAGA: NIE usuwamy:
#  - /app/src/test_bpp — to INSTALLED_APP wymagany nawet w produkcji
#    (modele używane przez aplikację `long_running`, patrz komentarz w
#    src/django_bpp/settings/base.py)
#  - src/*/fixtures/ — to katalogi Django loaddata fixtures z danymi
#    produkcyjnymi (charakter_formalny.json, typ_odpowiedzialnosci.json
#    itp. — referencje w migracjach).
# Usuwamy tylko katalogi `tests` na poziomie app (depth 2) i szczegółowe
# ścieżki pytest-owe. Musi biec PO collectstatic — patrz komentarz wyżej.
RUN find /app/src -mindepth 2 -type d -name tests -exec rm -rf {} + && \
    rm -rf /app/src/fixtures \
           /app/src/conftest.py \
           /app/src/integration_tests

# R13: analogicznie do R12, usuwamy .pyc z /app/src (~2 MB). Bytecode
# zostaje skompilowany przez compilemessages + collectstatic powyzej;
# runtime kompiluje on-demand przy pierwszym imporcie, kolejne workery
# dziela bytecode przez fork() (gunicorn preload).
RUN find /app/src -type d -name __pycache__ -exec rm -rf {} + \
    2>/dev/null || true

# R3: UV_COMPILE_BYTECODE=1 już wygenerowało .pyc podczas `uv sync`.
# Dodatkowo strippujemy katalogi test* z wbudowanych pakietów, aby
# zaoszczędzić kilkanaście MB (Django zachowujemy — template'y odwołują
# się wewnętrznie do testowych aplikacji).
RUN find /app/.venv -type d -name tests -not -path "*/django/*" \
      -exec rm -rf {} + 2>/dev/null || true

# R8: strip debug symbols z .so w venv (~180 MB .so total, ~30-50 MB zysku).
# `--strip-unneeded` zachowuje symbole potrzebne do dynamic linking
# (inaczej `--strip-all` dalby ImportError), wycina tylko debug info i
# local symbols. binutils (strip) jest juz w python:3.14-trixie. Warning
# swallowing: niektore wheels moga miec non-ELF .so (fallback Python
# impl, np. w setuptools).
RUN find /app/.venv -name "*.so" -exec strip --strip-unneeded {} + \
    2>/dev/null || true

# R12: usun __pycache__ w venv (~118 MB). UV_COMPILE_BYTECODE=1 generuje
# .pyc przy `uv sync`, ale w produkcji wolimy mniejszy obraz kosztem
# wolniejszego cold startu pierwszego workera (Python kompiluje .pyc
# in-memory przy pierwszym imporcie). Kolejne workery dzielą skompilowany
# bytecode przez fork() (gunicorn) albo preload, wiec efekt jest tylko
# na pierwszym starcie procesu.
RUN find /app/.venv -type d -name __pycache__ -exec rm -rf {} + \
    2>/dev/null || true

##############################################################################
# TEST-RUNNER: test environment (source mounted at runtime via volume)
##############################################################################
# TEST-VENV-BUILDER: kompiluje testowy venv (--all-extras --all-groups) NA
# PELNYM python:trixie (z toolchainem), bo wheelsy z C-rozszerzeniami
# wymagajacymi kompilacji ze zrodel
# (python-ldap z extras `ldap`) potrzebuja gcc + naglowkow z build.txt.
# Venv i browser sa COPY-owane z osobnych stage'y do slim test-runnera nizej —
# to wzorzec identyczny jak produkcyjny stage `runtime`, dzieki
# ktoremu ~1.1 GB toolchainu (buildpack python:trixie + build.txt) NIE laduje
# w obrazie testowym.
FROM base AS test-venv-builder

# Instalacja z `uv export` (etap lock-pins), a nie `uv sync` z pyproject.toml:
# venv zalezy wylacznie od listy zaleznosci z hashami, wiec zmiany w
# pyproject.toml niebedace zaleznosciami (komentarze, [tool.*]) go nie
# przebudowuja. Zestaw pakietow jest ten sam co przy `uv sync --frozen
# --all-extras --all-groups --no-install-project --no-editable`; uv
# weryfikuje hashe z eksportu (git-owe zaleznosci sa przypiete do SHA).
# `--prompt bpp-iplweb` = to, co ustawia `uv sync` (nazwa projektu), zeby
# /opt/venv/pyvenv.cfg byl identyczny jak przy dawnym `uv sync`.
COPY --from=lock-pins /pins/test-venv.txt /tmp/test-venv.txt
RUN --mount=type=cache,target=/root/.cache/uv,id=uv-cache \
    uv venv --python /usr/local/bin/python --prompt bpp-iplweb /opt/venv && \
    uv pip sync --python /opt/venv/bin/python /tmp/test-venv.txt

# TEST-VENV, TEST-BROWSERS i TEST-ASSETS (nizej): same wyniki, bez obrazu
# bazowego. W CI bin/ci/skladniki-obrazu.py trzyma je w GHCR pod skrotem tresci
# i podstawia pod te etapy przez `build-contexts`, wiec test-runner nie rusza
# wtedy w ogole etapu `base`. Skrypt czyta zaleznosci z tego pliku; nowy plik
# wejsciowy wystarczy dopisac jako COPY. Lokalny build dziala bez skryptu.
FROM scratch AS test-venv
COPY --from=test-venv-builder /opt/venv /opt/venv

# Browser i assety sa osobnymi galeziami od venv-buildera, zeby BuildKit mogl
# pobierac Playwrighta i kompilowac frontend rownolegle. Oba startuja z `base`
# (nie z test-venv-builder) i dostaja z lock-pins tylko swoje kilka pakietow.
#
# Przegladarki zaleza wylacznie od wersji Playwrighta (ta sama, co w /opt/venv
# test-runnera — oba pochodza z tego samego uv.lock). Playwright do samego
# `install` nie potrzebuje swoich zaleznosci (greenlet, pyee), stad --no-deps.
FROM base AS test-browser-builder

COPY --from=lock-pins /pins/playwright.txt /tmp/playwright.txt
# Playwright w CI zawsze dziala headless. `--only-shell` nie pobiera pelnego
# Chromium (~setki MB), tylko Chromium Headless Shell uzywany przez pytest.
RUN --mount=type=cache,target=/root/.cache/uv,id=uv-cache \
    uv venv --python /usr/local/bin/python /opt/playwright-cli && \
    uv pip install --python /opt/playwright-cli/bin/python \
        --no-deps --require-hashes -r /tmp/playwright.txt && \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    /opt/playwright-cli/bin/playwright install --only-shell chromium

FROM scratch AS test-browsers
COPY --from=test-browser-builder /opt/playwright /opt/playwright


##############################################################################
# TEST-ASSETS-BUILDER: kompiluje CSS/JS poza finalnym obrazem test-runner.
# Node pochodzi z `base`. Gruntfile (shell:linkSitePackages) tworzy symlink
# .venv/lib/python -> site-packages venv-a z UV_PROJECT_ENVIRONMENT, bo
# bundle-entry.js importuje pliki JS z kilku paczek Pythona — dlatego budujemy
# minimalny venv TYLKO z tymi paczkami (assets.txt z lock-pins), pod ta sama
# sciezka /opt/venv co pelny venv (identyczne sciezki = identyczne bundle i
# source mapy). Do finalnego obrazu kopiujemy tylko gotowe pliki z /src/src —
# bez Node, Yarn, Grunta i node_modules.
##############################################################################
FROM base AS test-assets-builder

ENV UV_PROJECT_ENVIRONMENT=/opt/venv

COPY --from=lock-pins /pins/assets.txt /tmp/assets.txt
RUN --mount=type=cache,target=/root/.cache/uv,id=uv-cache \
    uv venv --python /usr/local/bin/python /opt/venv && \
    uv pip install --python /opt/venv/bin/python \
        --no-deps --require-hashes -r /tmp/assets.txt

WORKDIR /src
COPY package.json yarn.lock ./
RUN --mount=type=cache,target=/root/.npm,id=npm-cache \
    --mount=type=cache,target=/root/.yarn,id=yarn-cache \
    npx yarn install --dev --ignore-optional && \
    npx yarn add grunt

COPY Gruntfile.js ./
# Asset-source COPYs przed Gruntem utrzymuja cache-hit, gdy zmienia sie tylko
# Python. Dodajac nowy task SCSS/JS do Gruntfile.js, dopisz jego zrodla tutaj.
# Theme and admin SCSS
COPY src/bpp/static/scss/ src/bpp/static/scss/
COPY src/bpp/static/bpp/scss/ src/bpp/static/bpp/scss/
# JS for esbuild bundle
COPY src/bpp/static/bpp/js/ src/bpp/static/bpp/js/
# JS for esbuild bundle eksploratora powiazan (cytoscape-entry + moduly ES)
COPY src/powiazania_autorow/static/powiazania_autorow/js/ \
     src/powiazania_autorow/static/powiazania_autorow/js/
# App-specific SCSS (keep alphabetical, mirror `builder`)
COPY src/bpp_setup_wizard/static/bpp_setup_wizard/scss/ \
     src/bpp_setup_wizard/static/bpp_setup_wizard/scss/
COPY src/deduplikator_autorow/static/deduplikator_autorow/scss/ \
     src/deduplikator_autorow/static/deduplikator_autorow/scss/
COPY src/deduplikator_zrodel/static/deduplikator_zrodel/scss/ \
     src/deduplikator_zrodel/static/deduplikator_zrodel/scss/
COPY src/ewaluacja_dwudyscyplinowcy/static/ewaluacja_dwudyscyplinowcy/scss/ \
     src/ewaluacja_dwudyscyplinowcy/static/ewaluacja_dwudyscyplinowcy/scss/
COPY src/ewaluacja_liczba_n/static/ewaluacja_liczba_n/scss/ \
     src/ewaluacja_liczba_n/static/ewaluacja_liczba_n/scss/
COPY src/ewaluacja_optymalizuj_publikacje/static/ewaluacja_optymalizuj_publikacje/scss/ \
     src/ewaluacja_optymalizuj_publikacje/static/ewaluacja_optymalizuj_publikacje/scss/
COPY src/komparator_publikacji_pbn/static/komparator_publikacji_pbn/scss/ \
     src/komparator_publikacji_pbn/static/komparator_publikacji_pbn/scss/
COPY src/pbn_downloader_app/static/pbn_downloader_app/scss/ \
     src/pbn_downloader_app/static/pbn_downloader_app/scss/
COPY src/pbn_export_queue/static/pbn_export_queue/scss/ \
     src/pbn_export_queue/static/pbn_export_queue/scss/
COPY src/pbn_import/static/pbn_import/scss/ \
     src/pbn_import/static/pbn_import/scss/
COPY src/pbn_komparator_zrodel/static/pbn_komparator_zrodel/scss/ \
     src/pbn_komparator_zrodel/static/pbn_komparator_zrodel/scss/
COPY src/przemapuj_prace_autora/static/przemapuj_prace_autora/scss/ \
     src/przemapuj_prace_autora/static/przemapuj_prace_autora/scss/
COPY src/przemapuj_zrodla_pbn/static/przemapuj_zrodla_pbn/scss/ \
     src/przemapuj_zrodla_pbn/static/przemapuj_zrodla_pbn/scss/

RUN npx grunt build-non-interactive

# TEST-ASSETS: sam wynik Grunta (drzewo /src/src: zrodla assetow + CSS/JS)
# w jednej malej warstwie. test-runner kopiuje stad, a nie wprost z
# test-assets-builder: przy kazdej zmianie w src/ krok `COPY --from` w
# test-runnerze wykonuje sie od nowa i BuildKit musi miec lokalnie snapshot
# zrodla. Z test-assets-builder oznaczalo to sciaganie z cache calego
# python:trixie + node_modules (~35 s na CI, zmierzone), mimo ze Grunt byl
# CACHED; z tego etapu — kilka MB.
FROM scratch AS test-assets
COPY --from=test-assets-builder /src/src/ /


##############################################################################
# TEST-RUNNER: srodowisko testowe NA python:slim. Skompilowany venv +
# przegladarki przychodza gotowe z `test-venv-builder` (COPY --from), wiec slim
# nie potrzebuje toolchainu. Tnie to obraz o ~1.1 GB build-only deps (buildpack
# pelnego python:trixie: gcc/g++/dpkg-dev/autoconf + git/mercurial/svn, plus
# nasz build.txt), ktore byly martwym balastem w obrazie testowym. Wzorzec
# identyczny jak produkcyjny stage `runtime` (compiled venv na slim + runtime
# liby). Slim NIE dziedziczy z `base`, wiec ENV i uv trzeba odtworzyc.
##############################################################################
ARG PYTHON_VERSION
ARG DEBIAN_VERSION
FROM python:${PYTHON_VERSION}-slim-${DEBIAN_VERSION} AS test-runner

ARG PIP_VERSION
RUN python -m pip install --no-cache-dir --upgrade "pip==${PIP_VERSION}"

ENV DEBIAN_FRONTEND=noninteractive
# MALLOC_ARENA_MAX: patrz komentarz w stage `base` (slim nie dziedziczy).
ENV MALLOC_ARENA_MAX=2
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
ENV PATH="/opt/venv/bin:${PATH}"

# uv potrzebne w runtime — CI wola `uv run pytest` (jak na pelnym obrazie).
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv

RUN sed -i s/http/https/g /etc/apt/sources.list.d/debian.sources

# Runtime liby wspoldzielone, ktorych potrzebuja skompilowane wheelsy +
# narzedzia. runtime.txt: pango/cairo (weasyprint), libpq, gmp/lua (pandoc).
# test.txt: make, redis-tools. Dodatkowo wzgledem `base`/produkcji:
#  - libldap2/libsasl2-2: python-ldap (z extras `ldap`) linkuje sie z nimi;
#    na pelnym trixie dawal je libldap2-dev/libsasl2-dev (build.txt), tu nie ma,
#  - git: test_no_deklinacja uruchamia `git grep`.
# UWAGA: `gettext` (msgfmt) NIE jest tu potrzebny — projektowy override
# `compilemessages` (src/bpp/management/commands/) kompiluje .po→.mo Babelem
# w czystym Pythonie. xgettext/makemessages to operacja dev-only, nieobecna
# w buildzie/CI.
COPY docker/bpp_base/runtime.txt docker/bpp_base/test.txt /tmp/packages/
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked,id=apt-cache \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked,id=apt-lists \
    apt-get update && \
    apt-get install -y --no-install-recommends git libldap2 libsasl2-2 && \
    cat /tmp/packages/*.txt | xargs apt-get install -y

# Skompilowany venv + przegladarki z buildera (bez toolchainu).
COPY --from=test-venv /opt/venv /opt/venv
COPY --from=test-browsers /opt/playwright /opt/playwright

# Playwright system deps. Na slim — w odroznieniu od pelnego trixie — tych
# bibliotek nie ma, wiec instalacja jest konieczna (uzywamy playwrighta z venv).
RUN /opt/venv/bin/playwright install-deps chromium

# Pandoc z oficjalnego obrazu (patrz komentarz R7 przy runtime stage).
# libgmp10/liblua5.4-0 juz sa w runtime.txt instalowanym wyzej.
COPY --from=pandoc-src /usr/local/bin/pandoc /usr/local/bin/pandoc

WORKDIR /src
# Pelne zrodlo oraz gotowe CSS/JS z osobnego buildera. Drugi COPY nadpisuje
# tylko poddrzewa assetow i dodaje gitignored wyniki Grunta.
COPY src/ /src/src/
COPY --from=test-assets / /src/src/
COPY baseline-sql/ /src/baseline-sql/
# Z dokumentacji powstaje indeks, z którego AI odpowiada na pytania o obsługę
# BPP (src/ai_search/indeks_pomocy.py); testy ai_search szukają w prawdziwej.
COPY docs/uzytkownik/ /src/docs/uzytkownik/
COPY docs/redaktor/ /src/docs/redaktor/
COPY conftest.py pytest.ini Makefile pyproject.toml uv.lock docker-bake.hcl /src/
COPY docker/bpp_base/Dockerfile /src/docker/bpp_base/Dockerfile
# test_gunicorn_conf.py laduje prawdziwy config appservera (limit_concurrency).
COPY docker/appserver/gunicorn_conf.py /src/docker/appserver/gunicorn_conf.py
# test_czekaj_na_zaleznosci.py sprawdza, że entrypointy czekają na bazę i Redisa.
COPY docker/appserver/entrypoint-appserver.sh /src/docker/appserver/
COPY docker/workerserver/entrypoint-workerserver.sh /src/docker/workerserver/
COPY docker/denorm-queue/entrypoint-denorm-queue.sh /src/docker/denorm-queue/
COPY docker/beatserver/entrypoint-beatserver.sh /src/docker/beatserver/
# test_third_party_licenses.py uruchamia generator licencji.
COPY bin/ci/third-party-licenses.py /src/bin/ci/third-party-licenses.py
# test_podziel_testy.py sprawdza podział plików na shardy.
COPY bin/ci/podziel-testy.py /src/bin/ci/podziel-testy.py
# test_skladniki_obrazu.py sprawdza skroty tresci skladnikow obrazu.
COPY bin/ci/skladniki-obrazu.py /src/bin/ci/skladniki-obrazu.py
COPY docker/bpp_base/lock-pins.py /src/docker/bpp_base/lock-pins.py
COPY .github/workflows/build-docker-images.yml \
     .github/workflows/publish-docker-images.yml \
     .github/workflows/refresh-baseline.yml \
     .github/workflows/release-candidate.yml \
     .github/workflows/tests.yml \
     /src/.github/workflows/

RUN /opt/venv/bin/python src/manage.py compilemessages -v0 -l pl -l en --traceback


##############################################################################
# TEST-RUNNER-LOCAL: narzedzia frontendowe tylko dla lokalnego bind-mounta.
# CI targetuje `test-runner` powyzej. Lokalny docker-compose montuje repo na
# /src i pozwala conftest.py wykonac `make assets`, wiec potrzebuje Node/Yarn.
##############################################################################
FROM test-runner AS test-runner-local

ARG NODEJS_VERSION

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked,id=apt-cache \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked,id=apt-lists \
    apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates gnupg && \
    curl -fsSL https://deb.nodesource.com/setup_${NODEJS_VERSION}.x | bash - && \
    apt-get install -y nodejs && \
    npm install -g --force yarn grunt-cli

##############################################################################
# TESTSERVER: lokalny obraz developerski (NIE jest publikowany do registry)
#
# Buduj: `make build` (ten cel buduje wlasnie ten obraz — i tylko jego, bo
# tylko jego uruchamia docker-compose.yml), `make build-testserver` (alias
# o jawnej nazwie) albo `docker compose build`. Obrazy produkcyjne stoja pod
# `make build-production`, a jedno i drugie naraz pod `make build-all`.
#
# Target `testserver` istnieje w docker-bake.hcl, ale NIE nalezy do zadnej
# grupy i ma `output` zahardkodowany na type=docker — wiec ani CI, ani
# `make build-branch` (bake bez nazw targetow, PUSH=true) go nie zbuduje
# i nie ma jak go pushnac. Wczesniej targetu nie bylo w ogole i to sie mscilo:
# `make build` konczyl sie na zielono, nie tykajac jedynego obrazu, ktory
# developer realnie uruchamia — a compose bind-mountuje swieze ./src na jego
# stary /opt/venv, wiec swiezy kod spotykal wczorajsze zaleznosci.
#
# Cel: dev-friendly obraz dla appserver/celerybeat/worker/denorm-queue
# uruchamianych przez docker-compose.yml. Source code mountowany przez
# bind-mount, .venv zyje w /opt/venv (poza /app/src), wiec bind-mount nie
# shadowuje deps i uv sync nie jest potrzebny przy starcie kontenera.
#
# Roznica vs runtime (production):
#  - Pelne extras + dev group (--all-extras --all-groups): testcontainers,
#    pytest, vulture, pytest-repeat itd. dla rzeczy uruchamianych w kontenerze.
#  - uv pozostaje, .venv w /opt/venv (nie /app/.venv).
#  - Brak strip/rm tests/__pycache__/-debug-symbols (to optymalizacje rozmiaru,
#    niepotrzebne lokalnie).
#  - Wszystkie entrypointy skopiowane do /; docker-compose wybiera per-service
#    przez `entrypoint:`. Ten stage celowo NIE definiuje wlasnego ENTRYPOINT.
##############################################################################
FROM base AS testserver

# Runtime + test apt packages (jak test-runner). build.txt jest juz w base.
COPY docker/bpp_base/runtime.txt \
     docker/bpp_base/test.txt /tmp/packages/
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked,id=apt-cache \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked,id=apt-lists \
    apt-get update && \
    cat /tmp/packages/*.txt | xargs apt-get install -y

# Pandoc z oficjalnego obrazu (patrz komentarz R7 przy runtime stage).
COPY --from=pandoc-src /usr/local/bin/pandoc /usr/local/bin/pandoc

# yarn + grunt CLI dla developera w kontenerze.
RUN --mount=type=cache,target=/root/.npm,id=npm-cache \
    npm install -g --force yarn grunt-cli

# Deps do /opt/venv. Bind-mount source do /app/src (z docker-compose.yml) nie
# tknie venva — inny prefix sciezki, dlatego nie potrzeba named volume na .venv.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:${PATH}" \
    PYTHONPATH=/app/src \
    DJANGO_SETTINGS_MODULE=django_bpp.settings.production \
    STATIC_ROOT=/app/staticroot

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv,id=uv-cache \
    uv sync --frozen --all-extras --all-groups \
        --no-install-project --no-editable

# Yarn + grunt + collectstatic — mirror production builder, zeby:
# 1. /app/staticroot.baked istnial → entrypoint-appserver.sh przy starcie wybiera
#    szybki `cp -ru .baked -> $STATIC_ROOT` zamiast pelnego collectstatic
#    (ktore wymaga /app/node_modules przez custom YarnFinder, src/bpp/finders.py).
# 2. node_modules zostalo w obrazie (vs production, ktora je kasuje) → developer
#    moze odpalic `docker compose exec appserver npx grunt build` po edycji SCSS.
COPY package.json yarn.lock Gruntfile.js ./
RUN --mount=type=cache,target=/root/.npm,id=npm-cache \
    --mount=type=cache,target=/root/.yarn,id=yarn-cache \
    npx yarn install --dev --ignore-optional && \
    npx yarn add grunt

# Snapshot src/ dla grunt build + collectstatic. Cache invalidation na zmiane
# dowolnego pliku w src/ jest akceptowalny w dev: yarn install (powyzej) i tak
# zostaje cached, a grunt + collectstatic licza sie ~minute lacznie.
# Runtime przykrywa ten snapshot bind-mountem `./src:/app/src` z compose.
COPY src/ src/
COPY baseline-sql/ baseline-sql/

RUN npx grunt build-non-interactive

# collectstatic do .baked (kontrakt static files z CLAUDE.md). Dummy SECRET_KEY
# wystarcza — collectstatic nie wymaga DB ani Redisa. Bez --ignore sinon/qunit/
# *.map — zostawiamy w dev, latwiej debugowac.
RUN DJANGO_BPP_SECRET_KEY=build-time-only-not-used \
    DJANGO_BPP_BUILD_STAGE=1 \
    STATIC_ROOT=/app/staticroot.baked \
    python src/manage.py collectstatic \
        --noinput -v0 --traceback

# Entrypointy dla wszystkich uslug — docker-compose wybiera wlasciwy per-service.
COPY --chmod=755 docker/appserver/entrypoint-appserver.sh \
                 /entrypoint-appserver.sh
COPY --chmod=755 docker/beatserver/entrypoint-beatserver.sh \
                 /entrypoint-beatserver.sh
COPY --chmod=755 docker/workerserver/entrypoint-workerserver.sh \
                 /entrypoint-workerserver.sh
COPY --chmod=755 docker/denorm-queue/entrypoint-denorm-queue.sh \
                 /entrypoint-denorm-queue.sh
COPY --chmod=644 docker/appserver/uvicorn_log_config.json \
                 /uvicorn_log_config.json
COPY --chmod=644 docker/appserver/gunicorn_conf.py \
                 /gunicorn_appserver_conf.py

##############################################################################
# RUNTIME: slim production image
##############################################################################
ARG PYTHON_VERSION
ARG DEBIAN_VERSION
FROM python:${PYTHON_VERSION}-slim-${DEBIAN_VERSION} AS runtime

ARG BUILD_CACHE_EPOCH=manual
ARG PIP_VERSION

RUN python -m pip install --no-cache-dir --upgrade "pip==${PIP_VERSION}"

RUN echo "Dependency cache epoch: ${BUILD_CACHE_EPOCH}" && \
    sed -i s/http/https/g /etc/apt/sources.list.d/debian.sources

COPY docker/bpp_base/runtime.txt /tmp/

# R1: `uv` nie jest potrzebny do uruchamiania aplikacji — entrypointy
# używają `python`/`celery`/`uvicorn`/`gunicorn` bezpośrednio z .venv/bin,
# a wszystkie zależności (watchdog dla --reload, gunicorn dla authserver)
# są deklarowane w pyproject.toml. uv zostaje w stage `builder`/`test-runner`.

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked,id=apt-cache \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked,id=apt-lists \
    apt-get update && \
    xargs -a /tmp/runtime.txt apt-get install -y && \
    find /usr/share/doc -type f ! -name copyright -delete && \
    find /usr/share/doc -mindepth 1 -type d -empty -delete && \
    rm -rf /usr/share/man/* /var/lib/apt/lists/*
# R15: usuwamy dokumentację pakietów (README, changelog.Debian.gz),
# man i apt-lists (~3.4 MB). ZOSTAWIAMY /usr/share/doc/*/copyright: to
# noty licencyjne pakietów Debiana, które muszą towarzyszyć każdej
# rozpowszechnianej kopii (obrazy BPP trafiają też do maszyny wirtualnej
# i dystrybucji WSL). Bazowy python:*-slim robi to samo przez dpkg
# path-include w /etc/dpkg/dpkg.cfg.d/docker. Symlinki katalogów
# (/usr/share/doc/<pakiet> -> <inny>) zostają, bo `-type f` ich nie rusza.
# apt-lists i tak jest w cache mount, ale explicite rm to defensive.

# R7: pandoc binary z oficjalnego obrazu pandoc/core zamiast apt (~300 MB
# oszczednosci + stabilna warstwa cache, niezalezna od rebuildow bpp).
# Binary linkuje dynamicznie do libgmp10, liblua5.4-0 (w runtime.txt).
COPY --from=pandoc-src /usr/local/bin/pandoc /usr/local/bin/pandoc

# Argumenty metadanych są celowo deklarowane PO instalacji pakietów. Zmieniają
# się w każdym buildzie i nie powinny unieważniać cache warstw APT powyżej.
# Bake przekazuje GIT_SHA z `--set "base.args.GIT_SHA=..."`. BPP_BUILD_FLAVOR
# rozróżnia release od dev/staging, a BPP_IMAGE_TAG to promowany tag obrazu.
ARG GIT_SHA=unknown
ARG BPP_BUILD_FLAVOR=dev
ARG BPP_IMAGE_TAG=unknown
# Opcjonalny alias nazwy brancha dla starszych obrazów PR lub buildów lokalnych.
# Bieżący workflow CI pozostawia go pusty.
ARG BPP_BRANCH_TAG=

# Uwaga: wcześniej PATH wskazywał na /.venv/bin, a venv jest pod
# /app/.venv — działało to tylko dlatego, że wszystkie komendy w
# entrypointach zaczynały się od `uv run`, które samo znajdowało venv
# po pyproject.toml. Po usunięciu `uv run` (R1) PATH musi wskazywać na
# właściwy katalog venvu.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    DJANGO_SETTINGS_MODULE=django_bpp.settings.production \
    STATIC_ROOT=/app/staticroot \
    BPP_GIT_SHA=${GIT_SHA} \
    BPP_BUILD_FLAVOR=${BPP_BUILD_FLAVOR} \
    BPP_IMAGE_TAG=${BPP_IMAGE_TAG} \
    BPP_BRANCH_TAG=${BPP_BRANCH_TAG} \
    MALLOC_ARENA_MAX=2
# MALLOC_ARENA_MAX=2: patrz komentarz w stage `base`. Ustawiane też tutaj, bo
# `runtime` startuje od czystego python:slim (nie dziedziczy z `base`).
# Dotyczy WSZYSTKICH serwisów (appserver + workery Celery + beat + denorm),
# które wywodzą się z iplweb/bpp_base = ten stage.

WORKDIR /app

# R5: zamiast 300+ MB node_modules shipujemy pre-populowany /app/staticroot.baked
# wygenerowany przez collectstatic w builder stage. Entrypoint appservera
# kopiuje `.baked -> $STATIC_ROOT` przy starcie — pozwala to deploymentom
# (bpp-deploy) overridowac STATIC_ROOT na wlasny named volume, a nadal
# dostac pre-populowane pliki bez uruchamiania collectstatic od zera.
# Kontrakt: `/app/staticroot.baked` to read-only shipowane pliki; runtime
# pisze do `$STATIC_ROOT` (default `/app/staticroot`, override w compose).
COPY --from=builder /app/staticroot.baked ./staticroot.baked
COPY --from=builder /app/.venv ./.venv
# The baseline pg_dump (baseline-sql/) is a separate data artifact at the
# repo root. Entrypoint-appserver.sh loads it via `manage.py baseline_load`
# on empty databases to skip 800+ migrations on a cold install.
COPY --from=builder /app/src ./src
COPY --from=builder /app/baseline-sql ./baseline-sql
# Licencja BPP i licencje składników zewnętrznych. Stałe ścieżki: czyta je
# m.in. obraz maszyny wirtualnej (iplweb/bpp-vm) — nie przenoś ich.
COPY --from=builder /app/LICENSE ./LICENSE
COPY --from=builder /app/.third-party/THIRD_PARTY_LICENSES.txt \
     ./THIRD_PARTY_LICENSES.txt

# Sanity-check: zapisuje GIT_SHA do pliku, żeby `cat /app/.git-sha`
# w runtime od razu pokazywał commit, na podstawie którego zbudowano obraz.
# Diagnozuje sytuacje, w których pull tagu zwraca nieoczekiwaną treść
# (np. nie ten PR/branch). Pisane PO wszystkich `COPY --from=builder`,
# żeby nie zostało nadpisane.
RUN echo "${GIT_SHA}" > /app/.git-sha
