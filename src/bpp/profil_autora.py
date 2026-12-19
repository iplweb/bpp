"""Profil autora: rejestr sekcji + rozwiązywanie układu w PASY.

Podstrona autora to ciąg PASÓW: pas na całą szerokość albo kilka sekcji
obok siebie. Każda sekcja rejestru ma SZEROKOŚĆ (``"cala"``, ``"dwie_trzecie"``,
``"pol"``, ``"trzecia"``); pasy powstają z kolejności sekcji — kolejne
sekcje węższe od całej wypełniają pas (np. ½+½, ⅓+⅔, ⅔+⅓, ⅓+⅓+⅓), sekcja
„cała” zaczyna nowy pas, a niepełny pas (np. samotna „pół”, bo sąsiad jest
pusty) rozciąga swoje sekcje proporcjonalnie na całą szerokość. Dzięki temu dziura po krótszej sekcji
może powstać najwyżej wewnątrz jednej pary, a nie na pół strony — jak przy
dwóch niezależnych kolumnach. Parowanie robi tag ``pasy_profilu`` dopiero po
wyrenderowaniu sekcji, więc puste sekcje nie zajmują połówki.

Administrator ustawia kolejność, szerokość, widoczność i (gdzie ma to sens)
limit pozycji — per-Uczelnia (system bywa multi-uczelniany). Układ trzymany
jest w ``Uczelnia.uklad_profilu_autora`` (JSON, lista pozycji ``{klucz,
szerokosc, widoczna, limit}``). Dodanie nowej sekcji to zmiana kodu, bez
migracji danych — ``rozwiaz_uklad`` dokleja sekcje nieobecne w zapisanej
konfiguracji z ich domyślnymi ustawieniami.

Back-compat: zapisy z czasów kolumn (``kolumna`` zamiast ``szerokosc``) i
klucze sekcji scalonych w grupy (np. ``biogram`` → ``wizytowka``) są
tolerowane — ``waliduj_uklad`` odrzuca nieznane klucze i uzupełnia brakującą
szerokość domyślną z katalogu.

Ten moduł jest czysty (nie importuje modeli), więc można go bezpiecznie używać
w formularzach i adminie. Budowanie danych sekcji (zapytania) jest w
``bpp.profil_autora_dane``.
"""

from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

# --- Szerokości ------------------------------------------------------------

SZEROKOSC_POL = "pol"
SZEROKOSC_CALA = "cala"
SZEROKOSC_TRZECIA = "trzecia"
SZEROKOSC_DWIE_TRZECIE = "dwie_trzecie"
SZEROKOSCI = (
    SZEROKOSC_POL,
    SZEROKOSC_CALA,
    SZEROKOSC_TRZECIA,
    SZEROKOSC_DWIE_TRZECIE,
)

#: Liczba kolumn siatki (z 12) zajmowana przez sekcję danej szerokości.
KOLUMN_W_PASIE = 12
KOLUMNY_SZEROKOSCI = {
    SZEROKOSC_CALA: KOLUMN_W_PASIE,
    SZEROKOSC_DWIE_TRZECIE: 8,
    SZEROKOSC_POL: 6,
    SZEROKOSC_TRZECIA: 4,
}

# --- Klucze sekcji: bloki szablonowe (bez buildera danych) ------------------

# Zdjęcie + biogram + opis — jedna karta „kim jest autor”.
KLUCZ_WIZYTOWKA = "wizytowka"
# Jednostka, historia zatrudnienia, dyscypliny, stopnie, identyfikatory —
# jedna karta; osobno byłyby to drobne karty parowane po dwie.
KLUCZ_AFILIACJA = "afiliacja"
KLUCZ_METRYKI = "metryki"
KLUCZ_RADON = "radon_osiagniecia"
KLUCZ_CYTOWANIA = "cytowania"
KLUCZ_WYSZUKIWARKA = "wyszukiwarka"
KLUCZ_RAPORT = "raport"
KLUCZ_EKSPORT = "eksport"

