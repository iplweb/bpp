"""Scientist/author operations for PBN integrator."""

from __future__ import annotations

import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TYPE_CHECKING

from django.db import IntegrityError, transaction
from django.db.models import Q
from pbn_client.const import DELETED

from bpp.models import Autor, Autor_Dyscyplina, Tytul, Uczelnia
from bpp.util import pbar
from bpp.wersjonowanie import zarejestruj_utworzenie, zmiana_rekordu
from bpp.zglaszanie_bledow import capture_exception
from pbn_api.models import Scientist
from pbn_integrator.utils.constants import CPU_COUNT
from pbn_integrator.utils.django_imports import _ensure_django_imports
from pbn_integrator.utils.mongodb_ops import zapisz_mongodb

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from pbn_api.client import PBNClient


def pbn_json_wez_pbn_id_stare(person):
    """Extract legacy PBN ID from person JSON data.

    Args:
        person: Scientist object.

    Returns:
        Legacy PBN ID or None.
    """
    pbn_id = None
    if person.value("object", "legacyIdentifiers", return_none=True):
        pbn_id = person.value("object", "legacyIdentifiers")[0]
    return pbn_id


def pobierz_i_zapisz_dane_jednej_osoby(
    client_or_token, personId, from_institution_api, uczelnia=None
) -> Scientist:
    """Fetch and save data for a single person.

    Args:
        client_or_token: PBN client or token string.
        personId: Person ID.
        from_institution_api: Whether data is from institution API.
        uczelnia: Optional Uczelnia instance for PBN client creation.

    Returns:
        The Scientist object.
    """
    client = client_or_token
    if isinstance(client_or_token, str):
        # Create PBN client
        if uczelnia is None:
            uczelnia = Uczelnia.objects.get()
        client = uczelnia.pbn_client(client_or_token)

    scientist = client.get_person_by_id(personId)
    return zapisz_mongodb(
        scientist, Scientist, from_institution_api=from_institution_api
    )


def _zapisz_osobe_z_instytucji(person):
    """Save a person from institution to OsobaZInstytucji model.

    ``OsobaZInstytucji`` ma DWA klucze unikalne: ``personId`` (OneToOne na
    ``Scientist``) i ``polonUuid``. To ``polonUuid`` — identyfikator z POL-onu
    — jest stabilną tożsamością fizycznej osoby; ``personId`` PBN potrafi
    zmienić (np. po scaleniu zdublowanych profili). Dlatego dopasowujemy
    wiersz NAJPIERW po ``polonUuid``, a ``personId`` traktujemy jako zwykłe
    pole do zaktualizowania. Odwrotna kolejność (match wyłącznie po
    ``personId``) leciała na INSERT i rozbijała się o unikalność
    ``polonUuid``, a osoba była pomijana — czyli nowa tożsamość PBN nigdy nie
    trafiała do bazy i ten sam błąd wracał przy każdym kolejnym imporcie.

    Args:
        person: Person data dictionary from PBN API.

    Returns:
        True if saved successfully, False if the person was skipped — brak
        ``polonUuid`` (tylko log) albo błąd integralności, np. kolizja
        ``personId`` (log + monitoring błędów). Import całej kadry leci dalej.
    """
    from pbn_api.models.institution import Institution
    from pbn_api.models.osoba_z_instytucji import OsobaZInstytucji

    polon_uuid = person.get("polonUuid")
    if not polon_uuid:
        # ``polonUuid`` jest NOT NULL, więc bez niego i tak nie ma czego
        # zapisać. Mówimy to wprost, zamiast dowiadywać się tego okrężnie
        # przez IntegrityError i raportować jako "konflikt tożsamości".
        logger.info(
            f"Pomijam osobę {person.get('personId')} — PBN nie podał polonUuid."
        )
        return False

    dane = {
        "firstName": person.get("firstName", ""),
        "lastName": person.get("lastName", ""),
        "institutionName": person.get("institutionName", ""),
        "title": person.get("title") or "",
        "phdStudent": person.get("phdStudent", False),
        "_from": person.get("from"),
        "_to": person.get("to"),
    }

    try:
        with transaction.atomic():
            scientist = Scientist.objects.get(pk=person["personId"])
            instytucja = Institution.objects.get(pk=person["institutionId"])

            osoba = OsobaZInstytucji.objects.filter(polonUuid=polon_uuid).first()

            if osoba is not None:
                # Ta sama osoba z POL-onu — przepnij wiersz na (być może
                # nowy) identyfikator PBN i odśwież dane.
                osoba.personId = scientist
                osoba.institutionId = instytucja
                for pole, wartosc in dane.items():
                    setattr(osoba, pole, wartosc)
                osoba.save()
            else:
                OsobaZInstytucji.objects.update_or_create(
                    personId=scientist,
                    defaults={
                        **dane,
                        "institutionId": instytucja,
                        "polonUuid": polon_uuid,
                    },
                )
        return True
    except IntegrityError as e:
        # Świadomie SZEROKO: import całej kadry uczelni nie ma padać przez
        # jedną wadliwą osobę. Trafia tu m.in.:
        #  - kolizja personId (nowy personId ma już swój wiersz z innym
        #    polonUuid — scalenie dwóch tożsamości PBN to decyzja o danych,
        #    nie poprawka techniczna),
        #  - NOT NULL na polach, które PBN przysłał jako null,
        #  - każdy inny błąd integralności.
        # Dlatego do monitoringu idzie treść naruszonego ograniczenia — bez niej
        # wszystkie te przypadki wyglądają w raporcie identycznie.
        capture_exception(
            sys.exc_info(),
            extra={
                "personId": person.get("personId"),
                "polonUuid": polon_uuid,
                "firstName": person.get("firstName"),
                "lastName": person.get("lastName"),
                "constraint": str(e),
            },
        )
        logger.info(
            f"UWAGA: Błąd integralności dla osoby {person.get('personId')} "
            f"(polonUuid {polon_uuid}): {e}. Pomijam wpis (zgłoszono do monitoringu błędów)."
        )
        return False


