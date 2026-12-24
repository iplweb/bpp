# Redagowanie prac przez API i MCP — spec

!!! info "Status"
    Faza 1 (ten PR): wydawnictwa ciągłe i zwarte. Struktura (jednostki,
    wydziały) — osobny PR, na tych samych zasadach.

**Cel:** redaktor wkleja asystentowi AI (Claude, ChatGPT…) PDF pracy i pisze
„wrzuć mi to do bazy”. Asystent wyciąga z PDF-a metadane, pokazuje podgląd
(dopasowani autorzy, źródło, możliwe duplikaty), a po akceptacji tworzy
rekord i — jeśli klient potrafi przesłać plik — dołącza PDF jako element
repozytorium. Tą samą drogą poprawia istniejące rekordy, przegląda ich
historię i przywraca wcześniejsze wersje.

## 1. Zasady

1. **Zapis tylko przez `/api/v1/redakcja/`.** Narzędzia MCP (pakiet
   `bpp-mcp`) wołają te endpointy jak każdy inny klient. Uprawnienia,
   zakres uczelni i historia zmian są w jednym miejscu — w BPP.
2. **Podgląd → zastosuj.** Każda operacja zapisu ma dwa kroki. Bez
   `zatwierdz` serwer wykonuje operację w transakcji, którą wycofuje, i
   oddaje wynik („było → będzie”, ostrzeżenia) oraz `token`. Zapis wymaga
   `zatwierdz: true` i tego tokenu. Token (podpisany, ważny 1 h) wiąże:
   użytkownika, operację, treść żądania i stan rekordu
   (`ostatnio_zmieniony`) — zmiana treści albo równoległa edycja rekordu
   unieważnia go („zrób podgląd jeszcze raz”). Asystent nie zapisze więc
   niczego, czego wcześniej nie pokazał.
3. **Historia jak w adminie.** Każdy zapis to rewizja django-reversion
   z użytkownikiem tokenu, źródłem „API / MCP” (`ZRODLO_API`) i nazwą
   aplikacji OAuth, plus wpis `LogEntry`. Stan sprzed pierwszej zmiany jest
   zapisywany (`zapewnij_wersje_poczatkowa`), więc każdą zmianę z MCP da się
   cofnąć — z MCP albo z admina („Historia” → „Przywróć tę wersję”).
4. **Żadnego zgadywania.** Niejednoznaczny autor czy źródło nie jest
   wybierany po cichu: podgląd zwraca kandydatów i blokuje zatwierdzenie,
   dopóki asystent (po pytaniu użytkownika) nie poda konkretnego ID.

## 2. Kto może pisać

Wszystkie warunki naraz:

- uczelnia hosta ma włączony przełącznik **„REST API: redagowanie rekordów
  (zapis)”** (`Uczelnia.api_v1_redakcja`, nowa `GrupaApiV1.REDAKCJA`,
  domyślnie **wyłączony**) — plus, jak dla każdej grupy, główny wyłącznik
  API;
- użytkownik jest zalogowany i jest superużytkownikiem albo członkiem grupy
  „wprowadzanie danych” (`moze_wprowadzac_dane`) oraz ma uprawnienia
  modelowe `add_*`/`change_*` danego modelu;
- przy tokenie OAuth: token ma zakres **`write`**. Nowy zakres jest
  ogłaszany w metadanych (`scopes_supported: ["read", "write"]`), domyślnym
  zostaje `read`. Ekran zgody mówi wprost, czy aplikacja prosi o zapis.
  Token sprzed zmiany (sam `read`) dostaje czytelne 403 „zaloguj się
  ponownie i zezwól na zapis”;
- rekord (przy zmianie / historii / przywracaniu) należy do uczelni hosta
  (`scope_publikacje_do_uczelni`) — rekord innej uczelni to 404.

`ApiReadOnlyForBearerMiddleware` przestaje blokować wszystkie mutacje
bearerem: przepuszcza token z zakresem `write`, a i tak tylko pod
`/api/v1/redakcja/` (reszta API zostaje tylko do odczytu).

## 3. Endpointy

Prefiks `/api/v1/redakcja/`, `<typ>` ∈ `wydawnictwo_ciagle`,
`wydawnictwo_zwarte`.

| Metoda i ścieżka | Co robi |
|---|---|
| `GET pola/<typ>/` | Opis pól, które wolno ustawiać (typ, wymagane, słownik do wyboru wartości, pomoc). Asystent czyta to zamiast zgadywać nazwy pól. |
| `POST dopasuj/` | Dopasowanie bez zapisu: autorzy (nazwisko, imiona, ORCID), źródło (tytuł, ISSN), duplikaty (tytuł, rok, DOI). Zwraca kandydatów z pewnością. |
| `POST pdf/` | Metadane z PDF-a przez GROBID (multipart `plik` albo `plik_base64` + `nazwa_pliku`), w nazwach pól redakcji, plus wynik `dopasuj/` (wyłączany `dopasuj: false`). Bez zapisu. Każdy błąd — także „GROBID nie jest włączony” — to 400 z `bledy`, bo bpp-mcp oddaje modelowi tylko treść 4xx. |
| `POST <typ>/` | Utworzenie rekordu (pola + autorzy). |
| `POST <typ>/<id>/zmien/` | Zmiana pól i/lub listy autorów. |
| `POST <typ>/<id>/plik/` | Dołączenie pliku (PDF) jako `Element_Repozytorium`: multipart `plik` albo JSON `plik_base64` + `nazwa_pliku`. |
| `GET <typ>/<id>/historia/` | Wersje rekordu: kiedy, kto, źródło, komentarz. |
| `POST <typ>/<id>/przywroc/` | Przywrócenie wersji (ta sama logika co w adminie). |

