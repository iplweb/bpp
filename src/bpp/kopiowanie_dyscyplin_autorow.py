"""Kopiowanie powiązań autor–dyscyplina z roku na rok (FD#719).

Na nowy rok redakcja musi mieć dyscypliny autorów (z rodzajem autora
i wymiarem etatu), inaczej prace z tego roku nie mają slotów. Gdy POL-on
jeszcze nie ma danych na nowy rok, najszybciej jest przepisać wiersze
z roku poprzedniego i potem poprawić tylko zmiany.

Dwa kroki, jak w innych funkcjach „zmień → podgląd → zastosuj”:

* :func:`przygotuj_kopie` — nic nie zapisuje, zwraca :class:`PlanKopii`
  (co powstanie, co pominiemy, bo jest identyczne, gdzie są rozbieżności),
* :func:`zastosuj_kopie` — liczy plan od nowa i zapisuje go w jednej
  transakcji (``bulk_create``), z wpisami historii i oznaczeniem prac roku
  docelowego do przeliczenia w tle.

Istniejących wpisów w roku docelowym NIGDY nie nadpisujemy: identyczne
pomijamy, różne pokazujemy jako rozbieżności i zostawiamy bez zmian.

Kopiujemy rodzaj autora, wymiar etatu, dyscyplinę z procentem
i subdyscyplinę z procentem. NIE kopiujemy dat ``zatrudnienie_od``
/ ``zatrudnienie_do`` — to daty z eksportu POL-on dla danego roku, nic
w BPP z nich nie liczy, a przepisane na kolejny rok udawałyby dane, których
POL-on nie podał (uzupełni je import z POL-on).
"""

from dataclasses import dataclass, field

from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import connection, transaction

#: Pola przepisywane z roku źródłowego (oprócz ``autor`` i ``rok``).
POLA_KOPIOWANE = (
    "rodzaj_autora_id",
    "wymiar_etatu",
    "dyscyplina_naukowa_id",
    "procent_dyscypliny",
    "subdyscyplina_naukowa_id",
    "procent_subdyscypliny",
)

KOMUNIKAT_HISTORII = "Skopiowano z roku {rok_zrodlowy} („Kopiuj na kolejny rok”)"

PARTIA = 1000

#: Pierwszy klucz ``pg_advisory_xact_lock`` (drugi = rok docelowy).
BLOKADA_KOPII = 719


@dataclass
class Rozbieznosc:
    """Autor ma już wpis w roku docelowym, inny niż w roku źródłowym."""

    zrodlowy: object
    docelowy: object


@dataclass
class PlanKopii:
    rok_zrodlowy: int
    rok_docelowy: int
    #: Niezapisane obiekty ``Autor_Dyscyplina`` na rok docelowy.
    do_utworzenia: list = field(default_factory=list)
    #: Wiersze źródłowe, dla których w roku docelowym jest identyczny wpis.
    identyczne: list = field(default_factory=list)
    rozbieznosci: list = field(default_factory=list)

    @property
    def nic_do_zrobienia(self):
        return not self.do_utworzenia


def _wartosci(ad):
    return tuple(getattr(ad, pole) for pole in POLA_KOPIOWANE)


def przygotuj_kopie(
    rok_zrodlowy, rok_docelowy, autorzy=None, rodzaje_autora=None, wykluczeni=()
):
    """Plan kopii powiązań z ``rok_zrodlowy`` na ``rok_docelowy``.

    ``autorzy`` — opcjonalne zawężenie do tych ID autorów (``None`` =
    wszyscy autorzy z wpisem w roku źródłowym). ``rodzaje_autora`` —
    opcjonalne zawężenie do wierszy z tymi ID rodzaju autora (``None`` = bez
    zawężenia, także wiersze bez rodzaju). ``wykluczeni`` — ID autorów
    odznaczonych w podglądzie; ich wierszy nie kopiujemy. Autorzy w koszu
    są pomijani (domyślny menedżer ich nie widzi). Nic nie zapisuje; stała
    liczba zapytań niezależnie od liczby wierszy.
    """
    from bpp.models import Autor_Dyscyplina

    if rok_zrodlowy == rok_docelowy:
        raise ValueError("Rok docelowy musi być różny od roku źródłowego.")

    powiazane = (
        "autor",
        "rodzaj_autora",
        "dyscyplina_naukowa",
        "subdyscyplina_naukowa",
    )
    # ``Autor.__str__`` czyta tytuł — bez niego zapytanie na wiersz.
    pobierane = (*powiazane, "autor__tytul")

    zrodlowe = Autor_Dyscyplina.objects.filter(rok=rok_zrodlowy)
    if autorzy is not None:
        zrodlowe = zrodlowe.filter(autor_id__in=list(autorzy))
    if rodzaje_autora is not None:
        zrodlowe = zrodlowe.filter(rodzaj_autora_id__in=list(rodzaje_autora))
    if wykluczeni:
        zrodlowe = zrodlowe.exclude(autor_id__in=list(wykluczeni))
    zrodlowe = list(
        zrodlowe.select_related(*pobierane).order_by(
            "autor__nazwisko", "autor__imiona", "autor_id"
        )
    )

    # ``all_objects`` — unikalność (rok, autor) obejmuje też wiersze autorów
    # z kosza; wpisu, który już jest, nie da się utworzyć drugi raz.
    istniejace = {
        ad.autor_id: ad
        for ad in Autor_Dyscyplina.all_objects.filter(
            rok=rok_docelowy, autor_id__in=[ad.autor_id for ad in zrodlowe]
        ).select_related(*pobierane)
    }

    plan = PlanKopii(rok_zrodlowy=rok_zrodlowy, rok_docelowy=rok_docelowy)
    for ad in zrodlowe:
        docelowy = istniejace.get(ad.autor_id)
        if docelowy is None:
            nowy = Autor_Dyscyplina(
                autor_id=ad.autor_id,
                rok=rok_docelowy,
                **{pole: getattr(ad, pole) for pole in POLA_KOPIOWANE},
            )
            # Do podglądu (``str``, nazwy w tabeli) bez dodatkowych zapytań.
            for relacja in powiazane:
                setattr(nowy, relacja, getattr(ad, relacja))
            plan.do_utworzenia.append(nowy)
        elif _wartosci(docelowy) == _wartosci(ad):
            plan.identyczne.append(ad)
        else:
            plan.rozbieznosci.append(Rozbieznosc(zrodlowy=ad, docelowy=docelowy))
    return plan


