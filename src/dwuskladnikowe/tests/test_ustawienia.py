import re
import time

import pytest
from django.urls import reverse

from django_bpp.external_auth import OIDC_BACKEND
from dwuskladnikowe import logika

from .conftest import HASLO

pytestmark = pytest.mark.django_db

PANEL = "/bpp/profil/2fa/"


@pytest.fixture
def zalogowany(client, konto):
    client.force_login(konto, backend="django.contrib.auth.backends.ModelBackend")
    return client


@pytest.fixture
def potwierdzony(zalogowany):
    odp = zalogowany.post(PANEL + "potwierdz/", {"password": HASLO})  # ggignore
    assert odp["Location"] == PANEL
    return zalogowany


def test_profil_pokazuje_stan(zalogowany, konto, sekret):
    adres = reverse("bpp:profil-uzytkownika")
    assert "Włącz logowanie dwuskładnikowe" in zalogowany.get(adres).content.decode()
    logika.zapisz_aplikacje(konto, sekret, 0)
    assert "Zmień ustawienia" in zalogowany.get(adres).content.decode()


@pytest.mark.parametrize("sciezka", ["", "aplikacja/", "klucz/", "kody/"])
def test_ustawienia_wymagaja_potwierdzenia(zalogowany, sciezka):
    odp = zalogowany.get(PANEL + sciezka)
    assert odp["Location"].startswith(PANEL + "potwierdz/?next=")


@pytest.mark.parametrize("sciezka", ["aplikacja/usun/", "klucz/1/usun/", "kody/nowe/"])
def test_zmiany_tylko_post_i_po_potwierdzeniu(zalogowany, konto_2fa, sciezka):
    assert zalogowany.get(PANEL + sciezka).status_code == 405
    assert "potwierdz" in zalogowany.post(PANEL + sciezka)["Location"]
    assert logika.stan(konto_2fa).aplikacja


def test_zle_haslo_nie_potwierdza(zalogowany):
    odp = zalogowany.post(PANEL + "potwierdz/", {"password": "zle"})
    assert "Niepoprawne hasło" in odp.content.decode()
    assert zalogowany.get(PANEL).status_code == 302


def test_z_wlaczonym_2fa_haslo_nie_wystarcza(zalogowany, konto_2fa, kod):
    zalogowany.post(PANEL + "potwierdz/", {"password": HASLO})  # ggignore
    assert zalogowany.get(PANEL).status_code == 302
    zalogowany.post(PANEL + "potwierdz/", {"kod": kod()})
    assert zalogowany.get(PANEL).status_code == 200


