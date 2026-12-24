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


class WeryfikacjaTytulowView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, View):
    """Ekran weryfikacji decyzji o tytułach (do utworzenia / auto-dopasowane).

    Mirror ``WeryfikacjaJednostekView`` — tytuł nie ma drzewa ani wydziału,
    więc prostszy. GET renderuje decyzje z kontrolkami (utwórz/mapuj/pomiń +
    edytowalne nazwa/skrót dla trybu ``brak`` + cel mapowania), POST zapisuje
    wszystkie decyzje naraz. Krok OPCJONALNY — import może iść z domyślnymi
    decyzjami (``akceptuj``), więc NIE bramkuje zatwierdzenia; służy do korekty
    przed commitem. Edycja tylko w stanie ``przeanalizowany`` (jak reszta
    decyzji podglądu)."""

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/weryfikacja_tytulow.html"

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _decyzje(self):
        return (
            self.parent_object.tytuly_do_decyzji.select_related(
                "auto_tytul", "wybrany_tytul"
            )
            .annotate(liczba_osob=Count("wiersze_tytul", distinct=True))
            .order_by("nazwa_zrodlowa")
        )

    def get(self, request, *args, **kwargs):
        parent = self.parent_object
        decyzje = list(self._decyzje())
        ctx = {
            "parent_object": parent,
            "decyzje_brak": [
                d for d in decyzje if d.tryb == ImportPracownikowTytul.TRYB_BRAK
            ],
            "decyzje_zgadywanie": [
                d for d in decyzje if d.tryb == ImportPracownikowTytul.TRYB_ZGADYWANIE
            ],
            "mapuj_opcje": Tytul.objects.all().order_by("skrot"),
            "moze_edytowac": parent.stan == ImportPracownikow.STAN_PRZEANALIZOWANY,
            "DECYZJA_AKCEPTUJ": ImportPracownikowTytul.DECYZJA_AKCEPTUJ,
            "DECYZJA_MAPUJ": ImportPracownikowTytul.DECYZJA_MAPUJ,
            "DECYZJA_POMIN": ImportPracownikowTytul.DECYZJA_POMIN,
        }
        return render(request, self.template_name, ctx)

    def post(self, request, *args, **kwargs):
        parent = self.parent_object
        if parent.stan != ImportPracownikow.STAN_PRZEANALIZOWANY:
            return HttpResponseBadRequest(
                "Decyzje o tytułach można zmieniać tylko w podglądzie."
            )
        prawidlowe = {
            ImportPracownikowTytul.DECYZJA_AKCEPTUJ,
            ImportPracownikowTytul.DECYZJA_MAPUJ,
            ImportPracownikowTytul.DECYZJA_POMIN,
        }
        decyzje = list(parent.tytuly_do_decyzji.all())
        # Walidacja jak przy jednostkach: „mapuj" bez wskazanego tytułu to cicha
        # pułapka — alarmuj i nie zapisuj, dopóki user nie wskaże celu.
        bez_celu = [
            dec.nazwa_zrodlowa
            for dec in decyzje
            if request.POST.get(f"dec_{dec.pk}_decyzja")
            == ImportPracownikowTytul.DECYZJA_MAPUJ
            and not (request.POST.get(f"dec_{dec.pk}_wybrana") or "")
        ]
        if bez_celu:
            messages.error(
                request,
                'Wybierz tytuł docelowy w kolumnie „Mapuj na" dla: '
                + ", ".join(bez_celu),
            )
            return HttpResponseRedirect(
                reverse("import_pracownikow:tytuly", kwargs={"pk": parent.pk})
            )
        for dec in decyzje:
            pref = f"dec_{dec.pk}_"
            decyzja = request.POST.get(pref + "decyzja")
            if decyzja in prawidlowe:
                dec.decyzja = decyzja
            # isdigit guard: nienumeryczny pk z POST-a nie może wywrócić widoku
            # (Tytul.objects.filter(pk="abc") → ValueError → 500). Pula UI dla
            # tytułów to wszystkie Tytul, więc nie zawężamy querysetu — tylko
            # bronimy przed nie-liczbą.
            mapuj_id = (request.POST.get(pref + "wybrana") or "").strip()
            dec.wybrany_tytul = (
                Tytul.objects.filter(pk=int(mapuj_id)).first()
                if mapuj_id.isdigit()
                else None
            )
            update_fields = ["decyzja", "wybrany_tytul"]
            # Nazwa/skrót edytowalne TYLKO dla „do utworzenia” (tryb brak) —
            # dla zgadywania rozstrzyga auto_tytul/wybrany_tytul, nie tworzymy.
            if dec.tryb == ImportPracownikowTytul.TRYB_BRAK:
                nazwa = request.POST.get(pref + "nazwa")
                if nazwa is not None:
                    dec.nazwa_do_utworzenia = nazwa.strip()[:512]
                    update_fields.append("nazwa_do_utworzenia")
                skrot = request.POST.get(pref + "skrot")
                if skrot is not None:
                    dec.skrot_do_utworzenia = skrot.strip()[:128]
                    update_fields.append("skrot_do_utworzenia")
            dec.save(update_fields=update_fields)
        messages.success(request, "Zapisano decyzje o tytułach.")
        return HttpResponseRedirect(
            reverse("import_pracownikow:tytuly", kwargs={"pk": parent.pk})
        )


