"""Hasło konta z 2FA nie wystarcza na ŻADNEJ drodze logowania."""

import base64
import time
from unittest.mock import patch

import pytest
from django.test import override_settings
from django.urls import NoReverseMatch, reverse

from dwuskladnikowe import logika, logowanie
from dwuskladnikowe.logowanie import ADRES_DRUGIEGO_KROKU, SESJA_OCZEKUJE

from .conftest import HASLO, LOGIN

pytestmark = pytest.mark.django_db

KROK_ADMINA = "/admin/login/2fa/"


def _formularz_bpp():
    try:
        return reverse("local_login_form")
    except NoReverseMatch:
        return reverse("login_form")


def _podaj_haslo(client, adres=None, **dane):
    return client.post(
        adres or _formularz_bpp(),
        {"username": LOGIN, "password": HASLO, **dane},  # ggignore
    )


def _zalogowany(client):
    return "_auth_user_id" in client.session


def test_bez_2fa_logowanie_jak_dotad(client, konto):
    odp = _podaj_haslo(client, next="/bpp/profil/")
    assert odp["Location"] == "/bpp/profil/"
    assert _zalogowany(client)


def test_formularz_bpp_dwa_kroki(client, konto_2fa, kod):
    odp = _podaj_haslo(client, next="/bpp/profil/")
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    assert not _zalogowany(client)
    assert client.get("/bpp/profil/").status_code == 302

    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": "000000x"})
    assert odp.status_code == 200
    assert not _zalogowany(client)

    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == "/bpp/profil/"
    assert _zalogowany(client)
    assert SESJA_OCZEKUJE not in client.session


def test_obcy_adres_powrotu_odrzucony(client, konto_2fa, kod):
    _podaj_haslo(client, next="https://zly.example.com/")
    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == "/"


@pytest.mark.parametrize(
    "dalej, cel",
    [("/admin/bpp/", "/admin/bpp/"), ("https://zly.example.com/", "/admin/")],
)
def test_logowanie_do_admina(client, konto_2fa, kod, dalej, cel):
    konto_2fa.is_staff = True
    konto_2fa.save()
    odp = _podaj_haslo(client, "/admin/login/", next=dalej)
    assert odp["Location"] == KROK_ADMINA
    assert not _zalogowany(client)
    odp = client.post(KROK_ADMINA, {"kod": "000000"})
    assert "Niepoprawny kod" in odp.content.decode()
    odp = client.post(KROK_ADMINA, {"kod": kod()})
    assert odp["Location"] == cel
    assert _zalogowany(client)


def test_drugi_krok_admina_wyglad_i_powrot(client, konto_2fa):
    konto_2fa.is_staff = True
    konto_2fa.save()
    _podaj_haslo(client, "/admin/login/", next="/admin/bpp/autor/?q=a&p=2")
    odp = client.get(KROK_ADMINA)
    assert "dwuskladnikowe/drugi_krok_admin.html" in [t.name for t in odp.templates]
    powrot = "/admin/login/?next=%2Fadmin%2Fbpp%2Fautor%2F%3Fq%3Da%26p%3D2"
    assert powrot in odp.content.decode()

    # Wygasły pierwszy krok: z powrotem na logowanie do panelu, z tym samym next.
    sesja = client.session
    wpis = sesja[SESJA_OCZEKUJE]
    wpis["czas"] = 0
    sesja[SESJA_OCZEKUJE] = wpis
    sesja.save()
    assert client.get(KROK_ADMINA)["Location"] == powrot


@pytest.mark.django_db
def test_drugi_krok_admina_bez_hasla(client, konto_2fa, kod):
    odp = client.post(KROK_ADMINA, {"kod": kod()})
    assert odp["Location"] == "/admin/login/"
    assert not _zalogowany(client)


def test_admin_bez_uprawnien_nie_dochodzi_do_drugiego_kroku(client, konto_2fa):
    assert _podaj_haslo(client, "/admin/login/").status_code == 200
    assert SESJA_OCZEKUJE not in client.session