# --- Klucze sekcji: data-driven (builder w profil_autora_dane) --------------

KLUCZ_PODSUMOWANIE = "podsumowanie"
# Wykresy w latach (publikacje / punkty MNiSW / IF) — jeden pas, obok siebie.
KLUCZ_WYKRESY = "wykresy"
KLUCZ_STATYSTYKI_CHARAKTER = "statystyki_charakter"
KLUCZ_WSPOLAUTORZY = "wspolautorzy"
KLUCZ_NAJLEPSZE_PK = "najlepsze_pk"
KLUCZ_NAJLEPSZE_IF = "najlepsze_if"
KLUCZ_NAJNOWSZE_ARTYKULY = "najnowsze_artykuly"
KLUCZ_NAJNOWSZE_ZWARTE = "najnowsze_zwarte"
KLUCZ_OSTATNIO_EDYTOWANE = "ostatnio_edytowane"
KLUCZ_DYSCYPLINY = "dyscypliny"
KLUCZ_ZRODLA = "zrodla"
KLUCZ_PUNKTY_LATA = "punkty_lata"
KLUCZ_WYBRANE_PUBLIKACJE = "wybrane_publikacje"
# FD 697: zaakceptowane, publicznie widoczne osiągnięcia artystyczne.
KLUCZ_OSIAGNIECIA_ARTYSTYCZNE = "osiagniecia_artystyczne"

# --- Limity list -----------------------------------------------------------

DOZWOLONE_LIMITY = (5, 10, 20, 30, 50)
DOMYSLNY_LIMIT = 10
# Listy prac stoją parami — krótkie (5), żeby pary miały podobną wysokość,
# a strona nie ciągnęła się ekranami list.
LIMIT_LIST_PRAC = 5


@dataclass(frozen=True)
class TypSekcji:
    klucz: str
    nazwa: str
    szerokosc: str = SZEROKOSC_POL
    ma_limit: bool = False
    # Domyślna liczba pozycji (tylko sekcje ``ma_limit``); także wartość
    # zastępcza, gdy zapisany limit jest spoza ``DOZWOLONE_LIMITY``.
    domyslny_limit: int = DOMYSLNY_LIMIT
    domyslnie_widoczna: bool = True
    # Sekcje „tylko-szablonowe” nie mają buildera danych (czytają ``autor`` /
    # ``uczelnia`` / ``raport_links`` z kontekstu strony). Nie są pomijane przy
    # braku danych — partial sam się bramkuje (``{% if %}``), a pusty wynik
    # renderowania odrzuca dopiero tag ``pasy_profilu``.
    template_only: bool = False
    # Czy sekcję owinąć kartą (tło + ramka, równa wysokość w parze). Bez karty:
    # sekcje, które same są „kartami” (kafle podsumowania, wyszukiwarka).
    karta: bool = True
    # Sekcja „cała”, która może też stanąć w połówce: gdy tuż przed nią
    # została samotna sekcja „pół” (np. afiliacja bez biogramu), dobiera się
    # do niej w parę zamiast zostawiać ją rozciągniętą na cały pas. Szablon
    # musi się dopasowywać do szerokości (wykresy: CSS grid auto-fit).
    elastyczna: bool = False
    # Minimalna liczba prac autora (widocznych dla oglądającego), przy której
    # sekcja ma sens. Poniżej ``przygotuj_sekcje`` ją pomija — np. wyszukiwarka
    # prac przy jednej pracy albo raport i eksport autora bez prac.
    min_prac: int = 0

    @property
    def template(self):
        return f"browse/autor_sekcje/{self.klucz}.html"


