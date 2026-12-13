"""FD 697: osiągnięcia artystyczne w profilu autora i w raporcie autora."""

import pytest
from django.urls import reverse
from model_bakery import baker

from nowe_raporty.seeding import seed_default_reports
from osiagniecia_artystyczne.models import StatusOsiagniecia


@pytest.mark.django_db
def test_profil_autora_pokazuje_tylko_publiczne_zaakceptowane(
    client, uczelnia, autor, zrob_osiagniecie
):
    o = zrob_osiagniecie(autor, tytul="Widoczny film")
    o.linki.create(adres="https://erika.example/handle/1/2", opis="Zdjęcia w eRIKA")
    zrob_osiagniecie(autor, tytul="Ukryty film", widoczne_publicznie=False)
    zrob_osiagniecie(autor, tytul="Zgłoszony film", status=StatusOsiagniecia.ZGLOSZONE)

    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Osiągnięcia artystyczne" in tresc
    assert "Widoczny film" in tresc
    assert "https://erika.example/handle/1/2" in tresc
    assert "Ukryty film" not in tresc
    assert "Zgłoszony film" not in tresc

    assert client.get(o.get_absolute_url()).status_code == 200


@pytest.mark.django_db
def test_profil_autora_bez_osiagniec_bez_sekcji(client, uczelnia, autor):
    assert (
        "Osiągnięcia artystyczne"
        not in client.get(autor.get_absolute_url()).content.decode()
    )


def _url_raportu(autor, od, do, eksport=""):
    url = reverse(
        "nowe_raporty:raport_generuj", args=("raport-autorow", autor.pk, od, do)
    )
    return url + (f"?_export={eksport}" if eksport else "")


@pytest.mark.django_db
def test_raport_autora(admin_client, uczelnia, autor, zrob_osiagniecie):
    seed_default_reports()
    zrob_osiagniecie(autor, tytul="Film 2025", rok_realizacji=2025)
    zrob_osiagniecie(autor, tytul="Film ukryty", widoczne_publicznie=False)
    zrob_osiagniecie(autor, tytul="Film 2019", rok_realizacji=2019)
    inny = baker.make("bpp.Autor")
    zrob_osiagniecie(inny, tytul="Film innego autora")

    tresc = admin_client.get(_url_raportu(autor, 2025, 2025)).content.decode()
    assert "Film 2025" in tresc
    # Zespół redakcji widzi też osiągnięcia ukryte na stronie autora.
    assert "Film ukryty" in tresc
    assert "Film 2019" not in tresc
    assert "Film innego autora" not in tresc

    res = admin_client.get(_url_raportu(autor, 2025, 2025, "xlsx"))
    assert res.status_code == 200
    res = admin_client.get(_url_raportu(autor, 2025, 2025, "docx"))
    assert res.status_code == 200


@pytest.mark.django_db
def test_raport_autora_ukryte_tylko_dla_uprawnionych(
    client, uczelnia, autor, zrob_osiagniecie, normal_django_user
):
    from django.contrib.auth.models import Group

    from bpp.const import GR_RAPORTY_WYSWIETLANIE

    seed_default_reports()
    zrob_osiagniecie(autor, tytul="Film publiczny")
    zrob_osiagniecie(autor, tytul="Film ukryty", widoczne_publicznie=False)
    normal_django_user.groups.add(
        Group.objects.get_or_create(name=GR_RAPORTY_WYSWIETLANIE)[0]
    )
    client.force_login(normal_django_user)

    tresc = client.get(_url_raportu(autor, 2025, 2025)).content.decode()
    assert "Film publiczny" in tresc
    assert "Film ukryty" not in tresc

    # Sam autor (konto powiązane i potwierdzone) widzi swoje ukryte.
    normal_django_user.autor = autor
    normal_django_user.autor_potwierdzony = True
    normal_django_user.save()
    tresc = client.get(_url_raportu(autor, 2025, 2025)).content.decode()
    assert "Film ukryty" in tresc


@pytest.mark.django_db
def test_cache_publiczny_tylko_dla_zaakceptowanych(autor, zrob_osiagniecie):
    from unittest import mock

    with mock.patch(
        "osiagniecia_artystyczne.sygnaly.uniewaznij_cache_publiczny"
    ) as uniewaznij:
        o = zrob_osiagniecie(autor, status=StatusOsiagniecia.ZGLOSZONE)
        o.charakterystyka = "poprawka pracownika"
        o.save()
        assert not uniewaznij.called

        o.status = StatusOsiagniecia.ZAAKCEPTOWANE
        o.save()
        assert uniewaznij.called

        uniewaznij.reset_mock()
        o.status = StatusOsiagniecia.ZWROCONE
        o.save()
        assert uniewaznij.called
