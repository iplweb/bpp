#!/bin/sh -e

export PGUSER="${DJANGO_BPP_DB_USER}"
export PGHOST="${DJANGO_BPP_DB_HOST}"
export PGPORT="${DJANGO_BPP_DB_PORT}"
export PGPASSWORD="${DJANGO_BPP_DB_PASSWORD}"

cd /app

# Czekaj na zaleznosci (baza, Redis). Demon Dockera po restarcie hosta podnosi
# kontenery naraz, bez kolejnosci z depends_on - wiec czekamy tutaj, po cichu,
# zamiast konczyc sie tracebackiem i restartowac w kolko. Dziala tez bez DNS.
# W tle + `wait`, zeby SIGTERM (docker stop) przerwal czekanie od razu: sh jako
# PID 1 obsluguje trap dopiero po zakonczeniu polecenia pierwszoplanowego.
# Patrz src/django_bpp/czekaj_na_zaleznosci.py (BPP_CZEKAJ_*).
trap 'exit 143' TERM INT
python src/django_bpp/czekaj_na_zaleznosci.py --redis --baza &
wait $! || exit 1
trap - TERM INT

# Komunikat INFO „Serwer startuje” w GlitchTipie/Rollbarze. W tle i bez wpływu
# na start. Pozostałe dwa („przyjmuje połączenia”, „wyłącza się”) wysyła
# gunicorn_conf.py. Bez skonfigurowanego monitoringu nic nie wysyła.
(
    python src/manage.py zglos_start_serwera \
        || echo "  [bg] UWAGA: zglos_start_serwera nie powiodlo sie."
) &

# === PHASE 1: Migration (BLOCKING) ===
# baseline_load fast-imports baseline.sql on an empty DB (no-op
# otherwise); migrate then applies the small delta of newer migrations.
echo "Loading baseline (no-op on non-empty DB)..."
python src/manage.py baseline_load || true
echo "Database migrations..."
python src/manage.py migrate
echo "Migrations done."

