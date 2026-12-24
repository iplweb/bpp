"""Oryginał zdjęcia autora — do późniejszego poprawiania kadru.

Osobny model, a nie pola ``Autor``: oryginał zawiera też to, co autor z kadru
wyciął, więc nie może trafić do eksportów, API ani historii wersji. Plik leży
w ``protected/`` (nginx podaje ten katalog tylko przez X-Accel-Redirect),
a wydaje go ``bpp.views.oryginal_zdjecia`` po sprawdzeniu uprawnień.
"""

import uuid

from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from bpp.models.autor import Autor

__all__ = ["OryginalZdjeciaAutora"]


def _sciezka(instance, filename):
    # Losowa nazwa: nazwa pliku z dysku autora nie jest nikomu potrzebna.
    return f"protected/autor_zdjecia_oryginaly/{uuid.uuid4().hex}.webp"


def _usun_plik_po_zatwierdzeniu(plik):
    if not plik:
        return
    storage, nazwa = plik.storage, plik.name
    transaction.on_commit(lambda: storage.delete(nazwa))


class OryginalZdjeciaAutoraManager(models.Manager):
    def dla_autora(self, autor):
        """Oryginał OBECNEGO zdjęcia autora albo ``None``.

        Zdjęcie można przywrócić z historii wersji — oryginał nowszego pliku
        do niego nie pasuje, stąd porównanie ``zdjecie_nazwa``.
        """
        if not autor.pk or not autor.zdjecie:
            return None
        return self.filter(autor_id=autor.pk, zdjecie_nazwa=autor.zdjecie.name).first()

    def zapisz(self, autor, plik, kadr):
        """Zapisz oryginał zdjęcia, które autor ma już zapisane w bazie.

        ``plik=None`` → zmienił się tylko kadr, plik zostaje.
        """
        rekord = self.filter(autor_id=autor.pk).first() or self.model(autor_id=autor.pk)
        rekord.kadr = kadr
        rekord.zdjecie_nazwa = autor.zdjecie.name
        if plik is not None:
            _usun_plik_po_zatwierdzeniu(rekord.plik)
            rekord.plik.save("zdjecie.webp", plik, save=False)
        rekord.save()
        return rekord


class OryginalZdjeciaAutora(models.Model):
    autor = models.OneToOneField(Autor, models.CASCADE, related_name="oryginal_zdjecia")
    plik = models.ImageField("Oryginał", upload_to=_sciezka)
    kadr = models.CharField(
        "Kadr",
        max_length=64,
        blank=True,
        default="",
        help_text="Ostatnio użyty kadr: „x,y,bok,obrot” (kwadrat) albo "
        "„x,y,szerokosc,wysokosc,obrot” (portret); pusty = automatyczny.",
    )
    zdjecie_nazwa = models.CharField("Plik zdjęcia", max_length=255)

    objects = OryginalZdjeciaAutoraManager()

    class Meta:
        verbose_name = "oryginał zdjęcia autora"
        verbose_name_plural = "oryginały zdjęć autorów"

    def __str__(self):
        return f"Oryginał zdjęcia: {self.autor}"


@receiver(post_delete, sender=OryginalZdjeciaAutora)
def _usun_plik_oryginalu(sender, instance, **kwargs):
    _usun_plik_po_zatwierdzeniu(instance.plik)
