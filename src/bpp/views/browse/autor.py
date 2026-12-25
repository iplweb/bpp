"""Strona autora i indeks autorów."""

import re
from functools import partial

from django.db.models import Exists, OuterRef
from django.db.models.query_utils import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.generic import DetailView

from bpp.models import Autor, Uczelnia
from bpp.models.autor import widoczni_w_indeksie_autorow
from bpp.models.fields import OpcjaWyswietlaniaField
from bpp.models.identyfikator_autora import (
    KLUCZ_ORCID,
    Typ_Identyfikatora_Autora,
    parsuj_kolejnosc,
)
from bpp.permissions import moze_wprowadzac_dane
from bpp.profil_autora import KLUCZ_AFILIACJA, KLUCZ_WIZYTOWKA
from bpp.rekord_usuniety import RekordUsunietyDetailMixin, kosz_modelu
from bpp.seo import StronaSeo, adres_strony, bez_pustych, odnosnik_uczelni, tekst_seo
from bpp.stary_slug import PrzekierowanieZeStaregoSlugaMixin
from bpp.util.ukryte_statusy import widoczni_autorzy
from bpp.views.browse.browser import Browser
from bpp.views.browse.liczby_prac import TYPY, liczby_prac_autora
from bpp.views.cache_publiczny import cache_publiczny
from django_bpp.csp import NAGLOWEK_DODATKOW

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse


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


def _nazwa_do_metadanych(autor):
    """``str(autor)`` bez poprzednich nazwisk.

    Nagłówek strony może je pokazywać (``pokazuj_poprzednie_nazwiska``), ale
    do Open Graph, opisu i JSON-LD nie trafiają nigdy (``<title>`` jest taki
    sam jak nagłówek strony).
    """
    nazwa = str(autor)
    if autor.poprzednie_nazwiska and autor.pokazuj_poprzednie_nazwiska:
        nazwa = nazwa.replace(f" ({autor.poprzednie_nazwiska})", "", 1)
    return nazwa


def _okruszki_autora(autor):
    return [
        (_("Autorzy"), reverse("bpp:browse_autorzy")),
        (_nazwa_do_metadanych(autor), autor.get_absolute_url()),
    ]


def _orcid_widoczny(uczelnia):
    """Czy uczelnia nie schowała ORCID-u na stronie autora — ta sama reguła
    co ``typy_w_kolejnosci``, ale bez zapytania, gdy nic nie jest schowane."""
    schowane = [
        pk
        for pk, widoczny in parsuj_kolejnosc(
            getattr(uczelnia, "kolejnosc_identyfikatorow_autora", None)
        )
        if not widoczny
    ]
    return not (
        schowane
        and Typ_Identyfikatora_Autora.objects.filter(
            pk__in=schowane, klucz_systemowy=KLUCZ_ORCID
        ).exists()
    )


def _tytul_przed_i_po(autor):
    """Tytuł naukowy jako ``(honorificPrefix, honorificSuffix)``.

    Polski skrót („prof. dr hab.”) strona pokazuje po nazwisku, ale jest to
    tytuł poprzedzający imię; angielskie skróty mają podział w słowniku.
    """
    if autor.tytul is None:
        return "", ""
    przed, po = autor.tytul.skroty_przy_nazwisku()
    if not przed and po == autor.tytul.skrot:
        return po, ""
    return przed, po


def _seo_autora(request, autor, uczelnia, sekcje):
    """Metadane strony autora: ``ProfilePage`` z osobą (``Person``).

    ``sekcje`` to klucze sekcji profilu włączonych w układzie uczelni. Każda
    dana ma ten sam warunek co w szablonie strony (``browse/autor.html``
    i ``browse/autor_sekcje/``). E-maila, telefonu, dat, płci i poprzednich
    nazwisk nie podajemy nigdy.
    """
    nazwisko = tekst_seo(f"{autor.imiona} {autor.nazwisko}")
    kto = [nazwisko]

    # Jak ``autor_sekcje/jednostka.html``.
    jednostka = autor.aktualna_jednostka if KLUCZ_AFILIACJA in sekcje else None
    if (
        jednostka is not None
        and uczelnia is not None
        and jednostka.pk == uczelnia.obca_jednostka_id
    ):
        jednostka = None

    # Uczelnia tylko przy aktualnej jednostce tej uczelni: profil mają też
    # byli pracownicy i osoby z jednostek innej uczelni tej samej instalacji.
    pracuje_tutaj = (
        jednostka is not None
        and uczelnia is not None
        and jednostka.uczelnia_id == uczelnia.pk
    )
    afiliacje = []
    if jednostka is not None:
        kto.append(jednostka.nazwa_wyswietlana)
        adres_jednostki = adres_strony(request, jednostka.get_absolute_url())
        afiliacje.append(
            {
                "@type": "Organization",
                # Ten sam ``@id`` co na stronie jednostki.
                "@id": f"{adres_jednostki}#jednostka",
                "name": tekst_seo(jednostka.nazwa_wyswietlana),
                "url": adres_jednostki,
            }
        )
    if pracuje_tutaj:
        kto.append(uczelnia.nazwa_wyswietlana)
        afiliacje.append(odnosnik_uczelni(request, uczelnia))

    dane_opisu = {"kto": ", ".join(kto)}
    if pracuje_tutaj:
        opis = _("%(kto)s: publikacje naukowe w bibliografii uczelni.") % dane_opisu
    elif uczelnia is not None:
        opis = _(
            "%(kto)s: publikacje naukowe w bibliografii uczelni: %(uczelnia)s."
        ) % {
            **dane_opisu,
            "uczelnia": uczelnia.nazwa_wyswietlana,
        }
    else:
        opis = _("%(kto)s: publikacje naukowe.") % dane_opisu

    # Jak ``autor_sekcje/zdjecie.html``.
    zdjecie = autor.zdjecie.url if KLUCZ_WIZYTOWKA in sekcje and autor.zdjecie else ""

    seo = StronaSeo(
        request=request,
        tytul=_nazwa_do_metadanych(autor),
        opis=opis,
        sciezka=autor.get_absolute_url(),
        okruszki=_okruszki_autora(autor),
        typ_og="profile",
        obraz=zdjecie,
    )

    przed, po = _tytul_przed_i_po(autor)
    osoba = {
        "@type": "Person",
        "@id": f"{seo.url}#osoba",
        "name": nazwisko,
        "givenName": tekst_seo(autor.imiona),
        "familyName": tekst_seo(autor.nazwisko),
        "honorificPrefix": tekst_seo(przed),
        "honorificSuffix": tekst_seo(po),
        "url": seo.url,
        "image": seo.obraz,
        "affiliation": afiliacje,
    }
    # Jak w nagłówku ``browse/autor.html``.
    funkcja = autor.aktualna_funkcja
    if funkcja is not None and funkcja.pokazuj_za_nazwiskiem:
        osoba["jobTitle"] = tekst_seo(funkcja)
    # Jak ``autor_sekcje/identyfikatory.html``.
    if autor.orcid and KLUCZ_AFILIACJA in sekcje and _orcid_widoczny(uczelnia):
        adres_orcid = f"https://orcid.org/{autor.orcid}"
        osoba["identifier"] = {
            "@type": "PropertyValue",
            "propertyID": "ORCID",
            "value": autor.orcid,
            "url": adres_orcid,
        }
        osoba["sameAs"] = [adres_orcid]

    seo.wezly = [
        {
            "@type": "ProfilePage",
            "@id": seo.url,
            "url": seo.url,
            "name": seo.tytul,
            "description": seo.opis,
            "mainEntity": bez_pustych(osoba),
        }
    ]
    return seo


