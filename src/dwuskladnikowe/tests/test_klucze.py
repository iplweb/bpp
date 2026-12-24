"""Klucze FIDO2 z programowym „kluczem” podpisującym jak prawdziwy."""

import hashlib
import json
import os
import struct

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2 import cbor
from fido2.cose import ES256
from fido2.utils import websafe_encode

from dwuskladnikowe import logika
from dwuskladnikowe.logowanie import ADRES_DRUGIEGO_KROKU, SESJA_OCZEKUJE
from dwuskladnikowe.models import KluczSprzetowy

from .conftest import HASLO, LOGIN

pytestmark = pytest.mark.django_db

PANEL = "/bpp/profil/2fa/"


class AtrapaKlucza:
    def __init__(self, domena="testserver"):
        self.domena = domena
        self.origin = f"https://{domena}"
        self.id = os.urandom(32)
        self.prywatny = ec.generate_private_key(ec.SECP256R1())
        self.licznik = 0

    def _klient(self, typ, wyzwanie):
        return json.dumps(
            {"type": typ, "challenge": wyzwanie, "origin": self.origin}
        ).encode()

    def _auth(self, flagi, reszta=b""):
        self.licznik += 1
        skrot = hashlib.sha256(self.domena.encode()).digest()
        return skrot + bytes([flagi]) + struct.pack(">I", self.licznik) + reszta

    def _json(self, **odpowiedz):
        return json.dumps(
            {
                "id": websafe_encode(self.id),
                "rawId": websafe_encode(self.id),
                "type": "public-key",
                "response": {k: websafe_encode(v) for k, v in odpowiedz.items()},
            }
        )

    def zarejestruj(self, opcje):
        cose = ES256.from_cryptography_key(self.prywatny.public_key())
        dane = bytes(16) + struct.pack(">H", 32) + self.id + cbor.encode(cose)
        return self._json(
            clientDataJSON=self._klient(
                "webauthn.create", opcje["publicKey"]["challenge"]
            ),
            attestationObject=cbor.encode(
                {"fmt": "none", "attStmt": {}, "authData": self._auth(0x41, dane)}
            ),
        )

    def podpisz(self, opcje):
        klient = self._klient("webauthn.get", opcje["publicKey"]["challenge"])
        auth = self._auth(0x01)
        return self._json(
            clientDataJSON=klient,
            authenticatorData=auth,
            signature=self.prywatny.sign(
                auth + hashlib.sha256(klient).digest(), ec.ECDSA(hashes.SHA256())
            ),
        )


@pytest.fixture
def ustawienia(client, konto):
    client.force_login(konto, backend="django.contrib.auth.backends.ModelBackend")
    client.post(PANEL + "potwierdz/", {"password": HASLO})  # ggignore
    return client


def _dodaj(client, klucz, nazwa="YubiKey"):
    opcje = client.get(PANEL + "klucz/").context["opcje_klucza"]
    return client.post(
        PANEL + "klucz/", {"nazwa": nazwa, "odpowiedz_klucza": klucz.zarejestruj(opcje)}
    )


@pytest.fixture
def klucz(ustawienia, konto):
    klucz = AtrapaKlucza()
    assert _dodaj(ustawienia, klucz)["Location"] == PANEL + "kody/"
    ustawienia.logout()
    return klucz


@pytest.fixture
def po_hasle(client, klucz):
    adres = "/accounts/login/"
    odp = client.post(adres, {"username": LOGIN, "password": HASLO})  # ggignore
    assert odp["Location"] == ADRES_DRUGIEGO_KROKU
    return client


def _zaloguj(client, odpowiedz):
    client.post(ADRES_DRUGIEGO_KROKU, {"odpowiedz_klucza": odpowiedz})
    return "_auth_user_id" in client.session


def _opcje(client):
    return client.get(ADRES_DRUGIEGO_KROKU).context["opcje_klucza"]


def test_dodanie_klucza_wlacza_2fa_i_daje_kody(klucz, konto):
    stan = logika.stan(konto)
    assert [k.nazwa for k in stan.klucze] == ["YubiKey"]
    assert stan.klucze[0].rp_id == "testserver"
    assert stan.kodow == 10


