"""Nazwy kolekcji DSpace do wyświetlania (tabelki w adminie, komunikaty
po wysyłce).

Nazwy są zapisane w mapowaniach charakterów i regułach kolekcji
(``nazwa_kolekcji``), żeby formularz uczelni nie odpytywał DSpace przy
każdym otwarciu. DSpace pytamy tylko o brakujące — jednym zapytaniem
o listę kolekcji, zalogowanym klientem uczelni (kolekcje mogą być
niepubliczne)."""

import logging

logger = logging.getLogger(__name__)


def nazwy_kolekcji_z_dspace(uczelnia):
    """``{uuid (str): nazwa}`` wszystkich kolekcji DSpace uczelni — jedno
    zapytanie. Gdy DSpace nie odpowiada, zwraca pusty słownik (nazwa to
    tylko dodatek do wyświetlania, nie może blokować zapisu ani wysyłki)."""
    from dspace_api.client import BLEDY_DSPACE, DSpaceClient

    if not (uczelnia.dspace_api_endpoint or "").strip():
        return {}
    try:
        kolekcje = DSpaceClient(uczelnia).fetch_collections()
    except BLEDY_DSPACE:
        logger.warning(
            "DSpace: nie udało się pobrać nazw kolekcji dla uczelni %s",
            uczelnia.pk,
            exc_info=True,
        )
        return {}
    return {str(k["uuid"]): k["name"] for k in kolekcje}


def zapisane_nazwy_kolekcji(uczelnia):
    """``{uuid (str): nazwa}`` z mapowań charakterów i reguł uczelni —
    bez sieci."""
    from dspace_api.models import Mapowanie_DSpace, Regula_Kolekcji_DSpace

    nazwy = {}
    for model in (Mapowanie_DSpace, Regula_Kolekcji_DSpace):
        for uuid, nazwa in (
            model.objects.filter(uczelnia=uczelnia)
            .exclude(nazwa_kolekcji="")
            .values_list("collection_uuid", "nazwa_kolekcji")
        ):
            nazwy.setdefault(str(uuid), nazwa)
    return nazwy


def nazwy_kolekcji(uczelnia, uuids):
    """Nazwy podanych kolekcji: zapisane w bazie, a brakujące — jednym
    zapytaniem do DSpace. Kolekcja bez nazwy dostaje swój UUID."""
    uuids = {str(u) for u in uuids}
    nazwy = zapisane_nazwy_kolekcji(uczelnia)
    if uuids - set(nazwy):
        z_dspace = nazwy_kolekcji_z_dspace(uczelnia)
        for uuid in uuids - set(nazwy):
            if uuid in z_dspace:
                nazwy[uuid] = z_dspace[uuid]
    return {uuid: nazwy.get(uuid, uuid) for uuid in uuids}


def uzupelnij_nazwe_kolekcji(obj):
    """Przy zapisie mapowania/reguły: gdy formularz nie przysłał nazwy
    kolekcji (ręcznie wpisany UUID, przeglądarka bez JS, stara reguła),
    pobierz ją z DSpace. Bez połączenia nazwa zostaje pusta."""
    if obj.nazwa_kolekcji or not obj.collection_uuid or not obj.uczelnia_id:
        return
    nazwa = nazwy_kolekcji_z_dspace(obj.uczelnia).get(str(obj.collection_uuid))
    if nazwa:
        obj.nazwa_kolekcji = nazwa[: obj._meta.get_field("nazwa_kolekcji").max_length]


def liczba_prac(n):
    """„1 praca”, „2 prace”, „5 prac”, „22 prace”, „12 prac”."""
    if n == 1:
        return "1 praca"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} prace"
    return f"{n} prac"
