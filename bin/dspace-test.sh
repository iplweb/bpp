#!/usr/bin/env bash
# Jednorazowy DSpace do ręcznych testów integracji BPP ↔ DSpace.
#
#   bin/dspace-test.sh up      # start, konto admina, kolekcja testowa
#   bin/dspace-test.sh status  # adres, login, UUID kolekcji
#   bin/dspace-test.sh down    # zatrzymanie i usunięcie danych
#
# Zmienne: DSPACE_TEST_PORT (domyślnie 18080), DSPACE_TEST_VERSION (tag
# obrazów ghcr.io/iplweb/dspace-*, domyślnie 0.5.0-dspace10.2).
# Stan (hasło admina, UUID kolekcji) w .dspace-test/ (poza gitem).
set -euo pipefail

KATALOG="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE=(docker compose -p bpp-dspace-test -f "$KATALOG/docker/dspace-test/docker-compose.yml")
STAN="$KATALOG/.dspace-test"
PORT="${DSPACE_TEST_PORT:-18080}"
ENDPOINT="http://127.0.0.1:$PORT/server/api"
EMAIL="admin@bpp-test.invalid"

status() {
    if [ ! -f "$STAN/kolekcja" ]; then
        echo "Testowy DSpace nie jest przygotowany (bin/dspace-test.sh up)."
        return 1
    fi
    echo "REST:      $ENDPOINT"
    echo "Login:     $EMAIL"
    echo "Hasło:     w pliku $STAN/admin.pass"
    echo "Kolekcja:  $(cat "$STAN/kolekcja")"
}

case "${1:-}" in
up)
    "${COMPOSE[@]}" up -d --wait db solr backend
    mkdir -p "$STAN"
    chmod 700 "$STAN"
    if [ ! -f "$STAN/admin.pass" ]; then
        haslo="$(openssl rand -hex 12)"
        "${COMPOSE[@]}" exec -T backend /dspace/bin/dspace create-administrator \
            -e "$EMAIL" -f Admin -l Test -c pl -p "$haslo" >/dev/null
        (umask 077 && printf '%s\n' "$haslo" > "$STAN/admin.pass")
    fi
    if [ ! -f "$STAN/kolekcja" ]; then
        uv run --quiet python -I "$KATALOG/docker/dspace-test/przygotuj.py" \
            "$ENDPOINT" "$EMAIL" "$(cat "$STAN/admin.pass")" > "$STAN/kolekcja.tmp"
        mv "$STAN/kolekcja.tmp" "$STAN/kolekcja"
    fi
    status
    ;;
status)
    status
    ;;
down)
    "${COMPOSE[@]}" down -v
    rm -rf "$STAN"
    ;;
*)
    echo "Użycie: $0 up|status|down" >&2
    exit 2
    ;;
esac
