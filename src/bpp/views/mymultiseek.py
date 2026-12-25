import hashlib
import json
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.cache import cache
from django.db.models import Count, Sum
from django.http import (
    HttpResponseBadRequest,
    HttpResponseNotFound,
    JsonResponse,
)
from django.shortcuts import redirect
from django.utils import translation
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.views.generic import View
from multiseek.logic import (
    ParseError,
    UnknownField,
    UnknownOperation,
    get_max_fields,
    get_registry,
)
from multiseek.models import SearchForm
from multiseek.views import (
    MULTISEEK_SESSION_KEY,
    MULTISEEK_SESSION_KEY_REMOVED,
    MultiseekFormPage,
    MultiseekResults,
    MultiseekSaveForm,
    manually_add_or_remove,
)

from bpp.models import Uczelnia
from bpp.multiseek_registry import registry as multiseek_registry
from bpp.multiseek_registry.dawne_etykiety import popraw_formularz
from bpp.multiseek_registry.djangoql_export import (
    KOMUNIKAT_ELEMENT_ZA_DLUGI,
    KOMUNIKAT_FORMULARZ_ZA_DLUGI,
    KOMUNIKAT_WARTOSC_ZA_DLUGA,
    KOMUNIKAT_ZAPYTANIE_ZA_DLUGIE,
    MAKS_DLUGOSC_ELEMENTU,
    MAKS_DLUGOSC_WARTOSCI,
    MAKS_DLUGOSC_ZAPYTANIA,
    MAKS_ROZMIAR_FORMULARZA,
    multiseek_form_to_djangoql,
    za_dluga_wartosc,
    za_dlugi_element,
)
from bpp.permissions import moze_wprowadzac_dane
from bpp.pivot import rejestr_multiseeka
from bpp.util.uczelnia_scope import scope_rekord_do_uczelni
from bpp.views.cache_publiczny import generacja
from bpp.views.multiseek_export import (
    EXTRA_TYPES,
    MULTISEEK_DEFAULT_REPORT_TITLE,
    MULTISEEK_EXPORT_DANE_FIELDS,
    MULTISEEK_EXPORT_HEADERS,  # noqa: F401 - re-eksport, uzywane w testach
    MULTISEEK_EXPORT_OPIS_FIELDS,
    MULTISEEK_EXPORT_XLSX_HEADERS,  # noqa: F401 - re-eksport, uzywane w testach
    XLSX_WORKSHEET_TITLE_MAX_LENGTH,  # noqa: F401 - re-eksport, uzywane w testach
    bibtex_export_response,
    csv_export_response,
    document_export_response,
    plain_multiseek_report_title,
    xlsx_export_response,
)
from bpp.views.zapytanie import WprowadzanieDanychOrSuperuserMixin

logger = logging.getLogger(__name__)

MULTISEEK_EXPORT_MAX_ROWS = 5000

# TTL cache agregatów wyników (count + sumy) — patrz get_context_data.
MULTISEEK_AGGREGATE_CACHE_TIMEOUT = 30 * 60
MULTISEEK_REPORT_TITLE_SESSION_KEY = "MULTISEEK_TITLE"

# Tabele/widoki złączane przez filtry multiseeka na relacjach "do wielu"
# (autorzy, bazy zewnętrzne). Ich JOIN może zwielokrotnić wiersze Rekordu
# (jeden rekord × N autorów / N baz) → wtedy potrzebny distinct(). Wykrywamy
# je po REALNYCH nazwach tabel w zapytaniu (query.alias_map), a NIE po
# substringu w tekście SQL — poprzednie podejście było kruche: zależne od
# aliasów i formatowania generowanego SQL-a.
MULTISEEK_MNOZACE_ZLACZENIA = frozenset({"bpp_autorzy_mat", "bpp_zewnetrzne_bazy_view"})


KOMUNIKAT_FORMULARZ_WYCZYSZCZONY = _(
    "Zapamiętanego formularza wyszukiwania nie udało się odtworzyć (zawierał "
    "pole, którego nie ma już w wyszukiwarce), więc został wyczyszczony. "
    "Ustaw kryteria wyszukiwania ponownie."
)


KOMUNIKAT_FORMULARZ_USZKODZONY = _(
    "Formularza wyszukiwania nie udało się odczytać (dane były uszkodzone), "
    "więc został wyczyszczony. Ustaw kryteria wyszukiwania ponownie."
)

KOMUNIKAT_FORMULARZ_ZA_DUZY = _(
    "Formularz wyszukiwania miał więcej warunków, niż pozwala wyszukiwarka "
    "(najwyżej {limit}), więc nie został użyty. Ustaw kryteria wyszukiwania "
    "ponownie."
)

KOMUNIKAT_POMINIETE_POLA = _(
    "Z zapamiętanego formularza wyszukiwania usunięto warunki na polach, "
    "które nie są tu dostępne: {pola}. Sprawdź kryteria wyszukiwania."
)


def _bez_warunkow_na_polach(galaz, pola):
    """Kopia (zagnieżdżonej) listy warunków formularza bez warunków na polach
    o etykietach z ``pola`` oraz zbiór usuniętych etykiet. Pierwszy warunek
    w każdej grupie nie ma operatora łączącego (``prev_op``) — po usunięciu
    poprzedników ustawiamy go na ``None``, jak robi to sam formularz."""
    wynik, usuniete = [], set()
    for element in galaz:
        if isinstance(element, list):
            podgalaz, z_podgalezi = _bez_warunkow_na_polach(element, pola)
            wynik.append(podgalaz)
            usuniete |= z_podgalezi
        elif isinstance(element, dict) and element.get("field") in pola:
            usuniete.add(element["field"])
        else:
            wynik.append(element)
    # wynik[0] to operator grupy (albo None dla ramki głównej), nie warunek.
    if usuniete and len(wynik) > 1 and isinstance(wynik[1], dict):
        wynik[1] = {**wynik[1], "prev_op": None}
    return wynik, usuniete


