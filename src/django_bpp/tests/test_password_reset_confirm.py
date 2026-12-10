import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import BppUser
from django_bpp.reset_hasla import parametry_linku

pytestmark = pytest.mark.django_db


def _reset_url(user):
    # Ten sam link, który wysyła BppPasswordResetForm.save().
    return reverse("password_reset_confirm", args=parametry_linku(user))


def test_password_reset_confirm_has_password_manager_hints(client):
    # Bitwarden (and other password managers) only offer a generated password
    # when the new-password fields carry autocomplete hints.
    user = baker.make(BppUser)
    user.set_password("wrzos-kaktus-lipa-7")  # pragma: allowlist secret
    user.save()

    response = client.get(_reset_url(user), follow=True)

    html = response.content.decode()
    assert response.status_code == 200
    assert response.context["validlink"]
    assert html.count('autocomplete="new-password"') == 2
    assert 'autocomplete="username"' in html
    assert f'value="{user.get_username()}"' in html