# Kanoniczny porządek domyślny = domyślny układ strony (pary dobrane tak, by
# sąsiedzi mieli podobną wysokość). Dyscypliny / źródła / punkty w latach /
# wybrane publikacje istnieją w rejestrze, ale domyślnie są wyłączone.
KATALOG_SEKCJI = (
    TypSekcji(
        KLUCZ_PODSUMOWANIE,
        _("Podsumowanie dorobku w bazie danych"),
        SZEROKOSC_CALA,
        karta=False,
    ),
    TypSekcji(KLUCZ_WIZYTOWKA, _("Zdjęcie i biogram"), template_only=True),
    TypSekcji(KLUCZ_AFILIACJA, _("Afiliacja i identyfikatory"), template_only=True),
    TypSekcji(KLUCZ_WYKRESY, _("Wykresy w latach"), SZEROKOSC_CALA, elastyczna=True),
    TypSekcji(KLUCZ_STATYSTYKI_CHARAKTER, _("Statystyki wg charakteru")),
    TypSekcji(KLUCZ_WSPOLAUTORZY, _("Najczęstsi współautorzy"), ma_limit=True),
    TypSekcji(KLUCZ_CYTOWANIA, _("Cytowania"), template_only=True),
    TypSekcji(KLUCZ_METRYKI, _("Metryki ewaluacyjne"), template_only=True),
    # RAD-on ładuje się w przeglądarce i przy braku danych zostaje ukryty —
    # na całą szerokość, żeby ukryty nie zostawiał pustej połówki pary.
    # W karcie jak pozostałe sekcje (FD#712); pustą kartę po ukryciu sekcji
    # chowa CSS (`.autor-page__karta:has(...)` w _autor-bem.scss).
    TypSekcji(
        KLUCZ_RADON,
        _("Osiągnięcia (RAD-on)"),
        SZEROKOSC_CALA,
        template_only=True,
    ),
    TypSekcji(
        KLUCZ_WYSZUKIWARKA,
        _("Wyszukiwarka prac"),
        SZEROKOSC_CALA,
        template_only=True,
        karta=False,
        # Jedną pracę pokazuje już przycisk „Pokaż wszystkie prace (1)”.
        min_prac=2,
    ),
    TypSekcji(KLUCZ_RAPORT, _("Raport autora"), template_only=True, min_prac=1),
    TypSekcji(KLUCZ_EKSPORT, _("Eksport publikacji"), template_only=True, min_prac=1),
    TypSekcji(
        KLUCZ_NAJLEPSZE_PK,
        _("Najlepsze prace (punkty MNiSW)"),
        ma_limit=True,
        domyslny_limit=LIMIT_LIST_PRAC,
    ),
    TypSekcji(
        KLUCZ_NAJLEPSZE_IF,
        _("Najlepsze prace (Impact Factor)"),
        ma_limit=True,
        domyslny_limit=LIMIT_LIST_PRAC,
    ),
    TypSekcji(
        KLUCZ_NAJNOWSZE_ARTYKULY,
        _("Najnowsze artykuły"),
        ma_limit=True,
        domyslny_limit=LIMIT_LIST_PRAC,
    ),
    TypSekcji(
        KLUCZ_NAJNOWSZE_ZWARTE,
        _("Najnowsze książki / rozdziały"),
        ma_limit=True,
        domyslny_limit=LIMIT_LIST_PRAC,
    ),
    TypSekcji(
        KLUCZ_OSTATNIO_EDYTOWANE,
        _("Ostatnio edytowane"),
        SZEROKOSC_CALA,
        ma_limit=True,
        domyslny_limit=LIMIT_LIST_PRAC,
    ),
    # Pusta (autor bez osiągnięć artystycznych) — znika sama.
    TypSekcji(
        KLUCZ_OSIAGNIECIA_ARTYSTYCZNE,
        _("Osiągnięcia artystyczne"),
        SZEROKOSC_CALA,
        ma_limit=True,
    ),
    TypSekcji(KLUCZ_DYSCYPLINY, _("Udział dyscyplin"), domyslnie_widoczna=False),
    TypSekcji(
        KLUCZ_ZRODLA, _("Najczęstsze źródła"), ma_limit=True, domyslnie_widoczna=False
    ),
    TypSekcji(
        KLUCZ_PUNKTY_LATA, _("Punkty / sloty w latach"), domyslnie_widoczna=False
    ),
    TypSekcji(
        KLUCZ_WYBRANE_PUBLIKACJE,
        _("Wybrane publikacje"),
        SZEROKOSC_CALA,
        domyslnie_widoczna=False,
    ),
)

