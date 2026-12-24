"""Listy wyników importu: wiersze, odpięcia, log zmian."""

from braces.views import GroupRequiredMixin
from django.db.models import Case, IntegerField, Prefetch, Q, Value, When
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django.views.generic import ListView

from import_pracownikow.models import ImportPracownikow, ImportPracownikowRowKandydat
from import_pracownikow.okresy import wstepnie_zaladuj_okresy
from import_pracownikow.pbn import adnotuj_pbn_instytucjonalny
from import_pracownikow.pewnosc import (
    CONFIDENCE_CHOICES,
    STATUS_DEDUP,
    STATUS_RECZNY,
    STATUS_TWARDY,
)

from .przepiecia import oznacz_przepiecie_prac
from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin

# Paginacja listy wyników importu. Bez opcji „wszystkie" — przy paginacji
# serwerowej byłaby jednoklikowym powrotem do renderowania całego importu.
ROZMIARY_STRONY = (10, 25, 50, 100)
DOMYSLNY_ROZMIAR_STRONY = 25
# Dozwolone wartości filtra stanu pola (pusty string = „wszystkie", czyli brak
# filtra); komplet stanów zwracanych przez ekstraktory `POLA_ROZNIC`.
STANY_POLA = ("zmienione", "zgodne", "brak")


