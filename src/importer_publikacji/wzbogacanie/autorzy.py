"""Porównanie listy autorów ze źródła z autorami rekordu (tylko podgląd).

Dopasowanie po kolei: identyfikator osoby w PBN → ORCID → nazwisko i imię.
Różne ORCID i dwa różne pełne imiona wykluczają dopasowanie po nazwisku.
Sam inny identyfikator osoby w PBN — nie: PBN ma zdublowane rekordy osób,
więc przy zgodnym nazwisku i pełnym imieniu osoba jest „do sprawdzenia”
(nie trafia do kreatora jako brakująca, żeby nie powstał duplikat w BPP);
przy samym inicjale inny identyfikator PBN dalej wyklucza dopasowanie.
Gdy kilku autorów rekordu pasuje równie dobrze, osoba też jest „do
sprawdzenia”, nie „zgodna”. Autorów nie przenosimy: dodanie autora wymaga
wskazania jednostki i dyscypliny, a to robi się w kroku „Autorzy” importera.
Autorów „tylko w BPP” redaktor może usunąć z rekordu (``usun_nadmiarowych``).
"""

from dataclasses import dataclass, field

from import_common.normalization import (
    normalize_nazwisko_do_porownania,
    normalize_orcid,
    polish_english_first_name_variants,
)

ZGODNY = "zgodny"
INNA_KOLEJNOSC = "inna kolejność"
BRAK_W_BPP = "brak w BPP"
TYLKO_W_BPP = "tylko w BPP"
#: Kilku autorów rekordu pasuje równie dobrze (to samo nazwisko i inicjał).
DO_SPRAWDZENIA = "do sprawdzenia"

#: Powyżej tylu osób pokazujemy same różnice (prace z setkami autorów).
LIMIT_PELNEJ_LISTY = 60


@dataclass
class WierszAutora:
    status: str
    zrodlo: str = ""
    nr_zrodlo: int | None = None
    bpp: str = ""
    nr_bpp: int | None = None
    sposob: str = ""
    #: Osoba ze źródła (słownik dostawcy) — dla brakujących w BPP.
    osoba: dict | None = field(default=None, repr=False)
    #: Inny autor BPP, do którego należy identyfikator osoby podany przez
    #: PBN — gdy dopasowany autor rekordu ma inny (FD#727): zwykle to ten
    #: sam człowiek zdublowany w BPP, do scalenia w deduplikatorze autorów.
    autor_wg_pbn: object | None = field(default=None, repr=False)
    #: Klucz powiązania rekordu z autorem — dla autorów „tylko w BPP”,
    #: których redaktor może usunąć z rekordu.
    powiazanie_pk: int | None = None


@dataclass
class PorownanieAutorow:
    wiersze: list[WierszAutora] = field(default_factory=list)
    w_zrodle: int = 0
    w_bpp: int = 0

    def _ile(self, status):
        return sum(1 for w in self.wiersze if w.status == status)

    @property
    def osoby_brakujace(self):
        """Osoby ze źródła, których nie ma w rekordzie (w kolejności źródła)."""
        return [w.osoba for w in self.wiersze if w.status == BRAK_W_BPP]

    @property
    def brakujacy(self):
        return self._ile(BRAK_W_BPP)

    @property
    def nadmiarowi(self):
        return self._ile(TYLKO_W_BPP)

    @property
    def inna_kolejnosc(self):
        return self._ile(INNA_KOLEJNOSC)

    @property
    def do_sprawdzenia(self):
        return self._ile(DO_SPRAWDZENIA)

    @property
    def zgodni(self):
        return self._ile(ZGODNY)

    @property
    def sa_roznice(self):
        return bool(
            self.brakujacy
            or self.nadmiarowi
            or self.inna_kolejnosc
            or self.do_sprawdzenia
        )

    @property
    def widoczne(self):
        """Wiersze do tabeli: przy długich listach — same różnice."""
        if len(self.wiersze) <= LIMIT_PELNEJ_LISTY:
            return self.wiersze
        return [w for w in self.wiersze if w.status != ZGODNY]

    @property
    def ukryci_zgodni(self):
        return len(self.wiersze) - len(self.widoczne)


def _nazwisko(wartosc):
    return normalize_nazwisko_do_porownania(wartosc or "")


def _pierwsze_imie(imiona):
    """Pierwsze imię małymi literami, bez kropki („J.” → „j”)."""
    czesci = normalize_nazwisko_do_porownania(imiona or "").replace(".", " ").split()
    return czesci[0] if czesci else ""


