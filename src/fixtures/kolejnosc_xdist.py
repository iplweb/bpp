"""Kolejność testów pod ``--dist=worksteal``: wolne testy na początek porcji.

Moduł MUSI być wolny od Django na poziomie importu — importuje go rootdir-owy
``conftest.py`` (patrz ``fixtures/__init__.py``); Django/pytest-django
ładujemy dopiero w ``transakcyjny``.
"""

import json
import os
from pathlib import Path

import pytest

# Wolne testy na początek porcji każdego workera xdist.
#
# ``--dist=worksteal`` (pytest.ini) tnie listę testów na tyle ciągłych porcji,
# ilu jest workerów, a bezczynny worker podbiera testy z KOŃCA najdłuższej
# cudzej kolejki. Test trwający kilkanaście sekund, który w kolejności zbierania
# wypada pod koniec porcji (np. ``bpp/tests/test_demo_data``), startuje więc
# późno i na końcu przebiegu pracuje kilka workerów, a reszta stoi (zmierzone
# 14.12.2026 na -n 24: ~30 s takiego ogona na ~120 s przebiegu). Kładziemy
# testy trwające co najmniej ``_WOLNY_TEST_S`` (wg ``.test_durations``,
# odświeżanego przez ``make test-durations``) na początek porcji — od
# najdłuższych, każdy do porcji o najmniejszej dotąd sumie. Podbieranie z
# końca kolejki ich nie rusza, więc ruszają w pierwszych sekundach.
#
# Testów transakcyjnych nie ruszamy — patrz ``transakcyjny``.
#
# Kolejność musi wyjść identyczna w każdym workerze (xdist porównuje kolekcje),
# dlatego zależy tylko od listy testów, pliku czasów i liczby workerów.
_WOLNY_TEST_S = 2.0


def transakcyjny(item):
    """Czy pytest-django uzna test za transakcyjny (ta sama reguła, co w jego
    ``pytest_collection_modifyitems``).

    Takich testów NIE przesuwamy: pytest-django ustawia je za zwykłymi testami
    bazodanowymi, bo ich sprzątanie (``TRUNCATE``) zmiata słowniki seedowane
    w bazie (np. ``Typ_Odpowiedzialnosci`` „aut.”), a testy uruchomione po nich
    w tym samym workerze padają na ``DoesNotExist``.
    """
    from django.test import TestCase, TransactionTestCase
    from pytest_django.plugin import validate_django_db

    klasa = getattr(item, "cls", None)
    if klasa and issubclass(klasa, TransactionTestCase):
        return not issubclass(klasa, TestCase)
    fixtures = getattr(item, "fixturenames", ())
    if "transactional_db" in fixtures or "live_server" in fixtures:
        return True
    marker = item.get_closest_marker("django_db")
    if marker is None:
        return False
    transaction, reset_sequences, *_ = validate_django_db(marker)
    return bool(transaction or reset_sequences)


def porcje_worksteal(liczba_testow, liczba_workerow):
    """Rozmiary porcji tak, jak liczy je ``WorkStealingScheduling``."""
    rozmiary = []
    pozostalo = liczba_testow
    for i in range(liczba_workerow):
        n = pozostalo // (liczba_workerow - i)
        rozmiary.append(n)
        pozostalo -= n
    return rozmiary


def wolne_testy_najpierw(config, items):
    # Tylko w procesie workera (tam są zbierane testy dla schedulera). NIE
    # sprawdzamy ``config.option.dist`` — xdist ustawia je w workerze na "no".
    # Zakładamy ``--dist=worksteal`` z pytest.ini; przy ``load`` przestawienie
    # jest nieszkodliwe (ten też rozdaje na start ciągłe porcje).
    if not hasattr(config, "workerinput"):
        return
    liczba_workerow = int(os.environ.get("PYTEST_XDIST_WORKER_COUNT", "0"))
    if liczba_workerow < 2 or len(items) < liczba_workerow:
        return

    plik = Path(str(config.rootpath)) / ".test_durations"
    try:
        czasy = json.loads(plik.read_text())
    except FileNotFoundError:
        return  # brak pliku czasów — zostaje kolejność zbierania

    wolne = sorted(
        (
            it
            for it in items
            if czasy.get(it.nodeid, 0) >= _WOLNY_TEST_S and not transakcyjny(it)
        ),
        key=lambda it: (-czasy[it.nodeid], it.nodeid),
    )
    if not wolne:
        return
    id_wolnych = {id(it) for it in wolne}
    reszta = [it for it in items if id(it) not in id_wolnych]

    rozmiary = porcje_worksteal(len(items), liczba_workerow)
    wolne_w_porcji = [[] for _ in rozmiary]
    suma = [0.0] * len(rozmiary)
    for it in wolne:
        kandydaci = [
            i for i in range(len(rozmiary)) if len(wolne_w_porcji[i]) < rozmiary[i]
        ]
        i = min(kandydaci, key=lambda k: (suma[k], k))
        wolne_w_porcji[i].append(it)
        suma[i] += czasy[it.nodeid]

    nowa = []
    pozycja = 0
    for i, rozmiar in enumerate(rozmiary):
        ile_reszty = rozmiar - len(wolne_w_porcji[i])
        nowa.extend(wolne_w_porcji[i])
        nowa.extend(reszta[pozycja : pozycja + ile_reszty])
        pozycja += ile_reszty
    assert len(nowa) == len(items)
    items[:] = nowa


class WolneTestyNajpierw:
    """Osobny plugin, bo ``trylast`` musi zadziałać PO odznaczeniu testów
    przez ``-m``/``-k`` (wbudowany plugin ``mark``), a ten moduł ma już własne
    ``pytest_collection_modifyitems`` (grupy ``serial``)."""

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        wolne_testy_najpierw(config, items)