def _get_max_workers():
    """Determine number of threads for parallel downloads."""
    if CPU_COUNT == "auto":
        max_workers = os.cpu_count() * 3 // 4
        return max(max_workers, 1)
    elif CPU_COUNT == "single":
        return 1
    return 4  # Default fallback


def pobierz_ludzi_z_uczelni(
    client_or_token: PBNClient,
    instutition_id,
    callback=None,
    uczelnia=None,
):
    """Fetch all people from a university.

    This procedure fetches data for all people from the university,
    can be run instead of pobierz_ludzi.

    Args:
        client_or_token: PBN client or token string.
        instutition_id: Institution ID.
        callback: Optional progress callback.
        uczelnia: Optional Uczelnia instance for PBN client creation.
    """
    assert instutition_id is not None

    client = client_or_token
    if isinstance(client_or_token, str):
        # Create PBN client
        if uczelnia is None:
            uczelnia = Uczelnia.objects.get()
        client = uczelnia.pbn_client(client_or_token)

    elementy = client.get_people_by_institution_id(instutition_id)

    max_workers = _get_max_workers()

    # Use ThreadPoolExecutor instead of multiprocessing
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for person in pbar(
            elementy,
            count=len(elementy),
            label="Pobieranie autorów z uczelni",
            callback=callback,
        ):
            future = executor.submit(
                pobierz_i_zapisz_dane_jednej_osoby,
                client_or_token=client_or_token,
                personId=person["personId"],
                from_institution_api=True,
            )
            futures.append(future)

        # Wait for all futures to complete
        for future in pbar(
            as_completed(futures),
            count=len(futures),
            label="Oczekiwanie na wyniki",
            callback=callback,
        ):
            try:
                future.result()
            except Exception:
                # Catch-all w wątku — pełny traceback + monitoring błędów, żeby błąd
                # przetwarzania naukowca nie zniknął bez śladu.
                logger.exception("Błąd przetwarzania naukowca")
                capture_exception(
                    sys.exc_info(),
                    extra={"phase": "integruj_scientists_future_result"},
                )

    from pbn_api.models.institution import Institution

    for person in elementy:
        if not Institution.objects.filter(pk=person["institutionId"]).exists():
            logger.info(
                f"Pobieram extra instytucję {person.get('institutionName', '[brak nazwy]')}"
            )
            zapisz_mongodb(
                client_or_token.get_institution_by_id(person["institutionId"]),
                Institution,
                client_or_token,
            )

        _zapisz_osobe_z_instytucji(person)


def _powiaz_autora_z_pbn(autor, scientist_pk, skad):
    """Ustaw autorowi ``pbn_uid`` — z wpisem i wersją w historii autora."""
    with zmiana_rekordu(
        None, autor, f"Powiązano z naukowcem PBN {scientist_pk} ({skad})."
    ):
        autor.pbn_uid_id = scientist_pk
        autor.save()


