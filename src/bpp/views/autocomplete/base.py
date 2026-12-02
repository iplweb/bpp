"""Base mixins and classes for autocomplete views."""

import logging

from django import http
from django.contrib.postgres.search import TrigramSimilarity
from django.db import IntegrityError, transaction
from django.db.models.query_utils import Q

logger = logging.getLogger(__name__)


class JednostkaMixin:
    """Mixin for formatting Jednostka results."""

    def get_result_label(self, result):
        if result is not None:
            return str(result)


class NazwaMixin:
    """Mixin for filtering by nazwa field using icontains."""

    def get_queryset(self):
        qs = self.qset
        if self.q:
            self.q = self.q.strip()
            qs = qs.filter(nazwa__icontains=self.q)
        return qs


class NazwaTrigramMixin:
    """Mixin for filtering by nazwa field using trigram similarity."""

    MIN_TRIGRAM_MATCH = 0.05

    def get_queryset(self):
        qs = self.qset
        if self.q:
            self.q = self.q.strip()
            qs = (
                qs.annotate(similarity=TrigramSimilarity("nazwa", self.q))
                .filter(similarity__gte=self.MIN_TRIGRAM_MATCH)
                .order_by("-similarity")[:10]
            )
        return qs


class NazwaLubSkrotMixin:
    """Mixin for filtering by nazwa OR skrot fields using icontains."""

    def get_queryset(self):
        qs = self.qset
        if self.q:
            qs = qs.filter(Q(nazwa__icontains=self.q) | Q(skrot__icontains=self.q))
        return qs


def autocomplete_create_error(msg):
    """Create an error pseudo-object for autocomplete results."""

    class Error:
        pk = -1

        def __str__(self):
            return msg

    return Error()


def naruszony_unikat(exc):
    """Nazwa constraintu, który zgłosił ``IntegrityError`` (albo ``None``)."""
    diag = getattr(exc.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None)


def utworz_lub_istniejacy(model, nazwa, unikaty, **pola):
    """„Utwórz «…»” dla słownika: drugie żądanie z tą samą nazwą (podwójne
    kliknięcie, druga osoba w tej samej chwili) oddaje istniejący rekord.

    Tłumaczone są tylko ``unikaty`` (nazwy constraintów); każdy inny
    ``IntegrityError`` leci dalej."""
    try:
        with transaction.atomic():
            return model.objects.create(nazwa=nazwa, **pola)
    except IntegrityError as e:
        if naruszony_unikat(e) not in unikaty:
            raise
        logger.info("%s %r już istnieje: %s", model.__name__, nazwa, e)

    istniejacy = model.objects.filter(nazwa=nazwa).order_by("pk").first()
    if istniejacy is not None:
        return istniejacy
    if model.global_objects.filter(nazwa=nazwa).exists():
        return http.JsonResponse(
            {
                "error": "Rekord o tej nazwie jest w koszu. Przywróć go w module "
                "redagowania zamiast tworzyć nowy."
            }
        )
    return http.JsonResponse(
        {
            "error": "Rekord o bardzo podobnej nazwie został właśnie dodany. "
            "Wyszukaj ponownie i wybierz go z listy albo utwórz nowy jeszcze raz."
        }
    )
