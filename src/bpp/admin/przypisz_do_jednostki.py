"""Akcja masowa „Przypisz wybranych autorów do jednostki” (FD 728).

Redaktor zaznacza na liście autorów wiele osób (np. wszystkich z „Jednostki
Domyślnej”, którzy są zleceniowcami) i jednym ruchem przypisuje je do
wskazanej jednostki — jako podstawowe miejsce pracy, od wybranej daty.
Dotąd trzeba było edytować każdego autora osobno albo przygotować plik do
importu pracowników.

Przebieg (jak przy „Ukryj nieużywane”): formularz → podgląd zmian dla
każdego autora → zatwierdzenie. Nic nie jest zapisywane przed
zatwierdzeniem, a zatwierdzenie dotyczy wyłącznie autorów z podglądu.

Dla każdego autora akcja:

* tworzy przypisanie do wybranej jednostki od wybranej daty — chyba że
  autor ma już w tej jednostce przypisanie trwające w tej dacie; wtedy
  nowego nie tworzy, tylko to istniejące czyni podstawowym miejscem pracy,
* ustawia je jako podstawowe miejsce pracy (pozostałe przestają nim być),
  więc wybrana jednostka staje się aktualną jednostką autora,
* opcjonalnie kończy dzień wcześniej trwające przypisania do INNYCH
  jednostek tej samej uczelni (np. do „Jednostki Domyślnej”). Jednostki
  obcej uczelni i jednostek innych uczelni (instancja wielouczelniana) nie
  rusza.

Autor, którego trwającego przypisania nie da się zakończyć dzień przed
wybraną datą (bo zaczyna się w tej dacie albo później), jest pomijany
w całości — podgląd podaje powód.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers as admin_helpers
from django.db import transaction
from django.db.models import DateField, Value
from django.db.models.functions import Coalesce
from django.template.response import TemplateResponse
from django.utils import timezone
from django.utils.translation import ngettext

from bpp.admin.actions import (
    komunikat_limitu,
    limit_akcji_masowej,
    zapisuje_historie,
)
from bpp.models import Autor, Autor_Jednostka, Jednostka, Uczelnia
from bpp.views.cache_publiczny import uniewaznij_cache_publiczny
from bpp.wersjonowanie import zmiany_rekordow

AKCJA = "przypisz_do_jednostki"
POLE_KROKU = "przypisz_krok"
KROK_FORMULARZ = "formularz"
KROK_PODGLAD = "podglad"
KROK_ZAPISZ = "zapisz"
#: Autorzy pokazani w podglądzie — po zatwierdzeniu zmieniamy NAJWYŻEJ ich.
POLE_PK_Z_PODGLADU = "pk_z_podgladu"
SZABLON = "admin/bpp/autor/przypisz_do_jednostki.html"


def jednostki_do_wyboru():
    """Jednostki, do których można przypisać autorów: bieżące, bez jednostek
    sztucznych (obca jednostka uczelni, pk < 0)."""
    obce = Uczelnia.objects.exclude(obca_jednostka=None).values("obca_jednostka")
    return (
        Jednostka.objects.filter(pk__gte=0, aktualna=True)
        .exclude(pk__in=obce)
        .select_related("uczelnia")
        .order_by("uczelnia__skrot", "nazwa")
    )


class JednostkaChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.nazwa} ({obj.uczelnia.skrot})"


class PrzypiszDoJednostkiForm(forms.Form):
    jednostka = JednostkaChoiceField(
        queryset=Jednostka.objects.none(),
        label="Jednostka",
        help_text="Wybrani autorzy dostaną przypisanie do tej jednostki jako "
        "podstawowe miejsce pracy — stanie się ona ich aktualną jednostką.",
    )
    rozpoczal_prace = forms.DateField(
        label="Rozpoczął pracę",
        help_text="Data rozpoczęcia pracy w wybranej jednostce (RRRR-MM-DD).",
    )
    zakoncz_dotychczasowe = forms.BooleanField(
        label="Zakończ dotychczasowe przypisania do innych jednostek tej "
        "samej uczelni dzień przed tą datą",
        required=False,
        initial=True,
        help_text="Np. przypisanie do „Jednostki Domyślnej”. Przypisania do "
        "jednostki obcej i do jednostek innych uczelni zostają bez zmian.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["jednostka"].queryset = jednostki_do_wyboru()
        self.fields["rozpoczal_prace"].initial = timezone.localdate()


@dataclass
class PlanAutora:
    """Co akcja zrobi z jednym autorem."""

    autor: Autor
    #: Istniejące przypisanie do wybranej jednostki trwające w dacie
    #: rozpoczęcia — zostanie podstawowym miejscem pracy zamiast nowego.
    istniejace: Autor_Jednostka | None = None
    do_zakonczenia: list[Autor_Jednostka] = field(default_factory=list)
    pominiety: str = ""

    @property
    def bez_zmian(self):
        """Autor ma już wybraną jednostkę jako podstawowe miejsce pracy
        i nie ma niczego do zakończenia."""
        return (
            self.istniejace is not None
            and self.istniejace.podstawowe_miejsce_pracy is True
            and self.autor.aktualna_jednostka_id == self.istniejace.jednostka_id
            and not self.do_zakonczenia
        )


def _z_koncem(qs):
    """``_koniec`` = data zakończenia albo ``date.max`` dla trwających.
    Przypisanie obowiązuje w dniu ``d``, gdy ``_koniec > d`` — tak samo
    liczy aktualną jednostkę trigger bazy (zakres ``[od, do)``)."""
    return qs.annotate(
        _koniec=Coalesce("zakonczyl_prace", Value(date.max), output_field=DateField())
    )


def zaplanuj(autor, jednostka, od, zakoncz_dotychczasowe):
    """``PlanAutora`` dla ``autor`` — niczego nie zapisuje."""
    plan = PlanAutora(autor=autor)
    dzien_przed = od - timedelta(days=1)
    przypisania = _z_koncem(Autor_Jednostka.objects.filter(autor=autor))

    # Trwające w dniu ``od`` przypisanie do wybranej jednostki — nowe by się
    # z nim nakładało (constraint ``bpp_autor_jednostka_okresy_bez_nakladan``).
    plan.istniejace = (
        przypisania.filter(jednostka=jednostka, _koniec__gt=od)
        .order_by("-rozpoczal_prace")
        .first()
    )

    if zakoncz_dotychczasowe:
        uczelnia = jednostka.uczelnia
        inne = przypisania.filter(
            jednostka__uczelnia=uczelnia, _koniec__gt=dzien_przed
        ).exclude(jednostka=jednostka)
        if uczelnia.obca_jednostka_id is not None:
            inne = inne.exclude(jednostka_id=uczelnia.obca_jednostka_id)
        plan.do_zakonczenia = list(
            inne.select_related("jednostka").order_by("rozpoczal_prace", "pk")
        )
        for aj in plan.do_zakonczenia:
            if aj.rozpoczal_prace is not None and aj.rozpoczal_prace >= dzien_przed:
                plan.pominiety = (
                    f"przypisanie do jednostki „{aj.jednostka.nazwa}” zaczyna "
                    f"się {aj.rozpoczal_prace:%Y-%m-%d} — nie da się go "
                    f"zakończyć {dzien_przed:%Y-%m-%d}. Popraw je ręcznie "
                    f"albo wybierz późniejszą datę."
                )
                break
    return plan


def zaplanuj_wszystkich(queryset, jednostka, od, zakoncz_dotychczasowe):
    autorzy = queryset.select_related("tytul", "aktualna_jednostka__uczelnia").order_by(
        "nazwisko", "imiona", "pk"
    )
    return [zaplanuj(autor, jednostka, od, zakoncz_dotychczasowe) for autor in autorzy]


def wykonaj(plan, jednostka, od):
    """Zapisz ``plan`` jednego autora. Wołać w transakcji."""
    dzien_przed = od - timedelta(days=1)
    for aj in plan.do_zakonczenia:
        Autor_Jednostka.objects.filter(pk=aj.pk).update(
            zakonczyl_prace=dzien_przed, podstawowe_miejsce_pracy=False
        )
    docelowe = plan.istniejace
    if docelowe is None:
        docelowe = Autor_Jednostka.objects.create(
            autor=plan.autor, jednostka=jednostka, rozpoczal_prace=od
        )
    # Jedno podstawowe miejsce pracy na autora — pilnuje tego odroczony
    # trigger (stan końcowy przy COMMIT), więc kolejność jest dowolna.
    Autor_Jednostka.objects.filter(
        autor=plan.autor, podstawowe_miejsce_pracy=True
    ).exclude(pk=docelowe.pk).update(podstawowe_miejsce_pracy=False)
    # UPDATE odpala trigger bazy, który przelicza aktualną jednostkę autora.
    Autor_Jednostka.objects.filter(pk=docelowe.pk).update(podstawowe_miejsce_pracy=True)


def _komentarz(jednostka, od, zakoncz_dotychczasowe):
    komentarz = (
        f"Przypisano do jednostki „{jednostka.nazwa}” od {od:%Y-%m-%d} "
        f"jako podstawowe miejsce pracy (akcja masowa)"
    )
    if zakoncz_dotychczasowe:
        komentarz += (
            "; zakończono dzień wcześniej trwające przypisania do innych "
            f"jednostek uczelni {jednostka.uczelnia.skrot}"
        )
    return komentarz


def _strona(modeladmin, request, queryset, form, plany=None):
    zmieniani = [p for p in plany or () if not p.pominiety and not p.bez_zmian]
    context = {
        **modeladmin.admin_site.each_context(request),
        "title": "Przypisz wybranych autorów do jednostki",
        "opts": queryset.model._meta,
        "form": form,
        "podglad": plany is not None,
        "zmieniani": zmieniani,
        "pominieci": [p for p in plany or () if p.pominiety],
        "bez_zmian": [p for p in plany or () if not p.pominiety and p.bez_zmian],
        "akcja": AKCJA,
        "pole_kroku": POLE_KROKU,
        "krok_formularz": KROK_FORMULARZ,
        "krok_podglad": KROK_PODGLAD,
        "krok_zapisz": KROK_ZAPISZ,
        "pole_pk_z_podgladu": POLE_PK_Z_PODGLADU,
        "wybrane_pk": request.POST.getlist(admin_helpers.ACTION_CHECKBOX_NAME),
        "action_checkbox_name": admin_helpers.ACTION_CHECKBOX_NAME,
        "select_across": request.POST.get("select_across", "0"),
        "liczba_wybranych": queryset.count(),
    }
    return TemplateResponse(request, SZABLON, context)


def _zapisz(modeladmin, request, queryset, form):
    jednostka = form.cleaned_data["jednostka"]
    od = form.cleaned_data["rozpoczal_prace"]
    zakoncz = form.cleaned_data["zakoncz_dotychczasowe"]
    # Zatwierdzenie dotyczy dokładnie autorów z podglądu.
    z_podgladu = [
        pk for pk in request.POST.getlist(POLE_PK_Z_PODGLADU) if str(pk).isdigit()
    ]
    kandydaci = queryset.filter(pk__in=z_podgladu)

    with transaction.atomic():
        # Plan liczony ponownie, pod blokadą autorów: przypisania mogły się
        # zmienić od podglądu.
        zablokowani = list(
            Autor.objects.select_for_update()
            .filter(pk__in=kandydaci.values("pk"))
            .order_by("pk")
            .values_list("pk", flat=True)
        )
        plany = [
            p
            for p in zaplanuj_wszystkich(
                Autor.objects.filter(pk__in=zablokowani), jednostka, od, zakoncz
            )
            if not p.pominiety and not p.bez_zmian
        ]
        with zmiany_rekordow(
            request.user,
            Autor,
            [p.autor.pk for p in plany],
            _komentarz(jednostka, od, zakoncz),
            select_related=("tytul",),
        ):
            for plan in plany:
                wykonaj(plan, jednostka, od)
        # ``update()`` nie wysyła ``post_save`` — publiczne strony autorów
        # (pełny profil / „spoza uczelni”) zależą od przypisań.
        uniewaznij_cache_publiczny()

    pominieto = len(z_podgladu) - len(plany)
    komunikat = (
        f"Przypisano {len(plany)} {ngettext('autora', 'autorów', len(plany))} "
        f"do jednostki „{jednostka.nazwa}”."
    )
    if pominieto:
        komunikat += (
            f" Pominięto {pominieto} — ich przypisania zmieniły się po "
            f"wyświetleniu podglądu; powtórz akcję, żeby zobaczyć powód."
        )
    modeladmin.message_user(request, komunikat, messages.SUCCESS)


@admin.action(
    description="Przypisz wybranych autorów do jednostki (podstawowe miejsce pracy)",
    permissions=["change"],
)
@zapisuje_historie
def przypisz_do_jednostki(modeladmin, request, queryset):
    krok = request.POST.get(POLE_KROKU)
    if queryset.count() > limit_akcji_masowej(Autor):
        return komunikat_limitu(modeladmin, request, Autor)
    if not krok:
        return _strona(modeladmin, request, queryset, PrzypiszDoJednostkiForm())

    form = PrzypiszDoJednostkiForm(request.POST)
    if krok == KROK_FORMULARZ or not form.is_valid():
        # „Wróć do formularza” z podglądu — z wartościami z podglądu.
        return _strona(modeladmin, request, queryset, form)
    if krok == KROK_ZAPISZ:
        return _zapisz(modeladmin, request, queryset, form)
    plany = zaplanuj_wszystkich(
        queryset,
        form.cleaned_data["jednostka"],
        form.cleaned_data["rozpoczal_prace"],
        form.cleaned_data["zakoncz_dotychczasowe"],
    )
    return _strona(modeladmin, request, queryset, form, plany)
