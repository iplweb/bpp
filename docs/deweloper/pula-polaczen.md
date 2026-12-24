# Czekanie na połączenie z bazą (pula)

Przy włączonej puli (`DJANGO_BPP_DB_POOL`) każdy proces appservera ma najwyżej
`DJANGO_BPP_DB_POOL_MAX_SIZE` połączeń z bazą. Gdy wszystkie są zajęte, żądanie
czeka w kolejce, a po `DJANGO_BPP_DB_POOL_TIMEOUT` (domyślnie 10 s) dostaje 503.
Pomiar (`django_bpp.pomiar_puli`) pokazuje kolejkę, zanim dojdzie do 503.

Działa tylko w produkcyjnym appserverze (gunicorn) z włączoną pulą. Czyta
liczniki, które pula prowadzi sama: nie bierze połączenia i nie pyta bazy.

## Linia w logu appservera

Raz na minutę z każdego procesu, tylko gdy żądania w tej minucie czekały łącznie
co najmniej 0,1 s albo któreś się nie doczekało:

```
[2026-12-23 10:15:00] [INFO] django_bpp.pomiar_puli: Czekanie na połączenie
z bazą w ostatniej minucie: 14 z 320 pobrań czekało, łącznie 6,3 s, nie
doczekało się 0; teraz pula 10/10, wolnych 0, w kolejce 2
```

| Fragment | Znaczenie |
|---|---|
| `14 z 320 pobrań czekało` | tyle razy nie było wolnego połączenia (jedno żądanie może pobierać połączenie więcej niż raz) |
| `łącznie 6,3 s` | suma czekania; tu średnio 0,45 s |
| `nie doczekało się 0` | tyle pobrań skończyło się błędem (zwykle 503) |
| `pula 10/10` | otwarte połączenia / maksimum procesu, w chwili pomiaru |
| `wolnych 0, w kolejce 2` | stan w chwili pomiaru |

Czekanie jest liczone, gdy się skończy. Jeśli trwało na przełomie minut, liczba
czekających i ich czas mogą trafić do dwóch kolejnych linii.

Czekanie poniżej 0,1 s pomijamy, bo pula liczy tak również samo otwarcie nowego
połączenia, np. po wymianie workera. Ostatni pomiar kończącego się procesu może
przepaść: zamykanie na niego nie czeka.

Pojedyncza linia, zwłaszcza po restarcie, nie jest powodem do działania.

## Ostrzeżenie w GlitchTipie

„Żądania czekają w kolejce po połączenie z bazą…” przychodzi, gdy przez 5 minut
z rzędu żądania wszystkich procesów czekały łącznie co najmniej 5 s w każdej
minucie. Najwyżej jedno na 15 minut na instalację. Progi to stałe na początku
`src/django_bpp/pomiar_puli.py`. Sumy minut są w Redisie, więc wymiana workera
nie przerywa liczenia.

Co zrobić:

1. Sprawdź, co zajmuje połączenia: wolne zapytania (`pg_stat_activity`), ciężki
   raport, nalot robotów (log nginksa).
2. Jeśli ruch jest zwykły, a baza ma zapas, zwiększ `DJANGO_BPP_DB_POOL_MAX_SIZE`.
   Maksimum × liczba workerów (`WEB_CONCURRENCY`) musi się zmieścić w limitach
   pgbouncera i `max_connections` PostgreSQL razem z Celery.

„Wyczerpana pula połączeń z bazą — serwer odpowiada 503” to osobne, późniejsze
ostrzeżenie: ktoś już zobaczył stronę błędu. Pojawia się od pierwszego takiego
przypadku, także przy krótkim zatorze.
