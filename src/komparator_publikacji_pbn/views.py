import logging
import re
import tempfile
import uuid

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import FileResponse, Http404, HttpResponse, QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.decorators import method_decorator
from django.utils.http import urlencode
from django.utils.translation import gettext, gettext_lazy
from django.views import View
from django.views.generic import ListView
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

from bpp.models import Uczelnia, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from bpp.util import sanitize_xlsx_row
from bpp.util.uczelnia_scope import (
    scope_publikacje_do_uczelni,
    tylko_jedna_uczelnia,
)
from ewaluacja_common.okres import lata_okresu
from importer_publikacji.providers.pbn import publikacja_z_obiektu_wersji
from importer_publikacji.wzbogacanie import zrodla
from importer_publikacji.wzbogacanie.pola import (
    BRAK_W_ZRODLE,
    PUSTE,
    ZGODNE,
    porownaj,
)
from pbn_api.models import Publication
from pbn_downloader_app.freshness import is_pbn_publications_data_fresh

from .core import _prace, oznacz_ustawione, przeliczanie_porzucone, przeliczanie_w_toku
from .models import KomparatorPublikacjiMeta, RoznicaPublikacjiPBN
from .usuwanie import pole_do_usuniecia, usun_w_bpp

# All available comparison fields
COMPARISON_FIELDS = {
    "title": gettext_lazy("Tytuł"),
    "year": gettext_lazy("Rok"),
    "doi": "DOI",
    "isbn": "ISBN",
    "issn": "ISSN",
    "url": "URL/WWW",
    "authors": gettext_lazy("Liczba autorów"),
    "volume": gettext_lazy("Tom"),
    "pages": gettext_lazy("Strony"),
    "publisher": gettext_lazy("Wydawca"),
    "issue": gettext_lazy("Numer zeszytu"),
    "conference": gettext_lazy("Konferencja"),
    "keywords": gettext_lazy("Słowa kluczowe"),
    "abstract": gettext_lazy("Streszczenie"),
    "language": gettext_lazy("Język"),
    "publication_place": gettext_lazy("Miejsce wydania"),
    "series": gettext_lazy("Seria wydawnicza"),
    "points": gettext_lazy("Punkty"),
}


#: Pola porównywane silnikiem wzbogacania rekordu (FD#517): klucz pola
#: komparatora → pola silnika (``importer_publikacji.wzbogacanie.pola.POLA``).
POLA_SILNIKA = {
    "title": ("tytul_oryginalny",),
    "year": ("rok",),
    "doi": ("doi",),
    "isbn": ("isbn", "e_isbn"),
    "issn": ("issn", "e_issn"),
    "url": ("www",),
    "volume": ("tom",),
    "pages": ("strony",),
    "issue": ("nr_zeszytu",),
    "keywords": ("slowa_kluczowe",),
    "abstract": ("streszczenie",),
    "language": ("jezyk",),
}

#: Etykiety różnic — jak dotąd w komparatorze (pola silnika → etykieta).
#: Zwykłe polskie teksty, NIE tłumaczenia: tak zapisuje je przeliczenie
#: w bazie i po nich dopasowuje różnice; na stronie tłumaczy je
#: ``etykieta_do_wyswietlenia`` (FD#745).
ETYKIETY_SILNIKA = {
    "tytul_oryginalny": "Tytuł",
    "rok": "Rok",
    "doi": "DOI",
    "isbn": "ISBN",
    "e_isbn": "e-ISBN",
    "issn": "ISSN",
    "e_issn": "e-ISSN",
    "www": "URL/WWW",
    "public_www": "URL/WWW",
    "tom": "Tom",
    "strony": "Strony",
    "nr_zeszytu": "Numer zeszytu",
    "slowa_kluczowe": "Słowa kluczowe",
    "slowa_kluczowe_eng": "Słowa kluczowe (ang.)",
    "jezyk": "Język",
}


#: Etykieta różnicy streszczenia z językiem, np. „Streszczenie (angielski)”.
_STRESZCZENIE_W_JEZYKU = re.compile(r"Streszczenie \((?P<jezyk>.+)\)")


def etykieta_do_wyswietlenia(etykieta, nazwy_jezykow=None):
    """Etykieta różnicy zapisana przez przeliczenie (po polsku) w języku
    interfejsu (FD#745). ``nazwy_jezykow`` — polska nazwa języka → nazwa
    w języku interfejsu (dla etykiet streszczeń)."""
    dopasowanie = _STRESZCZENIE_W_JEZYKU.fullmatch(etykieta)
    if dopasowanie is not None:
        jezyk = dopasowanie["jezyk"]
        jezyk = (nazwy_jezykow or {}).get(jezyk, jezyk)
        return gettext("Streszczenie (%(jezyk)s)") % {"jezyk": jezyk}
    # Etykiety to polskie teksty z katalogu tłumaczeń (pola komparatora
    # i silnika); nieznana etykieta zostaje bez zmian.
    return gettext(etykieta)


def _nazwy_jezykow():
    """Polska nazwa języka → nazwa w języku interfejsu (słownik BPP)."""
    from bpp.models import Jezyk

    return {j.nazwa: str(j) for j in Jezyk.objects.all()}


def _wartosc(tekst):
    """Wartość pola do wyniku: pusty tekst dla braku; bez skracania."""
    return "" if tekst == PUSTE else tekst


logger = logging.getLogger(__name__)

#: Rodzaje prac w wynikach → model pracy BPP.
RODZAJE_PRAC = {
    RoznicaPublikacjiPBN.TYP_CIAGLE: Wydawnictwo_Ciagle,
    RoznicaPublikacjiPBN.TYP_ZWARTE: Wydawnictwo_Zwarte,
}

DEFAULT_FIELDS = ["title", "year", "doi", "isbn", "issn", "url", "authors"]

#: Pole komparatora → pola „Wzbogać z PBN”, którymi strzałka „ustaw w BPP
#: tak jak w PBN” przenosi wartość z PBN — te same, którymi porównujemy.
#: Pól spoza listy (autorzy, wydawca, konferencja, seria, miejsce wydania,
#: punkty) wzbogacanie nie przenosi — strzałki nie ma.
POLA_WZBOGACANIA = POLA_SILNIKA
SESSION_KEY = "komparator_publikacji_filters"


