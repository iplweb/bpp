from orcid_integration.client import OrcidClient


def test_get_authorization_url_sandbox():
    client = OrcidClient(
        client_id="APP-TEST",
        client_secret="secret",
        base_url="https://sandbox.orcid.org",
        redirect_uri="https://example.com/orcid/callback/",
    )
    url, state = client.get_authorization_url()

    assert "sandbox.orcid.org/oauth/authorize" in url
    assert "APP-TEST" in url
    assert state


def test_get_authorization_url_production():
    client = OrcidClient(
        client_id="APP-PROD",
        client_secret="secret",
        base_url="https://orcid.org",
        redirect_uri="https://example.com/orcid/callback/",
    )
    url, state = client.get_authorization_url()

    assert "orcid.org/oauth/authorize" in url
    assert "sandbox" not in url


def test_get_authorization_url_contains_scope():
    client = OrcidClient(
        client_id="APP-TEST",
        client_secret="secret",
        base_url="https://sandbox.orcid.org",
        redirect_uri="https://example.com/orcid/callback/",
    )
    url, _state = client.get_authorization_url()

    assert "%2Fauthenticate" in url or "/authenticate" in url


def test_fetch_token_z_limitem_czasu(monkeypatch):
    """Wymiana kodu na token ma limit czasu — callback jest dla anonima."""
    from requests_oauthlib import OAuth2Session

    from orcid_integration.client import LIMIT_CZASU, OrcidClient

    wywolania = {}

    def falszywy_fetch_token(self, token_url, **kwargs):
        wywolania.update(kwargs)
        return {"orcid": "0000-0000-0000-0000"}

    monkeypatch.setattr(OAuth2Session, "fetch_token", falszywy_fetch_token)
    klient = OrcidClient("id", "sekret", "https://orcid.org", "https://bpp/cb")
    klient.fetch_token("https://bpp/cb?code=x&state=y")
    assert wywolania["timeout"] == LIMIT_CZASU
