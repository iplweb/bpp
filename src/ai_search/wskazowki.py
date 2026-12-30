"""Wskazówki: odpowiedź na pytanie „jak to zrobić w BPP”, „gdzie to jest”.

Model językowy nie pisze nazw pozycji menu ani adresów. Wybiera klucze z katalogu
``STRONY``, a ścieżkę w menu, adres i informację, że strona jest dla tej osoby
niedostępna, dopisuje BPP: tymi samymi warunkami, którymi rządzi się menu.

Dłuższe instrukcje pochodzą z dokumentacji (``ai_search.dokumentacja``).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from pydantic import BaseModel, ConfigDict

from ai_search import dokumentacja
from ai_search.funkcje import wszystkie_pola_wymagane
from bpp.models import Uczelnia
from bpp.pivot import rekord_redakcja as pivot
from bpp.porady import DOKUMENTACJA_URL
from bpp.views.zapytanie import MODEL_REKORD

#: Dłuższa wskazówka to już wykład; model ma też limit długości odpowiedzi.
MAKS_TEKST = 1500
#: Tyle stron naraz da się sensownie pokazać pod wskazówką.
MAKS_STRON = 4


class WskazowkaModelu(BaseModel):
    """Pole ``wskazowka`` odpowiedzi modelu."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=wszystkie_pola_wymagane)
    tekst: str
    #: Klucze ze ``STRONY``; nieznane pomijamy.
    strony: list[str] | None = None
    #: Zapytanie DSL o prace, do którego BPP dołączy gotowe tabele z sumami.
    warunek: str | None = None