class WeryfikacjaStopniView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, View):
    """Ekran weryfikacji decyzji o stopniach służbowych (mirror
    ``WeryfikacjaTytulowView``)."""

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/weryfikacja_stopni.html"

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _decyzje(self):
        return (
            self.parent_object.stopnie_do_decyzji.select_related(
                "auto_stopien", "wybrany_stopien"
            )
            .annotate(liczba_osob=Count("wiersze_stopien", distinct=True))
            .order_by("nazwa_zrodlowa")
        )

    def get(self, request, *args, **kwargs):
        parent = self.parent_object
        decyzje = list(self._decyzje())
        ctx = {
            "parent_object": parent,
            "decyzje_brak": [
                d for d in decyzje if d.tryb == ImportPracownikowStopien.TRYB_BRAK
            ],
            "decyzje_zgadywanie": [
                d for d in decyzje if d.tryb == ImportPracownikowStopien.TRYB_ZGADYWANIE
            ],
            "mapuj_opcje": StopienSluzbowy.objects.all().order_by("skrot"),
            "moze_edytowac": parent.stan == ImportPracownikow.STAN_PRZEANALIZOWANY,
            "DECYZJA_AKCEPTUJ": ImportPracownikowStopien.DECYZJA_AKCEPTUJ,
            "DECYZJA_MAPUJ": ImportPracownikowStopien.DECYZJA_MAPUJ,
            "DECYZJA_POMIN": ImportPracownikowStopien.DECYZJA_POMIN,
        }
        return render(request, self.template_name, ctx)

    def post(self, request, *args, **kwargs):
        parent = self.parent_object
        if parent.stan != ImportPracownikow.STAN_PRZEANALIZOWANY:
            return HttpResponseBadRequest(
                "Decyzje o stopniach można zmieniać tylko w podglądzie."
            )
        prawidlowe = {
            ImportPracownikowStopien.DECYZJA_AKCEPTUJ,
            ImportPracownikowStopien.DECYZJA_MAPUJ,
            ImportPracownikowStopien.DECYZJA_POMIN,
        }
        decyzje = list(parent.stopnie_do_decyzji.all())
        bez_celu = [
            dec.nazwa_zrodlowa
            for dec in decyzje
            if request.POST.get(f"dec_{dec.pk}_decyzja")
            == ImportPracownikowStopien.DECYZJA_MAPUJ
            and not (request.POST.get(f"dec_{dec.pk}_wybrana") or "")
        ]
        if bez_celu:
            messages.error(
                request,
                'Wybierz stopień docelowy w kolumnie „Mapuj na" dla: '
                + ", ".join(bez_celu),
            )
            return HttpResponseRedirect(
                reverse("import_pracownikow:stopnie", kwargs={"pk": parent.pk})
            )
        for dec in decyzje:
            pref = f"dec_{dec.pk}_"
            decyzja = request.POST.get(pref + "decyzja")
            if decyzja in prawidlowe:
                dec.decyzja = decyzja
            mapuj_id = (request.POST.get(pref + "wybrana") or "").strip()
            dec.wybrany_stopien = (
                StopienSluzbowy.objects.filter(pk=int(mapuj_id)).first()
                if mapuj_id.isdigit()
                else None
            )
            update_fields = ["decyzja", "wybrany_stopien"]
            if dec.tryb == ImportPracownikowStopien.TRYB_BRAK:
                nazwa = request.POST.get(pref + "nazwa")
                if nazwa is not None:
                    dec.nazwa_do_utworzenia = nazwa.strip()[:512]
                    update_fields.append("nazwa_do_utworzenia")
                skrot = request.POST.get(pref + "skrot")
                if skrot is not None:
                    dec.skrot_do_utworzenia = skrot.strip()[:128]
                    update_fields.append("skrot_do_utworzenia")
            dec.save(update_fields=update_fields)
        messages.success(request, "Zapisano decyzje o stopniach służbowych.")
        return HttpResponseRedirect(
            reverse("import_pracownikow:stopnie", kwargs={"pk": parent.pk})
        )


