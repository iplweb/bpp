import re

from django.conf import settings
from django.contrib.auth.mixins import AccessMixin
from django.http import Http404
from django.http.response import FileResponse, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.context import RequestContext
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import translation
from django.utils.functional import SimpleLazyObject, cached_property
from django.utils.http import content_disposition_header, urlencode
from django.utils.translation import gettext as _
from django.views.generic import FormView, TemplateView
from django.views.generic.detail import DetailView
from django_tables2.export.export import TableExport
from flexible_reports.adapters.django_tables2 import as_tablib_databook
from flexible_reports.models.report import Report
from formdefaults.helpers import FormDefaultsMixin

from bpp.const import GR_RAPORTY_WYSWIETLANIE
from bpp.models import Uczelnia
from bpp.util.autor_spoza_uczelni import KOMUNIKAT_RAPORT_AUTORA_SPOZA_UCZELNI
from bpp.util.uczelnia_scope import scope_rekord_do_uczelni
from bpp.views.mixins import UczelniaSettingRequiredMixin

from .captcha import CaptchaDlaNiezalogowanychMixin
from .docx_export import as_docx
from .forms import form_class_dla
from .models import DefinicjaRaportu
from .powrot import z_powrotem
from .poziomy import POZIOMY
from .query_backends import BladZapytaniaZrodlaDanych
from .sortowanie import pola_dla


def zastosuj_filtry_zaawansowane(queryset, params):
    """Zawęża queryset Rekord wg opcjonalnych filtrów zaawansowanych z GET."""

    def _liczba(nazwa):
        try:
            return float(params[nazwa])
        except (KeyError, TypeError, ValueError):
            return None

    zakresy = [
        ("punkty_mnisw_od", "punkty_kbn__gte"),
        ("punkty_mnisw_do", "punkty_kbn__lte"),
        ("if_od", "impact_factor__gte"),
        ("if_do", "impact_factor__lte"),
        ("punktacja_wewnetrzna_od", "punktacja_wewnetrzna__gte"),
        ("punktacja_wewnetrzna_do", "punktacja_wewnetrzna__lte"),
    ]
    for param, lookup in zakresy:
        wartosc = _liczba(param)
        if wartosc is not None:
            queryset = queryset.filter(**{lookup: wartosc})

    if params.get("tylko_punktowane") in ("True", "true", "on", "1"):
        queryset = queryset.filter(punkty_kbn__gt=0)
    return queryset


def _redirect_do_generuj(cleaned_data, pola_zaawansowane):
    """Buduje redirect z formularza do widoku generuj (z parametrami)."""
    params = {
        "_export": cleaned_data["_export"],
        "_tzju": cleaned_data.get("tylko_z_jednostek_uczelni", True),
    }
    for pole in pola_zaawansowane:
        wartosc = cleaned_data.get(pole)
        if wartosc not in (None, "", False):
            params[pole] = wartosc
    querystring = urlencode(params)

    obiekt = cleaned_data.get("obiekt")
    if obiekt is not None:
        prefiks = f"./{obiekt.pk}/{cleaned_data['od_roku']}/{cleaned_data['do_roku']}/"
    else:
        prefiks = f"./{cleaned_data['od_roku']}/{cleaned_data['do_roku']}/"
    return HttpResponseRedirect(f"{prefiks}?{querystring}")


class BaseRaportAuthMixin(UczelniaSettingRequiredMixin):
    """Wspólny mixin - bazowa klasa autoryzująca dostęp do raportów.

    Wymaga ustawienia ``uczelnia_attr`` (flaga ``pokazuj_*`` na obiekcie
    Uczelnia) oraz przynależności do grupy ``GR_RAPORTY_WYSWIETLANIE``.
    Używany dalej przez ``raport_slotow`` (raport slotów autor/zerowy/uczelnia).
    """

    group_required = GR_RAPORTY_WYSWIETLANIE


class BaseGenerujView(TemplateView):
    def get_context_data(self, **kwargs):
        return kwargs