def _seo_bez_jsonld(request, autor, tytul, opis):
    """Metadane strony z ``noindex``: tytuł, opis i adres ze slugiem."""
    return StronaSeo(
        request=request, tytul=tytul, opis=opis, sciezka=autor.get_absolute_url()
    )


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
        if request is not None:
            context["seo"] = self._seo(request, uczelnia, context)
        return context

    def _seo(self, request, uczelnia, context):
        # Strona schowana (widzi ją tylko redakcja) i podgląd niezapisanego
        # profilu mają ``noindex`` w szablonie — bez danych strukturalnych.
        if not self.object.pokazuj_strone_autora or context.get("podglad_profilu"):
            nazwa = _nazwa_do_metadanych(self.object)
            return _seo_bez_jsonld(request, self.object, nazwa, nazwa)
        sekcje = {s["klucz"] for s in context["sekcje_profilu"]}
        return _seo_autora(request, self.object, uczelnia, sekcje)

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
        request = getattr(self, "request", None)
        if request is not None:
            # Strona ma ``noindex`` — bez JSON-LD, który opisywałby obcą osobę
            # jako autora uczelni.
            nazwa = _nazwa_do_metadanych(self.object)
            dopisek = _("autor spoza uczelni")
            context["seo"] = _seo_bez_jsonld(
                request,
                self.object,
                tytul=f"{nazwa} ({dopisek})",
                opis=_("%(autor)s: prace napisane z autorami uczelni: %(uczelnia)s.")
                % {
                    "autor": f"{self.object.imiona} {self.object.nazwisko}",
                    "uczelnia": uczelnia.nazwa_wyswietlana,
                },
            )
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
        # Atrapa żądania bez hosta (jak w ``zliczenie_z_cache``): nie ma z czego
        # zbudować adresu kanonicznego.
        if hasattr(self.request, "get_host"):
            context["seo"] = self._seo(uczelnia, context)
        return context

    def _seo(self, uczelnia, context):
        """Metadane indeksu: litera i numer strony w tytule, opisie i adresie.

        Adres kanoniczny to ścieżka (z literą) i ``?page=N`` dla N > 1;
        pozostałe parametry odpadają. Wynik wyszukiwania wskazuje pierwszą
        stronę listy bez wyszukiwania.
        """
        sciezka = reverse("bpp:browse_autorzy")
        okruszki = [(_("Autorzy"), sciezka)]
        tytul = _("Indeks autorów")
        if literka := self.get_literka():
            sciezka = reverse("bpp:browse_autorzy_literka", args=(literka,))
            opis_litery = _("litera %(wybrana)s") % {"wybrana": literka}
            okruszki.append((opis_litery, sciezka))
            tytul += f" - {opis_litery}"

        strona = context.get("page_obj")
        if strona is not None and strona.number > 1 and not self.get_search_string():
            sciezka += f"?page={strona.number}"
            tytul += " - " + _("strona %(numer)s") % {"numer": strona.number}

        # Tytuł na początku opisu: litera i numer strony nie wypadną przy
        # skracaniu, więc podstrony mają różne opisy.
        if uczelnia is not None:
            opis = _("%(tytul)s. Autorzy publikacji naukowych: %(uczelnia)s.") % {
                "tytul": tytul,
                "uczelnia": uczelnia.nazwa_wyswietlana,
            }
        else:
            opis = _("%(tytul)s. Autorzy publikacji naukowych.") % {"tytul": tytul}

        seo = StronaSeo(
            request=self.request,
            tytul=tytul,
            opis=opis,
            sciezka=sciezka,
            okruszki=okruszki,
        )
        seo.wezly = [
            {
                "@type": "CollectionPage",
                "@id": seo.url,
                "url": seo.url,
                "name": seo.tytul,
                "description": seo.opis,
            }
        ]
        return seo
