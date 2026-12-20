"""Testy :mod:`bpp.sentry_config` — inicjalizacja Sentry/GlitchTip."""

import smtplib
from unittest import mock

import pytest
import sentry_sdk
from django.conf import settings as django_settings
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import LoggingIntegration

from bpp import sentry_config
from bpp.sentry_config import (
    ZAMAZANE,
    configure_sentry,
    lista_pol_do_zamazania,
    opcje_sentry,
    polecenie_manage,
    zamaz_parametry_url,
    zbuduj_before_send,
)
from bpp.tests.test_zglaszanie_bledow import AtrapaTransportu
from django_bpp.version import VERSION


def test_bez_dsn_sentry_nie_startuje(settings, monkeypatch):
    settings.SENTRY_DSN = ""
    monkeypatch.setattr(sentry_config, "_initialized", False)
    with mock.patch.object(sentry_sdk, "init") as init:
        assert configure_sentry() is False
    init.assert_not_called()


def test_z_dsn_sentry_startuje_raz(settings, monkeypatch):
    settings.SENTRY_DSN = "https://klucz@glitchtip.invalid/1"
    monkeypatch.setattr(sentry_config, "_initialized", False)
    with mock.patch.object(sentry_sdk, "init") as init:
        assert configure_sentry() is True
        assert configure_sentry() is True
    init.assert_called_once()
    assert init.call_args.kwargs["dsn"] == "https://klucz@glitchtip.invalid/1"


def test_ustawienia_testowe_nie_maja_dsn():
    assert django_settings.SENTRY_DSN == ""


def test_opcje_domyslne(settings):
    settings.SENTRY_DSN = "https://klucz@glitchtip.invalid/1"
    settings.SENTRY_ENVIRONMENT = ""
    settings.SENTRY_TRACES_SAMPLE_RATE = 0.0
    settings.SENTRY_SEND_DEFAULT_PII = False
    settings.ROLLBAR = {**settings.ROLLBAR, "environment": "staging"}

    opcje = opcje_sentry()

    assert opcje["environment"] == "staging"  # jak Rollbar
    assert opcje["release"] == VERSION
    assert opcje["traces_sample_rate"] is None  # śledzenie wyłączone
    # sentry-sdk 3.x: bez PII ani danych użytkownika/IP, ani ciasteczek
    assert opcje["data_collection"]["user_info"] is False
    assert opcje["data_collection"]["cookies"] == {"mode": "off"}
    rodzaje = {type(i) for i in opcje["integrations"]}
    assert rodzaje == {DjangoIntegration, CeleryIntegration, LoggingIntegration}
    # MCP/Starlette itp. łapałyby to, czego mcp_server celowo nie zgłasza.
    assert opcje["auto_enabling_integrations"] is False
    logging_int = next(
        i for i in opcje["integrations"] if isinstance(i, LoggingIntegration)
    )
    # Jak Rollbar: logger.error NIE staje się automatycznie zdarzeniem.
    assert logging_int._event_handler is None
    # „Sentry Logs” omijają before_send (bez czyszczenia danych osobowych).
    assert logging_int._logs_handler is None
    assert logging_int._breadcrumb_handler is not None


def test_opcje_jawne(settings):
    settings.SENTRY_ENVIRONMENT = "glitchtip-test"
    settings.SENTRY_TRACES_SAMPLE_RATE = 0.25
    settings.SENTRY_SEND_DEFAULT_PII = True

    opcje = opcje_sentry()

    assert opcje["environment"] == "glitchtip-test"
    assert opcje["traces_sample_rate"] == 0.25
    assert opcje["data_collection"]["user_info"] is True
    assert opcje["data_collection"]["cookies"]["mode"] == "denylist"


def test_lista_pol_zawiera_nasze_i_code():
    pola = lista_pol_do_zamazania()
    assert "code" in pola
    assert "pbn_token" in pola
    assert "password" in pola
    assert len(pola) == len(set(pola))


