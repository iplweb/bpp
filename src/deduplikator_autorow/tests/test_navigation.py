"""Nawigacja po głównych autorach w ``duplicate_authors_view``.

Widok nie trzyma historii w sesji — o tym, którego autora pokazać, decyduje
wyłącznie parametr ``skip_count``.
"""

import pytest
from django.urls import reverse

URL = "deduplikator_autorow:duplicate_authors"


@pytest.mark.django_db
@pytest.mark.parametrize("skip_count", [0, 1])
def test_skip_count_navigation(auth_client, dwoch_glownych_autorow, skip_count):
    """``skip_count`` określa, ilu głównych autorów pominąć."""
    response = auth_client.get(reverse(URL), {"skip_count": skip_count})

    assert response.status_code == 200
    assert response.context["skip_count"] == skip_count
    assert response.context["glowny_autor"] == dwoch_glownych_autorow[skip_count]


@pytest.mark.django_db
def test_stara_historia_nawigacji_w_sesji_jest_ignorowana(
    auth_client, dwoch_glownych_autorow
):
    """Pozostałość po dawnej nawigacji sesyjnej nie wpływa na widok."""
    session = auth_client.session
    session["navigation_history"] = [123]
    session.save()

    response = auth_client.get(reverse(URL))

    assert response.status_code == 200
    assert response.context["has_previous_authors"] is False
    assert response.context["glowny_autor"] == dwoch_glownych_autorow[0]
