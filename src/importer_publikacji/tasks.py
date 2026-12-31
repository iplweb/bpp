"""Celery taski dla wizard-a importera publikacji.

Globalny @task_failure.connect w src/django_bpp/celery_tasks.py:40-42
automatycznie raportuje wyjątki do monitoringu błędów — task body wystarczy raise
po zapisaniu user-safe message w sesji.

**Wszystkie zapisy sesji idą przez ``update_fields``** (z ``modified``,
żeby ``auto_now`` zadziałał i watchdog ``ImportSession.is_stalled()`` nie
uznał sesji za martwą). Pełne ``session.save()`` z instancji wczytanej na
starcie taska nadpisywało kolumny zmienione W MIĘDZYCZASIE przez widok —
konkretnie ``zgloszenie`` dopisywane gałęzią idempotency w ``FetchView``
(lost update: FK wracał do NULL, wiązanie ze zgłoszeniem przepadało).
"""

import logging
import time
import traceback
from contextlib import contextmanager

import requests
from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from bpp.zglaszanie_bledow import capture_exception

from .bledy_polaczenia import zglos_blad_polaczenia
from .models import ImportSession
from .porzadkowanie import ZbytDuzoDanych, uporzadkuj_wynik
from .progress import (
    BLAD_DOSTAWCY,
    CREATE_STAGES,
    FETCH_STAGES,
    ProviderReturnedNothing,
    report_progress,
    user_safe_message,
)
from .providers import get_provider

logger = logging.getLogger(__name__)

# Kolumny zapisywane przez terminalne ścieżki błędu (obie gałęzie ``except``
# oraz „dostawca nic nie zwrócił"). ``modified`` jest tu jawnie, bo
# ``auto_now`` odpala się WYŁĄCZNIE dla pól wymienionych w ``update_fields``.
_POLA_BLEDU = [
    "status",
    "last_failed_stage",
    "last_error_message",
    "last_error_traceback",
    "last_error_kind",
    "celery_task_id",
    "modified",
]


class ZadanieZastapione(Exception):
    """To zadanie pobierania nie jest już zadaniem swojej sesji.

    Strażnik uznał sesję za zawieszoną (albo redaktor ją anulował) i być
    może kliknięto „Ponów” — nowe zadanie pracuje na tej samej sesji. Stare
    ma się wycofać bez zapisywania czegokolwiek, inaczej dopisałoby autorów
    drugi raz albo nadpisało stan nowego zadania.
    """


def _jest_wlascicielem(task, stan) -> bool:
    """Czy ``stan`` = (status, celery_task_id) sesji pozwala temu zadaniu
    pisać. Puste ``celery_task_id`` dopuszczamy: tak wygląda sesja, której
    zadanie uruchomiono bezpośrednio (testy, zadania wysłane przed FD#512);
    widoki zapisują identyfikator przed wysłaniem zadania, a strażnik
    i „Ponów” zmieniają status albo identyfikator."""
    moje_id = task.request.id
    return (
        stan is not None
        and stan[0] == ImportSession.Status.FETCHING
        and not (stan[1] and moje_id and stan[1] != moje_id)
    )


def _znak_zycia(task, session):
    """Sprawdź, że to wciąż zadanie tej sesji, i odśwież jej ``modified``.

    Wołane przed każdą dłuższą operacją (zapytania do PBN i CrossRef).
    ``modified`` odsuwa próg strażnika ``is_stalled`` — wolne, ale żywe
    pobieranie nie jest brane za martwe. Rzuca ``ZadanieZastapione``, gdy
    sesja wyszła ze stanu pobierania albo przejęło ją inne zadanie.
    """
    with _jako_wlasciciel(task, session):
        pass


@contextmanager
def _jako_wlasciciel(task, session):
    """Blok zapisów stanu sesji wykonywany TYLKO przez jej aktualne zadanie.

    Blokuje wiersz sesji (``SELECT … FOR UPDATE``), sprawdza własność
    i trzyma blokadę do końca bloku — „Ponów” (które też blokuje wiersz)
    nie wejdzie w środek zapisu. Zadanie zastąpione dostaje
    ``ZadanieZastapione`` i nie zapisuje niczego. W bloku nie wolno robić
    zapytań sieciowych: blokada wstrzymuje widoki tej sesji.
    """
    with transaction.atomic():
        stan = (
            ImportSession.objects.select_for_update()
            .filter(pk=session.pk)
            .values_list("status", "celery_task_id")
            .first()
        )
        if not _jest_wlascicielem(task, stan):
            raise ZadanieZastapione(session.pk)
        yield
        ImportSession.objects.filter(pk=session.pk).update(modified=timezone.now())