def usun_niedostepne_pola(dane_json, request):
    """Formularz multiseek (tekst JSON) bez warunków na polach, które są
    w rejestrze, ale nie są dostępne dla tego żądania (niepubliczne dla
    anonimowego, wyłączone w ustawieniach uczelni). Zwraca parę
    ``(nowy JSON, usunięte etykiety)`` albo ``None``, gdy nie ma czego usuwać
    albo tekst nie jest formularzem.

    Formularz w sesji mógł powstać z zapisanego formularza innego
    użytkownika albo przed zmianą widoczności pól. JavaScript strony nie zna
    takiego pola, więc odtworzenie formularza się wysypywało
    (BPP-FRONTEND-3D/3E), a wyniki szukały po polu, którego użytkownik nie
    widzi. Pola zupełnie nieznane zostają — tymi zajmuje się
    :class:`FormularzZSesjiMixin` (``UnknownField``)."""
    if not isinstance(dane_json, str):
        return None
    try:
        dane = json.loads(dane_json)
    except ValueError:
        return None
    if not isinstance(dane, dict) or not isinstance(dane.get("form_data"), list):
        return None

    dostepne = {str(pole.label) for pole in multiseek_registry.get_fields(request)}
    niedostepne = {str(pole.label) for pole in multiseek_registry.fields} - dostepne
    if not niedostepne:
        return None

    form_data, usuniete = _bez_warunkow_na_polach(dane["form_data"], niedostepne)
    if not usuniete:
        return None
    dane["form_data"] = form_data
    return json.dumps(dane), usuniete


# Formularz wyszukiwarki ma kilka poziomów grup; głębsze zagnieżdżenie to
# spreparowane dane (rekurencja parsera multiseek → RecursionError).
MAKS_ZAGNIEZDZENIE_FORMULARZA = 32


def _grupa_poprawna(grupa, glebokosc=0):
    """Czy ``grupa`` ma kształt, którego oczekuje parser multiseek: lista
    ``[operator, element, …]``, gdzie operator to tekst albo ``None``,
    a element to podgrupa albo warunek ``{"field", "operator", "value"}``
    (``prev_op`` opcjonalny: tekst albo ``None``)."""
    if glebokosc > MAKS_ZAGNIEZDZENIE_FORMULARZA or not isinstance(grupa, list):
        return False
    if not grupa:
        return True
    if grupa[0] is not None and not isinstance(grupa[0], str):
        return False
    for element in grupa[1:]:
        if isinstance(element, list):
            if not _grupa_poprawna(element, glebokosc + 1):
                return False
        elif isinstance(element, dict):
            if not (
                isinstance(element.get("field"), str)
                and isinstance(element.get("operator"), str)
                and "value" in element
                and (
                    element.get("prev_op") is None
                    or isinstance(element["prev_op"], str)
                )
            ):
                return False
        else:
            return False
    return True


def _liczba_warunkow(grupa):
    """Liczba warunków (słowników) w grupie formularza, łącznie
    z zagnieżdżonymi grupami. Zakłada strukturę sprawdzoną przez
    ``_grupa_poprawna``."""
    return sum(
        _liczba_warunkow(element) if isinstance(element, list) else 1
        for element in grupa[1:]
    )


def _za_duzo_warunkow_w_danych(dane):
    """Jak ``za_duzo_warunkow``, ale dla formularza już zdekodowanego
    z JSON-a (słownik albo starszy zapis: sama lista warunków)."""
    if isinstance(dane, list):
        dane = {"form_data": dane}
    if not isinstance(dane, dict) or not _grupa_poprawna(dane.get("form_data")):
        return False
    return _liczba_warunkow(dane["form_data"]) > get_max_fields()


def za_duzo_warunkow(dane_json):
    """Czy czytelny formularz (tekst JSON) ma więcej warunków niż
    ``MULTISEEK_MAX_FIELDS`` (multiseek 0.11.3+). Limit biblioteki sprawdza
    ``validate_form_data`` tylko dla formularza wysłanego z przeglądarki —
    formularz z sesji (zapisany przed aktualizacją, ułożony przez BPP)
    i wczytany zapisany formularz (``bpp_load_form``) omijały go."""
    if not isinstance(dane_json, str):
        return False
    try:
        dane = json.loads(dane_json)
    except (ValueError, RecursionError):
        return False
    return _za_duzo_warunkow_w_danych(dane)


def _dane_czytelne(dane):
    """Jak ``formularz_czytelny``, ale dla formularza już zdekodowanego
    z JSON-a — bez ponownego parsowania tekstu."""
    if not isinstance(dane, dict):
        return False
    if "form_data" in dane:
        if not _grupa_poprawna(dane["form_data"]):
            return False
        if _liczba_warunkow(dane["form_data"]) > get_max_fields():
            return False
    return dane.get("ordering") is None or isinstance(dane["ordering"], dict)


