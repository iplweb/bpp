"""Mantis 1324: tytuł w zgłoszeniu publikacji po zapisie był wyświetlany
małymi literami. Normalizacja tytułu i zapis modelu muszą zachować wielkość liter."""

import pytest
from model_bakery import baker

from import_common.normalization import normalize_tytul_publikacji
from zglos_publikacje.models import Zgloszenie_Publikacji

TYTUL = "Wpływ Szczepionki COVID-19 na Pacjentów w Polsce. Analiza DNA"


def test_normalizacja_tytulu_zachowuje_wielkosc_liter():
    assert normalize_tytul_publikacji(TYTUL + ".") == TYTUL


@pytest.mark.django_db
def test_zapis_zgloszenia_zachowuje_wielkosc_liter():
    z = baker.make(
        Zgloszenie_Publikacji, tytul_oryginalny=normalize_tytul_publikacji(TYTUL)
    )
    z.refresh_from_db()
    assert z.tytul_oryginalny == TYTUL
    assert TYTUL in str(z)
