"""Porównanie pól rekordu BPP z danymi ze źródła i przenoszenie wybranych.

Dane ze źródła przychodzą jako ``FetchedPublication`` — w tej samej postaci,
z której importer publikacji tworzy nowe rekordy. Tu jest tylko to, czego
importer nie potrzebuje: porównanie z ISTNIEJĄCYM rekordem i zapis pojedynczych
pól. Słowniki (język, licencja) dopasowują te same funkcje co przy imporcie.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher

from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.utils.functional import lazy
from django.utils.html import format_html
from django.utils.translation import gettext, gettext_lazy, ngettext

from bpp.admin.helpers.porownanie_wersji import diff_slow
from bpp.models import nie_zawiera_adresu_doi_org
from import_common import porownanie_pol as reguly

from .. import openaccess_pbn

ZGODNE = "zgodne"
ROZNE = "rozne"
BRAK_W_BPP = "brak_w_bpp"
BRAK_W_ZRODLE = "brak_w_zrodle"
NIEROZPOZNANE = "nierozpoznane"

ETYKIETY_STATUSU = {
    ZGODNE: gettext_lazy("zgodne"),
    ROZNE: gettext_lazy("różne"),
    BRAK_W_BPP: gettext_lazy("brak w BPP"),
    BRAK_W_ZRODLE: gettext_lazy("brak w źródle"),
    NIEROZPOZNANE: gettext_lazy("nie rozpoznano"),
}

PUSTE = "—"


def _leniwie(funkcja):
    """Tekst liczony dopiero przy wyświetleniu, w języku z tej chwili.

    Etykiety i uwagi wierszy są leniwe: komparator publikacji PBN liczy
    porównanie po polsku (tak zapisane są różnice w bazie i po polsku je
    dopasowuje), a stronę pokazuje w języku interfejsu (FD#745). Historia
    rekordu dostaje polskie etykiety (``komentarz_historii``)."""
    return lazy(funkcja, str)()


def _tekst(tekst):
    """Stały tekst etykiety (np. nazwa pola rekordu) jako leniwe tłumaczenie;
    msgid to polski tekst."""
    return _leniwie(lambda: gettext(tekst))


@dataclass
class Wiersz:
    """Jedno pole w porównaniu „źródło ↔ BPP”."""

    klucz: str
    etykieta: str
    status: str
    zrodlo: str = PUSTE
    bpp: str = PUSTE
    zmiana: str = ""
    uwaga: str = ""
    #: Zapisuje wartość ze źródła w rekordzie; ``None`` — pola nie da się
    #: przenieść (zgodne, puste w źródle albo wartość nie do zapisania).
    zastosuj: Callable | None = None
    #: Dla pól zapisywanych w powiązanych tabelach (streszczenia, słowa
    #: kluczowe): wykonywane PO zapisie rekordu.
    po_zapisie: bool = False
    #: Kolumny rekordu zmieniane przez ``zastosuj`` — tylko one są zapisywane.
    pola_rekordu: tuple = ()
    #: Wartość jest zgodna, ale przeniesienie porządkuje rekord (FD#739:
    #: ustawia język streszczenia bez języka).
    #: Nie jest różnicą (komparator PBN jej nie zgłasza) — tylko opcją.
    porzadkuje: bool = False
    #: Co zrobi przeniesienie, gdy to coś innego niż zwykłe dopisanie (np.
    #: zastąpienie konkretnego streszczenia) — wchodzi do tokenu, żeby
    #: zatwierdzenie nie zrobiło czegoś innego niż pokazał podgląd.
    operacja: str = ""

    @property
    def status_tekst(self):
        return ETYKIETY_STATUSU[self.status]

    @property
    def rozni_sie(self):
        return self.status in (ROZNE, BRAK_W_BPP)

    @property
    def mozna_przeniesc(self):
        return (self.rozni_sie or self.porzadkuje) and self.zastosuj is not None

    @property
    def token(self):
        """Skrót obu wartości z podglądu — zatwierdzenie przenosi dokładnie
        to, co redaktor widział: jeśli w międzyczasie zmieniły się dane
        w źródle ALBO rekord (inny redaktor), pole jest pomijane."""
        tresc = f"{self.zrodlo}\x00{self.bpp}"
        if self.operacja:
            tresc += f"\x00{self.operacja}"
        return hashlib.sha1(tresc.encode(), usedforsecurity=False).hexdigest()[:12]

    @property
    def zastepuje(self):
        """Przeniesienie zastępuje istniejące streszczenie (FD#739)."""
        return self.operacja.startswith("zastap:")

    @property
    def wartosc_wyboru(self):
        return f"{self.klucz}:{self.token}"


def _etykieta(pole):
    nazwa = str(pole.verbose_name)
    if nazwa[1:2] != "-":  # „e-ISSN” zostaje, jak jest
        nazwa = nazwa[:1].upper() + nazwa[1:]
    # Nazwy pól rekordu są po polsku; tłumaczenie z katalogu (FD#745).
    return _tekst(nazwa)


def _pole(rekord, nazwa):
    try:
        return rekord._meta.get_field(nazwa)
    except FieldDoesNotExist:
        return None


def _zmiana(status, bpp, zrodlo):
    if status == ROZNE:
        return diff_slow(bpp, zrodlo)
    if status == BRAK_W_BPP:
        return format_html("<ins>{}</ins>", zrodlo)
    return ""


def _blad_walidacji(pole, wartosc, rekord, walidatory):
    """Powód, dla którego ``wartosc`` nie nadaje się do pola (albo ``""``)."""
    try:
        pole.clean(wartosc, rekord)
        for walidator in walidatory:
            walidator(wartosc)
    except ValidationError as e:
        return " ".join(e.messages)
    return ""


def _wiersz_prosty(
    rekord,
    nazwa,
    wartosc,
    *,
    normalizuj=reguly.tekst,
    do_zapisu=reguly.odstepy,
    alternatywa=None,
    wartosc_alternatywy=None,
    walidatory=(),
    pomin_gdy_brak_w_zrodle=False,
    brak_sprawdza_alternatywe=False,
):
    """Wiersz dla zwykłego pola rekordu (tekst, liczba, identyfikator).

    ``alternatywa`` — drugie pole BPP, w którym ta sama wartość też jest „na
    miejscu” (np. ISSN zapisany w BPP jako e-ISSN, adres w polu wolnego
    dostępu) — wtedy pole uznajemy za zgodne, z wyjaśnieniem."""
    pole = _pole(rekord, nazwa)
    if pole is None:
        return None
    obecna = getattr(rekord, nazwa)
    z, b = normalizuj(wartosc), normalizuj(obecna)
    if not z and not b and brak_sprawdza_alternatywe:
        return _brak_w_zrodle_z_alternatywy(rekord, pole, alternatywa, normalizuj)
    if not z and (not b or pomin_gdy_brak_w_zrodle):
        return None
    wiersz = Wiersz(
        klucz=nazwa,
        etykieta=_etykieta(pole),
        status=ZGODNE,
        zrodlo=reguly.odstepy(wartosc) or PUSTE,
        bpp=reguly.odstepy(obecna) or PUSTE,
    )
    pole_alt = _pole(rekord, alternatywa) if alternatywa else None
    if not z:
        # Wartość z BPP źródło podaje w polu bliźniaczym (np. e-ISSN z BPP
        # to w źródle ISSN) — to nie jest brak.
        if pole_alt is not None and normalizuj(wartosc_alternatywy) == b:
            wiersz.uwaga = _uwaga_w_polu(
                "W źródle ta wartość jest w polu „%(pole)s”.", pole_alt
            )
            return wiersz
        wiersz.status = BRAK_W_ZRODLE
        return wiersz
    if z == b:
        return wiersz
    if pole_alt is not None and normalizuj(getattr(rekord, alternatywa)) == z:
        wiersz.uwaga = _uwaga_w_polu(
            "W BPP ta wartość jest w polu „%(pole)s”.", pole_alt
        )
        return wiersz

    wiersz.status = ROZNE if b else BRAK_W_BPP
    wiersz.zmiana = _zmiana(wiersz.status, wiersz.bpp, wiersz.zrodlo)
    nowa = do_zapisu(wartosc)
    blad = _blad_walidacji(pole, nowa, rekord, walidatory)
    if blad:
        wiersz.uwaga = _leniwie(
            lambda: (
                gettext("Tej wartości nie da się zapisać w BPP: %(blad)s")
                % {"blad": blad}
            )
        )
        return wiersz

    def zastosuj(r, nazwa=nazwa, nowa=nowa):
        setattr(r, nazwa, nowa)

    wiersz.zastosuj = zastosuj
    wiersz.pola_rekordu = (nazwa,)
    return wiersz


def _uwaga_z_jezykiem(wzor, jezyk):
    """Uwaga z nazwą języka ze słownika, tłumaczona przy wyświetleniu
    (nazwa języka też w języku strony)."""
    return _leniwie(lambda: gettext(wzor) % {"jezyk": str(jezyk)})


#: Do wyciągnięcia tekstów (``_uwaga_z_jezykiem`` dostaje gotowy wzór).
gettext_lazy(
    "W BPP to streszczenie nie ma określonego języka. Przeniesienie "
    "zastąpi je streszczeniem ze źródła i ustawi mu język „%(jezyk)s”."
)
gettext_lazy(
    "W BPP to streszczenie ma ten sam tekst, ale bez określonego języka. "
    "Przeniesienie ustawi mu język „%(jezyk)s”."
)


def _uwaga_w_polu(wzor, pole):
    """Uwaga „ta wartość jest w polu …” (leniwa); ``wzor`` ma ``%(pole)s``."""
    etykieta = _etykieta(pole)
    return _leniwie(lambda: gettext(wzor) % {"pole": etykieta})


# Teksty dla katalogu tłumaczeń (``_uwaga_w_polu`` tłumaczy je w locie).
gettext_lazy("W źródle ta wartość jest w polu „%(pole)s”.")
gettext_lazy("W BPP ta wartość jest w polu „%(pole)s”.")


def _brak_w_zrodle_z_alternatywy(rekord, pole, alternatywa, normalizuj):
    """Źródło nie ma wartości, a pole główne w BPP jest puste: jeśli BPP ma
    wartość w polu alternatywnym (adres wyłącznie w polu wolnego dostępu),
    to także „brak w źródle” — inaczej pola nie ma po żadnej stronie."""
    zastepcza = getattr(rekord, alternatywa, "")
    if not normalizuj(zastepcza):
        return None
    return Wiersz(
        klucz=pole.name,
        etykieta=_etykieta(pole),
        status=BRAK_W_ZRODLE,
        bpp=reguly.odstepy(zastepcza),
        uwaga=_uwaga_w_polu(
            "W BPP ta wartość jest w polu „%(pole)s”.", _pole(rekord, alternatywa)
        ),
    )


def _wiersz_slownikowy(rekord, nazwa, kod, znajdz, opis_brakujacego, etykieta=None):
    """Wiersz dla pola wskazującego pozycję słownika BPP (język, licencja).

    ``znajdz(kod)`` zwraca pozycję słownika albo ``None``; nieznanej wartości
    nie przenosimy — redaktor dostaje informację, czego brakuje w słowniku."""
    pole = _pole(rekord, nazwa)
    if pole is None:
        return None
    obecna = getattr(rekord, nazwa)
    if not kod and obecna is None:
        return None
    wiersz = Wiersz(
        klucz=nazwa,
        etykieta=etykieta or _etykieta(pole),
        status=ZGODNE,
        bpp=str(obecna) if obecna is not None else PUSTE,
    )
    if not kod:
        wiersz.status = BRAK_W_ZRODLE
        return wiersz
    nowa = znajdz(kod)
    if nowa is None:
        wiersz.status = NIEROZPOZNANE
        wiersz.zrodlo = str(kod)
        wiersz.uwaga = opis_brakujacego
        return wiersz
    wiersz.zrodlo = str(nowa)
    if obecna is not None and obecna.pk == nowa.pk:
        return wiersz
    wiersz.status = ROZNE if obecna is not None else BRAK_W_BPP
    wiersz.zmiana = _zmiana(wiersz.status, wiersz.bpp, wiersz.zrodlo)

    def zastosuj(r, nazwa=nazwa, nowa=nowa):
        setattr(r, nazwa, nowa)

    wiersz.zastosuj = zastosuj
    wiersz.pola_rekordu = (nazwa,)
    return wiersz


def _znajdz_jezyk(kod):
    """Język BPP dla kodu ze źródła — tak samo jak przy imporcie: kod
    CrossRef / ISO (importer publikacji), potem kod PBN (import z PBN)."""
    from pbn_integrator.importer.helpers import _znajdz_jezyk as jezyk_z_pbn

    from ..views.publikacja import _resolve_jezyk

    return _resolve_jezyk(kod) or jezyk_z_pbn(kod)


def _znajdz_licencje(adres):
    """Licencja otwartego dostępu dla adresu licencji — tym samym
    dopasowaniem, co „Pobierz z CrossRef” przy dodawaniu rekordu."""
    from crossref_bpp.core import Komparator

    return Komparator.porownaj_license({"URL": adres}).rekord_po_stronie_bpp


#: Limit długości jednego słowa kluczowego (``taggit.Tag.name``).
MAKSYMALNA_DLUGOSC_SLOWA = 100
#: Limit długości słowa w polu „Słowa kluczowe -- język angielski”.
MAKSYMALNA_DLUGOSC_SLOWA_ENG = 255


def _slowa(lista):
    return {reguly.odstepy(s).casefold() for s in lista if reguly.odstepy(s)}


def _czyste(slowa):
    """Słowa bez pustych i powtórzeń (bez względu na wielkość liter)."""
    wynik, widziane = [], set()
    for slowo in slowa or []:
        slowo = reguly.odstepy(slowo)
        if slowo and slowo.casefold() not in widziane:
            widziane.add(slowo.casefold())
            wynik.append(slowo)
    return wynik


def _wiersz_slow(klucz, etykieta, ze_zrodla, obecne, limit, dopisz):
    """Wiersz porównania zbioru słów kluczowych.

    Zgodne = te same słowa (kolejność i wielkość liter bez znaczenia).
    Przeniesienie DOPISUJE brakujące słowa (``dopisz(rekord, brakujace)``)
    — słów wpisanych tylko w BPP nie usuwa."""
    ze_zrodla = _czyste(ze_zrodla)
    obecne = sorted(_czyste(obecne), key=str.casefold)
    if not ze_zrodla and not obecne:
        return None
    wiersz = Wiersz(
        klucz=klucz,
        etykieta=etykieta,
        status=ZGODNE,
        zrodlo=", ".join(ze_zrodla) or PUSTE,
        bpp=", ".join(obecne) or PUSTE,
    )
    if not ze_zrodla:
        wiersz.status = BRAK_W_ZRODLE
        return wiersz
    if _slowa(ze_zrodla) == _slowa(obecne):
        return wiersz
    wiersz.status = ROZNE if obecne else BRAK_W_BPP
    brakujace = [x for x in ze_zrodla if x.casefold() not in _slowa(obecne)]
    if not brakujace:
        wiersz.uwaga = gettext_lazy(
            "Rekord ma wszystkie słowa ze źródła i dodatkowe własne — nie ma "
            "czego przenosić."
        )
        return wiersz
    wiersz.zmiana = format_html("<ins>{}</ins>", ", ".join(brakujace))
    za_dlugie = [x for x in brakujace if len(x) > limit]
    if za_dlugie:
        wiersz.uwaga = _leniwie(
            lambda: (
                ngettext(
                    "Tych słów nie da się zapisać w BPP — słowo kluczowe może mieć "
                    "najwyżej %(limit)s znak, a w źródle jest dłuższe (zwykle kilka "
                    "słów sklejonych w jedno). Wpisz je ręcznie w formularzu rekordu.",
                    "Tych słów nie da się zapisać w BPP — słowo kluczowe może mieć "
                    "najwyżej %(limit)s znaków, a w źródle jest dłuższe (zwykle kilka "
                    "słów sklejonych w jedno). Wpisz je ręcznie w formularzu rekordu.",
                    limit,
                )
                % {"limit": limit}
            )
        )
        return wiersz
    if obecne:
        wiersz.uwaga = gettext_lazy(
            "Przeniesienie dopisze brakujące słowa; słowa wpisane w BPP zostaną."
        )

    def zastosuj(r, brakujace=brakujace):
        dopisz(r, brakujace)

    wiersz.zastosuj = zastosuj
    return wiersz


def _tagi(rekord):
    # ``.all()``, nie ``.names()`` — korzysta z ``prefetch_related``
    # (komparator porównuje tysiące prac).
    return [tag.name for tag in rekord.slowa_kluczowe.all()]


def _dopisz_tagi(rekord, slowa):
    rekord.slowa_kluczowe.add(*slowa)


def _dopisz_slowa_eng(rekord, slowa):
    rekord.slowa_kluczowe_eng = [*(rekord.slowa_kluczowe_eng or []), *slowa]


def _wiersze_slow_kluczowych(rekord, publikacja):
    """Słowa kluczowe. Rekord trzyma je w dwóch polach: „Słowa kluczowe”
    (język główny) i „Słowa kluczowe -- język angielski”.

    Źródło z podziałem na języki (PBN): angielskie porównujemy i zapisujemy
    w polu angielskim, pozostałe w głównym — tak samo jak import z PBN.
    Źródło bez podziału (CrossRef): jedna lista porównywana ze wszystkimi
    słowami rekordu; brakujące trafiają do pola głównego."""
    if not hasattr(rekord, "slowa_kluczowe"):
        return
    ma_eng = hasattr(rekord, "slowa_kluczowe_eng")
    eng = list(rekord.slowa_kluczowe_eng or []) if ma_eng else []
    wg_jezyka = publikacja.extra.get("slowa_kluczowe_wg_jezyka")
    if wg_jezyka is None or not ma_eng:
        wiersz = _wiersz_slow(
            "slowa_kluczowe",
            gettext_lazy("Słowa kluczowe"),
            publikacja.keywords,
            [*_tagi(rekord), *eng],
            MAKSYMALNA_DLUGOSC_SLOWA,
            _dopisz_tagi,
        )
        if wiersz is not None:
            wiersz.po_zapisie = True
            yield wiersz
        return
    angielskie = [
        s for kod, slowa in wg_jezyka.items() if _angielski(kod) for s in slowa
    ]
    pozostale = [
        s for kod, slowa in wg_jezyka.items() if not _angielski(kod) for s in slowa
    ]
    wiersz = _wiersz_slow(
        "slowa_kluczowe",
        gettext_lazy("Słowa kluczowe"),
        pozostale,
        _tagi(rekord),
        MAKSYMALNA_DLUGOSC_SLOWA,
        _dopisz_tagi,
    )
    if wiersz is not None:
        wiersz.po_zapisie = True
        yield wiersz
    wiersz = _wiersz_slow(
        "slowa_kluczowe_eng",
        gettext_lazy("Słowa kluczowe (język angielski)"),
        angielskie,
        eng,
        MAKSYMALNA_DLUGOSC_SLOWA_ENG,
        _dopisz_slowa_eng,
    )
    if wiersz is not None:
        wiersz.pola_rekordu = ("slowa_kluczowe_eng",)
        yield wiersz


def _angielski(kod_jezyka):
    return str(kod_jezyka or "").lower() in ("eng", "en")


def _streszczenia_zrodla(publikacja):
    """Streszczenia ze źródła jako lista ``(tekst, kod języka albo None)``.
    PBN podaje je w podziale na języki — bierzemy wszystkie, nie pierwsze."""
    from ..views.publikacja import _build_abstracts_list

    wg_jezyka = publikacja.extra.get("streszczenia_wg_jezyka")
    if wg_jezyka is not None:
        pary = [(tekst, kod) for kod, tekst in wg_jezyka.items()]
    else:
        pary = [
            (a.get("text"), a.get("language"))
            for a in _build_abstracts_list(publikacja)
        ]
    # Puste po zdjęciu znaczników (sam nagłówek „Abstract”, zakodowany pusty
    # akapit ``&lt;p&gt;&lt;br/&gt;&lt;/p&gt;`` z PBN) — pomijamy: taki
    # „tekst” nie może zastąpić pełnego streszczenia w BPP (FD#739).
    return [(reguly.odstepy(t), kod) for t, kod in pary if t and _tekst_streszczenia(t)]


# Koniec akapitu w HTML. ``strip_tags`` skleja ``<p>A.</p><p>B.</p>`` w
# „A.B.”, a ten sam tekst w JATS daje „A. B.” — bez spacji w miejscu końca
# akapitu identyczne streszczenia wyglądałyby na różne. Zamieniamy tylko
# granice akapitów, nie usuwamy wszystkich odstępów: „2 3-letnich”
# i „23-letnich” to różne teksty (recenzja PR 1495).
_KONIEC_AKAPITU_HTML_RE = re.compile(
    r"</(?:p|div|li|h[1-6])\s*>|<br\s*/?>", re.IGNORECASE
)


def _tekst_streszczenia(tekst):
    """Czysty tekst streszczenia do porównania, wykrywania języka
    i podobieństwa: bez znaczników JATS i HTML, także HTML-a zakodowanego
    jako tekst (tak bywa w PBN — inaczej pusty ``&lt;p&gt;&lt;/p&gt;``
    wyglądałby na niepusty tekst)."""
    from bpp.util.text import rozkoduj_zakodowany_html, streszczenie_bez_jats

    tekst = rozkoduj_zakodowany_html(streszczenie_bez_jats(tekst))
    return reguly.tekst(_KONIEC_AKAPITU_HTML_RE.sub(" ", str(tekst or "")))


def _skrot(tekst):
    return hashlib.sha1(str(tekst).encode(), usedforsecurity=False).hexdigest()[:12]


#: Streszczenia krótszego niż to nie oceniamy po wykrytym języku —
#: wykrywanie na kilku słowach (terminy, nazwy własne, skróty) bywa
#: przypadkowe, a od wyniku zależy, czy coś zostanie zastąpione.
MINIMALNA_DLUGOSC_DO_WYKRYCIA_JEZYKA = 100

#: Zastępujemy tylko streszczenie podobne do tego ze źródła (część wspólnych
#: słów w tej samej kolejności). Sam wykryty język to za mało (recenzja PR
#: 1495): „Case report” z CrossRef bywa wykrywane jako hiszpański i
#: zastąpiłoby pełne hiszpańskie streszczenie, a streszczenie dwujęzyczne
#: (akapit polski + angielski) straciłoby część polską. Wersje tego samego
#: streszczenia z CrossRef i z PBN różnią się drobiazgami (zgodność ~95%),
#: a dwujęzyczne z polskim zdaniem obok angielskiego akapitu ma ok. 82% —
#: stąd próg z zapasem po obu stronach.
PROG_PODOBIENSTWA_DO_ZASTAPIENIA = 0.85


def _podobienstwo(a, b):
    """Zgodność słów dwóch tekstów, 0–1 (kolejność ma znaczenie)."""
    return SequenceMatcher(
        None, a.casefold().split(), b.casefold().split(), autojunk=False
    ).ratio()


def _jezyk_dla_wykrytego_kodu(kod):
    """Język BPP dla kodu z detektora — dopasowanie ŚCISŁE (kod CrossRef,
    BCP 47, kod ISO języka PBN), bez dopasowania po początku skrótu, które
    z „ro” (rumuński) robi „ros.”, a z „hi” (hindi) „hiszp.”."""
    from bpp.models import Jezyk

    return Jezyk.dla_kodu(kod)


def _wykryj_jezyk(tekst, jezyk_dla_kodu=_jezyk_dla_wykrytego_kodu):
    """Język BPP streszczenia wykryty z treści albo ``None``."""
    from ..views.helpers import jezyk_tekstu

    kod = jezyk_tekstu(_tekst_streszczenia(tekst))
    return jezyk_dla_kodu(kod) if kod else None


class JezykiZPamiecia:
    """„Kod języka → język BPP” z pamięcią podręczną, dla wołających, którzy
    porównują wiele rekordów naraz (komparator PBN liczy tysiące prac).
    Wywołanie — dopasowanie kodu ze źródła; ``wykryty`` — ścisłe
    dopasowanie kodu z detektora języka. Bez pamięci każda praca ze
    streszczeniem bez języka pytałaby bazę od nowa (do 6 zapytań)."""

    def __init__(self):
        self._ze_zrodla = {}
        self._wykryte = {}

    def __call__(self, kod):
        if kod not in self._ze_zrodla:
            self._ze_zrodla[kod] = _znajdz_jezyk(kod)
        return self._ze_zrodla[kod]

    def wykryty(self, kod):
        if kod not in self._wykryte:
            self._wykryte[kod] = _jezyk_dla_wykrytego_kodu(kod)
        return self._wykryte[kod]


@dataclass
class _Streszczenie:
    pk: int
    tekst: str
    jezyk_id: int | None


class _StreszczeniaRekordu:
    """Streszczenia rekordu; każde dopasowane do streszczenia ze źródła raz."""

    def __init__(self, rekord, jezyk_dla_kodu):
        # Stała kolejność (modele streszczeń nie mają ``Meta.ordering``) —
        # podgląd i zatwierdzenie muszą wybrać te same pary. Sortujemy
        # w Pythonie: ``order_by`` pominąłby ``prefetch_related`` komparatora
        # i pytał bazę osobno dla każdej pracy.
        self.wszystkie = [
            _Streszczenie(s.pk, s.streszczenie, s.jezyk_streszczenia_id)
            for s in sorted(rekord.streszczenia.all(), key=lambda s: s.pk)
            if reguly.tekst(s.streszczenie)
        ]
        self.wolne = list(range(len(self.wszystkie)))
        self._jezyk_dla_kodu = jezyk_dla_kodu
        self._wykryte = {}
        self._teksty = {}

    def tekst(self, s):
        if s.pk not in self._teksty:
            self._teksty[s.pk] = _tekst_streszczenia(s.tekst)
        return self._teksty[s.pk]

    def _wez(self, warunek):
        for nr in self.wolne:
            if warunek(self.wszystkie[nr]):
                self.wolne.remove(nr)
                return self.wszystkie[nr]
        return None

    def o_tekscie(self, tekst, warunek=lambda _s: True):
        """Streszczenie o tym samym tekście — znaczniki JATS/HTML, nagłówek
        „Abstract” i granice akapitów bez znaczenia (FD#739)."""
        norm = _tekst_streszczenia(tekst)
        return self._wez(lambda s: self.tekst(s) == norm and warunek(s))

    def w_jezyku(self, jezyk, kod, tekst):
        """Streszczenie rekordu w języku streszczenia ze źródła. Źródło bez
        języków i jedno streszczenie w rekordzie — porównujemy je ze sobą.

        FD#739: gdy rekord nie ma streszczenia w tym języku, ale ma
        streszczenie BEZ języka napisane w tym języku (typowo: skopiowane
        wcześniej z CrossRef), to ono jest odpowiednikiem; z kilku takich —
        najbardziej podobne do tekstu ze źródła (nie pierwsze z bazy)."""
        if jezyk is not None:
            odpowiednik = self._wez(lambda s: s.jezyk_id == jezyk.pk)
            if odpowiednik is not None:
                return odpowiednik
            kandydaci = [
                self.wszystkie[nr]
                for nr in self.wolne
                if self.wszystkie[nr].jezyk_id is None
                and self.wykryty_jezyk(self.wszystkie[nr]) == jezyk.pk
            ]
            if not kandydaci:
                return None
            zrodlo = _tekst_streszczenia(tekst)
            najlepszy = max(
                kandydaci, key=lambda s: _podobienstwo(self.tekst(s), zrodlo)
            )
            return self._wez(lambda s: s is najlepszy)
        if kod is None and len(self.wszystkie) == 1:
            return self._wez(lambda _s: True)
        return None

    def wykryty_jezyk(self, s):
        """Id języka BPP wykrytego z treści (raz na streszczenie); ``None``
        także dla zbyt krótkiego streszczenia."""
        if s.pk not in self._wykryte:
            jezyk = None
            if len(self.tekst(s)) >= MINIMALNA_DLUGOSC_DO_WYKRYCIA_JEZYKA:
                jezyk = _wykryj_jezyk(s.tekst, self._jezyk_dla_kodu)
            self._wykryte[s.pk] = jezyk.pk if jezyk is not None else None
        return self._wykryte[s.pk]

    def niedopasowane(self):
        return [self.wszystkie[nr].tekst for nr in self.wolne]


def _wiersze_streszczen(rekord, publikacja, znajdz_jezyk):
    """Streszczenia jako pary język–tekst.

    Streszczenie ze źródła jest zgodne, gdy rekord ma streszczenie o tym
    samym tekście. Gdy nie ma: jeśli rekord ma streszczenie W TYM SAMYM
    JĘZYKU — „różne” (porównanie z nim), inaczej „brak w BPP” (rekord może
    mieć streszczenia w innych językach — to nie zastępuje brakującego).
    Streszczenia rekordu bez odpowiednika w źródle to „brak w źródle”.
    Przeniesienie DODAJE streszczenie — istniejących nie rusza; wyjątek
    (FD#739): podobny odpowiednik bez określonego języka jest zastępowany."""
    if not hasattr(rekord, "streszczenia"):
        return
    jezyk_dla_kodu = getattr(znajdz_jezyk, "wykryty", _jezyk_dla_wykrytego_kodu)
    obecne = _StreszczeniaRekordu(rekord, jezyk_dla_kodu)
    zrodla = _streszczenia_zrodla(publikacja)
    jezyki = [znajdz_jezyk(kod) if kod else None for _tekst, kod in zrodla]

    # Najpierw WSZYSTKIE pary o tym samym tekście, dopiero potem parowanie po
    # języku — inaczej wynik zależałby od kolejności streszczeń w źródle.
    # Przy identycznych tekstach najpierw te o zgodnym języku, potem bez
    # języka, na końcu pozostałe: ten sam tekst w BPP raz bez języka, raz
    # jako angielski, a w PBN pod „eng” i „pol” — angielski ma trafić do
    # „eng”, nie na krzyż (recenzja PR 1495).
    def zgodny_jezyk(jezyk):
        return lambda s: jezyk is not None and s.jezyk_id == jezyk.pk

    takie_same = [None] * len(zrodla)
    for warunek_dla in (
        zgodny_jezyk,
        lambda _jezyk: lambda s: s.jezyk_id is None,
        lambda _jezyk: lambda _s: True,
    ):
        for nr, (tekst, _kod) in enumerate(zrodla):
            if takie_same[nr] is None:
                takie_same[nr] = obecne.o_tekscie(tekst, warunek_dla(jezyki[nr]))

    for nr, (tekst, kod) in enumerate(zrodla):
        yield _wiersz_streszczenia(
            nr, tekst, kod, jezyki[nr], obecne, takie_same[nr], jezyk_dla_kodu
        )
    for nr, tekst in enumerate(obecne.niedopasowane()):
        yield Wiersz(
            klucz=f"streszczenie-bpp-{nr}",
            etykieta=gettext_lazy("Streszczenie"),
            status=BRAK_W_ZRODLE,
            bpp=reguly.odstepy(tekst),
        )


def _wiersz_streszczenia(nr, tekst, kod, jezyk, obecne, taki_sam, jezyk_dla_kodu):
    def etykieta():
        # Nazwa języka w języku interfejsu (słownik ma nazwy angielskie).
        nazwa_jezyka = str(jezyk) if jezyk is not None else (kod or "")
        if not nazwa_jezyka:
            return gettext("Streszczenie")
        return gettext("Streszczenie (%(jezyk)s)") % {"jezyk": nazwa_jezyka}

    wiersz = Wiersz(
        klucz=f"streszczenie-{nr}",
        etykieta=_leniwie(etykieta),
        status=ZGODNE,
        zrodlo=tekst,
        bpp=tekst,
        po_zapisie=True,
    )
    # Język, w którym streszczenie ze źródła trafi do BPP: podany przez
    # źródło, a gdy go nie podaje (CrossRef) — wykryty z treści.
    docelowy = jezyk if kod else _wykryj_jezyk(tekst, jezyk_dla_kodu)
    if taki_sam is not None:
        return _porzadkowanie_streszczenia(wiersz, taki_sam, docelowy, obecne)

    # Źródło bez języka (CrossRef): odpowiednika szukamy najpierw w języku
    # wykrytym z treści, potem jak dotąd (jedyne streszczenie rekordu).
    odpowiednik = obecne.w_jezyku(jezyk or docelowy, kod, tekst)
    if odpowiednik is None and jezyk is None and docelowy is not None:
        odpowiednik = obecne.w_jezyku(None, kod, tekst)
    wiersz.status = ROZNE if odpowiednik is not None else BRAK_W_BPP
    wiersz.bpp = reguly.odstepy(odpowiednik.tekst) if odpowiednik else PUSTE
    wiersz.zmiana = _zmiana(wiersz.status, wiersz.bpp, tekst)
    # Do tokenu język, w którym streszczenie zostanie dodane — zmiana słownika
    # języków między podglądem a zatwierdzeniem nie może dodać streszczenia
    # w innym języku, niż pokazał podgląd (recenzja PR 1495).
    wiersz.operacja = f"dodaj:{docelowy.pk if docelowy is not None else ''}"
    # FD#739: odpowiednik bez języka, napisany w języku streszczenia ze
    # źródła i PODOBNY do niego, jest zastępowany — nie zostaje obok.
    zastap = None
    if (
        odpowiednik is not None
        and odpowiednik.jezyk_id is None
        and docelowy is not None
        and obecne.wykryty_jezyk(odpowiednik) == docelowy.pk
        and _podobienstwo(obecne.tekst(odpowiednik), _tekst_streszczenia(tekst))
        >= PROG_PODOBIENSTWA_DO_ZASTAPIENIA
    ):
        zastap = odpowiednik.pk
        # Do tokenu: które streszczenie, jaki język i pełny tekst w BPP (także
        # podział na akapity, którego ``bpp`` po ujednoliceniu nie pokazuje).
        wiersz.operacja = f"zastap:{zastap}:{docelowy.pk}:{_skrot(odpowiednik.tekst)}"
        wiersz.uwaga = _uwaga_z_jezykiem(
            "W BPP to streszczenie nie ma określonego języka. Przeniesienie "
            "zastąpi je streszczeniem ze źródła i ustawi mu język „%(jezyk)s”.",
            docelowy,
        )
    elif obecne.wszystkie:
        wiersz.uwaga = gettext_lazy(
            "Przeniesienie doda kolejne streszczenie — istniejące zostaną."
        )

    def zastosuj(r):
        stare = (
            r.streszczenia.filter(pk=zastap, jezyk_streszczenia__isnull=True).first()
            if zastap is not None
            else None
        )
        if stare is not None:
            stare.streszczenie = tekst
            stare.jezyk_streszczenia = docelowy
            stare.save()
            return
        r.streszczenia.create(streszczenie=tekst, jezyk_streszczenia=docelowy)

    wiersz.zastosuj = zastosuj
    return wiersz


def _porzadkowanie_streszczenia(wiersz, odpowiednik, docelowy, obecne):
    """Rekord ma streszczenie o tym samym tekście (wiersz zgodny). FD#739:
    gdy nie ma ono języka, przeniesienie go ustawia — tekst z BPP zostaje
    bez zmian (także znaczniki JATS; zdejmuje je wysyłka do PBN)."""
    # Kolumna „Rekord w BPP” — prawdziwy tekst rekordu (np. ze znacznikami
    # JATS), nie tekst ze źródła.
    wiersz.bpp = reguly.odstepy(odpowiednik.tekst)
    if odpowiednik.jezyk_id is not None or docelowy is None:
        return wiersz
    # Język z PBN nie musi być językiem tekstu: dotychczasowy eksport wysyłał
    # streszczenia bez języka z językiem PUBLIKACJI, więc angielski tekst
    # wraca z PBN jako „pol”. Gdy treść wyraźnie jest w innym języku, nie
    # proponujemy ustawienia złego (recenzja PR 1495). Za krótkiej treści nie
    # oceniamy — wtedy decyduje redaktor.
    wykryty = obecne.wykryty_jezyk(odpowiednik)
    if wykryty is not None and wykryty != docelowy.pk:
        return wiersz
    wiersz.operacja = f"jezyk:{odpowiednik.pk}:{docelowy.pk}"
    wiersz.uwaga = _uwaga_z_jezykiem(
        "W BPP to streszczenie ma ten sam tekst, ale bez określonego języka. "
        "Przeniesienie ustawi mu język „%(jezyk)s”.",
        docelowy,
    )
    wiersz.porzadkuje = True

    def zastosuj(r, pk=odpowiednik.pk):
        stare = r.streszczenia.filter(pk=pk, jezyk_streszczenia__isnull=True).first()
        if stare is not None:
            stare.jezyk_streszczenia = docelowy
            stare.save()

    wiersz.zastosuj = zastosuj
    return wiersz


def _wiersz_www(rekord, p):
    """Adres strony publikacji. PBN podaje publiczny adres (``publicUri``),
    więc trafia do pola wolnego dostępu; CrossRef — adres u wydawcy, często
    za opłatą — do pola płatnego. Adres w drugim polu też jest „na miejscu”.
    Odnośników doi.org BPP nie przyjmuje w żadnym z pól (tworzy je sam)."""
    if p.extra.get("pbn_uid"):
        nazwa, alternatywa = "public_www", "www"
    else:
        nazwa, alternatywa = "www", "public_www"
    return _wiersz_prosty(
        rekord,
        nazwa,
        p.url,
        normalizuj=reguly.adres,
        alternatywa=alternatywa,
        walidatory=(nie_zawiera_adresu_doi_org,),
        brak_sprawdza_alternatywe=True,
    )


#: Etykiety pól Open Access na ekranie wzbogacania — jednakowe dla wydawnictw
#: ciągłych i zwartych (w zwartych „tryb dostępu” nie ma ``verbose_name``).
ETYKIETY_OA = {
    "openaccess_tryb_dostepu": gettext_lazy("OpenAccess: tryb dostępu"),
    "openaccess_wersja_tekstu": gettext_lazy("OpenAccess: wersja tekstu"),
    "openaccess_czas_publikacji": gettext_lazy("OpenAccess: czas udostępnienia"),
    "openaccess_ilosc_miesiecy": gettext_lazy("OpenAccess: ilość miesięcy"),
}

KLUCZ_DATY_OA = "openaccess_data_udostepnienia"


def _open_access(p):
    """``(jest, blok)`` — czy źródło w ogóle podaje dane Open Access poza
    licencją (tylko PBN; CrossRef nie ma takich pól, więc nie pokazujemy dla
    niego wierszy „brak w źródle”) i blok ``openAccess`` (może być ``None``)."""
    if openaccess_pbn.KLUCZ not in p.extra:
        return False, None
    return True, p.extra.get(openaccess_pbn.KLUCZ) or {}


def _wiersz_oa_slownikowy(rekord, p, nazwa):
    jest, oa = _open_access(p)
    if not jest:
        return None
    return _wiersz_slownikowy(
        rekord,
        nazwa,
        oa.get(openaccess_pbn.POLA_SLOWNIKOWE[nazwa]),
        lambda kod: openaccess_pbn.znajdz_w_slowniku(type(rekord), nazwa, kod),
        gettext_lazy(
            "Tej wartości nie ma w słowniku Open Access BPP (Dane systemowe)."
        ),
        etykieta=ETYKIETY_OA[nazwa],
    )


def _wiersz_oa_miesiecy(rekord, p):
    jest, oa = _open_access(p)
    if not jest:
        return None
    miesiace = openaccess_pbn.ilosc_miesiecy(oa)
    wiersz = _wiersz_prosty(
        rekord,
        "openaccess_ilosc_miesiecy",
        # Jako tekst: zero to prawidłowa wartość (eksport do PBN wysyła
        # ``months: "0"``), a ``_wiersz_prosty`` pokazałby je jako „—”.
        str(miesiace) if miesiace is not None else None,
        normalizuj=reguly.rok,
        do_zapisu=int,
    )
    if wiersz is None:
        return None
    wiersz.etykieta = ETYKIETY_OA["openaccess_ilosc_miesiecy"]
    obecna = rekord.openaccess_ilosc_miesiecy
    wiersz.bpp = str(obecna) if obecna is not None else PUSTE
    wiersz.zmiana = _zmiana(wiersz.status, wiersz.bpp, wiersz.zrodlo)
    return wiersz


def _data_oa_tekst(data, rok, miesiac):
    if data is not None:
        return data.strftime("%d.%m.%Y")
    if rok is not None and miesiac is not None:
        return f"{miesiac:02d}.{rok}"
    return ""


def _wiersz_oa_daty(rekord, p):
    """Data udostępnienia w otwartym dostępie: pełna data albo miesiąc i rok
    (FD#281). Jeden wiersz dla trzech pól rekordu — przeniesienie ustawia
    jedną postać i czyści drugą (rekord nie może mieć obu naraz)."""
    jest, oa = _open_access(p)
    if not jest or any(_pole(rekord, n) is None for n in openaccess_pbn.POLA_DATY):
        return None
    nowe = openaccess_pbn.data_udostepnienia(oa)
    obecne = tuple(getattr(rekord, n) for n in openaccess_pbn.POLA_DATY)
    zrodlo, bpp = _data_oa_tekst(*nowe), _data_oa_tekst(*obecne)
    if not zrodlo and not bpp:
        return None
    wiersz = Wiersz(
        klucz=KLUCZ_DATY_OA,
        etykieta=gettext_lazy("OpenAccess: data udostępnienia"),
        status=ZGODNE,
        zrodlo=zrodlo or PUSTE,
        bpp=bpp or PUSTE,
    )
    if not zrodlo:
        wiersz.status = BRAK_W_ZRODLE
        return wiersz
    if zrodlo == bpp:
        return wiersz
    wiersz.status = ROZNE if bpp else BRAK_W_BPP
    wiersz.zmiana = _zmiana(wiersz.status, wiersz.bpp, wiersz.zrodlo)

    def zastosuj(r, nowe=nowe):
        for nazwa, wartosc in zip(openaccess_pbn.POLA_DATY, nowe, strict=True):
            setattr(r, nazwa, wartosc)

    wiersz.zastosuj = zastosuj
    wiersz.pola_rekordu = openaccess_pbn.POLA_DATY
    return wiersz


def _prosty(nazwa, wartosc, blizniacze=None, **opcje):
    """``blizniacze`` — wartość ze źródła dla pola ``alternatywa``."""

    def wiersz(rekord, p, _jezyk):
        return _wiersz_prosty(
            rekord,
            nazwa,
            wartosc(p),
            wartosc_alternatywy=blizniacze(p) if blizniacze else None,
            **opcje,
        )

    return wiersz


#: Pola porównania w kolejności wyświetlania: nazwa → funkcja
#: ``(rekord, publikacja, znajdz_jezyk)`` zwracająca wiersz, listę wierszy
#: albo ``None`` (pole nie dotyczy rekordu / puste po obu stronach).
POLA = {
    "tytul_oryginalny": _prosty(
        "tytul_oryginalny", lambda p: p.title, normalizuj=reguly.tytul
    ),
    "tytul": _prosty(
        "tytul",
        lambda p: p.extra.get("original_title"),
        normalizuj=reguly.tytul,
        pomin_gdy_brak_w_zrodle=True,
    ),
    "rok": _prosty("rok", lambda p: p.year, normalizuj=reguly.rok, do_zapisu=int),
    "doi": _prosty("doi", lambda p: p.doi, normalizuj=reguly.doi, do_zapisu=reguly.doi),
    "tom": _prosty("tom", lambda p: p.volume),
    "nr_zeszytu": _prosty("nr_zeszytu", lambda p: p.issue),
    "strony": _prosty("strony", lambda p: p.pages, normalizuj=reguly.strony),
    "issn": _prosty(
        "issn",
        lambda p: p.issn,
        blizniacze=lambda p: p.e_issn,
        normalizuj=reguly.numer,
        alternatywa="e_issn",
    ),
    "e_issn": _prosty(
        "e_issn",
        lambda p: p.e_issn,
        blizniacze=lambda p: p.issn,
        normalizuj=reguly.numer,
        alternatywa="issn",
    ),
    "isbn": _prosty(
        "isbn",
        lambda p: p.isbn,
        blizniacze=lambda p: p.e_isbn,
        normalizuj=reguly.numer,
        alternatywa="e_isbn",
    ),
    "e_isbn": _prosty(
        "e_isbn",
        lambda p: p.e_isbn,
        blizniacze=lambda p: p.isbn,
        normalizuj=reguly.numer,
        alternatywa="isbn",
    ),
    "www": lambda rekord, p, _jezyk: _wiersz_www(rekord, p),
    "jezyk": lambda rekord, p, jezyk: _wiersz_slownikowy(
        rekord,
        "jezyk",
        p.language,
        jezyk,
        gettext_lazy(
            "Tego języka nie ma w słowniku języków BPP (Dane systemowe → Języki)."
        ),
    ),
    "openaccess_licencja": lambda rekord, p, _jezyk: _wiersz_slownikowy(
        rekord,
        "openaccess_licencja",
        p.license_url,
        _znajdz_licencje,
        gettext_lazy("Tej licencji nie ma w słowniku licencji otwartego dostępu BPP."),
    ),
    # FD#722: pozostałe dane Open Access (tylko PBN).
    "openaccess_tryb_dostepu": lambda rekord, p, _jezyk: _wiersz_oa_slownikowy(
        rekord, p, "openaccess_tryb_dostepu"
    ),
    "openaccess_wersja_tekstu": lambda rekord, p, _jezyk: _wiersz_oa_slownikowy(
        rekord, p, "openaccess_wersja_tekstu"
    ),
    "openaccess_czas_publikacji": lambda rekord, p, _jezyk: _wiersz_oa_slownikowy(
        rekord, p, "openaccess_czas_publikacji"
    ),
    "openaccess_ilosc_miesiecy": lambda rekord, p, _jezyk: _wiersz_oa_miesiecy(
        rekord, p
    ),
    KLUCZ_DATY_OA: lambda rekord, p, _jezyk: _wiersz_oa_daty(rekord, p),
    "slowa_kluczowe": lambda rekord, p, _jezyk: list(
        _wiersze_slow_kluczowych(rekord, p)
    ),
    "streszczenie": lambda rekord, p, jezyk: list(
        _wiersze_streszczen(rekord, p, jezyk)
    ),
}


def porownaj(rekord, publikacja, pola=None, znajdz_jezyk=None) -> list[Wiersz]:
    """Wiersze porównania rekordu BPP z danymi ze źródła (``publikacja``).

    ``pola`` — nazwy z ``POLA`` (domyślnie wszystkie); liczone są tylko one.
    ``znajdz_jezyk`` — funkcja „kod języka → język BPP”; wołający, który
    porównuje wiele rekordów naraz, podaje wersję z pamięcią podręczną."""
    znajdz_jezyk = znajdz_jezyk or _znajdz_jezyk
    wiersze = []
    for nazwa in pola if pola is not None else POLA:
        wynik = POLA[nazwa](rekord, publikacja, znajdz_jezyk)
        if isinstance(wynik, list):
            wiersze.extend(wynik)
        elif wynik is not None:
            wiersze.append(wynik)
    return wiersze


def zastosuj(rekord, wiersze, wybrane):
    """Przenieś do ``rekord`` pola wskazane w ``wybrane`` (wartości pól
    wyboru z formularza: ``klucz:token``).

    Zwraca ``(przeniesione, pominiete)`` — listy wierszy. Pominięte to pola,
    których w międzyczasie nie da się już przenieść albo których wartość
    w źródle zmieniła się od podglądu. Zapisuje rekord, gdy coś przeniesiono.
    """
    po_kluczu = {w.klucz: w for w in wiersze}
    przeniesione, pominiete = [], []
    obsluzone = set()
    for wybor in wybrane:
        klucz, _, token = str(wybor).partition(":")
        wiersz = po_kluczu.get(klucz)
        # Każde pole najwyżej raz — powtórzona wartość w formularzu nie może
        # np. dodać tego samego streszczenia dwa razy.
        if wiersz is None or klucz in obsluzone:
            continue
        obsluzone.add(klucz)
        if not wiersz.mozna_przeniesc or wiersz.token != token:
            pominiete.append(wiersz)
            continue
        przeniesione.append(wiersz)
    if not przeniesione:
        return przeniesione, pominiete
    for wiersz in przeniesione:
        if not wiersz.po_zapisie:
            wiersz.zastosuj(rekord)
    # Zapisujemy WYŁĄCZNIE kolumny wybranych pól (plus datę ostatniej
    # zmiany): pełny ``save()`` zapisałby cały wiersz i uruchomił porządki
    # na polach, których redaktor nie zaznaczył (np. czyszczenie adresów WWW
    # o niedozwolonym schemacie). Przy samych relacjach (słowa kluczowe,
    # streszczenia) zapis dotyka tylko daty ostatniej zmiany. Opis
    # bibliograficzny i pozostałe pola wyliczane odświeżają się jak zwykle —
    # zależą od wyzwalaczy w bazie, nie od pełnego zapisu.
    kolumny = {nazwa for wiersz in przeniesione for nazwa in wiersz.pola_rekordu}
    if _pole(rekord, "ostatnio_zmieniony") is not None:
        kolumny.add("ostatnio_zmieniony")
    rekord.save(update_fields=sorted(kolumny))
    for wiersz in przeniesione:
        if wiersz.po_zapisie:
            wiersz.zastosuj(rekord)
    return przeniesione, pominiete
