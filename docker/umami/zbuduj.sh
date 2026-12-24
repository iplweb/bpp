#!/usr/bin/env bash
#
# Obraz iplweb/bpp_umami: oficjalny kod Umami bez żadnych zmian, zbudowany
# z BASE_PATH=/umami. Gotowy obraz autorów działa tylko pod głównym adresem,
# a tej ścieżki nie da się ustawić przy starcie (Next.js wbudowuje ją w pliki).
#
#   docker/umami/zbuduj.sh          # obraz lokalny
#   docker/umami/zbuduj.sh --push   # publikacja w Docker Hub (robi to workflow
#                                   # „Umami - obraz panelu statystyk”)
#
# Nowa wersja: zmień WERSJA i COMMIT (git ls-remote … refs/tags/v<wersja>),
# opublikuj obraz, potem podnieś wersję w bpp-deploy
# (docker-compose.statystyki.yml).
set -euo pipefail

WERSJA=3.5.1
# Commit, nie sam tag: tag w cudzym repozytorium można przesunąć.
COMMIT=4ec811d74d063710dc8f1785b629e8f02fe2c92b
REPO=https://github.com/umami-software/umami.git
OBRAZ="iplweb/bpp_umami:$WERSJA"

case "${1:-}" in
    "") wynik=(--load) ;;
    --push) wynik=(--push) ;;
    *) echo "Użycie: $0 [--push]" >&2; exit 2 ;;
esac

# BUILDX_BUILDER w środowisku wybiera builder (np. z limitem pamięci).
docker buildx build "${wynik[@]}" \
    --platform "${PLATFORM:-linux/amd64}" \
    --build-arg BASE_PATH=/umami \
    --label "org.opencontainers.image.source=https://github.com/umami-software/umami" \
    --label "org.opencontainers.image.revision=$COMMIT" \
    --label "org.opencontainers.image.version=$WERSJA" \
    --label "org.opencontainers.image.licenses=MIT" \
    -t "$OBRAZ" "$REPO#$COMMIT"
echo "Gotowe: $OBRAZ"
