"""Wyszukiwanie odpowiednika publikacji w PBN dla kroku „Sprawdź w PBN".

Cztery niezależne osie wyszukiwania (każda ≤ ``MAX_RESULTS_PER_AXIS`` pozycji):

* **DOI** — serwer PBN (``search_publications(doi=…)``),
* **tytuł** — serwer PBN (``search_publications(title=…)``),
* **ISBN** — serwer PBN (``search_publications(isbn=…)``, FD#512),
* **strona WWW** — lokalny cache ``pbn_api.Publication`` po ``publicUri``
  (PBN API nie udostępnia wyszukiwania po adresie URL publikacji).

Logika rozbita na małe funkcje, żeby ułatwić mockowanie w testach. Widok
odpytuje ``_search_pbn_equivalents`` (GET kroku) i ``_select_pbn_equivalent``
(akcja wyboru odpowiednika).

Uwaga: ``search_publications`` zwraca ``PageableResource`` — leniwy iterator,
który przy iteracji dociąga kolejne strony z sieci. Ograniczamy go przez
``itertools.islice`` (NIE ``[:10]`` — na iteratorze nie zadziała, a wynik może
mieć tysiące pozycji).
"""

import itertools
import logging
import re

from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop
from pbn_client.const import DELETED

from import_common.normalization import normalize_doi

logger = logging.getLogger(__name__)

# Ile pozycji maksymalnie na jedną oś wyszukiwania.
MAX_RESULTS_PER_AXIS = 10

# Wartości są kluczami (porównania, ``osie`` w wynikach) — po polsku;
# szablon tłumaczy je przy wyświetlaniu.
AXIS_DOI = "DOI"
AXIS_TITLE = gettext_noop("tytuł")
AXIS_ISBN = "ISBN"
AXIS_WWW = gettext_noop("strona WWW")


def _operator_pbn_logged_in(user, uczelnia) -> bool:
    """Czy operator ma (prawdopodobnie) ważny osobisty token PBN dla
    aplikacji PBN danej uczelni.

    „Zalogowany do PBN" = konto operatora ma niepusty token tej uczelni
    i ``pbn_token_possibly_valid(uczelnia)`` (heurystyka czasowa
    z grace-time).
    """
    if user is None or uczelnia is None:
        return False
    return bool(user.pbn_token_possibly_valid(uczelnia))


def _normalize_www(url) -> str:
    """Znormalizuj URL do dopasowania po ``publicUri``.

    Obcina protokół (``http(s)://``) i końcowy ``/`` — dopasowanie i tak jest
    ``icontains``, więc chodzi tylko o ograniczenie oczywistych rozjazdów.
    """
    if not url:
        return ""
    u = str(url).strip()
    low = u.lower()
    for prefix in ("https://", "http://"):
        if low.startswith(prefix):
            u = u[len(prefix) :]
            break
    return u.rstrip("/")


def _pbn_url(uczelnia, mongo_id):
    """Zbuduj link do rekordu w PBN (lub None gdy brak danych)."""
    if not mongo_id or not uczelnia or not getattr(uczelnia, "pbn_api_root", None):
        return None
    from bpp.const import LINK_PBN_DO_PUBLIKACJI

    return LINK_PBN_DO_PUBLIKACJI.format(
        pbn_api_root=uczelnia.pbn_api_root,
        pbn_uid_id=mongo_id,
    )


def _extract_object(elem):
    """Wyciągnij słownik ``object`` z elementu wyniku PBN.

    PBN owija dane publikacji w ``versions[].object`` (bieżąca wersja ma
    ``current=True``), a wyniki wyszukiwania — w ``objectJson``. Funkcja jest
    defensywna — jeśli element ma płaską strukturę, zwraca go bez zmian.
    """
    if not isinstance(elem, dict):
        return {}
    if isinstance(elem.get("objectJson"), dict):
        return elem["objectJson"]
    versions = elem.get("versions")
    if isinstance(versions, list) and versions:
        current = next(
            (v for v in versions if isinstance(v, dict) and v.get("current")),
            None,
        )
        if current is None and isinstance(versions[0], dict):
            current = versions[0]
        if isinstance(current, dict) and isinstance(current.get("object"), dict):
            return current["object"]
    return elem


def _usunieta_w_pbn(elem) -> bool:
    """Czy odpowiedź PBN opisuje pracę oznaczoną jako usunięta."""
    return isinstance(elem, dict) and elem.get("status") == DELETED


