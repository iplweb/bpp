"""Unieważnianie cache'u publicznych stron (``bpp.views.cache_publiczny``).

Strona autora pokazuje tylko osiągnięcia zaakceptowane, więc zapis
zgłoszenia przez pracownika (status „zgłoszone” przed i po zapisie) nie
kasuje cache'u całego serwisu. Zmiana, która dotyka rekordu
zaakceptowanego — teraz albo przed zapisem — kasuje go od razu.
"""

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from bpp.views.cache_publiczny import uniewaznij_cache_publiczny

from .models import (
    Osiagniecie_Artystyczne,
    Osiagniecie_Artystyczne_Autor,
    Osiagniecie_Artystyczne_Kolekcja,
    Osiagniecie_Artystyczne_Link,
    Osiagniecie_Artystyczne_Nagroda,
    StatusOsiagniecia,
)

ZAAKCEPTOWANE = StatusOsiagniecia.ZAAKCEPTOWANE


@receiver(pre_save, sender=Osiagniecie_Artystyczne)
def _zapamietaj_status(sender, instance, **kwargs):
    instance._status_przed_zapisem = (
        sender.objects.filter(pk=instance.pk).values_list("status", flat=True).first()
        if instance.pk
        else None
    )


@receiver(post_save, sender=Osiagniecie_Artystyczne)
@receiver(post_delete, sender=Osiagniecie_Artystyczne)
def _po_zmianie_osiagniecia(sender, instance, **kwargs):
    przed = getattr(instance, "_status_przed_zapisem", None)
    if ZAAKCEPTOWANE in (instance.status, przed):
        uniewaznij_cache_publiczny(sender=sender)


def _po_zmianie_dziecka(sender, instance, **kwargs):
    status = (
        Osiagniecie_Artystyczne.objects.filter(pk=instance.rekord_id)
        .values_list("status", flat=True)
        .first()
    )
    if status == ZAAKCEPTOWANE:
        uniewaznij_cache_publiczny(sender=sender)


for _model in (
    Osiagniecie_Artystyczne_Autor,
    Osiagniecie_Artystyczne_Nagroda,
    Osiagniecie_Artystyczne_Kolekcja,
    Osiagniecie_Artystyczne_Link,
):
    for _nazwa, _sygnal in (("save", post_save), ("delete", post_delete)):
        _sygnal.connect(
            _po_zmianie_dziecka,
            sender=_model,
            dispatch_uid=f"osiagniecia_artystyczne.cache.{_model.__name__}.{_nazwa}",
        )