#: Limity czasu zadań importera (sekundy). Po ``soft`` zadanie dostaje
#: ``SoftTimeLimitExceeded`` — zapisuje błąd na sesji („Błąd importu”) jak
#: każdy inny wyjątek; po ``hard`` worker zabija je bez dyskusji. Pobranie
#: i utworzenie pojedynczej pracy trwa zwykle sekundy (PDF przez GROBID —
#: kilkanaście), paczka DOI to wiele takich pobrań po kolei. Limity działają
#: w puli ``prefork`` (produkcja); pula ``threads`` z run-site ich nie
#: egzekwuje.
LIMIT_POBIERANIA = 600
LIMIT_TWORZENIA = 600
LIMIT_PACZKI_DOI = 4 * 3600
ZAPAS_TWARDEGO_LIMITU = 60


def _komunikat_braku(provider) -> str:
    """Komunikat dla redaktora, gdy dostawca nic nie zwrócił."""
    powod = getattr(provider, "powod_braku", None)
    if isinstance(powod, str) and powod:
        return BLAD_DOSTAWCY % {"powod": powod}
    komunikat = getattr(provider, "komunikat_braku", None)
    if isinstance(komunikat, str) and komunikat:
        return komunikat
    return user_safe_message(ProviderReturnedNothing(), task_kind="fetch")


def _odmowa_wyniku(provider, result) -> str | None:
    """Uporządkuj wynik dostawcy w miejscu; komunikat dla redaktora, gdy
    importu nie da się kontynuować, inaczej ``None``.

    Dane ze źródła (zwłaszcza dowolnej strony WWW) sprowadzamy do typów
    i długości, które przyjmie baza i dalszy kod; za dużo autorów to odmowa
    z komunikatem, nie godziny dopasowywania."""
    if result is None:
        return _komunikat_braku(provider)
    try:
        uporzadkuj_wynik(result)
    except ZbytDuzoDanych as exc:
        return str(exc)
    return None


def _rodzaj_odmowy(provider, result) -> str:
    """Rodzaj błędu sesji, gdy dostawca nie dał danych do importu: źródło
    odpowiedziało, że nie zna identyfikatora, albo cokolwiek innego."""
    if result is None and getattr(provider, "nieznany_identyfikator", False) is True:
        return ImportSession.RodzajBledu.NIEZNANY
    return ImportSession.RodzajBledu.INNY


