# Zrzuty ekranu do dokumentacji i bazy wiedzy

Zrzuty z oznaczeniami (ramki, strzałki, podpisy) do instrukcji w `docs/`
i do artykułów bazy wiedzy Freshdesk robi skrypt
`bin/zrzuty/docs-screenshots.py`. Zrzutów **nie robimy ręcznie** — skrypt odtwarza
je jednym poleceniem, więc po zmianie interfejsu wystarczy go uruchomić
ponownie.

## Gdzie co leży

| Co | Gdzie |
|---|---|
| Pliki PNG | `docs/images/<sekcja>/<scenariusz>/NN-opis.png`, np. `docs/images/uzytkownik/moj-profil-autora/01-menu-konto.png` |
| Scenariusze (co klikamy, co oznaczamy) | `bin/zrzuty/scenariusze/`, jeden plik na artykuł; spis (nazwa → katalog obrazków, funkcja): słownik `SCENARIOS` w `scenariusze/rejestr.py` |
| Narzędzia (ramki i strzałki, logowanie, kadry, menu, dane demo) | `bin/zrzuty/narzedzia/` |
| Uruchamianie | `bin/zrzuty/docs-screenshots.py` |
| Publiczny adres obrazka | `https://iplweb.github.io/bpp/images/<sekcja>/<scenariusz>/NN-opis.png` |

Obrazki są **jedno źródło** dla dokumentacji i bazy wiedzy: strona w
`docs/` osadza je ścieżką względną, a artykuł we Freshdesku linkuje ten sam
plik z GitHub Pages (`<img src="https://iplweb.github.io/bpp/images/…">`).

!!! warning "Nie przenoś i nie zmieniaj nazw plików bez sprawdzenia Freshdesku"
    Artykuły bazy wiedzy linkują obrazki po pełnym adresie. Po zmianie
    ścieżki obrazek w artykule **po cichu przestaje się wyświetlać**.
    Nowa wersja zrzutu = nadpisanie pliku pod tą samą nazwą.

## Reguły

**Dane.** Wyłącznie dane demo (`create_demo_data`), nigdy zrzut bazy
klienta — na obrazku nie może się znaleźć prawdziwe nazwisko, uczelnia ani
adres. Domyślnie motyw **Trylogia**
(`--motyw trylogia`) z flagą
**`--bez-prefiksu`** — bez niej nazwy mają przedrostek „Demo —”, który na
zrzucie wygląda jak błąd.

**Konto.** Zrzuty z punktu widzenia użytkownika robimy na **zwykłym**
koncie demo `olenka` (bez `is_staff`/`is_superuser`), powiązanym z
autorem. Konto admina pokazuje pozycje menu, których zwykły użytkownik nie
ma (np. „zaloguj jako inny użytkownik”). Zrzuty dla redaktora/administratora
— na koncie z odpowiednią grupą, nie na superuserze, chyba że opisujemy
funkcję wyłącznie dla superusera.

**Przeglądarka.** Okno 1280×800, `device_scale_factor=2` (ostre na
ekranach HiDPI), język polski. Pełny Chromium (`channel="chromium"`), nie
„headless shell” — tylko on respektuje `--lang=pl`, inaczej natywne
kontrolki mówią „Choose File” zamiast „Wybierz plik”. Baner ciasteczek
zamykamy przed zrzutem.

**Oznaczenia** — jeden styl na wszystkich zrzutach:

- kolor `#e8173c`; ramka 4 px z zaokrągleniem wokół elementu,
- zakrzywiona strzałka 5 px z grotem, **z cieniem**,
- podpis pogrubiony, w **białej ramce z cieniem** — czytelny na każdym tle,
- kroki numerujemy w podpisach („1. konto”, „2. mój profil”), gdy kolejność
  ma znaczenie,
- oznaczenia są rysowane **w stronie** (nakładka SVG) i przypięte do
  selektorów CSS elementów — nie do współrzędnych. Po zmianie układu strony
  same trafiają we właściwe miejsce,
- podpis nie może zasłaniać tekstu ani innej ramki. Kierunek strzałki
  (`arrow`: `left`/`right`/`above`/`below`) i przesunięcie podpisu
  (`dx`/`dy`) dobieramy tak, żeby podpis stał w pustym miejscu.

