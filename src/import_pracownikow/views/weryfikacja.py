"""Weryfikacja jednostek, tytułów, stopni i stanowisk z pliku."""

from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.db.models import Count
from django.http import Http404, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.functional import cached_property
from django.views import View

from bpp.models import Jednostka, StanowiskoDydaktyczne, StopienSluzbowy, Tytul
from import_pracownikow.models import (
    ImportPracownikow,
    ImportPracownikowJednostka,
    ImportPracownikowStanowisko,
    ImportPracownikowStopien,
    ImportPracownikowTytul,
)

from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin


class WeryfikacjaJednostekView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, View):
    """Ekran weryfikacji decyzji o jednostkach (do utworzenia / auto-dopasowane).

    GET renderuje listę decyzji z kontrolkami (utwórz/mapuj/pomiń + parent +
    cel mapowania), POST zapisuje wszystkie decyzje naraz. Krok OPCJONALNY —
    import może iść z domyślnymi decyzjami (akceptuj), więc NIE bramkuje
    zatwierdzenia; służy do korekty umiejscowienia przed commitem. Edycja tylko
    w stanie ``przeanalizowany`` (jak reszta decyzji podglądu)."""

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/weryfikacja_jednostek.html"

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _decyzje(self):
        return (
            self.parent_object.jednostki_do_decyzji.select_related(
                "auto_jednostka", "wybrany_parent", "wybrana_jednostka"
            )
            .annotate(liczba_osob=Count("wiersze", distinct=True))
            .order_by("nazwa_zrodlowa")
        )

    def _build_context(self, parent, decyzje, bledne_pks=frozenset()):
        """Kontekst szablonu zbudowany z listy decyzji — WSPÓLNY dla GET i dla
        re-renderu po błędzie walidacji. Przy re-renderze ``decyzje`` mają
        NAŁOŻONE (niezapisane) wartości z POST, więc formularz nie gubi tego, co
        user ustawił; ``bledne_pks`` podświetla wiersze „mapuj bez celu”."""
        # Uczelnia importu (multi-hosted: złapana z requestu; fallback: jedyna).
        # Nią też ZAWĘŻAMY pule „Mapuj na" / „Wydział (parent)" — w multi-hosted
        # nie wolno mapować/parentować na jednostkę innej uczelni (Jednostka.uczelnia
        # jest NOT NULL, więc filtr jest no-opem w single-tenant, a poprawny przy >1).
        uczelnia = parent.uczelnia_do_integracji()
        parent_opcje, mapuj_opcje = self._pule_jednostek(uczelnia)
        return {
            "parent_object": parent,
            "decyzje_brak": [
                d for d in decyzje if d.tryb == ImportPracownikowJednostka.TRYB_BRAK
            ],
            "decyzje_zgadywanie": [
                d
                for d in decyzje
                if d.tryb == ImportPracownikowJednostka.TRYB_ZGADYWANIE
            ],
            "uzywaj_wydzialow": bool(uczelnia and uczelnia.uzywaj_wydzialow),
            "parent_opcje": parent_opcje,
            "mapuj_opcje": mapuj_opcje,
            "moze_edytowac": parent.stan == ImportPracownikow.STAN_PRZEANALIZOWANY,
            "bledne_pks": bledne_pks,
            # Ostrzeżenie NAD listą jednostek: uczelni nie da się ustalić, więc
            # jednostki „do utworzenia" NIE powstaną (zamiast cichego pominięcia).
            "uczelnia_nieokreslona": parent.uczelnia_nieokreslona_a_potrzebna,
            "DECYZJA_AKCEPTUJ": ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
            "DECYZJA_MAPUJ": ImportPracownikowJednostka.DECYZJA_MAPUJ,
            "DECYZJA_POMIN": ImportPracownikowJednostka.DECYZJA_POMIN,
        }

    @staticmethod
    def _pule_jednostek(uczelnia):
        """Pule kontrolek „Wydział (parent)" i „Mapuj na", zawężone do uczelni
        importu gdy jest ustalona (multi-hosted). Wspólne dla kontekstu (UI) i
        walidacji POST (``_z_puli``) — jedno źródło prawdy, więc spreparowany POST
        nie przypisze pracowników do jednostki innej uczelni."""
        parent_opcje = Jednostka.objects.filter(parent__isnull=True)
        mapuj_opcje = Jednostka.objects.filter(skupia_pracownikow=True, widoczna=True)
        if uczelnia is not None:
            parent_opcje = parent_opcje.filter(uczelnia=uczelnia)
            mapuj_opcje = mapuj_opcje.filter(uczelnia=uczelnia)
        return parent_opcje.order_by("nazwa"), mapuj_opcje.order_by("nazwa")

    @staticmethod
    def _z_puli(raw, queryset):
        """Zwraca obiekt z ``queryset`` po pk z POST, albo ``None``.

        Broni POST-a decyzji jednostek przed dwoma nadużyciami (uwaga reviewera
        #5): (a) nienumeryczne id (``filter(pk="abc")`` → ``ValueError`` → 500) —
        zwracamy ``None`` zamiast wywracać widok; (b) pk spoza puli UI — filtr po
        TYM SAMYM querysecie co formularz (roots dla parenta, widoczne jednostki
        skupiające pracowników dla „mapuj"), więc spreparowany POST nie przypisze
        pracowników do ukrytej/niewłaściwej jednostki ani nie użyje dowolnego
        węzła jako parenta."""
        raw = (raw or "").strip()
        if not raw.isdigit():
            return None
        return queryset.filter(pk=int(raw)).first()

    def _naloz_post(self, dec, prawidlowe, parent_opcje, mapuj_opcje):
        """Nakłada wybory z POST na obiekt decyzji (BEZ zapisu do bazy). Wspólne
        dla walidacji, re-renderu po błędzie i finalnego zapisu — jedno źródło
        prawdy o tym, jak POST mapuje się na pola decyzji. ``parent_opcje`` /
        ``mapuj_opcje`` to TE SAME (zawężone do uczelni importu) pule co UI —
        ``_z_puli`` waliduje pk względem nich, więc spreparowany POST nie
        przypisze pracowników do jednostki innej uczelni."""
        pref = f"dec_{dec.pk}_"
        decyzja = self.request.POST.get(pref + "decyzja")
        if decyzja in prawidlowe:
            dec.decyzja = decyzja
        dec.wybrany_parent = self._z_puli(
            self.request.POST.get(pref + "parent"), parent_opcje
        )
        dec.wybrana_jednostka = self._z_puli(
            self.request.POST.get(pref + "wybrana"), mapuj_opcje
        )

    def get(self, request, *args, **kwargs):
        parent = self.parent_object
        return render(
            request,
            self.template_name,
            self._build_context(parent, list(self._decyzje())),
        )

    def post(self, request, *args, **kwargs):
        parent = self.parent_object
        if parent.stan != ImportPracownikow.STAN_PRZEANALIZOWANY:
            return HttpResponseBadRequest(
                "Decyzje o jednostkach można zmieniać tylko w podglądzie."
            )
        prawidlowe = {
            ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
            ImportPracownikowJednostka.DECYZJA_MAPUJ,
            ImportPracownikowJednostka.DECYZJA_POMIN,
        }
        # Pule zawężone do uczelni importu — te same dla UI i walidacji POST.
        parent_opcje, mapuj_opcje = self._pule_jednostek(
            parent.uczelnia_do_integracji()
        )
        decyzje = list(self._decyzje())
        for dec in decyzje:
            self._naloz_post(dec, prawidlowe, parent_opcje, mapuj_opcje)
        # Walidacja: „mapuj na istniejącą" bez wskazanej jednostki docelowej to
        # cicha pułapka — integracja zostawiłaby te wiersze niedopasowane.
        # Alarmuj i NIE zapisuj, ale RE-RENDERUJ z nałożonymi wartościami (BEZ
        # redirectu) — inaczej user traci wszystko, co ustawił w innych wierszach.
        bledne_pks = {
            dec.pk
            for dec in decyzje
            if dec.decyzja == ImportPracownikowJednostka.DECYZJA_MAPUJ
            and dec.wybrana_jednostka_id is None
        }
        if bledne_pks:
            nazwy = [dec.nazwa_zrodlowa for dec in decyzje if dec.pk in bledne_pks]
            messages.error(
                request,
                'Wybierz jednostkę docelową w kolumnie „Mapuj na" dla: '
                + ", ".join(nazwy),
            )
            return render(
                request,
                self.template_name,
                self._build_context(parent, decyzje, bledne_pks),
            )
        for dec in decyzje:
            dec.save(update_fields=["decyzja", "wybrany_parent", "wybrana_jednostka"])
        messages.success(request, "Zapisano decyzje o jednostkach.")
        return HttpResponseRedirect(
            reverse("import_pracownikow:jednostki", kwargs={"pk": parent.pk})
        )


