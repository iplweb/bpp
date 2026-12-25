"""Strona jednostki oraz indeksy jednostek i wydziałów."""

from django.db.models import Count
from django.http import Http404
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.generic import DetailView

from bpp.models import Jednostka, Uczelnia
from bpp.nazwy import lemat
from bpp.permissions import moze_wprowadzac_dane
from bpp.stary_slug import PrzekierowanieZeStaregoSlugaMixin, obiekt_po_starym_slugu
from bpp.util.uczelnia_scope import scope_jednostki_do_uczelni
from bpp.views.browse.browser import Browser
from bpp.views.browse.liczby_prac import TYPY, liczby_prac_jednostki
from bpp.views.cache_publiczny import cache_publiczny


def browse_wydzial_redirect(request, slug):
    """Legacy URL (`/wydzial/<slug>/`) -- trwałe (301) przekierowanie na
    `/jednostka/<slug>/`.

    Faza C (#438): model ``Wydzial`` usunięty. „Wydział" to jednostka
    top-level (``parent IS NULL``) o tym samym slugu -- mapowanie 1:1
    zachowane od Fazy B, gdy węzły-lustra dostały slug dawnego wydziału.
    Stary URL musi dalej działać (linki zewnętrzne, wyszukiwarki, zakładki),
    więc kierujemy go wprost na jednostkę o tym slugu. Brak takiej jednostki
    → 404 (martwy link degraduje się czytelnie, nie robi 500).
    """
    jednostka = Jednostka.objects.filter(slug=slug).first()
    if jednostka is None:
        # Dawny slug jednostki (zmieniony później) — prosto na bieżący adres.
        jednostka = obiekt_po_starym_slugu(Jednostka.objects.all(), slug)
    if jednostka is None:
        raise Http404
    return redirect("bpp:browse_jednostka", slug=jednostka.slug, permanent=True)


def najblizsza_widoczna_nadrzedna(jednostka):
    """Najbliższa widoczna (``widoczna=True``) jednostka nadrzędna tej samej
    uczelni albo ``None``.

    Idzie po ``parent`` w górę, nie po ``lft``/``rght`` MPTT (te bywają
    nieaktualne — por. ``Jednostka._poddrzewo_jednostki``); zbiór odwiedzonych
    chroni przed pętlą w zepsutym drzewie."""
    odwiedzone = {jednostka.pk}
    biezaca = jednostka.parent
    while biezaca is not None and biezaca.pk not in odwiedzone:
        if biezaca.widoczna and biezaca.uczelnia_id == jednostka.uczelnia_id:
            return biezaca
        odwiedzone.add(biezaca.pk)
        biezaca = biezaca.parent
    return None