def _orcid(wartosc):
    return (normalize_orcid(wartosc or "") or "").upper()


PELNE_IMIE = "nazwisko i imię"
INICJAL = "nazwisko i inicjał imienia"
#: Dopisek do sposobu dopasowania, gdy identyfikatory osoby w PBN się różnią.
INNY_PBN_UID = "inny identyfikator osoby w PBN — możliwy duplikat osoby w PBN"


def _zgodnosc_imion(a, b):
    """Jak pasują do siebie dwa pierwsze imiona: ``PELNE_IMIE`` (to samo
    imię, także w pisowni polskiej / angielskiej), ``INICJAL`` (co najmniej
    jedna strona podaje sam inicjał albo nic i inicjały się nie wykluczają)
    albo ``None`` — dwa RÓŻNE pełne imiona (Jan ≠ Jerzy)."""
    a, b = _pierwsze_imie(a), _pierwsze_imie(b)
    if len(a) > 1 and len(b) > 1:
        warianty_a = {_pierwsze_imie(x) for x in polish_english_first_name_variants(a)}
        warianty_b = {_pierwsze_imie(x) for x in polish_english_first_name_variants(b)}
        return PELNE_IMIE if (warianty_a | {a}) & (warianty_b | {b}) else None
    if not a or not b or a[0] == b[0]:
        return INICJAL
    return None


class _AutorzyRekordu:
    """Autorzy rekordu z indeksami do dopasowania; każdy użyty raz."""

    def __init__(self, powiazania):
        self.powiazania = list(powiazania)
        self.wolne = set(range(len(self.powiazania)))
        self.po_pbn, self.po_orcid, self.po_nazwisku = {}, {}, {}
        for nr, wa in enumerate(self.powiazania):
            autor = wa.autor
            if autor.pbn_uid_id:
                self.po_pbn.setdefault(str(autor.pbn_uid_id), []).append(nr)
            if _orcid(autor.orcid):
                self.po_orcid.setdefault(_orcid(autor.orcid), []).append(nr)
            if _nazwisko(autor.nazwisko):
                self.po_nazwisku.setdefault(_nazwisko(autor.nazwisko), []).append(nr)

    def _wez(self, indeks, klucz):
        for nr in indeks.get(klucz, ()):
            if nr in self.wolne:
                self.wolne.discard(nr)
                return nr
        return None

    @staticmethod
    def _inny_orcid(osoba, autor):
        """Obie strony mają ORCID i są one RÓŻNE — to na pewno dwie osoby,
        choćby nazwisko i imię się zgadzały."""
        orcid = _orcid(osoba.get("orcid"))
        return bool(orcid and _orcid(autor.orcid) and orcid != _orcid(autor.orcid))

    @staticmethod
    def _inny_pbn_uid(osoba, autor):
        """Obie strony mają identyfikator osoby w PBN i są one RÓŻNE. Słabszy
        dowód niż ORCID: PBN ma zdublowane rekordy tej samej osoby."""
        pbn_uid = str(osoba.get("pbn_uid") or "")
        return bool(pbn_uid and autor.pbn_uid_id and pbn_uid != str(autor.pbn_uid_id))

    def _po_nazwisku(self, osoba):
        """(numer, sposób, czy do sprawdzenia) dla dopasowania po nazwisku.

        Kandydaci to wolni autorzy rekordu o tym nazwisku, bez innego ORCID
        i bez innego pełnego imienia; z innym identyfikatorem PBN — tylko przy
        pełnym imieniu. Jeden kandydat — dopasowanie; kilku równie dobrych
        albo inny identyfikator PBN — „do sprawdzenia” (redaktor rozstrzyga,
        nie algorytm). Kandydaci bez sprzeczności idą przed tymi z innym
        identyfikatorem PBN."""
        kandydaci = {PELNE_IMIE: [], INICJAL: []}
        for nr in self.po_nazwisku.get(_nazwisko(osoba.get("family")), ()):
            autor = self.powiazania[nr].autor
            if nr not in self.wolne or self._inny_orcid(osoba, autor):
                continue
            zgodnosc = _zgodnosc_imion(osoba.get("given"), autor.imiona)
            inny_pbn = self._inny_pbn_uid(osoba, autor)
            if zgodnosc == PELNE_IMIE or (zgodnosc and not inny_pbn):
                kandydaci[zgodnosc].append((inny_pbn, nr))
        for sposob in (PELNE_IMIE, INICJAL):
            if kandydaci[sposob]:
                inny_pbn, nr = min(kandydaci[sposob])
                self.wolne.discard(nr)
                kilku = len(kandydaci[sposob]) > 1
                if inny_pbn:
                    sposob = f"{sposob}; {INNY_PBN_UID}"
                return nr, sposob, inny_pbn or kilku
        return None, "", False

    def dopasuj(self, osoba):
        """(numer autora rekordu, sposób dopasowania, czy do sprawdzenia)
        albo (None, "", False)."""
        for indeks, klucz, sposob in (
            (self.po_pbn, osoba.get("pbn_uid") or None, "identyfikator PBN"),
            (self.po_orcid, _orcid(osoba.get("orcid")) or None, "ORCID"),
        ):
            if klucz is None:
                continue
            nr = self._wez(indeks, klucz)
            if nr is not None:
                return nr, sposob, False
        return self._po_nazwisku(osoba)