def formularz_czytelny(dane_json):
    """Czy tekst formularza wyszukiwarki (z POST-u albo z sesji) da się
    odczytać: brak formularza albo obiekt JSON o strukturze, której oczekuje
    multiseek (grupy i warunki w ``form_data``, słownik w ``ordering``).
    Wszystko inne (zepsuty JSON, lista, liczba, ``{"form_data": 5}``, zbyt
    głębokie zagnieżdżenie) kończyłoby się błędem przy każdym kolejnym
    wejściu na wyszukiwarkę, dopóki formularz siedzi w sesji."""
    if dane_json is None:
        return True
    if not isinstance(dane_json, str):
        return False
    try:
        dane = json.loads(dane_json)
    except (ValueError, RecursionError):
        return False
    return _dane_czytelne(dane)


def komunikat_nieczytelnego_formularza(dane_json):
    """Komunikat dla formularza odrzuconego przez ``formularz_czytelny``."""
    if za_duzo_warunkow(dane_json):
        return KOMUNIKAT_FORMULARZ_ZA_DUZY.format(limit=get_max_fields())
    return str(KOMUNIKAT_FORMULARZ_USZKODZONY)


def _zglos_pominiete_pola(request, usuniete):
    messages.warning(
        request,
        KOMUNIKAT_POMINIETE_POLA.format(
            pola=", ".join(f"„{pole}”" for pole in sorted(usuniete))
        ),
    )


def _domyslne_tytuly():
    """Domyślny tytuł wyników we wszystkich językach interfejsu."""
    wynik = set()
    for kod, _nazwa in settings.LANGUAGES:
        with translation.override(kod):
            wynik.add(gettext("Rezultat wyszukiwania"))
    return wynik


class FormularzZSesjiMixin:
    """Bieżący formularz wyszukiwarki siedzi w sesji i pamięta pola po
    etykiecie (FD#527).

    1. Dawne etykiety pól (``bpp.multiseek_registry.dawne_etykiety``) są
       przed użyciem zamieniane na obecne — w samej sesji, żeby zgadzały się
       także z listą pól, którą dostaje JavaScript formularza.
    2. Warunki na polach niedostępnych dla tego użytkownika są usuwane
       (``usun_niedostepne_pola``), z komunikatem.
    3. Formularz, którego mimo to nie da się odczytać (nieznane pole,
       nieznana operacja, zepsuta struktura, uszkodzony JSON), nie kończy się
       błędem 500 bez wyjścia: czyścimy go i wracamy do pustej wyszukiwarki z komunikatem.
    """

    def _popraw_formularz_w_sesji(self):
        _usun_nieprawidlowe_usuniete(self.request)

        poprawiony = popraw_formularz(self.request.session.get(MULTISEEK_SESSION_KEY))
        if poprawiony is not None:
            self.request.session[MULTISEEK_SESSION_KEY] = poprawiony

        bez_niedostepnych = usun_niedostepne_pola(
            self.request.session.get(MULTISEEK_SESSION_KEY), self.request
        )
        if bez_niedostepnych is not None:
            self.request.session[MULTISEEK_SESSION_KEY] = bez_niedostepnych[0]
            _zglos_pominiete_pola(self.request, bez_niedostepnych[1])

    def _wyczysc_formularz(self, request, komunikat=KOMUNIKAT_FORMULARZ_WYCZYSZCZONY):
        for klucz in (MULTISEEK_SESSION_KEY, MULTISEEK_SESSION_KEY_REMOVED):
            request.session.pop(klucz, None)
        messages.warning(request, komunikat)
        return redirect("multiseek:index")

    def dispatch(self, request, *args, **kwargs):
        if not formularz_czytelny(request.session.get(MULTISEEK_SESSION_KEY)):
            logger.warning("Wyszukiwarka: uszkodzony formularz w sesji — czyszczę.")
            return self._wyczysc_formularz(
                request,
                komunikat_nieczytelnego_formularza(
                    request.session.get(MULTISEEK_SESSION_KEY)
                ),
            )
        self._popraw_formularz_w_sesji()
        try:
            response = super().dispatch(request, *args, **kwargs)
            if hasattr(response, "render") and not response.is_rendered:
                # Szablon renderuje się leniwie — wyjątek z odtwarzania
                # formularza musi wyjść tutaj, a nie poza ``dispatch``.
                response.render()
            return response
        except (
            UnknownField,
            UnknownOperation,
            ParseError,
            json.JSONDecodeError,
            # Struktura, której nie wyłapał ``formularz_czytelny`` (np. wartość
            # warunku nieprzyjmowana przez pole) — też reset, nie trwałe 500.
            TypeError,
            AttributeError,
            IndexError,
            KeyError,
            RecursionError,
        ):
            logger.warning(
                "Wyszukiwarka: formularz z sesji nie daje się odczytać — czyszczę.",
                exc_info=True,
            )
            return self._wyczysc_formularz(request)


class BppMultiseekFormPage(FormularzZSesjiMixin, MultiseekFormPage):
    """Strona formularza wyszukiwarki odporna na dawne/nieznane etykiety."""