class WeryfikacjaStanowiskView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, View):
    """Ekran weryfikacji decyzji o stanowiskach dydaktycznych (mirror
    ``WeryfikacjaStopniView``)."""

    group_required = GROUP_REQUIRED
    template_name = "import_pracownikow/weryfikacja_stanowisk.html"

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _decyzje(self):
        return (
            self.parent_object.stanowiska_do_decyzji.select_related(
                "auto_stanowisko", "wybrane_stanowisko"
            )
            .annotate(liczba_osob=Count("wiersze_stanowisko", distinct=True))
            .order_by("nazwa_zrodlowa")
        )

    def get(self, request, *args, **kwargs):
        parent = self.parent_object
        decyzje = list(self._decyzje())
        ctx = {
            "parent_object": parent,
            "decyzje_brak": [
                d for d in decyzje if d.tryb == ImportPracownikowStanowisko.TRYB_BRAK
            ],
            "decyzje_zgadywanie": [
                d
                for d in decyzje
                if d.tryb == ImportPracownikowStanowisko.TRYB_ZGADYWANIE
            ],
            "mapuj_opcje": StanowiskoDydaktyczne.objects.all().order_by("skrot"),
            "moze_edytowac": parent.stan == ImportPracownikow.STAN_PRZEANALIZOWANY,
            "DECYZJA_AKCEPTUJ": ImportPracownikowStanowisko.DECYZJA_AKCEPTUJ,
            "DECYZJA_MAPUJ": ImportPracownikowStanowisko.DECYZJA_MAPUJ,
            "DECYZJA_POMIN": ImportPracownikowStanowisko.DECYZJA_POMIN,
        }
        return render(request, self.template_name, ctx)

    def post(self, request, *args, **kwargs):
        parent = self.parent_object
        if parent.stan != ImportPracownikow.STAN_PRZEANALIZOWANY:
            return HttpResponseBadRequest(
                "Decyzje o stanowiskach można zmieniać tylko w podglądzie."
            )
        prawidlowe = {
            ImportPracownikowStanowisko.DECYZJA_AKCEPTUJ,
            ImportPracownikowStanowisko.DECYZJA_MAPUJ,
            ImportPracownikowStanowisko.DECYZJA_POMIN,
        }
        decyzje = list(parent.stanowiska_do_decyzji.all())
        bez_celu = [
            dec.nazwa_zrodlowa
            for dec in decyzje
            if request.POST.get(f"dec_{dec.pk}_decyzja")
            == ImportPracownikowStanowisko.DECYZJA_MAPUJ
            and not (request.POST.get(f"dec_{dec.pk}_wybrana") or "")
        ]
        if bez_celu:
            messages.error(
                request,
                'Wybierz stanowisko docelowe w kolumnie „Mapuj na" dla: '
                + ", ".join(bez_celu),
            )
            return HttpResponseRedirect(
                reverse("import_pracownikow:stanowiska", kwargs={"pk": parent.pk})
            )
        for dec in decyzje:
            pref = f"dec_{dec.pk}_"
            decyzja = request.POST.get(pref + "decyzja")
            if decyzja in prawidlowe:
                dec.decyzja = decyzja
            mapuj_id = (request.POST.get(pref + "wybrana") or "").strip()
            dec.wybrane_stanowisko = (
                StanowiskoDydaktyczne.objects.filter(pk=int(mapuj_id)).first()
                if mapuj_id.isdigit()
                else None
            )
            update_fields = ["decyzja", "wybrane_stanowisko"]
            if dec.tryb == ImportPracownikowStanowisko.TRYB_BRAK:
                nazwa = request.POST.get(pref + "nazwa")
                if nazwa is not None:
                    dec.nazwa_do_utworzenia = nazwa.strip()[:512]
                    update_fields.append("nazwa_do_utworzenia")
                skrot = request.POST.get(pref + "skrot")
                if skrot is not None:
                    dec.skrot_do_utworzenia = skrot.strip()[:128]
                    update_fields.append("skrot_do_utworzenia")
            dec.save(update_fields=update_fields)
        messages.success(request, "Zapisano decyzje o stanowiskach dydaktycznych.")
        return HttpResponseRedirect(
            reverse("import_pracownikow:stanowiska", kwargs={"pk": parent.pk})
        )