def utworz_wpis_dla_jednego_autora(person):
    """Create a BPP author entry for a PBN person.

    Args:
        person: Scientist object.

    Returns:
        The created Autor object.
    """
    from pbn_integrator.utils.jednostka_domyslna import (
        biezace_zatrudnienia,
        przypisz_do_jednostki_domyslnej,
    )

    # Brak autora po stronie BPP, utwórz nowy rekord
    bpp_tytul = None
    # Zatrudnienia odczytujemy PRZED ``pop`` niżej — ``pop`` zjada je
    # z wersji naukowca w pamięci.
    zatrudnienia = list(biezace_zatrudnienia(person))
    cv = person.current_version
    pbn_tytul = cv["object"].pop("qualifications", None)
    if pbn_tytul:
        # jeżeli po stronie PBN podany jest tytuł, to jest on w skrótowej formie (np
        # mgr. inż.). Jeżeli po stronie BPP jest taki tytuł to OK, jeżeli nie, to
        # utwórzmy go, z taką samą nazwą:
        bpp_tytul = Tytul.objects.get_or_create(
            skrot=pbn_tytul, defaults={"nazwa": pbn_tytul}
        )[0]

    orcid = cv["object"].pop("orcid", None)
    if not orcid:
        orcid = None

    pbn_id = pbn_json_wez_pbn_id_stare(person)

    # ORCID / PBN ID / PBN UID autora z KOSZA → pomiń i zgłoś (nie tworzymy
    # duplikatu, nie wskrzeszamy).
    from pbn_integrator.kosz import pomin_jesli_koliduje

    if pomin_jesli_koliduje(
        Autor,
        "scientists",
        f"autor {person.pk} (ORCID {orcid})",
        orcid=orcid,
        pbn_id=pbn_id,
        pbn_uid=person,
    ):
        return None

    autor = Autor.objects.create(
        imiona=cv["object"].pop("name", "[brak danych]"),
        nazwisko=cv["object"].pop("lastName", "[brak danych]"),
        orcid=orcid,
        pbn_id=pbn_id,
        pbn_uid_id=person.pk,
        tytul=bpp_tytul,
    )

    cv["object"].pop("legacyIdentifiers", None)

    # Ignorujemy poprzednie miejsca pracy + zewnetrzne identyfiaktory + obecne
    # miesjca pracy...
    for ignoredKey in [
        "verifiedOrcid",
        "currentEmployments",
        "externalIdentifiers",
        "archivalEmployments",
    ]:
        cv["object"].pop(ignoredKey, None)

    from pbn_integrator.importer import assert_dictionary_empty

    assert_dictionary_empty(cv["object"])
    # FD 728: PBN zna tylko uczelnię zatrudnienia, nie jednostkę — bez tego
    # autor bez prac wyglądał w BPP na autora spoza uczelni. Przed
    # ``zarejestruj_utworzenie``: pierwsza wersja autora ma już mieć
    # ``aktualna_jednostka`` (ustawia ją trigger, stąd ``refresh_from_db``).
    if przypisz_do_jednostki_domyslnej(autor, zatrudnienia, skad="import z PBN"):
        autor.refresh_from_db()
    zarejestruj_utworzenie(None, autor, "Zaimportowano z PBN.")
    return autor


def integruj_autorow_z_uczelni(
    client: PBNClient, instutition_id, import_unexistent=False, callback=None
):
    """Integrate authors from a university.

    This procedure should be run after fetching the people database.

    Args:
        client: PBN client.
        instutition_id: Institution ID.
        import_unexistent: Whether to create missing authors in BPP.
        callback: Optional progress callback.
    """
    _ensure_django_imports()
    from import_common.core import matchuj_autora

    scientists = Scientist.objects.filter(from_institution_api=True)
    total = scientists.count()

    for person in pbar(scientists, total, "Integrowanie autorów", callback=callback):
        autor = matchuj_autora(
            imiona=person.value("object", "name", return_none=True),
            nazwisko=person.value("object", "lastName", return_none=True),
            orcid=person.value("object", "orcid", return_none=True),
            pbn_id=pbn_json_wez_pbn_id_stare(person),
            pbn_uid_id=person.pk,
            tytul_str=person.value("object", "qualifications", return_none=True),
        )

        if autor is not None:
            if autor.pbn_uid_id is None:
                _powiaz_autora_z_pbn(autor, person.mongoId, "integracja autorów")
            else:
                if autor.pbn_uid_id != person.pk:
                    logger.info(
                        f"UWAGA: autor {autor} zmatchował się z PBN UID {person.pk} czyli {person}, "
                        f"sprawdź czy przypadkiem nie masz zdublowanych wpisów po stronie PBN!"
                    )

        else:
            # autor is None:
            if not import_unexistent:
                # Brak autora po stronie BPP, nie chcemy tworzyć nowych rekordów
                logger.info(f"Brak dopasowania w jednostce dla autora {person}")
                continue

            if person.status == DELETED:
                # Naukowiec skasowany w PBN i bez odpowiednika w BPP — nie
                # twórz nowego autora. (Match istniejącego to osobna ścieżka.)
                logger.info(f"Pomijam skasowanego w PBN autora {person}")
                continue

            utworz_wpis_dla_jednego_autora(person)