class MyMultiseekResults(FormularzZSesjiMixin, MultiseekResults):
    registry = "bpp.multiseek.registry"

    def post(self, request, *args, **kwargs):
        # ``post`` bazowej klasy zapisuje do sesji formularz z żądania — może
        # pochodzić z karty otwartej przed zmianą etykiet.
        dane = request.POST.get("json")
        # Zepsuty formularz nie trafia do sesji — inaczej każde kolejne wejście
        # na wyszukiwarkę kończyłoby się błędem.
        if not formularz_czytelny(dane):
            return self._wyczysc_formularz(
                request, komunikat_nieczytelnego_formularza(dane)
            )
        poprawiony = popraw_formularz(dane)
        if poprawiony is not None:
            dane = poprawiony
        # Formularz z POST-u mógł przyjść spoza strony wyszukiwarki — bez pól,
        # których ten użytkownik nie widzi.
        bez_niedostepnych = usun_niedostepne_pola(dane, request)
        if bez_niedostepnych is not None:
            dane = bez_niedostepnych[0]
            _zglos_pominiete_pola(request, bez_niedostepnych[1])
        if dane != request.POST.get("json"):
            request.POST = request.POST.copy()
            request.POST["json"] = dane
        return super().post(request, *args, **kwargs)

    def get_queryset(self, only_those_ids=None):
        registry = get_registry(self.registry)
        if only_those_ids is not None:
            qset = registry.get_query_for_model(self.get_multiseek_data())
            if not only_those_ids:
                return qset.none()
            qset = qset.filter(pk__in=only_those_ids)
        else:
            qset = super().get_queryset()

        # Multi-hosted: tylko rekordy uczelni z domeny (przy jednej uczelni
        # w systemie no-op). Dotyczy też eksportów i wydruku usuniętych —
        # wszystkie idą przez tę metodę.
        qset = scope_rekord_do_uczelni(
            qset, Uczelnia.objects.get_for_request(self.request)
        )

        ukryte_statusy = statusy_ukryte_w_wyszukiwarce(self.request)
        if ukryte_statusy:
            qset = qset.exclude(status_korekty_id__in=ukryte_statusy)

        flds = ("id", "opis_bibliograficzny_cache")

        # wycięte z multiseek/views.py, get_context_data
        report_type = registry.get_report_type(
            self.get_multiseek_data(), request=self.request
        )

        if report_type in EXTRA_TYPES:
            qset = qset.select_related("charakter_formalny", "typ_kbn")

            flds = flds + (
                "charakter_formalny",
                "typ_kbn",
                "punkty_kbn",
                "impact_factor",
                "adnotacje",
                "uwagi",
                "punktacja_wewnetrzna",
                "charakter_formalny__nazwa",
                "typ_kbn__nazwa",
                # FD 669: ``__str__`` słowników czyta ``nazwa_en``.
                "charakter_formalny__nazwa_en",
                "typ_kbn__nazwa_en",
                # "zrodlo_lub_nadrzedne",
            )

        ret = qset.only(*flds)

        # DISTINCT tylko gdy zapytanie łączy relację "do wielu", która może
        # zdublować Rekord (jeden rekord × N autorów / N baz zewnętrznych).
        if self._zapytanie_mnozy_wiersze(ret):
            ret = ret.distinct()

        return ret

    @staticmethod
    def _zapytanie_mnozy_wiersze(qs):
        """Czy zapytanie łączy relację do-wielu, która może zdublować Rekord?

        Sprawdzamy REALNE nazwy tabel w złączeniach (``query.alias_map``), nie
        tekst SQL — dzięki temu decyzja o ``distinct()`` nie zależy od aliasów
        ani formatowania generowanego zapytania (poprzednio: substring w
        ``str(query)``). ``alias_map`` mapuje alias → obiekt złączenia; bierzemy
        z niego ``table_name``, więc self-joiny z aliasami T2/T3 też są ujęte.
        """
        tabele = {
            getattr(join, "table_name", None) for join in qs.query.alias_map.values()
        }
        return bool(tabele & MULTISEEK_MNOZACE_ZLACZENIA)

    def get_removed_records(self):
        """Lista ręcznie usuniętych rekordów — tylko te, które oglądający
        może zobaczyć w wynikach. Panel „usunięte ręcznie” renderuje ich opisy,
        więc identyfikator rekordu o ukrytym statusie wpisany do sesji nie może
        odsłonić jego opisu."""
        return widoczne_rekordy(self.request, super().get_removed_records())

    def get_queryset_for_current_mode(self):
        if not self.request.GET.get("print-removed", False):
            return self.get_queryset()

        return self.get_queryset(only_those_ids=self.get_removed_records())

    def _aggregate_cache_key(self):
        """Klucz cache agregatów wyników (count + sumy) — wszystkie wejścia
        wpływające na wynik: formularz multiseek (z report_type
        i ordering), lista wyrzuconych rekordów, tryb print-removed,
        uprawnienia redaktorskie (ukryte statusy) i uczelnia — oraz generacja danych
        z ``cache_publiczny``, żeby zapis rekordu w adminie od razu
        unieważniał liczniki i sumy (bez niej wisiałyby do końca TTL)."""
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        payload = json.dumps(
            [
                self.get_multiseek_data(),
                sorted(str(x) for x in self.get_removed_records()),
                bool(self.request.GET.get("print-removed", False)),
                moze_wprowadzac_dane(self.request.user),
                getattr(uczelnia, "pk", None),
                generacja(),
            ],
            sort_keys=True,
            default=str,
        )
        return "multiseek_agregaty:" + hashlib.sha256(payload.encode()).hexdigest()

    def _ensure_default_title(self):
        """Domyślny tytuł wyniku, jeśli sesja go nie ma (albo jest pusty).
        Wspólne dla ścieżki listy i pivota — inaczej świeża sesja lądująca
        od razu na pivocie nie miałaby bloku tytułu."""
        title = self.request.session.get("MULTISEEK_TITLE")
        if not title or title in _domyslne_tytuly():
            # Domyślny tytuł w bieżącym języku — także gdy w sesji został
            # domyślny tytuł z drugiego języka strony (FD 669).
            self.request.session["MULTISEEK_TITLE"] = gettext("Rezultat wyszukiwania")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data()

        # Menu „Widok” na stronie wyników: rodzaje raportu dostępne dla tego
        # użytkownika (niepubliczne tylko dla zalogowanych).
        ctx["rodzaje_raportu"] = [
            {"id": typ.id, "nazwa": typ.label}
            for typ in get_registry(self.registry).get_report_types(self.request)
        ]

        if ctx.get("report_type") == "pivot":
            from bpp.multiseek_registry import pivot as pivot_mod
            from bpp.pivot.core import DOZWOLONE_NA_STRONIE

            self._ensure_default_title()
            base_qs = self.get_queryset_for_current_mode()
            rejestr = rejestr_multiseeka(self.request.user)
            row_dim, col_dim, metric = rejestr.parse_params(self.request.GET)
            ctx["pivot_dimensions"] = rejestr.DIMENSIONS
            ctx["pivot_metrics"] = pivot_mod.METRICS
            # Wymiary/metryka jawnie w kontekście — pasek selektorów renderuje
            # się też, gdy macierz jest zbyt duża i pivot=None.
            ctx["pivot_row_dim"] = row_dim
            ctx["pivot_col_dim"] = col_dim
            ctx["pivot_metric"] = metric
            # Widok (sortowanie + strona) idzie osobnym parametrem, bo dotyczy
            # prezentacji, nie tego CO policzyć — patrz PivotWidok.
            widok = pivot_mod.parse_widok(self.request.GET)
            ctx["pivot_widok"] = widok
            ctx["pivot_na_stronie_opcje"] = DOZWOLONE_NA_STRONIE
            # Uczciwy licznik dla breadcrumbu: liczba rekordów, które pivot
            # podsumowuje (nie 0).
            ctx["paginator_count"] = base_qs.values("pk").distinct().count()
            try:
                ctx["pivot"] = pivot_mod.zbuduj_pivot(base_qs, row_dim, col_dim, metric)
                # as_table() z widokiem musi powstać tutaj — szablon nie umie
                # wywołać metody z argumentem.
                ctx["pivot_table"] = ctx["pivot"].as_table(widok)
            except pivot_mod.PivotTooLargeError as exc:
                ctx["pivot"] = None
                ctx["pivot_error"] = exc
            return ctx

        qset = self.get_queryset_for_current_mode()
        if self.request.GET.get("print-removed", False):
            ctx["object_list"] = qset
            ctx["print_removed"] = True

        # Agregaty (COUNT + sumy) sa cache'owane, zeby stronicowanie tych
        # samych wynikow nie powtarzalo drogiego skanu (DISTINCT + join do
        # bpp_autorzy_mat) przy kazdej stronie. Kazda zmiana formularza,
        # wyrzucenie rekordu i zapis danych (generacja) zmienia klucz; TTL
        # zostaje tylko na zmiany bez sygnalow (update(), importy, SQL).
        cache_key = self._aggregate_cache_key()
        agregaty = cache.get(cache_key)
        # Wszystkie rekordy zniknely z wynikow w czasie zycia wpisu: pusta
        # lista obok niezerowego licznika to widoczna sprzecznosc (FD#503).
        if agregaty is not None and agregaty["paginator_count"] and not qset.exists():
            agregaty = None
        if agregaty is None:
            if ctx["report_type"] in EXTRA_TYPES:
                # Licznik i sumy jednym skanem — przy DISTINCT + join do
                # bpp_autorzy_mat osobny COUNT podwajalby najdrozsza czesc.
                agregaty = qset.aggregate(
                    Sum("impact_factor"),
                    Sum("liczba_cytowan"),
                    Sum("punkty_kbn"),
                    Sum("index_copernicus"),
                    Sum("punktacja_wewnetrzna"),
                    paginator_count=Count("pk"),
                )
            else:
                agregaty = {"paginator_count": qset.count()}
            cache.set(cache_key, agregaty, MULTISEEK_AGGREGATE_CACHE_TIMEOUT)

        agregaty = dict(agregaty)
        ctx["paginator_count"] = agregaty.pop("paginator_count")
        if ctx["report_type"] in EXTRA_TYPES:
            ctx["sumy"] = agregaty

        ctx["multiseek_export_max_rows"] = MULTISEEK_EXPORT_MAX_ROWS
        object_list = ctx["object_list"]
        object_list.count = lambda *args, **kw: ctx["paginator_count"]

        self._ensure_default_title()

        return ctx


