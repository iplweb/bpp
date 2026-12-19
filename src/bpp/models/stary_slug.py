"""Historia slugów obiektów z publicznym adresem (autor, jednostka, …).

Gdy slug obiektu się zmienia (``rebuild_slugs``, zapis autora z ukrytym
poprzednim nazwiskiem, migracja danych, zmiana tytułu publikacji albo
przeliczenie slugów publikacji po skróceniu), dawny adres strony ma dalej
prowadzić do obiektu — widok przeglądania przekierowuje go (301) na adres
z bieżącym slugiem, zamiast odpowiadać 404. Logika zapisu i odczytu
historii: ``bpp.stary_slug``.

DLACZEGO GFK, A NIE FK do każdego modelu: jedna tabela dla wszystkich
modeli ze slugiem; slug jest unikalny w obrębie typu obiektu, więc para
(typ, slug) jednoznacznie wskazuje obiekt.
"""

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

__all__ = ["StarySlug"]


class StarySlug(models.Model):
    """Dawny slug obiektu — adres, który przekierowuje na bieżący."""

    # db_index=False: kolumna wiodąca obu indeksów z ``Meta``.
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        verbose_name="Typ obiektu",
        db_index=False,
    )
    # Ze znakiem: jednostki ze starych wdrożeń mają ujemne pk („Błędna”).
    object_id = models.IntegerField(verbose_name="ID obiektu")
    content_object = GenericForeignKey("content_type", "object_id")

    slug = models.CharField("Dawny slug", max_length=1024)
    utworzono = models.DateTimeField("Data zmiany", auto_now_add=True)

    # Wejścia na dawny adres (przekierowania 301) — czy stare linki są
    # jeszcze używane. Zwiększane atomowo (``F() + 1``) przez
    # ``bpp.stary_slug``.
    licznik_trafien = models.PositiveIntegerField("Liczba wejść", default=0)
    ostatnie_trafienie = models.DateTimeField("Ostatnie wejście", null=True, blank=True)

    class Meta:
        verbose_name = "dawny slug"
        verbose_name_plural = "dawne slugi"
        constraints = [
            models.UniqueConstraint(
                fields=["content_type", "slug"],
                name="bpp_staryslug_unikalny_w_typie",
            ),
        ]
        indexes = [
            models.Index(
                fields=["content_type", "object_id"],
                name="bpp_staryslug_obiekt",
            ),
        ]

    def __str__(self):
        return f"{self.slug} → {self.content_type.model} {self.object_id}"
