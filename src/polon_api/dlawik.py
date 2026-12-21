"""Regulator liczby równoległych zapytań do API POL-on."""

import threading
from contextlib import contextmanager

#: Po tylu udanych zapytaniach z rzędu dławik dokłada jedno miejsce
#: (aż do wartości początkowej).
ZWIEKSZ_PO_UDANYCH = 50


class Dlawik:
    """Ogranicza liczbę zapytań wysyłanych naraz.

    Zaczyna od ``maks`` równoległych zapytań. Gdy serwer daje znać, że jest
    przeciążony (HTTP 429 albo 503), limit spada o połowę (najniżej do 1);
    po :data:`ZWIEKSZ_PO_UDANYCH` udanych zapytaniach z rzędu rośnie o jeden
    z powrotem do ``maks``.
    """

    def __init__(self, maks: int):
        self.maks = max(1, int(maks))
        self.limit = self.maks
        self.aktywne = 0
        self.udane = 0
        self._warunek = threading.Condition()

    @contextmanager
    def miejsce(self):
        """Czeka na wolne miejsce i zajmuje je na czas zapytania."""
        with self._warunek:
            while self.aktywne >= self.limit:
                self._warunek.wait()
            self.aktywne += 1
        try:
            yield
        finally:
            with self._warunek:
                self.aktywne -= 1
                self._warunek.notify_all()

    def udane_zapytanie(self):
        with self._warunek:
            self.udane += 1
            if self.udane >= ZWIEKSZ_PO_UDANYCH and self.limit < self.maks:
                self.limit += 1
                self.udane = 0
                self._warunek.notify_all()

    def przeciazenie(self):
        with self._warunek:
            self.limit = max(1, self.limit // 2)
            self.udane = 0
