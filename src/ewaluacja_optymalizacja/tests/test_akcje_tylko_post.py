"""Operacje masowe (reset/odpinanie przypięć, optymalizacje, analizy) dają się
uruchomić wyłącznie żądaniem POST z tokenem CSRF — przyciskiem na stronie,
a nie samym otwarciem adresu."""

from unittest.mock import MagicMock, patch

import pytest
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from bpp.models import Dyscyplina_Naukowa

#: (nazwa URL, czy URL potrzebuje pk dyscypliny, atrybut zlecający zadanie,
#: czy POST na pustej bazie od razu zleca zadanie). Gdy brak danych
#: wstępnych (liczba N, wyniki optymalizacji, odpięte rekordy), widok odsyła
#: z komunikatem bez zlecania — pełne ścieżki pokrywają inne testy.
AKCJE = [
    (
        "reset-all-pins",
        False,
        "ewaluacja_optymalizacja.tasks.reset_all_pins_task.delay",
        True,
    ),
    (
        "reset-discipline-pins",
        True,
        "ewaluacja_optymalizacja.tasks.reset_discipline_pins_task.delay",
        False,
    ),
    (
        "unpin-all-sensible",
        False,
        "ewaluacja_optymalizacja.tasks.unpin_all_sensible_task.apply_async",
        True,
    ),
    (
        "optimize-unpin",
        False,
        "ewaluacja_optymalizacja.tasks.optimize_and_unpin_task.delay",
        False,
    ),
    (
        "bulk-start",
        False,
        "ewaluacja_optymalizacja.tasks.solve_all_reported_disciplines.delay",
        False,
    ),
    ("analyze-unpinning", False, "celery.chain", True),
    (
        "analyze-discipline-swap",
        False,
        "ewaluacja_optymalizacja.tasks.analyze_discipline_swap_task.delay",
        True,
    ),
    ("trigger-denorm-flush", False, "denorm.tasks.flush_via_queue.delay", True),
]


def _url(nazwa, z_dyscyplina):
    kwargs = {}
    if z_dyscyplina:
        kwargs["pk"] = baker.make(Dyscyplina_Naukowa).pk
    return reverse(f"ewaluacja_optymalizacja:{nazwa}", kwargs=kwargs)


def _atrapa_wyslania(*args, **kwargs):
    return MagicMock(id=kwargs.get("task_id", "zadanie-testowe"))


@pytest.fixture
def redaktor_client(wprowadzanie_danych_user, uczelnia):
    c = Client()
    c.force_login(wprowadzanie_danych_user)
    return c


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa,z_dyscyplina,zlecenie,_zleca", AKCJE, ids=[a[0] for a in AKCJE]
)
def test_get_nie_uruchamia_operacji(
    redaktor_client, nazwa, z_dyscyplina, zlecenie, _zleca
):
    url = _url(nazwa, z_dyscyplina)
    with patch(zlecenie, side_effect=_atrapa_wyslania) as wyslij:
        odpowiedz = redaktor_client.get(url)

    assert odpowiedz.status_code == 405
    wyslij.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa,z_dyscyplina,zlecenie,zleca", AKCJE, ids=[a[0] for a in AKCJE]
)
def test_post_redaktora_dziala(redaktor_client, nazwa, z_dyscyplina, zlecenie, zleca):
    url = _url(nazwa, z_dyscyplina)
    with patch(zlecenie, side_effect=_atrapa_wyslania) as wyslij:
        odpowiedz = redaktor_client.post(url)

    assert odpowiedz.status_code in (200, 302)
    if zleca:
        wyslij.assert_called_once()


@pytest.mark.django_db
def test_post_bez_tokenu_csrf_odrzucony(wprowadzanie_danych_user, uczelnia):
    c = Client(enforce_csrf_checks=True)
    c.force_login(wprowadzanie_danych_user)
    with patch(
        "ewaluacja_optymalizacja.tasks.reset_all_pins_task.delay",
        side_effect=_atrapa_wyslania,
    ) as wyslij:
        odpowiedz = c.post(reverse("ewaluacja_optymalizacja:reset-all-pins"))

    assert odpowiedz.status_code == 403
    wyslij.assert_not_called()
