"""WCAG 2.1.4 — mechanizm wyłączania skrótu `/`.

Skrót obsługiwany był w trzech publicznych miejscach naraz; dwa z nich
(`pasek-gorny.js` i `global-search.js`) otwierały wyszukiwarkę niezależnie,
więc na jedno naciśnięcie `openGlobalSearch` wołane było dwukrotnie.
Duplikat zlikwidowano — zostaje handler w `global-search.js`.

Testy pilnują trzech rzeczy: modułu preferencji faktycznie podpiętego,
przełącznika w stopce oraz braku powrotu usuniętego handlera.
"""

import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string

import bpp

# Kotwiczymy na katalogu pakietu, nie na `parents[n]` od `__file__` — ścieżka
# liczona skokami w górę łamie się przy przeniesieniu pliku testowego.
SRC = Path(bpp.__file__).resolve().parents[1]
JS = SRC / "bpp" / "static" / "bpp" / "js"


def _js(nazwa):
    return (JS / nazwa).read_text(encoding="utf-8")


def test_modul_skrotow_podpiety_w_base():
    # Bez tego tagu przełącznik i warunki w handlerach przestają działać,
    # a żaden inny test by tego nie wykrył.
    base = SRC / "django_bpp" / "templates" / "base.html"
    assert "skroty-klawiszowe.js" in base.read_text(encoding="utf-8")


def test_pasek_gorny_nie_ma_wlasnego_handlera_skrotu():
    # Dowód likwidacji duplikatu: handler żyje wyłącznie w global-search.js.
    assert not re.search(r"""e\.key\s*===\s*["']/["']""", _js("pasek-gorny.js"))


def test_wyszukiwarka_pyta_o_preferencje():
    # `typeof`: gdy moduł się nie załaduje, gołe wywołanie rzucałoby TypeError
    # przy każdym naciśnięciu `/` i skrót umarłby po cichu.
    tresc = _js("global-search.js")
    assert "e.key === '/' && skrotyWl" in tresc
    assert "typeof window.bppSkrotyWlaczone" in tresc


# --- baner skrótu na stronie uczelni (`search-banner.js`) -------------------
#
# Baner reklamujący skrót `/` ma własny skrypt z dwoma miejscami zależnymi od
# preferencji. Bez tych asercji usunięcie guardu z handlera zamykającego baner
# przechodzi CI: Playwright sprawdza tylko pokazanie banera.


def test_baner_nie_reklamuje_wylaczonego_skrotu():
    assert re.search(
        r"if\s*\(skrotyWl\s*&&\s*\(!bannerDismissed", _js("search-banner.js")
    ), (
        "baner skrótu pokazuje się bez sprawdzenia preferencji — "
        "reklamowalibyśmy skrót, który użytkownik wyłączył (2.1.4)"
    )


def test_baner_handler_zamykajacy_pyta_o_preferencje():
    assert "e.key === '/' && skrotyWl" in _js("search-banner.js")


def test_baner_oba_guardy_maja_typeof():
    assert _js("search-banner.js").count("typeof window.bppSkrotyWlaczone") == 2, (
        "oba guardy banera muszą tolerować brak modułu"
    )


@pytest.mark.django_db
def test_stopka_ma_przelacznik(client):
    html = render_to_string("base_footer.html", {})

    assert 'id="bpp-przelacznik-skrotow"' in html
    assert "aria-pressed" in html
    assert 'type="button"' in html