def test_limit_kluczy_na_koncie(ustawienia, konto):
    def klucze(ile, domena):
        for nr in range(ile):
            KluczSprzetowy.objects.create(
                user=konto,
                nazwa="K",
                rp_id=domena,
                identyfikator=f"{domena}{nr}",
                dane=b"",
            )

    # Liczą się klucze ze wszystkich adresów. Dwudziesty jeszcze wchodzi.
    klucze(9, "inny.example.com")
    klucze(10, "trzeci.example.com")
    opcje = ustawienia.get(PANEL + "klucz/").context["opcje_klucza"]
    _dodaj(ustawienia, AtrapaKlucza())
    assert KluczSprzetowy.objects.count() == logika.MAKS_KLUCZY == 20

    # Strona otwarta wcześniej też nie doda kolejnego.
    odp = ustawienia.post(
        PANEL + "klucz/", {"odpowiedz_klucza": AtrapaKlucza().zarejestruj(opcje)}
    )
    assert odp["Location"] == PANEL
    assert KluczSprzetowy.objects.count() == 20
    tresc = ustawienia.get(PANEL).content.decode()
    assert "najwyżej 20 kluczy" in tresc
    assert PANEL + 'klucz/"' not in tresc

    ustawienia.post(PANEL + f"klucz/{KluczSprzetowy.objects.first().pk}/usun/")
    assert PANEL + 'klucz/"' in ustawienia.get(PANEL).content.decode()


def test_logowanie_kluczem(po_hasle, klucz):
    assert _zaloguj(po_hasle, klucz.podpisz(_opcje(po_hasle)))
    assert KluczSprzetowy.objects.get().ostatnio_uzyty


def test_ta_sama_odpowiedz_drugi_raz_nie_dziala(po_hasle, klucz):
    odpowiedz = klucz.podpisz(_opcje(po_hasle))
    pierwszy_krok = po_hasle.session[SESJA_OCZEKUJE]
    assert _zaloguj(po_hasle, odpowiedz)
    po_hasle.logout()
    sesja = po_hasle.session
    sesja[SESJA_OCZEKUJE] = pierwszy_krok
    sesja.save()
    assert not _zaloguj(po_hasle, odpowiedz)


def test_obcy_klucz(po_hasle, klucz):
    obcy = AtrapaKlucza()
    opcje = _opcje(po_hasle)
    assert not _zaloguj(po_hasle, obcy.podpisz(opcje))
    # Obcy klucz podający się za zarejestrowany.
    obcy.id = klucz.id
    assert not _zaloguj(po_hasle, obcy.podpisz(_opcje(po_hasle)))


@pytest.mark.parametrize(
    "origin", ["https://zly.example.com", "https://x.testserver", "http://testserver"]
)
def test_phishing_z_innej_strony(po_hasle, klucz, origin):
    klucz.origin = origin
    assert not _zaloguj(po_hasle, klucz.podpisz(_opcje(po_hasle)))


def test_sklonowany_klucz(po_hasle, klucz):
    KluczSprzetowy.objects.update(licznik=100)
    assert not _zaloguj(po_hasle, klucz.podpisz(_opcje(po_hasle)))


@pytest.mark.parametrize(
    "smiec",
    ["{", "[]", "null", "{}", '{"id": "x", "rawId": "x", "response": {}}', '"a"'],
)
def test_spreparowana_odpowiedz_nie_wywraca_serwera(po_hasle, smiec):
    _opcje(po_hasle)
    assert not _zaloguj(po_hasle, smiec)


@pytest.mark.parametrize("smiec", ["", "{", "[]", '{"response": 1}'])
def test_spreparowana_rejestracja(ustawienia, konto, smiec):
    ustawienia.get(PANEL + "klucz/")
    odp = ustawienia.post(PANEL + "klucz/", {"nazwa": "x", "odpowiedz_klucza": smiec})
    assert odp.status_code == 200
    assert not logika.ma_drugi_skladnik(konto)


def test_klucz_z_innej_domeny(po_hasle, klucz):
    KluczSprzetowy.objects.update(rp_id="inna-uczelnia.example.com")
    odp = po_hasle.get(ADRES_DRUGIEGO_KROKU)
    assert odp.context["opcje_klucza"] is None
    assert "pod innym adresem" in odp.content.decode()


def test_klucz_dziala_mimo_blokady_kodow(po_hasle, klucz):
    for _ in range(logika.PROB_BEZ_BLOKADY):
        po_hasle.post(ADRES_DRUGIEGO_KROKU, {"kod": "1"})
    assert _zaloguj(po_hasle, klucz.podpisz(_opcje(po_hasle)))


def test_nie_usunie_cudzego_klucza(ustawienia, django_user_model):
    inny = django_user_model.objects.create_user(username="bohun")
    cudzy = KluczSprzetowy.objects.create(
        user=inny, nazwa="x", rp_id="testserver", identyfikator="x", dane=b""
    )
    ustawienia.post(f"{PANEL}klucz/{cudzy.pk}/usun/")
    assert KluczSprzetowy.objects.filter(pk=cudzy.pk).exists()
