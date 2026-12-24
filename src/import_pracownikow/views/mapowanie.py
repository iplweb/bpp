"""Ekran mapowania kolumn pliku."""

from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.views.generic import FormView

from import_common.exceptions import (
    BadNoOfSheetsException,
    HeaderNotFoundException,
    NiebezpiecznyPlikException,
)
from import_pracownikow.forms import MapowanieForm
from import_pracownikow.mapping import dopasuj_profil, wybierz_profil_fallback
from import_pracownikow.models import ImportPracownikow, ProfilMapowania

from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin

# Stany, w których mapowanie jest dozwolone (przed commitem). NIE zmapowany na
# zintegrowanym — kasowanie wierszy zniszczyłoby audyt log_zmian (spec §4).
_STANY_MAPOWALNE = (
    ImportPracownikow.STAN_UTWORZONY,
    ImportPracownikow.STAN_ZMAPOWANY,
    ImportPracownikow.STAN_PRZEANALIZOWANY,
)


class MapowanieView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, FormView):
    """Ekran mapowania kolumn. GET: auto-propozycja (lub profil) + próbka.
    POST: zapis mapowania + ewentualny profil → stan zmapowany → (re)enqueue."""

    group_required = GROUP_REQUIRED
    form_class = MapowanieForm
    template_name = "import_pracownikow/mapowanie.html"

    @cached_property
    def object(self):
        obj = get_object_or_404(
            ImportPracownikow, pk=self.kwargs["pk"], owner=self.request.user
        )
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _przygotuj(self, request):
        """Wywoływane z get()/post() (PO kontroli dostępu GroupRequiredMixin,
        żeby nie robić I/O pliku dla anonimowego/bez-grupy usera). Zwraca
        ``HttpResponseRedirect`` (błąd) albo ``None`` (OK)."""
        if self.object.stan not in _STANY_MAPOWALNE:
            messages.error(
                request, "Tego importu nie można już mapować (zatwierdzony)."
            )
            return HttpResponseRedirect(reverse("import_pracownikow:index"))
        try:
            self._naglowki, self._probka = self.object.naglowki_i_probka()
        except HeaderNotFoundException:
            messages.error(
                request,
                "Nie rozpoznano wiersza nagłówka w pliku — sprawdź, czy plik "
                "zawiera kolumny takie jak nazwisko / imię / jednostka.",
            )
            return HttpResponseRedirect(reverse("import_pracownikow:index"))
        except (BadNoOfSheetsException, NiebezpiecznyPlikException) as exc:
            # „Jeden arkusz = jeden import" — plik wieloarkuszowy (np. dwie
            # uczelnie w jednym skoroszycie) odrzucamy z czytelnym komunikatem;
            # tak samo plik ponad limit rozmiaru / po dekompresji.
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("import_pracownikow:index"))
        if not self._naglowki:
            messages.error(request, "Plik nie zawiera kolumn do zmapowania.")
            return HttpResponseRedirect(reverse("import_pracownikow:index"))
        return None

    def get(self, request, *args, **kwargs):
        return self._przygotuj(request) or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self._przygotuj(request) or super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["naglowki"] = self._naglowki
        profil = dopasuj_profil(
            self._naglowki, self.uczelnia_biezaca
        ) or wybierz_profil_fallback(self._naglowki, self.uczelnia_biezaca)
        # Zapamiętaj na instancji dla get_context_data (info w szablonie §13).
        self._profil_zastosowany = profil
        if profil is not None:
            kwargs["initial_mapowanie"] = profil.mapowanie
            initial = kwargs.get("initial") or {}
            initial["profil_zastosowany"] = profil.pk
            kwargs["initial"] = initial
        return kwargs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["object"] = self.object
        ctx["probka_rows"] = [
            [w.get(h, "") for h in self._naglowki] for w in self._probka
        ]
        profil = getattr(self, "_profil_zastosowany", None)
        ctx["profil_zastosowany_nazwa"] = profil.nazwa if profil else None
        return ctx

    def form_valid(self, form):
        obj = self.object
        obj.mapowanie_kolumn = form.mapowanie()
        obj.stan = ImportPracownikow.STAN_ZMAPOWANY
        obj.tworz_brakujace_jednostki = form.cleaned_data.get(
            "tworz_brakujace_jednostki", True
        )
        obj.tworz_brakujace_tytuly = form.cleaned_data.get(
            "tworz_brakujace_tytuly", True
        )
        obj.tworz_brakujace_stopnie = form.cleaned_data.get(
            "tworz_brakujace_stopnie", True
        )
        obj.tworz_brakujace_stanowiska = form.cleaned_data.get(
            "tworz_brakujace_stanowiska", True
        )
        # on_restart() kasuje wiersze podglądu (stan==zmapowany) — inaczej
        # ponowna analiza by je zduplikowała.
        obj.on_restart()
        # Reset pól operacji liveops (jak RestartView.post) — inaczej po
        # anulowanym/zakończonym przebiegu enqueue rusza z brudnym stanem
        # (cancel_requested=True → natychmiastowe „cancelled").
        pola_liveops = obj.reset_liveops_state()
        obj.save(
            update_fields=[
                "mapowanie_kolumn",
                "stan",
                "tworz_brakujace_jednostki",
                "tworz_brakujace_tytuly",
                "tworz_brakujace_stopnie",
                "tworz_brakujace_stanowiska",
            ]
            + pola_liveops
        )

        if form.cleaned_data.get("zapisz_profil"):
            ProfilMapowania.objects.update_or_create(
                uczelnia=self.uczelnia_biezaca,
                nazwa=form.cleaned_data["nazwa_profilu"],
                defaults={
                    "mapowanie": obj.mapowanie_kolumn,
                    "utworzony_przez": self.request.user,
                    "ostatnio_uzyty": timezone.now(),
                },
            )

        # Stempel „ostatnio użyty" na zastosowanym profilu (fallback/dopasowany) —
        # dzięki temu wybierz_profil_fallback następnym razem podniesie właśnie ten.
        profil_pk = form.cleaned_data.get("profil_zastosowany")
        if profil_pk:
            ProfilMapowania.objects.filter(pk=profil_pk).update(
                ostatnio_uzyty=timezone.now()
            )

        obj.enqueue()
        return HttpResponseRedirect(obj.get_absolute_url())
