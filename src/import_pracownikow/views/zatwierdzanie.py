"""Zatwierdzanie importu i ponowienie analizy."""

from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse
from liveops.views import RestartView

from import_common.exceptions import BadNoOfSheetsException, NiebezpiecznyPlikException
from import_pracownikow.models import ImportPracownikow

from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin


class _PkOwnerRestartMixin(
    GroupRequiredMixin, WymagajUczelniZRequestuMixin, RestartView
):
    """Wspólny ``get_object`` dla widoków restartu — URL ma tylko ``pk``
    (bez ``op_type``), więc nadpisujemy ``OpTypeObjectMixin.get_object``
    i rozwiązujemy konkretny model wprost, owner-scoped.

    Bramka grupy (#508 F4): liveops ``BaseLiveOperationMixin`` gejtuje tylko
    gdy ``LIVEOPS["REQUIRED_GROUP"]`` jest ustawione — w BPP NIE jest, więc
    tamta bramka to no-op. Dokładamy braces ``GroupRequiredMixin`` (konwencja
    projektu, jak reszta widoków importu), inaczej dowolny zalogowany user
    odpaliłby integrację / restart analizy (akcje destrukcyjne, skala importu).
    """

    model = ImportPracownikow
    group_required = GROUP_REQUIRED

    def get_object(self, queryset=None):
        obj = get_object_or_404(
            ImportPracownikow, pk=self.kwargs["pk"], owner=self.request.user
        )
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj


