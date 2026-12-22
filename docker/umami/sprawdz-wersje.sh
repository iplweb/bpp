#!/usr/bin/env bash
#
# Czy jest nowsze wydanie Umami niż to w zbuduj.sh? Wymaga `gh`.
#
#   docker/umami/sprawdz-wersje.sh                # tylko wypisz
#   docker/umami/sprawdz-wersje.sh --zgloszenie   # i załóż zgłoszenie w GH_REPO
set -euo pipefail

cd "$(dirname "$0")"
UPSTREAM=umami-software/umami
nasza="$(sed -n 's/^WERSJA=//p' zbuduj.sh)"
najnowsza="$(gh api "repos/$UPSTREAM/releases/latest" --jq .tag_name)"
najnowsza="${najnowsza#v}"

# Obie wartości muszą wyglądać jak wersja: pusty wynik nie może udawać „aktualne”.
for w in "$nasza" "$najnowsza"; do
    if ! [[ "$w" =~ ^[0-9]+(\.[0-9]+)+$ ]]; then
        echo "BŁĄD: nieczytelna wersja: '$w'" >&2
        exit 1
    fi
done

echo "Nasza wersja Umami: $nasza, najnowsze wydanie: $najnowsza"
if [ "$(printf '%s\n' "$nasza" "$najnowsza" | sort -V | tail -n 1)" = "$nasza" ]; then
    echo "Aktualna."
    exit 0
fi

echo "Jest nowsza wersja: https://github.com/$UPSTREAM/releases/tag/v$najnowsza"
[ "${1:-}" = "--zgloszenie" ] || exit 0

tytul="Umami $najnowsza: nowa wersja panelu statystyk (mamy $nasza)"
# Także zamknięte: zamknięcie zgłoszenia znaczy „tej wersji nie bierzemy”.
istnieje="$(gh issue list --state all --limit 1000 --json title \
    --jq "[.[] | select(.title | startswith(\"Umami $najnowsza:\"))] | length")"
if [ "$istnieje" != 0 ]; then
    echo "Zgłoszenie o tej wersji już było."
    exit 0
fi
gh issue create --title "$tytul" --body "Lista zmian (sprawdź poprawki bezpieczeństwa): https://github.com/$UPSTREAM/releases/tag/v$najnowsza

1. Zmień \`WERSJA\` i \`COMMIT\` w \`docker/umami/zbuduj.sh\`.
2. Uruchom workflow „Umami - obraz panelu statystyk”.
3. Podnieś wersję w bpp-deploy (\`docker-compose.statystyki.yml\`) i w atom-apoz (\`docker-compose.yml\`)."
