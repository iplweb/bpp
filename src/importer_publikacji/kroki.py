"""Zakładki kroków kreatora importu — pasek na górze każdego ekranu sesji.

Kolejność kroków jest ta sama, co w widokach kreatora:

    dane → inne źródła (``zrodla``) → weryfikacja (``verify``) → źródło
    (``source``) → autorzy (``authors``) → punktacja → przegląd (``review``)
    → utworzono (``done``)

Patent pomija „Inne źródła” i „Źródło” (te widoki przekierowują patent
dalej — ``_patent_guard``). Sesja dodająca autorów do istniejącego rekordu
(FD#517) ma jeden krok „Autorzy”, po którym autorzy trafiają do rekordu.
Dawny krok „Sprawdź w PBN” (``pbn``) nie ma zakładki: odpowiednik w PBN
wybiera się w „Innych źródłach”.

Stan zakładki liczymy ze statusu sesji (``nazwa_kroku_do_kontynuacji``):
kroki przed krokiem do kontynuacji są zrobione, sam ten krok jest
następny do zrobienia, dalsze — niedostępne. Moduł niczego nie zapisuje.
"""

from dataclasses import dataclass

from django.urls import reverse

from .models import ImportSession

ZROBIONY = "zrobiony"
DO_ZROBIENIA = "do-zrobienia"
NIEDOSTEPNY = "niedostepny"


@dataclass
class Zakladka:
    klucz: str
    etykieta: str
    url: str | None
    stan: str = NIEDOSTEPNY
    biezaca: bool = False
    problem: str = ""

    @property
    def klikalna(self) -> bool:
        return bool(self.url) and not self.biezaca and self.stan != NIEDOSTEPNY


def _url(nazwa, session):
    return reverse(f"importer_publikacji:{nazwa}", kwargs={"session_id": session.pk})


def _etykieta_zrodla(session):
    if session.jest_wydawnictwem_zwartym:
        return "Wydawca"
    return "Źródło"


def _definicje(session):
    """Lista ``(klucz, etykieta, nazwa adresu albo None)`` dla sesji."""
    from .wzbogacanie.dodawanie_autorow import jest_sesja_wzbogacania

    if session is None:
        # Formularz pobrania danych — sesji jeszcze nie ma.
        return [
            ("dane", "Dane", None),
            ("zrodla", "Inne źródła", None),
            ("verify", "Weryfikacja", None),
            ("source", "Źródło", None),
            ("authors", "Autorzy", None),
            ("punktacja", "Punktacja", None),
            ("review", "Przegląd", None),
        ]
    if jest_sesja_wzbogacania(session):
        return [
            ("authors", "Autorzy", "authors"),
            ("dodanie", "Dodanie do rekordu", None),
        ]
    patent = session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT
    kroki = [("dane", "Dane", None)]
    if not patent:
        kroki.append(("zrodla", "Inne źródła", "zrodla"))
    kroki.append(("verify", "Weryfikacja", "verify"))
    if not patent:
        kroki.append(("source", _etykieta_zrodla(session), "source"))
    kroki += [
        ("authors", "Autorzy", "authors"),
        ("punktacja", "Punktacja", "punktacja"),
        ("review", "Przegląd", "review"),
    ]
    if session.status == ImportSession.Status.COMPLETED:
        kroki.append(("done", "Utworzono", "done"))
    return kroki


def _klucz_kroku_do_kontynuacji(session, klucze):
    """Klucz zakładki, na której sesja stoi (następna do zrobienia)."""
    nazwa = session.nazwa_kroku_do_kontynuacji()
    if nazwa == "task-status":
        if session.status == ImportSession.Status.FETCHING or (
            session.status == ImportSession.Status.IMPORT_FAILED
            and session.last_failed_stage != "create"
        ):
            return "dane"
        # Tworzenie rekordu trwa albo się nie udało — dane są przejrzane.
        return "review"
    if nazwa in klucze:
        return nazwa
    # Sesja anulowana (brak kroku do kontynuacji): nie wiemy, dokąd doszła —
    # dostępny zostaje tylko pierwszy krok z adresem.
    return next((k for k, _e, url in _definicje(session) if url), klucze[0])


def _problem_autorow(session):
    """Opis problemu blokującego przejście dalej z kroku „Autorzy” albo ``""``."""
    from .inny_pbn_uid import wiersze_bez_zgody
    from .views.publikacja import zdublowani_autorzy

    if session.authors.filter(matched_autor=None).exists():
        return "Są niedopasowani autorzy"
    if wiersze_bez_zgody(session):
        return "Autorzy z innym PBN UID niż w danych pracy"
    if zdublowani_autorzy(session):
        return "Ta sama osoba na kilku pozycjach listy"
    return ""


def zakladki_krokow(session, biezacy):
    """Zakładki kroków dla ekranu ``biezacy`` (klucz kroku) sesji ``session``
    (``None`` na formularzu pobrania danych)."""
    definicje = _definicje(session)
    klucze = [klucz for klucz, _e, _u in definicje]
    if session is None:
        do_kontynuacji = "dane"
    else:
        do_kontynuacji = _klucz_kroku_do_kontynuacji(session, klucze)
    granica = klucze.index(do_kontynuacji)

    zakladki = []
    for indeks, (klucz, etykieta, nazwa) in enumerate(definicje):
        if indeks < granica:
            stan = ZROBIONY
        elif indeks == granica:
            stan = DO_ZROBIENIA
        else:
            stan = NIEDOSTEPNY
        if session is not None and session.tylko_do_odczytu:
            stan = ZROBIONY
        zakladki.append(
            Zakladka(
                klucz=klucz,
                etykieta=etykieta,
                url=_url(nazwa, session) if nazwa else None,
                stan=stan,
                biezaca=klucz == biezacy,
            )
        )

    if session is not None and not session.tylko_do_odczytu:
        for zakladka in zakladki:
            if zakladka.klucz == "authors" and (
                zakladka.stan != NIEDOSTEPNY or zakladka.biezaca
            ):
                zakladka.problem = _problem_autorow(session)
    return zakladki


def kroki_importu(session, biezacy):
    """Wszystko, czego potrzebuje ekran kroku: zakładki oraz adresy kroku
    poprzedniego i następnego (dla „Wstecz” i — w podglądzie sesji
    zakończonej — „Dalej”). Adres ``None``, gdy krok nie ma adresu albo
    jest jeszcze niedostępny."""
    zakladki = zakladki_krokow(session, biezacy)
    klucze = [z.klucz for z in zakladki]
    wstecz = dalej = None
    dalej_htmx = True
    if biezacy in klucze:
        indeks = klucze.index(biezacy)
        if indeks > 0:
            wstecz = zakladki[indeks - 1].url
        if indeks + 1 < len(zakladki) and zakladki[indeks + 1].stan != NIEDOSTEPNY:
            dalej = zakladki[indeks + 1].url
            # Ekran „Utworzono” (DoneView) nie ma wersji fragmentu HTMX.
            dalej_htmx = zakladki[indeks + 1].klucz != "done"
    return {
        "biezacy": biezacy,
        "zakladki": zakladki,
        "wstecz_url": wstecz,
        "dalej_url": dalej,
        "dalej_htmx": dalej_htmx,
        "tylko_do_odczytu": bool(session is not None and session.tylko_do_odczytu),
    }
