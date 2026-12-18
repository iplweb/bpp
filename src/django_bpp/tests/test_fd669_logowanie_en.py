"""FD#669: strony logowania, wylogowania i haseł w wersji angielskiej."""

import pytest
from django.apps import apps
from django.core import mail
from django.urls import NoReverseMatch, reverse
from model_bakery import baker

from bpp.models import BppUser
from django_bpp.external_auth import OIDC_BACKEND

pytestmark = pytest.mark.django_db

HASLO = "wrzos-kaktus-" + "lipa-7"
EMAIL = "ktos@example.com"


def _konto():
    user = baker.make(BppUser, email=EMAIL, is_active=True)
    user.set_password(HASLO)
    user.save()
    return user


def _formularz_logowania():
    # Przy logowaniu instytucjonalnym (Microsoft, OIDC) ``login_form``
    # przekierowuje do dostawcy, a formularz BPP jest pod ``local_login_form``.
    try:
        return reverse("local_login_form")
    except NoReverseMatch:
        return reverse("login_form")


def _en(client):
    client.cookies["django_language"] = "en"
    return client


def test_zalogowany_na_stronie_logowania_po_angielsku(client, test_user):
    client.force_login(test_user)

    html = _en(client).get(_formularz_logowania()).content.decode()

    assert "Already logged in" in html
    assert "Konto zalogowane do systemu" not in html
    assert "your account may not have permission" in html


def test_zalogowany_na_stronie_logowania_po_polsku_bez_zmian(client, test_user):
    client.force_login(test_user)

    html = client.get(_formularz_logowania()).content.decode()

    assert "Konto zalogowane do systemu" in html
    assert "Jesteś już zalogowany/a." in html


@pytest.mark.skipif(
    apps.is_installed("microsoft_auth"),
    reason="przy logowaniu Microsoft formularz celowo nie ma linku resetu hasła",
)
def test_link_przypomnienia_hasla_po_angielsku(client):
    html = _en(client).get(_formularz_logowania()).content.decode()

    assert "Forgot your password?" in html
    assert "Zapomniałem" not in html


def _wylogowano(rf, jezyk):
    from django.contrib.auth.models import AnonymousUser
    from django.template.loader import render_to_string
    from django.utils import translation

    request = rf.get("/")
    request.user = AnonymousUser()
    with translation.override(jezyk):
        return render_to_string("registration/logged_out.html", request=request)


def test_strona_wylogowania_po_angielsku(rf):
    html = _wylogowano(rf, "en")

    assert "You have been logged out. Thank you!" in html
    assert "Wylogowano" not in html


def test_strona_wylogowania_po_polsku(rf):
    assert "Wylogowano pomyślnie. Dziękujemy!" in _wylogowano(rf, "pl")


def test_zmiana_hasla_u_dostawcy_po_angielsku(client, test_user, settings):
    settings.OIDC_ACCOUNT_CONSOLE_URL = "https://kc.example/realms/u/account"
    client.force_login(test_user, backend=OIDC_BACKEND)

    html = _en(client).get(reverse("password_change")).content.decode()

    assert "Your account is linked to an external provider" in html
    assert "university login system (Keycloak)" in html
    assert "Manage your university login system (Keycloak) account" in html
    assert "Twoje konto" not in html


def test_zbyt_wiele_resetow_po_angielsku(client, monkeypatch):
    from django_bpp.views import RateLimitedPasswordResetFormView

    monkeypatch.setattr(RateLimitedPasswordResetFormView, "RATELIMIT_MAX", 0)

    response = _en(client).post(reverse("password_reset"), {"email": EMAIL})

    assert response.status_code == 429
    assert "Too many password reset requests" in response.content.decode()


def test_mail_resetu_w_jezyku_strony_i_z_linkiem_w_tekscie(client):
    _konto()

    _en(client).post(reverse("password_reset"), {"email": EMAIL})

    wiadomosc = mail.outbox[-1]
    assert "Please go to the following page" in wiadomosc.body
    assert "/password_reset_confirm/" in wiadomosc.body
    assert "Reset hasła" not in wiadomosc.body


def test_mail_resetu_po_polsku_bez_zmian(client):
    _konto()

    client.post(reverse("password_reset"), {"email": EMAIL})

    wiadomosc = mail.outbox[-1]
    assert "Otrzymujesz tę wiadomość" in wiadomosc.body
    assert "/password_reset_confirm/" in wiadomosc.body


def test_mail_resetu_z_workera_w_jezyku_strony():
    """W workerze Celery aktywny jest język domyślny — język jedzie w kontekście."""
    from django.utils import translation

    from django_bpp.reset_hasla import wyslij_mail_resetu_w_workerze

    user = _konto()
    szablony = {
        "subject_template_name": "registration/password_reset_subject.txt",
        "email_template_name": "registration/password_reset_email.txt",
        "email_html_template_name": "registration/password_reset_email.html",
    }
    kontekst = {
        "domain": "bpp.example.com",
        "site_name": "BPP",
        "protocol": "https",
        "jezyk": "en",
    }

    with translation.override("pl"):
        wyslij_mail_resetu_w_workerze(
            user.pk, None, kontekst, szablony, "bpp@example.com"
        )

    assert "Please go to the following page" in mail.outbox[-1].body
