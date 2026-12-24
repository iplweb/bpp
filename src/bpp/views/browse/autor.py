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
from bpp.permissions import moze_wprowadzac_dane
from bpp.rekord_usuniety import RekordUsunietyDetailMixin, kosz_modelu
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
