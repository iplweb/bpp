"""
Fixtures for deduplikator_autorow tests.
"""

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun
from pbn_api.models import OsobaZInstytucji, Scientist


@pytest.fixture
def glowny_autor(autor_maker, tytuly):
    """Główny autor z pełnymi danymi"""
    return autor_maker(imiona="Jan Marian", nazwisko="Gal-Cisoń", tytul="dr hab.")


@pytest.fixture
def scientist_for_glowny_autor(glowny_autor):
    """Scientist powiązany z głównym autorem"""
    scientist = baker.make(Scientist)
    glowny_autor.pbn_uid = scientist
    glowny_autor.save()
    return scientist


@pytest.fixture
def osoba_z_instytucji(scientist_for_glowny_autor):
    """OsobaZInstytucji powiązana z głównym autorem"""
    return baker.make(OsobaZInstytucji, personId=scientist_for_glowny_autor)


@pytest.fixture
def auth_client(client, db):
    """Klient zalogowany jako użytkownik z grupy „wprowadzanie danych”."""
    user = baker.make("bpp.BppUser", is_active=True)
    grupa, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grupa)
    client.force_login(user)
    return client


@pytest.fixture
def dwoch_glownych_autorow(db):
    """Zakończone skanowanie: dwóch głównych autorów o tym samym nazwisku,
    każdy z jednym kandydatem na duplikat."""
    scan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED,
        finished_at=timezone.now(),
    )
    glowni = []
    for imiona, priorytet in (("Adam", 200), ("Zenon", 100)):
        glowny, duplikat = baker.make(
            "bpp.Autor", nazwisko="Kowalski", imiona=imiona, _quantity=2
        )
        DuplicateCandidate.objects.create(
            scan_run=scan,
            main_autor=glowny,
            duplicate_autor=duplikat,
            confidence_score=80,
            confidence_percent=0.8,
            priority=priorytet,
            main_autor_name=f"Kowalski {imiona}",
            duplicate_autor_name=f"Kowalski {imiona}",
            scan_mode="pbn",
        )
        glowni.append(glowny)
    return glowni
