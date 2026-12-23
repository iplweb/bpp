"""Administrator wymaga 2FA: konto bez niego po haśle trafia do ustawień."""

import base64
import re
import time

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.test import RequestFactory
from django.urls import reverse

from django_bpp.external_auth import MICROSOFT_BACKEND, ORCID_BACKEND
from dwuskladnikowe import logika
from dwuskladnikowe.logowanie import ADRES_DRUGIEGO_KROKU
from dwuskladnikowe.models import Wymog2FA

from .conftest import HASLO, LOGIN
from .test_logowanie import _podaj_haslo

pytestmark = pytest.mark.django_db

PANEL = "/bpp/profil/2fa/"
PROFIL = "/bpp/profil/"
USTAWIENIE = "/admin/dwuskladnikowe/wymog2fa/"
HTML = {"HTTP_ACCEPT": "text/html"}


@pytest.fixture
def konto_z_wymogiem(konto):
    konto.wymagaj_2fa = True
    konto.save()
    return konto


@pytest.mark.parametrize(
    "kogo, zwykly, zespol, superuzytkownik",
    [
        ("nikt", False, False, False),
        ("superuzytkownicy", False, False, True),
        ("zespol", False, True, True),
        ("wszyscy", True, True, True),
    ],
)
def test_kogo_dotyczy(konto, kogo, zwykly, zespol, superuzytkownik):
    assert not logika.wymagane_2fa(konto)  # bez żadnego ustawienia
    Wymog2FA(kogo=kogo).save()
    assert logika.wymagane_2fa(konto) is zwykly
    konto.is_staff = True
    assert logika.wymagane_2fa(konto) is zespol
    konto.is_staff, konto.is_superuser = False, True
    assert logika.wymagane_2fa(konto) is superuzytkownik


