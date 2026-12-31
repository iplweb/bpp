"""Zakładki kroków kreatora importu — pasek na górze każdego ekranu sesji.

Kolejność kroków jest ta sama, co w widokach kreatora:

    pobranie → inne źródła (``zrodla``) → dane pracy (``verify``) →
    klasyfikacja (``klasyfikacja``) → źródło (``source``) → autorzy
    (``authors``) → punktacja → przegląd (``review``) → [tworzenie pracy]
    → utworzono (``done``)

„Dane pracy” tylko pokazują pobrane pola; formularz (rodzaj rekordu, rok,
charakter, typ MNiSW, język) to „Klasyfikacja”. Zakładka „Tworzenie
pracy” jest tylko na ekranie postępu tworzenia i przy błędzie tworzenia.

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
from django.utils.translation import gettext as _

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
        return _("Wydawca")
    return _("Źródło")


def _definicje(session):
    """Lista ``(klucz, etykieta, nazwa adresu albo None)`` dla sesji."""
    from .wzbogacanie.dodawanie_autorow import jest_sesja_wzbogacania

    if session is None:
        # Formularz pobrania danych — sesji jeszcze nie ma.
        return [
            ("dane", _("Pobranie"), None),
            ("zrodla", _("Inne źródła"), None),
            ("verify", _("Dane pracy"), None),
            ("klasyfikacja", _("Klasyfikacja"), None),
            ("source", _("Źródło"), None),
            ("authors", _("Autorzy"), None),
            ("punktacja", _("Punktacja"), None),
            ("review", _("Przegląd"), None),
        ]
    if jest_sesja_wzbogacania(session):
        return [
            ("authors", _("Autorzy"), "authors"),
            ("dodanie", _("Dodanie do rekordu"), None),
        ]
    patent = session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT
    kroki = [("dane", _("Pobranie"), None)]
    if not patent:
        kroki.append(("zrodla", _("Inne źródła"), "zrodla"))
    kroki.append(("verify", _("Dane pracy"), "verify"))
    kroki.append(("klasyfikacja", _("Klasyfikacja"), "klasyfikacja"))
    if not patent:
        kroki.append(("source", _etykieta_zrodla(session), "source"))
    kroki += [
        ("authors", _("Autorzy"), "authors"),
        ("punktacja", _("Punktacja"), "punktacja"),
        ("review", _("Przegląd"), "review"),
    ]
    if _tworzenie_pracy(session):
        kroki.append(("tworzenie", _("Tworzenie pracy"), None))
    if session.status == ImportSession.Status.COMPLETED:
        kroki.append(("done", _("Utworzono"), "done"))
    return kroki


def _tworzenie_pracy(session):
    """Czy sesja jest na etapie tworzenia rekordu (trwa albo się nie udało)."""
    return session.status == ImportSession.Status.CREATING or (
        session.status == ImportSession.Status.IMPORT_FAILED
        and session.last_failed_stage == "create"
    )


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
        return "tworzenie"
    if nazwa in klucze:
        return nazwa
    # Sesja anulowana (brak kroku do kontynuacji): nie wiemy, dokąd doszła —
    # dostępny zostaje tylko pierwszy krok z adresem.
    return next((k for k, _e, url in _definicje(session) if url), klucze[0])


def _problem_autorow(session):
    """Opis problemu blokującego przejście dalej z kroku „Autorzy” albo ``""``."""
    from .inny_pbn_uid import wiersze_bez_zgody
    from .views.publikacja import autorzy_bez_jednostki, zdublowani_autorzy

    if session.authors.filter(matched_autor=None).exists():
        return _("Są niedopasowani autorzy")
    if wiersze_bez_zgody(session):
        return _("Autorzy z innym PBN UID niż w danych pracy")
    if zdublowani_autorzy(session):
        return _("Ta sama osoba na kilku pozycjach listy")
    if autorzy_bez_jednostki(session):
        return _("Autorzy bez jednostki")
    return ""


def _oznacz_problemy(session, zakladki, klucz_granicy):
    """Czerwone znaczniki: nieudane pobranie/tworzenie pracy na zakładce
    etapu, który padł, oraz problemy blokujące krok „Autorzy”."""
    if session.status == ImportSession.Status.IMPORT_FAILED:
        nieznany = session.nie_znaleziono_w_zrodle
        for zakladka in zakladki:
            if zakladka.klucz == klucz_granicy:
                zakladka.problem = (
                    _("Tworzenie pracy nie powiodło się")
                    if zakladka.klucz == "tworzenie"
                    else _("Źródło nie zna tego identyfikatora")
                    if nieznany
                    else _("Pobieranie danych nie powiodło się")
                )

    if not session.tylko_do_odczytu:
        for zakladka in zakladki:
            if zakladka.klucz == "authors" and (
                zakladka.stan != NIEDOSTEPNY or zakladka.biezaca
            ):
                zakladka.problem = _problem_autorow(session)


def zakladki_krokow(session, biezacy):
    """Zakładki kroków dla ekranu ``biezacy`` (klucz kroku) sesji ``session``
    (``None`` na formularzu pobrania danych)."""
    definicje = _definicje(session)
    klucze = [klucz for klucz, _e, _u in definicje]
    if session is None:
        do_kontynuacji = "dane"
    else:
        do_kontynuacji = _klucz_kroku_do_kontynuacji(session, klucze)
    if do_kontynuacji == "verify" and "klasyfikacja" in klucze:
        # „Dane pracy” się tylko ogląda — od razu można przejść do klasyfikacji.
        do_kontynuacji = "klasyfikacja"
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

    if session is not None:
        _oznacz_problemy(session, zakladki, klucze[granica])
    return zakladki


def kroki_importu(session, biezacy, htmx=True):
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
        # Strona statusu zadania nie ma #importer-wizard — zwykłe linki.
        "htmx": htmx,
    }