def _multiseek_report_title(request):
    return plain_multiseek_report_title(
        request.session.get(
            MULTISEEK_REPORT_TITLE_SESSION_KEY,
            MULTISEEK_DEFAULT_REPORT_TITLE,
        )
    )


class MyMultiseekExport(LoginRequiredMixin, MyMultiseekResults):
    http_method_names = ["get"]

    # Eksport DANYCH: stałe kolumny, niezależne od report_type.
    DATA_FORMATS = {"csv", "xlsx"}
    # Eksport DOKUMENTU: odwzorowuje aktualny report_type (lista/tabela/bibtex).
    DOCUMENT_FORMATS = {"html", "docx", "bib"}

    def get(self, request, export_format, *args, **kwargs):
        if export_format not in self.DATA_FORMATS | self.DOCUMENT_FORMATS:
            return HttpResponseBadRequest("Nieznany format eksportu.")

        registry = get_registry(self.registry)
        report_type = registry.get_report_type(
            self.get_multiseek_data(), request=request
        )
        if report_type == "pivot":
            # Pivot eksportuje MACIERZ (nie listę rekordów) — cap 5000 na
            # liczbę rekordów źródłowych nie dotyczy rozmiaru wyjścia.
            return self._export_pivot(request, export_format)

        queryset = self.get_queryset_for_current_mode()
        count = queryset.count()
        if count > MULTISEEK_EXPORT_MAX_ROWS:
            return HttpResponseBadRequest(
                "Eksport Multiseek jest dostępny dla maksymalnie "
                f"{MULTISEEK_EXPORT_MAX_ROWS} rekordów."
            )

        report_title = _multiseek_report_title(request)
        if export_format in self.DATA_FORMATS:
            return self._export_data(request, export_format, queryset, report_title)
        return self._export_document(request, export_format, queryset, report_title)

    def _export_pivot(self, request, export_format):
        from bpp.multiseek_registry import pivot as pivot_mod
        from bpp.views.multiseek_export import (
            pivot_csv_export_response,
            pivot_xlsx_export_response,
        )

        if export_format not in {"csv", "xlsx"}:
            return HttpResponseBadRequest(
                "Eksport tabeli krzyżowej dostępny jako XLSX lub CSV."
            )
        base_qs = self.get_queryset_for_current_mode()
        rejestr = rejestr_multiseeka(request.user)
        row_dim, col_dim, metric = rejestr.parse_params(request.GET)
        # Plik ma zawierać CAŁĄ macierz — sortowanie z ekranu przenosimy,
        # ale stronicowanie zdejmujemy (bez_stronicowania()).
        widok = pivot_mod.parse_widok(request.GET).bez_stronicowania()
        try:
            pivot_result = pivot_mod.zbuduj_pivot(base_qs, row_dim, col_dim, metric)
        except pivot_mod.PivotTooLargeError:
            return HttpResponseBadRequest(
                "Tabela krzyżowa jest zbyt duża do wyeksportowania — "
                "zawęź zapytanie lub wybierz mniej liczny wymiar."
            )
        report_title = _multiseek_report_title(request)
        if export_format == "csv":
            return pivot_csv_export_response(pivot_result, request, report_title, widok)
        return pivot_xlsx_export_response(pivot_result, request, report_title, widok)

    def _export_data(self, request, export_format, queryset, report_title):
        wariant = request.GET.get("wariant", "dane")
        if wariant not in {"dane", "opis"}:
            wariant = "dane"
        # opis to format czytelny (raportowy) — CSV opisu nie robimy
        if export_format == "csv":
            wariant = "dane"

        if wariant == "opis":
            queryset = (
                queryset.select_related(None)
                .select_related("charakter_formalny", "typ_kbn")
                .only(*MULTISEEK_EXPORT_OPIS_FIELDS)
            )
            return xlsx_export_response(queryset, request, report_title, "opis")

        queryset = (
            queryset.select_related(None)
            .select_related("zrodlo", "typ_kbn")
            .only(*MULTISEEK_EXPORT_DANE_FIELDS)
        )
        if export_format == "csv":
            return csv_export_response(queryset, request, report_title)
        return xlsx_export_response(queryset, request, report_title, "dane")

    def _export_document(self, request, export_format, queryset, report_title):
        registry = get_registry(self.registry)
        report_type = registry.get_report_type(
            self.get_multiseek_data(), request=request
        )
        if report_type == "bibtex":
            # W widoku BibTeX html/docx degradują do .bib (D3).
            return bibtex_export_response(queryset, report_title)
        if export_format == "bib":
            return HttpResponseBadRequest("BibTeX dostępny tylko w widoku BibTeX.")
        return document_export_response(
            queryset, request, report_type, report_title, export_format
        )


