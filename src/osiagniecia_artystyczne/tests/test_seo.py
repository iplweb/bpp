"""Metadane SEO strony osiągnięcia artystycznego."""

import pytest

from bpp.tests.test_views.seo_pomoc import Seo
from osiagniecia_artystyczne.models import StatusOsiagniecia


@pytest.mark.django_db
def test_publiczne_osiagniecie(client, uczelnia, autor, polska, zrob_osiagniecie):
    obj = zrob_osiagniecie(
        autor,
        tytul='Film "Kraków" & <okolice>',
        charakterystyka="Dokument\no mieście & ludziach.",
        kraj_realizacji=polska,
        rok_upublicznienia=2026,
        nazwa_wydawcy="Studio & Co",
    )
    obj.nagrody.create(nazwa_konkursu="Grand Prix", rok=2026)
    autor.refresh_from_db()

    res = client.get(obj.get_absolute_url() + "?utm_source=x")
    seo = Seo(res)

    adres = f"http://testserver{obj.get_absolute_url()}"
    tytul = 'Film "Kraków" & <okolice>'
    assert seo.kanoniczny == seo.meta["og:url"] == adres
    assert seo.tytul.startswith(f"{tytul} - ")
    assert seo.meta["og:title"] == tytul
    assert seo.meta["description"] == "Anna Wajda, 2026. Dokument o mieście & ludziach."
    assert "robots" not in seo.meta
    assert seo.okruszki[1:] == [("Osiągnięcie artystyczne", adres)]
    url_autora = f"http://testserver{autor.get_absolute_url()}"
    assert seo.wezel("CreativeWork") == {
        "@type": "CreativeWork",
        "@id": adres,
        "url": adres,
        "name": tytul,
        "description": "Dokument o mieście & ludziach.",
        "genre": "sztuki filmowe i teatralne",
        "creator": [
            {
                "@type": "Person",
                "@id": f"{url_autora}#osoba",
                "url": url_autora,
                "name": "Anna Wajda",
            }
        ],
        "dateCreated": "2025",
        "datePublished": "2026",
        "locationCreated": {"@type": "Country", "name": "Polska"},
        "publisher": {"@type": "Organization", "name": "Studio & Co"},
        "award": ["Grand Prix (2026)"],
    }


@pytest.mark.django_db
def test_osiagniecie_z_minimum_danych(client, uczelnia, autor, zrob_osiagniecie):
    obj = zrob_osiagniecie(autor)

    seo = Seo(client.get(obj.get_absolute_url()))

    wezel = seo.wezel("CreativeWork")
    assert not {"publisher", "award", "locationCreated", "datePublished"} & set(wezel)
    assert seo.meta["description"].startswith("Anna Wajda, 2025. ")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "pola",
    [{"status": StatusOsiagniecia.ZGLOSZONE}, {"widoczne_publicznie": False}],
)
def test_niepubliczne_osiagniecie(
    client, admin_client, uczelnia, autor, zrob_osiagniecie, pola
):
    obj = zrob_osiagniecie(autor, **pola)

    assert client.get(obj.get_absolute_url()).status_code == 404

    seo = Seo(admin_client.get(obj.get_absolute_url()))
    assert seo.meta["robots"] == "noindex"
    assert seo.wezly == []
    assert seo.kanoniczny is None
    assert seo.tytul.startswith("Film o Krakowie - ")
