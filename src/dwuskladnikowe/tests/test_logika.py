from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.utils import timezone

from dwuskladnikowe import logika
from dwuskladnikowe.models import KodZapasowy, LicznikProb

pytestmark = pytest.mark.django_db


def test_totp_wektor_z_rfc6238():
    # RFC 6238, dodatek B (SHA-1), T=59 s: 94287082 → 6 ostatnich cyfr.
    sekret = "GEZDGNBVGY3TQOJQ" * 2  # base32 z "12345678901234567890"
    assert logika.kod_totp(sekret, 59 // 30) == "287082"


def test_kod_totp_dziala_tylko_raz(konto_2fa, kod):
    assert logika.sprawdz_kod(konto_2fa, kod()) == "totp"
    assert logika.sprawdz_kod(konto_2fa, kod()) is None


def test_kod_totp_ze_spacja_i_spoza_okna(konto_2fa, kod):
    assert logika.sprawdz_kod(konto_2fa, kod(-5)) is None
    k = kod()
    assert logika.sprawdz_kod(konto_2fa, f" {k[:3]} {k[3:]}") == "totp"


@pytest.mark.parametrize("zly", ["", "abc", "١٢٣٤٥٦", "1" * 5000, "\x00"])
def test_smieci_zamiast_kodu(konto_2fa, zly):
    assert logika.sprawdz_kod(konto_2fa, zly) is None


def test_kod_zapasowy_dziala_raz_i_nie_lezy_jawnie_w_bazie(konto_2fa):
    kody = logika.nowe_kody(konto_2fa)
    assert len(set(kody)) == 10
    skroty = set(KodZapasowy.objects.values_list("skrot", flat=True))
    assert not skroty & {k.replace("-", "") for k in kody}

    assert logika.sprawdz_kod(konto_2fa, kody[0].upper()) == "zapasowy"
    assert logika.sprawdz_kod(konto_2fa, kody[0]) is None
    assert logika.stan(konto_2fa).kodow == 9


def test_nowe_kody_uniewazniaja_stare(konto_2fa):
    stare = logika.nowe_kody(konto_2fa)
    logika.nowe_kody(konto_2fa)
    assert logika.sprawdz_kod(konto_2fa, stare[0]) is None


def test_cudzy_kod_zapasowy_nie_dziala(konto_2fa, django_user_model):
    inny = django_user_model.objects.create_user(username="bohun")
    kody = logika.nowe_kody(inny)
    assert logika.sprawdz_kod(konto_2fa, kody[0]) is None
    assert logika.stan(inny).kodow == 10


def test_przerwa_po_bledach_i_jej_koniec(konto_2fa, kod):
    for _ in range(logika.PROB_BEZ_BLOKADY):
        assert logika.sprawdz_kod(konto_2fa, "000") is None
    with pytest.raises(logika.ZaDuzoProb):
        logika.sprawdz_kod(konto_2fa, kod())

    LicznikProb.objects.update(zablokowane_do=timezone.now() - timedelta(seconds=1))
    assert logika.sprawdz_kod(konto_2fa, kod()) == "totp"
    assert LicznikProb.objects.get(user=konto_2fa).nieudane == 0


def test_przerwa_rosnie_do_godziny(konto_2fa):
    logika.sprawdz_kod(konto_2fa, "000")
    LicznikProb.objects.update(nieudane=5000)
    logika.sprawdz_kod(konto_2fa, "000")
    zostalo = LicznikProb.objects.get().zablokowane_do - timezone.now()
    assert timedelta(minutes=59) < zostalo <= timedelta(minutes=60)


def test_sekret_zaszyfrowany_a_bez_klucza_2fa_nadal_wymagane(
    konto_2fa, sekret, kod, settings
):
    with connection.cursor() as c:
        c.execute("SELECT sekret FROM dwuskladnikowe_aplikacjatotp")
        assert sekret not in c.fetchone()[0]

    settings.FIELD_ENCRYPTION_KEY = settings.DSPACE_CREDENTIALS_KEY = ""
    assert logika.ma_drugi_skladnik(konto_2fa)
    assert logika.sprawdz_kod(konto_2fa, kod()) is None


def test_usuniecie_ostatniego_skladnika_kasuje_kody(konto_2fa):
    logika.nowe_kody(konto_2fa)
    logika.usun_aplikacje(konto_2fa)
    assert logika.stan(konto_2fa) == logika.Stan(None, [], 0)


def test_komenda_wylacz_2fa(konto_2fa):
    wyjscie = StringIO()
    call_command("wylacz_2fa", "kmicic", stdout=wyjscie)
    assert "Wyłączono" in wyjscie.getvalue()
    assert not logika.ma_drugi_skladnik(konto_2fa)
    with pytest.raises(CommandError):
        call_command("wylacz_2fa", "nie-ma-takiego")
