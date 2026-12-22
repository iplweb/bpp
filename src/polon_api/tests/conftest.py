import uuid

import pytest

from import_polon.tests.conftest import (  # noqa: F401
    rodzaj_autora_b,
    rodzaj_autora_n,
    rodzaj_autora_z,
)
from polon_api.models import PolonInstytucja, PolonToken

from .atrapy import tok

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
