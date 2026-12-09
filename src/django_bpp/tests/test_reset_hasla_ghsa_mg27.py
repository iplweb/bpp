"""GHSA-mg27-f6hp-rvm8: link resetu hasła musi być związany z kontem."""

import importlib
import re

import pytest
from django.apps import apps
from django.contrib.auth.hashers import is_password_usable
from django.core import mail, signing
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from model_bakery import baker

from bpp.models import BppUser
from django_bpp.reset_hasla import parametry_linku

pytestmark = pytest.mark.django_db

HASLO = "wrzos-kaktus-" + "lipa-7"


def _uid(user):
    return urlsafe_base64_encode(force_bytes(user.pk))


def _url(uid, timestamp, signature):
    return reverse("password_reset_confirm", args=(uid, timestamp, signature))


def _konto_z_haslem(email):
    user = baker.make(BppUser, email=email, is_active=True)
    user.set_password(HASLO)
    user.save()
    return user


def _stary_link(user):
    # Stary schemat z django-password-policies (TimestampSigner, bez ``pk``).
    _, ts, sig = signing.TimestampSigner().sign(user.password).split(":")
    return _url(_uid(user), ts, sig)


def test_link_wlasnego_konta_dziala(client):
    user = _konto_z_haslem("a@example.com")

    res = client.get(_url(*parametry_linku(user)), follow=True)

    assert res.status_code == 200
    assert res.context["validlink"]


def test_podmiana_uid_nie_otwiera_konta_z_ta_sama_kolumna_password(client):
    # Atak z advisory: dwa konta z identyczną kolumną ``password``; link
    # z jednego po podmianie ``uid`` nie może otworzyć drugiego.
    napastnik = _konto_z_haslem("napastnik@example.com")
    ofiara = baker.make(
        BppUser,
        email="ofiara@example.com",
        username="ofiara-konto",
        password=napastnik.password,
    )

    _, ts, sig = parametry_linku(napastnik)
    res = client.get(_url(_uid(ofiara), ts, sig))

    assert res.status_code == 200
    assert not res.context["validlink"]
    assert "ofiara-konto" not in res.content.decode()

    # POST też nie ustawia hasła.
    res = client.post(
        _url(_uid(ofiara), ts, sig),
        dict.fromkeys(("new_password1", "new_password2"), HASLO + "x"),
    )
    ofiara.refresh_from_db()
    assert ofiara.password == napastnik.password


def test_stary_podpis_pustego_hasla_nie_otwiera_zadnego_konta(client):
    # Konta sprzed migracji (``password = ""``), jak zakładane przez Microsoft.
    napastnik = baker.make(BppUser, email="n@example.com", password="")
    ofiara = baker.make(BppUser, email="o@example.com", password="")

    for user in (napastnik, ofiara):
        res = client.get(_stary_link(user))
        assert not res.context["validlink"]


def test_stary_podpis_nie_dziala_takze_dla_konta_z_haslem(client):
    user = _konto_z_haslem("stary@example.com")

    res = client.get(_stary_link(user))

    assert not res.context["validlink"]


@pytest.mark.parametrize("haslo", ["", "!nieuzywalne"])
def test_token_dla_konta_bez_hasla_lokalnego_niewazny(client, haslo):
    user = baker.make(BppUser, email="sso@example.com", password=haslo)

    res = client.get(_url(*parametry_linku(user)))

    assert not res.context["validlink"]


def test_token_nieaktywnego_konta_niewazny(client):
    user = _konto_z_haslem("off@example.com")
    url = _url(*parametry_linku(user))
    user.is_active = False
    user.save()

    assert not client.get(url).context["validlink"]


def test_link_jednorazowy_po_zmianie_hasla(client):
    user = _konto_z_haslem("raz@example.com")
    url = _url(*parametry_linku(user))
    user.set_password(HASLO + "-nowe")
    user.save()

    assert not client.get(url).context["validlink"]


def test_niepoprawny_uid_nie_wywala_widoku(client):
    res = client.get(_url("eHl6", "abc", "def"))

    assert res.status_code == 200
    assert not res.context["validlink"]


@pytest.mark.parametrize("haslo", ["", "!nieuzywalne"])
def test_konto_bez_hasla_lokalnego_nie_dostaje_maila(client, haslo):
    baker.make(BppUser, email="sso@example.com", password=haslo, is_active=True)

    res = client.post(reverse("password_reset"), {"email": "sso@example.com"})

    assert res.status_code == 302
    assert len(mail.outbox) == 0


def test_link_z_maila_dziala_tylko_dla_wlasnego_konta(client):
    user = _konto_z_haslem("mail@example.com")
    inne = _konto_z_haslem("inne@example.com")
    inne.password = user.password
    inne.save()

    client.post(reverse("password_reset"), {"email": "mail@example.com"})

    assert len(mail.outbox) == 1
    html = mail.outbox[0].alternatives[0][0]
    uid, ts, sig = re.search(
        r"/password_reset_confirm/([^/]+)/([^/]+)/([^/]+)/", html
    ).groups()
    assert uid == _uid(user)
    assert client.get(_url(uid, ts, sig), follow=True).context["validlink"]
    assert not client.get(_url(_uid(inne), ts, sig)).context["validlink"]


def test_migracja_ustawia_nieuzywalne_hasla():
    migracja = importlib.import_module("bpp.migrations.0558_puste_hasla_nieuzywalne")
    puste = baker.make(BppUser, password="", _quantity=2)
    z_haslem = _konto_z_haslem("zostaje@example.com")
    stare_haslo = z_haslem.password

    migracja.ustaw_nieuzywalne(apps, None)

    for user in puste:
        user.refresh_from_db()
        assert user.password
        assert not is_password_usable(user.password)
    assert puste[0].password != puste[1].password
    z_haslem.refresh_from_db()
    assert z_haslem.password == stare_haslo