class _WeryfikacjaSlownikaView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, View):
    """Baza ekranów weryfikacji decyzji o tytułach, stopniach i stanowiskach.

    Mirror ``WeryfikacjaJednostekView`` — słownik nie ma drzewa ani wydziału,
    więc prostszy. GET renderuje decyzje z kontrolkami (utwórz/mapuj/pomiń +
    edytowalne nazwa/skrót dla trybu ``brak`` + cel mapowania), POST zapisuje
    wszystkie decyzje naraz. Krok OPCJONALNY — import może iść z domyślnymi
    decyzjami (``akceptuj``), więc NIE bramkuje zatwierdzenia; służy do korekty
    przed commitem. Edycja tylko w stanie ``przeanalizowany`` (jak reszta
    decyzji podglądu).

    Podklasy różnią się tylko poniższymi atrybutami i szablonem."""

    group_required = GROUP_REQUIRED

    model_decyzji = None
    model_slownika = None
    # Related names: decyzje na imporcie i wiersze importu na decyzji.
    relacja_decyzji = None
    relacja_wierszy = None
    # Klucze obce decyzji do słownika.
    pole_auto = None
    pole_wybrane = None
    nazwa_url = None

    komunikat_tylko_podglad = None
    komunikat_bez_celu = None
    komunikat_zapisano = None

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _decyzje(self):
        """Decyzje z ujednoliconymi nazwami pól dla wspólnego szablonu:
        ``auto_dopasowanie`` (rekord słownika albo None) i ``wybrane_id``."""
        decyzje = list(
            getattr(self.parent_object, self.relacja_decyzji)
            .select_related(self.pole_auto, self.pole_wybrane)
            .annotate(liczba_osob=Count(self.relacja_wierszy, distinct=True))
            .order_by("nazwa_zrodlowa")
        )
        for dec in decyzje:
            dec.auto_dopasowanie = getattr(dec, self.pole_auto)
            dec.wybrane_id = getattr(dec, f"{self.pole_wybrane}_id")
        return decyzje

    def _przekieruj_na_ekran(self):
        return HttpResponseRedirect(
            reverse(self.nazwa_url, kwargs={"pk": self.parent_object.pk})
        )

    def get(self, request, *args, **kwargs):
        parent = self.parent_object
        model = self.model_decyzji
        decyzje = self._decyzje()
        ctx = {
            "parent_object": parent,
            "decyzje_brak": [d for d in decyzje if d.tryb == model.TRYB_BRAK],
            "decyzje_zgadywanie": [
                d for d in decyzje if d.tryb == model.TRYB_ZGADYWANIE
            ],
            "mapuj_opcje": self.model_slownika.objects.all().order_by("skrot"),
            "moze_edytowac": parent.stan == ImportPracownikow.STAN_PRZEANALIZOWANY,
            "DECYZJA_AKCEPTUJ": model.DECYZJA_AKCEPTUJ,
            "DECYZJA_MAPUJ": model.DECYZJA_MAPUJ,
            "DECYZJA_POMIN": model.DECYZJA_POMIN,
        }
        return render(request, self.template_name, ctx)

    def post(self, request, *args, **kwargs):
        parent = self.parent_object
        if parent.stan != ImportPracownikow.STAN_PRZEANALIZOWANY:
            return HttpResponseBadRequest(self.komunikat_tylko_podglad)
        model = self.model_decyzji
        decyzje = list(getattr(parent, self.relacja_decyzji).all())
        # Walidacja jak przy jednostkach: „mapuj" bez wskazanego celu to cicha
        # pułapka — alarmuj i nie zapisuj, dopóki user nie wskaże celu.
        bez_celu = [
            dec.nazwa_zrodlowa
            for dec in decyzje
            if request.POST.get(f"dec_{dec.pk}_decyzja") == model.DECYZJA_MAPUJ
            and not (request.POST.get(f"dec_{dec.pk}_wybrana") or "")
        ]
        if bez_celu:
            messages.error(request, self.komunikat_bez_celu + ", ".join(bez_celu))
            return self._przekieruj_na_ekran()
        for dec in decyzje:
            self._zapisz_decyzje(dec)
        messages.success(request, self.komunikat_zapisano)
        return self._przekieruj_na_ekran()

    def _zapisz_decyzje(self, dec):
        """Przenosi na decyzję wartości jej wiersza formularza i zapisuje ją."""
        model = self.model_decyzji
        dane = self.request.POST
        pref = f"dec_{dec.pk}_"
        decyzja = dane.get(pref + "decyzja")
        if decyzja in {
            model.DECYZJA_AKCEPTUJ,
            model.DECYZJA_MAPUJ,
            model.DECYZJA_POMIN,
        }:
            dec.decyzja = decyzja
        # isdigit guard: nienumeryczny pk z POST-a nie może wywrócić widoku
        # (filter(pk="abc") → ValueError → 500). Pula UI to cały słownik, więc
        # nie zawężamy querysetu — tylko bronimy przed nie-liczbą.
        mapuj_id = (dane.get(pref + "wybrana") or "").strip()
        wybrany = (
            self.model_slownika.objects.filter(pk=int(mapuj_id)).first()
            if mapuj_id.isdigit()
            else None
        )
        setattr(dec, self.pole_wybrane, wybrany)
        update_fields = ["decyzja", self.pole_wybrane]
        # Nazwa/skrót edytowalne TYLKO dla „do utworzenia” (tryb brak) — dla
        # zgadywania rozstrzyga auto-dopasowanie/wybór, nie tworzymy.
        if dec.tryb == model.TRYB_BRAK:
            nazwa = dane.get(pref + "nazwa")
            if nazwa is not None:
                dec.nazwa_do_utworzenia = nazwa.strip()[:512]
                update_fields.append("nazwa_do_utworzenia")
            skrot = dane.get(pref + "skrot")
            if skrot is not None:
                dec.skrot_do_utworzenia = skrot.strip()[:128]
                update_fields.append("skrot_do_utworzenia")
        dec.save(update_fields=update_fields)


