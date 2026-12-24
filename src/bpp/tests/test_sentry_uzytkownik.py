"""Kto wywołał błąd — użytkownik w zgłoszeniach do Sentry/GlitchTipa.

GlitchTip BPP-58 (import pracowników, bpp-test.umlub.pl): zdarzenie z workera
nie mówiło, komu się wysypało — operatora dało się odczytać tylko ze
zmiennych ramki. Teraz zdarzenie niesie ``user`` (id + login, bez e-maila).
"""

import types

import pytest
import sentry_sdk
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from model_bakery import baker

from bpp.middleware import UzytkownikMonitoringuMiddleware
from bpp.sentry_config import opcje_sentry
from bpp.tests.test_zglaszanie_bledow import AtrapaTransportu
from bpp.zglaszanie_bledow import capture_exception, ustaw_uzytkownika
from django_bpp.celery_tasks import (
    ZADANIE_LIVEOPS,
    ustaw_uzytkownika_operacji_liveops,
)
from import_pracownikow.models import ImportPracownikow


@pytest.fixture
def transport():
    """Sentry z opcjami BPP (czyszczenie danych osobowych) i atrapą."""
    opcje = opcje_sentry()
    atrapa = AtrapaTransportu()
    sentry_sdk.init(
        dsn="https://klucz@glitchtip.invalid/1",
        transport=atrapa,
        default_integrations=False,
        auto_enabling_integrations=False,
        before_send=opcje["before_send"],
        data_collection=opcje["data_collection"],
    )
    yield atrapa
    sentry_sdk.get_global_scope().set_client(None)


def _zglos():
    try:
        raise ValueError("padło")
    except ValueError:
        capture_exception()


@pytest.mark.django_db
def test_zgloszenie_ma_id_i_login_bez_emaila(transport):
    user = baker.make("bpp.BppUser", username="EM", email="ewa" + "@example.com")
    with sentry_sdk.isolation_scope():
        ustaw_uzytkownika(user)
        _zglos()

    (zdarzenie,) = transport.zdarzenia
    assert zdarzenie["user"] == {"id": str(user.pk), "username": "EM"}


def test_anonim_nie_ustawia_uzytkownika(transport):
    with sentry_sdk.isolation_scope():
        ustaw_uzytkownika(AnonymousUser())
        ustaw_uzytkownika(None)
        _zglos()

    (zdarzenie,) = transport.zdarzenia
    assert "username" not in (zdarzenie.get("user") or {})


@pytest.mark.django_db
def test_middleware_ustawia_zalogowanego(transport):
    user = baker.make("bpp.BppUser", username="EM")
    request = RequestFactory().get("/")
    request.user = user

    def widok(request):
        _zglos()

    with sentry_sdk.isolation_scope():
        UzytkownikMonitoringuMiddleware(widok)(request)

    (zdarzenie,) = transport.zdarzenia
    assert zdarzenie["user"]["username"] == "EM"


@pytest.mark.django_db
def test_operacja_liveops_zglasza_wlasciciela(transport):
    user = baker.make("bpp.BppUser", username="EM")
    operacja = baker.make(ImportPracownikow, owner=user)
    zadanie = types.SimpleNamespace(name=ZADANIE_LIVEOPS)

    with sentry_sdk.isolation_scope():
        ustaw_uzytkownika_operacji_liveops(
            sender=zadanie,
            args=("import_pracownikow", "ImportPracownikow", str(operacja.pk)),
        )
        _zglos()

    (zdarzenie,) = transport.zdarzenia
    assert zdarzenie["user"] == {"id": str(user.pk), "username": "EM"}


@pytest.mark.django_db
def test_inne_zadania_celery_nie_sa_ruszane(transport):
    zadanie = types.SimpleNamespace(name="bpp.tasks.cos_innego")
    with sentry_sdk.isolation_scope():
        ustaw_uzytkownika_operacji_liveops(sender=zadanie, args=("a", "b", "c"))
        _zglos()

    (zdarzenie,) = transport.zdarzenia
    assert "username" not in (zdarzenie.get("user") or {})


@pytest.mark.django_db
def test_bez_sentry_nie_zostawia_uzytkownika_w_scope():
    user = baker.make("bpp.BppUser", username="EM")
    with sentry_sdk.isolation_scope() as scope:
        ustaw_uzytkownika(user)
        assert scope._user is None


@pytest.mark.django_db
def test_login_emailowy_nie_trafia_do_zgloszenia(transport, monkeypatch):
    """Login w postaci e-maila (logowanie Microsoft) nie wychodzi nawet przy
    niedziałającym Relayu — zostaje samo ``id``."""
    from bpp import sentry_config

    monkeypatch.setattr(sentry_config, "pii_strip_event", None)
    email = "ewa" + "@example.com"
    user = baker.make("bpp.BppUser", username=email, email=email)
    with sentry_sdk.isolation_scope():
        ustaw_uzytkownika(user)
        _zglos()

    (zdarzenie,) = transport.zdarzenia
    assert zdarzenie["user"] == {"id": str(user.pk)}
    assert email not in str(zdarzenie)