class ProsbaOPomoc(BaseModel):
    """Pole ``pomoc`` odpowiedzi modelu: czego szukać w dokumentacji."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=wszystkie_pola_wymagane)
    #: Identyfikatory stron dokumentacji; nieznane pomijamy.
    strony: list[str] | None = None
    hasla: str


@dataclass
class Wskazowka:
    """Gotowa odpowiedź: tekst i to, co BPP ma do niego dopisać."""

    tekst: str
    strony: list = field(default_factory=list)
    warunek: str = ""
    #: Linki do dokumentacji: słowniki ``{"tytul", "adres"}``.
    zrodla: list = field(default_factory=list)

    def jako_dane(self) -> dict:
        """Do zapisania w rozmowie i w dzienniku."""
        return {
            "tekst": self.tekst,
            "strony": self.strony,
            "warunek": self.warunek,
            "zrodla": self.zrodla,
        }


def _zawsze(request, uczelnia) -> bool:
    return True


def _ustawienie(nazwa: str) -> Callable:
    """Jak ``{% czy_pokazywac %}`` w menu: ustawienie ``Uczelnia.pokazuj_…``."""

    def sprawdz(request, uczelnia) -> bool:
        return uczelnia is None or uczelnia.sprawdz_uprawnienie(nazwa, request)

    return sprawdz


def _uprawnienie(nazwa: str) -> Callable:
    def sprawdz(request, uczelnia) -> bool:
        return request.user.has_perm(nazwa)

    return sprawdz


def _raport(slug: str) -> Callable:
    """Raporty z menu „raporty” są w bazie: nazwę i dostęp ustawia uczelnia."""

    def sprawdz(request, uczelnia) -> bool:
        from nowe_raporty.menu import widoczne_raporty

        if not getattr(settings, "ENABLE_NEW_REPORTS", True):
            return False
        return any(d.slug == slug for d in widoczne_raporty(request))

    return sprawdz


def _pbn(request, uczelnia) -> bool:
    return uczelnia is not None and bool(uczelnia.pbn_integracja)


@dataclass(frozen=True)
class Strona:
    klucz: str
    tytul: str
    #: Jedno zdanie dla modelu: do czego służy.
    opis: str
    #: Jak tam dojść, dla użytkownika.
    menu: str
    url: str = ""
    argumenty: tuple = ()
    dostepna: Callable = _zawsze
    #: Strona dokumentacji względem ``DOKUMENTACJA_URL``, opcjonalnie z kotwicą.
    dokumentacja: str = ""

    def adres(self) -> str:
        return reverse(self.url, args=self.argumenty) if self.url else ""


def _s(klucz, tytul, opis, menu, url="", argumenty=(), dostepna=_zawsze, dok=""):
    return Strona(klucz, tytul, opis, menu, url, argumenty, dostepna, dok)


STRONY = {
    s.klucz: s
    for s in [
        _s(
            "szukaj_szybko",
            _("Szybkie wyszukiwanie"),
            "okno wyszukiwania po fragmencie tytułu, nazwisku, DOI, ISBN",
            _("menu „szukaj” → „szybko” albo klawisz „/”"),
            dok="uzytkownik/przegladanie-i-wyszukiwanie/",
        ),
        _s(
            "szukaj_precyzyjnie",
            _("Wyszukiwanie precyzyjne"),
            "formularz z wieloma warunkami; wyniki jako lista, tabela, tabela "
            "krzyżowa; przycisk „Eksport” zapisuje wyniki do XLS, CSV, Worda",
            _("menu „szukaj” → „precyzyjnie”"),
            "multiseek:index",
            dok="uzytkownik/wyszukiwanie-precyzyjne/",
        ),
        _s(
            "szukaj_zapytaniem",
            _("Szukaj zapytaniem"),
            "edytor zapytań, do którego trafiają wyniki tego wyszukiwania; nad "
            "wynikami wybór postaci (lista, tabela z sumami punktów i IF, tabela "
            "krzyżowa) i pasek „Eksport” do XLSX",
            _("menu „szukaj” → „zapytaniem”"),
            "bpp:zapytanie",
            dok="redaktor/wyszukiwanie-redagowanie/",
        ),
        _s(
            "tabela_krzyzowa",
            _("Tabela krzyżowa"),
            "zestawienie „ile” w podziale na dwa wymiary (np. jednostki × lata), "
            "do pobrania jako XLSX lub CSV",
            _(
                "menu „szukaj” → „precyzyjnie” albo „zapytaniem”, postać wyników "
                "„tabela krzyżowa”"
            ),
            "bpp:zapytanie",
            dok="uzytkownik/tabela-krzyzowa/",
        ),
        _s(
            "przegladaj_autorzy",
            _("Lista autorów"),
            "strony autorów: dorobek, punkty w latach, eksport prac do XLSX, "
            "BibTeX, RIS",
            _("menu „przeglądaj” → „autorzy”"),
            "bpp:browse_autorzy",
            dok="uzytkownik/przegladanie-i-wyszukiwanie/",
        ),
        _s(
            "przegladaj_jednostki",
            _("Lista jednostek"),
            "strony wydziałów i jednostek z ich pracami",
            _("menu „przeglądaj” → „jednostki”"),
            "bpp:browse_jednostki",
            dok="uzytkownik/przegladanie-i-wyszukiwanie/",
        ),
        _s(
            "przegladaj_zrodla",
            _("Lista źródeł"),
            "czasopisma i inne źródła z ich pracami",
            _("menu „przeglądaj” → „źródła”"),
            "bpp:browse_zrodla",
            dok="uzytkownik/przegladanie-i-wyszukiwanie/",
        ),
        _s(
            "ranking_autorow",
            _("Ranking autorów"),
            "autorzy według sumy punktów, Impact Factor albo cytowań; z pobraniem "
            "do XLSX",
            _("menu „raporty” → „ranking autorów”"),
            "bpp:ranking_autorow_formularz",
            dostepna=_ustawienie("ranking_autorow"),
            dok="uzytkownik/raporty-krok-po-kroku/#ranking-autorow",
        ),
        _s(
            "raport_autorow",
            _("Raport autorów"),
            "lista prac jednej osoby z wybranych lat, do Worda lub Excela",
            _("menu „raporty” → „Raport autorów”"),
            "nowe_raporty:raport_form",
            ("raport-autorow",),
            _raport("raport-autorow"),
            "uzytkownik/raporty-krok-po-kroku/"
            "#listy-prac-raport-wydzialow-jednostek-autorow",
        ),
        _s(
            "raport_jednostek",
            _("Raport jednostek"),
            "lista prac jednostki (z podległymi) z wybranych lat, do Worda lub "
            "Excela; także do sprawozdania koła naukowego lub katedry",
            _("menu „raporty” → „Raport jednostek”"),
            "nowe_raporty:raport_form",
            ("raport-jednostek",),
            _raport("raport-jednostek"),
            "uzytkownik/raporty-krok-po-kroku/"
            "#listy-prac-raport-wydzialow-jednostek-autorow",
        ),
        _s(
            "raport_wydzialow",
            _("Raport wydziałów"),
            "lista prac wydziału z wybranych lat, do Worda lub Excela",
            _("menu „raporty” → „Raport wydziałów”"),
            "nowe_raporty:raport_form",
            ("raport-wydzialow",),
            _raport("raport-wydzialow"),
            "uzytkownik/raporty-krok-po-kroku/"
            "#listy-prac-raport-wydzialow-jednostek-autorow",
        ),
        _s(
            "raport_slotow_autor",
            _("Raport slotów - autor"),
            "punkty i sloty jednej osoby w dyscyplinach",
            _("menu „ewaluacja” → „raport slotów - autor”"),
            "raport_slotow:index",
            dostepna=_ustawienie("raport_slotow_autor"),
            dok="uzytkownik/raporty-krok-po-kroku/#punkty-i-sloty-jednej-osoby",
        ),
        _s(
            "raport_slotow_zerowy",
            _("Raport slotów - zerowy"),
            "osoby z dyscypliną, które nie mają prac w danym roku",
            _("menu „ewaluacja” → „raport slotów - zerowy”"),
            "raport_slotow:raport-slotow-zerowy-parametry",
            dostepna=_ustawienie("raport_slotow_zerowy"),
            dok="uzytkownik/raporty-krok-po-kroku/#kto-nie-ma-slotow-raport-zerowy",
        ),
        _s(
            "raport_slotow_uczelnia",
            _("Raport slotów - uczelnia"),
            "najlepsze prace każdej osoby do zadanego slotu, cała uczelnia",
            _("menu „ewaluacja” → „raport slotów - uczelnia”"),
            "raport_slotow:lista-raport-slotow-uczelnia",
            dostepna=_ustawienie("raport_slotow_uczelnia"),
            dok="uzytkownik/raporty-krok-po-kroku/"
            "#najlepsze-prace-do-slotow-raport-uczelnia",
        ),
        _s(
            "raport_slotow_ewaluacja",
            _("Raport slotów - ewaluacja"),
            "wszystkie prace z punktami i slotami: wiersz na pracę, autora "
            "i dyscyplinę",
            _("menu „ewaluacja” → „raport slotów - ewaluacja”"),
            "raport_slotow:index-ewaluacja",
            dostepna=_ustawienie("raport_slotow_uczelnia"),
            dok="uzytkownik/raporty-krok-po-kroku/"
            "#wszystkie-prace-z-punktami-i-slotami-raport-ewaluacja",
        ),
        _s(
            "metryki_ewaluacyjne",
            _("Metryki ewaluacyjne"),
            "punkty i sloty autorów w dyscyplinach, wypełnienie slotów",
            _("menu „ewaluacja” → „metryki ewaluacyjne”"),
            "ewaluacja_metryki:lista",
            dok="redaktor/metryki-ewaluacyjne/#gdzie-to-jest",
        ),
        _s(
            "liczba_n",
            _("Liczba N"),
            "liczba N uczelni w dyscyplinach i jej wyliczenie",
            _("menu „ewaluacja” → „liczba N”"),
            "ewaluacja_liczba_n:index",
            dok="redaktor/liczba-n-faq/",
        ),
        _s(
            "dodaj_wydawnictwo_ciagle",
            _("Nowe wydawnictwo ciągłe"),
            "ręczne dodanie artykułu w czasopiśmie",
            _(
                "menu „redagowanie” → „Wydawnictwo Ciągłe” → przycisk „Dodaj "
                "wydawnictwo ciągłe”"
            ),
            "admin:bpp_wydawnictwo_ciagle_add",
            dostepna=_uprawnienie("bpp.add_wydawnictwo_ciagle"),
            dok="redaktor/wydawnictwa/",
        ),
        _s(
            "dodaj_wydawnictwo_zwarte",
            _("Nowe wydawnictwo zwarte"),
            "ręczne dodanie książki, monografii albo rozdziału",
            _(
                "menu „redagowanie” → „Wydawnictwo Zwarte” → przycisk „Dodaj "
                "wydawnictwo zwarte”"
            ),
            "admin:bpp_wydawnictwo_zwarte_add",
            dostepna=_uprawnienie("bpp.add_wydawnictwo_zwarte"),
            dok="redaktor/wydawnictwa/",
        ),
        _s(
            "importer_publikacji",
            _("Import publikacji"),
            "dodanie pracy po DOI, z PBN, PubMed albo pliku BibTeX: najszybszy "
            "sposób na nową publikację",
            _("menu „redagowanie” → „Import publikacji”"),
            "importer_publikacji:index",
            dok="redaktor/importer-publikacji/",
        ),
        _s(
            "zgloszenie_publikacji",
            _("Zgłoszenie publikacji"),
            "formularz, którym autor zgłasza brakującą pracę do sprawdzenia "
            "przez redaktora",
            _("strona główna → przycisk „Masz nową publikację? Zgłoś ją do bazy!”"),
            "zglos_publikacje:nowe_zgloszenie",
            dostepna=_ustawienie("formularz_zglaszania_publikacji"),
            dok="uzytkownik/zgloszenie-publikacji/",
        ),
        _s(
            "autorzy_edycja",
            _("Autorzy w panelu redagowania"),
            "edycja danych autora: jednostki i zatrudnienie, dyscypliny, ORCID, "
            "identyfikatory",
            _("menu „redagowanie” → „Autor”"),
            "admin:bpp_autor_changelist",
            dostepna=_uprawnienie("bpp.change_autor"),
            dok="redaktor/autorzy/",
        ),
        _s(
            "zrodla_edycja",
            _("Źródła w panelu redagowania"),
            "edycja czasopism: punktacja, Impact Factor, kwartyle, dyscypliny",
            _("menu „redagowanie” → „Źródło”"),
            "admin:bpp_zrodlo_changelist",
            dostepna=_uprawnienie("bpp.change_zrodlo"),
            dok="redaktor/impact-factor-i-punktacja/",
        ),
        _s(
            "jednostki_edycja",
            _("Jednostki w panelu redagowania"),
            "edycja jednostek i struktury uczelni",
            _("panel redagowania → „Struktura” → „Jednostki”"),
            "admin:bpp_jednostka_changelist",
            dostepna=_uprawnienie("bpp.change_jednostka"),
            dok="redaktor/jednostki/",
        ),
        _s(
            "deduplikator_autorow",
            _("Deduplikator autorów"),
            "wyszukiwanie i scalanie zdublowanych autorów",
            _("menu „redagowanie” → „deduplikator autorów”"),
            "deduplikator_autorow:duplicate_authors",
            dok="redaktor/duplikaty/#deduplikator-autorow",
        ),
        _s(
            "deduplikator_publikacji",
            _("Deduplikator publikacji"),
            "wyszukiwanie zdublowanych publikacji",
            _("menu „redagowanie” → „deduplikator publikacji”"),
            "deduplikator_publikacji:duplicate_publications",
            dok="redaktor/duplikaty-publikacji/",
        ),
        _s(
            "pbn_kolejka",
            _("Kolejka eksportu do PBN"),
            "stan prac wysyłanych do PBN i błędy wysyłki",
            _("menu „integracje” → „kolejka eksportu do PBN”"),
            "pbn_export_queue:export-queue-list",
            dostepna=_pbn,
            dok="redaktor/pbn-wysylka-i-synchronizacja/#kolejka",
        ),
        _s(
            "moj_profil",
            _("Mój profil"),
            "ustawienia konta, powiązany autor, edycja własnej strony autora "
            "(zdjęcie, biogram)",
            _("menu „konto” → „mój profil”"),
            "bpp:profil-uzytkownika",
            dok="uzytkownik/moj-profil-autora/",
        ),
    ]
}

#: Pojęcia, o które pytają najczęściej; po jednym zdaniu.
SLOWNICZEK = """\
- punkty MNiSW (PK, punkty ministerialne): punkty za całą pracę z wykazu czasopism
  albo wydawnictw (np. 20, 40, 70, 100, 140, 200).
