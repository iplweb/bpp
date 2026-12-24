"""Strona „Brak uprawnień” (403)."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_403_niezalogowany_ma_przycisk_logowania(client):
    adres = reverse("bpp:zapytanie_introspect", args=["rekord"])
    res = client.get(adres)
    assert res.status_code == 403
    oczekiwany = f'href="{reverse("login_form")}?next={adres}" class="button"'
    assert oczekiwany in res.content.decode()


@pytest.mark.django_db
def test_403_zalogowany_nie_ma_przycisku_logowania(client, normal_django_user):
    client.force_login(normal_django_user)
    res = client.get(reverse("bpp:zapytanie_introspect", args=["rekord"]))
    assert res.status_code == 403
    assert reverse("login_form") + "?next=" not in res.content.decode()
