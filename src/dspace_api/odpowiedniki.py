"""Przebieg wyszukiwania odpowiedników w DSpace i zatwierdzanie propozycji
(FD#658). Wzorzec: uruchom wyszukiwanie → przejrzyj propozycje → zastosuj."""

from __future__ import annotations

import logging
import uuid

import requests
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from dspace_api.links import handle_do_zapisu
from dspace_api.models import (
    PEWNOSC,
    SPOSOB_DOPASOWANIA,
    Dopasowanie_DSpace,
    Odpowiednik_DSpace,
    Propozycja_Odpowiednika_DSpace,
    SentToDSpace,
)
from dspace_api.polaczenie import adres_ip_dspace
from dspace_api.wyszukiwanie import PublicznyKlientDSpace, znajdz_kandydatow

logger = logging.getLogger(__name__)

MODELE_REKORDOW = (
    "bpp.Wydawnictwo_Ciagle",
    "bpp.Wydawnictwo_Zwarte",
    "bpp.Patent",
    "bpp.Praca_Doktorska",
    "bpp.Praca_Habilitacyjna",
)

# Po tylu błędach sieci/API z rzędu przerywamy przebieg — repozytorium
# najwyraźniej nie odpowiada i nie ma sensu męczyć go dalej.
MAX_BLEDOW_Z_RZEDU = 20

CO_ILE_ZAPIS_POSTEPU = 50


def _rekordy_do_sprawdzenia(uczelnia):
    """Pary ``(content_type, queryset)`` rekordów bez odpowiednika w
    repozytorium tej uczelni (ani zatwierdzonego, ani z wysyłki z BPP)."""
    for nazwa in MODELE_REKORDOW:
        model = apps.get_model(nazwa)
        ct = ContentType.objects.get_for_model(model)
        juz_powiazane = set(
            Odpowiednik_DSpace.objects.filter(
                content_type=ct, uczelnia=uczelnia
            ).values_list("object_id", flat=True)
        ) | set(
            SentToDSpace.objects.filter(
                content_type=ct, uczelnia=uczelnia, submitted_successfully=True
            )
            # Link do wysłanego rekordu powstaje z handle albo z UUID itemu.
            .exclude(dspace_handle="", dspace_uuid=None)
            .values_list("object_id", flat=True)
        )
        yield ct, model.objects.exclude(pk__in=juz_powiazane).order_by("pk")


def _uuid_lub_none(wartosc):
    try:
        return uuid.UUID(str(wartosc))
    except ValueError:
        return None


def przeszukaj(dopasowanie: Dopasowanie_DSpace, klient=None) -> Dopasowanie_DSpace:
    """Przeszukaj repozytorium uczelni pod kątem odpowiedników wszystkich
    rekordów BPP i zapisz propozycje. Niczego nie zmienia w rekordach."""
    uczelnia = dopasowanie.uczelnia
    if klient is None:
        klient = PublicznyKlientDSpace(
            uczelnia.dspace_api_endpoint, adres_ip=adres_ip_dspace(uczelnia)
        )

    zrodla = list(_rekordy_do_sprawdzenia(uczelnia))
    dopasowanie.status = Dopasowanie_DSpace.STATUS.TRWA
    dopasowanie.do_sprawdzenia = sum(qs.count() for _ct, qs in zrodla)
    dopasowanie.sprawdzono = 0
    dopasowanie.bez_odpowiednika = 0
    dopasowanie.save()

    bledy_z_rzedu = 0
    for ct, qs in zrodla:
        for rec in qs.iterator():
            try:
                kandydaci = znajdz_kandydatow(klient, rec)
            except (requests.RequestException, ValueError) as e:
                # ValueError: odpowiedź, która nie jest JSON-em.
                bledy_z_rzedu += 1
                logger.warning(
                    "DSpace: wyszukiwanie odpowiednika rekordu %s/%s nie "
                    "powiodło się: %s",
                    ct.model,
                    rec.pk,
                    e,
                )
                if bledy_z_rzedu >= MAX_BLEDOW_Z_RZEDU:
                    dopasowanie.status = Dopasowanie_DSpace.STATUS.BLAD
                    dopasowanie.blad = (
                        f"Przerwano po {bledy_z_rzedu} błędach z rzędu. "
                        f"Ostatni błąd: {e}"
                    )
                    dopasowanie.zakonczono = timezone.now()
                    dopasowanie.save()
                    return dopasowanie
                continue
            bledy_z_rzedu = 0

            if not kandydaci:
                dopasowanie.bez_odpowiednika += 1
            for k in kandydaci:
                Propozycja_Odpowiednika_DSpace.objects.create(
                    dopasowanie=dopasowanie,
                    content_type=ct,
                    object_id=rec.pk,
                    tytul_bpp=rec.tytul_oryginalny or "",
                    rok_bpp=getattr(rec, "rok", None),
                    handle=handle_do_zapisu(uczelnia, k.rekord.handle),
                    dspace_uuid=_uuid_lub_none(k.rekord.uuid),
                    url=k.rekord.url,
                    tytul_dspace=k.rekord.tytul,
                    rok_dspace=k.rekord.rok,
                    doi_dspace=", ".join(sorted(k.rekord.doi))[:255],
                    pewnosc=k.pewnosc,
                )

            dopasowanie.sprawdzono += 1
            if dopasowanie.sprawdzono % CO_ILE_ZAPIS_POSTEPU == 0:
                dopasowanie.save(update_fields=["sprawdzono", "bez_odpowiednika"])

    if dopasowanie.zastosuj_pewne_od_razu:
        # Tylko pewne (zgodny DOI); nie nadpisujemy powiązań dodanych w
        # trakcie przebiegu (np. ręcznie w formularzu pracy).
        dopasowanie.zastosowano_pewnych = zastosuj_pewne(dopasowanie, nie_nadpisuj=True)
    dopasowanie.status = Dopasowanie_DSpace.STATUS.ZAKONCZONE
    dopasowanie.zakonczono = timezone.now()
    dopasowanie.save()
    return dopasowanie


