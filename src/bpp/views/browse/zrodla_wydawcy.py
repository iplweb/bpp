"""Strony i indeksy źródeł oraz wydawców."""

from django.db.models import Exists, Func, IntegerField, OuterRef, Subquery, Value
from django.db.models.query_utils import Q
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.generic import DetailView

from bpp.models import Rekord, Uczelnia, Wydawca, Zrodlo
from bpp.permissions import moze_wprowadzac_dane
from bpp.punkty_ewaluacji import (
    okresy_ewaluacji_strony,
    punkty_ewaluacji_wydawcy,
    punkty_ewaluacji_zrodla,
)
from bpp.rekord_usuniety import RekordUsunietyDetailMixin
from bpp.sekcje_zrodla_wydawcy import sekcje_wydawcy, sekcje_zrodla
from bpp.stary_slug import PrzekierowanieZeStaregoSlugaMixin
from bpp.views.browse.browser import PODWOJNE, Browser
from bpp.views.browse.liczby_prac import TYPY, liczby_prac_wydawcy, liczby_prac_zrodla
from bpp.views.cache_publiczny import cache_publiczny


def _zrodlo_ma_prace():
    """Warunek „źródło ma co najmniej jedną pracę” (wydawnictwo ciągłe).

    ``EXISTS`` po indeksie ``zrodlo_id`` dla każdego źródła zamiast
    ``pk IN (SELECT DISTINCT zrodlo_id FROM bpp_wydawnictwo_ciagle)``, które
    przy każdym zapytaniu przeglądało wszystkie wydawnictwa ciągłe. Źródeł
    jest o rząd wielkości mniej niż prac. Zmierzone na bazie UML (4,9 tys.
    źródeł, 67 tys. wydawnictw ciągłych): COUNT 43 → 7,5 ms, literki
    42 → 8 ms, ten sam zbiór źródeł.
    """
    from bpp.models import Wydawnictwo_Ciagle

    return Exists(Wydawnictwo_Ciagle.objects.filter(zrodlo=OuterRef("pk")))


def _liczba_prac_zrodla():
    """Podzapytanie: liczba rekordów źródła — to samo co
    ``zrodlo.rekord_set.count()``, ale jednym zapytaniem dla całej strony.
    ``COUNT(1)`` przez ``Func`` z tego samego powodu co w
    ``_liczba_prac_wydawcy``: ``Rekord`` ma klucz złożony."""
    return Subquery(
        Rekord.objects.filter(zrodlo_id=OuterRef("pk"))
        .order_by()
        .values(liczba=Func(Value(1), function="COUNT")),
        output_field=IntegerField(),
    )


@method_decorator(cache_publiczny(), name="dispatch")
class ZrodlaView(Browser):
    template_name = "browse/zrodla.html"
    model = Zrodlo
    param = "search"
    literka_field = "nazwa"
    paginate_by = 70

    def get_queryset(self):
        qry = (
            super()
            .get_queryset()
            # ``select_related`` jest konieczne: samo ``only("pbn_uid__status")``
            # nie złącza tabeli, więc szablon (``item.pbn_uid.status``)
            # dociągał rekord PBN osobnym zapytaniem dla każdej karty.
            .select_related("pbn_uid")
            .only("nazwa", "poprzednia_nazwa", "slug", "pbn_uid__status")
            # Podzapytanie skalarne (nie JOIN) — wierszy nie mnoży, więc bez
            # ``.distinct()``; zastępuje ``item.rekord_set.count`` (N+1).
            .annotate(liczba_prac=_liczba_prac_zrodla())
            .order_by("nazwa")
        )

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is not None:
            if not uczelnia.pokazuj_zrodla_bez_prac_w_przegladaniu_danych:
                qry = qry.filter(_zrodlo_ma_prace())
        return qry

    def get_context_data(self, *args, **kw):
        context = super().get_context_data(*args, **kw)

        # Calculate which letters have sources
        # Get base queryset (all sources, respecting uczelnia settings)
        base_qry = Zrodlo.objects.all()

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is not None:
            if not uczelnia.pokazuj_zrodla_bez_prac_w_przegladaniu_danych:
                base_qry = base_qry.filter(_zrodlo_ma_prace())

        context["available_letters"] = self.zapamietane_literki(base_qry)
        return context


@method_decorator(cache_publiczny(), name="dispatch")
class ZrodloView(
    PrzekierowanieZeStaregoSlugaMixin, RekordUsunietyDetailMixin, DetailView
):
    model = Zrodlo
    template_name = "browse/zrodlo.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Check if the source has any publications
        from bpp.models import Wydawnictwo_Ciagle

        context["has_publications"] = Wydawnictwo_Ciagle.objects.filter(
            zrodlo=self.object
        ).exists()
        request = getattr(self, "request", None)
        if context["has_publications"]:
            # Przycisk „Pokaż wszystkie publikacje (N)” z menu — jak u autora.
            context["liczby_prac"] = liczby_prac_zrodla(
                self.object,
                Uczelnia.objects.get_for_request(request),
                redaktor=request is not None and moze_wprowadzac_dane(request.user),
            )
            context["pola_prac"] = [("zrodlo", self.object.pk)]
            from bpp.wykresy_lat import wykresy_zrodla

            wykresy = wykresy_zrodla(self.object, request)
            if wykresy:
                context["wykresy"] = {"wykresy": wykresy}
                context["szukaj_pola"] = [("zrodlo", self.object.pk)]
                context["szukaj_tytul"] = str(self.object)
        context["okresy_ewaluacji_ramki"] = okresy_ewaluacji_strony(
            punkty_ewaluacji_zrodla, self.object
        )
        # Sekcje „Najczęściej publikujący autorzy” / „Jednostki” + chipy typów.
        context["typy"] = TYPY
        context.update(sekcje_zrodla(self.object, request))
        return context