def oznacz_prace_do_przeliczenia(rok, autorzy):
    """Oznacz w kolejce denorm prace z roku ``rok``, w których ktoś
    z ``autorzy`` ma przypisaną dyscyplinę — punktacja dyscyplin i sloty
    zależą od rodzaju autora w roku pracy, a nie przeliczają się same po
    dodaniu powiązania. Liczy worker Celery (kolejka ``denorm``) w tle.
    Zwraca liczbę oznaczonych prac."""
    from bpp.models import Patent, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
    from bpp.przeliczenia import oznacz_do_przeliczenia_w_denorm

    autorzy = list(autorzy)
    if not autorzy:
        return 0
    razem = 0
    for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte, Patent):
        qs = model.objects.filter(
            rok=rok,
            autorzy_set__autor_id__in=autorzy,
            autorzy_set__dyscyplina_naukowa__isnull=False,
        )
        razem += oznacz_do_przeliczenia_w_denorm(model, "cached_punkty_dyscyplin", qs)
    return razem


@dataclass
class WynikKopii:
    plan: PlanKopii
    utworzono: int
    prac_do_przeliczenia: int


def zastosuj_kopie(
    rok_zrodlowy,
    rok_docelowy,
    autorzy=None,
    user=None,
    rodzaje_autora=None,
    wykluczeni=(),
):
    """Zapisz kopię w jednej transakcji. Plan liczony jest od nowa (od
    podglądu ktoś mógł dodać wpisy w roku docelowym — tych nie ruszamy)."""
    import reversion

    from bpp.models import Autor_Dyscyplina
    from bpp.wersjonowanie import uzytkownik_historii, zapisz_wersje_utworzenia

    with transaction.atomic():
        # Dwa „Zastosuj” naraz (podwójne kliknięcie, dwóch redaktorów) na ten
        # sam rok docelowy: drugi czeka i liczy plan już po zapisie pierwszego
        # — zamiast błędu unikalności (rok, autor).
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(%s, %s)",
                [BLOKADA_KOPII, rok_docelowy],
            )
        plan = przygotuj_kopie(
            rok_zrodlowy,
            rok_docelowy,
            autorzy=autorzy,
            rodzaje_autora=rodzaje_autora,
            wykluczeni=wykluczeni,
        )
        utworzone = Autor_Dyscyplina.all_objects.bulk_create(
            plan.do_utworzenia, batch_size=PARTIA
        )
        pks = [ad.pk for ad in utworzone]
        prac = 0
        if pks:
            user = user or uzytkownik_historii()
            komentarz = KOMUNIKAT_HISTORII.format(rok_zrodlowy=rok_zrodlowy)
            if reversion.is_registered(Autor_Dyscyplina):
                zapisz_wersje_utworzenia(
                    Autor_Dyscyplina,
                    pks,
                    user=user,
                    komentarz=komentarz,
                    select_related=(
                        "autor__tytul",
                        "dyscyplina_naukowa",
                        "subdyscyplina_naukowa",
                    ),
                )
            content_type_id = ContentType.objects.get_for_model(Autor_Dyscyplina).pk
            LogEntry.objects.bulk_create(
                [
                    LogEntry(
                        user_id=user.pk,
                        content_type_id=content_type_id,
                        object_id=str(ad.pk),
                        object_repr=str(ad)[:200],
                        action_flag=ADDITION,
                        change_message=komentarz,
                    )
                    for ad in utworzone
                ],
                batch_size=PARTIA,
            )
            prac = oznacz_prace_do_przeliczenia(
                rok_docelowy, [ad.autor_id for ad in utworzone]
            )
    return WynikKopii(plan=plan, utworzono=len(pks), prac_do_przeliczenia=prac)
