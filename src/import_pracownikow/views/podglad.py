"""Przegląd (hub) importu."""

from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.generic import DetailView

from import_pracownikow.models import ImportPracownikow

from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin


class PodgladImportuView(GroupRequiredMixin, WymagajUczelniZRequestuMixin, DetailView):
    """Hub „szczegóły importu" — landing z 2–4 kafelkami (Jednostki / Ludzie z
    XLS / Ludzie spoza XLS / Tytuły) i skupionymi podstronami.

    Nowy główny punkt wejścia „szczegóły importu" (z listy importów i panelu
    wyniku live). Owner/superuser-scoped (jak ``ImportPracownikowResultsView``).
    Kafelki Jednostki/Tytuły są WARUNKOWE (tylko gdy są decyzje do
    rozstrzygnięcia); Ludzie z XLS / spoza XLS — zawsze."""

    group_required = GROUP_REQUIRED
    model = ImportPracownikow
    template_name = "import_pracownikow/przeglad.html"
    context_object_name = "parent_object"

    def get_object(self, queryset=None):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def get(self, request, *args, **kwargs):
        # Item 4: flash po auto-redircie z zapisu struktury (Krok 1 → Krok 2).
        # ``get_success_url`` dokleja ``?zapisano=struktura`` (messages nie
        # działa z celery ``on_commit``, więc komunikat ustawiamy tu, na
        # fresh-GET po redircie liveops).
        if request.GET.get("zapisano") == "struktura":
            messages.success(
                request,
                "Struktura zapisana. Teraz sprawdź dopasowania osób poniżej "
                "i zaimportuj je do bazy (Krok 2).",
            )
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        parent = self.object
        ludzie = parent.liczniki_ludzi_z_xls()
        odpiecia_count = parent.odpiecia.count()
        pary_z_pliku_puste = len(parent.pary_z_pliku()) == 0
        ctx.update(
            {
                "liczniki_ludzi": ludzie,
                "ludzie_do_akceptacji": ludzie["wielu"] + ludzie["brak"],
                "liczniki_jednostek": parent.liczniki_jednostek(),
                "liczniki_tytulow": parent.liczniki_tytulow(),
                "pokaz_jednostki": parent.jednostki_do_decyzji.exists(),
                "pokaz_tytuly": parent.tytuly_do_decyzji.exists(),
                # Item 2: „Zobacz tytuły" w Kroku 1 nawet gdy wszystko dopasowane.
                "ma_tytuly": parent.ma_tytuly,
                # Item 3: bramka — import osób zablokowany, dopóki są tytuły z
                # pliku nierozstrzygnięte (do utworzenia, nie zmaterializowane).
                "tytuly_wymagaja_rozstrzygniecia": (
                    parent.tytuly_wymagaja_rozstrzygniecia
                ),
                "liczniki_stopni": parent.liczniki_stopni(),
                "liczniki_stanowisk": parent.liczniki_stanowisk(),
                "pokaz_stopnie": parent.stopnie_do_decyzji.exists(),
                "pokaz_stanowiska": parent.stanowiska_do_decyzji.exists(),
                # Bramka Kroku 2 (finding #2): import osób nie tworzy słowników
                # po cichu — dowolny nierozstrzygnięty słownik blokuje.
                "slowniki_wymagaja_rozstrzygniecia": (
                    parent.tytuly_wymagaja_rozstrzygniecia
                    or parent.stopnie_wymagaja_rozstrzygniecia
                    or parent.stanowiska_wymagaja_rozstrzygniecia
                ),
                # „Zapisz jednostki + słowniki" (zakres=struktura) ma sens, gdy
                # jest COKOLWIEK słownikowego do utworzenia poza jednostkami.
                "pokaz_struktura_slowniki": (
                    parent.tytuly_do_decyzji.exists()
                    or parent.stopnie_do_decyzji.exists()
                    or parent.stanowiska_do_decyzji.exists()
                ),
                "odpiecia_count": odpiecia_count,
                "pary_z_pliku_puste": pary_z_pliku_puste,
                # Ostrzeżenie: wszystkie jednostki odroczone → wszystkie aktywne
                # AJ uczelni flagowane jako „spoza pliku" (znane ograniczenie).
                "ostrzezenie_odpiecia": pary_z_pliku_puste and odpiecia_count > 0,
                "stan": parent.stan,
                # Dwustopniowy hub: Krok 1 = struktura (w podglądzie), Krok 2 =
                # osoby (dopiero po zapisaniu struktury). Wymusza „najpierw
                # jednostki, potem autorzy" i chowa szczegóły osób do Kroku 2.
                "faza_struktury": parent.faza_struktury,
                "faza_osob": parent.faza_osob,
                "moze_zapisac_strukture": parent.faza_struktury,
                "moze_importowac_osoby": parent.faza_osob,
                "pokaz_ludzi": (
                    parent.faza_osob
                    or parent.stan == ImportPracownikow.STAN_ZINTEGROWANY
                ),
                # Item 6: ekran audytu (log zmian) ma sens po pełnej integracji
                # osób — wtedy wiersze mają zapisany log_zmian.
                "pokaz_audyt": parent.stan == ImportPracownikow.STAN_ZINTEGROWANY,
                # Ostrzeżenie finalizacji (spec nadpisywania dat §3.5):
                # licznik liczony tylko w fazie osób — w Kroku 1 formularz
                # zapisu osób i tak się nie renderuje.
                "nadpisywanie_dat_wlaczone": parent.nadpisuj_daty_zatrudnienia,
                "liczba_nadpisan_dat": (
                    parent.liczba_nadpisan_dat() if parent.faza_osob else 0
                ),
            }
        )
        return ctx
