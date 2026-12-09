"""Reset hasła: domena linku, jednorazowość, token poza kolejką i logami."""

import re

import pytest
from django.contrib.sites.models import Site
from django.core import mail
from django.urls import reverse
from model_bakery import baker

from bpp.models import BppUser

pytestmark = pytest.mark.django_db

HASLO = "wrzos-kaktus-" + "lipa-7"
EMAIL = "ktos@example.com"


def _konto():
    user = baker.make(BppUser, email=EMAIL, is_active=True)
    user.set_password(HASLO)
    user.save()
    return user


def _link_z_maila():
    html = mail.outbox[-1].alternatives[0][0]
    return re.search(r"(https?://\S+/password_reset_confirm/\S+/)", html).group(1)


# --- domena linku w mailu --------------------------------------------------


def test_link_wskazuje_domene_uczelni_z_zadania(client, settings):
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl", "bpp.uczelnia-b.pl"]
    Site.objects.update_or_create(
        pk=settings.SITE_ID, defaults={"domain": "bpp.uczelnia-a.pl"}
    )
    Site.objects.create(domain="bpp.uczelnia-b.pl", name="Uczelnia B")
    _konto()

    client.post(
        reverse("password_reset"), {"email": EMAIL}, HTTP_HOST="bpp.uczelnia-b.pl"
    )

    assert _link_z_maila().startswith("http://bpp.uczelnia-b.pl/")


def test_link_z_hosta_z_listy_nazw_instalacji(client, settings):
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl", "bpp.uczelnia-c.pl"]
    settings.DJANGO_BPP_HOSTNAMES = ["bpp.uczelnia-a.pl", "bpp.uczelnia-c.pl"]
    Site.objects.update_or_create(
        pk=settings.SITE_ID, defaults={"domain": "bpp.uczelnia-a.pl"}
    )
    _konto()

    client.post(
        reverse("password_reset"), {"email": EMAIL}, HTTP_HOST="bpp.uczelnia-c.pl"
    )

    assert _link_z_maila().startswith("http://bpp.uczelnia-c.pl/")


def test_link_nie_wskazuje_nazwy_wewnetrznej(client, settings):
    # ``appserver`` jest w ALLOWED_HOSTS (ruch wewnętrzny), ale nie jest
    # publiczną nazwą instalacji — link idzie na domenę Site.
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl", "appserver"]
    settings.DJANGO_BPP_HOSTNAMES = ["bpp.uczelnia-a.pl"]
    Site.objects.update_or_create(
        pk=settings.SITE_ID, defaults={"domain": "bpp.uczelnia-a.pl"}
    )
    _konto()

    client.post(reverse("password_reset"), {"email": EMAIL}, HTTP_HOST="appserver")

    assert _link_z_maila().startswith("http://bpp.uczelnia-a.pl/")


def test_link_bez_portu_spoza_konfiguracji(client, settings):
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl"]
    settings.DJANGO_BPP_HOSTNAMES = ["bpp.uczelnia-a.pl"]
    Site.objects.update_or_create(
        pk=settings.SITE_ID, defaults={"domain": "bpp.uczelnia-a.pl"}
    )
    _konto()

    client.post(
        reverse("password_reset"), {"email": EMAIL}, HTTP_HOST="bpp.uczelnia-a.pl:8443"
    )

    assert _link_z_maila().startswith("http://bpp.uczelnia-a.pl/")


@pytest.mark.parametrize("gdzie", ["site", "hostnames"])
def test_link_z_portem_skonfigurowanym(client, settings, gdzie):
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl"]
    domena = "bpp.uczelnia-a.pl:8443"
    if gdzie == "site":
        settings.DJANGO_BPP_HOSTNAMES = []
        Site.objects.update_or_create(pk=settings.SITE_ID, defaults={"domain": domena})
    else:
        settings.DJANGO_BPP_HOSTNAMES = [domena]
        Site.objects.update_or_create(
            pk=settings.SITE_ID, defaults={"domain": "bpp.uczelnia-a.pl"}
        )
    _konto()

    client.post(reverse("password_reset"), {"email": EMAIL}, HTTP_HOST=domena)

    assert _link_z_maila().startswith(f"http://{domena}/")