def _result_from_search_elem(elem, axis, uczelnia):
    """Znormalizuj element z ``search_publications`` do wspólnej struktury."""
    obj = _extract_object(elem)
    mongo_id = elem.get("mongoId") if isinstance(elem, dict) else None

    def field(key):
        val = obj.get(key)
        if val in (None, "") and isinstance(elem, dict):
            val = elem.get(key)
        return val

    return {
        "mongo_id": mongo_id,
        "title": field("title") or "",
        "doi": field("doi") or "",
        "year": field("year"),
        "pbn_url": _pbn_url(uczelnia, mongo_id),
        "axis": axis,
    }


def _result_from_publication(pub, axis, uczelnia):
    """Znormalizuj lokalny rekord ``pbn_api.Publication`` do wspólnej struktury."""
    return {
        "mongo_id": pub.pk,
        "title": pub.title or "",
        "doi": pub.doi or "",
        "year": pub.year,
        "pbn_url": _pbn_url(uczelnia, pub.pk),
        "axis": axis,
    }


def _dedup_by_mongo_id(results):
    """Usuń duplikaty po ``mongo_id`` w obrębie jednej osi, zachowaj kolejność."""
    seen = set()
    out = []
    for r in results:
        mid = r.get("mongo_id")
        if not mid or mid in seen:
            continue
        seen.add(mid)
        out.append(r)
    return out


def _search_pbn_server(client, axis, key, value, uczelnia):
    """Wyszukaj na serwerze PBN po jednym parametrze (≤ MAX_RESULTS_PER_AXIS).

    NIE dodajemy parametru ``type`` — szukamy dowolnego typu publikacji
    (autocomplete wydawnictw nadrzędnych wymusza ``type="BOOK"``, my nie).
    """
    resource = client.search_publications(**{key: value})
    elementy = [
        elem
        for elem in itertools.islice(resource, MAX_RESULTS_PER_AXIS)
        # Praca usunięta w PBN nie może być odpowiednikiem (FD#512).
        if not _usunieta_w_pbn(elem)
    ]
    # Ta sama praca może trafić na listę kilkoma wersjami — pierwszeństwo ma
    # bieżąca (sortowanie stabilne, kolejność prac z PBN zostaje).
    elementy.sort(key=lambda e: isinstance(e, dict) and e.get("current") is False)
    results = [_result_from_search_elem(elem, axis, uczelnia) for elem in elementy]
    return _dedup_by_mongo_id(results)


def _search_pbn_isbn(client, isbny, uczelnia):
    """Wyszukaj na serwerze PBN po numerach ISBN (≤ MAX_RESULTS_PER_AXIS).

    PBN nie normalizuje zapytania i nie przelicza ISBN-10 na ISBN-13, więc
    pytamy o każdy wariant w formie kanonicznej (``warianty_isbn``).
    """
    from bpp.util.isbn import warianty_isbn

    warianty = []
    for isbn in isbny:
        for wariant in warianty_isbn(isbn):
            if wariant not in warianty:
                warianty.append(wariant)

    results = []
    for wariant in warianty:
        results.extend(_search_pbn_server(client, AXIS_ISBN, "isbn", wariant, uczelnia))
    return _dedup_by_mongo_id(results)[:MAX_RESULTS_PER_AXIS]


def _search_pbn_local_www(url, uczelnia):
    """Dopasuj po stronie WWW w lokalnym cache ``pbn_api.Publication``."""
    norm = _normalize_www(url)
    if not norm:
        return []
    from pbn_api.models import Publication

    qs = Publication.objects.filter(publicUri__icontains=norm).exclude(status=DELETED)[
        :MAX_RESULTS_PER_AXIS
    ]
    return _dedup_by_mongo_id(
        [_result_from_publication(pub, AXIS_WWW, uczelnia) for pub in qs]
    )


def _doi_wyniku(wynik):
    return normalize_doi(wynik["doi"]) if wynik.get("doi") else None


def _zapewne_ta_sama_praca(a, b) -> bool:
    """Dwa różne rekordy PBN wyglądające na tę samą pracę: ten sam DOI albo
    ten sam tytuł i rok (chyba że mają różne DOI — wtedy to różne prace)."""
    from ..zrodla import _uproszczony_tytul

    doi_a, doi_b = _doi_wyniku(a), _doi_wyniku(b)
    if doi_a and doi_b:
        return doi_a == doi_b
    tytul = _uproszczony_tytul(a.get("title") or "")
    return bool(
        tytul
        and a.get("year")
        and str(a["year"]) == str(b.get("year"))
        and tytul == _uproszczony_tytul(b.get("title") or "")
    )


