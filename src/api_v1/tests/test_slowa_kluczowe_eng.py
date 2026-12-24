"""Angielskie słowa kluczowe w ``/api/v1/`` obok polskich."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
@pytest.mark.parametrize(
    "fikstura",
    [
        "wydawnictwo_ciagle",
        "wydawnictwo_zwarte",
        "patent",
        "doktorat",
        "habilitacja",
    ],
)
@pytest.mark.parametrize(
    "w_bazie,w_api",
    [(["lung cancer", "2,4-D"], ["lung cancer", "2,4-D"]), ([], []), (None, [])],
)
def test_api_zwraca_angielskie_slowa(
    api_client, uczelnia, request, fikstura, w_bazie, w_api
):
    rekord = request.getfixturevalue(fikstura)
    rekord.slowa_kluczowe_eng = w_bazie
    rekord.save()
    rekord.slowa_kluczowe.add("rak")

    nazwa = rekord._meta.model_name
    dane = api_client.get(reverse(f"api_v1:{nazwa}-detail", args=(rekord.pk,))).json()

    assert dane["slowa_kluczowe_eng"] == w_api
    assert dane["slowa_kluczowe"] == ["rak"]