@shared_task(
    bind=True,
    soft_time_limit=LIMIT_POBIERANIA,
    time_limit=LIMIT_POBIERANIA + ZAPAS_TWARDEGO_LIMITU,
)
def fetch_session_task(self, session_id, request_user_id):
    """Pobierz dane od dostawcy + auto-dopasuj autorów + uzupełnij
    dyscypliny ze zgłoszeń. Działa w tle, raportuje postęp przez
    update_state, na końcu ustawia session.status = FETCHED.

    Wszystkie wyjątki: zapisz user-safe message + traceback na sesji,
    raise (globalny @task_failure.connect zgłosi do monitoringu).
    Wyjątek: błąd połączenia z dostawcą (``requests.RequestException``)
    — komunikat z nazwą źródła, ostrzeżenie w monitoringu, bez raise.

    Każdy zapis stanu sesji idzie przez ``_jako_wlasciciel`` — zadanie,
    które przestało być zadaniem tej sesji (strażnik, „Ponów”), wycofuje
    się bez zapisu (FD#512). Zapytania sieciowe są poza tymi blokami.

    Args:
        session_id: ImportSession.pk
        request_user_id: User who initiated the task. Jego osobisty token
            PBN służy do pobrania oświadczeń z profilu instytucji (FD#512).
    """
    from .providers.pbn import pobierz_brakujace_osoby
    from .views.authors import (
        _auto_match_single_author,
        _prefill_dyscypliny_z_zgloszen,
    )
    from .zgloszenia import zwiaz_automatycznie
    from .zrodla import (
        KLUCZ_ZRODEL,
        jedna_szybka_proba,
        odswiez_oswiadczenia_profilu,
        polacz_zrodla,
        zastosuj_profil_instytucji,
    )

    session = ImportSession.objects.get(pk=session_id)

    def znak_zycia():
        _znak_zycia(self, session)

    try:
        znak_zycia()
        report_progress(self, "provider_fetch", stages=FETCH_STAGES)
        provider = get_provider(session.provider_name, uczelnia=session.uczelnia)
        start = time.monotonic()
        try:
            result = provider.fetch(session.identifier)
        except requests.RequestException as exc:
            # Serwer dostawcy nie odpowiada (ConnectionError, Timeout, błąd
            # DNS). To nie jest błąd naszego kodu — ostrzeżenie z nazwą
            # źródła zamiast nieobsłużonego wyjątku w Celery (GlitchTip
            # BPP-4H), a redaktor widzi, KTÓRE źródło nie odpowiada.
            komunikat = zglos_blad_polaczenia(
                provider.name, exc, identyfikator=session.identifier
            )
            with _jako_wlasciciel(self, session):
                session.status = ImportSession.Status.IMPORT_FAILED
                session.last_failed_stage = "fetch"
                session.last_error_message = komunikat[:255]
                session.last_error_traceback = traceback.format_exc()
                # Identyfikator jest dobry — widok błędu nie proponuje
                # jego poprawiania, tylko ponowienie.
                session.last_error_kind = ImportSession.RodzajBledu.POLACZENIE
                session.celery_task_id = ""
                session.save(update_fields=_POLA_BLEDU)
            return
        czas_pobrania = time.monotonic() - start
        # Oczekiwany failure (dostawca nie zna identyfikatora, za dużo
        # danych): NIE jest to bug naszego kodu — nie raise, żeby Celery nie
        # logował ERROR-a ani @task_failure.connect nie zgłaszał do
        # Rollbara. Status sesji wystarczy do pokazania user-owi
        # komunikatu w widoku statusu.
        komunikat = _odmowa_wyniku(provider, result)
        if komunikat is not None:
            with _jako_wlasciciel(self, session):
                session.status = ImportSession.Status.IMPORT_FAILED
                session.last_failed_stage = "fetch"
                session.last_error_message = komunikat[
                    # Dostawca wie, dlaczego odmawia (np. praca usunięta
                    # w PBN) — to lepsze niż ogólne „sprawdź identyfikator”.
                    :255
                ]
                session.last_error_kind = _rodzaj_odmowy(provider, result)
                session.celery_task_id = ""
                session.save(update_fields=_POLA_BLEDU)
            return

        report_progress(self, "create_session", stages=FETCH_STAGES)
        # FD#512: zanim cokolwiek dopasujemy, sprawdź pozostałe źródła (PBN
        # dla importu spoza PBN, CrossRef dla importu spoza CrossRef)
        # i uzupełnij to, czego dostawca nie podał. Bez nowego etapu paska
        # postępu — ``report_progress`` zna tylko etapy z FETCH_STAGES.
        start = time.monotonic()
        zrodla = polacz_zrodla(session, result, znak_zycia=znak_zycia)
        logging.getLogger("odczyt_pdf").info(
            "Importer, sesja %s (%s): pobranie %.2f s, inne źródła %.2f s",
            session.pk,
            session.provider_name,
            czas_pobrania,
            time.monotonic() - start,
        )
        # Drugie przejście: dane dołączone z PBN i CrossRef.
        uporzadkuj_wynik(result, sprawdz_limity=False)
        with _jako_wlasciciel(self, session):
            _store_normalized_data(session, result)
            session.normalized_data[KLUCZ_ZRODEL] = zrodla
            session.save(
                update_fields=[
                    "raw_data",
                    "normalized_data",
                    "matched_data",
                    "modified",
                ]
            )

        report_progress(self, "match_type_lang", stages=FETCH_STAGES)
        _auto_match_type_and_language(session, result)
        with _jako_wlasciciel(self, session):
            session.save(
                update_fields=[
                    "rodzaj_rekordu",
                    "charakter_formalny",
                    "jest_wydawnictwem_zwartym",
                    "jezyk",
                    "modified",
                ]
            )

        report_progress(
            self,
            "match_authors",
            sub_current=0,
            sub_total=max(len(result.authors), 1),
            stages=FETCH_STAGES,
        )
        for i, author_data in enumerate(result.authors):
            with _jako_wlasciciel(self, session):
                _auto_match_single_author(session, author_data, i, result.year)
            report_progress(
                self,
                "match_authors",
                sub_current=i + 1,
                sub_total=max(len(result.authors), 1),
                stages=FETCH_STAGES,
            )

        # Import z PBN podaje identyfikatory osób. Dla autorów, których
        # trzeba będzie utworzyć, dociągamy dane osoby — inaczej nowy autor
        # nie miałby odpowiednika w PBN (FD#510). Zapisuje tylko lokalną
        # kopię danych PBN, nie stan sesji — stąd bez blokady.
        znak_zycia()
        pobierz_brakujace_osoby(
            session.uczelnia,
            list(
                session.authors.filter(matched_autor__isnull=True)
                .exclude(pbn_uid="")
                .values_list("pbn_uid", flat=True)
            ),
            # Dociąganie osób to dodatek — krótki timeout, bez ponowień
            # (FD#512): jedna osoba na zwykłym kliencie PBN potrafiłaby
            # trwać dłużej niż próg strażnika sesji.
            przygotuj_klienta=jedna_szybka_proba,
            znak_zycia=znak_zycia,
        )

        # FD#512: praca jest w PBN — dyscypliny z oświadczeń w profilu
        # instytucji. Najpierw sieć (odświeżenie lokalnej kopii oświadczeń),
        # potem — już jako właściciel — zapis dyscyplin autorom. Przed
        # zgłoszeniami: te uzupełniają tylko puste pola.
        znak_zycia()
        skad = odswiez_oswiadczenia_profilu(
            session, get_user_model().objects.filter(pk=request_user_id).first()
        )

        report_progress(self, "prefill_zgl", stages=FETCH_STAGES)
        with _jako_wlasciciel(self, session):
            profil = zastosuj_profil_instytucji(session, skad)
            if profil is not None:
                session.normalized_data[KLUCZ_ZRODEL] = zrodla + [profil]
                session.save(update_fields=["normalized_data", "modified"])

            # Ścieżka B (FD#443): auto-wiązanie po DOI, gdy kandydat jest
            # dokładnie jeden. Świadomie reużywamy istniejący etap paska
            # postępu — ``report_progress`` rzuca ValueError na nieznanej
            # nazwie etapu, a wagi FETCH_STAGES sumują się do 100.
            # Kolejność: najpierw wiązanie, potem prefill — dzięki temu
            # prefill dyscyplin korzysta z jawnie związanego zgłoszenia,
            # zamiast z heurystyki po tytule.
            #
            # ``zgloszenie`` czytamy ŚWIEŻO z bazy: jawne wiązanie (ścieżka A)
            # mógł dopisać widok JUŻ PO wczytaniu sesji przez ten task —
            # ``FetchView`` robi to gałęzią idempotency (double-click), nie
            # startując nowej sesji. Bez tego odczytu auto-wiązanie po DOI
            # przestemplowałoby jawny wybór operatora.
            session.refresh_from_db(fields=["zgloszenie"])
            if not session.zgloszenie_id:
                zwiaz_automatycznie(session)

            _prefill_dyscypliny_z_zgloszen(session)

            session.status = ImportSession.Status.FETCHED
            session.last_error_kind = ImportSession.RodzajBledu.INNY
            session.celery_task_id = ""
            session.save(
                update_fields=[
                    "status",
                    "last_error_kind",
                    "celery_task_id",
                    "modified",
                ]
            )
    except ZadanieZastapione:
        # Nie zapisujemy NICZEGO i nie zgłaszamy błędu: stan sesji należy
        # już do strażnika albo do nowego zadania.
        logger.warning(
            "Sesja importu %s: zadanie pobierania %s zostało zastąpione — "
            "wycofuję się bez zapisu.",
            session_id,
            self.request.id,
        )
    except Exception as exc:
        # Błąd zadania, które przestało być zadaniem tej sesji, nie może
        # nadpisać stanu nowego zadania — zgłaszamy go (raise), ale sesji
        # nie ruszamy.
        try:
            with _jako_wlasciciel(self, session):
                session.status = ImportSession.Status.IMPORT_FAILED
                session.last_failed_stage = "fetch"
                session.last_error_message = user_safe_message(exc, task_kind="fetch")[
                    :255
                ]
                session.last_error_traceback = traceback.format_exc()
                session.last_error_kind = ImportSession.RodzajBledu.INNY
                session.celery_task_id = ""
                session.save(update_fields=_POLA_BLEDU)
        except ZadanieZastapione:
            logger.warning(
                "Sesja importu %s: błąd zastąpionego zadania pobierania %s — "
                "stan sesji bez zmian.",
                session_id,
                self.request.id,
            )
        raise