def test_zamaz_parametry_url():
    pola = {"code", "token"}
    assert zamaz_parametry_url("code=abc&state=x", pola) == (f"code={ZAMAZANE}&state=x")
    assert (
        zamaz_parametry_url("https://bpp.example/orcid/callback/?code=abc", pola)
        == f"https://bpp.example/orcid/callback/?code={ZAMAZANE}"
    )
    # bez wrażliwych parametrów — bez zmian (także kolejność / kodowanie)
    assert zamaz_parametry_url("a=1&b=%20", pola) == "a=1&b=%20"
    assert zamaz_parametry_url("", pola) == ""
    assert zamaz_parametry_url(None, pola) is None


def _zdarzenie_z_wyjatkiem(exc):
    return {"level": "error", "exception": {}}, {"exc_info": (type(exc), exc, None)}


def test_before_send_ignoruje_jak_rollbar():
    before_send = zbuduj_before_send(
        [(smtplib.SMTPAuthenticationError, "ignored")], set(), "bpp.example"
    )
    zdarzenie, hint = _zdarzenie_z_wyjatkiem(
        smtplib.SMTPAuthenticationError(535, b"zle haslo")
    )
    assert before_send(zdarzenie, hint) is None

    # inna klasa z rodziny SMTPException — przechodzi (jak w Rollbarze)
    zdarzenie, hint = _zdarzenie_z_wyjatkiem(smtplib.SMTPRecipientsRefused({}))
    assert before_send(zdarzenie, hint) is not None


def test_before_send_nadpisuje_poziom():
    before_send = zbuduj_before_send([(KeyError, "critical")], set(), "h")
    zdarzenie, hint = _zdarzenie_z_wyjatkiem(KeyError("x"))
    assert before_send(zdarzenie, hint)["level"] == "fatal"


def test_before_send_tag_hosta_i_zamazanie_requestu():
    before_send = zbuduj_before_send([], {"code"}, "bpp.example")
    zdarzenie = {
        "request": {
            "query_string": "code=tajny&x=1",
            "headers": {"Referer": "https://bpp.example/cb/?code=tajny"},
        }
    }
    wynik = before_send(zdarzenie, {})

    assert wynik["tags"]["DJANGO_BPP_HOSTNAME"] == "bpp.example"
    assert "tajny" not in wynik["request"]["query_string"]
    # Relay normalizuje nagłówki do listy par
    assert "tajny" not in str(wynik["request"]["headers"])


@pytest.mark.parametrize(
    "argv,oczekiwane",
    [
        (["manage.py", "shell", "-c", "print(1)"], "shell"),
        (["/app/src/manage.py", "pbn_wyslij"], "pbn_wyslij"),
        (["django-admin", "migrate"], "migrate"),
        (["manage.py"], None),
        (["manage.py", "--help"], None),
        (["/app/.venv/bin/celery", "-A", "django_bpp.tasks", "worker"], None),
        (["/app/.venv/bin/pytest", "src/bpp"], None),
        ([], None),
    ],
)
def test_polecenie_manage(argv, oczekiwane):
    assert polecenie_manage(argv) == oczekiwane


@pytest.mark.parametrize("polecenie", ["shell", "shell_plus"])
def test_before_send_pomija_manage_shell(monkeypatch, capsys, polecenie):
    """Skrypty w ``manage.py shell`` nie trafiają do GlitchTipa — uruchamiający
    widzi traceback na wyjściu, a każdy taki błąd odpalał alert produkcyjny."""
    monkeypatch.setattr("sys.argv", ["manage.py", polecenie, "-c", "1/0"])
    monkeypatch.delenv("BPP_SENTRY_WYSYLAJ_Z_SHELLA", raising=False)
    before_send = zbuduj_before_send([], set(), "bpp.example")

    zdarzenie, hint = _zdarzenie_z_wyjatkiem(NameError("user"))
    assert before_send(zdarzenie, hint) is None
    # także jawne capture_message (bez wyjątku)
    assert before_send({"message": "komunikat testowy"}, {}) is None

    stderr = capsys.readouterr().err
    assert f"Pominięto zgłoszenie z manage.py {polecenie}" in stderr
    assert "NameError: user" in stderr
    assert "komunikat testowy" in stderr
    assert "BPP_SENTRY_WYSYLAJ_Z_SHELLA=1" in stderr