class WeryfikacjaTytulowView(_WeryfikacjaSlownikaView):
    """Ekran weryfikacji decyzji o tytułach."""

    template_name = "import_pracownikow/weryfikacja_tytulow.html"
    model_decyzji = ImportPracownikowTytul
    model_slownika = Tytul
    relacja_decyzji = "tytuly_do_decyzji"
    relacja_wierszy = "wiersze_tytul"
    pole_auto = "auto_tytul"
    pole_wybrane = "wybrany_tytul"
    nazwa_url = "import_pracownikow:tytuly"
    komunikat_tylko_podglad = "Decyzje o tytułach można zmieniać tylko w podglądzie."
    komunikat_bez_celu = 'Wybierz tytuł docelowy w kolumnie „Mapuj na" dla: '
    komunikat_zapisano = "Zapisano decyzje o tytułach."


class WeryfikacjaStopniView(_WeryfikacjaSlownikaView):
    """Ekran weryfikacji decyzji o stopniach służbowych."""

    template_name = "import_pracownikow/weryfikacja_stopni.html"
    model_decyzji = ImportPracownikowStopien
    model_slownika = StopienSluzbowy
    relacja_decyzji = "stopnie_do_decyzji"
    relacja_wierszy = "wiersze_stopien"
    pole_auto = "auto_stopien"
    pole_wybrane = "wybrany_stopien"
    nazwa_url = "import_pracownikow:stopnie"
    komunikat_tylko_podglad = "Decyzje o stopniach można zmieniać tylko w podglądzie."
    komunikat_bez_celu = 'Wybierz stopień docelowy w kolumnie „Mapuj na" dla: '
    komunikat_zapisano = "Zapisano decyzje o stopniach służbowych."


class WeryfikacjaStanowiskView(_WeryfikacjaSlownikaView):
    """Ekran weryfikacji decyzji o stanowiskach dydaktycznych."""

    template_name = "import_pracownikow/weryfikacja_stanowisk.html"
    model_decyzji = ImportPracownikowStanowisko
    model_slownika = StanowiskoDydaktyczne
    relacja_decyzji = "stanowiska_do_decyzji"
    relacja_wierszy = "wiersze_stanowisko"
    pole_auto = "auto_stanowisko"
    pole_wybrane = "wybrane_stanowisko"
    nazwa_url = "import_pracownikow:stanowiska"
    komunikat_tylko_podglad = (
        "Decyzje o stanowiskach można zmieniać tylko w podglądzie."
    )
    komunikat_bez_celu = 'Wybierz stanowisko docelowe w kolumnie „Mapuj na" dla: '
    komunikat_zapisano = "Zapisano decyzje o stanowiskach dydaktycznych."