# Górna granica kolumny ``integer`` w PostgreSQL (klucze główne modeli).
MAKS_PK = 2147483647
# Wyłącznie cyfry ASCII: ``str.isdigit()`` i ``\d`` przepuszczają też cyfry
# Unicode („²" — ``int()`` rzuca ValueError; „١٢" — ``int()`` daje 12, czyli
# prawdziwy rekord). 10 cyfr wystarcza na cały zakres ``integer``, a przy
# okazji odcina ValueError z limitu długości konwersji ``int()`` (>4300 cyfr).
PK_WZORZEC = re.compile(r"[0-9]{1,10}")


def _pk_z_parametru(wartosc):
    """Zwraca pk z ręcznie edytowalnego parametru URL albo ``None``.

    ``None`` = brak wstępnego wyboru; dotyczy też liczby spoza zakresu
    ``integer`` — taki pk nie może istnieć, więc nie pytamy bazy.
    """
    wartosc = wartosc.strip()
    if not PK_WZORZEC.fullmatch(wartosc):
        return None
    pk = int(wartosc)
    if pk > MAKS_PK:
        return None
    return pk


class GenerujRaportBase(DetailView):
    template_name = "nowe_raporty/generuj.html"

    @property
    def okres(self):
        if self.kwargs["od_roku"] == self.kwargs["do_roku"]:
            return self.kwargs["od_roku"]
        else:
            return "{}-{}".format(self.kwargs["od_roku"], self.kwargs["do_roku"])

    @property
    def title(self):
        return _("Raport dla %(obiekt)s za %(okres)s") % {
            "obiekt": self.object,
            "okres": self.okres,
        }

    def nazwa_pliku(self, rozszerzenie):
        """Opisowa, bezpieczna nazwa pliku eksportu: '<raport> - <obiekt> - <okres>'."""
        surowa = f"{self.form_title} - {self.object} - {self.okres}"
        # usuń znaki nielegalne w nazwach plików (/, \\, :, *, ?, ", <, >, |)
        bezpieczna = re.sub(r'[\\/:*?"<>|]+', " ", surowa)
        bezpieczna = re.sub(r"\s+", " ", bezpieczna).strip()
        return f"{bezpieczna}.{rozszerzenie}"

    def get_report(self):
        """Definicja flexible_reports.Report. Generyczny widok nadpisuje."""
        return Report.objects.filter(slug=self.report_slug).first()

    def get_form_link_url(self):
        """URL do formularza raportu (breadcrumb). Generyczny widok nadpisuje."""
        return reverse(self.form_link)

    def adres_powrotu(self):
        """Adres bieżącego raportu (z parametrami formularza, bez eksportu)."""
        params = self.request.GET.copy()
        # Powrót ma pokazać raport na ekranie, a nie pobrać plik.
        params.pop("_export", None)
        if params:
            return f"{self.request.path}?{params.urlencode()}"
        return self.request.path

    def zrodla_danych_do_edycji(self, report):
        """Sekcje raportu z odnośnikami „edytuj źródło danych” (FD#448).

        Tylko dla osób, które i tak mogą zmieniać źródła danych w module
        redagowania. Odnośnik niesie adres raportu w parametrze ``powrot``
        — po zapisaniu redaktor wraca do tego samego raportu.
        """
        user = self.request.user
        if report is None or not (
            user.is_staff and user.has_perm("flexible_reports.change_datasource")
        ):
            return []

        powrot = self.adres_powrotu()
        elementy = (
            report.reportelement_set.filter(datasource__isnull=False)
            .select_related("datasource")
            .order_by("position")
        )
        return [
            {
                "sekcja": element.title,
                "zrodlo": element.datasource,
                "url": z_powrotem(
                    reverse(
                        "admin:flexible_reports_datasource_change",
                        args=[element.datasource_id],
                    ),
                    powrot,
                ),
            }
            for element in elementy
        ]

    def get_context_data(self, **kwargs):
        report = self.get_report()

        if report:
            base_queryset = self.get_base_queryset()

            base_queryset = base_queryset.filter(
                rok__gte=self.kwargs["od_roku"], rok__lte=self.kwargs["do_roku"]
            )

            base_queryset = zastosuj_filtry_zaawansowane(
                base_queryset, self.request.GET
            )

            uczelnia = Uczelnia.objects.get_for_request(self.request)
            # Multi-hosted: tylko prace uczelni z domeny (np. autor
            # pracujący w dwóch uczelniach). Przy jednej uczelni — no-op.
            base_queryset = scope_rekord_do_uczelni(base_queryset, uczelnia)
            if uczelnia is not None:
                ukryte_statusy = uczelnia.ukryte_statusy("raporty")
                if ukryte_statusy:
                    base_queryset = base_queryset.exclude(
                        status_korekty_id__in=ukryte_statusy
                    )

            base_queryset = base_queryset.select_related(
                "typ_kbn", "charakter_formalny"
            )

            report.set_base_queryset(base_queryset)

            report.set_context(
                {
                    "obiekt": self.object,
                    "punktuj_monografie": settings.PUNKTUJ_MONOGRAFIE,
                }
            )

            # Wariant sortowania z formularza (FD467). Wołamy setter TYLKO dla
            # wariantu nadpisującego — dla domyślnego zostawiamy ``ColumnOrder``
            # tabeli nietknięty, żeby instalacje, które go sobie przestawiły,
            # zachowały swoją kolejność.
            pola_sortowania = pola_dla(self.request.GET.get("sortowanie"))
            if pola_sortowania:
                report.set_order_by(*pola_sortowania)

        kwargs["report"] = report
        kwargs["osiagniecia_artystyczne"] = self.osiagniecia_artystyczne()
        # Leniwie: lista jest potrzebna tylko stronie HTML, eksport DOCX/XLSX
        # nie płaci za nią zapytaniem.
        kwargs["zrodla_danych"] = SimpleLazyObject(
            lambda: self.zrodla_danych_do_edycji(report)
        )
        kwargs["od_roku"] = self.kwargs["od_roku"]
        kwargs["do_roku"] = self.kwargs["do_roku"]
        kwargs["title"] = self.title
        kwargs["form_link_url"] = self.get_form_link_url()
        kwargs["form_title"] = self.form_title
        return super().get_context_data(**kwargs)

    def osiagniecia_artystyczne(self):
        """Osiągnięcia artystyczne dołączane pod raportem (FD 697) — tylko
        w raporcie autora; ``None`` = sekcji nie ma."""
        return None

    def _osiagniecia_html(self, parent_context):
        osiagniecia = parent_context.get("osiagniecia_artystyczne")
        if not osiagniecia:
            return ""
        return render_to_string(
            "osiagniecia_artystyczne/_raport_docx.html",
            {"osiagniecia_artystyczne": osiagniecia},
        )

    def as_docx_response(self, report, parent_context, filename=None):
        data = as_docx(
            report,
            parent_context,
            dodatkowy_html=self._osiagniecia_html(parent_context),
        )

        if filename is None:
            filename = report.title + ".docx"

        # FileResponse(as_attachment=, filename=) sam ustawia Content-Disposition
        # zgodnie z RFC 6266 (filename* dla znaków spoza ASCII) i Content-Length.
        return FileResponse(
            data,
            as_attachment=True,
            filename=filename,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    def as_xlsx_response(self, report, parent_context, filename=None):
        response = HttpResponse(content_type=TableExport.FORMATS[TableExport.XLSX])
        if filename is None:
            filename = report.title + ".xlsx"

        # poprawne kodowanie nazwy (RFC 6266) - inaczej przeglądarka spada do
        # nazwy z URL-a (sam rok)
        response["Content-Disposition"] = content_disposition_header(
            as_attachment=True, filename=filename
        )

        from bpp.util import sanitize_tablib_dataset

        xlsx = as_tablib_databook(report, parent_context)
        osiagniecia = parent_context.get("osiagniecia_artystyczne")
        if osiagniecia:
            from osiagniecia_artystyczne.eksport import arkusz_osiagniec

            xlsx.add_sheet(arkusz_osiagniec(osiagniecia))

        # Patch dla błędu "Invlaid character / found in sheet title"
        for sheet in xlsx.sheets():
            sheet.title = sheet.title.replace("/", "-")
            sanitize_tablib_dataset(sheet)

        data = xlsx.export(TableExport.XLSX)
        response["Content-Length"] = len(data)
        response.write(data)
        return response

    def render_to_response(self, context, **response_kwargs):
        # Raport jest liczony leniwie, przy renderowaniu szablonu/eksportu —
        # dopiero wtedy wykonują się zapytania źródeł danych. Zapytanie, którego
        # nie da się wykonać (FD#523), pokazujemy jako komunikat, nie 500.
        try:
            response = self._render_raport(context, **response_kwargs)
            if hasattr(response, "render"):
                response.render()
        except BladZapytaniaZrodlaDanych as e:
            context["blad_zrodla_danych"] = e
            return TemplateResponse(
                self.request,
                "nowe_raporty/blad_zrodla_danych.html",
                context,
            )
        return response

    def _render_raport(self, context, **response_kwargs):
        _export = self.request.GET.get("_export")

        # Bez definicji raportu nie ma czego eksportowac - pokaz strone z
        # komunikatem (jak temat 1) zamiast wywalac sie 500 w as_*_response(None).
        if _export in ("docx", "xlsx") and context.get("report") is not None:
            context["request"] = self.request
            parent_context = RequestContext(self.request, context)
            fun = getattr(self, f"as_{_export}_response")
            return fun(
                context["report"], parent_context, filename=self.nazwa_pliku(_export)
            )

        return super().render_to_response(context, **response_kwargs)


# --- Generyczne widoki (data-driven, per DefinicjaRaportu) ------------------


class RaportDostepMixin(AccessMixin):
    """Autoryzacja generycznych widoków przez ``DefinicjaRaportu.widoczny_dla``."""

    @cached_property
    def definicja(self):
        return get_object_or_404(DefinicjaRaportu, slug=self.kwargs["slug"])

    def dispatch(self, request, *args, **kwargs):
        if not self.definicja.widoczny_dla(request):
            if request.user.is_authenticated:
                raise Http404
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)