def statusy_ukryte_w_wyszukiwarce(request):
    """PK statusów korekty ukrytych w wynikach wyszukiwarki przed ``request``.

    Kanał ``"multiwyszukiwarka"`` ukrywa rekordy przed wszystkimi poza
    redaktorami (``moze_wprowadzac_dane``: superużytkownik albo grupa
    „wprowadzanie danych”). Samo zalogowanie nie wystarcza — zwykłe konto
    widzi wyniki tak jak anonim.
    """
    if moze_wprowadzac_dane(request.user):
        return []
    uczelnia = Uczelnia.objects.get_for_request(request)
    if uczelnia is None:
        return []
    return list(uczelnia.ukryte_statusy("multiwyszukiwarka"))


def _para_pk(element):
    """PK rekordu z listy „usunięte ręcznie” w sesji jako krotka
    ``(content_type_id, object_id)`` albo ``None``, gdy element nim nie jest.

    W sesji może trafić się coś innego: trasa biblioteki multiseek
    (``remove-from-results/<int>``) zapisywała pojedynczą liczbę."""
    if not isinstance(element, (list, tuple)) or len(element) != 2:
        return None
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in element):
        return None
    return tuple(element)


def widoczne_rekordy(request, pks):
    """Z listy PK rekordów (krotki ``(content_type_id, object_id)``) zostaw
    tylko istniejące i widoczne dla oglądającego w wyszukiwarce. Elementy,
    które nie są parą identyfikatorów, są pomijane."""
    from bpp.models.cache import Rekord

    pks = [pk for pk in map(_para_pk, pks or []) if pk is not None]
    if not pks:
        return []
    qs = scope_rekord_do_uczelni(
        Rekord.objects.filter(pk__in=pks), Uczelnia.objects.get_for_request(request)
    )
    ukryte = statusy_ukryte_w_wyszukiwarce(request)
    if ukryte:
        qs = qs.exclude(status_korekty_id__in=ukryte)
    dozwolone = {tuple(pk) for pk in qs.values_list("pk", flat=True)}
    return [pk for pk in pks if pk in dozwolone]


