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


def test_host_spoza_allowed_hosts_nie_wysyla_maila(client, settings):
    settings.ALLOWED_HOSTS = ["bpp.uczelnia-a.pl"]
    _konto()

    res = client.post(
        reverse("password_reset"), {"email": EMAIL}, HTTP_HOST="zly.example.net"
    )

    assert res.status_code == 400
    assert mail.outbox == []