class ImportPracownikowResultsView(
    GroupRequiredMixin, WymagajUczelniZRequestuMixin, ListView
):
    """Filtrowalna tabela wyników importu (dopasowani/niedopasowani autorzy).

    Zastępuje dawną long_running.LongRunningResultsView: właściciel-scoping
    przez ``parent_object`` i queryset z ``get_details_set()``. Strona live
    (liveops:live) linkuje tu przez panel wyniku po zakończeniu importu.
    """

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/importpracownikowrow_list.html"
    context_object_name = "object_list"
    paginate_by = DOMYSLNY_ROZMIAR_STRONY

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def get_paginate_by(self, queryset):
        """Rozmiar strony z ``?per_page=``; śmieć degraduje do domyślnego.

        Opcji „wszystkie" NIE ma świadomie — przy paginacji serwerowej byłaby
        jednoklikowym powrotem do renderowania całego importu, czyli do problemu,
        który ta zmiana usuwa.
        """
        try:
            wybrany = int(self.request.GET.get("per_page", ""))
        except (TypeError, ValueError):
            return DOMYSLNY_ROZMIAR_STRONY
        return wybrany if wybrany in ROZMIARY_STRONY else DOMYSLNY_ROZMIAR_STRONY

    def _filtr_rodzaju(self, qs):
        """``?rodzaj=`` — status dopasowania albo syntetyczne „do pominięcia".

        „do pominięcia" czyta ``utworz_nowego`` WPROST z bazy (nie ze
        zmaterializowanych stanów pól), więc jest świeże bez odświeżania
        snapshotu — ten sam predykat co ``row.do_pominiecia``.
        """
        rodzaj = self.wybrany_rodzaj
        if not rodzaj:
            return qs
        if rodzaj == "do-pominiecia":
            return qs.filter(autor__isnull=True, utworz_nowego=False)
        return qs.filter(confidence=rodzaj)

    def _filtr_tekstu(self, qs):
        """``?q=`` — odpowiednik dawnego filtra klienckiego po ``[data-szukaj]``.

        Szukamy po tym, co widać w kolumnach Osoba / Autor / Jednostka: danych
        z pliku, danych autora BPP (łącznie z ORCID-em i poprzednimi nazwiskami,
        bo renderuje je ``_autor_dane.html``) oraz nazwach jednostek.
        """
        q = self.request.GET.get("q", "").strip()
        if not q:
            return qs
        warunek = (
            Q(**{"dane_znormalizowane__nazwisko__icontains": q})
            | Q(**{"dane_znormalizowane__imię__icontains": q})
            | Q(**{"dane_znormalizowane__tytuł_stopień__icontains": q})
            | Q(autor__nazwisko__icontains=q)
            | Q(autor__imiona__icontains=q)
            | Q(autor__poprzednie_nazwiska__icontains=q)
            | Q(autor__orcid__icontains=q)
            | Q(jednostka__nazwa__icontains=q)
            | Q(autor__aktualna_jednostka__nazwa__icontains=q)
        )
        return qs.filter(warunek)

    def _filtr_stanow_pol(self, qs):
        """``?stan_<klucz>=`` — filtr po zmaterializowanych stanach pól (JSONB).

        Stan „brak" wymaga osobnego warunku: istnieją zamrożone snapshoty sprzed
        dodania ``data_od``/``data_do``, którym tych kluczy po prostu brakuje
        (``stany_pol()`` dopełnia je w Pythonie, ale równość w SQL ich nie
        znajdzie). Dlatego „brak" = wartość „brak" LUB brak klucza.
        """
        from import_pracownikow.roznice import POLA_ROZNIC

        for klucz, _etykieta, _ekstraktor in POLA_ROZNIC:
            wartosc = self.request.GET.get(f"stan_{klucz}", "")
            if wartosc not in STANY_POLA:
                continue
            pole = f"stany_pol_snapshot__{klucz}"
            if wartosc == "brak":
                qs = qs.filter(
                    Q(**{pole: "brak"}) | ~Q(**{"stany_pol_snapshot__has_key": klucz})
                )
            else:
                qs = qs.filter(**{pole: wartosc})
        return qs

    @cached_property
    def wybrany_rodzaj(self):
        """Zwalidowane ``?rodzaj=``; śmieć degraduje do „" (= wszystkie)."""
        dozwolone = {"do-pominiecia"} | {k for k, _ in CONFIDENCE_CHOICES}
        rodzaj = self.request.GET.get("rodzaj", "")
        return rodzaj if rodzaj in dozwolone else ""

    def get_queryset(self):
        # Backfill importów sprzed materializacji stanów pól. Filtr stanu pola
        # działa w SQL na `stany_pol_snapshot`, więc wiersze z NULL-em byłyby
        # dla niego niewidoczne. Robimy to RAZ na import (przy pierwszym wejściu
        # po wdrożeniu) i wyłącznie dla wierszy pustych — niepusty snapshot bywa
        # zamrożonym zapisem audytowym, którego nadpisanie skasowałoby ślad
        # „co import zmienił". MUSI wykonać się PRZED filtrowaniem: warunek
        # stanu „brak" używa `~Q(has_key)`, który dopasowałby także NULL-e.
        if self.parent_object.importpracownikowrow_set.filter(
            stany_pol_snapshot__isnull=True
        ).exists():
            self.parent_object.odswiez_stany_pol_wierszy(tylko_puste=True)

        # Rozstrzygnięte (twardy match + ręczny wybór operatora) na dół, wiersze
        # do rozstrzygnięcia (brak/wielu/zgadywanie) na górę, potem kolejność z
        # pliku. G5: prefetch kandydatów Z AUTOREM — partial dla wierszy `wielu`
        # iteruje row.kandydaci.all i czyta k.autor per opcja dropdownu; bez
        # tego N+1 (setki zapytań przy dużych plikach).
        qs = (
            adnotuj_pbn_instytucjonalny(self.parent_object.get_details_set())
            .annotate(
                _prio=Case(
                    When(
                        confidence__in=[STATUS_TWARDY, STATUS_RECZNY, STATUS_DEDUP],
                        then=Value(1),
                    ),
                    default=Value(0),
                    output_field=IntegerField(),
                )
            )
            .select_related(
                # `Jednostka.__str__` czyta `self.uczelnia.uzywaj_wydzialow`, a
                # szablon renderuje DWIE jednostki na wiersz (`row.jednostka`
                # i `row.autor.aktualna_jednostka`). `select_related` tworzy
                # osobną instancję `Jednostka` per wiersz, więc cache FK na
                # instancji nie pomaga — bez tego 2 zapytania na wiersz.
                "jednostka__uczelnia",
                "autor__aktualna_jednostka__uczelnia",
                # Gdy `uzywaj_wydzialow` jest włączone, `__str__` sięga dalej po
                # `self.wydzial`. `jednostka__wydzial` jest już w
                # `get_details_set()`; tu brakowało odpowiednika dla jednostki
                # aktualnej autora.
                "autor__aktualna_jednostka__wydzial",
            )
            .prefetch_related(
                Prefetch(
                    "kandydaci",
                    queryset=ImportPracownikowRowKandydat.objects.select_related(
                        "autor"
                    ),
                )
            )
            .order_by("_prio", "nr_arkusza", "nr_wiersza")
        )
        # Filtry działają na CAŁYM imporcie, w SQL — nie na tym, co akurat jest
        # w DOM-ie. Dawny filtr kliencki widziałby tylko bieżącą stronę, więc
        # deep-link „pokaż wiersze do pominięcia" trafiałby w pustkę.
        qs = self._filtr_rodzaju(qs)
        qs = self._filtr_tekstu(qs)
        return self._filtr_stanow_pol(qs)

    def get_context_data(self, **kwargs):
        # Sekcja odpięć („Ludzie spoza XLS") żyje teraz w OSOBNYM widoku
        # OdpieciaView (hub-podstrona) — tu jej NIE renderujemy.
        parent = self.parent_object
        ctx = super().get_context_data(
            parent_object=parent,
            **kwargs,
        )
        # Jedna lista instancji dla wszystkich adnotacji i dla renderu — memo
        # `_aj_lista_cache` musi trafić w te same obiekty, które pójdą do
        # szablonu.
        rows = list(ctx["object_list"])
        wstepnie_zaladuj_okresy(rows)
        if parent.edytowalny_podglad:
            oznacz_przepiecie_prac(rows, parent)
        # Pasek filtrów stanu pól — etykiety z rejestru POLA_ROZNIC (jedno źródło
        # prawdy z modelem/szablonem). Dzielimy na ZAWSZE WIDOCZNE (główne) i
        # ZWIJANE (dodatkowe, w <details>). Stopień/stanowisko wypadają całkiem,
        # gdy plik nie ma takiej kolumny — nie filtrujemy po polu, którego nie
        # ma (spójne z ukryciem wiersza w karcie).
        from import_pracownikow.roznice import POLA_ROZNIC

        etykiety = {k: etykieta for k, etykieta, _ in POLA_ROZNIC}
        klucze_glowne = ["jednostka", "tytul", "data_od", "data_do"]
        klucze_dodatkowe = ["email", "stopien", "funkcja", "stanowisko"]
        if not parent.ma_kolumne_stopnia:
            klucze_dodatkowe.remove("stopien")
        if not parent.ma_kolumne_stanowiska:
            klucze_dodatkowe.remove("stanowisko")

        # Trójki (klucz, etykieta, wybrany) — partial odtwarza zaznaczenie radia
        # z GET bez potrzeby filtra szablonowego do odczytu wartości ze słownika.
        def _stan(klucz):
            wartosc = self.request.GET.get(f"stan_{klucz}", "")
            return wartosc if wartosc in STANY_POLA else ""

        ctx["pola_glowne"] = [(k, etykiety[k], _stan(k)) for k in klucze_glowne]
        ctx["pola_dodatkowe"] = [(k, etykiety[k], _stan(k)) for k in klucze_dodatkowe]
        # Sekcja „Więcej filtrów…" ma być rozwinięta, gdy któryś z jej filtrów
        # jest aktywny — inaczej użytkownik widzi zawężony wynik bez widocznej
        # przyczyny.
        ctx["ma_aktywny_filtr_dodatkowy"] = any(
            wybrany for _k, _et, wybrany in ctx["pola_dodatkowe"]
        )
        # Filtr „Rodzaj dopasowania" — opcje statusów (jedno źródło:
        # CONFIDENCE_CHOICES) + syntetyczne „do pominięcia" (autor IS NULL AND
        # NOT utworz_nowego, patrz row.do_pominiecia). Deep-link z ostrzeżenia
        # finalizacji przychodzi jako ?rodzaj=do-pominiecia; walidujemy go tu,
        # a śmieciowa wartość degraduje do "" (traktowane jak „wszystkie").
        ctx["rodzaje_confidence"] = list(CONFIDENCE_CHOICES)
        ctx["wybrany_rodzaj"] = self.wybrany_rodzaj
        # Stan formularza filtrów (odtwarzany z GET) + querystring bez `page`,
        # żeby linki pagera zachowywały aktywne filtry.
        ctx["szukany_tekst"] = self.request.GET.get("q", "").strip()
        ctx["wybrane_stany"] = {
            klucz: self.request.GET.get(f"stan_{klucz}", "")
            for klucz, _et, _ekstraktor in POLA_ROZNIC
        }
        ctx["rozmiary_strony"] = ROZMIARY_STRONY
        ctx["wybrany_rozmiar"] = self.get_paginate_by(None)
        parametry = self.request.GET.copy()
        parametry.pop("page", None)
        ctx["querystring_filtrow"] = parametry.urlencode()
        return ctx


