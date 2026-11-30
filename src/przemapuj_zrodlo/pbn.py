"""Ponowna wysyłka do PBN po cofnięciu przemapowania źródeł.

Praca wysłana do PBN po przemapowaniu ma tam źródło docelowe. Po cofnięciu
trzeba ją wysłać jeszcze raz, inaczej PBN zostaje z nieaktualnym źródłem.
"""

from django.contrib.contenttypes.models import ContentType
from django.db import connection

from bpp.models import Uczelnia, Wydawnictwo_Ciagle
from pbn_api.exceptions import AlreadyEnqueuedError
from pbn_api.models import SentData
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
    """Praca jest właśnie wysyłana do PBN — cofnięcie trzeba powtórzyć."""


def wyslane_po_przemapowaniu(przemapowanie, pks):
    """``{pk pracy: uczelnia}`` prac, których wysyłkę podjęto po przemapowaniu.

    Liczy się podjęcie próby, nie jej wynik: po błędzie w połowie wysyłki
    nie wiadomo, co PBN zdążył zapisać. Wpis mógł też powstać PRZED
    przemapowaniem i pójść po nim, dlatego ``wysylke_podjeto``, a nie
    ``zamowiono``. ``SentData`` łapie wysyłkę z pominięciem kolejki.
    """
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    wynik = {}
    for dane in SentData.objects.filter(
        content_type=ct,
        object_id__in=pks,
        last_updated_on__gte=przemapowanie.utworzono,
    ).select_related("uczelnia"):
        wynik[dane.object_id] = dane.uczelnia
    for wpis in (
        PBN_Export_Queue.objects.filter(
            content_type=ct,
            object_id__in=pks,
            operacja=PBN_Export_Queue.Operacja.WYSYLKA,
            wysylke_podjeto__gte=przemapowanie.utworzono,
        )
        .select_related("uczelnia")
        .order_by("wysylke_podjeto")
    ):
        wynik[wpis.object_id] = wpis.uczelnia or wynik.get(wpis.object_id)
    return wynik


def sprawdz_czy_nie_trwa_wysylka(publikacje):
    """Nie pozwól cofnąć, gdy worker właśnie wysyła którąś z prac.

    Taka wysyłka mogła już odczytać źródło sprzed cofnięcia, a jej wpis
    blokuje dodanie kolejnego — do PBN trafiłby stary stan jako ostatni.
    Zajęta tu blokada (ta sama, pod którą wysyła worker) trzyma się do końca
    transakcji, więc oczekujący wpis ruszy dopiero ze źródłem po cofnięciu.
    """
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    aktywne = set(
        PBN_Export_Queue.objects.filter(
            content_type=ct,
            object_id__in=[p.pk for p in publikacje],
            wysylke_zakonczono=None,
        ).values_list("object_id", flat=True)
    )
    for publikacja in publikacje:
        PBN_Export_Queue.objects.zablokuj_rekord(publikacja)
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


def zakolejkuj_ponownie(request, publikacje, wyslane):
    """Dodaj do kolejki prace z ``wyslane``.

    Zwraca ``(dodane, czekajace, pominiete)``: nowe wpisy; prace, których
    oczekujący wpis i tak wyśle stan po cofnięciu; prace w koszu albo uczelni
    z wyłączoną wysyłką do PBN."""
    dodane = czekajace = pominiete = 0
    domyslna = Uczelnia.objects.get_for_request(request)
    for publikacja in publikacje:
        if publikacja.pk not in wyslane:
            continue
        uczelnia = wyslane[publikacja.pk] or domyslna
        if not wysylka_do_pbn_wlaczona(uczelnia):
            pominiete += 1
            continue
        try:
            PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(
                user=request.user,
                rekord=publikacja,
                uczelnia=uczelnia,
            )
        except RekordWKoszuPBN:
            pominiete += 1
        except AlreadyEnqueuedError:
            czekajace += 1
        else:
            dodane += 1
    return dodane, czekajace, pominiete
