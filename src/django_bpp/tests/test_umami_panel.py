"""Wejście do panelu Umami z logowaniem BPP (``django_bpp.umami_panel``)."""

import pytest
import requests
from django.core.cache import cache
from model_bakery import baker

from django_bpp import umami_panel
from django_bpp.menu import CustomMenu
from django_bpp.settings import auth_server

HASLO = "haslo-" + "umami"
WEJSCIE = "/__external_auth/umami/"
BRAMKA = "/__external_auth/is_superuser/"
TOKEN = BRAMKA + "?umami=token"


class _Umami:
    """Atrapa ``requests.post``: zapamiętuje wywołania, oddaje kolejny token."""

    def __init__(self):
        self.wywolania = []
        self.status = 200
        self.wyjatek = None
        self.z_tokenem = True

    def __call__(self, url, json, timeout):
        self.wywolania.append((url, json))
        if self.wyjatek:
            raise self.wyjatek
        odpowiedz = requests.Response()
        odpowiedz.status_code = self.status
        tresc = f'{{"token": "tok-{len(self.wywolania)}"}}' if self.z_tokenem else "{}"
        odpowiedz._content = tresc.encode()
        return odpowiedz


@pytest.fixture
def umami(settings, monkeypatch):
    # Ten serwis ma własne adresy i minimalne middleware.
    settings.ROOT_URLCONF = auth_server.ROOT_URLCONF
    settings.MIDDLEWARE = auth_server.MIDDLEWARE
    settings.UMAMI_PANEL_URL = "http://umami:3000/umami"
    settings.UMAMI_ADMIN_PASSWORD = HASLO  # ggignore
    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-umami-panel",
        },
    }
    cache.clear()
    atrapa = _Umami()
    monkeypatch.setattr(umami_panel.requests, "post", atrapa)
    yield atrapa
    cache.clear()


@pytest.fixture
def superuzytkownik(client, umami):
    client.force_login(baker.make("bpp.BppUser", is_superuser=True))
    return client


@pytest.mark.django_db
def test_token_tylko_dla_superuzytkownika(client, umami):
    assert client.get(TOKEN).status_code == 401
    client.force_login(baker.make("bpp.BppUser", is_superuser=False, is_staff=True))
    res = client.get(TOKEN)
    assert res.status_code == 403
    assert "X-Umami-Token" not in res
    assert umami.wywolania == []


@pytest.mark.django_db
def test_token_w_naglowku_i_zapamietany(superuzytkownik, umami):
    for _ in range(3):
        res = superuzytkownik.get(TOKEN)
        assert res.status_code == 200
        assert res["X-Umami-Token"] == "tok-1"
        assert b"tok-1" not in res.content
        assert "no-store" in res["Cache-Control"]
    ((url, dane),) = umami.wywolania
    assert url == "http://umami:3000/umami/api/auth/login"
    assert set(dane.values()) == {"admin", HASLO}


@pytest.mark.django_db
def test_zwykla_bramka_nie_pyta_umami(superuzytkownik, umami):
    """Grafana i Dozzle działają także wtedy, gdy Umami leży."""
    umami.wyjatek = requests.ConnectionError("x")
    res = superuzytkownik.get(BRAMKA)
    assert res.status_code == 200
    assert res["X-Umami-Panel"] == "1"
    assert res["X-WEBAUTH-USER"]
    assert "X-Umami-Token" not in res
    assert umami.wywolania == []


@pytest.mark.django_db
def test_odebranie_uprawnien_zamyka_panel_od_razu(client, umami):
    user = baker.make("bpp.BppUser", is_superuser=True)
    client.force_login(user)
    assert client.get(TOKEN).status_code == 200
    user.is_superuser = False
    user.save()
    assert client.get(TOKEN).status_code == 403


