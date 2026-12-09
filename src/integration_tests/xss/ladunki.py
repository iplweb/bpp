"""Ładunki „trujących” danych i tracker wykonania w przeglądarce.

Każde zatrute pole dostaje ładunek z własnym numerem. Wykonany ładunek woła
``window.__x(N)``, więc raport mówi, które pole wykonało się na której
stronie. Jeden ładunek sprawdza kilka kontekstów: treść HTML, wartość
atrybutu w ``"`` i ``'`` oraz blok ``<script>``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from playwright.sync_api import Page

# Wspólny początek: po nim wyszukiwarki i autouzupełnianie znajdują
# wszystkie zatrute obiekty naraz.
PREFIKS = "Trucizna"


def ladunek(numer: int) -> str:
    """Tekst do pól zwykłego tekstu (nazwy, nazwiska, skróty...)."""
    return (
        f"{PREFIKS}{numer}\"'><img src=x onerror=__x({numer})>"
        f"</script><svg onload=__x({numer})>"
    )


def ladunek_url(numer: int) -> str:
    """Adres do pól typu URL (www): kontekst ``href``."""
    return f"javascript:__x({numer})"


# Fragmenty, które nie mogą się pojawić w surowym HTML-u odpowiedzi: ich
# obecność znaczy, że ładunek wszedł do strony jako znaczniki (escapowany
# tekst ma ``&lt;img``, a nie ``<img``).
SUROWE_ZNACZNIKI = (
    "<img src=x onerror=__x(",
    "<svg onload=__x(",
    'href="javascript:__x(',
)

TRACKER_JS = """
window.__xss_trafienia = [];
window.__x = function (n) { window.__xss_trafienia.push(n); };
"""

# Węzły, które powstają tylko wtedy, gdy ładunek został wstawiony jako HTML
# (także gdy jego wykonanie zablokowała przeglądarka lub CSP).
SELEKTOR_WSTRZYKNIETYCH = (
    "img[src='x'], svg[onload], [onerror*='__x('], a[href^='javascript:__x']"
)


@dataclass
class Tracker:
    """Zbiera wykonania ładunków i okna dialogowe na stronie."""

    page: Page
    pola: dict[int, str]
    dialogi: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.page.add_init_script(TRACKER_JS)
        self.page.on("dialog", self._dialog)

    def _dialog(self, dialog):
        self.dialogi.append(dialog.message)
        dialog.dismiss()

    def wyniki(self) -> tuple[list[int], int]:
        # onerror odpala się asynchronicznie, po nieudanym pobraniu obrazka.
        self.page.wait_for_timeout(400)
        trafienia = self.page.evaluate("window.__xss_trafienia || []")
        wezly = self.page.locator(SELEKTOR_WSTRZYKNIETYCH).count()
        return trafienia, wezly

    def sprawdz(self, opis: str):
        trafienia, wezly = self.wyniki()
        problemy = []
        if trafienia:
            nazwy = sorted({self.pola.get(n, f"pole {n}") for n in trafienia})
            problemy.append(f"wykonane ładunki: {', '.join(nazwy)}")
        if wezly:
            problemy.append(f"wstrzyknięte węzły HTML: {wezly}")
        if self.dialogi:
            problemy.append(f"okna dialogowe: {self.dialogi}")
        assert not problemy, f"{opis} ({self.page.url}): " + "; ".join(problemy)
