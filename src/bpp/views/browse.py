import hashlib
import json
import logging
import re
from functools import partial

from cacheops import cached
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import (
    Count,
    Exists,
    Func,
    IntegerField,
    OuterRef,
    Subquery,
    Value,
)
from django.db.models.functions import Substr
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.utils.http import (
    content_disposition_header,
    url_has_allowed_host_and_scheme,
)
from django.utils.translation import get_language, gettext_lazy
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse

from django.db.models.query_utils import Q
from django.http import (
    Http404,
    HttpResponseForbidden,
    HttpResponsePermanentRedirect,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import DetailView, ListView, RedirectView, TemplateView
from multiseek.logic import AND, OR, get_ordering_key_name
from multiseek.util import make_field
from multiseek.views import MULTISEEK_SESSION_KEY, MULTISEEK_SESSION_KEY_REMOVED
from siteblog.models import Article

from bpp.cache_strony_glownej import (
    generacja_strony_glownej,
    uniewaznij_strone_glowna,
)
from bpp.liczniki_strony_glownej import liczniki_do_szablonu, policz_liczniki
from bpp.models import (
    Autor,
    Jednostka,
    Rekord,
    Uczelnia,
    Wydawca,
    Wydawnictwo_Ciagle_Streszczenie,
    Zrodlo,
)
from bpp.models.autor import widoczni_w_indeksie_autorow
from bpp.models.fields import OpcjaWyswietlaniaField
from bpp.models.util import prefetch_dane_strony_rekordu
from bpp.multiseek_registry import (
    CharakterFormalnyQueryObject,
    CharakterOgolnyQueryObject,
    JednostkaNadrzednaQueryObject,
    JednostkaQueryObject,
    NazwiskoIImieQueryObject,
    RodzajWydawnictwaQueryObject,
    RokQueryObject,
    TypRekorduObject,
    WydawcaQueryObject,
    WydzialQueryObject,
    ZakresLatQueryObject,
    ZrodloQueryObject,
    registry,
)
from bpp.multiseek_registry.fields.constants import UNION_NONE
from bpp.nazwy import lemat
from bpp.permissions import moze_wprowadzac_dane
from bpp.punkty_ewaluacji import (
    okresy_ewaluacji_strony,
    punkty_ewaluacji_wydawcy,
    punkty_ewaluacji_zrodla,
)
from bpp.rekord_usuniety import (
    RekordUsunietyDetailMixin,
    kosz_modelu,
    rzuc_jesli_obiekt_w_koszu,
    rzuc_jesli_publikacja_w_koszu_po_slugu,
)
from bpp.sekcje_zrodla_wydawcy import sekcje_wydawcy, sekcje_zrodla
from bpp.stary_slug import (
    PrzekierowanieZeStaregoSlugaMixin,
    obiekt_po_starym_slugu,
    zarejestruj_trafienie,
)
from bpp.util import sanitize_multiseek_title
from bpp.util.uczelnia_scope import (
    scope_jednostki_do_uczelni,
    scope_rekord_do_uczelni,
    tylko_jedna_uczelnia,
)
from bpp.util.ukryte_statusy import (
    ukryte_statusy_dla,
    widoczni_autorzy,
    wyklucz_ukryte_statusy,
)
from bpp.views.cache_publiczny import (
    DOMYSLNY_TTL,
    _generacja,
    cache_publiczny,
    uniewaznij_cache_publiczny,
)
from django_bpp.csp import NAGLOWEK_DODATKOW

logger = logging.getLogger(__name__)

PUBLIKACJE = "publikacje"
STRESZCZENIA = "streszczenia"
INNE = "inne"
TYPY = [PUBLIKACJE, STRESZCZENIA, INNE]
#: Etykiety typów w menu „Według typu” (wartość ``typ`` idzie do wyszukiwarki
#: po polsku, FD 669).
ETYKIETY_TYPOW = {
    PUBLIKACJE: gettext_lazy("publikacje"),
    STRESZCZENIA: gettext_lazy("streszczenia"),
    INNE: gettext_lazy("inne"),
}


def invalidate_uczelnia_cache_on_article_change(sender, instance, **kwargs):
    """Unieważnij stronę główną po zapisie LUB usunięciu artykułu.

    Podpięte w ``bpp.apps.BppConfig.ready`` pod ``post_save`` i
    ``post_delete`` modelu ``siteblog.Article`` (siteblog to ogólny pakiet,
    nie zna cache'a BPP, więc receiver mieszka tutaj).

    Bez względu na status: zdjęcie artykułu z publikacji (opublikowany →
    szkic) też zmienia stronę główną, a w ``post_save`` nie znamy już
    poprzedniego statusu. Zbędny bump przy zapisie szkicu kosztuje
    najwyżej jedno przeliczenie strony.

    Kasujemy oba cache'e: kontekst strony głównej (cacheops,
    ``get_uczelnia_context_data``) i gotowe strony HTML dla anonimów
    (``cache_publiczny`` — strona główna i ``browse_uczelnia``).
    """
    uniewaznij_strone_glowna()
    uniewaznij_cache_publiczny(sender=sender)


def artykuly_na_stronie(uczelnia):
    """Artykuły (dowolny status) przypisane do Site uczelni lub do wszystkich."""
    site_id = uczelnia.site_id
    return Article.objects.filter(Q(sites=site_id) | Q(sites__isnull=True)).distinct()


def artykuly_publiczne(uczelnia, jezyk=None):
    """Artykuły widoczne dla odwiedzających: opublikowane, z datą <= teraz,
    pokazywane w języku strony (``jezyk``, domyślnie bieżący).

    FD 669: artykuł bez tłumaczenia na język strony jest widoczny tylko,
    gdy ma zaznaczone „Pokazuj w innych językach, gdy brak tłumaczenia”.
    """
    return (
        artykuly_na_stronie(uczelnia)
        .filter(status=Article.STATUS.published, published_on__lte=timezone.now())
        .visible_in_language(jezyk or get_language())
        .prefetch_related("translations")
    )


def moze_podgladac_artykuly(user):
    """Redaktor (uprawnienie do edycji artykułów) widzi też szkice."""
    return user.is_authenticated and user.has_perm("siteblog.change_article")


# ``extra`` = generacja: unieważnianie przez ``uniewaznij_strone_glowna``,
# NIE przez ``.invalidate()`` (patrz docstring ``bpp.cache_strony_glownej``).
@cached(timeout=60 * 60, extra=generacja_strony_glownej)  # Cache for 1 hour
def get_uczelnia_context_data(uczelnia, article_slug=None, jezyk=None):
    """Shared function to get context data for uczelnia view.

    ``jezyk`` wchodzi do klucza cache'a: lista aktualności zależy od języka
    strony (FD 669).
    """
    context = {"object": uczelnia, "uczelnia": uczelnia}

    # Multi-host: filtruj artykuły po Site bieżącej uczelni. siteblog.Article
    # ma M2M `sites`; pusty M2M = artykuł widoczny wszędzie (zgodnie z
    # help_textem w siteblog). on_site (CurrentSiteManager) jest strict —
    # wymusza Site_id i wyklucza puste M2M — więc używamy własnego Q.
    # Treść cache'owana wspólnie dla wszystkich (także anonimów), więc tylko
    # artykuły opublikowane — również w widoku szczegółu: szkic lub artykuł
    # z datą publikacji w przyszłości daje 404, nawet gdy ktoś zna slug.
    # Podgląd dla redaktora idzie obok cache'a (``UczelniaView``).
    visible_articles = artykuly_publiczne(uczelnia, jezyk)

    if article_slug:
        # Slug artykułu albo jego tłumaczenia (FD 669).
        artykul = visible_articles.with_slug(article_slug).first()
        if artykul is None:
            raise Http404
        context["article"] = artykul
    else:
        context["news"] = visible_articles[:5]

        # Multi-host: zawężamy do rekordów uczelni oglądającej przez
        # scope_rekord_do_uczelni. W single-host (jedna uczelnia) helper daje
        # no-op — rekordy bez wpisanego autorstwa pozostają liczone i widoczne,
        # parytet z zachowaniem sprzed multi-hosted (patrz test_single_host_parity).
        # BEZ ``.distinct()`` na tym poziomie: ``SELECT DISTINCT`` po
        # bpp_rekord_mat porównuje 49 kolumn (w tym tsvector ``search_index``
        # i duże ``opis_bibliograficzny_cache``), więc Postgres musi
        # zmaterializować i posortować CAŁĄ tabelę zanim zadziała LIMIT 12 —
        # indeks (ostatnio_zmieniony) idzie do kosza. Duplikatów i tak nie
        # ma: ``scope_rekord_do_uczelni`` w multi-host filtruje podzapytaniem
        # po ``pk``, które nie mnoży wierszy (dawniej JOIN + DISTINCT — ten
        # sam koszt, tylko tylnymi drzwiami).
        # Treść cache'owana wspólnie dla wszystkich (bez requestu) — statusy
        # ukryte w kanale "podglad" wykluczamy bezwarunkowo.
        widoczne_rekordy = wyklucz_ukryte_statusy(
            Rekord.objects.all(), None, uczelnia=uczelnia
        )
        context["recently_updated"] = scope_rekord_do_uczelni(
            widoczne_rekordy, uczelnia
        ).order_by("-ostatnio_zmieniony")[:12]

        recent_abstracts = Wydawnictwo_Ciagle_Streszczenie.objects.exclude(
            streszczenie__isnull=True
        ).exclude(streszczenie__exact="")
        recent_abstracts = wyklucz_ukryte_statusy(
            recent_abstracts,
            None,
            uczelnia=uczelnia,
            lookup="rekord__status_korekty_id",
        )
        # Ten sam guard co scope_rekord_do_uczelni, ale na querysecie Streszczeń
        # (helper przyjmuje qs Rekordów). Single-host / brak uczelni => bez filtra.
        # ``.distinct()`` TYLKO w tej gałęzi: ``rekord__autorzy_set__…`` to
        # JOIN po relacji wielowartościowej (rekord z N autorstwami tej samej
        # uczelni dałby N kopii streszczenia). W single-install filtru nie ma,
        # więc nie ma czego deduplikować.
        #
        # ``rekord__deleted_at__isnull=True``: ten JOIN idzie po
        # SUROWEJ tabeli ``bpp_wydawnictwo_ciagle_autor`` (manager soft-delete
        # nie jest pytany przy lookupie przez relację), więc bez predykatu
        # skasowane autorstwo nadal atrybuowałoby streszczenie do uczelni —
        # czyli publikowałoby je na cudzym hoście.
        if uczelnia is not None and not tylko_jedna_uczelnia():
            recent_abstracts = recent_abstracts.filter(
                rekord__autorzy_set__jednostka__uczelnia=uczelnia,
                rekord__deleted_at__isnull=True,
            ).distinct()
        context["recent_abstracts"] = recent_abstracts.order_by(
            "-rekord__ostatnio_zmieniony"
        )[:5]

        # Bez ``.distinct()`` COUNT może pójść index-only scanem zamiast
        # hashować 49 kolumn na wiersz; dedup — jak wyżej — jest w helperze.
        rekordy_uczelni = scope_rekord_do_uczelni(widoczne_rekordy, uczelnia)
        context["total_rekord_count"] = rekordy_uczelni.count()
        # FD#635: same liczby liczników — None, gdy uczelnia nic nie
        # wybrała (wtedy bez żadnych dodatkowych zapytań). Teksty w języku
        # strony składa ``UczelniaView`` już po cache'u.
        context["liczniki_policzone"] = policz_liczniki(uczelnia, rekordy_uczelni)
        context["current_year"] = timezone.now().date().year

    return context


def conditional(**kwargs):
    """A wrapper around :func:`django.views.decorators.http.condition` that
    works for methods (i.e. class-based views).
    """
    from django.utils.decorators import method_decorator
    from django.views.decorators.http import condition

    return method_decorator(condition(**kwargs))


@method_decorator(cache_publiczny(), name="dispatch")
class UczelniaView(
    PrzekierowanieZeStaregoSlugaMixin, RekordUsunietyDetailMixin, DetailView
):
    model = Uczelnia
    template_name = "browse/uczelnia.html"

    def get(self, request, *args, **kwargs):
        # FD 669: artykuł ma osobny slug w każdym języku. Adres innej wersji
        # językowej niż wyświetlana → przekierowanie na slug w języku strony.
        article_slug = kwargs.get("article_slug")
        if article_slug:
            self.object = self.get_object()
            artykul = (
                artykuly_na_stronie(self.object)
                .with_slug(article_slug)
                .prefetch_related("translations")
                .first()
            )
            if artykul is not None and artykul.local_slug != article_slug:
                return redirect(
                    "bpp:browse_artykul",
                    slug=self.object.slug,
                    article_slug=artykul.local_slug,
                )
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        article_slug = self.kwargs.get("article_slug")
        if article_slug and moze_podgladac_artykuly(self.request.user):
            # Podgląd redaktora z pominięciem cache'a kontekstu (współdzielony
            # z anonimami). ``cache_publiczny`` i tak omija zalogowanych.
            article = artykuly_na_stronie(self.object).with_slug(article_slug).first()
            if article is None:
                raise Http404
            context = {
                "object": self.object,
                "uczelnia": self.object,
                "article": article,
                "article_podglad": not artykuly_publiczne(self.object)
                .filter(pk=article.pk)
                .exists(),
            }
        else:
            context = get_uczelnia_context_data(
                self.object, article_slug, jezyk=get_language()
            )
        context["liczniki"] = liczniki_do_szablonu(context.get("liczniki_policzone"))
        context["show_zglos_button"] = self.object.sprawdz_uprawnienie(
            "formularz_zglaszania_publikacji", self.request
        )
        context["show_zglos_osiagniecie_button"] = self.object.sprawdz_uprawnienie(
            "formularz_zglaszania_osiagniec_artystycznych",
            self.request,
            "ignoruj_grupe",
        )
        context.update(kwargs)
        return super().get_context_data(**context)


def przekieruj_do_artykulu(request, slug):
    """Adres ``siteblog:article-detail`` → artykuł na stronie uczelni.

    ``Article.get_absolute_url()`` z django-site-blog reversuje
    ``siteblog:article-detail`` (np. „Pokaż na stronie” w module
    redagowania), a BPP pokazuje artykuły na stronie uczelni
    (``bpp:browse_artykul``). Najpierw uczelnia bieżącego hosta; gdy
    artykuł nie jest na niej widoczny — pierwsza uczelnia, na której jest.
    Brak opublikowanego artykułu albo uczelni, która go pokazuje → 404.
    """
    article = (
        Article.objects.with_slug(slug)
        .filter(status=Article.STATUS.published)
        .prefetch_related("translations")
        .first()
    )
    if article is None:
        raise Http404("Nie znaleziono artykułu.")

    kandydaci = [Uczelnia.objects.get_for_request(request)]
    kandydaci.extend(Uczelnia.objects.order_by("pk"))
    for uczelnia in kandydaci:
        if (
            uczelnia is not None
            and artykuly_na_stronie(uczelnia).filter(pk=article.pk).exists()
        ):
            return redirect(
                "bpp:browse_artykul",
                slug=uczelnia.slug,
                article_slug=article.local_slug,
            )
    raise Http404("Artykuł nie jest widoczny na stronie żadnej uczelni.")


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
        # Queryset, nie lista — liczony dopiero, gdy szablon go użyje (styl
        # strukturalny tej karty nie pokazuje).
        ctx["jednostki_podrzedne"] = self._tylko_widoczne(jednostka.children.all())
        ctx.update(self._przycisk_prac())
        if self.podjednostki is None:
            # Wykresy w latach tylko w zwykłym widoku jednostki — styl
            # strukturalny (wydział) nie pokazuje własnych prac.
            ctx.update(self._wykresy())
        return ctx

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
            "szukaj_tytul": str(jednostka),
        }


