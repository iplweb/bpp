"""Strona jednostki oraz indeksy jednostek i wydziałów."""

from django.db.models import Count
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.translation import gettext
from django.views.generic import DetailView

from bpp.context_processors.uczelnia import uczelnia as kontekst_uczelni
from bpp.models import Jednostka, Uczelnia
from bpp.nazwy import lemat
from bpp.permissions import moze_wprowadzac_dane
from bpp.seo import (
    StronaSeo,
    adres_strony,
    bez_pustych,
    odnosnik_uczelni,
    tekst_seo,
)
from bpp.stary_slug import PrzekierowanieZeStaregoSlugaMixin, obiekt_po_starym_slugu
from bpp.templatetags.odmiana import odmien_tag
from bpp.util import ror, safe_opis_html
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


def opis_seo(nazwa, uczelnia, zdanie):
    """Opis strony: „nazwa — uczelnia. Zdanie.” (bez uczelni, gdy nieznana)."""
    if uczelnia is not None:
        nazwa = f"{nazwa} — {uczelnia.nazwa_wyswietlana}"
    return f"{nazwa}. {zdanie}"


def seo_listy(
    request, kontekst, *, nazwa_url, tytul, okruszek, zdanie, okruszek_litery=""
):
    """Metadane indeksu A–Z (jednostki, wydziały, źródła, wydawcy).

    Adres kanoniczny: ścieżka z literą, a ``page`` tylko od drugiej strony.
    Wynik wyszukiwania wskazuje pierwszą stronę tej samej listy bez frazy.
    """
    sciezka = sciezka_listy = reverse(nazwa_url)
    okruszki = [(okruszek, sciezka_listy)]
    litera = kontekst["wybrana"]
    if litera is not None:
        sciezka = reverse(f"{nazwa_url}_literka", args=(litera,))
        opis_litery = gettext("litera %(wybrana)s") % {"wybrana": litera}
        # Okruszek na stronie jednostek jest małą literą, na pozostałych wielką.
        okruszki.append((okruszek_litery or opis_litery, sciezka))
        tytul += f" - {opis_litery}"

    strona = kontekst.get("page_obj")
    if strona is not None and strona.number > 1 and not kontekst["flt"]:
        sciezka += f"?page={strona.number}"
        tytul += " - " + gettext("strona %(numer)s") % {"numer": strona.number}

    seo = StronaSeo(
        request,
        tytul=tytul,
        opis=opis_seo(tytul, Uczelnia.objects.get_for_request(request), zdanie),
        sciezka=sciezka,
        okruszki=okruszki,
    )
    seo.wezly.append(
        {
            "@type": "CollectionPage",
            "@id": seo.url,
            "url": seo.url,
            "name": seo.tytul,
            "description": seo.opis,
        }
    )
    return seo


def _wezel_jednostki(request, jednostka):
    """Skrócony węzeł jednostki; ``@id`` wspólny dla wszystkich stron."""
    url = adres_strony(request, jednostka.get_absolute_url())
    return {
        "@type": "Organization",
        "@id": f"{url}#jednostka",
        "name": tekst_seo(jednostka.nazwa_wyswietlana),
        "url": url,
    }


def seo_jednostki(request, jednostka):
    """Metadane strony jednostki — wyłącznie dane dla anonima,
    także gdy ogląda ją redaktor (widzi on też jednostki ukryte)."""
    if not jednostka.widoczna:
        # Widzi ją tylko redaktor, a szablon dodaje ``noindex`` — bez JSON-LD.
        nazwa = str(jednostka)
        return StronaSeo(
            request, tytul=nazwa, opis=nazwa, sciezka=jednostka.get_absolute_url()
        )

    uczelnia = Uczelnia.objects.get_for_request(request)
    if uczelnia is not None and (
        jednostka.uczelnia_id != uczelnia.pk
        or uczelnia.obca_jednostka_id == jednostka.pk
    ):
        # Jednostka innej uczelni albo zbiorcza „obca jednostka”.
        uczelnia = None

    sciezka = jednostka.get_absolute_url()
    tytul = jednostka.nazwa_publiczna
    okruszki = []
    wydzial = jednostka.wydzial
    if wydzial is not None:
        if wydzial.widoczna and wydzial.uczelnia_id == jednostka.uczelnia_id:
            if uczelnia is not None and uczelnia.uzywaj_wydzialow:
                okruszki.append((str(wydzial), wydzial.get_absolute_url()))
        elif wydzial.widoczna:
            # Wydział innej uczelni — bez jego skrótu.
            tytul = jednostka.nazwa_wyswietlana
    okruszki.append((tytul, sciezka))

    nadrzedny = odnosnik_uczelni(request, uczelnia) if uczelnia is not None else None
    jednostka_nadrzedna = najblizsza_widoczna_nadrzedna(jednostka)
    if jednostka_nadrzedna is not None:
        nadrzedny = bez_pustych(
            {
                **_wezel_jednostki(request, jednostka_nadrzedna),
                "parentOrganization": nadrzedny,
            }
        )

    adres_ror = (
        ror.normalizuj(jednostka.ror_id) if ror.poprawny(jednostka.ror_id) else ""
    )
    wezel = bez_pustych(
        {
            **_wezel_jednostki(request, jednostka),
            "alternateName": tekst_seo(jednostka.skrot),
            # Strona pokazuje telefon, a adresu e-mail i WWW jednostki nie.
            "telephone": tekst_seo(jednostka.telefon),
            "identifier": adres_ror
            and {"@type": "PropertyValue", "propertyID": "ROR", "value": adres_ror},
            "sameAs": adres_ror,
            "parentOrganization": nadrzedny,
        }
    )

    opis = ""
    if jednostka.pokazuj_opis and jednostka.opis_wyswietlany:
        opis = tekst_seo(safe_opis_html(jednostka.opis_wyswietlany))
    return StronaSeo(
        request,
        tytul=tytul,
        opis=opis
        or opis_seo(
            jednostka.nazwa_wyswietlana,
            uczelnia,
            gettext("Pracownicy i publikacje naukowe."),
        ),
        sciezka=sciezka,
        okruszki=okruszki,
        wezly=[wezel],
    )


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
        request = getattr(self, "request", None)
        if request is not None:
            ctx["seo"] = seo_jednostki(request, jednostka)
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

    def nazwa_indeksu(self):
        """Lemat z context processora — jest w cache'u, bez zapytania."""
        return kontekst_uczelni(self.request)["nazwa_jednostki"]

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
        # Osobna zmienna, NIE nadpisanie ``nazwa_jednostki`` z context
        # processora — tę czyta też menu „przeglądaj” (top_bar.html), którego
        # pozycja „jednostki” ma zostać „jednostkami” także w indeksie wydziałów.
        context["nazwa_indeksu"] = nazwa = self.nazwa_indeksu()
        context["seo"] = seo_listy(
            self.request,
            context,
            nazwa_url=self.browse_url_name,
            tytul=gettext("Indeks %(nazwy_indeksu)s")
            % {"nazwy_indeksu": odmien_tag(nazwa, "dopelniacz", liczba="mnoga")},
            okruszek=odmien_tag(nazwa, "mianownik", liczba="mnoga"),
            zdanie=gettext("Struktura organizacyjna, pracownicy i publikacje naukowe."),
        )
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

    def nazwa_indeksu(self):
        return lemat("WYDZIAL")