class KonfliktPropozycji(ValueError):
    """Dla jednego rekordu wybrano naraz więcej niż jedną propozycję."""


@transaction.atomic
def zastosuj_propozycje(propozycje, nie_nadpisuj=False) -> int:
    """Zapisz wybrane propozycje jako odpowiedniki rekordów.

    ``nie_nadpisuj`` — pomiń rekordy, które mają już odpowiednik w
    repozytorium tej uczelni (ich propozycje zostają do przejrzenia).

    Pozostałe czekające propozycje dla tych samych rekordów (z dowolnego
    przebiegu tej uczelni) oznaczamy jako odrzucone. Propozycje już
    rozstrzygnięte pomijamy. Zwraca liczbę zastosowanych."""
    do_zastosowania = [
        p
        for p in propozycje
        if p.decyzja == Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA
    ]
    klucze = {}
    for p in do_zastosowania:
        klucz = (p.content_type_id, p.object_id, p.dopasowanie.uczelnia_id)
        if klucz in klucze:
            raise KonfliktPropozycji(
                f"Dla rekordu „{p.tytul_bpp}” wybrano więcej niż jedną "
                "propozycję. Zaznacz tylko jedną."
            )
        klucze[klucz] = p

    if nie_nadpisuj:
        klucze = {
            klucz: p
            for klucz, p in klucze.items()
            if not Odpowiednik_DSpace.objects.filter(
                content_type_id=klucz[0], object_id=klucz[1], uczelnia_id=klucz[2]
            ).exists()
        }

    for (ct_id, object_id, uczelnia_id), p in klucze.items():
        Odpowiednik_DSpace.objects.update_or_create(
            content_type_id=ct_id,
            object_id=object_id,
            uczelnia_id=uczelnia_id,
            defaults={
                "handle": p.handle,
                "dspace_uuid": p.dspace_uuid,
                "url": p.url,
                "sposob": (
                    SPOSOB_DOPASOWANIA.DOI
                    if p.pewnosc == PEWNOSC.PEWNE
                    else SPOSOB_DOPASOWANIA.TYTUL_ROK
                ),
            },
        )
        p.decyzja = Propozycja_Odpowiednika_DSpace.DECYZJA.ZASTOSOWANO
        p.save(update_fields=["decyzja"])
        Propozycja_Odpowiednika_DSpace.objects.filter(
            content_type_id=ct_id,
            object_id=object_id,
            dopasowanie__uczelnia_id=uczelnia_id,
            decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA,
        ).update(decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.ODRZUCONO)
    return len(klucze)


def zastosuj_pewne(dopasowanie: Dopasowanie_DSpace, nie_nadpisuj=False) -> int:
    """Zastosuj wszystkie czekające pewne propozycje przebiegu."""
    qs = dopasowanie.propozycje.filter(
        pewnosc=PEWNOSC.PEWNE,
        decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA,
    ).select_related("dopasowanie")
    return zastosuj_propozycje(list(qs), nie_nadpisuj=nie_nadpisuj)


def ustaw_odpowiednik_reczny(rec, uczelnia, link) -> Odpowiednik_DSpace | None:
    """Zapisz ręcznie wpisany link rekordu do repozytorium uczelni.

    ``link`` to wynik ``rozpoznaj_link_do_repozytorium``; ``None`` usuwa
    odpowiednik rekordu w repozytorium tej uczelni. Nie łączy się z
    repozytorium — to czysty link, działa także bez skonfigurowanego API."""
    ct = ContentType.objects.get_for_model(rec)
    if link is None:
        Odpowiednik_DSpace.objects.filter(
            content_type=ct, object_id=rec.pk, uczelnia=uczelnia
        ).delete()
        return None
    odp, _created = Odpowiednik_DSpace.objects.update_or_create(
        content_type=ct,
        object_id=rec.pk,
        uczelnia=uczelnia,
        defaults={
            "handle": handle_do_zapisu(uczelnia, link.handle),
            "dspace_uuid": link.dspace_uuid,
            "url": link.url,
            "sposob": SPOSOB_DOPASOWANIA.RECZNIE,
        },
    )
    return odp