**Adresy.** Na zrzutach nie może być `localhost:PORT`. Skrypt podstawia
lokalny BPP pod adres `https://bpp.twoja-uczelnia.pl` (`PUBLIC_BPP`,
funkcja `proxy_public_bpp`) wszędzie tam, gdzie adres serwera widać na
ekranie — np. w kodzie do wklejenia.

**Strona „u klienta”.** Gdy trzeba pokazać efekt na zewnętrznej stronie
(np. widget publikacji), używamy wymyślonej strony z motywu demo
(`EXAMPLE_PAGE` w `scenariusze/widget_publikacji.py`, adres `https://katedra.example`), nigdy strony
prawdziwej uczelni.

**Element daleko na stronie.** Gdy klikany element jest np. na samym dole
długiej strony, sam wycinek nie mówi, *gdzie* go szukać. Robimy wtedy jeden
obrazek z dwóch kadrów — góra strony (żeby było wiadomo, jaka to strona),
„rozdarcie” z podpisem (np. „przewiń na sam dół strony”), potem fragment
z oznaczonym elementem. Służy do tego funkcja `stitch()`
z `bin/zrzuty/narzedzia/kadry.py`.

**Kadr.** Tylko fragment, o którym mowa w tekście (`clip=`), chyba że zrzut
pokazuje cały formularz. Każdy zrzut **obejrzyj** po wygenerowaniu —
nakładające się podpisy i niedokończone animacje (rozwijane menu) widać
dopiero na obrazku.

## Artykuły w bazie wiedzy (Freshdesk)

Artykuł we Freshdesku to **zajawka** strony z `docs/`, nie jej kopia. Widżet
pomocy wyświetla go w małym okienku, więc:

- początek instrukcji — **gdzie kliknąć**, **skąd skopiować** — do
  pierwszego istotnego momentu; resztę zostawiamy dokumentacji,
- obrazki te same co w `docs/` (adres z GitHub Pages), w krokach, których
  dotyczą; każdy owinięty w `<a href="…png" target="_blank" rel="noopener">`,
  żeby klik otwierał pełny rozmiar w nowym oknie,
- **bez uwag technicznych** — parametrów, klas CSS, stylów, szczegółów
  konfiguracji; te zostają w `docs/`,
- na końcu, pogrubiony, zawsze ten sam odnośnik do strony w dokumentacji
  (`target="_blank"`): **„Ciąg dalszy w dokumentacji systemu. Kliknij
  tutaj”**,
- bez emoji — Freshdesk zamienia je na „?”,
- przy zapisie przez API zawsze `status: 2` (inaczej zmiana zostaje
  szkicem), a potem sprawdzenie na publicznym portalu.

## Jak wygenerować

### Wszystkie zrzuty jednym poleceniem

```bash
uv run playwright install chromium      # raz na maszynie
uv run python bin/zrzuty/docs-screenshots-wszystko.py
```

Skrypt sam stawia `run-site` na losowym porcie, buduje dane demo motywu
„trylogia” i konta, uruchamia `bin/zrzuty/dane/*.py` we właściwej kolejności,
zapamiętuje potrzebne stany bazy i robi każdy scenariusz
z `bin/zrzuty/docs-screenshots.py` na **świeżej kopii** swojego stanu (scenariusze
zmieniające dane nie psują się nawzajem). Na końcu zatrzymuje to, co sam
uruchomił. Poczta jest wyłączona, a klient HTTP serwera kierowany na zamknięty
port — nic nie wychodzi na zewnątrz (wyjątek: `konfigurator-wygladu`, gdzie
przeglądarka pobiera czcionkę z Bunny Fonts). Całość trwa ok. 30 minut i zajmuje do
8 GB RAM; na współdzielonej maszynie zamknij ją w limicie:

```bash
systemd-run --user --scope -q --slice=pytest.slice -p MemoryMax=8G -- \
    uv run python bin/zrzuty/docs-screenshots-wszystko.py
```

