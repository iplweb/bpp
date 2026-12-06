"""„Pokaż na stronie” w module redagowania prowadzi na ścieżkę względną
(bieżący host), a nie na domenę z tabeli Sites."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.contrib.sites.models import Site
from django.urls import reverse


@pytest.mark.django_db
def test_pokaz_na_stronie_bez_domeny(admin_client, wydawnictwo_ciagle):
    Site.objects.update(domain="bpp.produkcja.example")
    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)
    url = reverse("admin:view_on_site", args=[ct.pk, wydawnictwo_ciagle.pk])

    res = admin_client.get(url)

    assert res.status_code == 302
    assert res["Location"] == wydawnictwo_ciagle.get_absolute_url()
    assert "produkcja" not in res["Location"]


@pytest.mark.django_db
def test_pokaz_na_stronie_nieistniejacy_obiekt(admin_client, wydawnictwo_ciagle):
    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)
    url = reverse("admin:view_on_site", args=[ct.pk, 999999999])
    assert admin_client.get(url).status_code == 404


@pytest.mark.django_db
def test_pokaz_na_stronie_wymaga_logowania(client, wydawnictwo_ciagle):
    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)
    url = reverse("admin:view_on_site", args=[ct.pk, wydawnictwo_ciagle.pk])
    res = client.get(url)
    assert res.status_code == 302
    assert "login" in res["Location"]