- PkDAut (punkty dla autora): część punktów pracy przypadająca na autora
  w dyscyplinie; zależy od liczby współautorów.
- slot: udział autora w pracy liczony do ewaluacji (1 = cała praca, 0,5 = połowa);
  BPP liczy go tylko dla prac z przypisaną dyscypliną.
- liczba N: średnia z okresu ewaluacji liczba pracowników prowadzących działalność
  naukową w dyscyplinie, w przeliczeniu na pełne etaty i udział dyscypliny (dwie
  osoby na pół etatu to 1); od niej zależy limit slotów uczelni.
- dyscyplina: dyscyplina naukowa przypisana autorowi na dany rok i pracy autora.
- charakter formalny: rodzaj pracy (artykuł, książka, rozdział, streszczenie
  zjazdowe…); słownik ustala uczelnia.
- typ KBN/MNiSW: klasyfikacja pracy (praca oryginalna, przeglądowa…).
- koszyk punktów: grupa prac o tej samej punktacji (np. 100, 140, 200 pkt);
  wymiar tabeli krzyżowej.
- Impact Factor (IF): wskaźnik czasopisma z roku pracy, zapisany przy pracy.
- afiliacja: praca przypisana autorowi w jednostce uczelni („afiliuje”).
- PBN: Polska Bibliografia Naukowa, do której BPP wysyła prace i oświadczenia.
- oświadczenie: zgoda autora na zaliczenie pracy do dyscypliny w ewaluacji.
"""


def opis_dla_modelu() -> str:
    """Sekcja promptu. Bez zależności od użytkownika, żeby dostawca mógł trzymać
    ją w cache: dostępność stron dopisuje BPP przy wyświetlaniu."""
    # Zawsze po polsku: język interfejsu nie może zmieniać promptu.
    with translation.override("pl"):
        strony = "\n".join(
            f"- {s.klucz}: {s.tytul} ({s.opis})" for s in STRONY.values()
        )
    return f"""\