Jeden albo kilka scenariuszy: podaj ich nazwy (`bin/zrzuty/docs-screenshots.py
--list`). Z `--zostaw` serwer i bazy zostają do Ctrl-C — do poprawiania
pojedynczego scenariusza przez `bin/zrzuty/docs-screenshots.py --base …`.

Potem obejrzyj wynik — stare obok nowych, w przeglądarce:

```bash
uv run python bin/zrzuty/docs-screenshots-galeria.py ~/zrzuty-bpp --arkusze
```

Galeria bierze stare obrazy z gita (`--wzgledem`, domyślnie HEAD), nowe
z `docs/images`; pokazuje stronę dokumentacji, w której obraz jest użyty,
i oznacza obrazy niezmienione. `--arkusze` dokłada arkusze stykowe PNG.

### Krok po kroku (ręcznie)

1. Postaw stack i bazę demo (szczegóły: [Dane demo](dane-demo.md)):

    ```bash
    uv run run-site run --no-browser --no-celery    # w tle; port z bannera
    source .run-site-env.sh
    export DJANGO_BPP_SKIP_DOTENV=1 DJANGO_BPP_DB_HOST=localhost \
           DJANGO_BPP_DB_PORT=$PGPORT DJANGO_BPP_DB_NAME=bpp \
           DJANGO_BPP_DB_USER=bpp DJANGO_BPP_DB_PASSWORD=password
    uv run python src/manage.py seed_default_dyscypliny
    uv run python src/manage.py create_demo_data --motyw trylogia --bez-prefiksu \
        --wydzialow 4 --jednostek-na-wydzial 3 --autorow 120 \
        --ile-ciaglych 600 --ile-zwartych 300 --zrodel 20 --wydawcow 8 \
        --seed 42 --bez-dodatkow --yes-i-am-sure --confirm-db bpp
    uv run python src/manage.py denorm_flush
    ```

    `--bez-dodatkow` trzyma dane takie, jak przy istniejących zrzutach
    (celowe duplikaty mogłyby np. przenieść pracę Aleksandry Billewicz
    na jej „duplikat”). Do zrzutów ekranów PBN, deduplikatorów czy
    dwudyscyplinowców pomiń tę flagę — patrz [Dane demo](dane-demo.md).

    Ustaw też `export LOGNAME=bpp`: import i przeliczenia zakładają konto
    techniczne `system-user-<login systemowy>`, a lista użytkowników trafia na
    zrzuty.

    `.run-site-env.sh` eksportuje tylko `DATABASE_URL`/`PG*`, a ustawienia
    BPP czytają `DJANGO_BPP_DB_*` — stąd drugi `export`.

2. Załóż konto demo powiązane z autorem:

    ```bash
    uv run python src/manage.py shell -c "
    from bpp.models import Autor, BppUser
    from password_policies.models import PasswordHistory
    a = Autor.objects.filter(imiona='Aleksandra', nazwisko='Billewicz').first()
    u, _ = BppUser.objects.get_or_create(username='olenka', defaults=dict(
        email='olenka@example.com', first_name='Aleksandra', last_name='Billewicz'))
    u.set_password('olenka'); u.autor = a; u.save()
    PasswordHistory.objects.create(user=u, password=u.password)
    "
    ```

    Hasło = login (`olenka`) — to lokalna baza demo, a hasło o wyglądzie
    „prawdziwego” zatrzymuje PR na skanerze sekretów (GitGuardian).
    Wpis w `PasswordHistory` jest potrzebny, inaczej polityka haseł
    przekierowuje świeże konto na zmianę hasła i zrzut pokazuje zły ekran.

    Dwa kolejne konta tak samo (hasło = login, wpis w `PasswordHistory`):
    **`rzedzian`** — bez powiązanego autora (zrzut „Brak powiązania
    z autorem”), **`krystyna`** — w grupie **„generowanie raportów”**
    (menu raporty/ewaluacja, raporty slotów).