class RaportFormView(RaportDostepMixin, FormDefaultsMixin, FormView):
    template_name = "nowe_raporty/formularz.html"

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        # formdefaults czyta self.form_class() - dynamiczna klasa per definicja
        self.form_class = form_class_dla(self.definicja)

    def get_form_title(self):
        return self.definicja.nazwa

    def get_form_kwargs(self):
        # Multi-hosted: przekazujemy request do formularza, żeby BaseRaportForm
        # wziął uczelnię z ``request._uczelnia`` (host), a nie zgadywał. Ścieżki
        # bez tego (post_migrate, introspekcja formdefaults) dostają request=None
        # → uczelnia=None (None-tolerant).
        kwargs = super().get_form_kwargs()
        kwargs["request"] = self.request
        return kwargs

    def get_initial(self):
        # FD 669: formdefaults zapisuje w bazie etykiety pól formularza
        # i nadpisuje je, gdy się zmienią. Bez stałego języka każde wejście
        # w wersji angielskiej przepisywałoby etykiety na angielskie (i z
        # powrotem przy polskiej) — reprezentację formularza budujemy po polsku.
        with translation.override(settings.LANGUAGE_CODE):
            initial = super().get_initial()
        cfg = POZIOMY[self.definicja.poziom]
        if cfg.ma_pk and not initial.get("obiekt"):
            # #438: pracujemy na zawężonym querysecie poziomu (dla „wydziału" =
            # widoczne korzenie), nie ``cfg.model.objects.all()`` — inaczej
            # instalacja z 1 wydziałem, ale wieloma jednostkami, gubiła
            # auto-preselekcję ``obiekt`` (count liczył WSZYSTKIE jednostki).
            queryset = cfg.obiekt_queryset(
                Uczelnia.objects.get_for_request(self.request)
            )

            # Wstępny wybór z querystringu — np. „Raport szczegółowy" ze
            # strony autora przekazuje ?obiekt=<pk>, dzięki czemu pole Select2
            # od razu pokazuje wybrany obiekt (autora/jednostkę/wydział).
            # Szukamy w ``queryset``, nie w ``cfg.model`` — pk podrzucony w URL
            # spoza poziomu nie ma prawa przemycić obiektu, którego formularz
            # i tak by nie przyjął (ta sama zasada co w ``get_object``).
            # Tylko liczba: ``obiekt`` to ręcznie edytowalny parametr URL,
            # a ``filter(pk="abc")`` rzuca ValueError (= 500). Śmieć traktujemy
            # jak nieistniejący pk — formularz bez wstępnego wyboru.
            pk = _pk_z_parametru(self.request.GET.get("obiekt", ""))
            if pk is not None:
                initial["obiekt"] = queryset.filter(pk=pk).first()

            if not initial.get("obiekt") and queryset.count() == 1:
                initial["obiekt"] = queryset.first()
        return initial

    def form_valid(self, form):
        return _redirect_do_generuj(
            form.cleaned_data, getattr(form, "POLA_PRZEKAZYWANE", [])
        )

    def get_context_data(self, **kwargs):
        kwargs["title"] = self.definicja.nazwa_wyswietlana
        kwargs["report"] = self.definicja.report
        kwargs["report_slug"] = self.definicja.report.slug
        kwargs["report_title"] = self.definicja.nazwa
        return super().get_context_data(**kwargs)