def weryfikuj_orcidy(client: PBNClient, instutition_id):
    """Verify ORCIDs for authors.

    Check for each author with ORCID but without PBN UID
    whether that ORCID exists in the PBN database.

    Args:
        client: PBN client.
        instutition_id: Institution ID.
    """
    qry = Autor.objects.exclude(orcid=None).filter(pbn_uid_id=None)

    for autor in pbar(qry):
        res = client.get_person_by_orcid(autor.orcid)
        if not res:
            autor.orcid_w_pbn = False
            autor.save()
            continue

        sciencist = zapisz_mongodb(res[0], Scientist)
        _powiaz_autora_z_pbn(autor, sciencist.pk, "weryfikacja ORCID w PBN")
        logger.info(
            f"Dla autora {autor} utworzono powiazanie z rekordem PBN {sciencist} po ORCID"
        )


def _qry_po_orcid(orcid):
    """Zbuduj zapytanie szukające bieżącej wersji rekordu po ORCID."""
    return Q(versions__contains=[{"current": True, "object": {"orcid": orcid}}])


def _qry_po_nazwisku(imiona, nazwisko):
    """Zbuduj zapytanie szukające bieżącej wersji rekordu po imieniu+nazwisku."""
    return Q(
        versions__contains=[
            {
                "current": True,
                "object": {"lastName": nazwisko.strip(), "name": imiona.strip()},
            }
        ]
    )


def _loguj_duplikaty(qry):
    """Wypisz rekordy pasujące do zapytania (gdy jest ich wiele)."""
    for elem in Scientist.objects.filter(qry):
        logger.info(f"\t *  {elem.pk} {elem.name} {elem.lastName}")


def _match_orcid_z_api_instytucji(imiona, nazwisko, orcid, uczelnia):
    """ORCID w rekordach zaimportowanych przez API instytucji."""
    qry = _qry_po_orcid(orcid) & Q(from_institution_api=True)
    try:
        return Scientist.objects.get(qry)
    except Scientist.DoesNotExist:
        return None
    except Scientist.MultipleObjectsReturned:
        logger.info(
            f"XXX ORCID istnieje wiele razy w bazie PBN w rekordach importowanych przez API instytucji {orcid}"
        )
        _loguj_duplikaty(qry)
        return None


def _match_orcid_spoza_api_instytucji(imiona, nazwisko, orcid, uczelnia):
    """ORCID w rekordach spoza API instytucji."""
    qry = _qry_po_orcid(orcid)
    try:
        return Scientist.objects.exclude(from_institution_api=True).get(qry)
    except Scientist.DoesNotExist:
        logger.info(
            f"*** ORCID nie istnieje w rekordach ani z API instytucji, ani we wszystkich {orcid}"
        )
        return None
    except Scientist.MultipleObjectsReturned:
        logger.info(
            f"XXX ORCID istnieje wiele razy w bazie PBN w rekordach importowanych nie-przez API instytucji {orcid}"
        )
        _loguj_duplikaty(qry)
        return None


def _match_nazwisko_z_api_instytucji(imiona, nazwisko, orcid, uczelnia):
    """Imię+nazwisko w rekordach z API instytucji."""
    qry = _qry_po_nazwisku(imiona, nazwisko)
    try:
        return Scientist.objects.filter(from_institution_api=True).get(qry)
    except Scientist.DoesNotExist:
        logger.info(
            f"*** BRAK AUTORA w PBN z API instytucji, istnieje w BPP (im/naz): {nazwisko} {imiona}"
        )
        return None
    except Scientist.MultipleObjectsReturned:
        logger.info(
            f"XXX AUTOR istnieje wiele razy w bazie PBN z API INSTYTUCJI (im/naz) {nazwisko} {imiona}"
        )
        return None