3. Stan danych pod scenariusze. Generator nie wpisuje np. dyscyplin przy
   autorach prac (raporty slotów byłyby puste), nie tworzy duplikatów, plików
   zgłoszeń ani pracy z przyszłego roku. Dokładają to skrypty
   `bin/zrzuty/dane/*.py` (każdy opisuje w nagłówku, co robi). Uruchom je
   **w tej kolejności** — kilka z nich nadpisuje to, co ustawiają
   inne (np. `liczba-n-faq` zaczyna od wyzerowania przypisań do dyscyplin,
   `wyszukiwanie-precyzyjne` usuwa DOI co dziesiątej pracy):

    ```bash
    PIERWSZE="sloty liczba-n-faq wyszukiwanie-precyzyjne"
    RESZTA=$(ls bin/zrzuty/dane/*.py | sed 's|bin/zrzuty/dane/||; s|\.py$||' \
        | grep -vxF -e sloty -e liczba-n-faq -e wyszukiwanie-precyzyjne \
                    -e tabela-krzyzowa -e import-polon-liczba-n)
    for n in $PIERWSZE $RESZTA; do
        echo "== $n"
        uv run python src/manage.py shell < bin/zrzuty/dane/$n.py || break
    done
    uv run python src/manage.py denorm_flush
    ```

    Trzy scenariusze potrzebują innego stanu bazy — zrób dla nich osobne
    zrzuty bazy (krok 4):

    | Scenariusz | Stan bazy |
    |---|---|
    | `import-polon-liczba-n` | kroki 1–2 i tylko `bin/zrzuty/dane/import-polon-liczba-n.py`, potem na tej samej bazie `generuj_plik_polon_demo` (plik wskaż w `BPP_DOCS_PLIK_POLON`) |
    | `optymalizacja-ewaluacji` | kroki 1–2, `skrzetuski` (grupy „wprowadzanie danych” i „raporty”), tylko `bin/zrzuty/dane/sloty.py`, potem `denorm_flush`, `oblicz_metryki --okres 2022` i `ustaw_okres_zrzutow()` z `bpp.demo_data.zrzuty`. Po kliknięciu „Optymalizuj, odpinając sloty” zadanie czeka na przeliczenie punktów — w drugim terminalu uruchom `manage.py denorm_flush` |
    | `tabela-krzyzowa` | wszystkie skrypty, na końcu `bin/zrzuty/dane/tabela-krzyzowa.py` — rozkłada prace Aleksandry Billewicz na lata 2002–2026, więc psuje scenariusze pokazujące jej prace z lat 2022–2025 (np. `dwudyscyplinowcy`) |

    Skrypty wypisują, które obiekty wybrały. Scenariusze, które zmieniają
    dane (scalanie duplikatów, importy, przemapowania), opisują to
    w docstringu — po nich wracaj do zrzutu bazy z kroku 4.

4. Gotową bazę warto zrzucić (`pg_dump -Fc`) i następnym razem startować z
   niej: `uv run run-site run --from-dump <plik>` — kroki 1–3 odpadają.

5. Raz na maszynie: `uv run playwright install chromium`.
   Scenariusze, które przechodzą na stronę dokumentacji (np.
   `widget-publikacji` — generator kodu mieszka na GitHub Pages), wymagają
   zbudowanej dokumentacji: `mkdocs build` (katalog `site/`). Skrypt podstawia
   ją pod adres `https://iplweb.github.io/bpp/`, bo z prawdziwej strony HTTPS
   przeglądarka nie pozwoliłaby wczytać widgetu z lokalnego BPP po `http`.

6. Wygeneruj i obejrzyj:

    ```bash
    uv run python bin/zrzuty/docs-screenshots.py --list
    uv run python bin/zrzuty/docs-screenshots.py --base http://localhost:PORT moj-profil-autora
    ```

## Obiekty demo w scenariuszach (bez pk i nazw na sztywno)

Scenariusze **nie wpisują** identyfikatorów ani nazw obiektów (autorów,
jednostek, prac, czasopism, zgłoszeń). Klucze główne zależą od tego, czy baza
była już zapełniana, a nazwy jednostek i czasopism losuje generator z puli
motywu — po zmianie puli albo `--seed` zrzut z wpisanym `pk=1130` czy
„Klinika Jazdy Pancernej” po cichu pokazuje co innego albo pada.

Zamiast tego obiekty wybierają funkcje z `src/bpp/demo_data/zrzuty.py`.
Tych samych funkcji używają skrypty `bin/zrzuty/dane/*.py`, więc skrypt
przygotowujący dane i scenariusz zrzutu trafiają w **ten sam** obiekt.
Reguły wyboru:

