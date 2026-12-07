"""Testy ``wstrzymaj_uniewaznianie`` — masowe operacje bez burzy unieważnień."""

import pytest
from django.db import connection

from bpp.views.cache_publiczny import (
    _to_bump,
    uniewaznij_cache_publiczny,
    wstrzymaj_uniewaznianie,
)


def _zaplanowane():
    return sum(1 for wpis in connection.run_on_commit for el in wpis if _to_bump(el))


@pytest.mark.django_db
def test_w_bloku_uniewaznienia_sa_tylko_zliczane():
    connection.run_on_commit.clear()

    with wstrzymaj_uniewaznianie() as stan:
        uniewaznij_cache_publiczny()
        uniewaznij_cache_publiczny()

    assert stan["pominiete"] == 2
    assert _zaplanowane() == 0


@pytest.mark.django_db
def test_po_bloku_uniewaznianie_dziala_normalnie():
    connection.run_on_commit.clear()

    with wstrzymaj_uniewaznianie():
        pass
    uniewaznij_cache_publiczny()

    assert _zaplanowane() == 1


@pytest.mark.django_db
def test_wyjatek_w_bloku_nie_zostawia_wstrzymania():
    connection.run_on_commit.clear()

    with pytest.raises(ValueError), wstrzymaj_uniewaznianie():
        raise ValueError
    uniewaznij_cache_publiczny()

    assert _zaplanowane() == 1