#: Ile najliczniejszych charakterów formalnych pokazuje menu przycisku
#: „Pokaż wszystkie prace” na stronie autora.
LICZBA_CHARAKTEROW_W_MENU = 5


def _bez_ukrytych_w_wyszukiwarce(qs, uczelnia, redaktor):
    """``qs`` bez statusów ukrytych w multiwyszukiwarce — dla wszystkich poza
    redaktorami, jak w ``MyMultiseekResults.get_queryset``."""
    if redaktor or uczelnia is None:
        return qs
    # ``list()`` — stałe zamiast podzapytania: przy podzapytaniu planista
    # nie zna liczby wykluczanych statusów, zawyża szacunek wierszy i czyta
    # całą ``bpp_rekord_mat`` zamiast prac autora/jednostki. Zmierzone na
    # bazie UML (jednostka z 3,2 tys. prac): 117 → 25 ms.
    return qs.exclude(
        status_korekty_id__in=list(uczelnia.ukryte_statusy("multiwyszukiwarka"))
    )


def _liczby_prac(qs, uczelnia=None, redaktor=False):
    """Liczby prac ze zbioru ``qs`` (``Rekord`` bez duplikatów z joinów) do
    przycisku „Pokaż wszystkie prace (N)” i jego menu: zakresy lat, typy
    i najliczniejsze charaktery formalne.

    Ten sam zbiór co wyniki multiseek po kliknięciu — dla nie-redaktora bez
    statusów ukrytych w multiwyszukiwarce (por.
    ``MyMultiseekResults.get_queryset``).

    Zakresy lat (i ich kolejność) bierzemy z ``OkresEwaluacji`` — to TYLKO
    źródło zakresów: pozycje dostaje każdy zbiór z pracami w danych latach,
    bez żadnych warunków ewaluacyjnych (N, dyscypliny itp.), a UI nie używa
    słownictwa ewaluacyjnego. Zakresy — jedno małe zapytanie; liczby —
    JEDNO zapytanie agregujące (``COUNT … FILTER``); charaktery — jedno
    grupujące.
    Zwraca ``{"wszystkie": N, "okresy": [{"rok_od", "rok_do", "liczba"}],
    "typy": [{"nazwa", "liczba"}], "charaktery": [{"nazwa", "liczba"}],
    "ma_menu": bool}`` — tylko okresy i typy z co najmniej jedną pracą.
    ``uczelnia`` — już pobrana przez widok (bez dodatkowego zapytania);
    ``redaktor`` — jak w multiseeku, ukryte statusy odcinamy wszystkim poza
    redaktorami.
    """
    from ewaluacja_common.models import OkresEwaluacji

    okresy = list(OkresEwaluacji.objects.values_list("rok_od", "rok_do"))

    qs = _bez_ukrytych_w_wyszukiwarce(qs, uczelnia, redaktor)

    agregaty = {"wszystkie": Count("*")}
    for nr, (rok_od, rok_do) in enumerate(okresy):
        w_okresie = Q(rok__range=(rok_od, rok_do))
        agregaty[f"okres_{nr}"] = Count("rok", filter=w_okresie)
    # Typy jak w filtrze „Typ publikacji” (por. ``TypRekorduObject``).
    publikacja = Q(charakter_formalny__publikacja=True)
    streszczenie = Q(charakter_formalny__streszczenie=True)
    agregaty["typ_publikacje"] = Count("pk", filter=publikacja)
    agregaty["typ_streszczenia"] = Count("pk", filter=streszczenie)
    agregaty["typ_inne"] = Count(
        "pk",
        filter=Q(charakter_formalny__isnull=False) & ~publikacja & ~streszczenie,
    )
    liczby = qs.aggregate(**agregaty)

    # Najliczniejsze charaktery formalne — do menu „Według charakteru” przy
    # przycisku „Pokaż wszystkie prace” (jedno zapytanie grupujące).
    charaktery = list(
        qs.exclude(charakter_formalny=None)
        .values("charakter_formalny__nazwa")
        .annotate(liczba=Count("*"))
        .order_by("-liczba", "charakter_formalny__nazwa")[:LICZBA_CHARAKTEROW_W_MENU]
    )

    wynik = {
        "wszystkie": liczby["wszystkie"],
        "charaktery": [
            {"nazwa": c["charakter_formalny__nazwa"], "liczba": c["liczba"]}
            for c in charaktery
        ],
        "typy": [
            {"nazwa": typ, "liczba": liczby[f"typ_{typ}"]}
            for typ in TYPY
            if liczby[f"typ_{typ}"]
        ],
        "okresy": [
            {"rok_od": rok_od, "rok_do": rok_do, "liczba": liczby[f"okres_{nr}"]}
            for nr, (rok_od, rok_do) in enumerate(okresy)
            if liczby[f"okres_{nr}"]
        ],
    }
    wynik["ma_menu"] = bool(wynik["okresy"] or wynik["typy"] or wynik["charaktery"])
    return wynik


def liczby_prac_autora(autor, uczelnia=None, redaktor=False):
    """Liczby prac autora („autor = X”; podzapytanie po ``Autorzy`` — bez
    duplikatów z joinu). Opis wyniku: ``_liczby_prac``."""
    from bpp.models.cache import Autorzy

    qs = Rekord.objects.filter(
        pk__in=Autorzy.objects.filter(autor=autor).values("rekord_id")
    )
    return _liczby_prac(qs, uczelnia, redaktor)