def _liczba_prac_wydawcy():
    """Podzapytanie: liczba rekordów wydawcy razem z jego aliasami
    (bezpośrednimi — tak są wprowadzane w praktyce). ``COUNT(1)`` przez
    ``Func``, bo ``Rekord`` ma klucz złożony, a zwykły ``Count`` w podzapytaniu
    dołożyłby ``GROUP BY``.

    PK wydawcy i aliasów wybiera osobne podzapytanie, a NIE
    ``Q(wydawca=…) | Q(wydawca__alias_dla=…)``: taki OR sięga dwóch złączonych
    tabel, więc PostgreSQL nie szuka w indeksie po konkretnym wydawcy i czyta
    całość dla każdego z nich. ``global_objects`` — tak jak poprzednie
    złączenie nie odcina wydawców z kosza."""
    pk_wydawcy = OuterRef(OuterRef("pk"))
    return Subquery(
        Rekord.objects.filter(
            wydawca_id__in=Wydawca.global_objects.filter(
                Q(pk=pk_wydawcy) | Q(alias_dla_id=pk_wydawcy)
            )
            .order_by()
            .values("pk")
        )
        .order_by()
        .values(liczba=Func(Value(1), function="COUNT")),
        output_field=IntegerField(),
    )


@method_decorator(cache_publiczny(), name="dispatch")
class WydawcyView(Browser):
    """Indeks wydawców A–Z — jak indeks źródeł. Tylko wydawcy „główni”
    (aliasy wchodzą do wydawcy, któremu odpowiadają) z co najmniej jedną
    pracą w bazie."""

    template_name = "browse/wydawcy.html"
    model = Wydawca
    param = "search"
    literka_field = "nazwa"
    paginate_by = 70

    def _baza(self):
        return (
            Wydawca.objects.filter(alias_dla=None)
            .annotate(liczba_prac=_liczba_prac_wydawcy())
            .filter(liczba_prac__gt=0)
        )

    def get_queryset(self):
        qry = self._baza().only("nazwa", "slug").order_by("nazwa")
        sstr = self.get_search_string()
        if sstr:
            qry = qry.filter(nazwa__icontains=sstr)
        literka = self.get_literka()
        if literka:
            qobj = Q()
            for x in PODWOJNE.get(literka, [literka]):
                qobj |= Q(nazwa__istartswith=x)
            qry = qry.filter(qobj)
        return qry

    def get_context_data(self, *args, **kw):
        context = super().get_context_data(*args, **kw)
        context["available_letters"] = self.zapamietane_literki(self._baza())
        return context


@method_decorator(cache_publiczny(), name="dispatch")
class WydawcaView(
    PrzekierowanieZeStaregoSlugaMixin, RekordUsunietyDetailMixin, DetailView
):
    model = Wydawca
    template_name = "browse/wydawca.html"

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        # Stary adres po pk → 301 na kanoniczny adres ze slugiem. Alias nie
        # ma własnej strony — jego prace są na stronie wydawcy głównego
        # (``get_absolute_url`` wskazuje slug toplevelu).
        if "pk" in kwargs or self.object.alias_dla_id is not None:
            return redirect(self.object.get_absolute_url(), permanent=True)
        return self.render_to_response(self.get_context_data(object=self.object))

    def get_context_data(self, **kwargs):
        from bpp.podzial_wydawcy import podzial_wydawcy
        from bpp.wykresy_lat import wykresy_w_latach

        context = super().get_context_data(**kwargs)
        wydawca = self.object
        prace = wydawca.prace()
        context["liczba_prac"] = prace.count()
        context["aliasy"] = Wydawca.objects.filter(alias_dla=wydawca).order_by("nazwa")
        context["poziomy"] = wydawca.poziom_wydawcy_set.order_by("-rok")
        request = getattr(self, "request", None)
        if context["liczba_prac"]:
            # Książki i rozdziały osobno (licznik, przyciski, chipy, wykresy).
            podzial = podzial_wydawcy(prace, request)
            context["podzial"] = podzial["podzial"]
            # Przycisk „Pokaż wszystkie publikacje (N)” z menu — jak u autora;
            # książki i rozdziały są pozycjami tego menu.
            context["liczby_prac"] = liczby_prac_wydawcy(
                wydawca,
                Uczelnia.objects.get_for_request(request),
                redaktor=request is not None and moze_wprowadzac_dane(request.user),
            )
            context["pola_prac"] = [("wydawca", wydawca.pk)]
            wykresy = wykresy_w_latach(prace, request)
            if podzial["wykresy_kategorii"]:
                # „Książki/Rozdziały w latach” zastępują wspólny wykres prac.
                wykresy = podzial["wykresy_kategorii"] + [
                    w for w in wykresy if w.get("klucz") != "liczba"
                ]
            if wykresy:
                context["wykresy"] = {"wykresy": wykresy}
                context["szukaj_pola"] = [("wydawca", wydawca.pk)]
                context["szukaj_tytul"] = str(wydawca)
        # Sekcje autorów/jednostek, znaczek poziomu, chipy typów publikacji.
        context["typy"] = TYPY
        context.update(sekcje_wydawcy(wydawca, request))
        context["okresy_ewaluacji_ramki"] = okresy_ewaluacji_strony(
            punkty_ewaluacji_wydawcy, wydawca
        )
        return context
