"""Podpowiedzi angielskich słów kluczowych (widok JSON)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Projekt
from bpp.tests.util import any_ciagle

URL = reverse("bpp:slowa-kluczowe-eng-podpowiedzi")


@pytest.fixture
def slowa(standard_data, denorms):
    any_ciagle(slowa_kluczowe_eng=["lung cancer", "heart", "100%_pure"])
    any_ciagle(slowa_kluczowe_eng=["lung cancer", "Cancer therapy"])
    any_ciagle(slowa_kluczowe_eng=["breast cancer", "cancer; sklejone"])
    any_ciagle(slowa_kluczowe_eng=None)
    baker.make(Projekt, slowa_kluczowe_eng=["cancer registry"])
    denorms.flush()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "q,oczekiwane",
    [
        # od początku słowa → częstsze → alfabetycznie
        (
            "cancer",
            ["Cancer therapy", "cancer registry", "lung cancer", "breast cancer"],
        ),
        ("HEART", ["heart"]),
        ("0%_p", ["100%_pure"]),
        ("%%", []),
        ("c", []),
        ("", []),
    ],
)
def test_podpowiedzi(slowa, admin_client, q, oczekiwane):
    wynik = admin_client.get(URL, {"q": q}).json()["slowa"]
    assert sorted(wynik) == sorted(oczekiwane)
    if q == "cancer":
        assert set(wynik[:2]) == {"Cancer therapy", "cancer registry"}
        assert wynik[2:] == ["lung cancer", "breast cancer"]


@pytest.mark.django_db
def test_podpowiedzi_tylko_dla_redakcji(client, normal_django_user):
    assert client.get(URL, {"q": "cancer"}).status_code == 403
    client.force_login(normal_django_user)
    assert client.get(URL, {"q": "cancer"}).status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model",
    [
        "wydawnictwo_ciagle",
        "wydawnictwo_zwarte",
        "patent",
        "praca_doktorska",
        "praca_habilitacyjna",
        "projekt",
    ],
)
def test_formularze_maja_podpowiedzi(admin_client, uczelnia, model):
    html = admin_client.get(reverse(f"admin:bpp_{model}_add")).content.decode()
    assert f'data-podpowiedzi-slow="{URL}"' in html
    assert "admin-podpowiedzi-slow" in html