@override_settings(ROOT_URLCONF="django_bpp.urls_auth_server")
def test_authserver(client, konto_2fa):
    odp = _podaj_haslo(client, "/__external_auth/login/", next="/grafana/")
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    assert client.session[SESJA_OCZEKUJE]["dalej"] == "/grafana/"
    assert client.get("/__external_auth/is_superuser/").status_code == 401


def test_authserver_ma_aplikacje_w_ustawieniach():
    from django_bpp.settings import auth_server

    assert "dwuskladnikowe" in auth_server.INSTALLED_APPS


def test_orcid(client, konto_2fa, uczelnia):
    sesja = client.session
    sesja["orcid_oauth_state"] = "s"
    sesja["orcid_next"] = "/bpp/profil/"
    sesja.save()
    with (
        patch("orcid_integration.views._get_orcid_client") as klient,
        patch("orcid_integration.views.authenticate", return_value=konto_2fa),
    ):
        klient.return_value[1].fetch_token.return_value = {"orcid": "0000"}
        klient.return_value = (uczelnia, klient.return_value[1])
        odp = client.get(reverse("orcid_integration:callback"), {"state": "s"})
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    assert not _zalogowany(client)


@pytest.mark.parametrize("adres", ["/api/v1/autor/", "/api/v1/raport_slotow_uczelnia/"])
def test_http_basic_w_api(client, konto, sekret, adres):
    dane = base64.b64encode(f"kmicic:{HASLO}".encode()).decode()
    naglowki = {"HTTP_AUTHORIZATION": f"Basic {dane}"}
    przed = client.get(adres, **naglowki)
    logika.zapisz_aplikacje(konto, sekret, 0)
    po = client.get(adres, **naglowki)
    assert przed.status_code != 401
    assert po.status_code in (401, 403)
    assert "dwuskładnikowe" in po.json()["detail"]


def test_drugi_krok_bez_hasla(client, konto_2fa, kod):
    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == _formularz_bpp()
    assert not _zalogowany(client)


@pytest.mark.parametrize("co", ["czas", "haslo", "nieaktywne"])
def test_pierwszy_krok_traci_waznosc(client, konto_2fa, kod, co):
    _podaj_haslo(client)
    if co == "czas":
        sesja = client.session
        sesja[SESJA_OCZEKUJE] |= {
            "czas": time.time() - logowanie.WAZNOSC_PIERWSZEGO_KROKU_S - 1
        }
        sesja.save()
    elif co == "haslo":
        konto_2fa.set_password(HASLO[::-1])  # ggignore
        konto_2fa.save()
    else:
        konto_2fa.is_active = False
        konto_2fa.save()
    client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert not _zalogowany(client)


def test_blokada_po_bledach_widoczna_i_skuteczna(client, konto_2fa, kod):
    _podaj_haslo(client)
    for _ in range(logika.PROB_BEZ_BLOKADY):
        client.post(ADRES_DRUGIEGO_KROKU, {"kod": "1"})
    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert "Zbyt wiele błędnych kodów" in odp.content.decode()
    assert not _zalogowany(client)


def test_drugi_krok_po_angielsku(client, konto_2fa):
    _podaj_haslo(client)
    client.cookies["django_language"] = "en"
    html = client.get(ADRES_DRUGIEGO_KROKU).content.decode()
    assert "Second sign-in step" in html
    assert "Drugi krok logowania" not in html


def test_drugi_krok_otwarty_mimo_przerwy_i_kreatora(settings):
    from django_bpp.middleware import SCIEZKI_POZA_BLOKADA_COUNTDOWN

    assert ADRES_DRUGIEGO_KROKU in SCIEZKI_POZA_BLOKADA_COUNTDOWN
    assert ADRES_DRUGIEGO_KROKU in settings.FIRST_RUN_WIZARD_SKIP_PREFIXES
    assert reverse("logowanie_2fa") == ADRES_DRUGIEGO_KROKU
