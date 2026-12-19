"""Wygląd przycisków importera publikacji: bez emoji, domyślnie obrys.

Styl przycisków (obrys / obrys w kolorze głównym / wypełnione / kolorowe)
to wyłącznie CSS — ``_importer-przyciski.scss``. Motywy stałe dostają
domyślny „obrys”, motywy z konfiguratora wyglądu — wartość klucza
``importer_przyciski`` (warianty sprawdza ``tests/js/motyw-konfig.test.js``,
kompilując prawdziwy SCSS).
"""

import re
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

SZABLONY = Path(__file__).resolve().parents[1] / "templates" / "importer_publikacji"

# Emoji i symbole obrazkowe (pomija strzałki „→” w komentarzach i tekście).
EMOJI = re.compile(
    "[\U0001f000-\U0001faff☀-➿⬀-⯿️]",
)

PRZYCISK = re.compile(
    r"<(button|a)\b[^>]*class=\"[^\"]*\bbutton\b[^\"]*\"[^>]*>(.*?)</\1>",
    re.DOTALL,
)

ZAKRES = ":is(#importer-wizard, #author-edit-modal, #importer-publikacji-status)"

MOTYWY = [
    f"app-{kolor}{wariant}"
    for kolor in ("blue", "green", "orange", "vizja", "mwsl", "uafm")
    for wariant in ("", "-ciemny")
]


def _przyciski_w_szablonach():
    for plik in sorted(SZABLONY.rglob("*.html")):
        for dopasowanie in PRZYCISK.finditer(plik.read_text()):
            yield plik.name, dopasowanie.group(2)


def test_przyciski_importera_bez_emoji():
    przyciski = list(_przyciski_w_szablonach())
    assert len(przyciski) > 20, "wyrażenie nie znajduje przycisków w szablonach"
    z_emoji = [
        (plik, tresc.strip()) for plik, tresc in przyciski if EMOJI.search(tresc)
    ]
    assert z_emoji == []


def _skompilowany(motyw):
    sciezka = finders.find(f"scss/{motyw}.css")
    if sciezka is None:
        pytest.fail(f"Brak scss/{motyw}.css — uruchom `make assets` / `grunt build`.")
    # Bez białych znaków — niezależnie od stylu wyjścia sass-a.
    return re.sub(r"\s+", "", Path(sciezka).read_text())


@pytest.mark.parametrize("motyw", MOTYWY)
def test_motyw_staly_ma_domyslnie_obrys_bez_kolorow(motyw):
    css = _skompilowany(motyw)
    zakres = re.sub(r"\s+", "", ZAKRES)
    przycisk = zakres + ".button:not(.clear):not(.close-button){"
    assert przycisk in css
    regula = css[css.index(przycisk) :].split("}", 1)[0]
    # sass w trybie `compressed` zapisuje `transparent` jako rgba(0,0,0,0).
    assert re.search(r"background-color:(transparent|rgba\(0,0,0,0\))", regula)
    assert "color:var(--bpp-tekst," in regula
    # Ikona kafla źródła danych — w kolorze tekstu, nie kolorze głównym.
    assert zakres + ".tile-card.tile-icon{color:var(--bpp-tekst-przygaszony" in css


@pytest.mark.django_db
def test_strona_importera_ma_zakres_stylu_przyciskow(importer_client):
    content = importer_client.get(reverse("importer_publikacji:index")).content.decode()

    assert 'id="importer-wizard"' in content
    for przycisk in PRZYCISK.finditer(content):
        assert not EMOJI.search(przycisk.group(2)), przycisk.group(0)


def test_strona_statusu_zadania_ma_zakres_stylu_przyciskow():
    szablon = (SZABLONY / "step_task_status.html").read_text()
    assert 'id="importer-publikacji-status"' in szablon
