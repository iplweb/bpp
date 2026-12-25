"""Metadane SEO listy lat i strony roku (``bpp.views.browse.lata``)."""

import pytest
from denorm import denorms
from django.urls import reverse

from bpp.tests.test_views.seo_pomoc import Seo
from bpp.tests.util import any_ciagle
from bpp.views.browse import RokView


@pytest.fixture
def uczelnia_testowa(uczelnia):
    uczelnia.nazwa = 'Uczelnia "Test" & Synowie'
    uczelnia.nazwa_wyswietlana_na_stronie = ""
    uczelnia.save()
    return uczelnia


def _rok(rok):
    return reverse("bpp:browse_rok", args=(rok,))


@pytest.mark.django_db
def test_lata(client, uczelnia_testowa):
    any_ciagle(rok=2020)
    any_ciagle(rok=2020)
    any_ciagle(rok=2021)
    adres = f"http://testserver{reverse('bpp:browse_lata')}"

    seo = Seo(client.get(reverse("bpp:browse_lata") + "?utm_source=x"))

    assert seo.kanoniczny == seo.meta["og:url"] == adres
    assert seo.tytul.startswith("Przeglądaj publikacje według roku - ")
    assert seo.meta["description"] == (
        "Przeglądaj publikacje naukowe według roku wydania: 3 publikacje. "
        'Uczelnia "Test" & Synowie'
    )
    kolekcja = seo.wezel("CollectionPage")
    assert kolekcja["url"] == adres
    assert "numberOfItems" not in kolekcja
    lista = kolekcja["mainEntity"]
    assert lista["@type"] == "ItemList"
    assert lista["numberOfItems"] == 2  # dwa lata
    assert lista["itemListElement"] == [
        {
            "@type": "ListItem",
            "position": n,
            "name": str(rok),
            "url": f"http://testserver{_rok(rok)}",
        }
        for n, rok in enumerate((2021, 2020), start=1)
    ]
    assert seo.okruszki[1:] == [("Przeglądaj wg roku", adres)]


@pytest.mark.django_db
def test_lata_pusta_baza(client, uczelnia_testowa):
    lista = Seo(client.get(reverse("bpp:browse_lata"))).wezel("CollectionPage")
    assert lista["mainEntity"] == {"@type": "ItemList", "numberOfItems": 0}


@pytest.mark.django_db
def test_rok(client, uczelnia_testowa):
    praca = any_ciagle(rok=2020, tytul_oryginalny='O <i>"p"</i> &lt; 5 &amp; H2O')
    denorms.flush()
    praca.refresh_from_db()
    adres = f"http://testserver{_rok(2020)}"

    seo = Seo(client.get(_rok(2020) + "?page=1&sort=</script>"))

    assert seo.kanoniczny == seo.meta["og:url"] == adres
    assert seo.tytul.startswith("Publikacje z roku 2020 - ")
    assert seo.meta["og:title"] == "Publikacje z roku 2020"
    assert seo.meta["description"] == (
        "Lista publikacji naukowych z roku 2020: 1 publikacja. "
        'Uczelnia "Test" & Synowie'
    )
    assert seo.wezel("CollectionPage")["mainEntity"] == {
        "@type": "ItemList",
        "numberOfItems": 1,
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": 'O "p" < 5 & H2O',
                "url": f"http://testserver{praca.get_absolute_url()}",
            }
        ],
    }
    assert seo.okruszki[1:] == [
        ("Przeglądaj wg roku", f"http://testserver{reverse('bpp:browse_lata')}"),
        ("Rok 2020", adres),
    ]


@pytest.mark.django_db
def test_rok_kolejna_strona(client, uczelnia_testowa, monkeypatch):
    monkeypatch.setattr(RokView, "paginate_by", 2)
    for _ in range(3):
        any_ciagle(rok=2020)
    adres = f"http://testserver{_rok(2020)}?page=2"

    for parametry in ("?page=2", "?x=1&page=2", "?page=last"):
        seo = Seo(client.get(_rok(2020) + parametry))
        assert seo.kanoniczny == seo.meta["og:url"] == adres

    assert seo.tytul.startswith("Publikacje z roku 2020 (strona 2 z 2) - ")
    assert seo.meta["description"].startswith(
        "Lista publikacji naukowych z roku 2020 (strona 2 z 2): 3 publikacje."
    )
    lista = seo.wezel("CollectionPage")["mainEntity"]
    assert lista["numberOfItems"] == 3
    assert [e["position"] for e in lista["itemListElement"]] == [3]
    # Okruszek roku prowadzi do pierwszej strony listy.
    assert seo.okruszki[-1] == ("Rok 2020", f"http://testserver{_rok(2020)}")
