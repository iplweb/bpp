from denorm import CountField, denormalized, depend_on_related
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import JSONField

from bpp.fields import YearField
from bpp.models import ModelZNazwa, ModelZPBN_UID
from bpp.models.soft_delete import BppSoftDeleteSlownikMixin
from bpp.stary_slug import AutoSlugFieldZHistoria
from bpp.util.text import slugify_wydawca


class Wydawca(BppSoftDeleteSlownikMixin, ModelZNazwa, ModelZPBN_UID):
    """Wydawca. Kosz: tylko wydawca, na którego nie wskazuje żaden żywy rekord
    (publikacje — także doktoraty i habilitacje — aliasy, zgłoszenia;
    rekordy z kosza nie blokują); poziomy wydawcy zostają przy nim."""

    pomijane_relacje_kosza = frozenset(
        {
            "bpp.Poziom_Wydawcy.wydawca",
            "importer_publikacji.ImportSession.wydawca",
        }
    )

    alias_dla = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True
    )

    pbn_uid = models.ForeignKey(
        "pbn_api.Publisher",
        verbose_name="Odpowiednik w PBN",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    # Slug nigdy nie składa się z samych cyfr — patrz ``slugify_wydawca``.
    slug = AutoSlugFieldZHistoria(
        populate_from="nazwa",
        unique=True,
        max_length=512,
        slugify=slugify_wydawca,
        manager_name="global_objects",
    )

    class Meta:
        verbose_name_plural = "wydawcy"
        verbose_name = "wydawca"
        ordering = ("nazwa",)

    def clean(self):
        if self.pk:
            if hasattr(self, "alias_dla_id") and self.pk == self.alias_dla_id:
                raise ValidationError("Rekord nie może być aliasem sam dla siebie")

            if self.alias_dla_id is not None:
                if self.poziom_wydawcy_set.count():
                    raise ValidationError(
                        "Wydawca ma przypisane poziomy wydawcy, "
                        "stąd nie można zmienić go w alias. "
                    )

    def save(self, *args, **kw):
        self.clean()
        return super().save(*args, **kw)

    def get_toplevel(self):
        if self.alias_dla_id is not None:
            return self.alias_dla.get_toplevel()
        return self

    def wszystkie_pk(self):
        """PK tego wydawcy i wszystkich jego aliasów (także pośrednich —
        alias aliasu). Prace wydane pod aliasem należą do wydawcy, więc
        strona wydawcy i pole „Wydawca” w multiseeku łapią je razem."""
        pks = {self.pk}
        fala = [self.pk]
        while fala:
            fala = list(
                Wydawca.objects.filter(alias_dla_id__in=fala)
                .exclude(pk__in=pks)
                .values_list("pk", flat=True)
            )
            pks.update(fala)
        return sorted(pks)

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("bpp:browse_wydawca", args=(self.get_toplevel().slug,))

    def prace(self):
        """Rekordy wydane przez wydawcę (z aliasami)."""
        from bpp.models.cache import Rekord

        return Rekord.objects.filter(wydawca_id__in=self.wszystkie_pk())

    def prace_w_latach(self):
        return (
            self.prace()
            .exclude(rok=None)
            .values_list("rok", flat=True)
            .distinct()
            .order_by("rok")
        )

    def get_tier(self, rok):
        toplevel = self.get_toplevel()

        ret = toplevel.poziom_wydawcy_set.filter(rok=rok).first()
        if ret is None:
            return -1
        return ret.poziom

    def __str__(self):
        ret = self.nazwa
        if self.alias_dla_id is not None:
            ret += f" (alias dla {self.alias_dla.nazwa})"
        return ret

    # Poniższe zdenormalizowane pole zawiera wszystkie poziomy wydawcy, czyli będzie
    # aktualizowane w sytuacjach, gdy poziom wydawcy zostanie dodany lub usunięty:

    @denormalized(JSONField, blank=True, null=True)
    @depend_on_related("bpp.Poziom_Wydawcy")
    def lista_poziomow(self):
        if not self.pk:
            return []

        return [
            (x.rok, x.poziom) for x in self.poziom_wydawcy_set.all().order_by("rok")
        ]

    # ile_aliasów to pole które liczy ilość wydawców mających tego wydawcę w polu "alias_dla"

    ile_aliasow = CountField("wydawca_set")


class Poziom_Wydawcy(models.Model):
    # db_index zbędny: pokrywa go unique_together (rok, wydawca) — rok wiodący.
    rok = YearField()
    wydawca = models.ForeignKey(Wydawca, models.CASCADE)
    poziom = models.PositiveSmallIntegerField(
        choices=[(None, "nieokreślono"), (1, "poziom I"), (2, "poziom II")],
        blank=True,
        null=True,
    )

    class Meta:
        unique_together = ("rok", "wydawca")
        verbose_name = "poziom wydawcy"
        verbose_name_plural = "poziomy wydawcy"
        ordering = ("rok",)

    def __str__(self):
        return f'Poziom wydawcy "{self.wydawca.nazwa}" za rok {self.rok}'

    def save(self, *args, **kw):
        self.clean()
        return super().save(*args, **kw)

    def clean(self):
        if hasattr(self, "wydawca_id") and self.wydawca_id:
            if self.wydawca.alias_dla is not None:
                raise ValidationError(
                    "Nie można przypisywać poziomu wydawcy dla aliasów."
                )
