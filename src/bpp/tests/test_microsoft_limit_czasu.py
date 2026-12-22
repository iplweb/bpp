"""Żądania ``MicrosoftClient`` (discovery, JWKS, token) mają limit czasu."""

import pytest


def _wywolaj(monkeypatch, **kwargs):
    from requests_oauthlib import OAuth2Session

    from microsoft_auth.client import MicrosoftClient

    wywolania = {}

    def falszywy_request(self, method, url, *args, **kw):
        wywolania.update(kw)

    monkeypatch.setattr(OAuth2Session, "request", falszywy_request)
    klient = MicrosoftClient.__new__(MicrosoftClient)
    klient.request("GET", "https://login.example/x", **kwargs)
    return wywolania


@pytest.mark.uruchom_tylko_z_microsoft_auth
@pytest.mark.parametrize("kwargs", [{}, {"timeout": None}])
def test_microsoft_client_domyslny_limit_czasu(monkeypatch, kwargs):
    from bpp.auth.microsoft import LIMIT_CZASU

    assert _wywolaj(monkeypatch, **kwargs)["timeout"] == LIMIT_CZASU


@pytest.mark.uruchom_tylko_z_microsoft_auth
def test_microsoft_client_jawny_limit_zostaje(monkeypatch):
    import bpp.auth.microsoft  # noqa: F401 — instaluje limit

    assert _wywolaj(monkeypatch, timeout=3)["timeout"] == 3