KATALOG_WG_KLUCZA = {t.klucz: t for t in KATALOG_SEKCJI}


def domyslny_uklad():
    """Zwróć domyślny układ (lista pozycji) — wszystkie sekcje katalogu."""
    return [
        {
            "klucz": t.klucz,
            "szerokosc": t.szerokosc,
            "widoczna": t.domyslnie_widoczna,
            "limit": t.domyslny_limit if t.ma_limit else None,
        }
        for t in KATALOG_SEKCJI
    ]


def waliduj_uklad(dane):
    """Oczyść surową konfigurację z JSON-a do listy poprawnych pozycji.

    Każda pozycja wynikowa ma schemat ``{klucz, szerokosc, widoczna, limit}``.
    - Odrzuca nieznane i zduplikowane klucze.
    - Koryguje ``szerokosc`` do ``SZEROKOSCI``; brak / nieznana → domyślna
      z katalogu (back-compat dla zapisów z ``kolumna`` zamiast szerokości).
    - Koryguje ``limit`` do dozwolonego (lub ``None`` dla sekcji bez limitu).
    Zachowuje kolejność wejścia.
    """
    if not dane:
        return []

    wynik = []
    widziane = set()
    for pozycja in dane:
        if not isinstance(pozycja, dict):
            continue
        klucz = pozycja.get("klucz")
        typ = KATALOG_WG_KLUCZA.get(klucz)
        if typ is None or klucz in widziane:
            continue
        widziane.add(klucz)

        szerokosc = pozycja.get("szerokosc")
        if szerokosc not in SZEROKOSCI:
            szerokosc = typ.szerokosc

        widoczna = bool(pozycja.get("widoczna", True))

        if typ.ma_limit:
            limit = pozycja.get("limit")
            if limit not in DOZWOLONE_LIMITY:
                limit = typ.domyslny_limit
        else:
            limit = None

        wynik.append(
            {
                "klucz": klucz,
                "szerokosc": szerokosc,
                "widoczna": widoczna,
                "limit": limit,
            }
        )

    return wynik


def doklej_brakujace(zapisany):
    """Uzupełnij zapisany układ o sekcje katalogu, których w nim nie ma.

    Brakująca sekcja trafia ZA swojego najbliższego poprzednika z katalogu,
    który jest już w układzie; gdy takiego nie ma — na początek. Dzięki temu
    nowa sekcja nie ląduje na samym dole stron uczelni, które zapisały układ
    wcześniej.
    """
    domyslne_wg_klucza = {p["klucz"]: p for p in domyslny_uklad()}
    pozycje = list(zapisany)
    klucze = [p["klucz"] for p in pozycje]
    poprzednik = None
    for typ in KATALOG_SEKCJI:
        if typ.klucz not in klucze:
            idx = klucze.index(poprzednik) + 1 if poprzednik in klucze else 0
            pozycje.insert(idx, domyslne_wg_klucza[typ.klucz])
            klucze.insert(idx, typ.klucz)
        poprzednik = typ.klucz
    return pozycje


