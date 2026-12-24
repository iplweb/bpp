"""Testy integracyjne podstrony autora: układ 2-kolumnowy + linki do raportu."""

import re

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor


@pytest.fixture
def z_pracami(jednostka, wydawnictwo_ciagle, wydawnictwo_zwarte):
    """Dopisz autora do dwóch prac — wyszukiwarka, raport i eksport są na
    stronie tylko autora z pracami (wyszukiwarka: co najmniej z dwiema)."""

    def dopisz(autor):
        for praca in (wydawnictwo_ciagle, wydawnictwo_zwarte):
            praca.dodaj_autora(autor, jednostka, zapisany_jako="Autor T.")
        return autor

    return dopisz


@pytest.mark.django_db
def test_strona_renderuje_biogram_i_wyszukiwarke(client, z_pracami):
    autor = z_pracami(
        baker.make(Autor, biogram="**Bio** autora", biogram_format="md")
    )
    resp = client.get(autor.get_absolute_url())
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert "<strong>Bio</strong>" in tresc
    assert "Wyszukaj publikacje autora" in tresc


@pytest.mark.django_db
def test_pusty_biogram_nie_renderuje_naglowka(client):
    autor = baker.make(Autor, biogram="", biogram_format="md")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "autor-page__biogram-tresc" not in tresc


@pytest.mark.django_db
def test_brak_linkow_raportu_gdy_raport_nieaktywny(client):
    from nowe_raporty.models import DefinicjaRaportu

    DefinicjaRaportu.objects.filter(slug="raport-autorow").update(aktywny=False)
    autor = baker.make(Autor)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Raport autora" not in tresc


@pytest.mark.django_db
def test_linki_raportu_dla_publicznego_raportu(client, z_pracami):
    from nowe_raporty.models import DefinicjaRaportu

    DefinicjaRaportu.objects.filter(slug="raport-autorow").delete()
    baker.make(
        DefinicjaRaportu,
        slug="raport-autorow",
        aktywny=True,
        poziom_dostepu=DefinicjaRaportu.DOSTEP_WSZYSCY,
    )
    autor = z_pracami(baker.make(Autor))
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Raport autora" in tresc
    assert reverse("nowe_raporty:raport_form", args=["raport-autorow"]) in tresc


def _szerokosc_celi(tresc, klucz):
    """Klasa szerokości (``large-6`` / ``large-12``) komórki pasu z sekcją."""
    m = re.search(
        r'<div class="cell (large-\d+) autor-page__pas-cela[^"]*"'
        rf'\s+data-sekcja="{re.escape(klucz)}">',
        tresc,
    )
    assert m, f"brak sekcji {klucz} na stronie"
    return m.group(1)


@pytest.mark.django_db
def test_wizytowka_i_afiliacja_w_jednej_parze(client):
    autor = baker.make(Autor, biogram="Tekst biogramu", biogram_format="md")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert _szerokosc_celi(tresc, "wizytowka") == "large-6"
    assert _szerokosc_celi(tresc, "afiliacja") == "large-6"
    # w tym samym pasie: między nimi nie zaczyna się nowy pas
    miedzy = tresc[
        tresc.index('data-sekcja="wizytowka"') : tresc.index('data-sekcja="afiliacja"')
    ]
    assert 'autor-page__pas"' not in miedzy


@pytest.mark.django_db
def test_pusta_wizytowka_znika_a_afiliacja_zajmuje_caly_pas(client):
    # bez zdjęcia i biogramu wizytówka jest pusta — nie może zostawić
    # pustej połówki obok afiliacji.
    autor = baker.make(Autor, biogram="")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert 'data-sekcja="wizytowka"' not in tresc
    assert _szerokosc_celi(tresc, "afiliacja") == "large-12"


@pytest.mark.django_db
def test_wyszukiwarka_na_cala_szerokosc_bez_karty(client, z_pracami):
    autor = z_pracami(baker.make(Autor))
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert _szerokosc_celi(tresc, "wyszukiwarka") == "large-12"
    poz = tresc.index('data-sekcja="wyszukiwarka"')
    assert not tresc[poz:].lstrip('">\n ').startswith('<div class="autor-page__karta"')


@pytest.mark.django_db
def test_afiliacja_jest_w_karcie(client):
    autor = baker.make(Autor, orcid="0000-0002-1825-0097")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    poz = tresc.index('data-sekcja="afiliacja"')
    assert tresc.index('class="autor-page__karta"', poz) < tresc.index(
        "Identyfikatory", poz
    )


@pytest.mark.django_db
def test_szerokosc_z_konfiguracji_uczelni(client, uczelnia):
    from bpp.profil_autora import KLUCZ_WIZYTOWKA, SZEROKOSC_CALA

    uczelnia.uklad_profilu_autora = [
        {"klucz": KLUCZ_WIZYTOWKA, "szerokosc": SZEROKOSC_CALA, "widoczna": True}
    ]
    uczelnia.save()

    autor = baker.make(Autor, biogram="Tekst biogramu", biogram_format="md")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert _szerokosc_celi(tresc, "wizytowka") == "large-12"
    # afiliacja straciła parę → też sama na cały pas
    assert _szerokosc_celi(tresc, "afiliacja") == "large-12"


@pytest.mark.django_db
def test_komorka_pary_oznaczona_jako_polowka(client):
    # Klasa --polowka pozwala sekcjom (np. wykresom) ułożyć się w kolumnę.
    autor = baker.make(Autor, biogram="Tekst biogramu", biogram_format="md")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert re.search(
        r'autor-page__pas-cela autor-page__pas-cela--polowka"\s+'
        r'data-sekcja="afiliacja"',
        tresc,
    )


@pytest.mark.django_db
def test_pokaz_wszystkie_prace_to_formularz_do_listy_wynikow(client):
    """„Pokaż wszystkie prace” POST-uje „autor = X” z ``cel=wyniki`` do
    BuildSearch — od razu lista wyników, bez przewijania do wyszukiwarki
    i bez lądowania na formularzu multiseek (na telefonie zasłaniał ekran)."""
    autor = baker.make(Autor)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    formularz = re.search(
        r'<form[^>]*autor-page__quick-actions-form[^>]*>.*?</form>', tresc, re.S
    )
    assert formularz is not None
    html = formularz.group(0)
    assert f'action="{reverse("bpp:browse_build_search")}"' in html
    assert f'name="autor" value="{autor.pk}"' in html
    assert 'name="cel" value="wyniki"' in html
    assert "Pokaż wszystkie prace" in html
    assert "data-przewin-do" not in tresc