class OdpieciaView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, ListView):
    """Podstrona huba „Ludzie spoza XLS" — powiązania Autor+Jednostka OBECNE w
    bazie, ale NIEOBECNE w tym imporcie (§9 odpięcia).

    Wydzielona z dołu ``importpracownikowrow_list.html``. Owner/superuser-scoped.
    Queryset przeniesiony z ``ImportPracownikowResultsView.get_context_data``.
    ``przelacz-odpiecie`` (toggle checkboxa) bez zmian."""

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/odpiecia.html"
    context_object_name = "odpiecia"

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def get_queryset(self):
        return adnotuj_pbn_instytucjonalny(
            self.parent_object.odpiecia.select_related(
                "autor_jednostka__autor",
                "autor_jednostka__autor__tytul",
                "autor_jednostka__jednostka",
            ),
            autor_path="autor_jednostka__autor",
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(parent_object=self.parent_object, **kwargs)


class LogZmianView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, ListView):
    """Ekran audytu (item 6) — per-wiersz log zmian po integracji: utworzenia
    (autor/jednostka/tytuł), zmiany Autora i Autor_Jednostka, przepięcia prac
    (z→do, liczba), wykonane odpięcia oraz odpięcia pominięte z powodem
    (np. autor w koszu). Owner/superuser-scoped.

    Czyta ``log_zmian`` (materializowany przez integrację) — wiersze bez zmian
    (``log_zmian`` puste) NIE są pokazywane (filtr ``log_zmian__isnull=False``
    plus per-wiersz ``log_zmian_lista`` w szablonie odsiewa puste rekordy)."""

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/audyt.html"
    context_object_name = "wiersze"
    # Bez serwerowego stronicowania — audyt jest read-only po integracji, a
    # wyszukiwanie/stronicowanie przejmuje DataTables po stronie klienta
    # (poz. 10). Ładujemy wszystkie wiersze ze zmianami do DOM.

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def get_queryset(self):
        # ``get_details_set`` adnotuje nr_arkusza/nr_wiersza (kolejność z pliku)
        # i robi select_related — filtrujemy do wierszy z zapisanym log_zmian.
        # ORCID/tytuł jadą z select_related autora; PBN-inst przez Exists.
        return adnotuj_pbn_instytucjonalny(
            self.parent_object.get_details_set().filter(log_zmian__isnull=False)
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(parent_object=self.parent_object, **kwargs)
        relacje = (
            "autor_jednostka__autor",
            "autor_jednostka__autor__tytul",
            "autor_jednostka__jednostka",
        )
        ctx["odpiecia_wykonane"] = adnotuj_pbn_instytucjonalny(
            self.parent_object.odpiecia.filter(wykonane=True).select_related(*relacje),
            autor_path="autor_jednostka__autor",
        )
        ctx["odpiecia_pominiete"] = adnotuj_pbn_instytucjonalny(
            self.parent_object.odpiecia.exclude(powod_pominiecia="").select_related(
                *relacje
            ),
            autor_path="autor_jednostka__autor",
        )
        return ctx