class ZatwierdzImportView(_PkOwnerRestartMixin):
    """Zatwierdza dry-run (analizę) i uruchamia integrację na już
    zapisanym pliku (bez ponownego uploadu).

    Ustawiamy stan na ``zatwierdzony`` (żeby ``on_restart()`` NIE skasował
    wierszy podglądu — kasuje tylko gdy stan==utworzony lub zmapowany) i delegujemy
    resztę do bazowego POST-a liveops ``RestartView`` (reset stanu
    operacji, re-enqueue, przekierowanie na stronę live).

    ``zakres`` (POST) wybiera co integracja utworzy: pełny import (osoby +
    struktura), same jednostki, albo jednostki + tytuły (bez osób).

    Bramka „najpierw struktura, potem osoby":
    - zakres STRUKTURALNY (jednostki / jednostki+tytuły) wolno odpalić z podglądu
      (``przeanalizowany``, Krok 1) LUB z fazy osób (``struktura_zintegrowana``,
      Krok 2) — to drugie służy DOTWORZENIU odłożonych tytułów przed importem
      osób (item 3; idempotentne — reconcilery mają guard
      ``utworzona``/``utworzony``);
    - PEŁNY import (osoby) TYLKO po zapisaniu struktury
      (``struktura_zintegrowana``, Krok 2) i TYLKO gdy nie ma nierozstrzygniętych
      tytułów z pliku (item 3 — import osób nie tworzy tytułów po cichu).
      Importowanie osób bez rozstrzygniętych jednostek nie ma sensu.
    Nieznana/brakująca wartość ``zakres`` → PELNY.
    """

    _ZAKRESY_PRAWIDLOWE = {z for z, _ in ImportPracownikow.ZAKRES_CHOICES}

    def post(self, request, *args, **kwargs):
        obj = self.get_object()  # 404 dla nie-ownera
        zakres = request.POST.get("zakres", ImportPracownikow.ZAKRES_PELNY)
        if zakres not in self._ZAKRESY_PRAWIDLOWE:
            zakres = ImportPracownikow.ZAKRES_PELNY

        # Skrót „Przejdź do kolejnego kroku": gdy zapis struktury (same jednostki)
        # NIC nie utworzy (wszystkie decyzje to auto-dopasowania do istniejących),
        # integracja jest de-facto no-opem strukturalnym. Uruchamiamy ją
        # SYNCHRONICZNIE (materializuje ewentualne guessy → podłącza wiersze) i
        # lądujemy PROSTO w Kroku 2, z pominięciem strony live „Struktura
        # zapisana" — skoro nic nie zapisano, celebracja byłaby myląca.
        if zakres == ImportPracownikow.ZAKRES_JEDNOSTKI and obj.nic_do_utworzenia:
            return self._przejdz_do_kroku2_synchronicznie(request, obj)

        if zakres == ImportPracownikow.ZAKRES_JEDNOSTKI:
            # Same jednostki — tylko z podglądu (Krok 1). Po zapisaniu struktury
            # nie ma sensu ich zapisywać ponownie.
            stany_wymagane = {ImportPracownikow.STAN_PRZEANALIZOWANY}
            blad = "Zapis samych jednostek jest możliwy tylko z podglądu (Krok 1)."
        elif zakres == ImportPracownikow.ZAKRES_STRUKTURA:
            # Jednostki + tytuły: z podglądu (Krok 1) ALBO dotworzenie odłożonych
            # tytułów w fazie osób (Krok 2, item 3; idempotentne — reconcilery
            # jednostek/tytułów mają guard ``utworzona``/``utworzony``).
            stany_wymagane = {
                ImportPracownikow.STAN_PRZEANALIZOWANY,
                ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA,
            }
            blad = (
                "Strukturę można zapisać z podglądu (Krok 1) albo dotworzyć "
                "brakujące tytuły w fazie osób (Krok 2)."
            )
        else:
            # PELNY = import osób: dopiero po zapisaniu struktury i po
            # rozstrzygnięciu słowników (item 3 / spec §12 finding #2 — brak
            # cichego tworzenia tytułów / stopni / stanowisk).
            if (
                obj.tytuly_wymagaja_rozstrzygniecia
                or obj.stopnie_wymagaja_rozstrzygniecia
                or obj.stanowiska_wymagaja_rozstrzygniecia
            ):
                return HttpResponseBadRequest(
                    "Najpierw utwórz brakujące słowniki z pliku "
                    "(Krok 2: tytuły / stopnie służbowe / stanowiska "
                    "dydaktyczne) — import osób nie tworzy ich po cichu."
                )
            stany_wymagane = {ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA}
            blad = "Najpierw zapisz strukturę (jednostki) — dopiero potem osoby."
        # Atomowy compare-and-set (uwaga reviewera #1): warunkowy UPDATE
        # ``WHERE stan IN stany_wymagane`` przestawia stan na ``zatwierdzony``
        # tylko gdy import NADAL jest w stanie wyjściowym. Dwa równoległe
        # zatwierdzenia (celery z >1 workerem) serializuje baza — dokładnie jedno
        # trafia 1 wiersz i kolejkuje integrację; drugie dostaje 0 → 400. Bez
        # tego oba przeszłyby bramkę na ``obj.stan`` odczytanym na starcie i
        # wyzwoliłyby integrację dwa razy (duplikaty autorów/jednostek/przepięć).
        zmieniono = ImportPracownikow.objects.filter(
            pk=obj.pk, stan__in=stany_wymagane
        ).update(stan=ImportPracownikow.STAN_ZATWIERDZONY, zakres_integracji=zakres)
        if not zmieniono:
            return HttpResponseBadRequest(blad)
        return super().post(request, *args, **kwargs)

    def _przejdz_do_kroku2_synchronicznie(self, request, obj):
        """Zapisuje strukturę bez tworzenia czegokolwiek i przenosi PROSTO do
        Kroku 2, z pominięciem strony live. Atomowy CAS (jak w ``post``) broni
        przed podwójnym odpaleniem; integrację biegniemy w wątku żądania
        (``TextProgress`` — bez channels/celery), bo dla „nic do utworzenia" jest
        to lekkie: rozstrzygnięcie auto-dopasowań + podłączenie wierszy. Na błąd
        cofamy import do Kroku 1 (reconcilery idempotentne → bezpieczny retry)."""
        import sys

        from liveops.progress import TextProgress

        zmieniono = ImportPracownikow.objects.filter(
            pk=obj.pk, stan=ImportPracownikow.STAN_PRZEANALIZOWANY
        ).update(
            stan=ImportPracownikow.STAN_ZATWIERDZONY,
            zakres_integracji=ImportPracownikow.ZAKRES_JEDNOSTKI,
        )
        if not zmieniono:
            return HttpResponseBadRequest(
                "Ten import nie jest już w podglądzie (Krok 1)."
            )
        obj.refresh_from_db()
        # Czyścimy pola liveops z fazy analizy (mirror RestartView) — bez tego
        # stary snapshot mieszałby się z wynikiem integracji; sami nie enqueue'ujemy.
        obj.save(update_fields=obj.reset_liveops_state())
        try:
            # obj.run dispatchuje integruj() dla stanu ``zatwierdzony`` (zgłasza do
            # monitoringu błędów i re-raise'uje na błędzie); integruj ustawia stan →
            # ``struktura_zintegrowana``.
            obj.run(TextProgress(obj, sys.stdout))
        except Exception:
            # Cofnij do Kroku 1 — reconcilery mają guardy ``utworzon*``, więc
            # ponowna próba jest bezpieczna. obj.run już zgłosił błąd do monitoringu.
            obj.refresh_from_db()
            obj.stan = ImportPracownikow.STAN_PRZEANALIZOWANY
            obj.save(update_fields=["stan"])
            messages.error(
                request,
                "Nie udało się przejść do kolejnego kroku — spróbuj ponownie "
                "(szczegóły błędu w panelu administracyjnym).",
            )
            return HttpResponseRedirect(
                reverse("import_pracownikow:przeglad", kwargs={"pk": obj.pk})
            )
        messages.success(
            request,
            "Wszystkie jednostki są już w bazie — nic nowego nie powstało. "
            "Sprawdź dopasowania osób poniżej i zaimportuj je do bazy (Krok 2).",
        )
        return HttpResponseRedirect(
            reverse("import_pracownikow:przeglad", kwargs={"pk": obj.pk})
        )


class RestartAnalizaView(_PkOwnerRestartMixin):
    """Cofa import do stanu ``zmapowany`` i uruchamia analizę od nowa.

    Ustawiamy stan na ``zmapowany`` PRZED wywołaniem bazowego POST-a, żeby
    ``on_restart()`` skasował istniejące wiersze podglądu (dry-run od zera).
    """

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        # „Jeden arkusz = jeden import" — restart ISTNIEJĄCEGO importu wchodzi w
        # analizę z pominięciem ekranu mapowania, więc plik wieloarkuszowy
        # (np. import sprzed tej reguły) łapiemy tutaj, zamiast pozwolić mu
        # wywalić analizę w tle.
        try:
            obj.waliduj_liczbe_arkuszy()
        except (BadNoOfSheetsException, NiebezpiecznyPlikException) as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("import_pracownikow:index"))
        obj.stan = ImportPracownikow.STAN_ZMAPOWANY
        obj.save(update_fields=["stan"])
        return super().post(request, *args, **kwargs)