def test_host_spoza_allowed_hosts_nie_wysyla_maila(client, settings):
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl"]
    _konto()

    res = client.post(
        reverse("password_reset"), {"email": EMAIL}, HTTP_HOST="zly.example.net"
    )

    assert res.status_code == 400
    assert mail.outbox == []


# --- jednorazowość linku (zmiana hasła atomowa) ----------------------------


def test_rownolegle_uzycie_linku_zmienia_haslo_tylko_raz(client, monkeypatch):
    """Drugie żądanie z tym samym linkiem sprawdziło token przed zapisem
    pierwszego — po zablokowaniu wiersza musi zobaczyć link jako zużyty."""
    from django.contrib.auth.hashers import make_password
    from password_policies.views import LoggedOutMixin

    from django_bpp.reset_hasla import parametry_linku

    user = _konto()
    url = reverse("password_reset_confirm", args=parametry_linku(user))
    haslo_pierwszego = make_password("pierwsze-" + "zadanie-1")

    oryginal = LoggedOutMixin.dispatch

    def pierwsze_zadanie_konczy_sie_teraz(self, request, *args, **kwargs):
        # Token tego żądania już sprawdzono; „równoległe” żądanie z tym samym
        # linkiem właśnie zapisało nowe hasło.
        BppUser.objects.filter(pk=user.pk).update(password=haslo_pierwszego)
        return oryginal(self, request, *args, **kwargs)

    monkeypatch.setattr(LoggedOutMixin, "dispatch", pierwsze_zadanie_konczy_sie_teraz)

    nowe = "drugie-" + "zadanie-2-dlugie"
    res = client.post(url, {"new_password1": nowe, "new_password2": nowe})

    user.refresh_from_db()
    assert user.password == haslo_pierwszego
    assert res.status_code == 200
    assert not res.context["validlink"]


def test_post_z_waznym_linkiem_zmienia_haslo(client):
    from django_bpp.reset_hasla import parametry_linku

    user = _konto()
    url = reverse("password_reset_confirm", args=parametry_linku(user))
    nowe = "zupelnie-" + "nowe-haslo-9"

    res = client.post(url, {"new_password1": nowe, "new_password2": nowe})

    assert res.status_code == 302
    user.refresh_from_db()
    assert user.check_password(nowe)
    # Ten sam link drugi raz już nie działa.
    res = client.post(url, {"new_password1": HASLO, "new_password2": HASLO})
    assert not res.context["validlink"]


# --- token poza kolejką Celery i poza adresem formularza --------------------


def test_token_nie_trafia_do_argumentow_zadan_celery(client, settings):
    """Na produkcji poczta idzie przez ``djcelery_email``, który serializuje
    treść maila do argumentów zadania (broker, Flower, ponowienia)."""
    from unittest import mock

    from celery.app.task import Task

    settings.EMAIL_BACKEND = "djcelery_email.backends.CeleryEmailBackend"
    settings.CELERY_EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    _konto()

    oryginal = Task.apply_async
    argumenty = []

    def zapisz(self, args=None, kwargs=None, **opcje):
        argumenty.append(repr((self.name, args, kwargs)))
        return oryginal(self, args, kwargs, **opcje)

    with mock.patch.object(Task, "apply_async", zapisz):
        client.post(reverse("password_reset"), {"email": EMAIL})

    assert len(mail.outbox) == 1
    sciezka = _link_z_maila().split("://", 1)[1].split("/", 1)[1]
    _, uid, timestamp, signature, _ = sciezka.rsplit("/", 4)
    assert argumenty
    for repr_zadania in argumenty:
        assert signature not in repr_zadania
        assert "password_reset_confirm" not in repr_zadania


