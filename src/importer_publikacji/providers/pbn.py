import logging
import re
import time

from django.utils.translation import gettext as _
from pbn_client.const import DELETED

from import_common.normalization import normalize_numer_zeszytu
from pbn_api.exceptions import (
    AccessDeniedException,
    HttpException,
    PraceSerwisoweException,
    PublicationNotFound,
)

from .. import openaccess_pbn
from . import (
    DataProvider,
    FetchedPublication,
    dolacz_redaktorow,
    register_provider,
)

logger = logging.getLogger(__name__)

_PBN_UID_RE = re.compile(r"^[0-9a-fA-F]{24}$")
_PBN_URL_RE = re.compile(r"/publication/view/([0-9a-fA-F]{24})(?:/|$)")

# PBN type → CrossRef-compatible type
PBN_TYPE_MAP = {
    "ARTICLE": "journal-article",
    "BOOK": "book",
    "EDITED_BOOK": "edited-book",
    "CHAPTER": "book-chapter",
}

# PBN Open Access license → URL
PBN_LICENSE_MAP = {
    "CC_BY": "https://creativecommons.org/licenses/by/4.0/",
    "CC_BY_SA": ("https://creativecommons.org/licenses/by-sa/4.0/"),
    "CC_BY_NC": ("https://creativecommons.org/licenses/by-nc/4.0/"),
    "CC_BY_NC_SA": ("https://creativecommons.org/licenses/by-nc-sa/4.0/"),
    "CC_BY_ND": ("https://creativecommons.org/licenses/by-nd/4.0/"),
    "CC_BY_NC_ND": ("https://creativecommons.org/licenses/by-nc-nd/4.0/"),
}


def _get_pbn_client(uczelnia):
    """Buduje read-only klienta PBN z app-credentiali podanej uczelni.

    Wymaga JAWNEJ uczelni (multi-hosted) — bez zgadywania ``get_default()``.
    Caller (provider/widok) ma uczelnię z requestu lub z ``ImportSession``.
    """
    from django.conf import settings
    from pbn_client.conf import settings as pbn_defaults
    from pbn_client.transport import RequestsTransport

    from pbn_api.client import PBNClient
    from pbn_api.reporting import bpp_reporter

    if not uczelnia or not all(
        [
            uczelnia.pbn_app_name,
            uczelnia.pbn_app_token,
        ]
    ):
        raise ValueError("Brak konfiguracji PBN")

    transport = RequestsTransport(
        uczelnia.pbn_app_name,
        uczelnia.pbn_app_token,
        uczelnia.pbn_api_root,
        timeout=getattr(
            settings,
            "PBN_CLIENT_HTTP_TIMEOUT",
            pbn_defaults.PBN_CLIENT_HTTP_TIMEOUT,
        ),
        reporter=bpp_reporter,
    )
    from ..pbn_siec import utwardz_klienta_pbn

    return utwardz_klienta_pbn(PBNClient(transport))


def _identyfikator_osoby(wartosc) -> str:
    """Identyfikator osoby w PBN, jeśli ``wartosc`` na niego wygląda."""
    if isinstance(wartosc, str) and _PBN_UID_RE.fullmatch(wartosc.strip()):
        return wartosc.strip()
    return ""


def _extract_authors(obj: dict, key: str = "authors") -> list[dict]:
    """Wyciągnij autorów (albo redaktorów: ``key="editors"``) z PBN
    publication object.

    PBN get_publication_by_id returns authors/editors as a dict:
        {pbn_uid: {lastName, name}, ...}
    FetchedPublication format: {family, given, orcid, pbn_uid}

    ``pbn_uid`` to identyfikator OSOBY w PBN (klucz słownika). Bez niego
    autor utworzony przy imporcie z PBN nie miał odpowiednika w PBN, choć
    PBN podał go wprost (FD#510).
    """
    raw = obj.get(key, {})
    authors = []
    if isinstance(raw, dict):
        for pbn_uid, author in raw.items():
            authors.append(
                {
                    "family": author.get("lastName", ""),
                    "given": author.get("name", ""),
                    "orcid": author.get("orcid") or "",
                    "pbn_uid": _identyfikator_osoby(pbn_uid),
                }
            )
    elif isinstance(raw, list):
        for author in raw:
            if isinstance(author, dict):
                authors.append(
                    {
                        "family": author.get("lastName", ""),
                        "given": author.get(
                            "firstName",
                            author.get("name", ""),
                        ),
                        "orcid": author.get("orcid") or "",
                        "pbn_uid": _identyfikator_osoby(
                            author.get("id") or author.get("personId")
                        ),
                    }
                )
    return authors


#: Ilu najwyżej brakujących osób dociągamy z PBN przy jednym imporcie —
#: każda to osobne zapytanie do PBN, a praca może mieć setki autorów.
LIMIT_DOCIAGANYCH_OSOB = 50