def _wybierz_najlepszego_spoza_api(qry, imiona, nazwisko, uczelnia):
    """Wybierz najlepiej oceniony rekord spoza API instytucji.

    Punktuje rekordy po obecności wybranych pól; wybór następuje tylko
    gdy któryś kandydat pracuje w instytucji PBN oglądającej uczelni
    (``uczelnia.pbn_uid_id``). Gdy ``uczelnia is None`` — nie dopasowuje
    po zatrudnieniu (reguła R2: odłączony autor = nie pracownik).
    """
    logger.info(
        f"XXX AUTOR istnieje wiele razy w bazie PBN z danych "
        f"spoza API INSTYTUCJI {nazwisko} {imiona}, "
        f"próba dobrania najlepszego"
    )

    can_be_set = False
    rated_elems = []
    for elem in Scientist.objects.exclude(from_institution_api=True).filter(qry):
        cur_elem_points = 0
        for attr in [
            "currentEmployments",
            "externalIdentifiers",
            "legacyIdentifiers",
            "qualifications",
        ]:
            if elem.value_or_none("object", attr):
                cur_elem_points += 1

        currentEmployments = elem.value_or_none("object", "currentEmployments")
        if currentEmployments is not None and uczelnia is not None:
            for pos in currentEmployments:
                if pos.get("institutionId") == uczelnia.pbn_uid_id:
                    can_be_set = True

        rated_elems.append((cur_elem_points, elem.pk))

    rated_elems.sort(reverse=True)
    if can_be_set:
        logger.info(f"--> Sposrod elementow {rated_elems} wybieram pierwszy")
        return Scientist.objects.get(pk=rated_elems[0][1])

    logger.info(
        f"XXX Sposrod elementow {rated_elems} NIE WYBIERAM NIC, bo autor nie pracuje w jednostce"
    )
    return None


def _match_nazwisko_spoza_api_instytucji(imiona, nazwisko, orcid, uczelnia):
    """Imię+nazwisko w rekordach spoza API instytucji."""
    qry = _qry_po_nazwisku(imiona, nazwisko)
    try:
        return Scientist.objects.exclude(from_institution_api=True).get(qry)
    except Scientist.DoesNotExist:
        logger.info(
            f"*** BRAK AUTORA w PBN z danych spoza API instytucji, istnieje w BPP: {nazwisko} {imiona}"
        )
        return None
    except Scientist.MultipleObjectsReturned:
        return _wybierz_najlepszego_spoza_api(qry, imiona, nazwisko, uczelnia)


def matchuj_autora_po_stronie_pbn(imiona, nazwisko, orcid, uczelnia=None):
    """Match an author on the PBN side.

    Próbuje kolejnych strategii dopasowania w ustalonej kolejności
    i zwraca pierwszy trafiony rekord. Gdy podany jest ORCID, najpierw
    szuka po ORCID (rekordy z API instytucji, potem spoza), a następnie
    po imieniu+nazwisku (rekordy z API instytucji, potem spoza).

    Args:
        imiona: First names.
        nazwisko: Last name.
        orcid: ORCID identifier.
        uczelnia: Home-uczelnia autora (z aktualna_jednostka) lub None.
            Gdy None, autor nie jest auto-matchowany po danych zatrudnienia
            PBN (reguła R2 — odłączony autor = nie pracownik). Przy wielu
            trafieniach spoza API instytucji wybór następuje tylko dla
            rekordu zatrudnionego w ``uczelnia.pbn_uid_id``.

    Returns:
        Scientist object or None.
    """
    strategie = []
    if orcid is not None:
        strategie.append(_match_orcid_z_api_instytucji)
        strategie.append(_match_orcid_spoza_api_instytucji)
    strategie.append(_match_nazwisko_z_api_instytucji)
    strategie.append(_match_nazwisko_spoza_api_instytucji)

    for strategia in strategie:
        res = strategia(imiona, nazwisko, orcid, uczelnia)
        if res is not None:
            return res

    return None


def integruj_wszystkich_niezintegrowanych_autorow():
    """Integrate all authors that don't have PBN UID."""
    autorzy_z_dyscyplina_ids = Autor_Dyscyplina.objects.values("autor_id").distinct()

    for autor in Autor.objects.filter(pk__in=autorzy_z_dyscyplina_ids, pbn_uid_id=None):
        sciencist = matchuj_autora_po_stronie_pbn(
            autor.imiona,
            autor.nazwisko,
            autor.orcid,
            autor.aktualna_jednostka.uczelnia if autor.aktualna_jednostka_id else None,
        )
        if sciencist:
            logger.info(
                f"==> integracja wszystkich: ustawiam {autor} na {sciencist.pk}"
            )
            _powiaz_autora_z_pbn(autor, sciencist.pk, "integracja niezintegrowanych")