def _usun_nieprawidlowe_usuniete(request):
    """Z listy „usunięte ręcznie” w sesji usuń elementy, które nie są parą
    identyfikatorów rekordu — biblioteka multiseek przekazuje tę listę wprost
    do ``exclude(pk__in=…)``, więc np. liczba kończyłaby się błędem 500 aż
    do wyczyszczenia formularza. Sesja jest zapisywana tylko przy zmianie."""
    data = request.session.get(MULTISEEK_SESSION_KEY_REMOVED)
    if data is None:
        return
    if not isinstance(data, list):
        request.session.pop(MULTISEEK_SESSION_KEY_REMOVED)
        return
    pary = [_para_pk(x) for x in data]
    if any(pk is None for pk in pary):
        request.session[MULTISEEK_SESSION_KEY_REMOVED] = [
            list(pk) for pk in pary if pk is not None
        ]


def _normalize_session_removed(request):
    # JSONSerializer zamienia tuple → list przy zapisie sesji. Upstream
    # manually_add_or_remove() robi `set(data)` na odczycie, co pada na
    # listach (unhashable). Konwertujemy z powrotem do tuple w pamięci —
    # w ramach tego requestu upstream zobaczy tuple; serializacja z
    # powrotem do listy nastąpi przy zapisie sesji. Elementy, które nie są
    # parą identyfikatorów (np. liczba z trasy biblioteki), odrzucamy.
    data = request.session.get(MULTISEEK_SESSION_KEY_REMOVED)
    if not data:
        return
    if not isinstance(data, list):
        request.session.pop(MULTISEEK_SESSION_KEY_REMOVED)
        return
    normalized = [pk for pk in map(_para_pk, data) if pk is not None]
    if normalized != data:
        request.session[MULTISEEK_SESSION_KEY_REMOVED] = normalized


def _pk_z_adresu(pk):
    """``"<content_type_id>_<object_id>"`` z adresu → krotka albo ``None``."""
    try:
        return _para_pk(tuple(int(x) for x in pk.split("_")))
    except ValueError:
        return None


def _odpowiedz_po_zmianie_listy(odpowiedz_biblioteki):
    """Zwraca świeży obiekt odpowiedzi na każde żądanie.

    Starsze wersje django-multiseek zwracają z ``manually_add_or_remove``
    jeden obiekt odpowiedzi tworzony przy imporcie modułu. Middleware
    (sesja, CSRF) dopisuje do odpowiedzi nagłówki i ciasteczka, więc
    odpowiedź nie może być współdzielona między żądaniami — niezależnie od
    wersji biblioteki tworzymy własną. Błąd (np. 400 po przekroczeniu
    limitu listy) biblioteka tworzy per wywołanie, więc ten przekazujemy.
    """
    if odpowiedz_biblioteki.status_code != 200:
        return odpowiedz_biblioteki
    return JsonResponse({"status": "OK"})


@never_cache
@require_POST
def bpp_remove_by_hand(request, pk):
    """Add a record's PK to a list of manually removed records.

    User, via the web ui, can add or remove a record to a list of records
    removed "by hand". Those records will be explictly removed
    from the search results in the query function. The list of those
    records is cleaned when there is a form reset.
    """
    pk = _pk_z_adresu(pk)
    # Do listy trafiają tylko rekordy, które oglądający może zobaczyć —
    # inaczej panel „usunięte ręcznie” pokazałby opis rekordu ukrytego.
    if pk is None or not widoczne_rekordy(request, [pk]):
        return HttpResponseNotFound()
    _normalize_session_removed(request)
    return _odpowiedz_po_zmianie_listy(manually_add_or_remove(request, pk))


@never_cache
@require_POST
def bpp_remove_from_removed_by_hand(request, pk):
    """Cancel manual record removal (tylko POST)."""
    pk = _pk_z_adresu(pk)
    if pk is None:
        return HttpResponseNotFound()
    _normalize_session_removed(request)
    return _odpowiedz_po_zmianie_listy(manually_add_or_remove(request, pk, add=False))


def _moze_uzyc_formularza(user, sf):
    """Zapisany formularz multiseek: publiczny dla wszystkich, prywatny tylko
    dla właściciela (superuser — każdy)."""
    if sf.public:
        return True
    if not user.is_authenticated:
        return False
    return user.is_superuser or sf.owner_id == user.pk


@never_cache
def bpp_load_form(request, search_form_pk):
    """Nadpisanie ``multiseek.views.load_form``: prywatny formularz może
    wczytać wyłącznie jego właściciel (lub superuser).

    Cudzy prywatny formularz daje tę samą odpowiedź 404 co nieistniejący —
    odpowiedź nie zdradza, czy formularz o danym numerze istnieje.

    Wczytanie zmienia sesję, więc tylko POST (z tokenem CSRF); GET wraca do
    formularza bez zmian."""
    sf = SearchForm.objects.filter(pk=search_form_pk).first()
    if sf is None or not _moze_uzyc_formularza(request.user, sf):
        return HttpResponseNotFound()

    if request.method != "POST":
        return redirect("multiseek:index")

    # Zapisany formularz (np. sprzed limitu warunków w multiseek 0.11.3)
    # przechodzi tę samą kontrolę co formularz z sesji — nieczytelny albo
    # za duży nie trafia do sesji.
    if not formularz_czytelny(sf.data):
        logger.warning(
            "Wyszukiwarka: zapisany formularz %s nie daje się użyć — pomijam.",
            sf.pk,
        )
        messages.warning(request, komunikat_nieczytelnego_formularza(sf.data))
        return redirect("multiseek:index")

    request.session[MULTISEEK_SESSION_KEY] = sf.data
    return redirect("multiseek:index")