@method_decorator(cache_publiczny(), name="dispatch")
class JednostkaView(PrzekierowanieZeStaregoSlugaMixin, DetailView):
    template_name = "browse/jednostka.html"
    model = Jednostka

    #: Listy podjednostek policzone w ``get()`` dla stylu strukturalnego —
    #: szablon dostaje je przez kontekst, zamiast wołać metody modelu (i tak
    #: potrzebne są tu na decyzję o przekierowaniu).
    podjednostki = None

    #: Czy oglądający jest redaktorem — widzi jednostki ukryte
    #: (``widoczna=False``) i ich strony. Ustawiane w ``get()``.
    redaktor = False

    def get_queryset(self):
        # Multi-hosted: jednostka innej uczelni niż ta z domeny → 404 (także
        # przy wejściu po dawnym slugu — mixin szuka w tym querysecie).
        return scope_jednostki_do_uczelni(
            super().get_queryset(), Uczelnia.objects.get_for_request(self.request)
        )

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        self.redaktor = moze_wprowadzac_dane(request.user)

        if not self.object.widoczna and not self.redaktor:
            # Jednostek się nie kasuje, tylko ukrywa — stare linki nadal tu
            # prowadzą. Zamiast strony ukrytej jednostki: najbliższa widoczna
            # jednostka nadrzędna, a gdy jej nie ma — lista jednostek.
            # Przekierowanie tymczasowe: jednostkę można znów odsłonić.
            nadrzedna = najblizsza_widoczna_nadrzedna(self.object)
            if nadrzedna is not None:
                return redirect("bpp:browse_jednostka", slug=nadrzedna.slug)
            return redirect("bpp:browse_jednostki")

        rodzaj = self.object.rodzaj
        if rodzaj is not None and rodzaj.pokazuj_strukture_podjednostek:
            # Styl strukturalny (dawna strona wydziału): jeżeli węzeł ma
            # dokładnie jedną podjednostkę (aktualną, koło naukowe lub
            # historyczną), przeskocz od razu na jej stronę -- tak jak robił
            # to dawny ``WydzialView``.
            aktualne = list(self.object.aktualne_podjednostki())
            kola = list(self._tylko_widoczne(self.object.kola_naukowe()))
            historyczne = list(
                self._tylko_widoczne(self.object.historyczne_podjednostki())
            )

            wszystkie = aktualne + kola + historyczne

            if len(wszystkie) == 1:
                return redirect("bpp:browse_jednostka", slug=wszystkie[0].slug)

            self.podjednostki = {
                "aktualne_podjednostki": aktualne,
                "kola_naukowe": kola,
                "historyczne_podjednostki": historyczne,
            }

        # Szablon woła zarówno pracownicy(), jak i wspolpracowali() — obie te
        # metody potrzebują tego samego zbioru PK aktualnych autorów.
        self.object.prefetch_aktualnych_autorow()

        context = self.get_context_data(object=self.object)
        return self.render_to_response(context)

    def _tylko_widoczne(self, qs):
        """Jednostki ukryte (``widoczna=False``) tylko dla redaktora."""
        if self.redaktor:
            return qs
        return qs.filter(widoczna=True)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(typy=TYPY, **(self.podjednostki or {}), **kwargs)
        jednostka = self.object
        # Karty „Wchodzi w skład” / „Jednostki podrzędne”: bez jednostek
        # ukrytych dla nie-redaktora (nadrzędna ukryta → najbliższa widoczna).
        if self.redaktor:
            ctx["jednostka_nadrzedna"] = jednostka.parent
        else:
            ctx["jednostka_nadrzedna"] = najblizsza_widoczna_nadrzedna(jednostka)
        # Wydział ukryty: nazwę i skrót (okruszki, tytuł) widzi tylko redaktor.
        ctx["nazwa_na_stronie"] = self._nazwa_na_stronie()
        wydzial = jednostka.wydzial
        if wydzial is not None and not (wydzial.widoczna or self.redaktor):
            wydzial = None
        ctx["wydzial_w_okruszkach"] = wydzial
        # Queryset, nie lista — liczony dopiero, gdy szablon go użyje (styl
        # strukturalny tej karty nie pokazuje).
        ctx["jednostki_podrzedne"] = self._tylko_widoczne(jednostka.children.all())
        ctx.update(self._przycisk_prac())
        if self.podjednostki is None:
            # Wykresy w latach tylko w zwykłym widoku jednostki — styl
            # strukturalny (wydział) nie pokazuje własnych prac.
            ctx.update(self._wykresy())
        return ctx

    def _nazwa_na_stronie(self):
        return str(self.object) if self.redaktor else self.object.nazwa_publiczna

    def _przycisk_prac(self):
        """Dane przycisku „Pokaż wszystkie publikacje” i jego menu (lata,
        typy, charaktery): liczby prac oraz ukryte pola zawężające wyniki do
        jednostki — te same, których używa główny przycisk w szablonie."""
        jednostka = self.object
        request = getattr(self, "request", None)
        uczelnia = Uczelnia.objects.get_for_request(request)
        pks = list(
            jednostka.get_descendants(include_self=True).values_list("pk", flat=True)
        )
        pola = [("jednostka", pk) for pk in pks]
        # Korzeń z poddrzewem (styl wydziału): krótki filtr poddrzewa, jak
        # w głównym przycisku (por. komentarz w szablonie).
        pola_struktura = pola
        if not jednostka.parent_id and len(pks) > 1:
            if uczelnia is not None and uczelnia.uzywaj_wydzialow:
                pola_struktura = [("wydzial", jednostka.pk)]
            else:
                pola_struktura = [("jednostka_nadrzedna", jednostka.pk)]
        return {
            "liczby_prac": liczby_prac_jednostki(
                pks,
                uczelnia,
                redaktor=request is not None and moze_wprowadzac_dane(request.user),
            ),
            "pola_prac": pola,
            "pola_prac_struktura": pola_struktura,
        }

    def _wykresy(self):
        from bpp.models import Rekord
        from bpp.wykresy_lat import wykresy_w_latach

        jednostka = self.object
        wykresy = wykresy_w_latach(
            Rekord.objects.prace_jednostki(jednostka), getattr(self, "request", None)
        )
        if not wykresy:
            return {}
        # Klik w rok = te same filtry co formularz „Wyszukaj publikacje”
        # (jednostka + potomkowie) plus ten rok.
        pks = jednostka.get_descendants(include_self=True).values_list("pk", flat=True)
        return {
            "wykresy": {"wykresy": wykresy},
            "szukaj_pola": [("jednostka", pk) for pk in pks],
            "szukaj_tytul": self._nazwa_na_stronie(),
        }