def _store_normalized_data(session, result):
    """Zapisz znormalizowane dane w session.raw_data/normalized_data.
    Dokładny układ pól zgodny z FetchView.post (wizard.py:152-182).
    """
    from .views.publikacja import _build_abstracts_list

    session.raw_data = result.raw_data
    session.normalized_data = {
        "title": result.title,
        "doi": result.doi,
        "year": result.year,
        "authors": result.authors,
        "source_title": result.source_title,
        "source_abbreviation": result.source_abbreviation,
        "issn": result.issn,
        "e_issn": result.e_issn,
        "isbn": result.isbn,
        "e_isbn": result.e_isbn,
        "publisher": result.publisher,
        "publication_type": result.publication_type,
        "language": result.language,
        "abstract": result.abstract,
        "volume": result.volume,
        "issue": result.issue,
        "pages": result.pages,
        "url": result.url,
        "license_url": result.license_url,
        # FD#722: blok Open Access z PBN (poza licencją).
        "pbn_open_access": result.extra.get("pbn_open_access"),
        "keywords": result.keywords,
        # Języki słów kluczowych, jeśli źródło je podaje (PBN).
        "keyword_languages": result.extra.get("keyword_languages"),
        "article_number": result.extra.get("article_number"),
        "original_title": result.extra.get("original_title"),
        # FD#638 (CrossRef): data „Dostęp dnia” i DOI pracy nadrzędnej.
        "dostep_dnia": result.extra.get("dostep_dnia"),
        "doi_nadrzednego": result.extra.get("doi_nadrzednego"),
        # Identyfikatory PubMed (dostawca PubMed) → pola „PubMed ID”
        # i „PubMed Central ID” rekordu.
        "pubmed_id": result.extra.get("pubmed_id"),
        "pmc_id": result.extra.get("pmc_id"),
        # Uwagi dostawcy dla redaktora, pokazywane w kroku weryfikacji
        # (DataCite: wersja wydawnicza preprintu, zbiór danych zamiast
        # publikacji).
        "uwagi_dostawcy": result.extra.get("uwagi_dostawcy"),
        "abstracts": _build_abstracts_list(result),
        # Pola patentowe (best-effort, biblatex @patent) — patrz
        # FetchedPublication oraz views.publikacja._create_patent, który
        # je czyta stąd przy tworzeniu bpp.Patent.
        "patent_number": result.patent_number,
        "patent_grant_number": result.patent_grant_number,
        "filing_date": result.filing_date,
        "grant_date": result.grant_date,
        "patent_type": result.patent_type,
        "patent_holder": result.patent_holder,
        "jurisdiction": result.jurisdiction,
    }