def _scal_wyniki(wyniki) -> list[dict]:
    """Każdy rekord PBN raz, z listą ``"osie"``: po czym go znaleziono.

    Puste pola uzupełnia z innych wystąpień tego samego rekordu."""
    scalone = {}
    for r in wyniki:
        mongo_id = r.get("mongo_id")
        if not mongo_id:
            continue
        rekord = scalone.setdefault(mongo_id, {**r, "osie": []})
        if r["axis"] not in rekord["osie"]:
            rekord["osie"].append(r["axis"])
        for pole in ("title", "doi", "year", "pbn_url"):
            rekord[pole] = rekord.get(pole) or r.get(pole)
    return list(scalone.values())


def _pogrupuj_wyniki(wyniki, doi=None) -> list[dict]:
    """``[{"glowny": rekord, "duplikaty": [rekordy]}]``.

    Główny jest rekord o DOI importowanej pracy, potem znaleziony na więcej
    sposobów, potem taki, który ma DOI; przy remisie kolejność z PBN.
    Duplikat porównujemy z rekordem głównym (nie przechodnio), żeby rekord
    bez DOI nie skleił dwóch prac o różnych DOI.
    """
    doi = normalize_doi(doi) if doi else None
    rekordy = _scal_wyniki(wyniki)
    rekordy.sort(
        key=lambda r: (
            not (doi and _doi_wyniku(r) == doi),
            -len(r["osie"]),
            not r.get("doi"),
        )
    )
    grupy = []
    for r in rekordy:
        for grupa in grupy:
            if _zapewne_ta_sama_praca(grupa["glowny"], r):
                grupa["duplikaty"].append(r)
                break
        else:
            grupy.append({"glowny": r, "duplikaty": []})
    return grupy


def _search_pbn_equivalents(session, user) -> dict:
    """Wyszukaj odpowiedniki pracy w PBN po DOI / tytule / ISBN / stronie WWW.

    Zwraca dict:
    ``{"by_doi", "by_title", "by_isbn", "by_www", "total_unique", "grupy",
    "error", "needs_auth"}`` (``grupy``: ``_pogrupuj_wyniki``).
    Osie serwerowe (DOI, tytuł) wymagają klienta PBN; oś WWW działa zawsze
    (lokalny cache). Błędy PBN degradują do komunikatu / needs_auth — bez
    wywalania kroku.
    """
    from pbn_api.exceptions import (
        AccessDeniedException,
        NeedsPBNAuthorisationException,
        PraceSerwisoweException,
        WillNotExportError,
    )

    result = {
        "by_doi": [],
        "by_title": [],
        "by_isbn": [],
        "by_www": [],
        "total_unique": 0,
        "grupy": [],
        "error": None,
        "needs_auth": False,
    }

    uczelnia = session.uczelnia
    nd = session.normalized_data or {}
    doi = nd.get("doi")
    title = nd.get("title")
    url = nd.get("url")

    # Oś WWW — lokalny cache, bez sieci, robimy zawsze.
    try:
        result["by_www"] = _search_pbn_local_www(url, uczelnia)
    except Exception as e:
        logger.warning("Błąd wyszukiwania PBN po WWW: %s", e)

    # Osie serwerowe — wymagają klienta PBN z tokenem operatora.
    client = None
    try:
        from ..pbn_siec import utwardz_klienta_pbn

        client = (
            utwardz_klienta_pbn(uczelnia.pbn_client(user.pbn_token_dla(uczelnia)))
            if uczelnia
            else None
        )
    except Exception as e:
        logger.warning("Nie można utworzyć klienta PBN: %s", e)
        client = None

    if client is not None:
        normalized_doi = normalize_doi(doi) if doi else None
        axes = [
            (AXIS_DOI, "doi", normalized_doi, "by_doi"),
            (AXIS_TITLE, "title", title, "by_title"),
            # FD#512: książka w PBN często nie ma DOI — szukamy też po ISBN.
            (AXIS_ISBN, "isbn", [nd.get("isbn"), nd.get("e_isbn")], "by_isbn"),
        ]
        for axis, key, value, bucket in axes:
            if not value:
                continue
            try:
                if axis == AXIS_ISBN:
                    result[bucket] = _search_pbn_isbn(client, value, uczelnia)
                else:
                    result[bucket] = _search_pbn_server(
                        client, axis, key, value, uczelnia
                    )
            except (
                NeedsPBNAuthorisationException,
                AccessDeniedException,
                WillNotExportError,
            ):
                result["needs_auth"] = True
            except PraceSerwisoweException:
                result["error"] = _("PBN w trakcie prac serwisowych")
            except Exception as e:
                logger.warning("Błąd wyszukiwania PBN (%s): %s", axis, e)
                result["error"] = _("Błąd wyszukiwania w PBN: %(blad)s") % {"blad": e}

    wszystkie = [
        r
        for bucket in ("by_doi", "by_title", "by_isbn", "by_www")
        for r in result[bucket]
    ]
    result["total_unique"] = len(
        {r["mongo_id"] for r in wszystkie if r.get("mongo_id")}
    )
    result["grupy"] = _pogrupuj_wyniki(wszystkie, doi)
    return result