def test_before_send_z_shella_wysyla_gdy_zmienna(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["manage.py", "shell", "-c", "1/0"])
    monkeypatch.setenv("BPP_SENTRY_WYSYLAJ_Z_SHELLA", "1")
    before_send = zbuduj_before_send([], set(), "bpp.example")

    zdarzenie, hint = _zdarzenie_z_wyjatkiem(KeyError("x"))
    wynik = before_send(zdarzenie, hint)

    assert wynik is not None
    assert wynik["tags"]["polecenie"] == "shell"
    assert "Pominięto" not in capsys.readouterr().err


def test_before_send_tag_polecenia_manage(monkeypatch):
    monkeypatch.setattr("sys.argv", ["manage.py", "pbn_wyslij", "--all"])
    before_send = zbuduj_before_send([], set(), "bpp.example")

    zdarzenie, hint = _zdarzenie_z_wyjatkiem(KeyError("x"))
    wynik = before_send(zdarzenie, hint)

    assert wynik["tags"]["polecenie"] == "pbn_wyslij"
    assert wynik["tags"]["DJANGO_BPP_HOSTNAME"] == "bpp.example"


def test_before_send_bez_tagu_polecenia_poza_manage(monkeypatch):
    monkeypatch.setattr("sys.argv", ["/app/.venv/bin/celery", "worker"])
    before_send = zbuduj_before_send([], set(), "bpp.example")

    wynik = before_send({"message": "x"}, {})

    assert "polecenie" not in wynik["tags"]


def test_filtry_z_ustawien_dzialaja_end_to_end(settings):
    """Pełna ścieżka SDK: before_send z opcji odrzuca wyciszony wyjątek."""
    settings.ROLLBAR = {
        **settings.ROLLBAR,
        "exception_level_filters": [(smtplib.SMTPAuthenticationError, "ignored")],
    }
    opcje = opcje_sentry()
    transport = AtrapaTransportu()
    sentry_sdk.init(
        dsn="https://klucz@glitchtip.invalid/1",
        transport=transport,
        default_integrations=False,
        auto_enabling_integrations=False,
        before_send=opcje["before_send"],
        data_collection=opcje["data_collection"],
    )
    try:
        try:
            raise smtplib.SMTPAuthenticationError(535, b"zle haslo")
        except smtplib.SMTPAuthenticationError as e:
            sentry_sdk.capture_exception(e)

        def oauth(code, haslo_pbn):
            raise ValueError("padło")

        # sklejane, żeby wartość nie pojawiła się w linii kodu ramki
        code = "kod-" + "autoryzacyjny"
        try:
            oauth(code, "x")
        except ValueError as e:
            with sentry_sdk.new_scope() as scope:
                scope.set_extra("pbn_token", "sekret")
                sentry_sdk.capture_exception(e)
    finally:
        sentry_sdk.get_global_scope().set_client(None)

    zdarzenia = [k.get_event() for k in transport.koperty if k.get_event()]
    assert len(zdarzenia) == 1  # SMTPAuthenticationError odrzucony
    (zdarzenie,) = zdarzenia
    assert "sekret" not in str(zdarzenie["extra"])
    assert "kod-autoryzacyjny" not in str(zdarzenie["exception"])


def test_handler_sentry_podpiety_tam_gdzie_rollbar():
    loggery = django_settings.LOGGING["loggers"]
    for nazwa, konfig in loggery.items():
        if "rollbar" in konfig.get("handlers", []):
            assert "sentry" in konfig["handlers"], nazwa
    assert (
        django_settings.LOGGING["handlers"]["sentry"]["class"]
        == "sentry_sdk.integrations.logging.EventHandler"
    )


# --- warstwa 1 po sentry-sdk 3.0 (zastępuje dawny EventScrubber) -----------