def liczby_prac_zrodla(zrodlo, uczelnia=None, redaktor=False):
    """Liczby prac źródła — ten sam zbiór, co przycisk „Pokaż wszystkie
    publikacje” na jego stronie. Opis wyniku: ``_liczby_prac``."""
    return _liczby_prac(Rekord.objects.filter(zrodlo=zrodlo), uczelnia, redaktor)


#: Pozycje „Książki” / „Rozdziały” w menu przycisku prac na stronie wydawcy
#: (``wartosc`` z ``podzial_wydawcy`` → nazwa w menu).
RODZAJE_W_MENU_WYDAWCY = {
    "książka": gettext_lazy("Książki"),
    "rozdział": gettext_lazy("Rozdziały"),
}


def liczby_prac_wydawcy(wydawca, uczelnia=None, redaktor=False):
    """Liczby prac wydawcy (razem z aliasami) do przycisku „Pokaż wszystkie
    publikacje” i jego menu. Opis wyniku: ``_liczby_prac`` plus ``rodzaje``
    (``[{"nazwa", "wartosc", "liczba"}]``) — książki i rozdziały, gdy wydawca
    ma więcej niż jeden rodzaj prac.

    Liczby rodzajów liczymy tak jak resztę menu — na zbiorze multiwyszukiwarki
    (``_bez_ukrytych_w_wyszukiwarce``), nie z ``podzial_wydawcy`` (kanał
    podglądu): inaczej „Książki (1)” mogłyby po kliknięciu dać zero wyników.
    """
    from bpp.podzial_wydawcy import KATEGORIE

    prace = wydawca.prace()
    wynik = _liczby_prac(prace, uczelnia, redaktor)
    sumy = dict(
        _bez_ukrytych_w_wyszukiwarce(prace, uczelnia, redaktor)
        .values_list("charakter_formalny__charakter_ogolny")
        .annotate(liczba=Count("pk"))
        .order_by()
    )
    wynik["rodzaje"] = []
    if sum(1 for kod, *_ in KATEGORIE if sumy.get(kod)) > 1:
        wynik["rodzaje"] = [
            {
                "nazwa": RODZAJE_W_MENU_WYDAWCY[wartosc],
                "wartosc": wartosc,
                "liczba": sumy[kod],
            }
            for kod, wartosc, *_ in KATEGORIE
            if wartosc in RODZAJE_W_MENU_WYDAWCY and sumy.get(kod)
        ]
    wynik["ma_menu"] = wynik["ma_menu"] or bool(wynik["rodzaje"])
    return wynik


def liczby_prac_jednostki(pks, uczelnia=None, redaktor=False):
    """Liczby prac jednostki razem z jednostkami podrzędnymi — ten sam zbiór,
    co przycisk „Pokaż wszystkie publikacje” na jej stronie (także w stylu
    wydziału: całe poddrzewo). ``pks`` — klucze jednostki i jej potomków.
    Opis wyniku: ``_liczby_prac``."""
    from bpp.models.cache import Autorzy

    qs = Rekord.objects.filter(
        pk__in=Autorzy.objects.filter(jednostka__in=pks).values("rekord_id")
    )
    return _liczby_prac(qs, uczelnia, redaktor)


#: ORCID w adresie ``/bpp/autor/orcid/…/``: sam identyfikator albo pełny
#: adres https://orcid.org/… (serwer może skleić ``//`` w ``/``); wielkość
#: liter bez znaczenia.
ORCID_W_ADRESIE = re.compile(
    r"^(?:https?:/+)?(?:www\.)?(?:orcid\.org/)?"
    r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])/?$",
    re.IGNORECASE,
)


def autor_po_orcid(request, orcid):
    """``/bpp/autor/orcid/<ORCID>/`` → 302 na stronę autora (np. link
    z repozytorium DSpace). Brak autora albo strona autora schowana → 404,
    tak samo jak na samej stronie autora (``widoczni_autorzy``)."""
    dopasowanie = ORCID_W_ADRESIE.match(orcid.strip())
    if dopasowanie is None:
        raise Http404("Niepoprawny identyfikator ORCID")
    autor = get_object_or_404(
        widoczni_autorzy(Autor.objects.all(), request),
        orcid__iexact=dopasowanie.group(1),
    )
    return redirect(autor.get_absolute_url())


@method_decorator(cache_publiczny(), name="dispatch")
class AutorView(
    PrzekierowanieZeStaregoSlugaMixin, RekordUsunietyDetailMixin, DetailView
):
    template_name = "browse/autor.html"
    model = Autor

    def get_queryset(self):
        # Autor ze schowaną stroną (``pokazuj_strone_autora=False``) — pod
        # bezpośrednim URL-em widzi go tylko użytkownik z uprawnieniami
        # redaktorskimi, reszta dostaje 404. Pozostałe flagi ``pokazuj_*``
        # (jednostka, ranking, indeks, …) NIE wpływają na tę stronę.
        return widoczni_autorzy(super().get_queryset(), getattr(self, "request", None))

    def get_queryset_kosza(self):
        # Te same reguły widoczności co dla żywego autora: schowana strona
        # zostaje 404 także w koszu (410 zdradziłby, że autor istniał).
        return widoczni_autorzy(kosz_modelu(Autor), getattr(self, "request", None))

    def render_to_response(self, context, **response_kwargs):
        odpowiedz = super().render_to_response(context, **response_kwargs)
        if getattr(self.object, "orcid", None):
            # Sekcja RAD-on (tylko autorzy z ORCID) łączy się z RAD-on
            # z przeglądarki — domena trafia do CSP tylko na tych stronach.
            odpowiedz[NAGLOWEK_DODATKOW] = "radon"
        return odpowiedz

    def get_context_data(self, **kwargs):
        from powiazania_autorow.models import AuthorConnection

        # getattr — get_context_data bywa wołane w testach jednostkowych bez
        # request; get_for_request(None) degraduje do uczelni domyślnej.
        uczelnia = Uczelnia.objects.get_for_request(getattr(self, "request", None))
        if self.object.jest_spoza_uczelni(uczelnia):
            return self._kontekst_autora_spoza_uczelni(uczelnia, **kwargs)

        # Link do sieci pokazujemy tylko gdy (a) są jakieś powiązania ORAZ
        # (b) sieć jest włączona dla tego autora (per-autor nadpisuje
        # per-uczelnia). Ten sam warunek twardo bramkuje widoki sieci (404).
        ma_powiazania = (
            self.object.czy_pokazywac_siec_powiazan(uczelnia)
            and AuthorConnection.objects.filter(
                Q(primary_author=self.object) | Q(secondary_author=self.object)
            ).exists()
        )

        from bpp import profil_autora_dane
        from bpp.profil_autora_dane import przygotuj_sekcje

        request = getattr(self, "request", None)
        # Dane sekcji szablonowych zależne od statusów ukrytych przed
        # oglądającym. ``partial`` — szablon woła je leniwie, więc sekcja
        # wyłączona w układzie albo opcji uczelni nie kosztuje zapytania.
        dane_widoczne = {
            "lata_prac": partial(profil_autora_dane.lata_prac, self.object, request),
            "jednostki_z_pracami": partial(
                profil_autora_dane.jednostki_z_pracami, self.object, request
            ),
            "stopnie_autora": partial(
                profil_autora_dane.prace_stopni, self.object, request
            ),
            "cytowania_autora": partial(
                profil_autora_dane.liczba_cytowan, self.object, request
            ),
            "cytowania_afiliowane_autora": partial(
                profil_autora_dane.liczba_cytowan,
                self.object,
                request,
                afiliowane=True,
            ),
        }
        # Multi-homed: link do PBN musi znać uczelnię z requestu — szablon
        # nie umie przekazać argumentu do metody, więc liczymy go tu. Bez
        # tego ``autor.link_do_pbn`` (bezargumentowo) degraduje do
        # ``get_single_uczelnia_or_none() → None`` przy >1 uczelni (FD#390).
        context = super().get_context_data(
            typy=TYPY,
            ma_powiazania=ma_powiazania,
            link_do_pbn=self.object.link_do_pbn(uczelnia),
            sekcje_profilu=przygotuj_sekcje(self.object, uczelnia, request),
            historia_zatrudnienia=self._historia_zatrudnienia(uczelnia, request),
            telefony_w_jednostkach=self.object.telefony_w_jednostkach(uczelnia),
            raport_links=self._raport_links(request, uczelnia),
            pokazuj_metryki=self._pokazuj_metryki(request, uczelnia),
            liczby_prac=liczby_prac_autora(
                self.object,
                uczelnia,
                redaktor=request is not None and moze_wprowadzac_dane(request.user),
            ),
            pola_prac=[("autor", self.object.pk)],
            **dane_widoczne,
            **kwargs,
        )
        # NIE nadpisuj None-em sentinela ``NiezdefiniowanaUczelnia`` wstrzykiwanego
        # przez context-processor: przy braku uczelni (pusta baza) szablon i tak
        # potrzebuje obiektu z ``.skrot`` (breadcrumb w base.html rozwiązuje
        # ``uczelnia.skrot`` twardo). Gdy uczelnia istnieje — przekaż ją jawnie.
        if uczelnia is not None:
            context["uczelnia"] = uczelnia
        if context["pokazuj_metryki"]:
            context["metryki_autora"] = self._metryki_autora(request)
        return context

    def get_template_names(self):
        if getattr(self, "autor_spoza_uczelni", False):
            return ["browse/autor_spoza_uczelni.html"]
        return super().get_template_names()

    def _kontekst_autora_spoza_uczelni(self, uczelnia, **kwargs):
        """Prosta strona autora spoza uczelni (FD#640) zamiast profilu.

        Pełny profil (punktacja, biogram, statystyki, metryki, raporty, link
        do sieci powiązań) nie przysługuje autorom spoza uczelni
        (``Autor.jest_spoza_uczelni``) — sugerowałby, że to autor uczelni.
        Zostaje nazwisko, informacja, że autor jest spoza uczelni, i przycisk
        do jego prac w bibliografii (z natury współautorskich z autorami
        uczelni). Stary URL działa dalej.

        Bez liczby prac — nawet na przycisku: liczba prac obcego autora
        w NASZEJ bazie nic nie mówi o jego dorobku, a wyglądałaby jak
        statystyka jego twórczości.
        """
        self.autor_spoza_uczelni = True
        context = super().get_context_data(**kwargs)
        if uczelnia is not None:
            context["uczelnia"] = uczelnia
        return context

    def _metryki_autora(self, request):
        """Metryki autora z uczelni oglądającego ze WSZYSTKICH okresów
        ewaluacji, najnowszy okres pierwszy (szablon grupuje po okresie);
        link każdej metryki ma okres w adresie (``get_absolute_url``)."""
        from ewaluacja_metryki.uczelnia_scope import scope_metryki
        from raport_slotow.uczelnia_helper import uczelnia_dla_odczytu

        return (
            scope_metryki(self.object.metryki.all(), uczelnia_dla_odczytu(request))
            .select_related("dyscyplina_naukowa", "jednostka", "okres", "autor")
            .order_by("-okres__rok_od", "dyscyplina_naukowa__nazwa")
        )

    def _historia_zatrudnienia(self, uczelnia, request):
        """Historia zatrudnienia do sekcji „Historia zatrudnienia”.

        Pusta, gdy uczelnia ukryła sekcję (FD#698) albo gdy autor ma tylko
        jedno miejsce zatrudnienia i jest nim aktualna jednostka (FD#666) —
        wtedy sekcja powtarzałaby to, co już widać w „Aktualna jednostka”.
        """
        if not _opcja_uczelni_pozwala(
            uczelnia, "historie_zatrudnienia_na_stronie_autora", request
        ):
            return []
        historia = list(self.object.historia_zatrudnienia(uczelnia))
        if (
            len(historia) == 1
            and historia[0].jednostka_id == self.object.aktualna_jednostka_id
        ):
            # Jedyne miejsce to aktualna jednostka — pokazana już wyżej.
            # Gdy jedyny wpis to INNA jednostka (np. zakończone zatrudnienie),
            # sekcja zostaje, bo to jedyne miejsce, gdzie ją widać.
            return []
        return historia

    def _pokazuj_metryki(self, request, uczelnia=None):
        """Przycisk metryk ewaluacyjnych tylko dla tych, których wpuści
        ``MetrykaDetailView`` — reszta dostałaby 403. Anonim → ``False``,
        więc treść dla ``cache_publiczny`` (anonim-only) się nie zmienia.
        Opcja uczelni (FD#698) może przyciski dodatkowo ukryć."""
        if request is None:
            return False

        if not _opcja_uczelni_pozwala(uczelnia, "metryki_na_stronie_autora", request):
            return False

        from ewaluacja_metryki.views.mixins import moze_ogladac_metryki_autora

        return moze_ogladac_metryki_autora(request.user, self.object, request)

    def _raport_links(self, request, uczelnia=None):
        """Linki do raportu autora — tylko gdy raport jest widoczny dla
        oglądającego (reużycie ``DefinicjaRaportu.widoczny_dla``). Trzy linki:
        ostatni rok z pracami autora, ostatnie 4 lata oraz szczegółowy
        formularz. Link za ostatnie 4 lata uczelnia może ukryć opcją (FD#698).

        „Raport za rok” dotyczy ostatniego roku, w którym autor ma prace
        widoczne dla oglądającego (ta sama bramka statusów co listy prac
        profilu) — raport za bieżący rok autora, który ostatnio publikował
        kilka lat temu, byłby pusty. Bez prac z rokiem — bieżący rok."""
        if request is None:
            return []

        from nowe_raporty.models import DefinicjaRaportu

        for definicja in DefinicjaRaportu.objects.filter(slug="raport-autorow"):
            if definicja.widoczny_dla(request):
                break
        else:
            return []

        from bpp.profil_autora_dane import _indeks_prac

        rok = timezone.now().date().year
        rok_prac = max(
            (p.rok for p in _indeks_prac(self.object, request) if p.rok is not None),
            default=rok,
        )
        pk = self.object.pk
        linki = [
            {
                "label": _("Raport za rok %(rok)s") % {"rok": rok_prac},
                "url": reverse(
                    "nowe_raporty:raport_generuj",
                    args=["raport-autorow", pk, rok_prac, rok_prac],
                ),
            },
        ]
        if _opcja_uczelni_pozwala(uczelnia, "raport_autora_za_4_lata", request):
            linki.append(
                {
                    "label": _("Raport za ostatnie 4 lata"),
                    "url": reverse(
                        "nowe_raporty:raport_generuj",
                        args=["raport-autorow", pk, rok - 3, rok],
                    ),
                }
            )
        linki.append(
            {
                "label": _("Raport szczegółowy…"),
                # ?obiekt=<pk> → formularz raportu od razu z wybranym autorem
                # (RaportFormView.get_initial czyta ten parametr).
                "url": (
                    reverse("nowe_raporty:raport_form", args=["raport-autorow"])
                    + f"?obiekt={pk}"
                ),
            }
        )
        return linki