#: PBN UID (identyfikator rekordu w PBN) — 24 znaki szesnastkowe; w linkach
#: PBN stoi np. w ``…/core/#/publication/view/<UID>/current``.
PBN_UID_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{24})(?![0-9a-fA-F])")


def wyluskaj_pbn_uid(tekst):
    """PBN UID z wpisanego UID-a albo wklejonego linku; ``None`` gdy go brak."""
    znalezione = PBN_UID_RE.search(tekst or "")
    return znalezione.group(1).lower() if znalezione else None


def _select_pbn_equivalent(session, user, mongo_id):
    """Ustaw wskazany rekord PBN jako odpowiednik importowanej pracy.

    Pobiera rekord lokalnie (``get_publication_by_id`` + ``zapisz_mongodb``),
    żeby ``_link_pbn_uid`` mógł go powiązać przy tworzeniu, po czym zapisuje
    ``matched_data["pbn_mongo_id"]``. Zwraca ``True`` gdy wybór ustawiono.
    """
    from ..pbn_siec import pbn_uid_lub_none, utwardz_klienta_pbn

    mongo_id = pbn_uid_lub_none(mongo_id)
    if mongo_id is None:
        return False

    uczelnia = session.uczelnia
    if uczelnia is None:
        logger.warning("Brak uczelni w sesji — nie można pobrać rekordu PBN")
        return False

    try:
        client = utwardz_klienta_pbn(uczelnia.pbn_client(user.pbn_token_dla(uczelnia)))
        data = client.get_publication_by_id(mongo_id)
    except Exception as e:
        logger.warning("Nie udało się pobrać rekordu PBN %s: %s", mongo_id, e)
        # Rekord mógł już istnieć lokalnie (np. z osi WWW) — spróbuj mimo to.
        from pbn_api.models import Publication

        if not Publication.objects.filter(pk=mongo_id).exclude(status=DELETED).exists():
            return False
        session.matched_data["pbn_mongo_id"] = mongo_id
        session.save(update_fields=["matched_data"])
        return True

    if _usunieta_w_pbn(data):
        logger.warning(
            "Rekord PBN %s jest usunięty — nie może być odpowiednikiem", mongo_id
        )
        return False

    from pbn_api.models import Publication
    from pbn_integrator.utils import zapisz_mongodb

    try:
        zapisz_mongodb(data, Publication)
    except Exception as e:
        logger.warning("Nie udało się zapisać rekordu PBN %s lokalnie: %s", mongo_id, e)

    session.matched_data["pbn_mongo_id"] = mongo_id
    session.save(update_fields=["matched_data"])
    return True


def _clear_pbn_equivalent(session):
    """Usuń wybrany odpowiednik PBN z sesji."""
    if "pbn_mongo_id" in session.matched_data:
        del session.matched_data["pbn_mongo_id"]
        session.save(update_fields=["matched_data"])


def _selected_pbn_publication(session):
    """Zwróć lokalny ``pbn_api.Publication`` wybrany jako odpowiednik (lub None)."""
    mongo_id = (session.matched_data or {}).get("pbn_mongo_id")
    if not mongo_id:
        return None
    from pbn_api.models import Publication

    return Publication.objects.filter(pk=mongo_id).first()