@pytest.mark.django_db
def test_wejscie_nie_pokazuje_tokenu_i_nie_ma_skryptu_w_html(superuzytkownik):
    res = superuzytkownik.get(WEJSCIE)
    html = res.content.decode()
    assert res.status_code == 200
    assert "tok-1" not in html
    assert '<script src="/__external_auth/umami/wejscie.js"></script>' in html
    assert html.count("<script") == 1

    js = superuzytkownik.get("/__external_auth/umami/wejscie.js")
    assert js["Content-Type"].startswith("text/javascript")
    assert 'setItem("umami.auth"' in js.content.decode()
    assert '"pl-PL"' in js.content.decode()


@pytest.mark.django_db
def test_wejscie_odnawia_token(superuzytkownik, umami):
    """Po zmianie hasła stary token jest nieważny; panel wraca na wejście."""
    assert superuzytkownik.get(TOKEN)["X-Umami-Token"] == "tok-1"
    superuzytkownik.get(WEJSCIE)
    assert superuzytkownik.get(TOKEN)["X-Umami-Token"] == "tok-2"


@pytest.mark.django_db
def test_wejscie_bez_uprawnien(client, umami):
    res = client.get(WEJSCIE)
    assert res.status_code == 302
    assert res["Location"] == "/__external_auth/login/?next=/umami/login"
    client.force_login(baker.make("bpp.BppUser", is_superuser=False))
    assert client.get(WEJSCIE).status_code == 403
    assert umami.wywolania == []


@pytest.mark.django_db
def test_wylogowanie_w_umami_wraca_do_bpp(superuzytkownik, umami):
    res = superuzytkownik.get(
        WEJSCIE, headers={"referer": "https://bpp.example.pl/umami/logout"}
    )
    assert res.status_code == 302
    assert res["Location"] == "/"
    assert umami.wywolania == []


def _wylacz(umami):
    umami.wyjatek = requests.ConnectionError("x")


def _zle_haslo(umami):
    umami.status = 401


def _blad_serwera(umami):
    umami.status = 500


def _bez_tokenu(umami):
    umami.z_tokenem = False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("popsuj", "powod"),
    [
        (_wylacz, umami_panel.NIE_DZIALA),
        (_blad_serwera, umami_panel.NIE_DZIALA),
        (_zle_haslo, "UMAMI_ADMIN_PASSWORD"),
        (_bez_tokenu, "dwuskładnikowe"),
    ],
)
def test_niedostepne_umami_to_komunikat(superuzytkownik, umami, popsuj, powod):
    popsuj(umami)
    res = superuzytkownik.get(WEJSCIE)
    assert res.status_code == 503
    assert powod in res.content.decode()
    assert HASLO not in res.content.decode()

    # Seria żądań panelu nie zamienia się w serię prób logowania.
    for _ in range(3):
        assert superuzytkownik.get(TOKEN).status_code == 503
    assert len(umami.wywolania) == 1

    umami.wyjatek, umami.status, umami.z_tokenem = None, 200, True
    assert superuzytkownik.get(WEJSCIE).status_code == 200
    assert superuzytkownik.get(TOKEN).status_code == 200


@pytest.mark.django_db
def test_bez_hasla_nie_pyta_umami(superuzytkownik, umami, settings):
    settings.UMAMI_ADMIN_PASSWORD = ""
    assert superuzytkownik.get(WEJSCIE).status_code == 503
    assert umami.wywolania == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("wlaczone", "id_strony", "skrypt", "jest"),
    [
        (True, "3f0c2a52", "/_licznik/s.js", True),
        (False, "3f0c2a52", "/_licznik/s.js", False),
        (True, "", "/_licznik/s.js", False),
        (True, "3f0c2a52", "https://umami.example.pl/skrypt", False),
    ],
)
def test_link_w_menu(settings, rf, wlaczone, id_strony, skrypt, jest):
    settings.UMAMI_ENABLED = wlaczone
    settings.UMAMI_WEBSITE_ID = id_strony
    settings.UMAMI_SCRIPT_URL = skrypt
    request = rf.get("/admin/")
    request.user = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    menu = CustomMenu()
    menu.init_with_context({"request": request})
    administracja = next(m for m in menu.children if str(m.title) == "Administracja")
    assert ("/umami/" in [m.url for m in administracja.children]) is jest
