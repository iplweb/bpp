import pytest
from django.core.exceptions import ValidationError
from model_bakery import baker

from osiagniecia_artystyczne.models import (
    Osiagniecie_Artystyczne,
    Osiagniecie_Artystyczne_Link,
    Rodzaj_Osiagniecia,
    StatusOsiagniecia,
)


@pytest.mark.django_db
def test_clean_wymaga_roku(dyscyplina_filmowa, rodzaj_filmowy):
    obj = Osiagniecie_Artystyczne(
        tytul="x", dyscyplina=dyscyplina_filmowa, rodzaj=rodzaj_filmowy
    )
    with pytest.raises(ValidationError) as e:
        obj.clean()
    assert "rok_realizacji" in e.value.message_dict


@pytest.mark.django_db
def test_clean_rodzaj_z_innej_dyscypliny(dyscyplina_filmowa):
    muzyczny = Rodzaj_Osiagniecia.objects.get(kod="R02N1.1")
    obj = Osiagniecie_Artystyczne(
        tytul="x",
        dyscyplina=dyscyplina_filmowa,
        rodzaj=muzyczny,
        rok_upublicznienia=2024,
    )
    with pytest.raises(ValidationError) as e:
        obj.clean()
    assert "rodzaj" in e.value.message_dict


@pytest.mark.django_db
def test_clean_rodzaj_dopisany_w_bpp_pasuje_do_kazdej_dyscypliny(
    dyscyplina_filmowa,
):
    wlasny = Rodzaj_Osiagniecia.objects.create(nazwa="Inne")
    Osiagniecie_Artystyczne(
        tytul="x", dyscyplina=dyscyplina_filmowa, rodzaj=wlasny, rok_realizacji=1
    ).clean()


@pytest.mark.django_db
def test_clean_typ_innego_rodzaju(dyscyplina_filmowa, rodzaj_filmowy):
    obcy_typ = Rodzaj_Osiagniecia.objects.get(kod="R01N1.2").typy.first()
    obj = Osiagniecie_Artystyczne(
        tytul="x",
        dyscyplina=dyscyplina_filmowa,
        rodzaj=rodzaj_filmowy,
        typ=obcy_typ,
        rok_realizacji=2020,
    )
    with pytest.raises(ValidationError) as e:
        obj.clean()
    assert "typ" in e.value.message_dict


@pytest.mark.parametrize(
    "adres,url",
    [
        ("20.500.12128/1234", "https://hdl.handle.net/20.500.12128/1234"),
        (
            "https://erika.uafm.edu.pl/handle/1/2",
            "https://erika.uafm.edu.pl/handle/1/2",
        ),
    ],
)
def test_link_url(adres, url):
    link = Osiagniecie_Artystyczne_Link(adres=adres)
    link.full_clean(exclude=["rekord"])
    assert link.url == url


def test_link_odrzuca_smieci():
    with pytest.raises(ValidationError):
        Osiagniecie_Artystyczne_Link(adres="javascript:alert(1)").full_clean(
            exclude=["rekord"]
        )


@pytest.mark.django_db
def test_queryset_publiczne_i_lata(autor, zrob_osiagniecie):
    widoczne = zrob_osiagniecie(autor, rok_realizacji=2020)
    zrob_osiagniecie(autor, tytul="ukryte", widoczne_publicznie=False)
    zrob_osiagniecie(autor, tytul="zgłoszone", status=StatusOsiagniecia.ZGLOSZONE)
    upublicznione = zrob_osiagniecie(
        autor, tytul="upublicznione", rok_realizacji=2010, rok_upublicznienia=2022
    )
    qs = Osiagniecie_Artystyczne.objects
    assert set(qs.publiczne().autora(autor)) == {widoczne, upublicznione}
    assert set(qs.publiczne().w_latach(2021, 2023)) == {upublicznione}
    inny = baker.make("bpp.Autor")
    assert not qs.publiczne().autora(inny).exists()