@method_decorator(cache_publiczny(), name="dispatch")
class JednostkiView(Browser):
    template_name = "browse/jednostki.html"
    model = Jednostka
    param = "search"
    literka_field = "nazwa"
    paginate_by = 150
    browse_url_name = "bpp:browse_jednostki"

    def tylko_jednostki_nadrzedne(self, uczelnia):
        return bool(uczelnia and uczelnia.pokazuj_tylko_jednostki_nadrzedne)

    def get_paginate_by(self, queryset):
        uczelnia = Uczelnia.objects.get_for_request(getattr(self, "request", None))
        if uczelnia is None:
            return self.paginate_by
        return uczelnia.ilosc_jednostek_na_strone

    def get_queryset(self):
        ordering = None

        qry = super().get_queryset().filter(widoczna=True)

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        qry = scope_jednostki_do_uczelni(qry, uczelnia)
        if uczelnia:
            if uczelnia.sortuj_jednostki_alfabetycznie:
                ordering = ("nazwa",)

        if self.tylko_jednostki_nadrzedne(uczelnia):
            qry = qry.filter(parent=None)

        # ``liczba_autorow`` liczona JEDNYM agregatem, a nie per wiersz w
        # szablonie. Wcześniej `browse/jednostki.html` wołał
        # ``item.aktualna_jednostka.count`` — relacja ODWROTNA (Autor →
        # Jednostka), więc każde użycie to osobny ``COUNT(*)``, a szablon
        # używał go 3–4 razy na wiersz. Przy 150 jednostkach na stronę dawało
        # to ~514 zapytań na jedno wejście na indeks jednostek (zmierzone na
        # bazie produkcyjnej: 514 → 3 zapytania, 137 ms → 20 ms).
        #
        # Ani cacheops, ani fetch modes z Django 6.1 tego NIE łapały:
        # queryset dotyczy ``bpp.autor``, którego nie ma w regułach
        # ``CACHEOPS``, a ``FETCH_PEERS`` obsługuje leniwe FK i pola
        # odroczone — nie ``RelatedManager.count()``.
        #
        # Adnotacja jest tu bezpieczna (nie zawyża liczb przez zdublowane
        # wiersze), bo — jak dokumentuje komentarz w ``Browser.get_queryset``
        # — żadna ścieżka filtrowania ``JednostkiView`` nie mnoży wierszy:
        # filtr literki to ``istartswith`` na własnej kolumnie, fulltext dla
        # ``Jednostka`` to predykat na jednokolumnowym tsvectorze bez JOIN-a,
        # a ``scope_jednostki_do_uczelni`` porównuje skalarny FK.
        ret = (
            qry.only("nazwa", "nazwa_en", "slug", "wydzial")
            .select_related("wydzial")
            .annotate(liczba_autorow=Count("aktualna_jednostka"))
        )

        if ordering:
            ret = ret.order_by(*ordering)

        return ret

    def get_context_data(self, *args, **kw):
        context = super().get_context_data(*args, **kw)

        # Calculate which letters have units
        # Get base queryset (all visible units, respecting uczelnia settings)
        base_qry = Jednostka.objects.filter(widoczna=True)

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        base_qry = scope_jednostki_do_uczelni(base_qry, uczelnia)
        if self.tylko_jednostki_nadrzedne(uczelnia):
            base_qry = base_qry.filter(parent=None)

        context["available_letters"] = self.zapamietane_literki(base_qry)
        context["browse_url_name"] = self.browse_url_name
        return context


# ``dispatch`` z cache'em publicznym dziedziczy po ``JednostkiView`` (klucz
# cache'a zawiera ścieżkę żądania, więc indeksy się nie mieszają).
class WydzialyView(JednostkiView):
    """Indeks wydziałów — widoczne jednostki najwyższego poziomu
    (``parent=None``) uczelni bieżącego hosta. Cel kafla „Wydziały” na
    stronie głównej (opcja ``Uczelnia.kafel_wydzialy_zamiast_jednostek``,
    FD#391). Ten sam szablon co indeks jednostek, tylko z nazwą wydziału
    (lemat ``WYDZIAL``) w nagłówkach i z własnymi adresami literek."""

    browse_url_name = "bpp:browse_wydzialy"

    def tylko_jednostki_nadrzedne(self, uczelnia):
        return True

    def get_context_data(self, *args, **kw):
        context = super().get_context_data(*args, **kw)
        # Osobna zmienna, NIE nadpisanie ``nazwa_jednostki`` z context
        # processora — tę czyta też menu „przeglądaj” (top_bar.html), którego
        # pozycja „jednostki” ma zostać „jednostkami” także na tej stronie.
        context["nazwa_indeksu"] = lemat("WYDZIAL")
        return context
