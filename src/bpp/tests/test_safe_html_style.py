"""Atrybut ``style`` w ``safe_html`` / ``safe_streszczenie_html``.

``safe_streszczenie_html`` dopuszcza ``div``/``span``/``ul`` ze ``style``;
``safe_html`` — tylko gdy wdrożenie poszerzy ``settings.ALLOWED_TAGS`` do
domyślnych tagów z ``safe_html_defaults`` (stąd fikstura niżej).

Dozwolone są tylko właściwości formatujące tekst (wyrównanie, kolor,
krój i grubość czcionki…). Właściwości układu (``position``, ``z-index``,
``inset``, ``display``…) są usuwane — w polach rekordu pozwalałyby przykryć
publiczną stronę rekordu dowolną treścią.
"""

import pytest
from django.core.management import call_command
from django.urls import reverse

from bpp.util import safe_html, safe_streszczenie_html
from bpp.util.text import safe_html_defaults

NAKLADKA = (
    '<div style="position:fixed;inset:0;top:0;z-index:99999;'
    'color:red;text-align:center">x</div>'
)


@pytest.fixture(autouse=True)
def szerokie_tagi_safe_html(settings):
    settings.ALLOWED_TAGS = safe_html_defaults.ALLOWED_TAGS


@pytest.mark.parametrize("sanitizer", [safe_html, safe_streszczenie_html])
def test_style_bez_wlasciwosci_ukladu(sanitizer):
    wynik = sanitizer(NAKLADKA)

    assert "position" not in wynik
    assert "z-index" not in wynik
    assert "inset" not in wynik
    assert "color:red" in wynik
    assert "text-align:center" in wynik


@pytest.mark.parametrize("sanitizer", [safe_html, safe_streszczenie_html])
def test_style_zachowuje_formatowanie_tekstu(sanitizer):
    html = (
        '<span style="font-weight:bold;font-style:italic;'
        'text-decoration:underline;font-size:12pt">tekst</span>'
    )

    wynik = sanitizer(html)

    for wlasciwosc in (
        "font-weight:bold",
        "font-style:italic",
        "text-decoration:underline",
        "font-size:12pt",
    ):
        assert wlasciwosc in wynik


@pytest.mark.django_db
def test_strona_rekordu_bez_nakladki_w_streszczeniu(client, wydawnictwo_ciagle):
    from bpp.models import Wydawnictwo_Ciagle_Streszczenie

    Wydawnictwo_Ciagle_Streszczenie.objects.create(
        rekord=wydawnictwo_ciagle, streszczenie=NAKLADKA
    )

    res = client.get(
        reverse("bpp:browse_praca", args=("wydawnictwo_ciagle", wydawnictwo_ciagle.pk)),
        follow=True,
    )

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "text-align:center" in tresc  # streszczenie jest na stronie
    assert "position:fixed" not in tresc
    assert "z-index:99999" not in tresc


@pytest.mark.django_db
def test_sanityzuj_szczegoly_naprawia_istniejace_dane(wydawnictwo_ciagle):
    # Zapis z pominięciem save-hooka (symulacja danych sprzed poprawki).
    type(wydawnictwo_ciagle).objects.filter(pk=wydawnictwo_ciagle.pk).update(
        szczegoly=NAKLADKA
    )

    call_command("sanityzuj_szczegoly", "--napraw")

    wydawnictwo_ciagle.refresh_from_db()
    assert "position" not in wydawnictwo_ciagle.szczegoly
    assert "color:red" in wydawnictwo_ciagle.szczegoly
    assert "position" not in (wydawnictwo_ciagle.opis_bibliograficzny_cache or "")


@pytest.mark.django_db
def test_sanityzuj_szczegoly_bez_napraw_nie_zmienia(wydawnictwo_ciagle):
    type(wydawnictwo_ciagle).objects.filter(pk=wydawnictwo_ciagle.pk).update(
        szczegoly=NAKLADKA
    )

    call_command("sanityzuj_szczegoly")

    wydawnictwo_ciagle.refresh_from_db()
    assert "position:fixed" in wydawnictwo_ciagle.szczegoly
