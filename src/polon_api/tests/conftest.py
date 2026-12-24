import uuid

import pytest
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import Autor
from import_polon.models import ImportPlikuPolon
from import_polon.tests.conftest import (  # noqa: F401
    rodzaj_autora_b,
    rodzaj_autora_n,
    rodzaj_autora_z,
)
from polon_api.models import (
    PolonInstytucja,
    PolonRekord,
    PolonToken,
    RodzajDanych,
)

from .atrapy import szczegoly_pracownika, tok

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")

#: Nazwa uczelni z fikstury ``uczelnia`` — instytucja w POL-on musi się
#: nazywać tak samo (zabezpieczenie przed pobraniem cudzej instytucji).
NAZWA_UCZELNI = "Testowa uczelnia"


@pytest.fixture
def polon_instytucja(uczelnia):
    """Uczelnia powiązana z instytucją POL-on (środowisko prod)."""
    return PolonInstytucja.objects.create(
        uczelnia=uczelnia,
        instytucja_uuid=INSTYTUCJA,
        instytucja_nazwa=NAZWA_UCZELNI,
    )


@pytest.fixture
def polon_token(admin_user, uczelnia, polon_instytucja):
    """Token POL-on superużytkownika ``admin_user`` gotowy do pobierania."""
    return PolonToken.objects.create(
        uzytkownik=admin_user,
        uczelnia=uczelnia,
        refresh_token=tok("refresh-0"),
        instytucja_uuid=INSTYTUCJA,
        instytucja_nazwa=NAZWA_UCZELNI,
    )


@pytest.fixture
def slowniki(
    dyscyplina1,
    dyscyplina2,
    rodzaj_autora_n,  # noqa: F811
    rodzaj_autora_b,  # noqa: F811
    rodzaj_autora_z,  # noqa: F811
):
    return dyscyplina1, dyscyplina2


@pytest.fixture
def osoba(polon_token):
    def zrob(ident, nazwisko, **kw):
        teraz = timezone.now()
        autor = baker.make(Autor, imiona="Jan", nazwisko=nazwisko, polon_id=ident)
        kw.setdefault("orcid", None)
        rekord = PolonRekord.objects.create(
            uczelnia=polon_token.uczelnia,
            instytucja_uuid=INSTYTUCJA,
            rodzaj=RodzajDanych.PRACOWNIK,
            identyfikator=ident,
            dane={"employeeId": ident, "name": "Jan", "surname": nazwisko},
            szczegoly=szczegoly_pracownika(**kw),
            szczegoly_pobrano=teraz,
            pierwsze_pobranie=teraz,
            ostatnie_pobranie=teraz,
        )
        return autor, rekord

    return zrob


@pytest.fixture
def uruchom(polon_token, admin_user):
    def zrob(zapisz=False):
        imp = baker.make(
            ImportPlikuPolon,
            owner=admin_user,
            uczelnia=polon_token.uczelnia,
            zrodlo=ImportPlikuPolon.Zrodlo.API,
            rok=2025,
            ignoruj_miejsce_pracy=True,
            ukryj_niezmatchowanych_autorow=False,
            zapisz_zmiany_do_bazy=zapisz,
        )
        imp.run(MockProgress(imp))
        imp.refresh_from_db()
        imp.finished_successfully = True
        imp.save(update_fields=["finished_successfully"])
        return imp

    return zrob