# === PHASE 2: Background tasks ===
# Static files contract (patrz CLAUDE.md):
#  - builder stage collectstatic'uje do `/app/staticroot.baked` (read-only
#    w obrazie) — runtime NIE odpala collectstatic od nowa, bo to dokladnie
#    ten sam wynik (bez node_modules YarnFinder zwraca pusta liste, wiec
#    output byłby identyczny). `cp -rf` ponizej jest funkcjonalnym
#    zamiennikiem: `.baked` to gotowy output collectstatic.
#  - `$STATIC_ROOT` moze byc overridowane przez deployment (np. bpp-deploy
#    mountuje named volume na `/staticroot`). cp honoruje te zmienna.
#  - `cp -rf` (nie `-u`!) ZAWSZE nadpisuje pliki istniejace w `.baked`.
#    Wczesniej bylo `cp -ru`, ale to puapka: mtime w `.baked` pochodzi z
#    czasu `grunt build` w buildzie obrazu, a mtime na volume z czasu
#    poprzedniego cp przy starcie kontenera. Jesli poprzedni restart byl
#    pozniej niz grunt build w nowym obrazie (typowy przypadek przy szybko
#    nastepujacych po sobie deployach), `-u` skipowal kopiowanie i volume
#    zostawal ze starymi plikami. `-f` to eliminuje.
#  - Pliki ktorych nie ma w `.baked` (tenant-specific zmiany, np. custom
#    branding wgrany post-deploy do podkatalogu nie objetego standardowym
#    collectstatic) nadal przetrwaja, bo cp nie kasuje plikow spoza zrodla.
echo "Starting background tasks..."
(
    if [ -d /app/staticroot.baked ]; then
        echo "  [bg] seeding STATIC_ROOT=$STATIC_ROOT z /app/staticroot.baked..."
        mkdir -p "$STATIC_ROOT"
        cp -rf /app/staticroot.baked/. "$STATIC_ROOT/"
        echo "  [bg] seed done."
    else
        echo "  [bg] UWAGA: /app/staticroot.baked nie istnieje — obraz przed"
        echo "  [bg] wprowadzeniem static files contract. Fallback:"
        echo "  [bg] uruchamiam collectstatic tradycyjnie."
        python src/manage.py collectstatic --noinput -v0 --traceback
    fi

    # Migracja wyglądu: motywy z konfiguratora zbudowane w starszej wersji
    # BPP przebudowują się z zapisanych ustawień (bpp/motyw_kompilator.py,
    # V8). Po seedzie STATIC_ROOT, bo kompilator czyta z niego dart-sassa
    # i źródła SCSS. Błąd nie zatrzymuje kontenera — stary CSS zostaje.
    echo "  [bg] odswiez_motywy..."
    python src/manage.py odswiez_motywy \
        || echo "  [bg] UWAGA: odswiez_motywy nie powiodlo sie (stary motyw zostaje)"

    echo "  [bg] compress..."
    python src/manage.py compress -v0 --force --traceback
    echo "  [bg] compress done."

    # Prekompresja gzip wyjscia django-compressora ($STATIC_ROOT/CACHE,
    # patrz COMPRESS_ROOT + COMPRESS_OUTPUT_DIR w settings/base.py).
    # Reszta staticow ma `.gz` juz w obrazie (R16 w docker/bpp_base/Dockerfile),
    # ale CACHE/ powstaje DOPIERO TERAZ, w runtime — build-time go nie widzial.
    # To realny ruch: bare.html pakuje bundle.js (786 KB) w {% compress js %},
    # wiec przegladarka pobiera CACHE/js/output.<hash>.js, a nie plik z .baked.
    #
    # Nieaktualny `.gz` nie grozi: compressor nazywa wyjscie content-hashem,
    # wiec zmiana tresci = nowa nazwa pliku, a nie nadpisanie starej.
    #
    # Bledu NIE eskalujemy (skrypt leci z `sh -e`) — brak `.gz` degraduje sie
    # miekko do `gzip on` w locie, a to nie powod, zeby nie wstal serwis.
    # Logujemy za to glosno, bo inaczej regresja byla by niewidoczna.
    if [ -d "$STATIC_ROOT/CACHE" ]; then
        echo "  [bg] gzip CACHE..."
        if find "$STATIC_ROOT/CACHE" -type f -size +1000c \
                \( -name '*.js' -o -name '*.css' \) \
                -exec gzip -9 -k -f {} +; then
            echo "  [bg] gzip CACHE done."
        else
            echo "  [bg] UWAGA: prekompresja CACHE nie powiodla sie —"
            echo "  [bg] nginx spadnie na gzip w locie (wolniej, ale dziala)."
        fi
    fi

    echo "  [bg] generate_500_page..."
    python src/manage.py generate_500_page
    echo "  [bg] generate_500_page done."

    echo "  [bg] All background tasks completed."
) &

# === PHASE 3: Start server (immediately) ===
if [ "$ENABLE_AUTORELOAD_ON_CODE_CHANGE" = "1" ] || \
   [ "$ENABLE_AUTORELOAD_ON_CODE_CHANGE" = "true" ]; then
    # Dev: uvicorn --reload (recykling przy zmianie kodu i tak restartuje proces,
    # więc problem nieograniczonego wzrostu RSS nie występuje).
    echo "Auto-reload ENABLED — uvicorn --reload"
    exec uvicorn --host 0 --port 8000 --reload \
        --reload-dir /app/src \
        --log-config /uvicorn_log_config.json \
        django_bpp.asgi:application
else
    # Prod: gunicorn + UvicornWorker z recyklingiem (--max-requests w configu).
    # uvicorn samodzielnie nie recykluje workera, więc RSS rósł bez ograniczeń;
    # gunicorn master gracefully restartuje workera po N żądaniach. Patrz
    # docker/appserver/gunicorn_conf.py.
    echo "Auto-reload DISABLED — gunicorn + UvicornWorker (recykling)"
    exec gunicorn django_bpp.asgi:application \
        --config /gunicorn_appserver_conf.py
fi