class RaportGenerujView(
    RaportDostepMixin, CaptchaDlaNiezalogowanychMixin, GenerujRaportBase
):
    def get_report(self):
        return self.definicja.report

    @property
    def form_title(self):
        return self.definicja.nazwa_wyswietlana

    def get_form_link_url(self):
        return reverse("nowe_raporty:raport_form", args=[self.definicja.slug])

    def get_object(self, queryset=None):
        cfg = POZIOMY[self.definicja.poziom]
        if cfg.ma_pk:
            # #438: pobieramy z zawężonego querysetu poziomu (dla „wydziału" =
            # widoczne korzenie), nie z ``cfg.model`` — inaczej generujący URL
            # przyjąłby DOWOLNY pk Jednostki (walidacja jest tylko na polu
            # formularza, a bookmark celuje wprost w URL generowania).
            pk = _pk_z_parametru(self.kwargs["pk"])
            if pk is None:
                # Wzorzec w urls.py przepuszcza 10 cyfr — powyżej zakresu
                # ``integer`` rekord nie może istnieć.
                raise Http404
            obiekt = get_object_or_404(
                cfg.obiekt_queryset(Uczelnia.objects.get_for_request(self.request)),
                pk=pk,
            )
            if (
                self.definicja.poziom == DefinicjaRaportu.POZIOM_AUTOR
                and obiekt.jest_spoza_uczelni(
                    Uczelnia.objects.get_for_request(self.request)
                )
            ):
                # FD#640: wejście wprost z adresu (zakładka) — ta sama zasada
                # co w formularzu: raportu dla autora spoza uczelni nie ma.
                raise Http404(
                    KOMUNIKAT_RAPORT_AUTORA_SPOZA_UCZELNI.format(autor=obiekt)
                )
            return obiekt
        return Uczelnia.objects.get_for_request(self.request)

    def osiagniecia_artystyczne(self):
        if self.definicja.poziom != DefinicjaRaportu.POZIOM_AUTOR:
            return None
        from osiagniecia_artystyczne.widocznosc import osiagniecia_do_raportu

        return list(
            osiagniecia_do_raportu(
                self.request,
                self.object,
                self.kwargs["od_roku"],
                self.kwargs["do_roku"],
            )
        )

    def get_base_queryset(self):
        cfg = POZIOMY[self.definicja.poziom]
        tylko = self.request.GET.get("_tzju", "True") == "True"
        return cfg.base_queryset(self.object, tylko)