def _opcja_uczelni_pozwala(uczelnia, nazwa_opcji, request):
    """Czy opcja wyświetlania uczelni ``pokazuj_<nazwa_opcji>`` pozwala
    pokazać element oglądającemu. Bez uczelni (pusta baza) albo bez
    uczelni — zachowanie domyślne, czyli pokazuj.

    ``ignoruj_grupe``: „tylko dla zalogowanych” znaczy tu każdego
    zalogowanego, bez wymogu grupy „raporty - wyświetlanie” (tak jak
    w opcji liczby cytowań na podstronie autora).
    """
    if uczelnia is None:
        return True
    if request is None:
        # Bez requestu nie znamy oglądającego — traktuj jak anonima.
        wartosc = getattr(uczelnia, f"pokazuj_{nazwa_opcji}")
        return wartosc == OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
    return uczelnia.sprawdz_uprawnienie(nazwa_opcji, request, "ignoruj_grupe")


LITERKI = "ABCDEFGHIJKLMNOPQRSTUVWYXZ"

PODWOJNE = {
    "A": ["A", "Ą", "ą"],
    "C": ["C", "Ć", "ć"],
    "E": ["E", "Ę", "ę"],
    "L": ["L", "Ł", "ł"],
    "N": ["N", "Ń", "ń"],
    "O": ["O", "Ó", "ó"],
    "Z": ["Z", "Ź", "Ż", "ź", "ż"],
}


def _build_char_to_literka():
    """Map any first-char (incl. polish diacritics, both cases) to canonical
    letter from LITERKI. Built once at import time."""
    mapping = {}
    for literka in LITERKI:
        mapping[literka] = literka
        mapping[literka.lower()] = literka
    for literka, variants in PODWOJNE.items():
        for v in variants:
            mapping[v] = literka
            mapping[v.lower()] = literka
    return mapping


_CHAR_TO_LITERKA = _build_char_to_literka()


def get_available_letters(queryset, field_name):
    """Return the set of LITERKI for which queryset has at least one row.

    One DB query (DISTINCT first char) instead of 26+ .exists() probes.

    ``.order_by()`` jest tu OBOWIĄZKOWE, nie kosmetyczne. Modele mają
    domyślne ``Meta.ordering`` (``Autor`` — ``["sort"]``, ``Zrodlo``
    i ``Jednostka`` — ``["nazwa"]``), a Django dokłada kolumny sortujące
    do ``SELECT DISTINCT``. Bez wyczyszczenia sortowania baza deduplikuje
    po parze ``(sort, literka)`` zamiast po samej literce i zwraca tyle
    wierszy, ile pasujących obiektów — deduplikację robi dopiero ``set()``
    niżej, po przesłaniu wszystkiego do Pythona. Pilnuje tego
    ``test_distinct_literek_nie_wciaga_kolumny_sortujacej``.
    """
    first_chars = (
        queryset.annotate(_first_char=Substr(field_name, 1, 1))
        .exclude(_first_char="")
        .order_by()
        .values_list("_first_char", flat=True)
        .distinct()
    )
    return {_CHAR_TO_LITERKA[ch] for ch in first_chars if ch and ch in _CHAR_TO_LITERKA}


#: Prefiks kluczy zliczeń — celowo inny niż ``cache_publiczny.PREFIKS``,
#: żeby dało się je rozróżnić w Redisie, ale generacja jest ta SAMA.
PREFIKS_ZLICZEN = "bpp-zliczenia:v1"


def _klucz_zliczenia(request, etykieta):
    """Klucz cache'a dla zliczenia strony przeglądania.

    ``request.get_host()`` jest składnikiem KRYTYCZNYM — to on izoluje
    uczelnie od siebie w multi-host (dokładnie jak w
    ``cache_publiczny._klucz``). Bez niego licznik autorów jednej uczelni
    pokazałby się na stronie drugiej.

    Znacznik generacji sprawia, że zapis ``Autor``/``Jednostka``/``Zrodlo``
    unieważnia zliczenia NATYCHMIAST — te modele są w
    ``BppConfig.MODELE_INWALIDUJACE_CACHE_PUBLICZNY``, więc bumpują tę samą
    generację, której używa cache całych stron.
    """
    surowy = "|".join([str(_generacja()), request.get_host().lower(), etykieta])
    return f"{PREFIKS_ZLICZEN}:{hashlib.sha256(surowy.encode('utf-8')).hexdigest()}"


def zliczenie_z_cache(request, etykieta, oblicz):
    """Policz raz i zapamiętaj — dla zliczeń niebędących treścią strony.

    Dotyczy ``paginator.count`` i rządka literek: obie wartości są
    identyczne dla każdego odwiedzającego, kosztują skan całej tabeli i
    zmieniają się wyłącznie przy edycji danych.

    Zmierzone na bazie UML (68 tys. autorów): wejście na ``/bpp/autorzy/``
    to 409 ms, z czego COUNT 163 ms + literki 174 ms, a właściwa strona
    50 autorów — 35 ms. Po wpięciu tego cache'a: 57 ms (7,2×).

    ``is None`` zamiast testu prawdziwości jest tu istotne: licznik ``0``
    i pusty zbiór liter są POPRAWNYMI zapamiętanymi wartościami.

    Gdy hosta nie da się ustalić (obiekt request niebędący
    ``HttpRequest`` — tak wołają widoki niektóre testy i narzędzia),
    liczymy świeżo i NIE zapamiętujemy. Podstawienie stałej w miejsce
    hosta zlałoby wszystkie uczelnie do jednego wpisu.
    """
    if not hasattr(request, "get_host"):
        return oblicz()

    klucz = _klucz_zliczenia(request, etykieta)
    wartosc = cache.get(klucz)
    if wartosc is None:
        wartosc = oblicz()
        cache.set(klucz, wartosc, DOMYSLNY_TTL)
    return wartosc


class PaginatorZeZliczeniemZCache(Paginator):
    """``Paginator``, którego ``count`` bierze się z ``zliczenie_z_cache``.

    Django woła ``paginator.count`` przy każdym renderze (numery stron,
    napis „N autorów"). Bez tego liczyłby ``COUNT(*)`` po całej tabeli z
    kompletem filtrów uczelni na każde żądanie.
    """

    def __init__(self, *args, licz_count=None, **kwargs):
        self._licz_count = licz_count
        super().__init__(*args, **kwargs)

    @cached_property
    def count(self):
        if self._licz_count is None:
            return super().count
        return self._licz_count()


