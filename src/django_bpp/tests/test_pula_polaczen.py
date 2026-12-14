"""Wyczerpana pula połączeń z bazą → 503 (``django_bpp.pula_polaczen``)."""

import pytest
from django.core.signals import got_request_exception
from django.db.utils import OperationalError
from django.test import Client, RequestFactory
from django.urls import path
from psycopg_pool import PoolTimeout

from bpp.sentry_config import zbuduj_before_send
from django_bpp import urls
from django_bpp.pula_polaczen import (
    PrzeciazonaPulaPolaczenMiddleware,
    czy_wyczerpana_pula_polaczen,
)

URL_PULA = "/__test-pula-wyczerpana__/"
URL_INNY = "/__test-inny-operational-error__/"


def _wyczerpana_pula():
    """``OperationalError`` taki jak z Django przy pustej puli."""
    try:
        try:
            raise PoolTimeout("couldn't get a connection after 10.00 sec")
        except PoolTimeout as exc:
            raise OperationalError(str(exc)) from exc
    except OperationalError as exc:
        return exc


def _widok_pula(request):
    raise _wyczerpana_pula()


def _widok_inny(request):
    raise OperationalError("server closed the connection unexpectedly")


urlpatterns = [
    path(URL_PULA.strip("/") + "/", _widok_pula),
    path(URL_INNY.strip("/") + "/", _widok_inny),
    *urls.urlpatterns,
]


def test_rozpoznaje_pool_timeout_po_przyczynie():
    assert czy_wyczerpana_pula_polaczen(_wyczerpana_pula())
    assert czy_wyczerpana_pula_polaczen(PoolTimeout("x"))


def test_inny_operational_error_to_nie_pula():
    assert not czy_wyczerpana_pula_polaczen(OperationalError("couldn't get"))
    assert not czy_wyczerpana_pula_polaczen(ValueError("x"))
    assert not czy_wyczerpana_pula_polaczen(None)


def test_middleware_pula_daje_503_z_retry_after(settings, caplog):
    settings.DJANGO_BPP_DB_POOL_RETRY_AFTER = 45
    middleware = PrzeciazonaPulaPolaczenMiddleware(lambda r: None)
    request = RequestFactory().get("/bpp/rekord/1/")

    with caplog.at_level("WARNING", logger="django_bpp.pula_polaczen"):
        res = middleware.process_exception(request, _wyczerpana_pula())

    assert res.status_code == 503
    assert res["Retry-After"] == "45"
    assert "no-store" in res["Cache-Control"]
    assert "chwilowo przeciążony" in res.content.decode()
    assert [r.levelname for r in caplog.records] == ["WARNING"]
    assert "/bpp/rekord/1/" in caplog.records[0].getMessage()


def test_middleware_przepuszcza_inny_operational_error():
    middleware = PrzeciazonaPulaPolaczenMiddleware(lambda r: None)
    request = RequestFactory().get("/")
    exc = OperationalError("server closed the connection unexpectedly")
    assert middleware.process_exception(request, exc) is None


@pytest.fixture
def zgloszenia():
    """Sygnał ``got_request_exception``, z którego zgłasza ``DjangoIntegration``
    Sentry (Rollbar bez tokenu w testach jest wyłączony — kolejność wobec niego
    sprawdza ``test_middleware_pod_rollbarem``)."""
    sygnaly = []

    def odbiornik(sender, **kwargs):
        sygnaly.append(kwargs)

    got_request_exception.connect(odbiornik)
    yield sygnaly
    got_request_exception.disconnect(odbiornik)


def test_middleware_pod_rollbarem(settings):
    """``process_exception`` idzie od dołu listy: nasz middleware musi stać pod
    Rollbarem, żeby obsłużyć wyjątek, zanim Rollbar go zgłosi."""
    mw = settings.MIDDLEWARE
    assert mw.index(
        "django_bpp.pula_polaczen.PrzeciazonaPulaPolaczenMiddleware"
    ) > mw.index("bpp.middleware.CustomRollbarNotifierMiddleware")


@pytest.mark.django_db
@pytest.mark.urls(__name__)
def test_pelny_stos_pula_503_bez_zgloszenia(zgloszenia, settings):
    settings.DJANGO_BPP_DB_POOL_RETRY_AFTER = 30
    res = Client(raise_request_exception=False).get(URL_PULA)

    assert res.status_code == 503
    assert res["Retry-After"] == "30"
    assert zgloszenia == []


@pytest.mark.django_db
@pytest.mark.urls(__name__)
def test_pelny_stos_inny_operational_error_500_i_zgloszenie(zgloszenia):
    res = Client(raise_request_exception=False).get(URL_INNY)

    assert res.status_code == 500
    assert len(zgloszenia) == 1


def _hint(exc):
    return {"exc_info": (type(exc), exc, None)}


def test_before_send_odrzuca_wyczerpana_pule():
    before_send = zbuduj_before_send([], set(), "bpp.example")
    assert before_send({"level": "error"}, _hint(_wyczerpana_pula())) is None


def test_before_send_przepuszcza_inny_operational_error():
    before_send = zbuduj_before_send([], set(), "bpp.example")
    exc = OperationalError("server closed the connection unexpectedly")
    assert before_send({"level": "error"}, _hint(exc)) is not None


@pytest.mark.django_db
def test_pula_wyczerpana_w_middleware_przed_widokiem_daje_503(settings, mocker):
    """``SiteResolutionMiddleware`` pyta bazę przed widokiem — tam
    ``process_exception`` nie działa; 503 daje ``handler500``."""
    settings.DJANGO_BPP_DB_POOL_RETRY_AFTER = 30
    mocker.patch(
        "bpp.middleware.SiteResolutionMiddleware.process_request",
        side_effect=_wyczerpana_pula(),
    )
    res = Client(raise_request_exception=False).get("/")

    assert res.status_code == 503
    assert res["Retry-After"] == "30"


@pytest.mark.django_db
def test_inny_blad_w_middleware_daje_500(mocker):
    mocker.patch(
        "bpp.middleware.SiteResolutionMiddleware.process_request",
        side_effect=OperationalError("server closed the connection unexpectedly"),
    )
    res = Client(raise_request_exception=False).get("/")

    assert res.status_code == 500


def test_zglos_przeciazenie_raz_na_okres(mocker, rf):
    from django.core.cache.backends.locmem import LocMemCache

    from django_bpp import pula_polaczen

    # Domyślny cache w testach niczego nie pamięta — potrzebny prawdziwy.
    mocker.patch.object(
        pula_polaczen, "cache", LocMemCache("test-pula", {"TIMEOUT": 60})
    )
    capture = mocker.patch("django_bpp.pula_polaczen.sentry_sdk.capture_message")
    for _ in range(3):
        pula_polaczen.zglos_przeciazenie(rf.get("/"), _wyczerpana_pula())

    assert capture.call_count == 1
    assert capture.call_args.kwargs["level"] == "warning"