POMOC — pytania o obsługę BPP:
Pytanie „jak coś zrobić w BPP”, „gdzie to jest”, „co to znaczy”, „czym się różni”
to nie odmowa i nie nadużycie. Odpowiadasz na nie tak:
- Odpowiedź wynika ze STRON BPP albo SŁOWNICZKA: wypełnij `wskazowka`.
  `tekst`: 1–4 zdania po polsku, zwykłym tekstem. Nie podawaj adresów ani nazw
  pozycji menu: drogę do strony dopisze BPP. `strony`: klucze ze STRON BPP,
  najwyżej {MAKS_STRON}, od najważniejszej (null, gdy żadna nie pasuje).
  `warunek`: null.
- Pytanie o kolejne kroki albo szczegóły, których tu nie ma: wypełnij `pomoc`.
  `strony`: 1–2 identyfikatory z DOKUMENTACJI, `hasla`: kilka słów, których
  szukać. BPP znajdzie fragmenty dokumentacji i odpowie na ich podstawie.
- Prośba o kilka liczb naraz, np. do sprawozdania jednostki (suma punktów, suma
  IF, liczba prac za 100, 140, 200 punktów, liczba monografii, streszczeń):
  wypełnij `wskazowka` z `warunek` = wspólne zapytanie DSL o model rekord
  (jednostka, lata) i `strony` = null. BPP dołączy gotową tabelę z sumami
  punktów i IF oraz tabelę krzyżową rodzajów prac i punktów. Nazwę jednostki
  najpierw sprawdź w słowniku, jak zwykle.
