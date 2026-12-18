# Tu skoczyłem
#
# Plan
# 1) zrobić obiekt 'raport uczelnia', zamawianie raportu -> tworzenie go,
# 2) podstrona 'details' to jest:
# - strona po zamowieniu raportu,
# - oczekiwanie na wygenerowanie
# - zamawianie w alternatywnych formatach
# - przejscie do podgladu
#
# 3) listview: raport jest powieszony /rpaort_uczelnia/ID/ i tam jest ListView ewentualnie z filtrami
#
# 4) zadnego progress baru w javie, chociaz nie wiem w sumie
#
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.db import models, transaction
from django.urls import reverse
from django.utils.translation import gettext_lazy
from liveops.models import LiveOperation

from bpp.core import zbieraj_sloty
from bpp.fields import YearField
from bpp.models import Autor, Cache_Punktacja_Autora_Query
from bpp.models.uczelnia import do_roku_default
from bpp.util import year_last_month
from raport_slotow.core import autorzy_zerowi


class RaportSlotowUczelnia(LiveOperation):
    # Kolizja nazw szablonów: class_to_snake("RaportSlotowUczelnia") =
    # "raport_slotow_uczelnia", więc auto host-template pokryłby się z
    # istniejącym szablonem tabeli wyników (raport_slotow_uczelnia.html).
    # Dlatego host/result nazywamy JAWNIE.
    host_template_name = "raport_slotow/raport_slotow_uczelnia_live.html"
    result_template_name = "raport_slotow/raport_slotow_uczelnia_result.html"
    od_roku = YearField(default=year_last_month)
    # default = funkcja modułowa (stabilnie serializowalna) — patrz docstring
    # bpp.models.uczelnia.do_roku_default. Wcześniej bound-method managera
    # powodował wieczny drift makemigrations.
    do_roku = YearField(default=do_roku_default)

    class Akcje(models.TextChoices):
        SLOTY = (
            "slot",
            gettext_lazy("zbieraj najkorzystniejsze prace do zadanej wielkości slotu"),
        )
        WSZYSTKO = "wszystko", gettext_lazy("wyeksportuj wszystkie prace")

    akcja = models.CharField(max_length=10, default=Akcje.SLOTY, choices=Akcje.choices)

    slot = models.DecimalField(
        default=Decimal("1"),
        decimal_places=4,
        max_digits=7,
        validators=[MaxValueValidator(20)],
        null=True,
        blank=True,
    )

    minimalny_pk = models.DecimalField(default=0, decimal_places=2, max_digits=5)

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, null=True, blank=True
    )

    dziel_na_jednostki_i_wydzialy = models.BooleanField(
        verbose_name=gettext_lazy("Dziel na jednostki i wydziały"),
        default=True,
    )

    pokazuj_zerowych = models.BooleanField(
        verbose_name=gettext_lazy("Dołączaj autorów z zerowymi slotami"),
        default=False,
        help_text=gettext_lazy(
            """Autor z zerowym slotem to autor, który ma na zadany okres czasu zadeklarowane dyscypliny,
        ale nie posiada żadnych punktowanych prac w tych dyscyplinach. Jeżeli jednoczesnie podasz parametr
         'minimalny PK' dla tego raportu, to prace z PK poniżej tego progu zostaną potraktowane jako "zerowe"
         czyli bez punktacji. """
        ),
    )

    def on_restart(self):
        self.raportslotowuczelniawiersz_set.all().delete()

    def get_success_url(self):
        # Ścieżka A: po zakończeniu (FINISHED_OK) liveops.js przenosi usera
        # prosto na tabelę wyników (osobna strona ``-results``). Wynik Reportu
        # to wiersze w bazie, nie panel inline — result-fragment jest tylko
        # fallbackiem no-JS.
        return reverse(
            "raport_slotow:raportslotowuczelnia-results", kwargs={"pk": self.pk}
        )

    def clean(self):
        if self.od_roku > self.do_roku:
            raise ValidationError(
                {
                    "od_roku": ValidationError(
                        gettext_lazy(
                            'Pole musi być większe lub równe jak pole "Do roku".'
                        )
                    )
                }
            )

        if self.akcja == RaportSlotowUczelnia.Akcje.WSZYSTKO:
            if self.slot is not None:
                raise ValidationError(
                    {
                        "slot": ValidationError(
                            gettext_lazy(
                                "Jeżeli chcesz eksportować wszystkie prace, to "
                                "wielkość slotu nie ma znaczenia. Pozostaw to pole "
                                "puste. "
                            )
                        )
                    }
                )

        if self.akcja == RaportSlotowUczelnia.Akcje.SLOTY:
            if self.slot is None:
                raise ValidationError(
                    {
                        "slot": ValidationError(
                            gettext_lazy(
                                "Jeżeli chcesz zbierać prace do zadanej wielkości "
                                "slotu, to musisz podać wielkość slotu, do którego "
                                "zbierać prace. "
                            )
                        )
                    }
                )

    def run(self, p):  # noqa: C901 (pre-existing complexity)
        # Generacja raportu jest all-or-nothing: liveops.task_run NIE owija
        # run() w transakcję (long_running owijało), więc robimy to sami —
        # inaczej błąd w połowie zostawiłby częściowe wiersze.
        with transaction.atomic():
            self._generuj(p)

    def _generuj(self, p):  # noqa: C901 (pre-existing complexity)
        # lista wszystkich autorow z punktacja z okresu od-do roku
        lst = "autor_id", "dyscyplina_id"
        if self.dziel_na_jednostki_i_wydzialy:
            lst += ("jednostka_id",)

        kombinacje = (
            Cache_Punktacja_Autora_Query.objects.filter(
                rekord__rok__gte=self.od_roku, rekord__rok__lte=self.do_roku
            )
            .values_list(*lst)
            .distinct()
        )

        if self.uczelnia_id is not None:
            kombinacje = kombinacje.filter(jednostka__uczelnia_id=self.uczelnia_id)

        total = kombinacje.count()

        for n, res in enumerate(kombinacje):
            # Reaguj na „Anuluj": p.percent() nie sprawdza cancel_requested
            # (robi to tylko p.track()), więc bez tego przycisk byłby no-op
            # mid-run. OperationCancelled leci z bloku atomic w run() →
            # rollback już-zapisanych wierszy (all-or-nothing).
            p.check_cancelled()

            if self.dziel_na_jednostki_i_wydzialy:
                autor_id, dyscyplina_id, jednostka_id = res
            else:
                autor_id, dyscyplina_id = res
                jednostka_id = None

            maks_punkty, lista, sloty_sum = zbieraj_sloty(
                autor_id,
                self.slot,
                self.od_roku,
                self.do_roku,
                self.minimalny_pk,
                dyscyplina_id=dyscyplina_id,
                jednostka_id=jednostka_id,
                akcja=self.akcja,
                uczelnia_id=self.uczelnia_id,
            )

            avg = None
            if sloty_sum != 0:
                avg = maks_punkty / sloty_sum

            if not self.dziel_na_jednostki_i_wydzialy:
                # Pobieramy ID jednostki dopiero tutaj, bo wcześniej zostaloby użyte
                # jako parametr funkcji zbieraj_sloty
                jednostka_id = Autor.objects.get(id=autor_id).aktualna_jednostka_id

            self.raportslotowuczelniawiersz_set.create(
                autor_id=autor_id,
                jednostka_id=jednostka_id,
                dyscyplina_id=dyscyplina_id,
                slot=sloty_sum,
                pkd_aut_sum=maks_punkty,
                avg=avg,
            )

            if total:
                # Progress.percent ma wbudowany throttling — nie trzeba %10.
                p.percent(int(n * 100 / total))

        if self.pokazuj_zerowych:
            zerowi = autorzy_zerowi(
                od_roku=self.od_roku,
                do_roku=self.do_roku,
                min_pk=self.minimalny_pk,
                uczelnia=self.uczelnia,
            )

            # --- Początek --- komentarz dot. buga w Django
            # Z uwagi na bug w django (obecnie 3.0.11) nie mozemy zrobic tutaj
            # zerowi = zerowi.values_list("autor_id", "dyscyplina_naukowa_id").distinct()
            # a ja na ten (29. sty 2021) moment nie mam czasu poprawiać Django, zatem uzyjemy
            # set() aby lokalizować autorów już widzianych
            # --- Koniec --- komentarza dot. buga w Django

            # Jeżeli w raporcie jest włączony podział na jednostki i wydziały, to dla każdego autora zerowego
            # dorzuć rekordy jego jednostek; jeżeli nie - to wrzuć po prostu autorów.

            # Kolejny problem: jezeli autor już istnieje w raporcie jako autor który ma prace,
            # to nie powinien być wyświetlany jako zerowy (w kontekscie dyscypliny, w której
            # ma prace).

            seen = set()

            # Dodaj do listy widzianych autorów, którzy już zostali wyemitowani w raporcie dla danych
            # dyscyplin.

            seen = set(
                self.raportslotowuczelniawiersz_set.values_list(
                    "autor_id", "dyscyplina_id"
                ).distinct()
            )

            for autor_id, _rok, dyscyplina_id in zerowi.values_list():
                if (autor_id, dyscyplina_id) in seen:
                    continue

                seen.add((autor_id, dyscyplina_id))

                jednostka_id = Autor.objects.get(
                    id=autor_id
                ).aktualna_jednostka_id  # None

                kw = dict(
                    autor_id=autor_id,
                    jednostka_id=jednostka_id,
                    dyscyplina_id=dyscyplina_id,
                    slot=0,
                    pkd_aut_sum=0,
                    avg=None,
                )

                if self.dziel_na_jednostki_i_wydzialy:
                    for (jednostka_id,) in (
                        Autor.objects.get(pk=autor_id)
                        .autor_jednostka_set.values_list("jednostka_id")
                        .distinct()
                    ):
                        kw["jednostka_id"] = jednostka_id
                        self.raportslotowuczelniawiersz_set.create(**kw)
                else:
                    self.raportslotowuczelniawiersz_set.create(**kw)

    def get_details_set(self):
        return (
            self.raportslotowuczelniawiersz_set.all()
            .select_related(
                "autor", "autor__tytul", "jednostka", "jednostka__wydzial", "dyscyplina"
            )
            .order_by("autor__nazwisko", "autor__imiona", "pk")
        )


class RaportSlotowUczelniaWiersz(models.Model):
    parent = models.ForeignKey(RaportSlotowUczelnia, on_delete=models.CASCADE)
    autor = models.ForeignKey("bpp.Autor", on_delete=models.CASCADE)
    jednostka = models.ForeignKey(
        "bpp.Jednostka", on_delete=models.CASCADE, null=True, blank=True
    )
    dyscyplina = models.ForeignKey("bpp.Dyscyplina_Naukowa", on_delete=models.CASCADE)
    pkd_aut_sum = models.DecimalField(
        "Suma punktów dla autora", max_digits=16, decimal_places=4
    )
    slot = models.DecimalField(max_digits=16, decimal_places=4)
    avg = models.DecimalField(
        "Średnio punktów dla autora na slot",
        max_digits=16,
        decimal_places=4,
        null=True,
        blank=True,
    )