#: Ile najwyżej sekund łącznie trwa dociąganie osób przy jednym imporcie.
#: Autor, którego danych nie zdążono pobrać, powstanie bez odpowiednika
#: w PBN — krok „Autorzy” pokazuje to wprost.
LIMIT_CZASU_DOCIAGANIA_OSOB = 60


def pobierz_brakujace_osoby(
    uczelnia,
    identyfikatory,
    przygotuj_klienta=None,
    znak_zycia=None,
    limit_czasu=None,
) -> int:
    """Pobierz z PBN osoby, których nie ma w lokalnej kopii danych PBN.

    Bez lokalnego wpisu osoby nowo tworzony autor nie może dostać
    odpowiednika w PBN, mimo że PBN podał jego identyfikator. Błąd PBN nie
    przerywa importu — autor powstanie wtedy bez odpowiednika, co krok
    „Autorzy” pokazuje wprost. Zwraca liczbę pobranych osób.

    ``przygotuj_klienta`` — opcjonalna funkcja dostrajająca klienta PBN
    (import spoza PBN przekazuje tu krótki timeout bez ponowień, FD#512).
    ``znak_zycia`` — wołane przed każdą osobą; zadanie pobierania odświeża
    nim sesję, żeby wolny PBN nie wyglądał jak zawieszone zadanie.
    ``limit_czasu`` — łączny limit w sekundach (domyślnie
    ``LIMIT_CZASU_DOCIAGANIA_OSOB``); po jego przekroczeniu pozostałe osoby
    są pomijane.
    """
    import requests

    from pbn_api.models import Scientist
    from pbn_integrator.utils.scientists import pobierz_i_zapisz_dane_jednej_osoby

    identyfikatory = {i for i in identyfikatory if i}
    brakujace = sorted(
        identyfikatory
        - set(
            Scientist.objects.filter(pk__in=identyfikatory).values_list("pk", flat=True)
        )
    )[:LIMIT_DOCIAGANYCH_OSOB]
    if not brakujace:
        return 0

    try:
        client = _get_pbn_client(uczelnia)
    except ValueError:
        logger.warning("Brak konfiguracji PBN — nie pobieram danych osób")
        return 0
    if przygotuj_klienta is not None:
        client = przygotuj_klienta(client)

    if limit_czasu is None:
        limit_czasu = LIMIT_CZASU_DOCIAGANIA_OSOB
    start = time.monotonic()
    pobrane = 0
    for identyfikator in brakujace:
        if time.monotonic() - start > limit_czasu:
            logger.warning(
                "PBN: dociąganie osób trwa ponad %s s — pomijam pozostałe (%s z %s)",
                limit_czasu,
                len(brakujace) - pobrane,
                len(brakujace),
            )
            break
        if znak_zycia is not None:
            znak_zycia()
        try:
            pobierz_i_zapisz_dane_jednej_osoby(
                client, identyfikator, from_institution_api=False
            )
        except (
            HttpException,
            PraceSerwisoweException,
            AccessDeniedException,
            # Brak połączenia z PBN to też nie powód, by przerwać import.
            requests.RequestException,
        ) as e:
            logger.warning(
                "PBN: nie udało się pobrać osoby %s (%s) — przerywam dociąganie",
                identyfikator,
                e,
            )
            break
        pobrane += 1
    return pobrane


def _rozbij_slowa_kluczowe(wartosc) -> list[str]:
    """Słowa kluczowe jednego języka jako lista.

    PBN podaje je listą albo — często — jednym ciągiem „a, b, c” / „a; b; c”
    (także jako jednoelementową listę). Dzielimy tak samo jak import z PBN
    (``pbn_integrator.importer.helpers.pbn_keywords_to_slowa_kluczowe``),
    zachowując kolejność."""
    if isinstance(wartosc, list):
        if len(wartosc) != 1:
            return [s.strip() for s in wartosc if isinstance(s, str) and s.strip()]
        wartosc = wartosc[0]
    if not isinstance(wartosc, str):
        return []
    separator = "," if "," in wartosc else ";"
    return [s.strip() for s in wartosc.split(separator) if s.strip()]


def _slowa_kluczowe_wg_jezyka(obj: dict) -> dict[str, list[str]]:
    """Słowa kluczowe z PBN w podziale na języki (``pol``, ``eng``…)."""
    keywords_dict = obj.get("keywords")
    if not keywords_dict or not isinstance(keywords_dict, dict):
        return {}
    wynik = {}
    for jezyk, wartosc in keywords_dict.items():
        slowa = _rozbij_slowa_kluczowe(wartosc)
        if slowa:
            wynik[jezyk] = slowa
    return wynik


