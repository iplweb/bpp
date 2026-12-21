"""Sprawdzenie obecności publikacji w PBN po DOI + linkowanie pbn_uid.

Logika podzielona na małe funkcje, żeby ułatwić mockowanie w testach.
"""

import logging

from django.db import IntegrityError, transaction
from django.utils.translation import gettext_noop
from pbn_client.const import DELETED

from import_common.normalization import normalize_doi

logger = logging.getLogger(__name__)


def _empty_pbn_result():
    """Zwróć pusty słownik wyniku sprawdzenia PBN."""
    return {
        "pbn_mongo_id": None,
        "pbn_url": None,
        "pbn_error": None,
        "pbn_needs_auth": False,
    }


def _get_pbn_publication_by_doi(client, doi):
    """Wywołaj API PBN i zwróć (data, result) lub result przy błędzie.

    Zwraca krotkę (data, None) przy sukcesie lub
    (None, result_dict) przy błędzie wymagającym
    natychmiastowego zwrotu.
    """
    from pbn_api.exceptions import (
        AccessDeniedException,
        HttpException,
        NeedsPBNAuthorisationException,
        PraceSerwisoweException,
        PublicationNotFound,
    )

    result = _empty_pbn_result()

    try:
        data = client.get_publication_by_doi(doi)
    except (
        AccessDeniedException,
        NeedsPBNAuthorisationException,
    ):
        result["pbn_needs_auth"] = True
        return None, result
    except PraceSerwisoweException:
        # Komunikat trafia też do danych sesji (zadanie pobierania), więc
        # zapisujemy go po polsku; kreator tłumaczy go przy wyświetlaniu.
        result["pbn_error"] = gettext_noop("PBN w trakcie prac serwisowych")
        return None, result
    except PublicationNotFound:
        # PBN wprost odpowiedział, że nie zna tej pracy. Zwykłe 404 to co
        # innego: nie ma takiego adresu API — wtedy nic nie sprawdzono.
        return None, result
    except HttpException as e:
        if e.status_code == 404:
            logger.error("PBN nie zna adresu zapytania o DOI (404): %s", e.url)
            result["pbn_error"] = gettext_noop(
                "PBN nie rozpoznał zapytania o DOI (błąd 404), więc nie wiadomo, "
                "czy ta praca jest w PBN."
            )
            return None, result
        # Szczegóły (adres, treść odpowiedzi PBN) do logu, redaktor dostaje
        # kod błędu.
        logger.warning("Błąd komunikacji z PBN przy zapytaniu o DOI: %s", e)
        result["pbn_error"] = (
            f"Błąd komunikacji z PBN (kod {e.status_code}). Spróbuj ponownie za chwilę."
        )
        return None, result
    except Exception as e:
        # Najczęściej brak połączenia (proxy, DNS, timeout). Redaktor dostaje
        # zdanie z nazwą błędu, traceback idzie do GlitchTipa jako ostrzeżenie.
        from ..bledy_polaczenia import zglos_blad_polaczenia

        result["pbn_error"] = zglos_blad_polaczenia("PBN", e)
        return None, result

    return data, None


def _ensure_pbn_publication_local(data):
    """Zapisz dane z PBN API jako lokalny rekord Publication."""
    try:
        from pbn_api.models import Publication
        from pbn_integrator.utils import zapisz_mongodb

        zapisz_mongodb(data, Publication)
    except Exception as e:
        logger.warning(
            "Nie udało się zapisać rekordu PBN lokalnie: %s",
            e,
        )


def _populate_pbn_result(result, data, session):
    """Wypełnij result danymi z odpowiedzi PBN API.

    Jeśli znaleziono odpowiednik, zapisz/zaktualizuj
    lokalny rekord pbn_api.Publication.
    """
    if not (data and isinstance(data, dict)):
        return

    mongo_id = data.get("mongoId")
    if not mongo_id:
        return

    result["pbn_mongo_id"] = mongo_id
    uczelnia = session.uczelnia
    if uczelnia and uczelnia.pbn_api_root:
        from bpp.const import LINK_PBN_DO_PUBLIKACJI

        result["pbn_url"] = LINK_PBN_DO_PUBLIKACJI.format(
            pbn_api_root=uczelnia.pbn_api_root,
            pbn_uid_id=mongo_id,
        )

    # Zaciągnij/zaktualizuj lokalny rekord Publication
    _ensure_pbn_publication_local(data)

    session.matched_data["pbn_mongo_id"] = mongo_id
    session.save(update_fields=["matched_data"])