- Prośba o zmianę lub usunięcie danych: `wskazowka`, gdzie użytkownik zrobi to
  sam (sam niczego nie zmieniasz).
- Pytanie o dane (lista prac lub osób, „ile prac”, ranking) to nadal `query`
  albo `funkcja`, a nie wskazówka. Wskazówka nie zastępuje wyników.
- Nie wymyślaj funkcji BPP. Gdy nie wiesz i w DOKUMENTACJI nie ma pasującej
  strony, napisz to w `error`.
"co to jest slot" -> wskazowka = {{"tekst": "Slot to udział autora w pracy liczony do ewaluacji: 1 oznacza całą pracę, 0,5 połowę. BPP liczy sloty tylko dla prac z przypisaną dyscypliną.", "strony": ["raport_slotow_autor"], "warunek": null}}
"gdzie jest ranking autorów" -> wskazowka = {{"tekst": "Ranking autorów układa osoby według sumy punktów, Impact Factor albo cytowań z wybranych lat.", "strony": ["ranking_autorow"], "warunek": null}}
"jak wyeksportować wyniki do Excela" -> wskazowka = {{"tekst": "Nad wynikami wyszukiwania jest przycisk „Eksport”: wybierz XLSX albo XLS. Tabela krzyżowa ma własne linki do pobrania XLSX i CSV.", "strony": ["szukaj_zapytaniem", "szukaj_precyzyjnie"], "warunek": null}}
"jak dodać publikację" -> pomoc = {{"strony": ["redaktor/importer-publikacji", "redaktor/wydawnictwa"], "hasla": "dodanie nowej publikacji"}}
"jak scalić zdublowanych autorów" -> pomoc = {{"strony": ["redaktor/duplikaty"], "hasla": "scalanie duplikatów autorów"}}
STRONY BPP:
{strony}
SŁOWNICZEK:
{SLOWNICZEK}DOKUMENTACJA (identyfikator: tytuł):
{dokumentacja.strony_dla_modelu()}"""


def czysty_tekst(tekst: str | None) -> str:
    """Tekst modelu: bez pustych linii na brzegach, z limitem długości.
    Podział na linie zostaje (kroki instrukcji)."""
    linie = [" ".join(linia.split()) for linia in (tekst or "").splitlines()]
    return "\n".join(linia for linia in linie if linia)[:MAKS_TEKST]


def z_modelu(parsed: WskazowkaModelu) -> Wskazowka | None:
    """Wskazówka z odpowiedzi modelu; ``None``, gdy nie ma w niej tekstu."""
    tekst = czysty_tekst(parsed.tekst)
    if not tekst:
        return None
    podane = list(dict.fromkeys(parsed.strony or []))
    strony = [k for k in podane if k in STRONY]
    # Modele wpisują tu czasem stronę dokumentacji zamiast strony BPP:
    # to też dobra wskazówka, więc zostaje jako link do dokumentacji.
    zrodla = dokumentacja.zrodla_stron(k for k in podane if k not in STRONY)
    return Wskazowka(
        tekst=tekst,
        strony=strony[:MAKS_STRON],
        warunek=(parsed.warunek or "").strip(),
        zrodla=zrodla[:MAKS_STRON],
    )


def _tabele(warunek: str) -> list[dict]:
    """Gotowe tabele dla wspólnego warunku: to, o co pyta sprawozdanie."""

    def adres(**parametry):
        dane = {"model": MODEL_REKORD, "query": warunek, **parametry}
        return f"{reverse('bpp:zapytanie')}?{urlencode(dane)}"

    return [
        {
            "tytul": _("Lista prac z sumą punktów i Impact Factor"),
            "opis": _("Sumy są pod tabelą, na ostatniej stronie wyników."),
            "adres": adres(postac="table"),
        },
        {
            "tytul": _("Liczba prac według rodzaju i punktacji"),
            "opis": _(
                "Tabela krzyżowa: charakter formalny w wierszach, punkty "
                "w kolumnach. Do pobrania jako XLSX."
            ),
            "adres": adres(
                postac="pivot",
                pivot_row=pivot.DIMENSIONS["charakter_formalny"].key,
                pivot_col=pivot.DIMENSIONS["koszyk_pk"].key,
                pivot_val="liczba",
            ),
        },
    ]


def do_pokazania(dane: dict, request=None) -> dict:
    """Wskazówka dla szablonu ``_wskazowka.html``.

    ``request``: czyje uprawnienia sprawdzić. Bez niego (transkrypt w panelu
    administratora) strony są wymienione bez adresów i bez oceny dostępu."""
    uczelnia = Uczelnia.objects.get_for_request(request) if request else None
    strony = []
    for klucz in dane.get("strony") or []:
        strona = STRONY.get(klucz)
        if strona is None:
            continue  # katalog zmienił się od czasu rozmowy
        dostepna = request is not None and strona.dostepna(request, uczelnia)
        strony.append(
            {
                "tytul": strona.tytul,
                "menu": strona.menu,
                "adres": strona.adres() if dostepna else "",
                "niedostepna": request is not None and not dostepna,
                "dokumentacja": (
                    DOKUMENTACJA_URL + strona.dokumentacja
                    if strona.dokumentacja
                    else ""
                ),
            }
        )
    warunek = dane.get("warunek") or ""
    return {
        "tekst": dane.get("tekst", ""),
        "strony": strony,
        "tabele": _tabele(warunek) if warunek else [],
        "warunek": warunek,
        "zrodla": dane.get("zrodla") or [],
    }