def _keywords_wg_jezyka(obj: dict) -> dict[str, str]:
    """``{słowo kluczowe: kod języka}``, w kolejności z PBN."""
    keywords_dict = obj.get("keywords")
    if not keywords_dict or not isinstance(keywords_dict, dict):
        return {}

    result = {}
    for jezyk, slowa in keywords_dict.items():
        if isinstance(slowa, str):
            slowa = [slowa]
        elif not isinstance(slowa, list):
            continue
        if len(slowa) == 1 and isinstance(slowa[0], str):
            # PBN miewa całą listę wpisaną jako jedno słowo.
            slowa = re.split(r"[,;]", slowa[0])
        for slowo in slowa:
            slowo = str(slowo or "").strip()
            if slowo:
                result.setdefault(slowo, jezyk)
    return result


def _extract_keywords(obj: dict) -> list[str]:
    """Spłaszcz wielojęzyczny słownik keywords do listy."""
    return list(_keywords_wg_jezyka(obj))


def _extract_abstract(obj: dict) -> str | None:
    """Wyciągnij pierwszy abstrakt z wielojęzycznego dict."""
    abstracts = obj.get("abstracts")
    if not abstracts or not isinstance(abstracts, dict):
        return None

    for value in abstracts.values():
        if value:
            return value
    return None


def _streszczenia_wg_jezyka(obj: dict) -> dict[str, str]:
    """Streszczenia z PBN w podziale na języki (``pol``, ``eng``…)."""
    abstracts = obj.get("abstracts")
    if not abstracts or not isinstance(abstracts, dict):
        return {}
    return {
        kod: tekst
        for kod, tekst in abstracts.items()
        if isinstance(tekst, str) and tekst.strip()
    }


def _extract_license_url(obj: dict) -> str | None:
    """Mapuj PBN openAccess.license na URL licencji."""
    open_access = obj.get("openAccess")
    if not open_access or not isinstance(open_access, dict):
        return None

    license_code = open_access.get("license")
    if not license_code:
        return None

    return PBN_LICENSE_MAP.get(license_code)


def _extract_year(obj: dict) -> int | None:
    """Wyciągnij rok - najpierw z obj.year, potem book.year."""
    year = obj.get("year")
    if year is not None:
        return int(year)

    book = obj.get("book")
    if book and book.get("year") is not None:
        return int(book["year"])

    return None


def _extract_isbn(obj: dict) -> str | None:
    """Wyciągnij ISBN z obj.isbn lub obj.book.isbn."""
    isbn = obj.get("isbn")
    if isbn:
        return isbn

    book = obj.get("book")
    if book:
        return book.get("isbn")

    return None


def _extract_issn(value: str | None) -> str | None:
    """Odfiltruj syntetyczny placeholder ISSN z PBN.

    PBN dla czasopism bez ISSN podsyła wewnętrzny identyfikator ``xpbn-<uuid>``
    (41 znaków) — nie jest to ISSN, a do tego przekracza ``max_length=32`` pól
    ISSN w BPP (dosłowny zapis wywalał ``DataError: value too long``).
    Traktujemy go jako *brak* ISSN.
    """
    value = (value or "").strip()
    if not value or value.startswith("xpbn-"):
        return None
    return value


def _get_current_version_object(data: dict) -> dict | None:
    """Wyciągnij obiekt z bieżącej wersji publikacji PBN."""
    versions = data.get("versions", [])
    for version in versions:
        if version.get("current"):
            return version.get("object", {})
    return None


def _save_to_pbn_publication(pbn_uid: str, data: dict):
    """Zapisz dane do pbn_api.Publication."""
    from pbn_api.models import Publication
    from pbn_integrator.utils.mongodb_ops import zapisz_mongodb

    zapisz_mongodb(data, Publication)


