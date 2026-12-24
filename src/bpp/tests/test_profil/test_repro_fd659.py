"""FD 659: formatowanie biogramu widoczne na stronie autora + justowanie.

Biogram z edytora (HTML) i dawny biogram w Markdownie muszą dojść na stronę
autora z pogrubieniami i nagłówkami, w kontenerze z ``lang="pl"`` (bez niego
CSS-owe dzielenie wyrazów przy justowaniu nie działa).
"""

import re
from pathlib import Path

import pytest
from model_bakery import baker

from bpp.models import Autor
from bpp.util.edytor_biogramu import (
    KONFIGURACJA_EDYTORA_BIOGRAMU,
    PODPOWIEDZ_EDYTORA_BIOGRAMU,
    BiogramField,
)


def _tresc_biogramu(html):
    m = re.search(
        r'<div class="autor-page__biogram-tresc" lang="pl">(.*?)</div>',
        html,
        re.DOTALL,
    )
    assert m, "brak kontenera biogramu z lang=pl"
    return m.group(1)


@pytest.mark.django_db
def test_biogram_z_edytora_ma_pogrubienia_i_naglowki_na_stronie(client):
    autor = baker.make(
        Autor,
        biogram="<h2>Kariera</h2><h3>Nagrody</h3>"
        "<p>Profesor <strong>nauk medycznych</strong>.</p>",
        biogram_format="html",
    )
    tresc = _tresc_biogramu(client.get(autor.get_absolute_url()).content.decode())
    assert "<h2>Kariera</h2>" in tresc
    assert "<h3>Nagrody</h3>" in tresc
    assert "<strong>nauk medycznych</strong>" in tresc


@pytest.mark.django_db
def test_biogram_w_markdownie_ma_pogrubienia_i_naglowki_na_stronie(client):
    autor = baker.make(
        Autor,
        biogram="## Kariera\n\n### Nagrody\n\nProfesor **nauk medycznych**.",
        biogram_format="md",
    )
    tresc = _tresc_biogramu(client.get(autor.get_absolute_url()).content.decode())
    assert "<h2>Kariera</h2>" in tresc
    assert "<h3>Nagrody</h3>" in tresc
    assert "<strong>nauk medycznych</strong>" in tresc


def test_scss_justuje_biogram_i_pogrubia_naglowki():
    bpp = Path(__file__).resolve().parents[2]
    scss = (bpp / "static" / "scss" / "_autor-bem.scss").read_text()
    blok = scss[scss.index(".autor-page__biogram-sekcja .autor-page__biogram-tresc") :]
    assert "text-align: justify" in blok
    assert "hyphens: auto" in blok
    assert "font-weight: bold" in blok


def test_edytor_pokazuje_tekst_wyjustowany_i_podpowiedz():
    assert "justify" in KONFIGURACJA_EDYTORA_BIOGRAMU["content_style"]
    assert BiogramField().help_text == PODPOWIEDZ_EDYTORA_BIOGRAMU
    assert "**tekst**" in PODPOWIEDZ_EDYTORA_BIOGRAMU