def _auto_match_type_and_language(session, result):
    """Mapowanie typu publikacji + języka. Zachowuje logikę z
    FetchView.post (wizard.py:184-201).
    """

    from .views.helpers import _detect_language, _get_crossref_mapper
    from .views.publikacja import _resolve_jezyk

    # Patent: BibTeX @patent → publication_type "patent" (jedyne źródło dziś).
    # Auto-oznacz sesję jako patent; operator może przełączyć typ w kroku
    # Verify. _get_crossref_mapper("patent") i tak zwraca None (patent nie jest
    # typem CrossRef), więc charakter/zwarte poniżej nie zostaną auto-ustawione.
    if result.publication_type == "patent":
        session.rodzaj_rekordu = ImportSession.RodzajRekordu.PATENT

    mapper = _get_crossref_mapper(result.publication_type)
    if mapper:
        # Rodzaj rekordu (ciągłe/zwarte) wynika z samego typu publikacji i NIE
        # zależy od tego, czy administrator przypisał temu typowi charakter
        # formalny. Dawniej oba pola szły pod jednym warunkiem, więc książka
        # (typ ``book`` bez zamapowanego charakteru) zostawała wydawnictwem
        # ciągłym i krok „Dopasowanie źródła" pytał o czasopismo (FD#624).
        session.jest_wydawnictwem_zwartym = mapper.jest_wydawnictwem_zwartym
        if mapper.charakter_formalny_bpp_id:
            session.charakter_formalny = mapper.charakter_formalny_bpp
        # Typ MNiSW z mapowania typów CrossRef na BPP (FD#639); puste
        # w mapowaniu = typ wybiera operator w kroku weryfikacji.
        if mapper.typ_kbn_bpp_id:
            session.typ_kbn = mapper.typ_kbn_bpp

    language_code = result.language
    if not language_code:
        language_code = _detect_language(result.title, result.abstract)
    if language_code:
        # Kod ze źródła albo z langdetect (także de, fr, ru, uk…) —
        # dopasowanie po „Skrócie CrossRef”, potem po „Kodzie BCP 47”
        # (``Jezyk.dla_kodu``; FD#389, FD#513).
        jezyk = _resolve_jezyk(language_code)
        if jezyk:
            session.jezyk = jezyk


