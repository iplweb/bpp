"""Przycisk „Udostępnij” na publicznej stronie pracy i stronie autora.

Logikę (Web Share API albo menu „Kopiuj link”/„Wyślij mailem”) testuje
tests/js/przycisk-udostepnij.test.js; tu sprawdzamy, że strony go renderują.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Uczelnia, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte


def _sprawdz_przycisk(tresc):
    assert "data-udostepnij" in tresc
    assert 'class="button hollow small udostepnij__przycisk"' in tresc
    assert 'aria-expanded="false"' in tresc
    # Menu w markupie podmenu paska górnego (ul.menu.vertical, role=menu).
    assert 'class="menu vertical udostepnij__menu"' in tresc
    assert 'role="menu"' in tresc
    assert 'data-akcja="kopiuj"' in tresc
    assert "Kopiuj link" in tresc
    assert "Wyślij link mailem" in tresc


@pytest.mark.django_db
@pytest.mark.parametrize("model", [Wydawnictwo_Ciagle, Wydawnictwo_Zwarte])
def test_przycisk_udostepnij_na_stronie_pracy(client, model):
    baker.make(Uczelnia)
    praca = baker.make(model, tytul_oryginalny="Koty & <b>psy</b>")
    ct = ContentType.objects.get_for_model(model)

    res = client.get(reverse("bpp:browse_praca", args=(ct.pk, praca.pk)), follow=True)

    assert res.status_code == 200
    tresc = res.content.decode()
    _sprawdz_przycisk(tresc)
    # Tytuł bez znaczników HTML, poprawnie ucieczony w atrybucie.
    assert 'data-tytul="Koty &amp; psy"' in tresc
    # Adres bierze skrypt z link rel=canonical strony rekordu.
    assert 'rel="canonical"' in tresc
    # Grupa cytowania: opis bibliograficzny i BibTeX z endpointu, którego
    # używa też sekcja „Eksport cytowania”; menu zawsze (także z Web Share).
    assert "Kopiuj opis bibliograficzny" in tresc
    assert "Kopiuj BibTeX" in tresc
    assert "data-zawsze-menu" in tresc
    bibtex_url = reverse("bpp:bibtex_view", args=(ct.model, praca.pk))
    assert f'data-bibtex-url="{bibtex_url}"' in tresc
    assert "data-opis=" in tresc
    # Przycisk w prawej kolumnie, nad kartą „Identyfikatory”.
    prawa = tresc.index("praca-mono__column--right")
    assert prawa < tresc.index("data-udostepnij") < tresc.index("Identyfikatory")
    assert f'href="{bibtex_url}?pobierz=1"' in tresc
    assert "Pobierz plik BibTeX (.bib)" in tresc
    # Dawna karta „Eksport cytowania” to teraz „Menedżery bibliografii”,
    # bez przycisków BibTeX (są w menu „Udostępnij”).
    assert "Menedżery bibliografii" in tresc
    assert "Zotero" in tresc
    assert "Eksport cytowania" not in tresc
    assert "bibtex-toggle-btn" not in tresc
    assert "Pokaż BibTeX" not in tresc


@pytest.mark.django_db
def test_bibtex_z_przycisku_udostepnij_odpowiada(client):
    """Endpoint z data-bibtex-url zwraca JSON z polem ``bibtex``."""
    baker.make(Uczelnia)
    praca = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Koty", rok=2025)
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)

    res = client.get(reverse("bpp:bibtex_view", args=(ct.model, praca.pk)))

    assert res.status_code == 200
    assert "Koty" in res.json()["bibtex"]


@pytest.mark.django_db
def test_przycisk_udostepnij_na_stronie_autora(client):
    baker.make(Uczelnia)
    autor = baker.make(Autor, imiona="Jan", nazwisko="Kowalski")

    res = client.get(reverse("bpp:browse_autor", args=(autor.slug,)))

    assert res.status_code == 200
    tresc = res.content.decode()
    _sprawdz_przycisk(tresc)
    assert f'data-adres="http://testserver/bpp/autor/{autor.slug}/"' in tresc
    # Na stronie autora tylko grupa linku — bez cytowania.
    assert "Kopiuj BibTeX" not in tresc
    assert "data-zawsze-menu" not in tresc
    assert "Kowalski" in tresc.split("data-tytul=")[1].split(">")[0]


@pytest.mark.django_db
def test_bibtex_pobierz_daje_plik_bib(client):
    """``?pobierz=1`` — plik .bib jako załącznik, nazwa ze sluga pracy."""
    baker.make(Uczelnia)
    praca = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Koty", rok=2025)
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    url = reverse("bpp:bibtex_view", args=(ct.model, praca.pk))

    res = client.get(url, {"pobierz": "1"})

    assert res.status_code == 200
    assert res["Content-Type"] == "text/x-bibtex; charset=utf-8"
    assert res["Content-Disposition"].startswith("attachment;")
    praca.refresh_from_db()
    nazwa = praca.slug or f"wydawnictwo_ciagle-{praca.pk}"
    assert f'filename="{nazwa}.bib"' in res["Content-Disposition"]
    assert "Koty" in res.content.decode()


@pytest.mark.django_db
def test_bibtex_pobierz_bez_sluga_nazwa_z_modelu_i_pk(client):
    baker.make(Uczelnia)
    praca = baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Psy", rok=2025)
    Wydawnictwo_Zwarte.objects.filter(pk=praca.pk).update(slug=None)
    ct = ContentType.objects.get_for_model(Wydawnictwo_Zwarte)

    res = client.get(
        reverse("bpp:bibtex_view", args=(ct.model, praca.pk)), {"pobierz": "1"}
    )

    assert res.status_code == 200
    assert (
        f'filename="wydawnictwo_zwarte-{praca.pk}.bib"' in res["Content-Disposition"]
    )
