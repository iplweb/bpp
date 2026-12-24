"""Reguły kolekcji DSpace: w których kolekcjach (poza właścicielską) ma się
znaleźć rekord.

Warunek reguły to zapytanie DjangoQL po ``bpp.Rekord`` — ten sam schemat
i ta sama ścieżka wykonania co strona „Szukaj zapytaniem”
(``bpp.views.zapytanie.wykonaj_zapytanie``), więc zapytanie przetestowane
tam działa tu identycznie.
"""

import logging

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import FieldError, ValidationError
from django.db import DatabaseError, transaction

logger = logging.getLogger(__name__)

#: Wartości w ``SentToDSpace.mapped_collections``: kolekcję zmapował BPP
#: (wolno mu ją odmapować) albo była już zmapowana / jest właścicielska
#: (tego mapowania BPP nie rusza).
DODANA_PRZEZ_BPP = "bpp"
OBCA = "obca"

#: Błędy, którymi kończy się wykonanie poprawnego składniowo zapytania na
#: bazie (np. zły typ wartości).
_BLEDY_WYKONANIA = (FieldError, ValidationError, ValueError, DatabaseError)


class BladReguly(Exception):
    """Zapytanie reguły jest niepoprawne (składnia, nieznane pole, typ)."""


def rekordy_reguly(zapytanie):
    """Queryset ``Rekord`` pasujących do zapytania; ``BladReguly`` przy
    błędzie składni lub schematu."""
    from bpp.views.zapytanie import MODEL_REKORD, wykonaj_zapytanie

    wynik = wykonaj_zapytanie(MODEL_REKORD, zapytanie)
    if wynik.error:
        raise BladReguly(wynik.error)
    return wynik.queryset


def policz_rekordy(zapytanie):
    """Liczba rekordów pasujących do zapytania; ``BladReguly`` przy błędzie."""
    qs = rekordy_reguly(zapytanie)
    try:
        # Savepoint: błąd bazy nie może zepsuć transakcji formularza admina.
        with transaction.atomic():
            return qs.count()
    except _BLEDY_WYKONANIA as e:
        raise BladReguly(str(e)) from e


def _pasuje(regula, pk_rekordu):
    qs = rekordy_reguly(regula.zapytanie)
    try:
        with transaction.atomic():
            return qs.filter(pk=pk_rekordu).exists()
    except _BLEDY_WYKONANIA as e:
        raise BladReguly(str(e)) from e


def kolekcje_z_regul(rec, uczelnia, wlascicielska=None):
    """Kolekcje (UUID jako str) z aktywnych reguł uczelni pasujących do rekordu.

    Zwraca ``(docelowe, nieustalone)``: ``nieustalone`` to kolekcje reguł,
    których zapytania nie dało się wykonać — dla nich eksport niczego nie
    dodaje ani nie usuwa (zepsuta reguła nie może odmapować rekordów).
    Kolekcja właścicielska nigdy nie jest docelową kolekcją zmapowaną."""
    from dspace_api.models import Regula_Kolekcji_DSpace

    pk_rekordu = (ContentType.objects.get_for_model(rec).pk, rec.pk)
    docelowe, nieustalone = set(), set()
    for regula in Regula_Kolekcji_DSpace.objects.filter(
        uczelnia=uczelnia, aktywna=True
    ).order_by("kolejnosc", "pk"):
        kolekcja = str(regula.collection_uuid)
        try:
            if _pasuje(regula, pk_rekordu):
                docelowe.add(kolekcja)
        except BladReguly:
            logger.warning(
                "DSpace: reguła kolekcji %s (%r) ma niepoprawne zapytanie — "
                "pomijam ją przy eksporcie",
                regula.pk,
                regula.nazwa,
                exc_info=True,
            )
            nieustalone.add(kolekcja)
    if wlascicielska:
        docelowe.discard(str(wlascicielska))
        nieustalone.discard(str(wlascicielska))
    return docelowe, nieustalone - docelowe


def kolekcje_aktualne(mapped, docelowe, nieustalone):
    """Czy zapamiętane mapowania (``SentToDSpace.mapped_collections``)
    odpowiadają docelowym — wtedy nie trzeba nic synchronizować."""
    return set(mapped) - nieustalone == docelowe