def test_parowanie_aplikacji_i_kody(potwierdzony, konto):
    html = potwierdzony.get(PANEL + "aplikacja/").content.decode()
    assert 'src="data:image/svg+xml' in html
    sekret = re.search(r"<code>((?:[A-Z2-7]{4} ?){8})</code>", html)[1].replace(" ", "")

    odp = potwierdzony.post(PANEL + "aplikacja/", {"kod": "12"})
    assert sekret == potwierdzony.session["2fa_nowy_sekret"]
    assert not logika.ma_drugi_skladnik(konto)
    assert "Niepoprawny kod" in odp.content.decode()

    kod = logika.kod_totp(sekret, int(time.time()) // 30)
    odp = potwierdzony.post(PANEL + "aplikacja/", {"kod": kod})
    assert odp["Location"] == PANEL + "kody/"
    assert logika.stan(konto).aplikacja.sekret == sekret

    html = potwierdzony.get(PANEL + "kody/").content.decode()
    kody = re.findall(r"<code>([a-z2-9-]{19})</code>", html)
    assert len(kody) == 10
    assert logika.sprawdz_kod(konto, kody[3]) == "zapasowy"
    # Drugi raz się nie pokażą.
    assert potwierdzony.get(PANEL + "kody/")["Location"] == PANEL


def test_odlaczenie_aplikacji(potwierdzony, konto, sekret):
    logika.zapisz_aplikacje(konto, sekret, 0)
    potwierdzony.post(PANEL + "aplikacja/usun/")
    assert not logika.ma_drugi_skladnik(konto)


def test_konto_tylko_z_sso_dostaje_wyjasnienie(client, konto, settings):
    settings.AUTHENTICATION_BACKENDS = [*settings.AUTHENTICATION_BACKENDS, OIDC_BACKEND]
    konto.set_unusable_password()
    konto.save()
    client.force_login(konto, backend="django.contrib.auth.backends.ModelBackend")
    sesja = client.session
    sesja["_auth_user_backend"] = (
        "orcid_integration.backends.OrcidAuthenticationBackend"
    )
    sesja.save()
    html = client.get(PANEL + "potwierdz/").content.decode()
    assert "zewnętrznego dostawcę" in html
    assert 'type="password"' not in html


def test_zaloguj_jako_nie_zmienia_cudzego_2fa(client, konto, admin_user):
    client.force_login(admin_user)
    client.post(reverse("loginas-user-login", args=[konto.pk]))
    assert client.session["_auth_user_id"] == str(konto.pk)
    for sciezka in ("", "aplikacja/", "potwierdz/"):
        assert client.get(PANEL + sciezka)["Location"] == "/bpp/profil/"


def _akcja(client, *konta):
    return client.post(
        "/admin/bpp/bppuser/",
        {"action": "wylacz_2fa", "_selected_action": [k.pk for k in konta]},
        follow=True,
    )


def test_admin_wylacza_2fa_innym_ale_nie_sobie(admin_client, admin_user, konto_2fa):
    logika.zapisz_aplikacje(admin_user, logika.nowy_sekret(), 0)
    odp = _akcja(admin_client, konto_2fa, admin_user)
    assert "Liczba kont: 1" in odp.content.decode()
    assert not logika.ma_drugi_skladnik(konto_2fa)
    assert logika.ma_drugi_skladnik(admin_user)


def test_zarzadzajacy_kontami_nie_rusza_superuzytkownika(
    client, django_user_model, konto_2fa
):
    from django.contrib.auth.models import Permission

    konto_2fa.is_superuser = True
    konto_2fa.save()
    kadry = django_user_model.objects.create_user(username="kadry", is_staff=True)
    kadry.user_permissions.set(
        Permission.objects.filter(codename__in=["change_bppuser", "view_bppuser"])
    )
    client.force_login(kadry)
    _akcja(client, konto_2fa)
    assert logika.ma_drugi_skladnik(konto_2fa)


# --- Pole w formularzu użytkownika ------------------------------------------------


def _formularz(client, user):
    odp = client.get(f"/admin/bpp/bppuser/{user.pk}/change/")
    assert odp.status_code == 200
    return odp


def _zapisz_z_wylaczeniem(client, user):
    """Zapis formularza takiego, jaki dostał użytkownik, plus ``wylacz_2fa``."""
    form = _formularz(client, user).context["adminform"].form
    dane = {k: form.get_initial_for_field(p, k) for k, p in form.fields.items()}
    dane = {k: v for k, v in dane.items() if v is not None and v is not False}
    dane.pop("password", None)
    for k in ("last_login", "date_joined"):
        if k in dane:
            czas = dane.pop(k)
            dane |= {f"{k}_0": f"{czas:%Y-%m-%d}", f"{k}_1": f"{czas:%H:%M:%S}"}
    return client.post(
        f"/admin/bpp/bppuser/{user.pk}/change/", dane | {"wylacz_2fa": "on"}
    )


def test_pole_wylacza_2fa(admin_client, konto_2fa):
    from django.contrib.admin.models import LogEntry

    html = _formularz(admin_client, konto_2fa).content.decode()
    assert 'name="wylacz_2fa"' in html
    odp = _zapisz_z_wylaczeniem(admin_client, konto_2fa)
    assert odp.status_code == 302, odp.context["adminform"].form.errors
    assert not logika.ma_drugi_skladnik(konto_2fa)
    wpis = LogEntry.objects.get(object_id=str(konto_2fa.pk))
    assert "Wyłącz logowanie dwuskładnikowe" in wpis.get_change_message()
    html = _formularz(admin_client, konto_2fa).content.decode()
    assert 'name="wylacz_2fa"' not in html
    assert "wyłączone" in html


def test_zapis_bez_zaznaczenia_nie_rusza_2fa(admin_client, konto_2fa):
    form = _formularz(admin_client, konto_2fa).context["adminform"].form
    assert form.fields["wylacz_2fa"].required is False
    odp = admin_client.post(
        f"/admin/bpp/bppuser/{konto_2fa.pk}/change/",
        {
            "username": "kmicic",
            "is_active": "on",
            "date_joined_0": "2026-01-01",
            "date_joined_1": "10:00:00",
            "zwijaj_dlugie_listy_autorow": konto_2fa.zwijaj_dlugie_listy_autorow,
            "zakladki_w_formularzach": konto_2fa.zakladki_w_formularzach,
        },
    )
    assert odp.status_code == 302, odp.context["adminform"].form.errors
    assert logika.ma_drugi_skladnik(konto_2fa)


def test_wlasne_konto_pokazuje_tylko_stan(admin_client, admin_user):
    logika.zapisz_aplikacje(admin_user, logika.nowy_sekret(), 0)
    html = _formularz(admin_client, admin_user).content.decode()
    assert 'name="wylacz_2fa"' not in html
    assert "włączone" in html
    assert _zapisz_z_wylaczeniem(admin_client, admin_user).status_code == 302
    assert logika.ma_drugi_skladnik(admin_user)


@pytest.mark.parametrize(
    "uprawnienia, superuzytkownik, wolno",
    [
        (["change_bppuser", "view_bppuser"], False, True),
        (["change_bppuser", "view_bppuser"], True, False),
        (["view_bppuser"], False, False),
    ],
)
def test_pole_a_uprawnienia(
    client, django_user_model, konto_2fa, uprawnienia, superuzytkownik, wolno
):
    from django.contrib.auth.models import Permission

    konto_2fa.is_superuser = superuzytkownik
    konto_2fa.save()
    kadry = django_user_model.objects.create_user(username="kadry", is_staff=True)
    kadry.user_permissions.set(Permission.objects.filter(codename__in=uprawnienia))
    client.force_login(kadry)
    html = _formularz(client, konto_2fa).content.decode()
    assert ('name="wylacz_2fa"' in html) is wolno
    _zapisz_z_wylaczeniem(client, konto_2fa)
    assert logika.ma_drugi_skladnik(konto_2fa) is not wolno