def test_wejscie_z_linku_przenosi_token_do_sesji(client):
    from django_bpp.reset_hasla import parametry_linku

    user = _konto()
    uid, timestamp, signature = parametry_linku(user)

    res = client.get(
        reverse("password_reset_confirm", args=(uid, timestamp, signature))
    )

    assert res.status_code == 302
    assert signature not in res["Location"]
    assert res["Location"] == reverse("password_reset_confirm_ustaw", args=(uid,))

    res = client.get(res["Location"])
    assert res.status_code == 200
    assert res.context["validlink"]
    assert signature not in res.content.decode()

    nowe = "zupelnie-" + "nowe-haslo-9"
    adres = reverse("password_reset_confirm_ustaw", args=(uid,))
    res = client.post(adres, {"new_password1": nowe, "new_password2": nowe})
    assert res.status_code == 302
    user.refresh_from_db()
    assert user.check_password(nowe)

    # Po zmianie hasła token znika z sesji — drugi raz formularza nie ma.
    res = client.get(adres)
    assert not res.context["validlink"]


def test_wejscie_z_linku_zmienia_klucz_sesji(client):
    from django.conf import settings
    from django.test import Client

    from django_bpp.reset_hasla import parametry_linku

    user = _konto()
    uid, timestamp, signature = parametry_linku(user)
    sesja = client.session
    sesja["cokolwiek"] = 1
    sesja.save()
    stary_klucz = sesja.session_key

    client.get(reverse("password_reset_confirm", args=(uid, timestamp, signature)))

    adres = reverse("password_reset_confirm_ustaw", args=(uid,))
    assert client.cookies[settings.SESSION_COOKIE_NAME].value != stary_klucz
    assert client.get(adres).context["validlink"]

    # Przeglądarka ze starym identyfikatorem sesji nie dostaje formularza.
    inny = Client()
    inny.cookies[settings.SESSION_COOKIE_NAME] = stary_klucz
    assert not inny.get(adres).context["validlink"]


def test_adres_bez_tokenu_bez_sesji_nie_otwiera_konta(client):
    user = _konto()
    from django_bpp.reset_hasla import parametry_linku

    uid, _, _ = parametry_linku(user)
    res = client.get(reverse("password_reset_confirm_ustaw", args=(uid,)))

    assert res.status_code == 200
    assert not res.context["validlink"]


def test_token_z_sesji_nie_otwiera_innego_konta(client):
    from django_bpp.reset_hasla import parametry_linku

    napastnik = _konto()
    ofiara = baker.make(BppUser, email="ofiara@example.com", is_active=True)
    ofiara.set_password(HASLO)
    ofiara.save()

    client.get(reverse("password_reset_confirm", args=parametry_linku(napastnik)))
    uid_ofiary, _, _ = parametry_linku(ofiara)
    res = client.get(reverse("password_reset_confirm_ustaw", args=(uid_ofiary,)))

    assert not res.context["validlink"]


def test_polaczenie_bez_kolejki_omija_celery_i_zachowuje_serwer_uczelni(settings):
    from bpp import poczta
    from bpp.models import Uczelnia

    settings.EMAIL_BACKEND = poczta.KOLEJKA_POCZTY
    settings.CELERY_EMAIL_BACKEND = "bpp.poczta.SMTPUczelniBackend"
    settings.POCZTA_UCZELNI = {
        "UAFM": {"POLACZENIE": {"host": "smtp.example.edu.pl", "port": 25}}
    }
    uafm = baker.make(Uczelnia, skrot="UAFM")

    polaczenie = poczta.polaczenie_bez_kolejki(uafm)

    assert isinstance(polaczenie, poczta.SMTPUczelniBackend)
    assert polaczenie.host == "smtp.example.edu.pl"