class Browser(ListView):
    model = None
    param = None
    literka_field = None
    paginate_by = 40

    def setup(self, request, *args, **kwargs):
        """Zapamiętaj wybraną literkę ZANIM ktokolwiek ruszy ``self.kwargs``.

        ``get_context_data`` niżej robi ``self.kwargs.pop("literka")``, a
        pagination w ``MultipleObjectMixin.get_context_data`` biegnie
        DOPIERO po wyliczeniu argumentów tego wywołania — czyli paginator
        widziałby już ``kwargs`` bez literki. Dopóki literka służyła tylko
        do zbudowania querysetu (``get_queryset`` leci przed ``pop``), nie
        bolało; od kiedy wchodzi do klucza cache'a licznika, ``pop``
        sprawiłby, że WSZYSTKIE litery dzielą wpis policzony dla „wszyscy".
        Pilnuje tego ``test_zapamietane_zliczenia_nie_wyciekaja_miedzy_literami``.
        """
        super().setup(request, *args, **kwargs)
        self.literka = kwargs.get("literka")

    def get_search_string(self):
        return self.request.GET.get(self.param, "")

    def get_literka(self):
        # Fallback na ``self.kwargs`` jest konieczny, bo widoki bywają
        # instancjonowane ręcznie, z pominięciem ``setup()``:
        # ``v = AutorzyView(); v.request = ...; v.kwargs = {...}``. Taki
        # widok nigdy nie dojdzie do ``pop`` w ``get_context_data``, więc
        # odczyt wprost z ``kwargs`` jest tam poprawny.
        if not hasattr(self, "literka"):
            return self.kwargs.get("literka")
        return self.literka

    def get_queryset(self):
        literka = self.get_literka()
        sstr = self.get_search_string()

        if sstr:
            qry = self.model.objects.fulltext_filter(self.get_search_string())
        else:
            qry = self.model.objects.all()

        if literka:
            args = [literka]
            if literka in PODWOJNE:
                args = PODWOJNE[literka]

            qobj = Q(**{self.literka_field + "__istartswith": literka})
            for x in args[1:]:
                qobj |= Q(**{self.literka_field + "__istartswith": x})
            qry = qry.filter(qobj)  # **{self.param + "__istartswith": literka})

        # BEZ ``.distinct()``: żadna ścieżka filtrowania nie zwraca tu
        # zdublowanych wierszy, a Paginator wołał ``COUNT(DISTINCT …)`` po
        # wszystkich kolumnach modelu (29 dla Autora) przy każdym wejściu i
        # każdej kolejnej stronie. Ścieżka po ścieżce:
        #
        # * filtr „literki" — ``istartswith`` na własnej kolumnie modelu,
        # * ``fulltext_filter`` dla ``Zrodlo`` i ``Jednostka`` — predykat na
        #   jednokolumnowym tsvectorze, bez JOIN-a,
        # * ``fulltext_filter`` dla ``Autor`` — UWAGA, tu JOIN JEST:
        #   ``AutorManager.fulltext_annotate`` (``bpp/models/autor.py``)
        #   nadpisuje wersję z ``FulltextSearchMixin`` i zwraca
        #   ``Count("wydawnictwo_ciagle_autor", filter=Q(…deleted_at
        #   __isnull=True))``, co dokłada ``LEFT OUTER JOIN
        #   bpp_wydawnictwo_ciagle_autor``. Wierszy nie mnoży wyłącznie
        #   dlatego, że agregat wymusza ``GROUP BY`` po pk — deduplikacja
        #   pochodzi stamtąd, nie z braku złączenia. Zmiana tej adnotacji na
        #   NIEagregującą zostawi JOIN bez ``GROUP BY`` i wymaga własnej
        #   deduplikacji (pilnuje tego
        #   ``test_autorzy_view_fulltext_nie_mnozy_mimo_joinu_po_publikacjach``),
        # * ``AutorzyView`` — ``pk__in=<podzapytanie z GROUP BY>`` (``IN``,
        #   nie JOIN), ``Exists()``/``OuterRef`` plus ``select_related`` po FK,
        # * ``ZrodlaView`` — ``Exists()``/``OuterRef`` (nie JOIN),
        # * ``JednostkiView`` — ``scope_jednostki_do_uczelni`` (równość po
        #   skalarnym FK ``uczelnia``), ``widoczna``, ``parent=None``.
        #
        # Reguła na przyszłość: nowy filtr po relacji odwrotnej lub M2M ma
        # przynieść własną deduplikację RAZEM z sobą (jak robi to
        # ``scope_rekord_do_uczelni``), a nie przywracać bezwarunkowe
        # ``.distinct()`` w klasie bazowej.
        return qry

    def get_paginator(self, queryset, per_page, *args, **kwargs):
        """Paginator liczący ``count`` przez cache — chyba że trwa szukanie.

        Fraza szukana NIE trafia do klucza i przy szukaniu w ogóle nie
        cache'ujemy: przestrzeń fraz jest nieograniczona, więc robot
        przemielający ``?search=<cokolwiek>`` zaśmieciłby Redisa wpisami
        użytecznymi dokładnie raz. Strony bez frazy to najwyżej „wszyscy"
        + 26 liter na host — tyle wpisów jest tanie i trafiane stale.
        """
        if self.get_search_string():
            return super().get_paginator(queryset, per_page, *args, **kwargs)

        etykieta = f"{type(self).__name__}:count:{self.get_literka() or ''}"
        return PaginatorZeZliczeniemZCache(
            queryset,
            per_page,
            *args,
            licz_count=lambda: zliczenie_z_cache(
                self.request, etykieta, lambda: queryset.count()
            ),
            **kwargs,
        )

    def zapamietane_literki(self, base_qry):
        """Rządek dostępnych literek — jeden skan tabeli na generację.

        ``base_qry`` celowo NIE zależy od wybranej litery ani od frazy:
        rządek pokazuje ten sam zestaw na każdej podstronie, więc jeden
        wpis na host obsługuje je wszystkie.
        """
        return zliczenie_z_cache(
            self.request,
            f"{type(self).__name__}:literki",
            lambda: get_available_letters(base_qry, self.literka_field),
        )

    def get_context_data(self, **kw):
        return super().get_context_data(
            flt=self.request.GET.get(self.param),
            literki=LITERKI,
            wybrana=self.kwargs.pop("literka", None),
            **kw,
        )

    def get(self, request, *args, **kwargs):
        """Handle GET request with graceful pagination error handling."""
        try:
            return super().get(request, *args, **kwargs)
        except Http404 as e:
            # Check if this is a pagination error
            # Django converts EmptyPage/PageNotAnInteger to Http404 in paginate_queryset()
            error_msg = str(e)
            # Check for pagination errors in both Polish and English
            pagination_error_markers = [
                "Invalid page",  # English
                "Page is not",  # English
                "Nieprawidłowy numer strony",  # Polish - EmptyPage
                "Ta strona nie zawiera",  # Polish - EmptyPage
                "nie można przekształcić na liczbę",  # Polish - PageNotAnInteger
            ]
            is_pagination_error = any(
                marker in error_msg for marker in pagination_error_markers
            )

            if is_pagination_error:
                # Build redirect URL preserving all query parameters except 'page'
                params = request.GET.copy()
                params.pop("page", None)
                params["page"] = "1"

                redirect_url = request.path
                if params:
                    redirect_url += "?" + params.urlencode()

                # Guard against open redirects: only ever redirect within this
                # host. The constructed URL is always same-origin (request.path
                # + urlencoded params), so this guard passes in practice; the
                # fallback is a constant (not request-derived) so the redirect
                # sink only ever sees validated-or-literal data.
                if not url_has_allowed_host_and_scheme(
                    redirect_url, allowed_hosts={request.get_host()}
                ):
                    redirect_url = "/"

                # Add warning message
                messages.warning(
                    request,
                    "Podana strona nie istnieje. Przekierowano na pierwszą stronę.",
                )

                return redirect(redirect_url)
            else:
                # Not a pagination error, re-raise
                raise


@method_decorator(cache_publiczny(), name="dispatch")
class AutorzyView(Browser):
    template_name = "browse/autorzy_modern_bordered.html"
    model = Autor
    param = "search"
    literka_field = "nazwisko"
    paginate_by = 50

    def _apply_uczelnia_filters(self, queryset):
        """Apply uczelnia-based author filtering.

        Filters out foreign authors and authors without publications
        based on uczelnia settings.
        """
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is None:
            return queryset

        # FD#706: zakres indeksu — pracownicy wybranych uczelni, autorzy
        # z ich jednostek obcych, osoby bez jednostki (ustawienia uczelni).
        queryset = widoczni_w_indeksie_autorow(queryset, uczelnia)

        if not uczelnia.pokazuj_autorow_bez_prac_w_przegladaniu_danych:
            from bpp.models.cache import Autorzy

            # Exists po zmaterializowanej bpp_autorzy_mat (indeks po
            # autor_id) zamiast anti-joina po bpp_autorzy — to widok-unia
            # 5 tabel *_autor, nie zmaterializowany, wiec kazde zapytanie
            # skanowalo wszystkie tabele zrodlowe.
            queryset = queryset.filter(
                Exists(Autorzy.objects.filter(autor=OuterRef("pk")))
            )

        return queryset

    def get_queryset(self):
        ret = super().get_queryset().filter(pokazuj_w_indeksie=True)
        ret = self._apply_uczelnia_filters(ret)
        return (
            ret.select_related(
                "aktualna_jednostka",
                "aktualna_jednostka__wydzial",
                "aktualna_jednostka__uczelnia",
            )
            .only(
                "nazwisko",
                "imiona",
                "slug",
                "poprzednie_nazwiska",
                "pokazuj_poprzednie_nazwiska",
                "aktualna_jednostka__nazwa",
                "aktualna_jednostka__nazwa_en",
                "aktualna_jednostka__wydzial__nazwa",
                "aktualna_jednostka__wydzial__nazwa_en",
                "aktualna_jednostka__uczelnia__skrot",
            )
            .order_by("nazwisko", "imiona")
        )

    def get_context_data(self, *args, **kw):
        context = super().get_context_data(*args, **kw)
        base_qry = Autor.objects.filter(pokazuj_w_indeksie=True)
        base_qry = self._apply_uczelnia_filters(base_qry)
        context["available_letters"] = self.zapamietane_literki(base_qry)
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        context["pokazuj_skrot_uczelni"] = bool(
            uczelnia and uczelnia.pokazuj_skrot_uczelni_przy_autorach
        )
        return context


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