@shared_task(
    bind=True,
    soft_time_limit=LIMIT_TWORZENIA,
    time_limit=LIMIT_TWORZENIA + ZAPAS_TWARDEGO_LIMITU,
)
def create_publication_task(self, session_id, request_user_id, also_pbn):
    """Utwórz rekord publikacji z danych sesji + opcjonalnie zleć
    eksport do PBN. Działa w tle, raportuje postęp przez update_state.

    Granularność progress: wagi z CREATE_STAGES. Progress raportowany
    jest tylko na granicach ``_create_publication()`` — nie można
    obserwować pętli autorów z zewnątrz (cała operacja jest atomowa
    i synchronizowana wewnątrz helper-a).

    PBN export decision: B1 — gdy ``also_pbn=True``, wołamy oryginalny
    helper ``sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui`` z minimalnym
    request-stubem (atrybuty ``user`` oraz ``_messages`` jako no-op
    storage). Helper używa ``request.user`` do utworzenia wpisu w
    PBN_Export_Queue oraz wywołań ``messages.success/info/error/warning``;
    no-op ``_messages`` połyka te komunikaty bez błędu (w Celery worker-ze
    nie ma sensownego odbiorcy dla flash messages). Uczelnia z
    ``session.uczelnia`` jest podstawiana do request-stubu (``_uczelnia``),
    więc wpis w kolejce dostaje WŁAŚCIWĄ uczelnię (multi-hosted) — bez
    zgadywania ``get_default()``.
    """
    session = ImportSession.objects.get(pk=session_id)
    user_model = get_user_model()
    request_user = user_model.objects.get(pk=request_user_id)

    try:
        report_progress(self, "prepare", stages=CREATE_STAGES)
        report_progress(self, "create_record", stages=CREATE_STAGES)
        record = _create_publication(session, request_user)

        # Rekord już istnieje — zapamiętaj go od razu, zanim ruszą dalsze
        # etapy (kolejka PBN). Gdyby któryś z nich padł, sesja w błędzie
        # wie, że praca powstała, i „Spróbuj ponownie” poprosi
        # o potwierdzenie zamiast po cichu tworzyć drugi rekord.
        session.created_record_content_type = ContentType.objects.get_for_model(record)
        session.created_record_id = record.pk
        ImportSession.objects.filter(pk=session.pk).update(
            created_record_content_type=session.created_record_content_type,
            created_record_id=record.pk,
        )

        if also_pbn:
            report_progress(self, "link_pbn", stages=CREATE_STAGES)
            _enqueue_pbn_export(request_user, record, session.uczelnia)

        with transaction.atomic():
            session.status = ImportSession.Status.COMPLETED
            session.modified_by = request_user
            session.celery_task_id = ""
            session.save(
                update_fields=[
                    "status",
                    "created_record_content_type",
                    "created_record_id",
                    "modified_by",
                    "celery_task_id",
                    "modified",
                ]
            )

        # Zapis zwrotny na zgłoszeniu (FD#443, D10) idzie PO domknięciu
        # transakcji sesji i w gałęzi sukcesu, PRZED ``except`` — nieudany
        # import nie zmienia statusu zgłoszenia. Poza ``atomic`` dlatego, że
        # błąd bazy WEWNĄTRZ bloku psuje całą transakcję: nie dałoby się go
        # połknąć bez wywrócenia COMPLETED (patrz helper niżej).
        _oznacz_zgloszenie_nie_wywracajac_importu(session, record, request_user)
    except Exception as exc:
        session.status = ImportSession.Status.IMPORT_FAILED
        session.last_failed_stage = "create"
        session.last_error_message = user_safe_message(exc, task_kind="create")[:255]
        session.last_error_traceback = traceback.format_exc()
        session.last_error_kind = ImportSession.RodzajBledu.INNY
        session.celery_task_id = ""
        session.save(update_fields=_POLA_BLEDU)
        raise


