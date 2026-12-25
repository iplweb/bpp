from django.contrib.sitemaps import Sitemap
from django.contrib.sites.models import Site

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse

from bpp.models import Jednostka
from bpp.models.autor import Autor
from bpp.models.patent import Patent
from bpp.models.praca_doktorska import Praca_Doktorska
from bpp.models.praca_habilitacyjna import Praca_Habilitacyjna
from bpp.models.struktura import Uczelnia
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle
from bpp.models.wydawnictwo_zwarte import Wydawnictwo_Zwarte
from bpp.util.uczelnia_scope import scope_publikacje_do_uczelni
from bpp.util.ukryte_statusy import statusy_ukryte_w_dowolnej_uczelni


class BppSitemap(Sitemap):
    """Sekcja mapy strony.

    ``uczelnia`` ustawiona — mapa jednej uczelni serwera wielouczelnianego:
    tylko jej dane i adresy w jej domenie. ``None`` — mapa całego serwera
    w domenie z ``SITE_ID``.
    """

    protocol = "https"
    url_obj_field = "pk"

    def __init__(self, uczelnia=None):
        super().__init__()
        self.uczelnia = uczelnia

    def get_domain(self, site=None):
        if self.uczelnia is not None:
            site = self.uczelnia.site
        return super().get_domain(site)

    def items(self):
        return self.klass.objects.all()

    def lastmod(self, obj):
        return obj.ostatnio_zmieniony

    def location(self, obj):
        return reverse(self.url, args=(getattr(obj, self.url_obj_field),))


class JednostkaSitemap(BppSitemap):
    changefreq = "yearly"
    klass = Jednostka
    url = "bpp:browse_jednostka"
    url_obj_field = "slug"

    def items(self):
        qs = self.klass.objects.widoczne()
        if self.uczelnia is not None:
            qs = qs.filter(uczelnia=self.uczelnia)
        return qs


class UczelniaSitemap(BppSitemap):
    changefreq = "yearly"
    klass = Uczelnia
    url = "bpp:browse_uczelnia"
    url_obj_field = "slug"

    def items(self):
        # Funkcja musi zwrócić posortowane wyniki, w przeciwnym wypadku będzie ostrzeżenie
        qs = super().items().order_by("slug")
        if self.uczelnia is not None:
            qs = qs.filter(pk=self.uczelnia.pk)
        return qs

    def location(self, obj):
        # We własnej domenie strona uczelni to strona główna.
        if self.uczelnia is not None:
            return "/"
        # Adres kanoniczny strony uczelni (bpp.views.browse.uczelnia): „/” dla
        # gospodarza domeny, pod którą powstaje mapa (``SITE_ID``), a dla
        # pozostałych uczelni serwera ich strona na tej domenie.
        gospodarz = Uczelnia.objects.uczelnia_dla_site(Site.objects.get_current())
        if gospodarz is not None and gospodarz.pk == obj.pk:
            return "/"
        return super().location(obj)


class AlphabeticBppSitemap(BppSitemap):
    changefreq = "weekly"
    url = "bpp:browse_praca"
    title_field = "tytul_oryginalny"
    litera = None

    def __init__(self, litera="", uczelnia=None):
        super().__init__(uczelnia)
        if litera:
            self.litera = litera

    def items(self):
        if not self.litera:
            return list(super().items())
        kw = {self.title_field + "__istartswith": self.litera}
        return list(super().items().filter(**kw))


class AutorSitemap(AlphabeticBppSitemap):
    changefreq = "weekly"
    klass = Autor
    url = "bpp:browse_autor"
    url_obj_field = "slug"
    title_field = "nazwisko"

    def items(self):
        # Autor ze schowaną stroną zwraca 404 — nie podsuwamy go robotom.
        qs = Autor.objects.filter(pokazuj_strone_autora=True)
        # FD#640: autor spoza uczelni ma tylko prostą stronę informacyjną
        # (noindex) — do mapy go nie dajemy. W mapie wspólnej dla całego
        # serwera pomijamy tylko autorów obcych dla KAŻDEJ uczelni.
        if self.uczelnia is not None:
            uczelnie = [self.uczelnia]
        else:
            uczelnie = list(Uczelnia.objects.all())
        if uczelnie:
            obcy_wszedzie = Autor.objects.all()
            for uczelnia in uczelnie:
                obcy_wszedzie = obcy_wszedzie.filter(
                    pk__in=Autor.objects.spoza_uczelni(uczelnia).values("pk")
                )
            qs = qs.exclude(pk__in=obcy_wszedzie.values("pk"))
        if self.litera:
            qs = qs.filter(nazwisko__istartswith=self.litera)
        return list(qs)


class PracaBppSitemap(AlphabeticBppSitemap):
    #: Ścieżka od publikacji do jednostek jej autorów.
    jednostka_lookup = "autorzy_set__jednostka"

    def items(self):
        # Rekordy o statusach korekty ukrytych w podglądzie zwracają anonimowi
        # 404 — nie podsuwamy ich robotom. W mapie wspólnej dla całego serwera
        # (fail-closed) pomijamy statusy ukryte w KTÓREJKOLWIEK uczelni.
        qs = self.klass.objects.all()
        if self.uczelnia is not None:
            qs = scope_publikacje_do_uczelni(qs, self.uczelnia, self.jednostka_lookup)
            statusy = list(self.uczelnia.ukryte_statusy("podglad"))
        else:
            statusy = statusy_ukryte_w_dowolnej_uczelni("podglad")
        if statusy:
            qs = qs.exclude(status_korekty_id__in=statusy)
        if self.litera:
            qs = qs.filter(**{self.title_field + "__istartswith": self.litera})
        return list(qs)

    def location(self, obj):
        # Adres kanoniczny (ze slugiem) — ten sam co ``<link rel="canonical">``
        # na stronie rekordu; adres ``rekord/<typ>,<id>/`` dawałby 301.
        return obj.get_absolute_url()


class Wydawnictwo_CiagleSitemap(PracaBppSitemap):
    klass = Wydawnictwo_Ciagle


class Wydawnictwo_ZwarteSitemap(PracaBppSitemap):
    klass = Wydawnictwo_Zwarte


class Praca_DoktorskaSitemap(PracaBppSitemap):
    klass = Praca_Doktorska
    jednostka_lookup = "jednostka"


class Praca_HabilitacyjnaSitemap(PracaBppSitemap):
    klass = Praca_Habilitacyjna
    jednostka_lookup = "jednostka"


class PatentSitemap(PracaBppSitemap):
    klass = Patent


def zbuduj_sekcje(uczelnia=None):
    """Sekcje mapy strony: ``{nazwa: Sitemap}`` (por. ``BppSitemap``)."""
    sekcje = {
        "jednostka": JednostkaSitemap(uczelnia),
        "uczelnia": UczelniaSitemap(uczelnia),
    }
    for litera in "aąbcćdefghijklłmnńoópqrsśtuvwxyzźż":
        for label, klasa in [
            ("wydawnictwo-zwarte", Wydawnictwo_ZwarteSitemap),
            ("wydawnictwo-ciagle", Wydawnictwo_CiagleSitemap),
            ("praca-doktorska", Praca_DoktorskaSitemap),
            ("praca-habilitacyjna", Praca_HabilitacyjnaSitemap),
            ("autor", AutorSitemap),
            ("patent", PatentSitemap),
        ]:
            sekcje[label + "-" + litera] = klasa(litera, uczelnia)
    return sekcje


django_bpp_sitemaps = zbuduj_sekcje()