def publikacja_z_obiektu_wersji(data: dict, obj: dict, uid: str) -> FetchedPublication:
    """Zamień ``object`` jednej wersji publikacji PBN na ``FetchedPublication``.

    ``data`` to cała odpowiedź PBN (wszystkie wersje), ``obj`` — ``object``
    tej wersji, z której bierzemy dane: bieżącej (import) albo dowolnej
    wcześniejszej (wzbogacanie rekordu, FD#517/FD#518).
    """
    journal = obj.get("journal") or {}

    return FetchedPublication(
        raw_data=data,
        title=obj.get("title", ""),
        doi=obj.get("doi"),
        year=_extract_year(obj),
        # Redaktorzy książki redagowanej (PBN ``editors``) — FD#619.
        authors=dolacz_redaktorow(
            _extract_authors(obj),
            _extract_authors(obj, "editors"),
            PBN_TYPE_MAP.get(obj.get("type", "")),
        ),
        source_title=journal.get("title"),
        # ISSN bywa też wprost w obiekcie publikacji (książki w serii).
        issn=_extract_issn(obj.get("issn") or journal.get("issn")),
        e_issn=_extract_issn(journal.get("eissn")),
        isbn=_extract_isbn(obj),
        publisher=journal.get("publisher"),
        publication_type=PBN_TYPE_MAP.get(obj.get("type", "")),
        language=obj.get("mainLanguage"),
        abstract=_extract_abstract(obj),
        volume=obj.get("volume"),
        # „0” to tryb ciągły, nie numer zeszytu (FD#742).
        issue=normalize_numer_zeszytu(obj.get("issue")),
        pages=obj.get("pagesFromTo"),
        url=obj.get("publicUri"),
        license_url=_extract_license_url(obj),
        keywords=_extract_keywords(obj),
        extra={
            "pbn_uid": uid,
            "keyword_languages": _keywords_wg_jezyka(obj),
            # BPP trzyma słowa polskie i angielskie w osobnych polach.
            "slowa_kluczowe_wg_jezyka": _slowa_kluczowe_wg_jezyka(obj),
            # Wszystkie streszczenia z kodami języków (``abstract`` wyżej to
            # tylko pierwsze — tyle potrzebuje kreator importu).
            "streszczenia_wg_jezyka": _streszczenia_wg_jezyka(obj),
            # Pozostałe dane Open Access (sposób udostępnienia, wersja
            # tekstu, czas i data udostępnienia) — FD#722.
            openaccess_pbn.KLUCZ: openaccess_pbn.blok_open_access(obj),
        },
    )


@register_provider
class PBNProvider(DataProvider):
    #: Czytelny powód, dla którego ``fetch`` zwrócił ``None`` (np. praca
    #: usunięta w PBN); zadanie pobierania pokazuje go redaktorowi.
    powod_braku = None

    @property
    def name(self) -> str:
        return "PBN"

    @property
    def identifier_label(self) -> str:
        return _("PBN UID lub adres URL w repozytorium PBN")

    @property
    def icon(self) -> str:
        return "fi-shield"

    @property
    def landing_caption(self) -> str:
        return _("Pobierz dane z Polskiej Bibliografii Naukowej (PBN UID lub URL).")

    @property
    def input_placeholder(self) -> str:
        return _(
            "np. 5e709189878c28a04737dc6f"
            " lub https://pbn.nauka.gov.pl/core/#/publication/view/..."
        )

    @property
    def input_help_text(self) -> str:
        return _(
            "Podaj PBN UID publikacji (24-znakowy hex) lub wklej URL z pbn.nauka.gov.pl"
        )

    def validate_identifier(self, identifier: str) -> str | None:
        uid = identifier.strip()
        if _PBN_UID_RE.fullmatch(uid):
            return uid
        m = _PBN_URL_RE.search(uid)
        if m:
            return m.group(1)
        return None

    def fetch(self, identifier: str) -> FetchedPublication | None:
        uid = self.validate_identifier(identifier)
        if uid is None:
            return None

        try:
            client = _get_pbn_client(self.uczelnia)
        except ValueError:
            logger.warning("Brak konfiguracji PBN w Uczelnia")
            return None

        try:
            data = client.get_publication_by_id(uid)
        except PublicationNotFound:
            self.nieznany_identyfikator = True
            self.komunikat_braku = (
                f"W PBN nie ma pracy o identyfikatorze „{uid}”. Sprawdź, czy jest "
                "wpisany w całości."
            )
            return None
        except PraceSerwisoweException:
            logger.warning(
                "PBN: prace serwisowe podczas pobierania publikacji %s",
                uid,
            )
            return None
        except AccessDeniedException:
            logger.warning("PBN: brak dostępu do publikacji %s", uid)
            return None

        if data is None:
            return None

        if data.get("status") == DELETED:
            # Rekord BPP wskazywałby na pracę, której w PBN już nie ma.
            self.powod_braku = (
                "ta praca jest oznaczona jako usunięta w PBN — nie można "
                "jej zaimportować."
            )
            return None

        # Zapisz do lokalnej bazy PBN
        _save_to_pbn_publication(uid, data)

        return publikacja_z_danych_pbn(data, uid)


def publikacja_z_danych_pbn(data: dict, uid: str) -> FetchedPublication | None:
    """Zamień odpowiedź PBN (publikacja z wersjami) na dane importera.

    Wydzielone z ``PBNProvider.fetch``, bo tych samych danych używa łączenie
    źródeł (FD#512): import zaczęty od DOI dociąga z PBN to, czego nie ma
    w CrossRef. ``None``, gdy publikacja nie ma bieżącej wersji.
    """
    obj = _get_current_version_object(data)
    if obj is None:
        return None
    return publikacja_z_obiektu_wersji(data, obj, uid)