def _oznacz_zgloszenie_nie_wywracajac_importu(session, record, user=None):
    """Zapis zwrotny na zgłoszeniu, który NIGDY nie wywraca importu.

    W chwili wywołania rekord publikacji już istnieje, a sesja jest
    ``COMPLETED``. Gdyby wyjątek stąd poleciał wyżej, ``except`` w
    :func:`create_publication_task` cofnąłby sesję do ``IMPORT_FAILED``,
    operator kliknąłby „Ponów" i powstałby DRUGI rekord tej samej pracy.
    Dlatego łapiemy szeroko, ale **nie po cichu**: pełny traceback do logu
    + zgłoszenie do monitoringu (globalny ``@task_failure.connect`` już go tu
    nie zobaczy, bo nie ma re-raise'a).

    Gorszym scenariuszem jest zgłoszenie nieoznaczone (do ręcznego
    domknięcia przez operatora), nie duplikat rekordu w bazie.

    ``zgloszenie`` odczytujemy świeżo: operator mógł w trakcie tworzenia
    rekordu zmienić wiązanie albo je odpiąć („Odepnij" / „Żadne z nich")
    — jego decyzja jest nowsza niż stan wczytany na starcie taska.
    """
    from .zgloszenia import oznacz_jako_zaimportowane

    try:
        session.refresh_from_db(fields=["zgloszenie"])
        oznacz_jako_zaimportowane(session, record, user)
    except Exception:
        logger.exception(
            "Nie udało się oznaczyć zgłoszenia %s jako zaimportowanego "
            "(sesja importu %s, rekord %s). Rekord publikacji POWSTAŁ, sesja "
            "zostaje COMPLETED — zgłoszenie wymaga ręcznego domknięcia.",
            session.zgloszenie_id,
            session.pk,
            record.pk,
        )
        capture_exception()


def _create_publication(session, user=None):
    """Thin wrapper na ``views.publikacja._create_publication``.
    Wydzielone do osobnej funkcji żeby testy mogły patchować
    ``importer_publikacji.tasks._create_publication`` bez naruszania
    importu w ``views.publikacja`` (gdzie funkcja jest też wołana
    synchronicznie z ``CreateView`` w trybie pre-async).
    """
    from .views.publikacja import _create_publication as _impl

    return _impl(session, user)


class _NoopMessageStorage:
    """No-op zamiennik ``request._messages`` dla wywołań w Celery worker-ze.

    Django ``messages.success/info/error/warning`` wewnętrznie wołają
    ``request._messages.add(level, message, extra_tags)``. W kontekście
    background taska nie mamy gdzie tych komunikatów wyświetlić — po
    prostu je odrzucamy. Brak ``_messages`` na obiekcie spowodowałby
    ``MessageFailure`` z django.contrib.messages.api.add_message.
    """

    def add(self, level, message, extra_tags=""):
        return None


class _PbnRequestStub:
    """Minimalny request stub dla PBN helper-a uruchamianego w Celery.

    Wymagane atrybuty:
        - ``user``: model User (helper przekazuje go do
          ``PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(request.user, obj)``).
        - ``_messages``: storage dla flash messages (helper woła
          ``messages.success/info/error/warning``).
        - ``_uczelnia``: uczelnia z ``ImportSession`` (multi-hosted). Dzięki
          niej ``Uczelnia.get_for_request(stub)`` zwraca WŁAŚCIWĄ uczelnię,
          zamiast zgadywać ``get_default()`` (pierwszą-z-brzegu).
    """

    def __init__(self, user, uczelnia=None):
        self.user = user
        self._messages = _NoopMessageStorage()
        self._uczelnia = uczelnia


def _enqueue_pbn_export(request_user, record, uczelnia):
    """Wywołaj helper PBN export z minimalnym request stubem.

    Decision: B1 (patrz docstring create_publication_task). Helper
    wymaga ``request.user`` (do utworzenia wpisu w kolejce) oraz
    ``request._messages`` (do wywołań flash messages — odrzucane).
    ``uczelnia`` (z ``ImportSession``) wędruje do stubu, żeby wpis w
    kolejce dostał WŁAŚCIWĄ uczelnię (multi-hosted), a nie ``get_default``.
    """
    from bpp.admin.helpers.pbn_api.gui import (
        sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui,
    )

    request_stub = _PbnRequestStub(request_user, uczelnia=uczelnia)
    sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui(request_stub, record)


