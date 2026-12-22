"""Kreator z włączonym cacheops — jak na produkcji.

``settings/test.py`` wyłącza cacheops (zdejmuje go z INSTALLED_APPS), więc
zwykłe testy kreatora nie widzą nieświeżych odczytów ``Uczelnia`` z Redisa.
Włączenie cacheops w procesie pytest-a monkey-patchowałoby QuerySet globalnie,
dlatego scenariusz biegnie w osobnym procesie, na bazie i Redisie testu,
z regułami ``CACHEOPS`` z ``settings/production.py``.
"""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from django.db import connection

SRC = Path(__file__).resolve().parents[1]

SCENARIUSZ = """
import os
import sys

from django_bpp.settings import test as ustawienia
from django_bpp.settings.production import CACHEOPS

prefiks, sciezka = sys.argv[1:]
ustawienia.INSTALLED_APPS = [*ustawienia.INSTALLED_APPS, "cacheops"]
ustawienia.CACHEOPS_ENABLED = True
ustawienia.CACHEOPS = CACHEOPS
ustawienia.CACHEOPS_DEFAULTS = {"timeout": 60}
# Własne klucze — Redis jest wspólny dla workerów xdist.
ustawienia.CACHEOPS_PREFIX = lambda query: prefiks
mw = list(ustawienia.MIDDLEWARE)
mw.insert(
    mw.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1,
    "bpp_setup_wizard.middleware.BppFirstRunWizardMiddleware",
)
ustawienia.MIDDLEWARE = mw

import django

django.setup()

from django.contrib.auth import get_user_model
from django.contrib.sites.models import Site
from django.test import Client
from django.test.utils import setup_test_environment
from django.urls import reverse
from first_run_wizard.models import FirstRunWizardState

from bpp.models import Uczelnia
from bpp_setup_wizard.models import KreatorDanychDemo

setup_test_environment()

# Czysta instalacja. Transakcyjny flush poprzedniego testu mógł zmieść Site.
Uczelnia.objects.all().delete()
get_user_model().objects.all().delete()
KreatorDanychDemo.objects.all().delete()
Site.objects.get_or_create(
    pk=ustawienia.SITE_ID, defaults={"domain": "testserver", "name": "test"}
)
FirstRunWizardState.load()
FirstRunWizardState.objects.update(completed_at=None, admin_created_at=None)

client = Client()


def krok(nazwa):
    return reverse("first_run_wizard:step", kwargs={"name": nazwa})


def post(url, **dane):
    odp = client.post(url, dane)
    bledy = odp.context["form"].errors if odp.status_code == 200 else None
    assert odp.status_code == 302, (url, odp.status_code, bledy)
    return odp.url


def idz_do(url):
    odp = client.get("/")
    assert odp.status_code == 302 and odp.url == url, (odp.status_code, odp.headers)
    assert client.get(url).status_code == 200


pbn = reverse("bpp_setup_wizard:pbn")
# Stałe, nie losowe: walidator czasem odrzuca uuid4().hex jako „powtórzenie
# słowa”, gdy litery wypadną np. „cbbcbb”.
haslo = "-".join(("zielony", "tramwaj", "czyta", "gazete", "83"))
idz_do(krok("admin_user"))
post(
    krok("admin_user"),
    username="e2eadmin",
    email="e2e@bpp.test",
    **dict.fromkeys(("password1", "password2"), haslo),
)
idz_do(krok("dane_demo"))
post(krok("dane_demo"), akcja="nie")
idz_do(krok("uczelnia"))
assert (
    post(
        krok("uczelnia"),
        nazwa="Uniwersytet E2E",
        nazwa_dopelniacz_field="Uniwersytetu E2E",
        skrot="UE2E",
    )
    == pbn
)

# Warunek kontrolny: odczyt kroku PBN naprawdę idzie przez cache, tj. update()
# bez unieważnienia jest niewidoczny. Inaczej test niczego by nie dowodził.
idz_do(pbn)
Uczelnia.objects.update(kreator_czeka_na_pbn=False)
idz_do(pbn)
Uczelnia.objects.update(kreator_czeka_na_pbn=True)

dane = dict(pbn_api_root="to nie adres", pbn_app_name="", pbn_app_token="x" * 500)
if sciezka == "tak":
    # Niepoprawne dane nadal zatrzymują zapis…
    odp = client.post(pbn + "?odpowiedz=tak", {"akcja": "zapisz", **dane})
    assert odp.status_code == 200 and odp.context["form"].errors
    idz_do(pbn)
    # …a poprawne kończą kreator.
    oczekiwane = {
        "pbn_api_root": "https://pbn-micro-alpha.opi.org.pl",
        "pbn_app_name": "aplikacja",
        "pbn_app_token": "token",
    }
    post(pbn + "?odpowiedz=tak", akcja="zapisz", **oczekiwane)
else:
    oczekiwane = Uczelnia.objects.values(*dane).nocache().get()
    if sciezka.endswith("+pola"):
        post(pbn, akcja="pomin", **dane)
    else:
        assert client.get(pbn + "?odpowiedz=" + sciezka).status_code == 200
        post(pbn, akcja="pomin")

odp = client.get("/")
assert not (odp.status_code == 302 and "/setup/" in odp.url), (
    "kreator wrócił do kroku: " + odp.url
)
assert client.get(pbn).status_code == 404
assert FirstRunWizardState.is_completed()
# Także odczyt przez cache widzi zgaszoną flagę i właściwe dane PBN.
uczelnia = Uczelnia.objects.get()
assert uczelnia.kreator_czeka_na_pbn is False
assert {k: getattr(uczelnia, k) for k in oczekiwane} == oczekiwane
"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("sciezka", ["pozniej", "nie-wiem", "pozniej+pola", "tak"])
def test_krok_pbn_konczy_kreator_mimo_cacheops(sciezka):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "django_bpp.settings.test",
        "DJANGO_BPP_DB_NAME": connection.settings_dict["NAME"],
        # Import CACHEOPS z production.py wymaga prawdziwego klucza.
        "DJANGO_BPP_SECRET_KEY": uuid4().hex + uuid4().hex,
        "PYTHONPATH": os.pathsep.join(
            [str(SRC), *filter(None, [os.environ.get("PYTHONPATH")])]
        ),
    }
    wynik = subprocess.run(
        [sys.executable, "-c", SCENARIUSZ, f"test-{uuid4().hex}:", sciezka],
        cwd=SRC,
        env=env,
        capture_output=True,
        text=True,
        timeout=80,
    )
    assert wynik.returncode == 0, wynik.stderr[-4000:]