- autorzy obowiązkowi motywu (Aleksandra Billewicz, Helena Kurcewicz,
  Andrzej Kmicic…) — po imieniu i nazwisku, bo motyw tworzy ich zawsze;
  Aleksandra Billewicz — przez konto `olenka`,
- poza tym pierwsze alfabetycznie obiekty spełniające warunek (np.
  „pierwsza alfabetycznie para imienników”, „obecna jednostka Aleksandry
  Billewicz”,
  „pierwsze alfabetycznie zgłoszenie monografii do obsługi”),
- obiekty tworzone przez skrypty — po tym, co skrypt ustawia (ISSN
  z wymyślonego wykazu, ORCID, stały tytuł),
- brak potrzebnych danych kończy się czytelnym komunikatem, który skrypt
  uruchomić.

Scenariusze działają w Playwright, poza ORM, więc `bin/zrzuty/docs-screenshots.py`
na starcie raz uruchamia `manage.py obiekty_demo_zrzutow` (osobny proces,
baza ze stosu `run-site` z plików `.dev_helpers_*`, chyba że ustawiłeś
`DJANGO_BPP_DB_*`) i dostaje JSON z pk, nazwami i adresami. W scenariuszu:
`demo("olenka", "url")`, `demo("import_pracownikow", "wydzial")` itd.
Obiekty są pobierane **przed** pierwszym scenariuszem — scenariusze, które
zmieniają dane, nie przesuwają wyboru w trakcie przebiegu.

Nowy obiekt do zrzutu = funkcja w `zrzuty.py` + klucz w `obiekty()` (i użycie
tej funkcji w skrypcie `bin/zrzuty/dane/*.py`, jeśli skrypt coś przy nim zmienia).
Teksty w `docs/` piszemy pod obiekty, które te reguły wybierają na świeżych
danych demo (patrz „Jak wygenerować”).

## Nowy scenariusz

1. Utwórz plik `bin/zrzuty/scenariusze/<nazwa_scenariusza>.py` z funkcją
   `def nazwa_scenariusza(page, base, out)` (wzór: `moj_profil_autora.py`).
   Stałe i funkcje potrzebne tylko temu scenariuszowi trzymaj w tym samym pliku.
2. Dopisz import i wpis w `SCENARIOS` w `bin/zrzuty/scenariusze/rejestr.py`.
   Kolejność wpisów to kolejność robienia zrzutów, więc nowy idzie na koniec.
3. W funkcji: przejdź na stronę, poczekaj na `networkidle` (i na koniec
   animacji, jeśli coś się rozwija), wywołaj `mark(page, [...])`, zrób
   `page.screenshot(...)`.
4. Uruchom `uv run ruff check bin/zrzuty` — brakujący import wyszedłby
   inaczej dopiero w trakcie robienia zrzutów.

Gotowe klocki są w `bin/zrzuty/narzedzia/`:

| Moduł | Co zawiera |
|---|---|
| `oznaczenia.py` | `mark()`, `page_box()`, `bottom_of()`, zakładki formularza |
| `kadry.py` | `shot()` (wycinek strony), `stitch()` (kilka kadrów w jednym) |
| `przegladarka.py` | `VIEWPORT`, `new_session()`, `login()`, baner ciasteczek |
| `formularze.py` | menu górne, `select2()`, sekcje formularzy, formularz uczelni |
| `dane_demo.py` | `demo()` i loginy kont (`DEMO_USER…`) |
| `adres_publiczny.py` | `PUBLIC_BPP`, `proxy_public_bpp()`, sesja REST API |
| `multiseek.py`, `konfigurator.py` | wyszukiwanie precyzyjne, konfigurator wyglądu |

Funkcję potrzebną drugiemu scenariuszowi przenieś do `narzedzia/`, zamiast
importować jeden scenariusz z drugiego.

Następnie osadź obrazki na stronie w `docs/` i — jeśli jest artykuł
w bazie wiedzy — podlinkuj je tam adresem z GitHub Pages **po** opublikowaniu
dokumentacji (budowa po pushu do `dev`).
