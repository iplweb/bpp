"""Lista importów i formularz nowego importu."""

from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.views.generic import ListView
from liveops.views import CreateLiveOperationView

from bpp.views.mixins import PrzekierujGdyPustaListaMixin
from import_pracownikow.forms import NowyImportForm
from import_pracownikow.models import ImportPracownikow

from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin


class ListaImportowView(
    PrzekierujGdyPustaListaMixin,
    GroupRequiredMixin,
    WymagajUczelniZRequestuMixin,
    ListView,
):
    """Lista importów bieżącego użytkownika (w zakresie bieżącej uczelni).

    Dawniej long_running.LongRunningOperationsView. Teraz zwykły owner-scoped
    ListView — strona live (postęp/wynik) jest osobno, pod centralnym
    ``liveops:live`` (link przez ``object.get_absolute_url``). Multi-hosted:
    dodatkowo zawężone do uczelni z requestu (``widoczne_dla_uczelni``).
    """

    group_required = GROUP_REQUIRED
    model = ImportPracownikow
    template_name = "import_pracownikow/importpracownikow_list.html"
    url_gdy_pusta = "import_pracownikow:new"

    def get_queryset(self):
        return (
            ImportPracownikow.widoczne_dla_uczelni(self.uczelnia_biezaca)
            .filter(owner=self.request.user)
            .order_by("-created_on")
        )


class NowyImportView(
    GroupRequiredMixin, WymagajUczelniZRequestuMixin, CreateLiveOperationView
):
    """Formularz nowego importu.

    ``CreateLiveOperationView`` (liveops) sam ustawia owner, zapisuje,
    kolejkuje operację i przekierowuje na ``get_absolute_url()`` czyli
    centralną stronę live. Gating grupy — braces GroupRequiredMixin
    (superuser-exempt, jak w long_running).
    """

    group_required = GROUP_REQUIRED
    model = ImportPracownikow
    form_class = NowyImportForm

    def get(self, request, *args, **kwargs):
        if ImportPracownikow.objects.filter(
            owner=request.user, stan=ImportPracownikow.STAN_PRZEANALIZOWANY
        ).exists():
            messages.warning(
                request,
                "Masz niezatwierdzony import w podglądzie — nowa analiza może "
                "unieważnić jego wynik.",
            )
        return super().get(request, *args, **kwargs)

    def form_valid(self, form):
        # NIE enqueue — najpierw ekran mapowania (analiza dopiero po zmapowaniu).
        self.object = form.save(commit=False)
        self.object.owner = self.request.user
        # Multi-hosted: łapiemy uczelnię z requestu (host → Site → Uczelnia) i
        # utrwalamy na imporcie — integracja biegnie w tle (bez requestu), a przy
        # >1 uczelni to JEDYNE wiarygodne źródło. Bez tego FAZA 0 nie utworzyłaby
        # jednostek (get_single_uczelnia_or_none() = None). None (domena
        # nierozstrzygnięta) → ostrzeżenie nad listą jednostek, nie ciche pominięcie.
        self.object.uczelnia = self.uczelnia_biezaca  # bramka gwarantuje non-None
        self.object.stan = ImportPracownikow.STAN_UTWORZONY
        self.object.save()
        return HttpResponseRedirect(
            reverse("import_pracownikow:mapowanie", kwargs={"pk": self.object.pk})
        )