def _check_pbn_by_doi(session):
    """Sprawdź czy publikacja z danym DOI istnieje w PBN.

    Zwraca dict z kluczami pbn_mongo_id, pbn_url,
    pbn_error, pbn_needs_auth — lub None jeśli sprawdzenie
    nie dotyczy (brak DOI, provider PBN, brak konfiguracji).
    """
    if session.provider_name == "PBN":
        return None

    doi = session.normalized_data.get("doi")
    if not doi:
        return None

    normalized = normalize_doi(doi)
    if not normalized:
        return None

    try:
        from ..providers.pbn import _get_pbn_client

        client = _get_pbn_client(session.uczelnia)
    except Exception as e:
        logger.warning("Nie można utworzyć klienta PBN: %s", e)
        return None

    data, error_result = _get_pbn_publication_by_doi(client, normalized)
    if error_result is not None:
        return error_result

    result = _empty_pbn_result()
    _populate_pbn_result(result, data, session)
    return result


def rekord_z_odpowiednikiem_pbn(mongo_id, poza=None):
    """Rekord BPP, który ma już ten odpowiednik w PBN — albo ``None``.

    Jedna reguła zajętości dla ostrzeżenia w kreatorze i dla zapisu
    (FD#512). Unikalność w bazie działa osobno w każdej tabeli, więc
    sprawdzamy wszystkie rodzaje rekordów z polem ``pbn_uid``: praca w PBN
    przypisana do wydawnictwa ciągłego nie może zostać drugi raz przypisana
    do zwartego. ``poza`` — rekord, którego nie liczymy (ten właśnie
    wiązany).
    """
    from bpp.models import (
        Praca_Doktorska,
        Praca_Habilitacyjna,
        Wydawnictwo_Ciagle,
        Wydawnictwo_Zwarte,
    )

    if not mongo_id:
        return None
    for model in (
        Wydawnictwo_Ciagle,
        Wydawnictwo_Zwarte,
        Praca_Doktorska,
        Praca_Habilitacyjna,
    ):
        zajete = model.objects.filter(pbn_uid_id=mongo_id)
        if poza is not None and isinstance(poza, model):
            zajete = zajete.exclude(pk=poza.pk)
        rekord = zajete.first()
        if rekord is not None:
            return rekord
    return None


def _link_pbn_uid(session, record):
    """Powiąż PBN UID z rekordem publikacji, jeśli znaleziono."""
    pbn_mongo_id = session.matched_data.get("pbn_mongo_id")
    if not pbn_mongo_id:
        return

    from pbn_api.models import Publication

    try:
        # Blokada wiersza pracy w PBN: dwa równoległe importy tej samej
        # pracy nie sprawdzą zajętości jednocześnie (poza transakcją —
        # w testach jednostkowych — bez blokady).
        prace = Publication.objects.all()
        if transaction.get_connection().in_atomic_block:
            prace = prace.select_for_update()
        pbn_pub = prace.get(mongoId=pbn_mongo_id)
        if pbn_pub.status == DELETED:
            logger.warning(
                "Praca %s jest usunięta w PBN — pominięto linkowanie", pbn_mongo_id
            )
            return
        zajety = rekord_z_odpowiednikiem_pbn(pbn_mongo_id, poza=record)
        if zajety is not None:
            logger.warning(
                "PBN UID %s jest już powiązany z rekordem BPP %s #%s — "
                "pominięto linkowanie",
                pbn_mongo_id,
                zajety._meta.model_name,
                zajety.pk,
            )
            return
        record.pbn_uid = pbn_pub
        # Własny savepoint: tworzenie rekordu biegnie w transakcji, a błąd
        # unikalności bez savepointu unieważniłby ją całą — import padłby,
        # zamiast tylko pominąć powiązanie (FD#512: odpowiednik w PBN jest
        # teraz ustawiany automatycznie, więc ten przypadek jest częstszy).
        with transaction.atomic():
            record.save(update_fields=["pbn_uid_id"])
    except Publication.DoesNotExist:
        logger.info(
            "Rekord PBN %s nie istnieje lokalnie — pominięto linkowanie",
            pbn_mongo_id,
        )
    except IntegrityError:
        # Niezapisane powiązanie nie może zostać na obiekcie — kolejny
        # zapis rekordu ponowiłby ten sam błąd.
        record.pbn_uid = None
        logger.warning(
            "PBN UID %s jest już powiązany z innym rekordem BPP",
            pbn_mongo_id,
        )