def test_zamaz_pola_wrazliwe_dane_post_i_zagniezdzone():
    """Hasło z formularza i zagnieżdżone słowniki: tego ``data_collection``
    z sentry-sdk 3.x sam nie czyści (treść żądania idzie w całości)."""
    zdarzenie = {
        "request": {
            "data": {"login": "jan", "password": "tajne1"},
            "headers": {"Authorization": "Bearer tajne2"},
            "cookies": {"sessionid": "tajne3"},
        },
        "extra": {"kontekst": {"token": "tajne4", "lista": [{"secret": "tajne5"}]}},
        "breadcrumbs": {"values": [{"data": {"passwd": "tajne6"}}]},
        "exception": {
            "values": [
                {
                    "stacktrace": {
                        "frames": [
                            {"vars": {"dane": {"haslo": "x", "api_key": "tajne7"}}}
                        ]
                    }
                }
            ]
        },
    }

    sentry_config.zamaz_pola_wrazliwe(zdarzenie, lista_pol_do_zamazania())

    tekst = str(zdarzenie)
    for i in range(1, 8):
        assert f"tajne{i}" not in tekst
    assert zdarzenie["request"]["data"]["login"] == "jan"


def test_zamaz_pola_formularzy_hasel_i_podpisu_resetu():
    """Pola formularzy zmiany/resetu hasła i podpis z linku resetu hasła."""
    pola_hasel = (
        "old_password",
        "new_password1",
        "new_password2",
        "password1",
        "password2",
    )
    zdarzenie = {
        "request": {
            "data": {pole: f"tajne{i}" for i, pole in enumerate(pola_hasel, start=1)}
        },
        "exception": {
            "values": [
                {
                    "stacktrace": {
                        "frames": [
                            {"vars": {"c": {"uid": "MQ", "signature": "tajne9"}}}
                        ]
                    }
                }
            ]
        },
    }

    sentry_config.zamaz_pola_wrazliwe(zdarzenie, lista_pol_do_zamazania())

    tekst = str(zdarzenie)
    for i in (1, 2, 3, 4, 5, 9):
        assert f"tajne{i}" not in tekst
    # Rollbar dostaje tę samą listę.
    for pole in (*pola_hasel, "signature"):
        assert pole in django_settings.ROLLBAR["scrub_fields"]


def test_zamaz_pola_wrazliwe_ip_tylko_bez_pii():
    def zdarzenie():
        return {
            "user": {"id": 1, "ip_address": "10.1.2.3"},
            "request": {"headers": {"X-Forwarded-For": "10.1.2.3"}},
        }

    bez_pii = sentry_config.zamaz_pola_wrazliwe(zdarzenie(), [], False)
    assert "ip_address" not in bez_pii["user"]
    assert bez_pii["request"]["headers"]["X-Forwarded-For"] == "[Filtered]"

    z_pii = sentry_config.zamaz_pola_wrazliwe(zdarzenie(), [], True)
    assert z_pii["user"]["ip_address"] == "10.1.2.3"


def test_end_to_end_haslo_z_post_i_zmiennej_ramki_nie_wychodzi():
    """Pełna ścieżka SDK 3.x z opcjami z ``opcje_sentry()``."""
    opcje = opcje_sentry()
    transport = AtrapaTransportu()
    sentry_sdk.init(
        dsn="https://klucz@glitchtip.invalid/1",
        transport=transport,
        default_integrations=False,
        auto_enabling_integrations=False,
        before_send=opcje["before_send"],
        data_collection=opcje["data_collection"],
    )

    def logowanie(formularz):
        raise ValueError("padło")

    # sklejane, żeby wartość nie pojawiła się w linii kodu ramki
    haslo = "bardzo-" + "tajne-haslo"
    try:
        try:
            logowanie({"username": "jan", "password": haslo})
        except ValueError as e:
            with sentry_sdk.new_scope() as scope:
                scope.set_context("request", {})
                sentry_sdk.capture_exception(e)
    finally:
        sentry_sdk.get_global_scope().set_client(None)

    (zdarzenie,) = transport.zdarzenia
    assert haslo not in str(zdarzenie)


def test_opcje_sdk_3_przechodza_walidacje_klienta():
    """``sentry_sdk.init`` odrzuca nieznane opcje (np. dawne
    ``send_default_pii``/``event_scrubber``) — pełny zestaw musi przejść."""
    opcje = opcje_sentry()
    opcje["dsn"] = "https://klucz@glitchtip.invalid/1"
    opcje["transport"] = AtrapaTransportu()
    try:
        sentry_sdk.init(**opcje)
        assert sentry_sdk.get_client().is_active()
    finally:
        sentry_sdk.get_global_scope().set_client(None)
