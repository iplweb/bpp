"""Dawne slugi obiektów z publiczną stroną → przekierowanie 301.

Zapis historii: receivery ``pre_save``/``post_save`` porównują slug
w bazie przed zapisem ze slugiem po zapisie (AutoSlugField wylicza slug
dopiero w trakcie zapisu, więc nowa wartość jest znana w ``post_save``).
Obejmuje to każdą ścieżkę zmiany sluga przez ``save()`` — ``Autor.save``
(ukryte poprzednie nazwisko), ``rebuild_slugs``, admin. Zmiany hurtowe
(``QuerySet.update``) muszą wołać :func:`zapamietaj_zmiane_sluga` same
(tak robi migracja danych autorów).

Odczyt: :class:`PrzekierowanieZeStaregoSlugaMixin` dla widoków
``DetailView`` — gdy bieżący slug nie pasuje do żadnego obiektu, szuka
go w historii i przekierowuje na adres z bieżącym slugiem. Obiekt jest
szukany w ``get_queryset()`` widoku, więc przekierowanie podlega tym samym
regułom widoczności co strona pod bieżącym adresem (kosz, schowani autorzy
→ 404, bez zdradzania, że obiekt istnieje).

Bieżący slug zawsze wygrywa z historią: widok najpierw szuka obiektu po
bieżącym slugu, a obiekt, który dostaje slug obecny w historii, usuwa
ten wpis z historii.
"""

from django.contrib.contenttypes.models import ContentType
from django.http import Http404, HttpResponsePermanentRedirect
from django.urls import NoReverseMatch, reverse

#: Modele (``app_label``, ``ModelName``) z publiczną stroną pod adresem
#: ze slugiem, dla których pamiętamy dawne slugi. Publikacje mają własny
#: mechanizm (numer na końcu sluga), więc ich tu nie ma.
MODELE_Z_HISTORIA_SLUGOW = (
    ("bpp", "Autor"),
    ("bpp", "Jednostka"),
    ("bpp", "Zrodlo"),
    ("bpp", "Uczelnia"),
    ("bpp", "Wydawca"),
)

_ATRYBUT_SLUGA_PRZED_ZAPISEM = "_bpp_slug_przed_zapisem"


def _sledzony(model):
    opts = model._meta.concrete_model._meta
    return (opts.app_label, opts.object_name) in MODELE_Z_HISTORIA_SLUGOW


def _typ(model):
    return ContentType.objects.get_for_model(model, for_concrete_model=True)


def zapamietaj_zmiane_sluga(model, object_id, stary_slug, nowy_slug):
    """Zapisz, że obiekt ``model``/``object_id`` miał slug ``stary_slug``
    i teraz ma ``nowy_slug``. Nowy slug znika z historii (obiekt go
    zajmuje), więc powrót do dawnego sluga nie zostawia pętli."""
    from bpp.models import StarySlug

    if not stary_slug or stary_slug == nowy_slug:
        return
    typ = _typ(model)
    StarySlug.objects.update_or_create(
        content_type=typ, slug=stary_slug, defaults={"object_id": object_id}
    )
    if nowy_slug:
        StarySlug.objects.filter(content_type=typ, slug=nowy_slug).delete()


def zwolnij_slug(model, slug):
    """Usuń ``slug`` z historii modelu — zajął go żywy obiekt."""
    from bpp.models import StarySlug

    if slug:
        StarySlug.objects.filter(content_type=_typ(model), slug=slug).delete()


def obiekt_po_starym_slugu(queryset, slug):
    """Obiekt z ``queryset``, który kiedyś miał ``slug``, albo ``None``."""
    from bpp.models import StarySlug

    object_id = (
        StarySlug.objects.filter(content_type=_typ(queryset.model), slug=slug)
        .values_list("object_id", flat=True)
        .first()
    )
    if object_id is None:
        return None
    return queryset.filter(pk=object_id).first()


def slug_przed_zapisem(sender, instance, raw=False, update_fields=None, **kwargs):
    """``pre_save``: zapamiętaj slug z bazy, żeby ``post_save`` wykrył zmianę."""
    if not _sledzony(sender):
        return
    stary = None
    if (
        not raw
        and not instance._state.adding
        and instance.pk is not None
        and (update_fields is None or "slug" in update_fields)
    ):
        stary = (
            sender._base_manager.filter(pk=instance.pk)
            .values_list("slug", flat=True)
            .first()
        )
    setattr(instance, _ATRYBUT_SLUGA_PRZED_ZAPISEM, stary)


def slug_po_zapisie(sender, instance, created=False, raw=False, **kwargs):
    """``post_save``: zapisz dawny slug w historii, gdy się zmienił."""
    if raw or not _sledzony(sender):
        return
    stary = instance.__dict__.pop(_ATRYBUT_SLUGA_PRZED_ZAPISEM, None)
    nowy = getattr(instance, "slug", None)
    if created:
        zwolnij_slug(sender, nowy)
    elif stary and nowy and stary != nowy:
        zapamietaj_zmiane_sluga(sender, instance.pk, stary, nowy)


def usun_historie_obiektu(sender, instance, **kwargs):
    """``post_delete``: obiekt skasowany trwale — jego dawne slugi też."""
    from bpp.models import StarySlug

    if not _sledzony(sender) or instance.pk is None:
        return
    StarySlug.objects.filter(content_type=_typ(sender), object_id=instance.pk).delete()


def podepnij_receivery():
    from django.db.models.signals import post_delete, post_save, pre_save

    # Bez ``sender=`` — obejmuje też modele proxy śledzonych modeli;
    # filtr w ``_sledzony``.
    pre_save.connect(slug_przed_zapisem, dispatch_uid="bpp.stary_slug.pre_save")
    post_save.connect(slug_po_zapisie, dispatch_uid="bpp.stary_slug.post_save")
    post_delete.connect(
        usun_historie_obiektu, dispatch_uid="bpp.stary_slug.post_delete"
    )


class _PrzekierujNaBiezacySlug(Exception):
    def __init__(self, url):
        super().__init__(url)
        self.url = url


class PrzekierowanieZeStaregoSlugaMixin:
    """``DetailView`` po slugu: dawny slug obiektu → 301 na bieżący adres.

    Musi stać w MRO PRZED ``RekordUsunietyDetailMixin`` — obiekt w koszu
    o tym samym (bieżącym) slugu dostaje 410, a dopiero brak obiektu
    sprawdza historię slugów."""

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        except _PrzekierujNaBiezacySlug as e:
            return HttpResponsePermanentRedirect(e.url)

    def get_object(self, queryset=None):
        try:
            return super().get_object(queryset)
        except Http404:
            slug = self.kwargs.get(self.slug_url_kwarg)
            if slug is None:
                raise
            if queryset is None:
                queryset = self.get_queryset()
            obiekt = obiekt_po_starym_slugu(queryset, slug)
            if obiekt is None:
                raise
            raise _PrzekierujNaBiezacySlug(
                self.url_dla_biezacego_sluga(obiekt)
            ) from None

    def url_dla_biezacego_sluga(self, obiekt):
        """Ten sam widok (np. z ``article_slug``), slug podmieniony."""
        url = None
        dopasowanie = getattr(self.request, "resolver_match", None)
        if dopasowanie is not None:
            try:
                url = reverse(
                    dopasowanie.view_name,
                    kwargs={**self.kwargs, self.slug_url_kwarg: obiekt.slug},
                )
            except NoReverseMatch:
                url = None
        if url is None:
            url = obiekt.get_absolute_url()
        if query := self.request.META.get("QUERY_STRING"):
            url = f"{url}?{query}"
        return url
