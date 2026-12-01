"""Przemapowanie źródeł a wysyłka do PBN.

Praca wysłana do PBN po przemapowaniu ma tam źródło docelowe. Po cofnięciu
trzeba ją wysłać jeszcze raz, inaczej PBN zostaje z nieaktualnym źródłem.
"""

from collections import Counter
from dataclasses import dataclass, field

from django.contrib.contenttypes.models import ContentType
from django.db import connection

from bpp.models import Uczelnia, Wydawnictwo_Ciagle
from pbn_api.exceptions import AlreadyEnqueuedError
from pbn_api.models import SentData
from pbn_export_queue.bezpiecznik import automaty_wstrzymane
from pbn_export_queue.models import (
    PBN_Export_Queue,
    RekordWKoszuPBN,
    klucz_blokady_rekordu,
)


def wysylka_do_pbn_wlaczona(uczelnia):
    """Te same ustawienia uczelni, których wymaga sama wysyłka — bez nich
    wpis w kolejce i tak nie mógłby zostać wysłany."""
    return bool(
        uczelnia and uczelnia.pbn_integracja and uczelnia.pbn_aktualizuj_na_biezaco
    )


class TrwaWysylkaDoPBN(Exception):
    """Praca jest właśnie wysyłana do PBN — operację trzeba powtórzyć."""


@dataclass
class WynikKolejkowania:
    dodane: int = 0
    #: Oczekujący wpis i tak wyśle aktualny stan.
    czekajace: int = 0
    #: Praca w koszu albo uczelnia z wyłączoną wysyłką do PBN.
    pominiete: int = 0
    #: Automaty wysyłki wstrzymane (lokalna kopia produkcji).
    wstrzymane: bool = False
    #: ``{skrót uczelni: liczba prac}``, których ta operacja NIE zakolejkowała.
    inne_uczelnie: Counter = field(default_factory=Counter)


def wyslane_po_przemapowaniu(przemapowanie, pks):
    """``{pk pracy: [uczelnie]}`` prac, których wysyłkę podjęto po
    przemapowaniu — od ostatnio wysyłającej uczelni.

    Liczy się podjęcie próby, nie jej wynik: po błędzie w połowie wysyłki
    nie wiadomo, co PBN zdążył zapisać. Wpis mógł też powstać PRZED
    przemapowaniem i pójść po nim, dlatego ``wysylke_podjeto``, a nie
    ``zamowiono``. ``SentData`` łapie wysyłkę z pominięciem kolejki. Wpis bez
    uczelni (sprzed wielu uczelni) daje ``None``.
    """
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    zdarzenia = [
        (dane.last_updated_on, dane.object_id, dane.uczelnia)
        for dane in SentData.objects.filter(
            content_type=ct,
            object_id__in=pks,
            last_updated_on__gte=przemapowanie.utworzono,
        ).select_related("uczelnia")
    ]
    zdarzenia += [
        (wpis.wysylke_podjeto, wpis.object_id, wpis.uczelnia)
        for wpis in PBN_Export_Queue.objects.filter(
            content_type=ct,
            object_id__in=pks,
            operacja=PBN_Export_Queue.Operacja.WYSYLKA,
            wysylke_podjeto__gte=przemapowanie.utworzono,
        ).select_related("uczelnia")
    ]
    wynik = {}
    for _, pk, uczelnia in sorted(zdarzenia, key=lambda z: z[0], reverse=True):
        uczelnie = wynik.setdefault(pk, [])
        if uczelnia not in uczelnie:
            uczelnie.append(uczelnia)
    return wynik


def wstrzymaj_wysylke(publikacje):
    """Na czas transakcji nie pozwól wysyłać tych prac do PBN.

    Trwająca wysyłka mogła już odczytać poprzednie źródło, a jej wpis blokuje
    dodanie kolejnego — do PBN trafiłby stary stan jako ostatni. Wtedy
    ``TrwaWysylkaDoPBN``. Zajęta tu blokada (ta sama, pod którą wysyła worker)
    trzyma się do końca transakcji, więc oczekujący wpis ruszy dopiero
    z nowym źródłem.
    """
    if not Uczelnia.objects.filter(
        pbn_integracja=True, pbn_aktualizuj_na_biezaco=True
    ).exists():
        return  # nikt nie wysyła do PBN — nie zajmuj blokady na każdą pracę

    # NAJPIERW blokady kolejkowania wszystkich prac, dopiero potem odczyt
    # aktywnych wpisów: wpis dodany między odczytem a blokadą byłby pominięty.
    for publikacja in publikacje:
        PBN_Export_Queue.objects.zablokuj_rekord(publikacja)

    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    aktywne = set(
        PBN_Export_Queue.objects.filter(
            content_type=ct,
            object_id__in=[p.pk for p in publikacje],
            wysylke_zakonczono=None,
        ).values_list("object_id", flat=True)
    )
    for publikacja in publikacje:
        if publikacja.pk not in aktywne:
            continue
        with connection.cursor() as cur:
            cur.execute(
                "SELECT pg_try_advisory_xact_lock(%s)",
                [klucz_blokady_rekordu(ct.pk, publikacja.pk)],
            )
            if not cur.fetchone()[0]:
                raise TrwaWysylkaDoPBN(
                    f"praca „{publikacja.tytul_oryginalny}” jest właśnie "
                    "wysyłana do PBN — spróbuj ponownie za chwilę"
                )


def _zakolejkuj_prace(user, publikacja, uczelnie, wynik):
    """Dodaj wpis dla pierwszej z ``uczelnie``; resztę policz jako pominiętą.

    Kolejka przyjmuje jeden aktywny wpis na pracę, więc do PBN kilku uczelni
    nie da się jej wysłać jedną operacją."""
    wybrana = uczelnie[0]
    try:
        PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(
            user=user, rekord=publikacja, uczelnia=wybrana
        )
    except RekordWKoszuPBN:
        wynik.pominiete += 1
        return
    except AlreadyEnqueuedError:
        aktywny = PBN_Export_Queue.objects.filter_rekord_do_wysylki(publikacja).first()
        if aktywny is None or aktywny.operacja != PBN_Export_Queue.Operacja.WYSYLKA:
            wynik.pominiete += 1
            return
        wynik.czekajace += 1
        wybrana = aktywny.uczelnia or wybrana
    else:
        wynik.dodane += 1
    for uczelnia in uczelnie:
        if uczelnia != wybrana:
            wynik.inne_uczelnie[uczelnia.skrot] += 1


def zakolejkuj_ponownie(request, publikacje, wyslane):
    """Dodaj do kolejki prace z ``wyslane``. Zwraca ``WynikKolejkowania``."""
    wynik = WynikKolejkowania()
    if not wyslane:
        return wynik
    if automaty_wstrzymane():
        wynik.wstrzymane = True
        return wynik

    domyslna = Uczelnia.objects.get_for_request(request)
    for publikacja in publikacje:
        if publikacja.pk not in wyslane:
            continue
        uczelnie = []
        for uczelnia in wyslane[publikacja.pk]:
            uczelnia = uczelnia or domyslna
            if wysylka_do_pbn_wlaczona(uczelnia) and uczelnia not in uczelnie:
                uczelnie.append(uczelnia)
        if not uczelnie:
            wynik.pominiete += 1
            continue
        # Uczelnia, na której pracuje redaktor, ma pierwszeństwo: wysyłka idzie
        # jego autoryzacją w PBN.
        uczelnie.sort(key=lambda u: u != domyslna)
        _zakolejkuj_prace(request.user, publikacja, uczelnie, wynik)
    return wynik
