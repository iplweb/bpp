# JIT PostgreSQL w BPP

**Stan (grudzień 2026):** produkcja działa z `jit = off`. Ustawia to bpp-deploy
(PR 91, „PostgreSQL: jit = off domyślnie”; opis i warunki powrotu w bpp-deploy:
`docs/konfiguracja/postgresql.md#jit`). Baza testowa ma JIT wyłączony od dawna
(`docker/test-db/test-fast.sql`).

## Dlaczego wyłączony

PostgreSQL włącza JIT (kompilację zapytania przez LLVM), gdy *szacowany* koszt
przekroczy `jit_above_cost` (100 000). Zapytania BPP trwają zwykle kilkadziesiąt
milisekund, a planer potrafi ich koszt mocno przeszacować. Wtedy kompilacja trwa
dłużej niż samo zapytanie.

Pomiar `manage.py pomiar_jit` na kopii bazy UMLub (PostgreSQL 18, pusty cache):

| Strona / raport | Bez JIT | Z JIT |
|---|---|---|
| Lista autorów | 243 ms | 478 ms |
| Lista źródeł, rok, strona autora, jednostka | bez różnicy | |
| Admin: wyszukiwanie autora, listy publikacji | bez różnicy | |
| Raport ewaluacji (46 zapytań, w tym jedno 2 s) | SQL 2068 ms | SQL 2065 ms |
| Raport slotów uczelni (zadanie Celery) | 8,1 s | 8,0 s |

JIT włączył się tylko w dwóch zapytaniach listy autorów (literki alfabetu i liczba
autorów): ok. 90 ms pracy i 110–120 ms kompilacji. W raportach nie włączył się ani
razu.

## Pomiar: `manage.py pomiar_jit`

```bash
uv run bin/run-site-manage.py pomiar_jit                      # kopia bazy w run-site
uv run bin/run-site-manage.py pomiar_jit --tylko raport --prog-ms 0
```

Komenda otwiera typowe strony i raporty jako superużytkownik, przy pustym cache
(jak pierwsze wejście po edycji danych). Mierzy:

- autora i jednostkę z największą liczbą prac;
- raporty ewaluacji i slotów za lata `--od-roku`–`--do-roku`.

Zbiera ich zapytania SQL i każde dłuższe niż `--prog-ms` odtwarza
`--powtorzen` razy z `SET jit = on` i `SET jit = off`. Czas samej kompilacji
odczytuje z `EXPLAIN (ANALYZE)`. Mierzy też czas całej strony lub raportu w obu
trybach. To, co raport slotów uczelni zapisuje w bazie, jest wycofywane.

Mierz na kopii bazy największego klienta, przy wolnej maszynie. Komendę da się
uruchomić także na serwerze (`docker compose exec appserver …`), ale obciąża bazę
jak kilkunastu użytkowników z ciężkimi raportami, więc tylko poza godzinami pracy.

## Kiedy wrócić do tematu

Pomiar powtórz, gdy zajdzie któraś z tych zmian:

1. **Nowa wersja główna PostgreSQL** na serwerach klientów.
2. **Nowy raport lub zadanie liczone jednym dużym zapytaniem SQL**: agregaty po
   całej bibliografii, raport ewaluacji lub slotów przepisany na SQL zbiorczy,
   widoki zmaterializowane, eksporty liczone w bazie.
3. **Klient wielokrotnie większy od UMLub.**

**Warunek włączenia:** co najmniej 20% zysku na całej operacji, na którą ktoś czeka,
i przy tym nie więcej niż 10% pogorszenia na stronach publicznych i w module
redagowania.

**Jak włączać:**

- **Najpierw punktowo w kodzie:** `SET LOCAL jit = on` w transakcji tego jednego
  raportu, któremu JIT pomaga. Na przykład
  `with transaction.atomic(): cursor.execute("SET LOCAL jit = on"); …`.
- **Globalnie (bpp-deploy) tylko z wysokim progiem**, np. `jit_above_cost = 5000000`.

## Przy okazji pomiaru

Dwa wyniki warte osobnej poprawki, niezależnie od JIT:

- **Raport ewaluacji:** ma jedno zapytanie trwające ok. 2 s. Planer szacuje jego
  koszt poniżej progu JIT, więc problemem jest sam plan zapytania, nie JIT.
- **Strona jednostki z największą liczbą prac:** na kopii UMLub ok. 1,25 s przy
  pustym cache.
