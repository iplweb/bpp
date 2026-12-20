import re

import pytest
from model_bakery import baker
from oauth2_provider.models import get_application_model

# Checkbox „allow” (nie każdy checkbox — panel ułatwień dostępu na pasku menu
# ma własne).
RE_CHECKBOX_ALLOW = re.compile(
    rb'<input[^>]*type="checkbox"[^>]*name="allow"|'
    rb'<input[^>]*name="allow"[^>]*type="checkbox"'
)


@pytest.mark.django_db
def test_ekran_zgody_pokazuje_readonly(client, django_user_model):
    # base.html + context-processory BPP wolą mieć Uczelnia (D7).
    baker.make("bpp.Uczelnia")
    Application = get_application_model()
    user = baker.make(django_user_model)
    app = Application.objects.create(
        user=user,
        client_type=Application.CLIENT_PUBLIC,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris="https://claude.ai/cb",
        name="Claude",
    )
    client.force_login(user)
    resp = client.get(
        "/o/authorize/",
        {
            "response_type": "code",
            "client_id": app.client_id,
            "redirect_uri": "https://claude.ai/cb",
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            "scope": "read",
        },
    )
    assert resp.status_code == 200
    assert b"ODCZYT" in resp.content
    assert b"Claude" in resp.content
    # Pola ukryte formularza AllowForm (parametry OAuth) muszą trafić do POST.
    assert b'type="hidden"' in resp.content
    assert b'name="redirect_uri"' in resp.content
    # Checkbox "allow" (BooleanField) nie ma być widoczny — zgodę niosą
    # przyciski submit name="allow", a nieopisany checkbox to osierocone pole.
    assert not RE_CHECKBOX_ALLOW.search(resp.content)


@pytest.mark.django_db
def test_ekran_zgody_bez_widocznego_checkboxa(client, django_user_model):
    # base.html + context-processory BPP wolą mieć Uczelnia (D7).
    baker.make("bpp.Uczelnia")
    Application = get_application_model()
    user = baker.make(django_user_model)
    app = Application.objects.create(
        user=user,
        client_type=Application.CLIENT_PUBLIC,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris="https://claude.ai/cb",
        name="Claude",
    )
    client.force_login(user)
    resp = client.get(
        "/o/authorize/",
        {
            "response_type": "code",
            "client_id": app.client_id,
            "redirect_uri": "https://claude.ai/cb",
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            "scope": "read",
        },
    )
    assert resp.status_code == 200
    # Wszystkie ukryte parametry OAuth muszą przetrwać (potrzebne do POST-a).
    for hidden_name in (
        "redirect_uri",
        "scope",
        "client_id",
        "state",
        "response_type",
        "code_challenge",
        "code_challenge_method",
    ):
        assert f'name="{hidden_name}"'.encode() in resp.content
    # Widoczny, nieopisany checkbox "allow" ma zniknąć — zgodę niosą
    # przyciski submit name="allow".
    assert not RE_CHECKBOX_ALLOW.search(resp.content)


@pytest.mark.django_db
def test_ekran_zgody_mowi_o_zapisie_gdy_prosi_o_write(client, django_user_model):
    baker.make("bpp.Uczelnia")
    Application = get_application_model()
    user = baker.make(django_user_model)
    app = Application.objects.create(
        user=user,
        client_type=Application.CLIENT_PUBLIC,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris="https://claude.ai/cb",
        name="Claude",
    )
    client.force_login(user)
    resp = client.get(
        "/o/authorize/",
        {
            "response_type": "code",
            "client_id": app.client_id,
            "redirect_uri": "https://claude.ai/cb",
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            "scope": "read write",
        },
    )
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert "ODCZYT i ZAPIS" in tresc
    assert "Zezwól na odczyt i zapis" in tresc


def _aplikacja_i_parametry(django_user_model, scope):
    baker.make("bpp.Uczelnia")
    Application = get_application_model()
    user = baker.make(django_user_model)
    app = Application.objects.create(
        user=user,
        client_type=Application.CLIENT_PUBLIC,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris="https://claude.ai/cb",
        name="Claude",
    )
    parametry = {
        "response_type": "code",
        "client_id": app.client_id,
        "redirect_uri": "https://claude.ai/cb",
        "code_challenge": "x" * 43,
        "code_challenge_method": "S256",
        "scope": scope,
        "state": "abc",
    }
    return user, parametry


@pytest.mark.django_db
def test_ekran_zgody_tylko_odczyt_mowi_ze_nic_nie_zmieni(client, django_user_model):
    user, parametry = _aplikacja_i_parametry(django_user_model, "read")
    client.force_login(user)
    tresc = client.get("/o/authorize/", parametry).content.decode()
    assert "TYLKO DO ODCZYTU" in tresc
    assert "Nie będzie mogła niczego dodać, zmienić ani usunąć." in tresc
    assert "Zezwól tylko na odczyt" in tresc
    assert user.username in tresc
    assert "rozumiem_ryzyko_ai" not in tresc


@pytest.mark.django_db
def test_ekran_zgody_zapis_ostrzega_o_bledach_ai(client, django_user_model):
    user, parametry = _aplikacja_i_parametry(django_user_model, "read write")
    client.force_login(user)
    tresc = client.get("/o/authorize/", parametry).content.decode()
    assert "Asystenci AI popełniają błędy." in tresc
    assert 'name="rozumiem_ryzyko_ai"' in tresc
    # zwykły użytkownik bez grupy „wprowadzanie danych”
    assert "nie ma uprawnień redaktora" in tresc


@pytest.mark.django_db
def test_zgoda_na_zapis_bez_potwierdzenia_nie_wydaje_kodu(client, django_user_model):
    user, parametry = _aplikacja_i_parametry(django_user_model, "read write")
    client.force_login(user)
    resp = client.post("/o/authorize/", {**parametry, "allow": "Authorize"})
    assert resp.status_code == 302
    assert resp["Location"].startswith("/o/authorize/?")
    assert "brak_potwierdzenia=1" in resp["Location"]
    assert "code=" not in resp["Location"]

    tresc = client.get(resp["Location"]).content.decode()
    assert "zaznacz potwierdzenie" in tresc


@pytest.mark.django_db
def test_zgoda_na_zapis_z_potwierdzeniem_wydaje_kod(client, django_user_model):
    user, parametry = _aplikacja_i_parametry(django_user_model, "read write")
    client.force_login(user)
    resp = client.post(
        "/o/authorize/",
        {**parametry, "allow": "Authorize", "rozumiem_ryzyko_ai": "1"},
    )
    assert resp.status_code == 302
    assert resp["Location"].startswith("https://claude.ai/cb?")
    assert "code=" in resp["Location"]


@pytest.mark.django_db
def test_zgoda_na_odczyt_nie_wymaga_potwierdzenia(client, django_user_model):
    user, parametry = _aplikacja_i_parametry(django_user_model, "read")
    client.force_login(user)
    resp = client.post("/o/authorize/", {**parametry, "allow": "Authorize"})
    assert resp.status_code == 302
    assert resp["Location"].startswith("https://claude.ai/cb?")
    assert "code=" in resp["Location"]


@pytest.mark.django_db
def test_odmowa_zapisu_bez_potwierdzenia_wraca_do_klienta(client, django_user_model):
    user, parametry = _aplikacja_i_parametry(django_user_model, "read write")
    client.force_login(user)
    resp = client.post("/o/authorize/", {**parametry, "allow": ""})
    assert resp.status_code == 302
    assert resp["Location"].startswith("https://claude.ai/cb?")
    assert "error=access_denied" in resp["Location"]