@never_cache
def bpp_reenable_removed_by_hand(request):
    """Przywrócenie wszystkich ręcznie usuniętych rekordów (tylko POST; GET
    przechodzi do wyników bez zmian).

    Wraca do podglądu (``live-results``), gdy formularz wysłano z podglądu
    w ramce strony wyszukiwarki, w przeciwnym razie do strony wyników."""
    if request.method != "POST":
        return redirect("multiseek:results")
    request.session[MULTISEEK_SESSION_KEY_REMOVED] = []
    if request.POST.get("podglad"):
        return redirect("live-results")
    return redirect("multiseek:results")


BLAD_FORMULARZ_INNEGO_UZYTKOWNIKA = _(
    "Formularz o tej nazwie należy do innego użytkownika — wybierz inną nazwę."
)


class BppMultiseekSaveForm(MultiseekSaveForm):
    """Nadpisanie ``MultiseekSaveForm``: nie pozwala nadpisać (ani przejąć)
    formularza należącego do innego użytkownika."""

    def get_context_data(self):
        name = self.request.POST.get("name")
        user = self.request.user
        if name and not user.is_superuser:
            istniejacy = SearchForm.objects.filter(name=name).first()
            if istniejacy is not None and istniejacy.owner_id != user.pk:
                return dict(result=str(BLAD_FORMULARZ_INNEGO_UZYTKOWNIKA))
        return super().get_context_data()


class MultiseekToDjangoQLView(WprowadzanieDanychOrSuperuserMixin, View):
    """Tlumaczy biezacy formularz Multiseek (POST 'json') na zapytanie
    DjangoQL nad Rekord. Zwraca {query, warnings, editor_url}."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        raw = request.POST.get("json")
        if not raw:
            return HttpResponseBadRequest("Brak parametru 'json'.")
        # Rozmiar surowego tekstu sprawdzamy przed dekodowaniem — json.loads
        # na wielomegabajtowym tekście to koszt ponoszony jeszcze przed
        # którymkolwiek z limitów struktury.
        if len(raw) > MAKS_ROZMIAR_FORMULARZA:
            return JsonResponse(
                {
                    "error": KOMUNIKAT_FORMULARZ_ZA_DLUGI.format(
                        limit=MAKS_ROZMIAR_FORMULARZA
                    )
                },
                status=400,
            )
        # Dekodujemy raz; dalsze kontrole dostają gotowy obiekt.
        try:
            form_json = json.loads(raw)
        except (ValueError, RecursionError):
            return JsonResponse(
                {"error": "Niepoprawna struktura formularza."}, status=400
            )
        # Ta sama kontrola co przy wczytywaniu formularza do wyszukiwarki:
        # limit liczby warunków (MULTISEEK_MAX_FIELDS) i głębokości
        # zagnieżdżenia grup — przed jakimkolwiek tłumaczeniem formularza.
        if _za_duzo_warunkow_w_danych(form_json):
            return JsonResponse(
                {"error": KOMUNIKAT_FORMULARZ_ZA_DUZY.format(limit=get_max_fields())},
                status=400,
            )
        if not _dane_czytelne(form_json):
            return JsonResponse(
                {"error": "Niepoprawna struktura formularza."}, status=400
            )
        if za_dlugi_element(form_json):
            return JsonResponse(
                {
                    "error": KOMUNIKAT_ELEMENT_ZA_DLUGI.format(
                        limit=MAKS_DLUGOSC_ELEMENTU
                    )
                },
                status=400,
            )
        if za_dluga_wartosc(form_json):
            return JsonResponse(
                {
                    "error": KOMUNIKAT_WARTOSC_ZA_DLUGA.format(
                        limit=MAKS_DLUGOSC_WARTOSCI
                    )
                },
                status=400,
            )
        try:
            result = multiseek_form_to_djangoql(form_json, multiseek_registry)
        except (KeyError, TypeError, AttributeError):
            logger.exception(
                "Niepoprawna struktura formularza przesłana do MultiseekToDjangoQLView."
            )
            return HttpResponseBadRequest("Niepoprawna struktura formularza.")
        if len(result.query) > MAKS_DLUGOSC_ZAPYTANIA:
            return JsonResponse(
                {
                    "error": KOMUNIKAT_ZAPYTANIE_ZA_DLUGIE.format(
                        limit=MAKS_DLUGOSC_ZAPYTANIA
                    )
                },
                status=400,
            )
        return JsonResponse(
            {
                "query": result.query,
                "warnings": result.warnings,
                "editor_url": result.editor_url,
            }
        )


@require_POST
def zmien_rodzaj_raportu(request):
    """Zmiana rodzaju raportu (lista / tabela / …) prosto ze strony wyników —
    bez wracania do formularza wyszukiwarki. Zapytanie zostaje bez zmian;
    w sesji podmieniamy tylko ``report_type``."""
    from bpp.views.browse import ustawienia_typu_raportu

    ustawienia = ustawienia_typu_raportu(request, request.POST.get("raport"))
    if ustawienia:
        zapisane = request.session.get(MULTISEEK_SESSION_KEY)
        if not formularz_czytelny(zapisane):
            # Uszkodzony formularz czyści strona wyników (z komunikatem).
            return redirect("multiseek:results")
        dane = json.loads(zapisane) if zapisane else {}
        if not isinstance(dane, dict):
            # Starszy zapis: sama lista warunków, bez ustawień raportu.
            dane = {"form_data": dane}
        dane.update(ustawienia)
        request.session[MULTISEEK_SESSION_KEY] = json.dumps(dane)
    return redirect("multiseek:results")