@method_decorator(cache_publiczny(), name="dispatch")
class LataView(ListView):
    template_name = "browse/lata.html"
    context_object_name = "years"
    paginate_by = None

    def get_queryset(self):
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        qs = scope_rekord_do_uczelni(
            wyklucz_ukryte_statusy(
                Rekord.objects.all(), self.request, uczelnia=uczelnia
            ),
            uczelnia,
        )
        # ``Count("id", distinct=True)``, NIE ``Count("*")``: zabezpieczenie
        # na wypadek złączenia mnożącego wiersze. Dawniej
        # ``scope_rekord_do_uczelni`` robił w multi-host JOIN po M2M
        # ``autorzy`` i rekord z dwoma autorstwami tej samej uczelni podbijał
        # licznik roku do 2; dziś filtruje podzapytaniem, ale test
        # ``test_multihost_lata_view_nie_zawyza_licznika`` pilnuje obu.
        return [
            {"year": row["rok"], "count": row["count"]}
            for row in qs.values("rok")
            .annotate(count=Count("id", distinct=True))
            .filter(count__gt=0)
            .order_by("-rok")
        ]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Suma z policzonych juz count-ow per rok (get_queryset liczy je juz
        # w zakresie uczelni) — bez drugiego skanu tabeli.
        context["total_publications"] = sum(
            year_data["count"] for year_data in context["years"]
        )

        # Add current year for reference
        context["current_year"] = timezone.now().year

        # Group years by decade for better navigation
        if context["years"]:
            decades = {}
            for year_data in context["years"]:
                decade = (year_data["year"] // 10) * 10
                if decade not in decades:
                    decades[decade] = []
                decades[decade].append(year_data)
            context["decades"] = dict(sorted(decades.items(), reverse=True))

        return context


# Typowy zakres lat dla ``RokView`` — rok z tego przedziału renderuje się
# zawsze (także pusty); spoza niego tylko wtedy, gdy są z niego rekordy.
ROK_MIN = 1900
ROK_MAX = 2100
MAKS_INTEGER_W_BAZIE = 2**31 - 1


@method_decorator(cache_publiczny(), name="dispatch")
class RokView(ListView):
    template_name = "browse/rok.html"
    model = Rekord
    context_object_name = "publications"
    paginate_by = 50

    def get_queryset(self):
        try:
            year = int(self.kwargs.get("rok"))
        except (ValueError, TypeError) as e:
            raise Http404("Nieprawidłowy rok") from e

        # Kolumna ``rok`` to ``integer`` — większa liczba i tak niczego nie
        # znajdzie, a w zapytaniu skończyłaby się błędem bazy (500).
        if year > MAKS_INTEGER_W_BAZIE:
            raise Http404("Nieprawidłowy rok")

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        qs = scope_rekord_do_uczelni(
            wyklucz_ukryte_statusy(
                Rekord.objects.filter(rok=year), self.request, uczelnia=uczelnia
            ),
            uczelnia,
        )

        # Rok spoza typowego zakresu (np. literówka „212" w danych) wpuszczamy
        # tylko, gdy są z niego rekordy — ``lata.html`` linkuje każdy rok
        # z bazy. Pozostałe takie lata to 404, jak dotychczas (nie mnożymy
        # pustych stron ani wpisów w ``cache_publiczny``).
        if not (ROK_MIN <= year <= ROK_MAX) and not qs.exists():
            raise Http404("Nieprawidłowy rok")

        return qs.order_by("-ostatnio_zmieniony")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        year = int(self.kwargs.get("rok"))
        context["year"] = year

        # Navigation to previous/next year (jedno zapytanie zamiast dwoch EXISTS)
        context["prev_year"] = None
        context["next_year"] = None

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        sasiednie_lata = set(
            scope_rekord_do_uczelni(
                wyklucz_ukryte_statusy(
                    Rekord.objects.filter(rok__in=(year - 1, year + 1)),
                    self.request,
                    uczelnia=uczelnia,
                ),
                uczelnia,
            )
            .values_list("rok", flat=True)
            .distinct()
        )
        if year - 1 in sasiednie_lata:
            context["prev_year"] = year - 1
        if year + 1 in sasiednie_lata:
            context["next_year"] = year + 1

        # Paginator ListView policzyl juz COUNT dla tego roku (queryset jest
        # juz zawezony do uczelni) — nie liczymy drugi raz.
        context["total_count"] = context["paginator"].count

        return context


def zrob_box(values, name, qo, op=None):
    ret = []
    po = None
    for value in values:
        ret.append(make_field(qo, op or qo.ops[0], value, prev_op=po))
        po = OR
    return ret


def zrob_box_z_requestu(dct, name, qo, op=None):
    if dct.get(name):
        return zrob_box(dct.getlist(name), name, qo, op=op)
    return []


#: Zakres szerszy niż tyle lat to śmieci z POST — nie rozwijamy go na pola.
MAKS_ROZPIETOSC_ZAKRESU_LAT = 300


def _przedzialy_lat(request, zakres_qo):
    """``rok`` i ``zakres_lat`` z POST → posortowane przedziały ``(od, do)``.

    Przedziały nakładające się albo stykające scalamy: 2020 + 2022–2025
    + 2021 → 2020–2025. Niepoprawne wartości pomijamy (jak multiseek)."""
    przedzialy = []
    for rok in request.POST.getlist("rok"):
        try:
            przedzialy.append((int(rok), int(rok)))
        except ValueError:
            continue
    for z in request.POST.getlist("zakres_lat"):
        try:
            wartosc = zakres_qo.value_from_web(z)
        except ValueError:  # json.loads na śmieciach z POST
            wartosc = None
        if wartosc is None:
            continue
        od, do = sorted(wartosc)
        if do - od <= MAKS_ROZPIETOSC_ZAKRESU_LAT:
            przedzialy.append((od, do))

    scalone = []
    for od, do in sorted(przedzialy):
        if scalone and od <= scalone[-1][1] + 1:
            scalone[-1] = (scalone[-1][0], max(scalone[-1][1], do))
        else:
            scalone.append((od, do))
    return scalone


def zrob_box_lat(request):
    """Lata z POST (pojedyncze ``rok`` + zakresy ``zakres_lat=[od,do]``) jako
    JEDNA grupa łączona OR, chronologicznie — „2017 lub 2020–2024”, nie AND
    (pusty wynik). Kolejne lata i stykające się zakresy są „kompresowane” do
    jednego pola „Zakres lat”; samotny rok zostaje polem „Rok”.

    Zakresy produkuje selektor lat (zakres-lat.js) na stronach autora,
    jednostki i źródła. Gdy pole „Zakres lat” jest dla użytkownika ukryte
    w multiseeku, wszystko idzie jako pojedyncze lata — formularz
    z niewidocznym polem by się nie wczytał."""
    zakres_qo = ZakresLatQueryObject()
    przedzialy = _przedzialy_lat(request, zakres_qo)
    # Widoczność pola (zapytanie do bazy) sprawdzamy tylko, gdy jest zakres.
    zakres_widoczny = any(od != do for od, do in przedzialy) and zakres_qo.enabled(
        request
    )

    pola = []
    for od, do in przedzialy:
        if od == do or not zakres_widoczny:
            pola.extend((RokQueryObject, str(rok)) for rok in range(od, do + 1))
        else:
            pola.append((ZakresLatQueryObject, f"[{od},{do}]"))

    ret = []
    for qo, wartosc in pola:
        ret.append(make_field(qo, qo.ops[0], wartosc, prev_op=OR if ret else None))
    return ret


def zrob_formularz(*args, **extra):
    """Zwraca JSON formularza multiseeka dla sesji. ``extra`` (np. ``ordering``,
    ``report_type``) trafia obok ``form_data``."""
    ret = [None]

    prev_op = None

    for arg in [x for x in args if x]:
        if len(arg) > 1:
            lst = [prev_op]
            lst.extend(arg)
            ret.append(lst)
        else:
            arg[0]["prev_op"] = prev_op
            ret.append(arg[0])

        prev_op = AND

    return json.dumps({"form_data": ret, **extra})


def ustawienia_typu_raportu(request, raport):
    """``{"report_type": <indeks>}`` dla typu raportu o id ``raport`` — tylko
    gdy ten typ jest dostępny dla requestu (np. raporty niepubliczne
    anonim nie dostanie); w przeciwnym razie ``{}`` (domyślny typ)."""
    if not raport:
        return {}
    report_types = [x.id for x in registry.get_report_types(request)]
    if raport not in report_types:
        return {}
    return {"report_type": str(report_types.index(raport))}


def ustawienia_najnowszych_prac(request):
    """Rodzaj raportu „lista" + sortowanie po „utworzono" malejąco — dla
    przycisku „Przeglądaj najnowsze prace" ze strony głównej. Indeksy liczymy
    z rejestru (a nie na sztywno), bo lista raportów zależy od requestu."""
    report_types = [x.id for x in registry.get_report_types(request)]
    orderings = [x.field for x in registry.ordering]
    key, key_dir = get_ordering_key_name(0)
    return {
        "report_type": str(report_types.index("list")),
        "ordering": {key: str(orderings.index("utworzono")), key_dir: "1"},
    }


# Wartość pola ``cel`` w POST do ``BuildSearch``: przekieruj na listę wyników.
CEL_WYNIKI = "wyniki"


@never_cache
@require_GET
def token_build_search(request):
    """Token CSRF dla formularzy wysyłanych do ``BuildSearch``.

    Strony przeglądania (autor, jednostka, źródło, wydawca, uczelnia) są
    współdzielone przez ``cache_publiczny``, więc nie mogą nieść tokenu
    CSRF w HTML-u (token jednego odwiedzającego trafiłby do wszystkich,
    a bezpiecznik ``_ZAWIERA_CSRF`` wyrzuciłby stronę z cache'a). Skrypt
    ``token-wyszukiwania.js`` pobiera token stąd tuż przed wysłaniem
    formularza i dokleja go jako ``csrfmiddlewaretoken``. Odpowiedź jest
    ``never_cache`` — token (i ewentualne ciasteczko ``csrftoken``)
    dotyczy wyłącznie bieżącego odwiedzającego.
    """
    return JsonResponse({"token": get_token(request)})


class BuildSearch(RedirectView):
    """Widok przyjmuje zmienne w request.POST i buduje w sesji formularz
    wyszukiwawczy dla multiseek.

    OCHRONA CSRF
    ============

    ``post()`` nadpisuje zapytanie wyszukiwarki i tytuł raportu w sesji
    requestującego, więc wymaga tokenu CSRF — inaczej obca strona mogłaby
    podmienić użytkownikowi wyszukiwanie. Formularze na stronach
    przeglądania NIE renderują ``{% csrf_token %}`` (te strony są w
    ``cache_publiczny``, patrz jego docstring); token dosyła skrypt
    ``token-wyszukiwania.js``, pobierając go z ``token_build_search``
    w momencie wysyłki.
    """

    def get_redirect_url(self, **kwargs):
        # ``cel=wyniki`` (przyciski „Pokaż wszystkie prace/publikacje”): od razu
        # pełnostronicowa lista wyników zamiast formularza wyszukiwarki — na
        # telefonie formularz zasłaniał cały ekran, a wyniki były dopiero po
        # kliknięciu „Wyszukaj”. Bez ``cel`` (formularze z filtrami) jak dotąd
        # formularz multiseek z podglądem wyników.
        if self.request.POST.get("cel") == CEL_WYNIKI:
            nazwa = "multiseek:results"
        else:
            nazwa = "multiseek:index"
        url = self.request.build_absolute_uri(reverse(nazwa))
        scheme = self.request.META.get("HTTP_X_SCHEME", "").lower()
        if scheme == "https":
            url = url.replace("http://", "https://").replace("HTTP://", "HTTPS://")
        return url

    def post(self, *args, **kw):
        zrodla_box = zrob_box_z_requestu(self.request.POST, "zrodlo", ZrodloQueryObject)
        wydawcy_box = zrob_box_z_requestu(
            self.request.POST, "wydawca", WydawcaQueryObject
        )
        typy_box = zrob_box_z_requestu(self.request.POST, "typ", TypRekorduObject)
        # Strona wydawcy: „książka” / „rozdział” / … (charakter ogólny).
        charakter_ogolny_box = zrob_box_z_requestu(
            self.request.POST, "charakter_ogolny", CharakterOgolnyQueryObject
        )
        # Liczniki strony głównej: „Artykuły”, „Książki i rozdziały”… (typ rekordu).
        rodzaj_wydawnictwa_box = zrob_box_z_requestu(
            self.request.POST, "rodzaj_wydawnictwa", RodzajWydawnictwaQueryObject
        )
        lata_box = zrob_box_lat(self.request)
        jednostki_box = zrob_box_z_requestu(
            self.request.POST, "jednostka", JednostkaQueryObject
        )
        autorzy_box = zrob_box_z_requestu(
            self.request.POST, "autor", NazwiskoIImieQueryObject
        )

        # Klik w „Statystyki wg charakteru" na podstronie autora POST-uje nazwę
        # charakteru — CharakterFormalnyQueryObject.value_from_web rozwiązuje ją
        # po `nazwa` (z potomkami MPTT).
        # Klik w nazwisko współautora na podstronie autora: WSPÓLNE prace
        # (autor AND współautor). Każdy współautor to osobny box łączony AND;
        # operator „równe+wspólne” (podzapytanie ``pk__in``) — dwa warunki
        # „równe” na tej samej relacji ``autorzy`` w jednym ``filter()``
        # dzieliłyby JOIN i wymagałyby tego samego wiersza (pusty wynik).
        wspolautorzy_boxy = [
            zrob_box(
                [wartosc],
                "wspolautor",
                NazwiskoIImieQueryObject,
                op=UNION_NONE,
            )
            for wartosc in self.request.POST.getlist("wspolautor")
            if wartosc
        ]

        charakter_box = zrob_box_z_requestu(
            self.request.POST, "charakter_formalny", CharakterFormalnyQueryObject
        )

        # #438: oba pola „poddrzewowe" (Wydział / Jednostka nadrzędna) budujemy
        # BEZWARUNKOWO. Gdy danego parametru nie ma w POST, ``zrob_box_z_
        # requestu`` zwraca [], a ``zrob_formularz`` pomija puste boxy (no-op),
        # więc obecność obu w wywołaniu nie dokłada nic dla uczelni, która ich
        # nie używa. Dzięki temu POST z przycisku „Pokaż wszystkie publikacje"
        # (``wydzial`` gdy uczelnia używa wydziałów, ``jednostka_nadrzedna`` gdy
        # nie) jest ZAWSZE honorowany — wcześniej gałąź ``not uzywaj_wydzialow``
        # po cichu wyrzucała wartość, dając pusty raport.
        wydzialy_box = zrob_box_z_requestu(
            self.request.POST, "wydzial", WydzialQueryObject
        )
        jednostki_nadrzedne_box = zrob_box_z_requestu(
            self.request.POST, "jednostka_nadrzedna", JednostkaNadrzednaQueryObject
        )

        # Klik w wykres punktów na podstronie autora prosi o raport „tabela”
        # (kolumny IF/PK) — o ile użytkownik ma go do wyboru. „Najnowsze”
        # (strona główna) ma pierwszeństwo — słownik, nie podwójny kwarg.
        ustawienia = ustawienia_typu_raportu(
            self.request, self.request.POST.get("raport")
        )
        if self.request.POST.get("najnowsze"):
            ustawienia.update(ustawienia_najnowszych_prac(self.request))

        self.request.session[MULTISEEK_SESSION_KEY] = zrob_formularz(
            zrodla_box,
            wydawcy_box,
            autorzy_box,
            *wspolautorzy_boxy,
            typy_box,
            rodzaj_wydawnictwa_box,
            charakter_ogolny_box,
            charakter_box,
            jednostki_box,
            wydzialy_box,
            jednostki_nadrzedne_box,
            lata_box,
            **ustawienia,
        )

        self.request.session["MULTISEEK_TITLE"] = sanitize_multiseek_title(
            self.request.POST.get("suggested-title", "")
        )

        # Usuń listę ręcznie wyrzuconych rekordów, ponieważ wchodzimy na świeże
        # wyszukiwanie (#325)
        self.request.session.pop(MULTISEEK_SESSION_KEY_REMOVED, None)

        return super().post(*args, **kw)


class PracaViewMixin:
    def get(self, request, *args, **kwargs):
        from raport_slotow.uczelnia_helper import uczelnia_dla_odczytu

        self.object = self.get_object()

        # Multi-hosted: tabela punktacji na stronie rekordu pokazuje sloty/
        # punkty tylko uczelni oglądającego (CPD po uczelni, CPA po
        # jednostka__uczelnia). No-op przy single-install.
        self.object._uczelnia_ogladajacego = uczelnia_dla_odczytu(request)

        if not moze_wprowadzac_dane(request.user):
            # Rekordy o statusie ukrytym na poziomie "podglad" są niedostępne
            # dla wszystkich POZA użytkownikami z uprawnieniami redaktorskimi
            # (anonim oraz zwykłe zalogowane konto → 403).
            uczelnia = Uczelnia.objects.get_for_request(request)

            if uczelnia is not None:
                statusy = uczelnia.ukryte_statusy("podglad")

                if self.object.status_korekty_id in statusy:
                    return HttpResponseForbidden("Brak uprawnień do rekordu")

        # Adres kanoniczny to ten ze slugiem. Każdy inny adres rekordu —
        # ``rekord/<typ>,<id>/``, dawny slug (dłuższy, ze źródłem i autorami,
        # wielkimi literami), slug w innej wielkości liter — dostaje 301,
        # żeby wyszukiwarki przeniosły pozycję na bieżący adres
        # (because cool URIs don't change!).
        biezacy_slug = getattr(self.object, "slug", None)
        if biezacy_slug and self.kwargs.get("slug") != biezacy_slug:
            url = reverse("bpp:browse_praca_by_slug", args=(biezacy_slug,))
            if query := request.META.get("QUERY_STRING"):
                url = f"{url}?{query}"
            return HttpResponsePermanentRedirect(url)

        # Szablon strony rekordu sięga po autorów opisu i po streszczenia
        # z kilku miejsc (metadane w <head>, opis bibliograficzny, tabela
        # informacji dodatkowych). Materializujemy je raz, przed renderem.
        prefetch_dane_strony_rekordu(self.object.original)

        uczelnia = Uczelnia.objects.get_for_request(request)
        altmetric = dane_znaczka_altmetric(uczelnia, self.object.original)
        znaczki_doi = dane_znaczkow_doi(uczelnia, self.object.original)
        context = self.get_context_data(
            object=self.object,
            altmetric=altmetric,
            znaczki_doi=znaczki_doi,
            rozdzialy_widoczne=rozdzialy_widoczne(self.object.original, request),
            nadrzedne_widoczne=nadrzedne_widoczne(self.object.original, request),
        )
        odpowiedz = self.render_to_response(context)
        # Domeny serwisów metryk trafiają do CSP tylko na stronach z ich
        # znaczkami (nagłówek przyjmuje kilka nazw po przecinku).
        dodatki = ["altmetric"] if altmetric is not None else []
        if znaczki_doi is not None:
            dodatki.extend(znaczki_doi["serwisy"])
        if dodatki:
            odpowiedz[NAGLOWEK_DODATKOW] = ",".join(dodatki)
        return odpowiedz


def rozdzialy_widoczne(praca, request):
    """Rekordy powiązane (rozdziały) książki widoczne dla oglądającego.

    Ta sama reguła co na stronie samego rekordu (``PracaViewMixin``): rozdziały
    o statusie korekty ukrytym w kanale ``"podglad"`` widzą tylko użytkownicy
    z uprawnieniami redaktorskimi. ``None`` dla rekordów bez rozdziałów
    (inne typy niż wydawnictwo zwarte).
    """
    if not hasattr(praca, "wydawnictwa_powiazane_posortowane"):
        return None
    return list(
        wyklucz_ukryte_statusy(praca.wydawnictwa_powiazane_posortowane(), request)
    )


def nadrzedne_widoczne(praca, request):
    """Wydawnictwo nadrzędne rekordu, jeśli oglądający może je zobaczyć,
    inaczej ``None``.

    Odwrotny kierunek względem :func:`rozdzialy_widoczne`: jawny rozdział
    ukrytej książki (status korekty ukryty w kanale ``"podglad"``) nie może
    odsłonić jej opisu ani adresu na swojej stronie.
    """
    nadrzedne = getattr(praca, "wydawnictwo_nadrzedne", None)
    if nadrzedne is None:
        return None
    if nadrzedne.status_korekty_id in ukryte_statusy_dla(request):
        return None
    return nadrzedne


def dane_znaczka_altmetric(uczelnia, praca):
    """Parametry znaczka Altmetric dla strony rekordu albo ``None``.

    ``None``, gdy uczelnia nie włączyła znaczka albo rekord nie ma ani DOI,
    ani identyfikatora PubMed (Altmetric nie miałby po czym go znaleźć).
    """
    if uczelnia is None or not getattr(uczelnia, "pokazuj_altmetric", False):
        return None
    doi = _doi_dla_znaczka(praca)
    pmid = getattr(praca, "pubmed_id", None)
    if not doi and not pmid:
        return None
    return {
        "typ": uczelnia.altmetric_typ_znaczka,
        "doi": doi,
        "pmid": pmid,
    }


def _doi_dla_znaczka(praca):
    """DOI rekordu w postaci dla znaczków metryk (bez odstępów; "" gdy brak).

    Pole DOI nie przyjmuje adresów ``doi.org`` (walidator
    ``nie_zawiera_adresu_doi_org``), więc wystarczy obciąć odstępy.
    """
    return (getattr(praca, "doi", None) or "").strip()


#: Znaczki metryk szukające publikacji wyłącznie po DOI, w kolejności
#: wyświetlania: nazwa (klucz w ``django_bpp.csp.DODATKI``) → pole Uczelni.
ZNACZKI_DOI = {
    "dimensions": "pokazuj_dimensions",
    "plumx": "pokazuj_plumx",
    "scite": "pokazuj_scite",
}


def dane_znaczkow_doi(uczelnia, praca):
    """Znaczki Dimensions/PlumX/scite dla strony rekordu albo ``None``.

    Zwraca ``{"doi": ..., "serwisy": [nazwy włączonych znaczków]}``; ``None``,
    gdy uczelnia nie włączyła żadnego z nich albo rekord nie ma DOI (te
    serwisy nie szukają po innych identyfikatorach).
    """
    if uczelnia is None:
        return None
    serwisy = [
        nazwa for nazwa, pole in ZNACZKI_DOI.items() if getattr(uczelnia, pole, False)
    ]
    doi = _doi_dla_znaczka(praca)
    if not serwisy or not doi:
        return None
    return {
        "doi": doi,
        "serwisy": serwisy,
        "plumx_wyglad": getattr(uczelnia, "plumx_wyglad", "plumprint"),
    }


END_NUMBER_REGEX = re.compile(r"(?P<content_type_id>\d+)-(?P<object_id>\d+)$")


def _w_zakresie_integera(*wartosci):
    """Czy liczby z adresu mieszczą się w kolumnie ``integer`` klucza
    rekordu. Większa i tak niczego nie znajdzie, a w zapytaniu kończyła się
    ``OverflowError`` (500)."""
    return all(int(w) <= MAKS_INTEGER_W_BAZIE for w in wartosci)


def rekord_po_slugu(slug):
    """Rekord o adresie ``slug`` — także dawnym (sprzed zmiany tytułu):
    wtedy po identyfikatorach z końcówki sluga. Wywołujący sprawdza, czy
    ``rekord.slug != slug``, i przekierowuje na bieżący adres. Rekord
    w koszu → 410, brak → 404."""
    try:
        return Rekord.objects.get(slug=slug)
    except (Rekord.DoesNotExist, Rekord.MultipleObjectsReturned):
        # Sprawdź cyferki na końcu
        res = re.search(END_NUMBER_REGEX, slug)
        if res is not None:
            content_type_id, object_id = None, None
            try:
                content_type_id, object_id = res.groups()
            except ValueError:
                pass

            if (
                content_type_id is not None
                and object_id is not None
                and _w_zakresie_integera(content_type_id, object_id)
            ):
                try:
                    obj = Rekord.objects.get(pk=[content_type_id, object_id])
                except Rekord.DoesNotExist as e:
                    rzuc_jesli_publikacja_w_koszu_po_slugu(slug)
                    rzuc_jesli_obiekt_w_koszu(content_type_id, object_id)
                    raise Http404 from e
                except Rekord.MultipleObjectsReturned as e:
                    raise NotImplementedError("This should never happen") from e

                if obj.slug != slug:
                    # Dawny adres rekordu — wywołujący przekieruje (301)
                    # na bieżący; tu tylko licznik.
                    zarejestruj_trafienie(content_type_id, object_id, slug)
                return obj

        # Rekordu nie ma w ``bpp_rekord_mat`` — może jest w koszu (410).
        rzuc_jesli_publikacja_w_koszu_po_slugu(slug)

    raise Http404


@method_decorator(cache_publiczny(), name="dispatch")
class PracaViewBySlug(PracaViewMixin, DetailView):
    template_name = "browse/praca.html"
    model = Rekord

    def get_object(self):
        return rekord_po_slugu(self.kwargs["slug"])


@method_decorator(cache_publiczny(), name="dispatch")
class PracaView(PracaViewMixin, DetailView):
    template_name = "browse/praca.html"
    model = Rekord

    def get_object(self, queryset=None):
        model = self.kwargs["model"]

        try:
            int(model)
        except ValueError:
            try:
                model = ContentType.objects.get_by_natural_key("bpp", model).pk
            except ContentType.DoesNotExist as e:
                raise Http404 from e

        if not _w_zakresie_integera(model, self.kwargs["pk"]):
            raise Http404

        try:
            obj = Rekord.objects.get(pk=[model, self.kwargs["pk"]])
        except Rekord.DoesNotExist as e:
            rzuc_jesli_obiekt_w_koszu(model, self.kwargs["pk"])
            raise Http404 from e

        return obj


class OldPracaView(RedirectView):
    permanent = True

    def get_redirect_url(self, *args, **kwargs):
        # Wzorzec ``/bpp/<model>/<pk>/`` łapie każde słowo, także zgadywane
        # przez roboty (np. ``/bpp/wydawcy/5709/``) — nieznany model to 404,
        # nie 500 (GlitchTip BPP-4O).
        try:
            ct = ContentType.objects.get(app_label="bpp", model=self.kwargs["model"])
        except ContentType.DoesNotExist as e:
            raise Http404 from e
        return reverse("bpp:browse_praca", args=(ct.pk, self.kwargs["pk"]))


class RekordToPracaView(RedirectView):
    model = Rekord
    permanent = True

    def get_redirect_url(self, *args, **kw):
        return reverse(
            "bpp:browse_praca",
            args=(self.kwargs["content_type_id"], self.kwargs["object_id"]),
        )


class WyswietlDeklaracjeDostepnosci(TemplateView):
    template_name = "browse/deklaracja_dostepnosci.html"

    def get_context_data(self, **kwargs):
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is None:
            raise Http404

        tekst = uczelnia.deklaracja_dostepnosci_tekst
        url = uczelnia.deklaracja_dostepnosci_url

        return {"tekst": tekst, "url": url, "uczelnia": uczelnia}


class UlatwieniaDostepu(TemplateView):
    """Ustawienia panelu ułatwień dostępu otwarte w treści strony (link
    w stopce; przycisk na pasku menu prowadzi tu, gdy nie działa JS)."""

    template_name = "browse/ulatwienia_dostepu.html"


def _plik_bibtex(bibtex_content, praca):
    """Odpowiedź z plikiem .bib; nazwa jak w menedżerach bibliografii
    (nazwisko-rok-tytul.bib, patrz ``bpp.util.nazwa_pliku_bibtex``)."""
    from bpp.util import nazwa_pliku_bibtex

    response = HttpResponse(bibtex_content, content_type="text/x-bibtex; charset=utf-8")
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=nazwa_pliku_bibtex(praca)
    )
    return response


@require_GET
def pelny_rekord_view(request, slug):
    """Strona „Pełny rekord” publikacji — wszystkie metadane w Dublin Core
    w tabeli, jak „Pokaż pełny rekord” w DSpace (link z karty „Szczegóły
    publikacji”). Te same reguły dostępu, co strona rekordu: rekord
    o statusie ukrytym w kanale „podglad” → 403 poza redaktorami."""
    from dspace_api.dublin_core import wiersze_dublin_core

    rekord = rekord_po_slugu(slug)
    # Najpierw dostęp, potem przekierowanie: 301 na aktualny slug przed tym
    # testem zdradzałby anonimowi tytuł ukrytego rekordu (nagłówek Location).
    if rekord.status_korekty_id in ukryte_statusy_dla(request):
        return HttpResponseForbidden("Brak uprawnień do rekordu")
    if rekord.slug != slug:
        # Dawny adres (sprzed zmiany tytułu) — jak zwykła strona rekordu.
        return HttpResponsePermanentRedirect(
            reverse("bpp:browse_praca_pelny_rekord", args=(rekord.slug,))
        )

    uczelnia = Uczelnia.objects.get_for_request(request)
    return render(
        request,
        "browse/pelny_rekord.html",
        {
            "rekord": rekord,
            "wiersze": wiersze_dublin_core(rekord.original, uczelnia),
        },
    )


def bibtex_view(request, model, pk):
    """
    AJAX endpoint to get BibTeX representation of a publication.

    Args:
        request: HTTP request
        model: Model name (content type name or ID)
        pk: Primary key of the publication

    Returns:
        JsonResponse with BibTeX content or error message.
        Z ``?pobierz=1`` — plik ``.bib`` do pobrania (Content-Disposition:
        attachment), np. dla „Pobierz plik BibTeX (.bib)” w menu
        „Udostępnij” na stronie pracy.
    """
    try:
        # Handle model parameter (can be name or ContentType ID)
        try:
            content_type_id = int(model)
        except ValueError:
            try:
                content_type = ContentType.objects.get_by_natural_key("bpp", model)
                content_type_id = content_type.pk
            except ContentType.DoesNotExist:
                return JsonResponse({"error": "Invalid model type"}, status=400)

        # Get the publication record
        try:
            rekord = Rekord.objects.get(pk=[content_type_id, pk])
        except Rekord.DoesNotExist:
            return JsonResponse({"error": "Publication not found"}, status=404)

        # Rekord o statusie ukrytym w kanale "podglad" — ta sama reguła,
        # co na stronie rekordu (PracaViewMixin): 403 poza redaktorami.
        if rekord.status_korekty_id in ukryte_statusy_dla(request):
            return JsonResponse({"error": "Brak uprawnień do rekordu"}, status=403)

        # Get the actual publication object
        praca = rekord.original

        # Generate BibTeX using the model's to_bibtex method
        if hasattr(praca, "to_bibtex"):
            bibtex_content = praca.to_bibtex()
            if request.GET.get("pobierz"):
                return _plik_bibtex(bibtex_content, praca)
            return JsonResponse(
                {
                    "bibtex": bibtex_content,
                    "title": getattr(praca, "tytul_oryginalny", "Publication"),
                }
            )
        else:
            return JsonResponse(
                {"error": "BibTeX export not available for this publication type"},
                status=400,
            )

    except Exception:
        logger.exception("BibTeX export failed for model=%s pk=%s", model, pk)
        return JsonResponse({"error": "Internal error generating BibTeX"}, status=500)