def _nazwa_osoby(osoba):
    return f"{osoba.get('family') or ''} {osoba.get('given') or ''}".strip() or "(?)"


def _autor_wg_pbn(osoba, autor):
    """Autor BPP z identyfikatorem osoby PBN podanym w ``osoba`` (inny niż
    ``autor``) albo ``None``."""
    from bpp.models import Autor

    pbn_uid = str(osoba.get("pbn_uid") or "")
    if not pbn_uid or pbn_uid == str(autor.pbn_uid_id or ""):
        return None
    return Autor.objects.filter(pbn_uid_id=pbn_uid).exclude(pk=autor.pk).first()


def porownaj_autorow(rekord, osoby) -> PorownanieAutorow:
    """Porównaj ``osoby`` ze źródła (słowniki ``family``/``given``/``orcid``/
    ``pbn_uid``, w kolejności ze źródła) z autorami ``rekord``."""
    powiazania = rekord.autorzy_set.select_related("autor").order_by("kolejnosc", "pk")
    autorzy = _AutorzyRekordu(powiazania)
    wynik = PorownanieAutorow(w_zrodle=len(osoby), w_bpp=len(autorzy.powiazania))

    najdalszy = -1
    for nr_zrodlo, osoba in enumerate(osoby, start=1):
        nr, sposob, do_sprawdzenia = autorzy.dopasuj(osoba)
        wiersz = WierszAutora(
            status=BRAK_W_BPP,
            zrodlo=_nazwa_osoby(osoba),
            nr_zrodlo=nr_zrodlo,
            osoba=osoba,
        )
        if nr is not None:
            wiersz.status = ZGODNY if nr > najdalszy else INNA_KOLEJNOSC
            if do_sprawdzenia:
                wiersz.status = DO_SPRAWDZENIA
            najdalszy = max(najdalszy, nr)
            wiersz.osoba = None
            autor = autorzy.powiazania[nr].autor
            if INNY_PBN_UID in sposob:
                wiersz.autor_wg_pbn = _autor_wg_pbn(osoba, autor)
            wiersz.bpp = str(autor)
            wiersz.nr_bpp = nr + 1
            wiersz.sposob = sposob
        wynik.wiersze.append(wiersz)

    for nr in sorted(autorzy.wolne):
        wynik.wiersze.append(
            WierszAutora(
                status=TYLKO_W_BPP,
                bpp=str(autorzy.powiazania[nr].autor),
                nr_bpp=nr + 1,
                powiazanie_pk=autorzy.powiazania[nr].pk,
            )
        )
    return wynik


def usun_nadmiarowych(rekord, osoby, wybrane):
    """Usuń z ``rekord`` autorów ``wybrane`` (klucze powiązań), ale tylko tych,
    którzy w porównaniu z ``osoby`` są „tylko w BPP”. Zwraca (usunięci —
    opisy osób, pominięte klucze). Wołać pod blokadą rekordu."""
    nadmiarowi = {
        w.powiazanie_pk: w.bpp
        for w in porownaj_autorow(rekord, osoby).wiersze
        if w.status == TYLKO_W_BPP
    }
    do_usuniecia = [pk for pk in wybrane if pk in nadmiarowi]
    usunieci = []
    for wa in rekord.autorzy_set.filter(pk__in=do_usuniecia).order_by("kolejnosc"):
        usunieci.append(nadmiarowi[wa.pk])
        wa.delete()
    return usunieci, [pk for pk in wybrane if pk not in nadmiarowi]
