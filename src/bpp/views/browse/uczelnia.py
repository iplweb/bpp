"""Strona główna uczelni, artykuły i strony informacyjne ze stopki."""

from cacheops import cached
from django.db.models.query_utils import Q
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import get_language
from django.views.generic import DetailView, TemplateView
from siteblog.models import Article

from bpp.cache_strony_glownej import generacja_strony_glownej, uniewaznij_strone_glowna
from bpp.liczniki_strony_glownej import liczniki_do_szablonu, policz_liczniki
from bpp.models import Rekord, Uczelnia, Wydawnictwo_Ciagle_Streszczenie
from bpp.rekord_usuniety import RekordUsunietyDetailMixin
from bpp.stary_slug import PrzekierowanieZeStaregoSlugaMixin
from bpp.util.uczelnia_scope import scope_rekord_do_uczelni, tylko_jedna_uczelnia
from bpp.util.ukryte_statusy import wyklucz_ukryte_statusy
from bpp.views.cache_publiczny import cache_publiczny, uniewaznij_cache_publiczny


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