def _get_default_filters(request):
    """Filtry domyślne: lata okresu ewaluacji wybranego na pasku okresu."""
    rok_od, rok_do = lata_okresu(request)
    return {
        "query": "",
        "publication_type": "all",
        "year_min": str(rok_od),
        "year_max": str(rok_do),
        "enabled_fields": DEFAULT_FIELDS.copy(),
        "okres": f"{rok_od}-{rok_do}",
    }


def _parse_year(value, default):
    """Rok z filtra jako ``int``; puste pole, nie-liczba albo liczba spoza
    zakresu lat (0–9999, żeby nie wyjść poza typ kolumny) → ``default``."""
    try:
        rok = int(value)
    except (ValueError, TypeError):
        return default
    return rok if 0 <= rok <= 9999 else default


@method_decorator(staff_member_required, name="dispatch")
class PublicationComparisonView(ListView):
    """View for comparing BPP publications with PBN API data."""

    template_name = "komparator_publikacji_pbn/comparison_list.html"
    context_object_name = "wiersze"
    paginate_by = 20

    def _get_filters(self):
        """Filtry z parametrów GET albo z sesji (raz na żądanie).

        Zakres lat bez ręcznego wyboru to wybrany okres ewaluacji. Zakres
        zapamiętany w sesji obowiązuje tylko w okresie, w którym go ustawiono
        — po zmianie okresu na pasku lata wracają do lat nowego okresu
        (pozostałe filtry zostają).
        """
        if hasattr(self, "_filters"):
            return self._filters

        domyslne = _get_default_filters(self.request)
        has_filter_params = any(
            key in self.request.GET
            for key in ["q", "type", "year_min", "year_max", "fields"]
        )

        if has_filter_params:
            filters = {
                "query": self.request.GET.get("q", ""),
                "publication_type": self.request.GET.get("type", "all"),
                "year_min": self.request.GET.get("year_min", domyslne["year_min"]),
                "year_max": self.request.GET.get("year_max", domyslne["year_max"]),
                "enabled_fields": self.request.GET.getlist("fields")
                or DEFAULT_FIELDS.copy(),
                "okres": domyslne["okres"],
            }
            self.request.session[SESSION_KEY] = filters
        else:
            filters = self.request.session.get(SESSION_KEY)
            if filters is None:
                filters = domyslne
            elif filters.get("okres") != domyslne["okres"]:
                filters = {
                    **filters,
                    "year_min": domyslne["year_min"],
                    "year_max": domyslne["year_max"],
                    "okres": domyslne["okres"],
                }
                self.request.session[SESSION_KEY] = filters

        self._filters = filters
        return filters

    def _lata(self):
        """``(rok_od, rok_do)`` faktycznie użyte do filtrowania: liczby
        z filtra, a gdy pole jest puste albo nie jest rokiem — lata okresu."""
        filters = self._get_filters()
        okres_od, okres_do = lata_okresu(self.request)
        return (
            _parse_year(filters["year_min"], okres_od),
            _parse_year(filters["year_max"], okres_do),
        )

    def _wiersze(self):
        """Gotowe wyniki ostatniego przeliczenia zawężone filtrami (queryset
        ``RoznicaPublikacjiPBN``). Porównanie liczy zadanie w tle — tu jest
        tylko odczyt, więc lista obejmuje wszystkie prace z zakresu lat."""
        filters = self._get_filters()
        year_min, year_max = self._lata()

        # Praca skasowana w BPP po przeliczeniu nie liczy się do wyników
        # (inaczej „Znaleziono: N” i eksport obejmowałyby nieistniejące).
        # FD#720: w instalacji wielouczelnianej tylko prace z autorem
        # z jednostki uczelni z domeny (przy jednej uczelni — bez zmian).
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        istnieje = Q()
        for typ, model in RODZAJE_PRAC.items():
            prace = scope_publikacje_do_uczelni(model.objects.all(), uczelnia)
            istnieje |= Q(Exists(prace.filter(pk=OuterRef("rekord_id"))), typ=typ)

        queryset = RoznicaPublikacjiPBN.objects.filter(
            istnieje,
            przebieg=KomparatorPublikacjiMeta.get_instance().przebieg,
            rok__gte=year_min,
            rok__lte=year_max,
            pola__overlap=filters["enabled_fields"],
        )
        if filters["publication_type"] in RODZAJE_PRAC:
            queryset = queryset.filter(typ=filters["publication_type"])
        query = filters["query"]
        if query:
            warunek = (
                Q(tytul__icontains=query)
                | Q(pbn_uid__title__icontains=query)
                | Q(doi__icontains=query)
            )
            if filters["publication_type"] != RoznicaPublikacjiPBN.TYP_CIAGLE:
                # ISBN mają tylko wydawnictwa zwarte.
                warunek |= Q(isbn__icontains=query, typ=RoznicaPublikacjiPBN.TYP_ZWARTE)
            queryset = queryset.filter(warunek)
        return queryset

    def get_queryset(self):
        return self._wiersze()

    def paginate_queryset(self, queryset, page_size):
        """Numer strony spoza zakresu (np. po zawężeniu filtrów albo po
        przeliczeniu) pokazuje ostatnią/pierwszą stronę zamiast błędu 404."""
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def _porownania(self, wiersze):
        """Wiersze wyników (jedna strona) jako słowniki dla szablonu, z pracą
        BPP i kopią PBN dociągniętymi stałą liczbą zapytań. Zostają tylko
        różnice w polach wybranych w filtrze."""
        wiersze = list(wiersze)
        enabled_fields = set(self._get_filters()["enabled_fields"])
        prace = {}
        for typ, model in RODZAJE_PRAC.items():
            pks = [w.rekord_id for w in wiersze if w.typ == typ]
            if pks:
                # Relacje dociągnięte jak przy przeliczaniu — strzałki
                # porównują pola pracy bez zapytań na pracę.
                for praca in _prace(model).filter(pk__in=pks):
                    prace[typ, praca.pk] = praca
        pbn = Publication.objects.in_bulk({w.pbn_uid_id for w in wiersze})

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        # Link do PBN bez uczelni żądania szuka jedynej w systemie — raz tu,
        # a nie osobno w każdym wierszu.
        uczelnia_linku = uczelnia or Uczelnia.objects.get_single_uczelnia_or_none()
        porownania = []
        nazwy_jezykow = None
        for wiersz in wiersze:
            praca = prace.get((wiersz.typ, wiersz.rekord_id))
            if praca is None:
                continue  # praca skasowana po przeliczeniu
            differences = [
                dict(r) for r in wiersz.roznice if r["key"] in enabled_fields
            ]
            for roznica in differences:
                # ``field`` zostaje polskie (po nim dopasowujemy strzałki).
                if nazwy_jezykow is None and roznica["field"].startswith(
                    "Streszczenie ("
                ):
                    nazwy_jezykow = _nazwy_jezykow()
                roznica["etykieta"] = etykieta_do_wyswietlenia(
                    roznica["field"], nazwy_jezykow
                )
            self._dodaj_strzalki(
                praca,
                wiersz.typ,
                differences,
                uczelnia,
                pbn.get(wiersz.pbn_uid_id),
                przebieg=wiersz.przebieg,
            )
            porownania.append(
                {
                    "bpp_publication": praca,
                    "pbn_publication": pbn.get(wiersz.pbn_uid_id),
                    # Link liczony tu, z uczelnią żądania — tag w szablonie
                    # szukałby uczelni osobno w każdym wierszu.
                    "pbn_url": pbn[wiersz.pbn_uid_id].link_do_pbn(
                        uczelnia=uczelnia_linku
                    )
                    # Bez ustalonej uczelni link_do_pbn szukałby jej znowu.
                    if uczelnia_linku is not None and wiersz.pbn_uid_id in pbn
                    else None,
                    "type": wiersz.typ,
                    # FD#744: rekord albo dane z PBN zmienione po przeliczeniu
                    # — zamiast nieaktualnych wartości tylko ten komunikat.
                    "nieaktualne": next(
                        (d["nieaktualna"] for d in differences if "nieaktualna" in d),
                        "",
                    ),
                    "differences": differences,
                    "has_differences": bool(differences),
                    "pbn_id": wiersz.pbn_uid_id,
                    "bpp_id": wiersz.rekord_id,
                }
            )
        return porownania

    def _dodaj_strzalki(
        self, praca, typ, differences, uczelnia, pbn_publication, przebieg=None
    ):
        """Przy różnicach, które da się przenieść, dopisz ``strzalka``: dane
        formularza „ustaw w BPP tak jak w PBN”. Wartości i tokeny liczy ten
        sam kod co widok „Wzbogać z PBN” (lokalna kopia PBN, bez sieci),
        a zapis idzie przez jego zatwierdzenie — te same uprawnienia,
        blokada rekordu i wpis w historii (reversion).

        FD#744: strzałka zapisuje dokładnie to, co pokazuje tabela:
        - tę samą wersję z PBN, którą porównało przeliczenie (bieżącą),
          a nie domyślną wersję „Wzbogać z PBN” (np. przypiętą na profilu),
        - tylko wiersz klikniętej różnicy (np. sam ISSN, bez e-ISSN),
        - tylko gdy obie wartości są nadal takie, jak w tabeli — rekord
          poprawiony po przeliczeniu nie zostanie nadpisany."""
        # Różnice już ustawione strzałką nie mają ani strzałki, ani kontroli,
        # czy rekord zmienił się od przeliczenia — zmienił się, bo je ustawiono.
        roznice = [
            d
            for d in differences
            if d["key"] in POLA_WZBOGACANIA and not d.get("ustawiono")
        ]
        if not roznice:
            return
        model_admin = admin.site._registry[RODZAJE_PRAC[typ]]
        if not model_admin.has_change_permission(self.request, praca):
            return
        dane, wersja = self._dane_wersji_z_tabeli(praca, uczelnia, pbn_publication)
        if dane.publikacja is None:
            return
        if not dane.wersja.biezaca:
            # Bieżąca wersja bez identyfikatora, a domyślnie wybrana byłaby
            # inna (przypięta) — strzałka zapisałaby nie to, co w tabeli.
            for roznica in roznice:
                roznica["bez_strzalki"] = gettext(
                    "Bieżąca wersja tej publikacji w PBN nie ma identyfikatora, "
                    "a domyślnie „Wzbogać z PBN” wybrałoby inną (przypiętą na "
                    "profilu instytucji) — jeśli wartość pasuje, wpisz ją "
                    "w rekordzie ręcznie."
                )
            return
        zrodlo_id = zrodla.identyfikator(praca, zrodla.PBN, wersja)
        wiersze_pola = {}
        for roznica in roznice:
            klucz = roznica["key"]
            if klucz not in wiersze_pola:
                wiersze_pola[klucz] = self._wiersze_pola(praca, dane, klucz)
            self._strzalka_roznicy(
                praca,
                roznica,
                *wiersze_pola[klucz],
                {"przebieg": przebieg, "wersja": wersja, "zrodlo_id": zrodlo_id},
            )

    def _strzalka_roznicy(self, praca, roznica, wiersze, do_zapisu, formularz):
        """Strzałka (albo wyjaśnienie, czemu jej nie ma) dla jednej różnicy:
        tylko jej wiersz, tylko gdy wartości są nadal jak w tabeli."""
        wiersz, zmiana = self._wiersz_roznicy(roznica, wiersze)
        if zmiana:
            # Szablon zakrywa wtedy całą pracę — pokazane wartości są nieaktualne.
            roznica["nieaktualna"] = zmiana
            return
        w_formularzu = do_zapisu.get(wiersz.klucz)
        dane_formularza = w_formularzu and {
            **formularz,
            "wybory": [w_formularzu.wartosc_wyboru],
            "wiersz": wiersz.klucz,
        }
        if dane_formularza and pole_do_usuniecia(praca, wiersz) is not None:
            # W PBN puste, w BPP wypełnione: „usuń w BPP” zamiast strzałki.
            roznica["usun"] = dane_formularza
        elif wiersz.mozna_przeniesc and wiersz.zastepuje:
            # FD#739: zastąpienie streszczenia robi redaktor na ekranie
            # „Wzbogać z PBN”, gdzie widzi, co i czym zastępuje.
            roznica["bez_strzalki"] = gettext(
                "Streszczenie w BPP nie ma określonego języka — zastąpisz je "
                "wersją z PBN na ekranie „Wzbogać z PBN” w formularzu rekordu."
            )
        elif not wiersz.mozna_przeniesc or wiersz.porzadkuje:
            # Opcja porządkująca przy zgodnym polu (FD#739) to nie różnica.
            roznica["bez_strzalki"] = self._czemu_bez_strzalki([wiersz])
        elif dane_formularza:
            # Podpis przycisku w języku strony: z wiersza liczonego w nim.
            roznica["strzalka"] = {
                **dane_formularza,
                "opis": f"{w_formularzu.etykieta}: {w_formularzu.zrodlo}",
            }

    def _wiersze_pola(self, praca, dane, klucz):
        """``(wiersze, do_zapisu)`` dla pola komparatora: wiersze porównania
        w języku przeliczenia (zadanie w tle liczy po polsku — tak zapisane
        są wartości w tabeli, np. nazwy języków) i wiersze w języku żądania
        wg klucza: z nich token, bo zatwierdzenie „Wzbogać z PBN” liczy go
        w języku żądania."""
        pola = list(POLA_WZBOGACANIA[klucz])
        with translation.override(settings.LANGUAGE_CODE):
            wiersze = porownaj(
                praca, dane.publikacja, pola=pola, znajdz_jezyk=self._jezyk_dla_kodu
            )
        if translation.get_language() == settings.LANGUAGE_CODE:
            do_zapisu = wiersze
        else:
            do_zapisu = porownaj(
                praca, dane.publikacja, pola=pola, znajdz_jezyk=self._jezyk_dla_kodu
            )
        return wiersze, {w.klucz: w for w in do_zapisu}

    @staticmethod
    def _dane_wersji_z_tabeli(praca, uczelnia, pbn_publication):
        """``(dane, wersja)``: dane „Wzbogać z PBN” dla wersji porównanej
        przy przeliczeniu — bieżącej (``_dane_pbn``), nie domyślnej."""
        wersja = ""
        if pbn_publication is not None:
            wersja = (pbn_publication.current_version or {}).get("versionHash") or ""
        dane = zrodla.pobierz_z_pbn(
            praca, uczelnia, wersja=wersja, pbn_publication=pbn_publication
        )
        return dane, wersja

    @staticmethod
    def _pasuje_do_roznicy(roznica, wiersz):
        """Czy wiersz porównania dotyczy tej różnicy z przeliczenia. Różnice
        z przeliczeń sprzed FD#744 nie mają klucza wiersza — wtedy po
        etykiecie, którą porównujemy zawsze (wartości sprawdza wołający)."""
        # Etykiety silnika są leniwe; różnice zapisało przeliczenie po polsku.
        with translation.override(settings.LANGUAGE_CODE):
            etykieta = str(ETYKIETY_SILNIKA.get(wiersz.klucz, wiersz.etykieta))
        # Etykieta zawiera np. język streszczenia — inny język w PBN przy tym
        # samym tekście to inna różnica niż pokazana w tabeli.
        if etykieta != roznica["field"]:
            return False
        return "wiersz" not in roznica or wiersz.klucz == roznica["wiersz"]

    def _wiersz_roznicy(self, roznica, wiersze):
        """``(wiersz, komunikat)``: wiersz porównania odpowiadający różnicy
        pokazanej w tabeli, albo — gdy rekord lub dane w PBN zmieniły się od
        przeliczenia — wyjaśnienie, czemu nie ma strzałki."""
        if not wiersze:
            return None, self._czemu_bez_strzalki(wiersze)
        kandydaci = [w for w in wiersze if self._pasuje_do_roznicy(roznica, w)]
        for wiersz in kandydaci:
            if (
                _wartosc(wiersz.bpp) == roznica["bpp_value"]
                and _wartosc(wiersz.zrodlo) == roznica["pbn_value"]
            ):
                return wiersz, ""
        if not kandydaci or any(
            _wartosc(w.zrodlo) == roznica["pbn_value"] for w in kandydaci
        ):
            return None, gettext(
                "Rekord zmieniony po przeliczeniu, sprawdź porównanie."
            )
        return None, gettext(
            "Dane z PBN zmienione po przeliczeniu, sprawdź porównanie."
        )

    @staticmethod
    def _czemu_bez_strzalki(wiersze):
        """Krótkie wyjaśnienie, czemu przy różnicy nie ma strzałki: wartość
        z PBN, której BPP nie przyjmuje (np. adres doi.org w polu WWW), albo
        różnica, która po ujednoliceniu zapisu nie jest różnicą."""
        # Uwagi silnika są leniwe — tu dostają język strony.
        uwagi = [str(w.uwaga) for w in wiersze if w.rozni_sie and w.uwaga]
        if uwagi:
            return " ".join(dict.fromkeys(uwagi))
        uwagi = [str(w.uwaga) for w in wiersze if w.uwaga]
        if uwagi:
            return " ".join(dict.fromkeys(uwagi))
        if not wiersze:
            # Np. rozdział: PBN nie ma jego adresu, komparator pokazuje adres
            # książki nadrzędnej — tego nie przenosimy do rozdziału.
            return gettext(
                "Tej wartości nie ma w danych samej pracy w PBN (pochodzi np. "
                "z książki nadrzędnej) — jeśli pasuje, wpisz ją ręcznie."
            )
        if all(w.status == BRAK_W_ZRODLE for w in wiersze):
            # FD#744: puste pole w PBN to nie „inny zapis” — strzałka tylko
            # wpisuje wartości z PBN, niczego w BPP nie czyści.
            return gettext(
                "W PBN to pole jest puste. Jeżeli wartości ma nie być, usuń ją ręcznie."
            )
        if all(not w.rozni_sie for w in wiersze):
            return gettext(
                "Różni się tylko zapis (wielkość liter, odstępy, myślniki, "
                "http/https) — to ta sama wartość, nie ma czego przenosić."
            )
        return ""

    def _compare_publication(self, bpp_pub, pub_type, enabled_fields):
        """Compare a BPP publication with its PBN counterpart."""
        pbn_pub = bpp_pub.pbn_uid
        differences = []

        # Pola, których silnik wzbogacania nie zna — porównywane po staremu.
        comparers = {
            "authors": self._compare_authors,
            "publisher": lambda b, p, d: self._compare_publisher(b, p, pub_type, d),
            "conference": self._compare_conference,
            "publication_place": lambda b, p, d: self._compare_publication_place(
                b, p, pub_type, d
            ),
            "series": self._compare_series,
            "points": self._compare_points,
        }

        # Kolejność różnic jak kolejność pól na liście wyboru.
        for field_name in COMPARISON_FIELDS:
            if field_name not in enabled_fields:
                continue
            if field_name in POLA_SILNIKA:
                differences.extend(self._roznice_silnika(bpp_pub, pbn_pub, field_name))
            else:
                comparers[field_name](bpp_pub, pbn_pub, differences)

        return {
            "bpp_publication": bpp_pub,
            "pbn_publication": pbn_pub,
            "type": pub_type,
            "differences": differences,
            "has_differences": len(differences) > 0,
            "pbn_id": pbn_pub.mongoId,
            "bpp_id": bpp_pub.pk,
        }

    def _dane_pbn(self, pbn_pub):
        """Dane bieżącej wersji publikacji z LOKALNEJ kopii PBN, w postaci
        używanej przez importer i wzbogacanie (bez łączenia z PBN). Ostatnia
        publikacja jest pamiętana — porównanie bywa wołane pole po polu."""
        ostatnia = getattr(self, "_ostatnie_dane_pbn", None)
        if ostatnia is not None and ostatnia[0] is pbn_pub:
            return ostatnia[1]
        wersja = pbn_pub.current_version or {}
        dane = publikacja_z_obiektu_wersji(
            {"versions": pbn_pub.versions}, wersja.get("object") or {}, pbn_pub.pk
        )
        self._ostatnie_dane_pbn = (pbn_pub, dane)
        return dane

    @property
    def _jezyk_dla_kodu(self):
        """„Kod języka → język BPP” — jedno wyszukiwanie na kod, nie na pracę.
        Także dla kodów wykrytych z treści streszczeń (FD#739): bez pamięci
        przeliczenie tysięcy prac pytałoby bazę o język przy każdej pracy
        ze streszczeniem bez języka (recenzja PR 1495)."""
        from importer_publikacji.wzbogacanie.pola import JezykiZPamiecia

        jezyki = self.__dict__.get("_jezyki")
        if jezyki is None:
            jezyki = self.__dict__["_jezyki"] = JezykiZPamiecia()
        return jezyki

    def _roznice_silnika(self, bpp_pub, pbn_pub, field_name):
        """Różnice jednego pola wg reguł wzbogacania rekordu (FD#517) —
        tych samych, których używa „Wzbogać z PBN”."""
        wiersze = porownaj(
            bpp_pub,
            self._dane_pbn(pbn_pub),
            pola=POLA_SILNIKA[field_name],
            znajdz_jezyk=self._jezyk_dla_kodu,
        )
        for wiersz in wiersze:
            if wiersz.status == ZGODNE:
                continue
            yield {
                # Tekst, nie leniwe tłumaczenie: trafia do bazy (JSON), po
                # polsku — przeliczenie liczy w języku domyślnym.
                "field": str(ETYKIETY_SILNIKA.get(wiersz.klucz, wiersz.etykieta)),
                # FD#744: który wiersz porównania — strzałka przenosi tylko
                # jego (np. sam ISSN, bez e-ISSN).
                "wiersz": wiersz.klucz,
                "bpp_value": _wartosc(wiersz.bpp),
                "pbn_value": _wartosc(wiersz.zrodlo),
            }

    def _compare_authors(self, bpp_pub, pbn_pub, differences):
        bpp_authors_count = bpp_pub.autorzy_set.count()
        pbn_authors_count = (
            pbn_pub.policz_autorow() if hasattr(pbn_pub, "policz_autorow") else 0
        )
        if bpp_authors_count != pbn_authors_count:
            differences.append(
                {
                    "field": "Liczba autorów",
                    "bpp_value": str(bpp_authors_count),
                    "pbn_value": str(pbn_authors_count),
                }
            )

    def _compare_publisher(self, bpp_pub, pbn_pub, pub_type, differences):
        if pub_type != "zwarte":
            return
        bpp_publisher = ""
        if hasattr(bpp_pub, "wydawca") and bpp_pub.wydawca:
            bpp_publisher = bpp_pub.wydawca.nazwa
        elif hasattr(bpp_pub, "wydawca_opis"):
            bpp_publisher = bpp_pub.wydawca_opis or ""
        pbn_publisher = pbn_pub.value_or_none("object", "publisher", "name") or ""
        if bpp_publisher.strip() != pbn_publisher.strip():
            differences.append(
                {
                    "field": "Wydawca",
                    "bpp_value": bpp_publisher,
                    "pbn_value": pbn_publisher,
                }
            )

    def _compare_conference(self, bpp_pub, pbn_pub, differences):
        if not hasattr(bpp_pub, "konferencja"):
            return
        bpp_conference = bpp_pub.konferencja.nazwa if bpp_pub.konferencja else ""
        pbn_conference = pbn_pub.value_or_none("object", "conferenceName") or ""
        if bpp_conference.strip() != pbn_conference.strip():
            differences.append(
                {
                    "field": "Konferencja",
                    "bpp_value": bpp_conference,
                    "pbn_value": pbn_conference,
                }
            )

    def _compare_publication_place(self, bpp_pub, pbn_pub, pub_type, differences):
        import re

        if pub_type != "zwarte":
            return
        bpp_place = ""
        if hasattr(bpp_pub, "miejsce_i_rok"):
            bpp_place = bpp_pub.miejsce_i_rok or ""
            place_match = re.match(r"^([^0-9]+)", bpp_place.strip())
            if place_match:
                bpp_place = place_match.group(1).strip()
        pbn_place = pbn_pub.value_or_none("object", "publicationPlace") or ""
        if bpp_place.strip() != pbn_place.strip():
            differences.append(
                {
                    "field": "Miejsce wydania",
                    "bpp_value": bpp_place,
                    "pbn_value": pbn_place,
                }
            )

    def _compare_series(self, bpp_pub, pbn_pub, differences):
        if not hasattr(bpp_pub, "seria_wydawnicza"):
            return
        bpp_series = bpp_pub.seria_wydawnicza.nazwa if bpp_pub.seria_wydawnicza else ""
        pbn_series = pbn_pub.value_or_none("object", "series") or ""
        if bpp_series.strip() != pbn_series.strip():
            differences.append(
                {
                    "field": "Seria wydawnicza",
                    "bpp_value": bpp_series,
                    "pbn_value": pbn_series,
                }
            )

    def _compare_points(self, bpp_pub, pbn_pub, differences):
        if not hasattr(bpp_pub, "punkty_kbn"):
            return
        bpp_points = bpp_pub.punkty_kbn or 0
        pbn_points = pbn_pub.value_or_none("object", "points") or 0
        try:
            bpp_points = float(bpp_points)
            pbn_points = float(pbn_points)
            if abs(bpp_points - pbn_points) > 0.01:
                differences.append(
                    {
                        "field": "Punkty",
                        "bpp_value": str(bpp_points),
                        "pbn_value": str(pbn_points),
                    }
                )
        except (ValueError, TypeError):
            if str(bpp_points) != str(pbn_points):
                differences.append(
                    {
                        "field": "Punkty",
                        "bpp_value": str(bpp_points),
                        "pbn_value": str(pbn_points),
                    }
                )

    def get(self, request, *args, **kwargs):
        """Handle GET request, including XLSX export and reset."""
        if request.GET.get("export") == "xlsx":
            return self.export_xlsx()

        # Handle reset action
        if request.GET.get("reset") == "1":
            if SESSION_KEY in request.session:
                del request.session[SESSION_KEY]
            # Redirect to clean URL
            return redirect("komparator_publikacji_pbn:comparison_list")

        return super().get(request, *args, **kwargs)

    def export_xlsx(self):
        """Export comparisons to XLSX file."""
        enabled_fields = set(self._get_filters()["enabled_fields"])
        wiersze = self._wiersze()

        # Skoroszyt w trybie „tylko zapis”: wiersze idą od razu do pliku,
        # zamiast rosnąć w pamięci procesu WWW (setki MB przy dużej bazie).
        wb = Workbook(write_only=True)
        ws = wb.create_sheet(gettext("Porównanie publikacji BPP-PBN"))

        headers = [
            gettext("Typ"),
            gettext("ID BPP"),
            gettext("ID PBN"),
            gettext("Tytuł BPP"),
            gettext("Rok"),
            gettext("Pole"),
            gettext("Wartość BPP"),
            gettext("Wartość PBN"),
        ]
        # W tym trybie szerokości kolumn trzeba podać przed pierwszym wierszem.
        for litera, szerokosc in zip(
            "ABCDEFGH", (22, 10, 28, 50, 8, 22, 50, 50), strict=True
        ):
            ws.column_dimensions[litera].width = szerokosc

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(
            start_color="366092", end_color="366092", fill_type="solid"
        )
        naglowek = []
        for tekst in headers:
            cell = WriteOnlyCell(ws, value=tekst)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")
            naglowek.append(cell)
        ws.append(naglowek)

        # Add data: wszystkie prace z wybranego zakresu (nie jedna strona),
        # prosto z tabeli wyników — bez zapytań na pracę.
        typy = {typ: gettext(nazwa) for typ, nazwa in RoznicaPublikacjiPBN.TYPY}
        nazwy_jezykow = _nazwy_jezykow()
        for wiersz in wiersze.iterator(chunk_size=2000):
            for diff in wiersz.roznice:
                if diff["key"] not in enabled_fields:
                    continue
                ws.append(
                    sanitize_xlsx_row(
                        [
                            typy[wiersz.typ],
                            wiersz.rekord_id,
                            wiersz.pbn_uid_id,
                            wiersz.tytul[:100],
                            wiersz.rok,
                            etykieta_do_wyswietlenia(diff["field"], nazwy_jezykow),
                            diff["bpp_value"],
                            diff["pbn_value"],
                        ]
                    )
                )

        # Wartości są sanityzowane wiersz po wierszu (``sanitize_xlsx_row``).
        # Plik idzie przez plik tymczasowy i jest wysyłany strumieniowo —
        # gotowy skoroszyt też nie jest trzymany w pamięci.
        plik = tempfile.TemporaryFile()
        wb.save(plik)
        plik.seek(0)
        return FileResponse(
            plik,
            as_attachment=True,
            filename="komparator_publikacji_bpp_pbn.xlsx",
            content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # ``ListView`` stronicuje wiersze wyników w bazie; na stronie
        # zamieniamy je na słowniki z pracą BPP i kopią PBN.
        context["comparisons"] = self._porownania(context["object_list"])

        meta = KomparatorPublikacjiMeta.get_instance()
        context["meta"] = meta
        context["przeliczanie_w_toku"] = przeliczanie_w_toku(meta)
        context["przeliczanie_porzucone"] = przeliczanie_porzucone(meta)

        filters = self._get_filters()

        context["query"] = filters["query"]
        context["publication_type"] = filters["publication_type"]
        context["year_min"] = filters["year_min"]
        context["year_max"] = filters["year_max"]
        # Lata faktycznie użyte (nagłówek): surowe pola filtra mogą być puste.
        context["rok_od_listy"], context["rok_do_listy"] = self._lata()
        context["enabled_fields"] = filters["enabled_fields"]
        context["all_fields"] = COMPARISON_FIELDS

        # Build export URL with current filters
        export_params = {
            "q": filters["query"],
            "type": filters["publication_type"],
            "year_min": filters["year_min"],
            "year_max": filters["year_max"],
            "export": "xlsx",
            "fields": filters["enabled_fields"],
        }
        context["export_url"] = "?" + urlencode(export_params, doseq=True)

        # Add PBN data freshness check
        pbn_data_fresh, pbn_stale_message, pbn_last_download = (
            is_pbn_publications_data_fresh()
        )
        context["pbn_data_fresh"] = pbn_data_fresh
        context["pbn_stale_message"] = pbn_stale_message
        context["pbn_last_download"] = pbn_last_download

        # FD#720: nagłówek „tylko prace uczelni …” (instalacja wielouczelniana)
        if not tylko_jedna_uczelnia():
            context["biezaca_uczelnia"] = Uczelnia.objects.get_for_request(self.request)

        return context


@method_decorator(staff_member_required, name="dispatch")
class PrzeliczView(View):
    """Uruchamia przeliczenie komparatora w tle (POST)."""

    http_method_names = ["post"]

    def post(self, request):
        pbn_data_fresh, pbn_stale_message, _ = is_pbn_publications_data_fresh()

        # Sprawdzenie „czy już trwa” i zajęcie komparatora pod blokadą wiersza
        # stanu — dwa kliknięcia naraz nie uruchomią dwóch przeliczeń.
        with transaction.atomic():
            KomparatorPublikacjiMeta.get_instance()
            meta = KomparatorPublikacjiMeta.objects.select_for_update().get(pk=1)
            if przeliczanie_w_toku(meta):
                messages.info(
                    request, gettext("Przeliczanie już trwa — poniżej jego postęp.")
                )
                return redirect(
                    "komparator_publikacji_pbn:task_status", task_id=meta.task_id
                )
            if not pbn_data_fresh:
                messages.error(
                    request,
                    gettext(
                        "Nie można przeliczyć porównania: %(powod)s. "
                        "Pobierz aktualne dane z PBN."
                    )
                    % {"powod": pbn_stale_message},
                )
                return redirect("komparator_publikacji_pbn:comparison_list")

            task_id = str(uuid.uuid4())
            meta.status = KomparatorPublikacjiMeta.STATUS_RUNNING
            meta.rozpoczeto = meta.ostatni_postep = timezone.now()
            meta.task_id = task_id
            meta.ostatni_blad = ""
            # Porzucony przebieg (np. zabity worker) przestaje być właścicielem.
            meta.przebieg_w_toku = None
            meta.postep_biezacy = meta.postep_razem = 0
            meta.save(
                update_fields=[
                    "status",
                    "rozpoczeto",
                    "ostatni_postep",
                    "task_id",
                    "ostatni_blad",
                    "przebieg_w_toku",
                    "postep_biezacy",
                    "postep_razem",
                ]
            )

        from .tasks import porownaj_publikacje_task

        try:
            porownaj_publikacje_task.apply_async(task_id=task_id)
        except Exception as e:
            # Np. niedostępny broker: bez tego status „w trakcie” blokowałby
            # ponowne uruchomienie, choć żadne zadanie nie ruszyło.
            logger.exception("Nie udało się uruchomić przeliczania komparatora")
            # Do bazy po polsku (stan komparatora), komunikat w języku strony.
            with translation.override(settings.LANGUAGE_CODE):
                opis = gettext("Nie udało się uruchomić zadania w tle: %(blad)s") % {
                    "blad": e
                }
            KomparatorPublikacjiMeta.objects.filter(pk=1, task_id=task_id).update(
                status=KomparatorPublikacjiMeta.STATUS_ERROR, ostatni_blad=opis
            )
            messages.error(
                request,
                gettext("Nie udało się uruchomić zadania w tle: %(blad)s")
                % {"blad": e},
            )
            return redirect("komparator_publikacji_pbn:comparison_list")

        return redirect("komparator_publikacji_pbn:task_status", task_id=task_id)


@method_decorator(staff_member_required, name="dispatch")
class TaskStatusView(View):
    """Postęp przeliczania z odświeżaniem HTMX (wzorem komparatora źródeł).

    Stan czytamy z wiersza stanu komparatora (znak życia zapisywany co
    paczkę), nie z backendu wyników Celery — dzięki temu strona rozpoznaje
    też przeliczenie porzucone (worker zabity w trakcie).
    """

    def _na_liste(self, request):
        adres = reverse("komparator_publikacji_pbn:comparison_list")
        if request.headers.get("HX-Request"):
            response = HttpResponse(status=200)
            response["HX-Redirect"] = adres
            return response
        return redirect(adres)

    def get(self, request, task_id):
        meta = KomparatorPublikacjiMeta.get_instance()
        if meta.task_id != task_id:
            # Nieznane albo zastąpione zadanie — aktualny stan jest na liście.
            messages.info(
                request,
                gettext(
                    "To przeliczanie zostało zastąpione nowszym albo już nie "
                    "istnieje — poniżej aktualny stan."
                ),
            )
            return self._na_liste(request)

        context = {"task_id": task_id, "task_ready": True}
        if przeliczanie_w_toku(meta):
            context["task_ready"] = False
            if meta.postep_razem:
                context["info"] = {
                    "current": meta.postep_biezacy,
                    "total": meta.postep_razem,
                    "progress": int(meta.postep_biezacy * 100 / meta.postep_razem),
                }
        elif meta.status == KomparatorPublikacjiMeta.STATUS_ERROR:
            context["error"] = meta.ostatni_blad
        elif przeliczanie_porzucone(meta):
            context["porzucone"] = True
        else:
            messages.success(
                request,
                gettext(
                    "Porównywanie zakończone. Porównano prac: %(prac)s, "
                    "z różnicami: %(z_roznicami)s."
                )
                % {"prac": meta.liczba_prac, "z_roznicami": meta.liczba_z_roznicami},
            )
            return self._na_liste(request)

        if request.headers.get("HX-Request"):
            # Stan końcowy (błąd, przerwane): kod 286 każe HTMX przestać
            # odpytywać — strona nie kręci się w nieskończoność.
            return render(
                request,
                "komparator_publikacji_pbn/_progress.html",
                context,
                status=200 if not context["task_ready"] else 286,
            )
        return render(request, "komparator_publikacji_pbn/task_status.html", context)


@method_decorator(staff_member_required, name="dispatch")
class UstawWBppView(View):
    """Strzałka „ustaw w BPP tak jak w PBN” przy różnicy w komparatorze.

    Zapis robi zatwierdzenie widoku „Wzbogać z PBN” w module redagowania
    (``WzbogacanieRekorduAdminMixin.wzbogac_view``): uprawnienie zmiany
    rekordu jak w jego formularzu, blokada wiersza, pominięcie pola, którego
    wartość zmieniła się od wyświetlenia listy, wpis w historii rekordu
    i wersja reversion. Różnica zostaje na liście, oznaczona jako ustawiona."""

    http_method_names = ["post"]

    def post(self, request):
        typ = request.POST.get("typ")
        rekord_id = request.POST.get("rekord", "")
        if typ not in RODZAJE_PRAC or not rekord_id.isdigit():
            raise Http404(gettext("Nie ma takiej pracy."))
        model = RODZAJE_PRAC[typ]
        model_admin = admin.site._registry[model]
        klucz = request.POST.get("klucz", "")
        klucz_wiersza = request.POST.get("wiersz", "")
        wybory = request.POST.getlist("pole")
        przebieg = request.POST.get("przebieg", "")
        # Uprawnienia i istnienie rekordu — jak w „Wzbogać z PBN” (403/404).
        model_admin._wzbogacany_rekord(request, rekord_id, zrodla.PBN)
        if (
            not klucz_wiersza
            or not przebieg.isdigit()
            or len(wybory) != 1
            or wybory[0].partition(":")[0] != klucz_wiersza
        ):
            # FD#744: formularz z listy otwartej przed aktualizacją BPP
            # przenosiłby kilka wierszy naraz, z domyślnej wersji PBN.
            messages.error(
                request,
                gettext(
                    "Nic nie zmieniono: lista różnic była otwarta przed "
                    "aktualizacją systemu. Odśwież stronę i kliknij strzałkę "
                    "jeszcze raz."
                ),
            )
            return self._powrot(request, typ, rekord_id)
        if request.POST.get("akcja") == "usun":
            self._usun(request, model_admin, typ, rekord_id, klucz, wybory[0])
            return self._powrot(request, typ, rekord_id)
        model_admin.wzbogac_view(request, rekord_id, zrodla.PBN)

        # Udało się, jeśli kliknięty wiersz pola jest teraz zgodny z PBN
        # (w tej samej wersji, którą pokazywała tabela).
        praca = model.objects.filter(pk=rekord_id).first()
        if praca is not None and klucz in POLA_WZBOGACANIA:
            # W języku przeliczenia (FD#745): etykieta i nowa wartość trafiają
            # do wyników zapisanych po polsku (np. nazwa języka) i są potem
            # porównywane z wierszami liczonymi po polsku.
            with translation.override(settings.LANGUAGE_CODE):
                self._oznacz_jesli_ustawione(
                    request, praca, typ, klucz, klucz_wiersza, przebieg
                )
        return self._powrot(request, typ, rekord_id)

    @staticmethod
    def _oznacz_jesli_ustawione(request, praca, typ, klucz, klucz_wiersza, przebieg):
        """Oznacz różnicę jako ustawioną, jeśli kliknięty wiersz pola jest
        teraz zgodny z PBN (w tej samej wersji, którą pokazywała tabela)."""
        dane = zrodla.pobierz_z_pbn(
            praca,
            Uczelnia.objects.get_for_request(request),
            wersja=request.POST.get("wersja") or "",
        )
        wiersze = (
            [
                w
                for w in porownaj(
                    praca, dane.publikacja, pola=list(POLA_WZBOGACANIA[klucz])
                )
                if w.klucz == klucz_wiersza
            ]
            if dane.publikacja is not None
            else None
        )
        if wiersze and not any(w.rozni_sie for w in wiersze):
            oznacz_ustawione(
                int(przebieg),
                typ,
                praca.pk,
                klucz,
                klucz_wiersza,
                str(ETYKIETY_SILNIKA.get(klucz_wiersza, wiersze[0].etykieta)),
                nowa_wartosc=_wartosc(wiersze[0].bpp),
            )

    @staticmethod
    def _usun(request, model_admin, typ, rekord_id, klucz, wybor):
        """„Usuń w BPP”: pole puste w PBN, a wypełnione w BPP (FD#744)."""
        if klucz not in POLA_WZBOGACANIA:
            raise Http404(gettext("Nie ma takiego pola."))
        praca = model_admin._wzbogacany_rekord(request, rekord_id, zrodla.PBN)
        wersja = request.POST.get("wersja") or ""
        dane = zrodla.pobierz_z_pbn(
            praca, Uczelnia.objects.get_for_request(request), wersja=wersja
        )
        if dane.publikacja is None:
            messages.error(request, dane.blad)
            return
        etykieta, blad = usun_w_bpp(
            request,
            model_admin,
            rekord_id,
            dane,
            wersja,
            list(POLA_WZBOGACANIA[klucz]),
            wybor,
        )
        if blad:
            messages.error(request, blad)
            return
        messages.success(
            request,
            gettext(
                "Usunięto z rekordu: %(pole)s (w PBN to pole jest puste). "
                "Zmiana jest w historii rekordu."
            )
            % {"pole": etykieta},
        )
        klucz_wiersza = wybor.partition(":")[0]
        # Etykieta po polsku, jak w wynikach przeliczenia (FD#745).
        with translation.override(settings.LANGUAGE_CODE):
            oznacz_ustawione(
                int(request.POST["przebieg"]),
                typ,
                praca.pk,
                klucz,
                klucz_wiersza,
                str(ETYKIETY_SILNIKA.get(klucz_wiersza, etykieta)),
                nowa_wartosc="",
                usunieto=True,
            )

    @staticmethod
    def _powrot(request, typ, rekord_id):
        """Powrót na listę z tymi samymi filtrami i stroną. Adres jest stały
        (nasza lista), z formularza bierzemy tylko parametry zapytania."""
        parametry = QueryDict(request.POST.get("filtry", "")).urlencode()
        powrot = reverse("komparator_publikacji_pbn:comparison_list")
        if parametry:
            powrot += "?" + parametry
        return redirect(f"{powrot}#praca-{typ}-{int(rekord_id)}")