def test_cala_sciezka(client, konto_z_wymogiem):
    _podaj_haslo(client, next=PROFIL)
    odp = client.get(PROFIL + "?a=1", **HTML)
    assert odp["Location"] == PANEL
    # Hasło podano przed chwilą — strona ustawień nie pyta o nie znowu.
    odp = client.get(PANEL)
    assert odp.status_code == 200
    assert "Administrator BPP wymaga" in odp.content.decode()

    html = client.get(PANEL + "aplikacja/").content.decode()
    sekret = re.search(r"<code>((?:[A-Z2-7]{4} ?){8})</code>", html)[1].replace(" ", "")
    kod = logika.kod_totp(sekret, int(time.time()) // 30)
    odp = client.post(PANEL + "aplikacja/", {"kod": kod})
    assert odp["Location"] == PANEL + "kody/"
    # Po zapisaniu kodów wraca tam, dokąd szedł.
    assert f'href="{PROFIL}?a=1"' in client.get(PANEL + "kody/").content.decode()
    assert client.get(PROFIL, **HTML).status_code == 200

    # Usunięcie jedynego składnika przywraca wymóg od razu.
    client.post(PANEL + "aplikacja/usun/")
    assert client.get(PROFIL, **HTML)["Location"] == PANEL


def test_wymog_dla_calej_instalacji_w_adminie(client, konto):
    konto.is_staff = True
    konto.save()
    Wymog2FA(kogo="zespol").save()
    odp = _podaj_haslo(client, "/admin/login/", next="/admin/")
    assert odp["Location"] == "/admin/"
    assert client.get("/admin/", **HTML)["Location"] == PANEL
    assert client.get(PANEL).status_code == 200


def test_bledne_haslo_w_adminie_nie_potwierdza_tozsamosci(client, konto_z_wymogiem):
    client.force_login(konto_z_wymogiem)
    client.post("/admin/login/", {"username": LOGIN, "password": "zle"})  # ggignore
    assert client.get(PANEL)["Location"].startswith(PANEL + "potwierdz/")


def test_zdjecie_wymogu_dziala_w_trwajacej_sesji(client, konto_z_wymogiem):
    _podaj_haslo(client)
    assert client.get(PROFIL)["Location"] == PANEL
    konto_z_wymogiem.wymagaj_2fa = False
    konto_z_wymogiem.save()
    assert client.get(PROFIL).status_code == 200


def test_zadania_inne_niz_strona(client, konto_z_wymogiem):
    _podaj_haslo(client)
    assert client.post(PROFIL)["Location"] == PANEL
    assert client.get("/api/v1/autor/")["Location"] == PANEL
    odp = client.get(PROFIL, HTTP_HX_REQUEST="true")
    assert (odp.status_code, odp["HX-Redirect"]) == (200, PANEL)


def test_mozna_sie_wylogowac_i_zmienic_jezyk(client, konto_z_wymogiem):
    _podaj_haslo(client)
    odp = client.post(reverse("set_language"), {"language": "en", "next": PANEL})
    assert odp.status_code == 302
    assert "requires two-factor" in client.get(PANEL).content.decode()
    client.post(reverse("logout"))
    assert "_auth_user_id" not in client.session


def test_konto_z_2fa_loguje_sie_jak_dotad(client, konto_2fa, kod):
    Wymog2FA(kogo="wszyscy").save()
    _podaj_haslo(client, next=PROFIL)
    odp = client.post(ADRES_DRUGIEGO_KROKU, {"kod": kod()})
    assert odp["Location"] == PROFIL
    assert client.get(PROFIL).status_code == 200


@pytest.mark.parametrize(
    "backend, haslo, wymagane",
    [
        (MICROSOFT_BACKEND, True, False),
        (ORCID_BACKEND, True, True),
        # Bez hasła BPP nie dałoby się potwierdzić zmiany ustawień.
        (ORCID_BACKEND, False, False),
    ],
)
def test_logowanie_zewnetrzne(client, konto_z_wymogiem, backend, haslo, wymagane):
    from django.contrib.auth import login

    from dwuskladnikowe.logowanie import SESJA_WYMOG

    if not haslo:
        konto_z_wymogiem.set_unusable_password()
        konto_z_wymogiem.save()
    request = RequestFactory().get("/")
    request.session = client.session
    login(request, konto_z_wymogiem, backend=backend)
    assert (SESJA_WYMOG in request.session) is wymagane


def test_zaloguj_jako_nie_jest_zatrzymywane(admin_client, konto_z_wymogiem):
    admin_client.post(reverse("loginas-user-login", args=[konto_z_wymogiem.pk]))
    assert admin_client.session["_auth_user_id"] == str(konto_z_wymogiem.pk)
    assert admin_client.get(PROFIL).status_code == 200


def test_http_basic_odrzucone(client, konto_z_wymogiem):
    dane = base64.b64encode(f"{LOGIN}:{HASLO}".encode()).decode()
    odp = client.get("/api/v1/autor/", HTTP_AUTHORIZATION=f"Basic {dane}")
    assert odp.status_code in (401, 403)
    assert "Administrator wymaga" in odp.json()["detail"]


def test_narzedzia_administracyjne(client, konto_z_wymogiem):
    """Authserver: bramka odmawia, a strona odmowy prowadzi do ustawień."""
    from django.contrib.sessions.middleware import SessionMiddleware

    from django_bpp import umami_panel
    from django_bpp.views import brak_uprawnien

    konto_z_wymogiem.is_superuser = True
    konto_z_wymogiem.save()
    _podaj_haslo(client)

    def zapytaj(widok):
        request = RequestFactory().get("/")
        request.COOKIES = {k: v.value for k, v in client.cookies.items()}
        SessionMiddleware(lambda r: None).process_request(request)
        request.user = konto_z_wymogiem
        return widok(request)

    assert zapytaj(umami_panel.bramka).status_code == 403
    assert zapytaj(brak_uprawnien)["Location"] == PANEL
    assert zapytaj(umami_panel.wejscie)["Location"] == PANEL
    logika.zapisz_aplikacje(konto_z_wymogiem, logika.nowy_sekret(), 0)
    assert zapytaj(umami_panel.bramka).status_code == 200


# --- Panel administracyjny -----------------------------------------------------


def test_ustawienie_instalacji(admin_client):
    odp = admin_client.get(USTAWIENIE, follow=True)
    assert odp.redirect_chain[-1][0] == USTAWIENIE + "1/change/"
    assert "wszystkich użytkowników" in odp.content.decode()
    admin_client.post(USTAWIENIE + "1/change/", {"kogo": "superuzytkownicy"})
    assert Wymog2FA.objects.get().kogo == "superuzytkownicy"


def test_ustawienie_instalacji_tylko_dla_superuzytkownika(client, konto):
    konto.is_staff = True
    konto.save()
    konto.user_permissions.set(
        Permission.objects.filter(content_type__app_label="dwuskladnikowe")
    )
    client.force_login(konto)
    for sciezka in ("", "1/change/"):
        assert client.get(USTAWIENIE + sciezka).status_code in (302, 403)
    client.post(USTAWIENIE + "1/change/", {"kogo": "wszyscy"})
    assert not Wymog2FA.objects.exists()


def _akcja(client, akcja, *konta):
    return client.post(
        "/admin/bpp/bppuser/",
        {"action": akcja, "_selected_action": [k.pk for k in konta]},
        follow=True,
    )


def test_akcje_na_liscie_kont(admin_client, konto):
    odp = _akcja(admin_client, "wymagaj_2fa", konto)
    assert "Liczba zmienionych kont: 1" in odp.content.decode()
    konto.refresh_from_db()
    assert konto.wymagaj_2fa
    assert LogEntry.objects.filter(object_id=str(konto.pk)).count() == 1
    assert 'name="wymagaj_2fa"' in (
        admin_client.get(f"/admin/bpp/bppuser/{konto.pk}/change/").content.decode()
    )
    _akcja(admin_client, "nie_wymagaj_2fa", konto)
    konto.refresh_from_db()
    assert not konto.wymagaj_2fa


def test_zarzadzajacy_kontami_nie_rusza_superuzytkownika(
    client, konto, django_user_model
):
    konto.is_superuser = konto.wymagaj_2fa = True
    konto.save()
    kadry = django_user_model.objects.create_user(username="kadry", is_staff=True)
    kadry.user_permissions.set(
        Permission.objects.filter(codename__in=["change_bppuser", "view_bppuser"])
    )
    client.force_login(kadry)
    _akcja(client, "nie_wymagaj_2fa", konto)
    konto.refresh_from_db()
    assert konto.wymagaj_2fa