def synchronizuj_kolekcje(client, item_uuid, docelowe, nieustalone, mapped):
    """Uzgodnij kolekcje zmapowane itemu z regułami. Mutuje ``mapped``
    (``{uuid kolekcji: DODANA_PRZEZ_BPP | OBCA}``) W MIEJSCU, żeby przy
    częściowej awarii stan był znany.

    - brakujące docelowe → ``POST mappedCollections``; kolekcja zmapowana
      już wcześniej poza BPP (albo właścicielska) jest tylko zapamiętana
      jako ``OBCA`` — BPP jej potem nie odmapuje,
    - zapamiętane, które przestały pasować → ``DELETE`` tylko dla
      ``DODANA_PRZEZ_BPP``; ``OBCA`` po prostu zapominamy,
    - kolekcje z ``nieustalone`` zostają bez zmian."""
    item_uuid = str(item_uuid)
    do_dodania = sorted(docelowe - set(mapped))
    if do_dodania:
        juz_sa = client.get_mapped_collections(item_uuid)
        wlascicielska = client.get_owning_collection(item_uuid)
        if wlascicielska:
            juz_sa.add(wlascicielska)
        for kolekcja in do_dodania:
            if kolekcja in juz_sa:
                mapped[kolekcja] = OBCA
                continue
            client.map_collection(item_uuid, kolekcja)
            mapped[kolekcja] = DODANA_PRZEZ_BPP
    for kolekcja in sorted(set(mapped) - docelowe - nieustalone):
        if mapped[kolekcja] == DODANA_PRZEZ_BPP:
            client.unmap_collection(item_uuid, kolekcja)
        del mapped[kolekcja]


# --- Przeliczenie przypięć dla rekordów już wysłanych -------------------------


def wyslane_do_przeliczenia(uczelnia, reguly=None):
    """``SentToDSpace`` uczelni z itemem w DSpace, których przypięcia trzeba
    przeliczyć.

    ``reguly=None`` — wszystkie wysłane rekordy uczelni (to odkręca też skutki
    reguł już usuniętych). Lista reguł — rekordy pasujące do którejkolwiek
    z nich ORAZ rekordy, które mają już przypięcie do kolekcji którejś z nich
    (żeby reguła wyłączona albo zawężona dała się odkręcić). Reguła
    z niepoprawnym zapytaniem wnosi tylko tę drugą grupę."""
    from dspace_api.models import SentToDSpace

    qs = SentToDSpace.objects.filter(
        uczelnia=uczelnia, dspace_uuid__isnull=False
    ).order_by("pk")
    if reguly is None:
        return list(qs)

    kolekcje = {str(r.collection_uuid) for r in reguly}
    pasujace = set()
    for regula in reguly:
        try:
            pasujace.update(
                tuple(pk)
                for pk in rekordy_reguly(regula.zapytanie).values_list("id", flat=True)
            )
        except BladReguly:
            logger.warning(
                "DSpace: reguła kolekcji %s ma niepoprawne zapytanie — przeliczam "
                "tylko rekordy przypięte już do jej kolekcji",
                regula.pk,
                exc_info=True,
            )
    return [
        sent
        for sent in qs
        if (sent.content_type_id, sent.object_id) in pasujace
        or kolekcje & set(sent.mapped_collections or {})
    ]


def przelicz_wyslany(client, sent):
    """Uzgodnij przypięcia jednego wysłanego rekordu z AKTUALNYMI regułami
    uczelni (wszystkimi — przypięcia rekordu to suma reguł). Zapisuje
    ``mapped_collections`` także przy częściowej awarii. Zwraca
    ``(dodano, usunieto)``."""
    from dspace_api.models import Mapowanie_DSpace, SentToDSpace

    rec = sent.object
    if rec is None:
        return 0, 0
    wlascicielska = (
        Mapowanie_DSpace.objects.filter(
            uczelnia_id=sent.uczelnia_id,
            charakter_formalny_id=getattr(rec, "charakter_formalny_id", None),
        )
        .values_list("collection_uuid", flat=True)
        .first()
    )
    docelowe, nieustalone = kolekcje_z_regul(rec, sent.uczelnia, wlascicielska)
    przed = dict(sent.mapped_collections or {})
    mapped = dict(przed)
    try:
        synchronizuj_kolekcje(client, sent.dspace_uuid, docelowe, nieustalone, mapped)
    finally:
        if mapped != przed:
            # Tylko to pole — równoległa wysyłka rekordu nie traci reszty.
            SentToDSpace.objects.filter(pk=sent.pk).update(mapped_collections=mapped)
    dodano = sum(
        1 for k, v in mapped.items() if v == DODANA_PRZEZ_BPP and k not in przed
    )
    usunieto = sum(
        1 for k, v in przed.items() if v == DODANA_PRZEZ_BPP and k not in mapped
    )
    return dodano, usunieto
