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

Publikacje (``MODELE_PUBLIKACJI``) mają w slugu końcówkę
``-<typ>-<id>``, po której widok strony rekordu (``PracaViewBySlug``)
rozpoznaje każdy dawny adres — także taki, którego nie ma w historii
(np. sprzed jej prowadzenia albo w innej wielkości liter). Historia
publikacji służy więc przede wszystkim do liczenia wejść na dawne adresy
(:func:`zarejestruj_trafienie`) — widać w adminie, czy stare linki są
jeszcze używane.

Bieżący slug zawsze wygrywa z historią: widok najpierw szuka obiektu po
bieżącym slugu, a obiekt, który dostaje slug obecny w historii, usuwa
ten wpis z historii.

Nowy slug nie przejmuje jednak dawnego sluga INNEGO obiektu
(:class:`AutoSlugFieldZHistoria`): dawne linki prowadziłyby po cichu do
nowego obiektu. Wolny jest tylko dawny slug tego samego obiektu (powrót
do poprzedniej nazwy).
"""

from autoslug import AutoSlugField
from django.contrib.contenttypes.models import ContentType
from django.db.models import F
from django.http import Http404, HttpResponsePermanentRedirect
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

#: Publikacje: slug z denorm (``ModelZOpisemBibliograficznym.get_slug``),
#: przeliczany przez ``save()`` w kolejce denorm — receivery niżej widzą
#: zmianę tak samo jak przy zapisie w adminie.
MODELE_PUBLIKACJI = (
    ("bpp", "Wydawnictwo_Ciagle"),
    ("bpp", "Wydawnictwo_Zwarte"),
    ("bpp", "Patent"),
    ("bpp", "Praca_Doktorska"),
    ("bpp", "Praca_Habilitacyjna"),
)

#: Modele (``app_label``, ``ModelName``) z publiczną stroną pod adresem
#: ze slugiem, dla których pamiętamy dawne slugi.
MODELE_Z_HISTORIA_SLUGOW = (
    ("bpp", "Autor"),
    ("bpp", "Jednostka"),
    ("bpp", "Zrodlo"),
    ("bpp", "Uczelnia"),
    ("bpp", "Wydawca"),
    *MODELE_PUBLIKACJI,
)

_ATRYBUT_SLUGA_PRZED_ZAPISEM = "_bpp_slug_przed_zapisem"


def _sledzony(model):
    opts = model._meta.concrete_model._meta
    return (opts.app_label, opts.object_name) in MODELE_Z_HISTORIA_SLUGOW


def _typ(model):
    return ContentType.objects.get_for_model(model, for_concrete_model=True)


class _MenedzerSlugowZHistoria:
    """Menedżer dla ``autoslug.utils.generate_unique_slug``: slug jest
    zajęty przez żywy obiekt albo — gdy żaden żywy obiekt go nie ma — przez
    obiekty, które miały go kiedyś (``StarySlug``).

    ``generate_unique_slug`` woła tylko ``filter(**lookups)``, a na wyniku
    ``exclude(pk=instance.pk)`` i ``bool()``. Dzięki ``exclude`` własny dawny
    slug obiektu nie jest dla niego zajęty. Gdy slug ma żywy obiekt, historia
    się nie liczy — bieżący slug wygrywa z historią i zapis obiektu, który
    już go ma, niczego nie zmienia."""

    def __init__(self, pole):
        self.pole = pole

    def _bazowy(self):
        pole = self.pole
        if pole.manager_name is not None:
            return getattr(pole.model, pole.manager_name)
        return pole.model._default_manager

    def filter(self, **lookups):
        from bpp.models import StarySlug

        bazowy = self._bazowy()
        zywe = bazowy.filter(**lookups)
        slug = lookups.get(self.pole.name)
        if not slug or zywe.exists():
            return zywe
        historia = StarySlug.objects.filter(
            content_type=_typ(self.pole.model), slug=slug
        ).values("object_id")
        inne = {k: v for k, v in lookups.items() if k != self.pole.name}
        return bazowy.filter(pk__in=historia, **inne)


class AutoSlugFieldZHistoria(AutoSlugField):
    """``AutoSlugField``, dla którego dawne slugi innych obiektów tego
    modelu (``StarySlug``) są zajęte — nowy obiekt dostaje kolejny wariant
    (``-2``…), zamiast przejmować stare linki.

    W migracjach występuje jako zwykły ``AutoSlugField`` (``deconstruct``):
    to zachowanie przy zapisie, nie zmiana schematu. Parametr ``manager``
    nie jest obsługiwany — modele używają ``manager_name``."""

    def __init__(self, *args, **kwargs):
        if kwargs.get("manager") is not None:
            raise TypeError(
                "AutoSlugFieldZHistoria nie obsługuje parametru manager "
                "— użyj manager_name."
            )
        super().__init__(*args, **kwargs)
        self.manager = _MenedzerSlugowZHistoria(self)

    def __deepcopy__(self, memodict):
        # Django kopiuje pole klasy abstrakcyjnej do każdego modelu, który po
        # niej dziedziczy — kopia musi pytać o slugi swój model, nie klasę
        # abstrakcyjną (ta nie ma menedżerów ani tabeli).
        kopia = super().__deepcopy__(memodict)
        kopia.manager = _MenedzerSlugowZHistoria(kopia)
        return kopia

    def deconstruct(self):
        name, _path, args, kwargs = super().deconstruct()
        kwargs.pop("manager", None)
        return name, "autoslug.fields.AutoSlugField", args, kwargs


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


def _policz_trafienie(wpisy):
    """Jedno wejście na dawny adres: licznik +1 i czas ostatniego wejścia.

    Pojedynczy ``UPDATE`` z ``F() + 1`` — atomowy przy równoległych
    wejściach, bez odczytu wiersza i bez ``select_for_update``."""
    wpisy.update(
        licznik_trafien=F("licznik_trafien") + 1,
        ostatnie_trafienie=timezone.now(),
    )


def obiekt_po_starym_slugu(queryset, slug):
    """Obiekt z ``queryset``, który kiedyś miał ``slug``, albo ``None``.

    Znalezienie obiektu liczy się jako wejście na dawny adres
    (:func:`_policz_trafienie`)."""
    from bpp.models import StarySlug

    wpis = (
        StarySlug.objects.filter(content_type=_typ(queryset.model), slug=slug)
        .values_list("pk", "object_id")
        .first()
    )
    if wpis is None:
        return None
    pk_wpisu, object_id = wpis
    obiekt = queryset.filter(pk=object_id).first()
    if obiekt is not None:
        _policz_trafienie(StarySlug.objects.filter(pk=pk_wpisu))
    return obiekt


def zarejestruj_trafienie(content_type_id, object_id, slug):
    """Wejście na dawny adres rekordu publikacji (``slug`` z końcówką
    ``-<content_type_id>-<object_id>``): policz je w historii slugów.

    Wielkość liter bez znaczenia — dawne slugi publikacji miały wielkie
    litery, a link mógł zostać przepisany małymi. Szukamy w historii
    jednego obiektu (indeks ``bpp_staryslug_obiekt``), więc ``iexact`` nie
    przegląda całej tabeli. Adres, którego w historii nie ma (np. sprzed
    jej prowadzenia), nie jest liczony — przekierowanie i tak działa."""
    from bpp.models import StarySlug

    _policz_trafienie(
        StarySlug.objects.filter(
            content_type_id=content_type_id,
            object_id=object_id,
            slug__iexact=slug,
        )
    )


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


def _publikacja(model):
    opts = model._meta.concrete_model._meta
    return (opts.app_label, opts.object_name) in MODELE_PUBLIKACJI


def slug_nowej_publikacji(sender, instance, created=False, raw=False, **kwargs):
    """``post_save``: slug publikacji zaraz po jej utworzeniu.

    Slug zawiera ``pk``, którego przy ``INSERT`` (gdy denorm liczy pole
    w ``pre_save``) jeszcze nie ma — ``get_slug`` daje wtedy ``None``.
    A denorm kasuje po zapisie znacznik „przelicz slug”, bo slug zależy
    tylko od kolumny tego samego wiersza (``tytul_oryginalny``) i uchodzi
    za już policzony. Dlatego uzupełniamy go tu, jednym ``UPDATE`` (trigger
    cache przepisze go do ``bpp_rekord_mat``)."""
    if raw or not created or not _publikacja(sender):
        return
    if getattr(instance, "slug", None) or instance.pk is None:
        return
    slug = instance.get_slug()
    if slug:
        sender._base_manager.filter(pk=instance.pk).update(slug=slug)
        instance.slug = slug


def podepnij_receivery():
    from django.db.models.signals import post_delete, post_save, pre_save

    # Bez ``sender=`` — obejmuje też modele proxy śledzonych modeli;
    # filtr w ``_sledzony``.
    pre_save.connect(slug_przed_zapisem, dispatch_uid="bpp.stary_slug.pre_save")
    post_save.connect(slug_po_zapisie, dispatch_uid="bpp.stary_slug.post_save")
    post_save.connect(
        slug_nowej_publikacji, dispatch_uid="bpp.stary_slug.nowa_publikacja"
    )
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