def rozwiaz_uklad(uczelnia):
    """Zwróć WIDOCZNE sekcje w docelowej kolejności renderowania.

    Czyta układ z ``uczelnia.uklad_profilu_autora`` (``uczelnia`` może być
    ``None`` — wtedy układ domyślny). Sekcje nieobecne w zapisanej
    konfiguracji dokleja ``doklej_brakujace`` z domyślnymi ustawieniami
    (forward-compat dla nowo dodanych typów sekcji).

    Zwraca listę pozycji ``{klucz, nazwa, template, szerokosc, limit,
    template_only, karta, elastyczna, min_prac}``. Parowanie w pasy robi tag
    ``pasy_profilu``.
    """
    zapisany = waliduj_uklad(getattr(uczelnia, "uklad_profilu_autora", None))
    wynik = []
    for pozycja in doklej_brakujace(zapisany):
        if not pozycja["widoczna"]:
            continue
        typ = KATALOG_WG_KLUCZA[pozycja["klucz"]]
        wynik.append(
            {
                "klucz": typ.klucz,
                "nazwa": typ.nazwa,
                "template": typ.template,
                "szerokosc": pozycja["szerokosc"],
                "limit": pozycja["limit"],
                "template_only": typ.template_only,
                "karta": typ.karta,
                "elastyczna": typ.elastyczna,
                "min_prac": typ.min_prac,
            }
        )
    return wynik


def _rozloz_kolumny(szerokosci):
    """Rozciągnij szerokości (w kolumnach) niepełnego pasu na cały pas.

    Proporcjonalnie, w całych kolumnach; ostatnia sekcja dostaje resztę, żeby
    suma wynosiła dokładnie ``KOLUMN_W_PASIE``. Np. ``[6]`` → ``[12]``,
    ``[4, 4]`` → ``[6, 6]``, ``[4, 6]`` → ``[5, 7]``.
    """
    suma = sum(szerokosci)
    wynik = [round(w * KOLUMN_W_PASIE / suma) for w in szerokosci[:-1]]
    wynik.append(KOLUMN_W_PASIE - sum(wynik))
    return wynik


def zloz_pasy(sekcje):
    """Pogrupuj wyrenderowane (niepuste) sekcje w pasy.

    ``sekcje`` to lista dictów z kluczem ``szerokosc``. Zwraca listę pasów;
    pas to lista sekcji (kopie wejściowych dictów z dołożonym ``kolumny`` —
    ile z 12 kolumn siatki zajmuje sekcja na dużym ekranie).

    Kolejne sekcje węższe od całej wypełniają pas, póki mieszczą się w 12
    kolumnach (½+½, ⅓+⅔, ⅔+⅓, ⅓+⅓+⅓, ⅓+⅓ + … ). Sekcja, która się nie
    mieści, zaczyna nowy pas. Sekcja „cała” stoi sama — chyba że jest
    ``elastyczna`` i przed nią czeka niepełny pas: wtedy zajmuje w nim
    pozostałe miejsce. Niepełny pas (samotna „pół”, bo następna jest zwykłą
    „całą” albo to koniec strony) rozciąga swoje sekcje proporcjonalnie na
    całą szerokość.
    """
    pasy = []
    wiersz = []  # lista (sekcja, kolumny)

    def zamknij():
        if not wiersz:
            return
        kolumny = [k for _, k in wiersz]
        if sum(kolumny) != KOLUMN_W_PASIE:
            kolumny = _rozloz_kolumny(kolumny)
        pasy.append(
            [
                {**sekcja, "kolumny": k}
                for (sekcja, _), k in zip(wiersz, kolumny, strict=True)
            ]
        )
        wiersz.clear()

    for sekcja in sekcje:
        kolumny = KOLUMNY_SZEROKOSCI.get(sekcja["szerokosc"], KOLUMN_W_PASIE)
        zajete = sum(k for _, k in wiersz)

        if kolumny >= KOLUMN_W_PASIE:
            if wiersz and sekcja.get("elastyczna"):
                wiersz.append((sekcja, KOLUMN_W_PASIE - zajete))
                zamknij()
                continue
            zamknij()
            wiersz.append((sekcja, KOLUMN_W_PASIE))
            zamknij()
            continue

        if zajete + kolumny > KOLUMN_W_PASIE:
            zamknij()
        wiersz.append((sekcja, kolumny))
        if sum(k for _, k in wiersz) == KOLUMN_W_PASIE:
            zamknij()

    zamknij()
    return pasy
