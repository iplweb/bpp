#!/usr/bin/env bash
# Usługi dla testów w CI: pobranie obrazów i start bazy z Redisem.
#
# Dwie rzeczy naraz, bo jedna nie czeka na drugą:
#   - w tle: obrazy usług, start db i redis, czekanie na gotowość
#     (Postgres ładuje w tym czasie baseline),
#   - na pierwszym planie: duży obraz test-runner.
# Po kolei kosztowało to każdy shard ok. 10 s więcej.
#
# Wymaga zmiennej COMPOSE_FILES (jak pozostałe kroki workflow testów).
set -euo pipefail

: "${COMPOSE_FILES:?ustaw COMPOSE_FILES (np. -f docker-compose.test.yml -f docker-compose.test.ci.yml)}"
LIMIT_STARTU_S=120

compose() {
    # shellcheck disable=SC2086  # COMPOSE_FILES to lista flag
    docker compose $COMPOSE_FILES "$@"
}

# Pull z ponowieniami: timeout rejestru to najczęstszy szum CI, nie regresja.
# Dopiero trwała porażka wywala krok.
pobierz() {
    local n=0
    until compose pull "$@"; do
        n=$((n + 1))
        if [ "$n" -ge 3 ]; then
            echo "pull $* nie powiódł się po $n próbach" >&2
            return 1
        fi
        echo "pull $* padł (próba $n), ponawiam za 10s..." >&2
        sleep 10
    done
}

czekaj_na() {
    local opis=$1
    shift
    until "$@"; do
        if [ "$SECONDS" -ge "$KONIEC" ]; then
            echo "$opis: brak gotowości po ${LIMIT_STARTU_S}s" >&2
            compose logs db redis >&2
            return 1
        fi
        echo "Czekam na: $opis"
        sleep 1
    done
}

uslugi() {
    # `|| return 1` jawnie: `set -e` nie działa w funkcji, której wynik
    # ktoś sprawdza.
    pobierz db redis motyw-kompilator || return 1
    compose up -d db redis || return 1
    KONIEC=$((SECONDS + LIMIT_STARTU_S))
    # `-h 127.0.0.1`: w trakcie ładowania baseline entrypoint Postgresa słucha
    # tylko na sockecie, więc pg_isready bez hosta zgłasza gotowość za wcześnie.
    czekaj_na PostgreSQL compose exec -T db pg_isready -h 127.0.0.1 -U bpp || return 1
    czekaj_na Redis compose exec -T redis redis-cli ping || return 1
}

uslugi &
pid_uslug=$!

kod=0
pobierz test-runner || kod=1
wait "$pid_uslug" || kod=1
exit "$kod"