Każdy `POST` przyjmuje `zatwierdz` (dom. `false`) i `token`.

### 3.1. Odpowiedź podglądu

```json
{
  "podglad": true,
  "mozna_zatwierdzic": true,
  "token": "…",
  "rekord": {"tytul_oryginalny": "…", "zrodlo": {"id": 12, "nazwa": "…"}, "…": "…"},
  "zmiany": [{"pole": "tom", "bylo": "3", "bedzie": "4"}],
  "autorzy": [{"kolejnosc": 0, "autor": {"id": 5, "nazwa": "Kowalski Jan"},
               "jednostka": {"id": 3, "nazwa": "…"}, "dyscyplina": null,
               "zapisany_jako": "Kowalski J.", "zmiana": "dodany"}],
  "opis_bibliograficzny": "…",
  "bledy": [],
  "ostrzezenia": ["Możliwy duplikat: …"]
}
```

`bledy` niepuste ⇒ `mozna_zatwierdzic: false` i brak `token`. Po zapisie:
`{"podglad": false, "id": …, "typ": …, "url": …, "url_admin": …,
"wersja": …}`.

### 3.2. Autorzy

Pozycja listy autorów: `autor` (ID) **albo** `nazwisko` + `imiona`
(+ opcjonalnie `orcid`) do dopasowania; dalej opcjonalnie `jednostka` (ID;
domyślnie aktualna jednostka autora, a gdy jej nie ma — jednostka obca
uczelni), `dyscyplina` (ID albo kod, np. `"3.2"`), `typ_odpowiedzialnosci`
(skrót, dom. `"aut."`), `zapisany_jako` (dom. „Nazwisko Imiona” z danych),
`afiliuje` (dom. jak w importerze: nie dla jednostki obcej). Autor spoza
bazy: `utworz_autora: true` — podgląd pokazuje, że powstanie nowy autor.

W `zmien/` lista `autorzy` (jeśli podana) jest **docelową, pełną listą**
w kolejności — serwer liczy różnicę (dodani, usunięci, zmienieni,
przesunięci). Pozycja z `id_autorstwa` (ID wiersza autorstwa) to istniejący
wiersz.

Zapis autorów idzie przez `dodaj_autora` (te same walidacje co w
importerze: afiliacja do jednostki, dyscyplina na rok pracy).

## 4. Podgląd w wycofywanej transakcji — granice

Podgląd uruchamia tę samą funkcję co zapis, w `transaction.atomic()`
zakończonym wyjątkiem-wartownikiem. Dzięki temu podgląd widzi triggery
(opis bibliograficzny, denormy) i walidację modeli dokładnie tak jak zapis.
Wycofanie obejmuje bazę i `on_commit`; nie obejmuje plików na dysku —
dlatego podgląd `plik/` **nie zapisuje** pliku, tylko sprawdza go (typ,
rozmiar, czy rekord istnieje).

Limit pliku: `REDAKCJA_MAKS_ROZMIAR_PLIKU` (dom. 50 MB); `plik_base64`
ograniczony dodatkowo przez rozmiar żądania.

## 5. MCP (`bpp-mcp` ≥ 0.5)

`BppClient` dostaje `post_json` (i multipart dla pliku; bez ponawiania —
POST nie jest idempotentny). Nowe narzędzia, każde z `readOnlyHint=False`
i opisem „najpierw podgląd, potem `zatwierdz` z tokenem po zgodzie
użytkownika”:

`redakcja_pola`, `redakcja_dopasuj`, `utworz_prace`, `zmien_prace`,
`dolacz_plik` (stdio: ścieżka lokalna; hostowane: base64),
`historia_pracy`, `przywroc_wersje_pracy`.

`analizuj_pdf` (`readOnlyHint=True`) woła `POST pdf/`. Serwer `/mcp`
wbudowany w BPP usuwa je z listy narzędzi, gdy `GROBID_URL` nie jest
ustawiony (`mcp_server.aplikacja._bez_narzedzi_niedostepnych`) — model nie
traci kroku na narzędzie, które i tak odpowie błędem.

Instrukcje serwera (`mcp_server/instrukcje.py`) opisują przepływ „wrzuć
PDF do bazy”: wyciągnij metadane → `redakcja_dopasuj` → `utworz_prace`
(podgląd) → pokaż użytkownikowi → `utworz_prace` z `zatwierdz` → opcjonalnie
`dolacz_plik`.

## 6. Poza zakresem fazy 1

Struktura (jednostki/wydziały), patenty i prace dyplomowe, usuwanie rekordów
(kosz) przez API, granty/streszczenia/nagrody, strona do wgrania pliku przez
przeglądarkę dla klientów, które nie umieją przesłać pliku.