def _zajmij_wpis_paczki(entry_id, batch, user_id, task_id):
    """Utwórz sesję importu dla wpisu paczki DOI, jeśli nikt go nie zajął.

    Blokada wiersza chroni przed dwiema sesjami dla jednego wpisu, gdy
    redaktor w tym samym czasie pominął wpis albo wystartował go ręcznie.
    Zwraca sesję albo ``None``, gdy wpis nie wymaga już pobierania.
    """
    from .models import MultipleWorksImportEntry

    with transaction.atomic():
        entry = (
            MultipleWorksImportEntry.objects.select_for_update()
            .filter(pk=entry_id)
            .first()
        )
        if (
            entry is None
            or entry.session_id is not None
            or entry.skipped
            or entry.parse_error
        ):
            return None
        session = ImportSession.objects.create(
            created_by_id=user_id,
            uczelnia=batch.uczelnia,
            provider_name=batch.provider_name,
            identifier=entry.raw_bibtex,
            status=ImportSession.Status.FETCHING,
            raw_data={},
            normalized_data={},
            celery_task_id=task_id,
        )
        entry.session = session
        entry.save(update_fields=["session"])
        return session


@shared_task(
    soft_time_limit=LIMIT_PACZKI_DOI,
    time_limit=LIMIT_PACZKI_DOI + ZAPAS_TWARDEGO_LIMITU,
)
def pobierz_paczke_doi_task(batch_id, request_user_id):
    """Pobierz dane dla wszystkich oczekujących wpisów paczki DOI (FD#483).

    Wpisy idą KOLEJNO: dla każdego powstaje zwykła sesja importu i w tym
    samym procesie wykonuje się ``fetch_session_task`` — dokładnie ta sama
    ścieżka, co przy imporcie pojedynczego DOI. Sesje powstają tuż przed
    pobraniem (a nie wszystkie naraz), żeby watchdog ``is_stalled()`` nie
    uznał za martwe tych, które dopiero czekają na swoją kolej.

    Błąd pobierania jednego DOI nie przerywa pozostałych:
    ``fetch_session_task`` sam zapisuje błąd na sesji (status „Błąd
    importu”) i zgłasza go do monitoringu, a tutaj trafia on do logu z
    pełnym tracebackiem.

    Zadanie NIE tworzy rekordów publikacji — kończy na statusie „Pobrano
    dane”; resztę robi redaktor w kreatorze.
    """
    from celery import uuid
    from django.utils import timezone

    from .models import MultipleWorksImport, MultipleWorksImportEntry
    from .wiele_doi import klient_pbn, sprawdz_w_pbn, znajdz_w_bpp

    batch = MultipleWorksImport.objects.get(pk=batch_id)
    client = klient_pbn(batch.uczelnia)

    oczekujace = list(
        batch.entries.filter(session__isnull=True, skipped=False, parse_error="")
        .order_by("order", "pk")
        .values_list("pk", flat=True)
    )
    for entry_id in oczekujace:
        task_id = uuid()
        session = _zajmij_wpis_paczki(entry_id, batch, request_user_id, task_id)
        if session is None:
            continue

        wynik = fetch_session_task.apply(
            args=(session.pk, request_user_id), task_id=task_id, throw=False
        )
        if wynik.failed() and isinstance(wynik.result, SoftTimeLimitExceeded):
            # Limit czasu całej paczki minął w trakcie pobierania — przerywamy;
            # pozostałe DOI czekają (ekran paczki pokaże przerwane pobieranie).
            raise wynik.result
        if wynik.failed():
            logger.error(
                "Import wielu DOI: nie udało się pobrać danych dla DOI %s "
                "(paczka %s, sesja importu %s). Pozostałe DOI są pobierane dalej.",
                session.identifier,
                batch_id,
                session.pk,
                exc_info=wynik.result,
            )

        session.refresh_from_db()
        doi = session.identifier
        pobrano = session.status == ImportSession.Status.FETCHED
        MultipleWorksImportEntry.objects.filter(pk=entry_id).update(
            sprawdzenie={
                "bpp": znajdz_w_bpp(doi, session if pobrano else None),
                "pbn": sprawdz_w_pbn(client, batch.uczelnia, doi),
            }
        )
        # Znak życia dla ekranu zbiorczego (patrz wiele_doi.pobieranie_przerwane).
        MultipleWorksImport.objects.filter(pk=batch_id).update(modified=timezone.now())
