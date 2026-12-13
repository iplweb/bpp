"""Kosz BPP → wycofanie (withdraw) itemu w DSpace; przywrócenie → reinstate.

Dotyczy wyłącznie rekordów WYSŁANYCH z BPP (``SentToDSpace`` z
``dspace_uuid``) do uczelni z włączonym eksportem i adresem API.
Odpowiedniki (``Odpowiednik_DSpace``) to rekordy, które powstały w DSpace
poza BPP — ich nie ruszamy.

Punkt zaczepienia: sygnały ``post_soft_delete`` / ``post_restore``. Wysyła
je ``delete()`` / ``restore()`` publikacji, a przez nie przechodzą wszystkie
ścieżki kosza: przycisk w adminie, akcja masowa, API, querysetowe
``.delete()`` (pakiet woła ``delete()`` per obiekt).

Task nie dostaje „co zrobić”, tylko id wysyłki — stan docelowy czyta
z rekordu w chwili wykonania (rekord w koszu → wycofany). Dzięki temu
szybkie „usuń, przywróć” albo spóźnione ponowienie nie zostawią w DSpace
stanu sprzecznego z BPP.
"""

import logging
import traceback

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from dspace_api.client import DSpaceClient
from dspace_api.models import SentToDSpace

logger = logging.getLogger(__name__)


def wysylki_rekordu_w_dspace(rec):
    """Udane wysyłki rekordu (item istnieje w DSpace) do uczelni
    z aktywnym, skonfigurowanym eksportem."""
    from bpp.models.soft_delete import BppPublikacjaSoftDeleteMixin

    if not isinstance(rec, BppPublikacjaSoftDeleteMixin):
        return SentToDSpace.objects.none()
    return SentToDSpace.objects.filter(
        content_type=ContentType.objects.get_for_model(rec),
        object_id=rec.pk,
        dspace_uuid__isnull=False,
        uczelnia__dspace_aktywny=True,
    ).exclude(uczelnia__dspace_api_endpoint="")


def zlec_synchronizacje_wycofania(rec):
    """Po commicie transakcji kolejkuje task dla każdej wysyłki rekordu.

    ``robust=True``: niedostępny broker nie może wywrócić requestu, który
    już przeniósł rekord do kosza (błąd ląduje w logu)."""
    from dspace_api.tasks import synchronizuj_wycofanie_w_dspace

    def _zlec(pk):
        # Zwykła funkcja, nie ``partial``: Django przy ``robust=True`` loguje
        # błąd z ``__qualname__`` wywołania, którego ``partial`` nie ma.
        def zlec_task():
            synchronizuj_wycofanie_w_dspace.delay(pk)

        return zlec_task

    for pk in wysylki_rekordu_w_dspace(rec).values_list("pk", flat=True):
        transaction.on_commit(_zlec(pk), robust=True)


def on_post_soft_delete(sender, instance, **kwargs):
    zlec_synchronizacje_wycofania(instance)


def on_post_restore(sender, instance, **kwargs):
    zlec_synchronizacje_wycofania(instance)


def _rekord_w_koszu(sent):
    """``True``, gdy rekord jest w koszu (albo już nie istnieje)."""
    model = sent.content_type.model_class()
    manager = getattr(model, "global_objects", model._base_manager)
    stan = list(manager.filter(pk=sent.object_id).values_list("deleted_at", flat=True))
    return not stan or stan[0] is not None


def synchronizuj_wycofanie(sent_id):
    """Doprowadź stan itemu w DSpace do stanu rekordu w BPP.

    Błąd rozmowy z DSpace zapisuje w ``blad_wycofania`` i rzuca dalej —
    ponowienia i raport robi task."""
    sent = SentToDSpace.objects.select_related("uczelnia", "content_type").get(
        pk=sent_id
    )
    # Drugi obieg łapie zmianę stanu rekordu w trakcie rozmowy z DSpace
    # (np. przywrócenie z kosza w chwili wycofywania).
    for _ in range(2):
        ma_byc_wycofany = _rekord_w_koszu(sent)
        if sent.wycofany == ma_byc_wycofany:
            return
        try:
            client = DSpaceClient(sent.uczelnia)
            client.authenticate()
            client.ustaw_wycofanie(sent.dspace_uuid, ma_byc_wycofany)
        except Exception:
            sent.blad_wycofania = traceback.format_exc()
            sent.save(update_fields=["blad_wycofania", "last_updated_on"])
            raise
        sent.wycofany = ma_byc_wycofany
        sent.wycofany_at = timezone.now() if ma_byc_wycofany else None
        sent.blad_wycofania = ""
        sent.save(
            update_fields=[
                "wycofany",
                "wycofany_at",
                "blad_wycofania",
                "last_updated_on",
            ]
        )
        logger.info(
            "DSpace: item %s %s (uczelnia %s)",
            sent.dspace_uuid,
            "wycofany" if ma_byc_wycofany else "przywrócony",
            sent.uczelnia_id,
        )
