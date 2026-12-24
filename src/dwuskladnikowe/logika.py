"""Sprawdzanie i zmiana drugiego składnika (bez sesji i widoków)."""

import base64
import hashlib
import logging
import math
import secrets
import time
from dataclasses import dataclass
from datetime import timedelta

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from django.db import transaction
from django.utils import timezone

from dwuskladnikowe.models import (
    AplikacjaTOTP,
    KluczSprzetowy,
    KodZapasowy,
    LicznikProb,
    Wymog2FA,
)

logger = logging.getLogger(__name__)

CYFR = 6
KROK_S = 30
#: Ile kroków zegara telefonu wolno się pomylić w każdą stronę.
TOLERANCJA_KROKOW = 1

LICZBA_KODOW = 10
#: Na całym koncie, razem z kluczami dodanymi pod innymi adresami BPP.
MAKS_KLUCZY = 20
#: Bez znaków, które łatwo pomylić (0/o, 1/l/i).
ALFABET_KODOW = "abcdefghjkmnpqrstuvwxyz23456789"
#: 16 znaków ≈ 79 bitów: zwykły SHA-256 w bazie wystarcza.
ZNAKOW_KODU = 16

#: Tyle pomyłek uchodzi bez kary; potem przerwa 1, 2, 4… minut.
PROB_BEZ_BLOKADY = 5
MAKS_BLOKADA_MIN = 60


class ZaDuzoProb(Exception):
    def __init__(self, do):
        super().__init__(f"Zablokowane do {do}")
        self.do = do

    @property
    def minut(self):
        return max(1, math.ceil((self.do - timezone.now()).total_seconds() / 60))


@dataclass(frozen=True)
class Stan:
    aplikacja: AplikacjaTOTP | None
    klucze: list
    kodow: int

    @property
    def wlaczone(self):
        return self.aplikacja is not None or bool(self.klucze)

    @property
    def komplet_kluczy(self):
        return len(self.klucze) >= MAKS_KLUCZY

    @property
    def maks_kluczy(self):
        return MAKS_KLUCZY


def stan(user):
    return Stan(
        aplikacja=AplikacjaTOTP.objects.filter(user=user).first(),
        klucze=list(KluczSprzetowy.objects.filter(user=user)),
        kodow=KodZapasowy.objects.filter(user=user).count(),
    )


def ma_drugi_skladnik(user):
    return (
        AplikacjaTOTP.objects.filter(user=user).exists()
        or KluczSprzetowy.objects.filter(user=user).exists()
    )


def wymagane_2fa(user):
    """Czy administrator wymaga od konta 2FA (niezależnie od tego, czy je ma)."""
    if user.wymagaj_2fa:
        return True
    wymog = Wymog2FA.objects.first()
    return wymog is not None and wymog.dotyczy(user)


# --- TOTP ----------------------------------------------------------------------


def nowy_sekret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _totp(sekret):
    return TOTP(base64.b32decode(sekret), CYFR, SHA1(), KROK_S)


def adres_otpauth(sekret, konto, wystawca):
    return _totp(sekret).get_provisioning_uri(konto, wystawca)


def kod_totp(sekret, krok):
    return _totp(sekret).generate(krok * KROK_S).decode()


def pasujacy_krok(sekret, kod):
    """Krok czasu, dla którego ``kod`` jest poprawny, albo ``None``."""
    if len(kod) != CYFR or not (kod.isascii() and kod.isdigit()):
        return None
    teraz = int(time.time()) // KROK_S
    for krok in range(teraz - TOLERANCJA_KROKOW, teraz + TOLERANCJA_KROKOW + 1):
        if secrets.compare_digest(kod_totp(sekret, krok), kod):
            return krok
    return None


def zapisz_aplikacje(user, sekret, krok):
    """Paruje aplikację; poprzednia (jeśli była) przestaje działać."""
    AplikacjaTOTP.objects.filter(user=user).delete()
    AplikacjaTOTP.objects.create(user=user, sekret=sekret, ostatni_krok=krok)


# --- Kody zapasowe -------------------------------------------------------------


def _skrot(kod):
    return hashlib.sha256(kod.encode()).hexdigest()


def _normalizuj(kod):
    return "".join(str(kod).split()).replace("-", "").lower()


@transaction.atomic
def nowe_kody(user):
    """Zastępuje kody zapasowe konta nowymi; zwraca je jawnie — jedyny raz."""
    surowe = [
        "".join(secrets.choice(ALFABET_KODOW) for _ in range(ZNAKOW_KODU))
        for _ in range(LICZBA_KODOW)
    ]
    KodZapasowy.objects.filter(user=user).delete()
    KodZapasowy.objects.bulk_create(
        KodZapasowy(user=user, skrot=_skrot(kod)) for kod in surowe
    )
    return [
        "-".join(kod[i : i + 4] for i in range(0, ZNAKOW_KODU, 4)) for kod in surowe
    ]


# --- Sprawdzenie kodu ----------------------------------------------------------


def _przyjmij_totp(user, kod):
    aplikacja = AplikacjaTOTP.objects.filter(user=user).first()
    if aplikacja is None:
        return False
    if not aplikacja.sekret:
        # Zły/brakujący klucz szyfrowania: 2FA zostaje włączone, kod nie działa.
        logger.error("Nie można odczytać sekretu TOTP konta %s", user.pk)
        return False
    krok = pasujacy_krok(aplikacja.sekret, kod)
    if krok is None or krok <= aplikacja.ostatni_krok:
        return False
    aplikacja.ostatni_krok = krok
    aplikacja.save(update_fields=["ostatni_krok"])
    return True


def _zuzyj_kod_zapasowy(user, kod):
    if len(kod) != ZNAKOW_KODU:
        return False
    usuniete, _ = KodZapasowy.objects.filter(user=user, skrot=_skrot(kod)).delete()
    return bool(usuniete)


@transaction.atomic
def sprawdz_kod(user, kod):
    """Przyjmuje kod z aplikacji albo zapasowy (zużywając go).

    Zwraca ``"totp"``, ``"zapasowy"`` albo ``None``; przy trwającej przerwie
    po nieudanych próbach — :class:`ZaDuzoProb`.
    """
    LicznikProb.objects.get_or_create(user=user)
    licznik = LicznikProb.objects.select_for_update().get(user=user)
    teraz = timezone.now()
    if licznik.zablokowane_do and licznik.zablokowane_do > teraz:
        raise ZaDuzoProb(licznik.zablokowane_do)

    kod = _normalizuj(kod)
    rodzaj = None
    if _przyjmij_totp(user, kod):
        rodzaj = "totp"
    elif _zuzyj_kod_zapasowy(user, kod):
        rodzaj = "zapasowy"

    if rodzaj:
        licznik.nieudane = 0
        licznik.zablokowane_do = None
    else:
        licznik.nieudane += 1
        ponad = licznik.nieudane - PROB_BEZ_BLOKADY
        if ponad >= 0:
            # min() przed potęgowaniem: licznik może urosnąć dowolnie.
            minut = min(MAKS_BLOKADA_MIN, 2 ** min(ponad, 10))
            licznik.zablokowane_do = teraz + timedelta(minutes=minut)
        logger.warning(
            "Błędny kod drugiego składnika: konto %s, próba %s",
            user.pk,
            licznik.nieudane,
        )
    licznik.save()
    return rodzaj


# --- Wyłączanie ----------------------------------------------------------------


def _posprzataj(user):
    """Bez aplikacji i kluczy kody zapasowe nie mają czego zastępować."""
    if not ma_drugi_skladnik(user):
        KodZapasowy.objects.filter(user=user).delete()


@transaction.atomic
def usun_aplikacje(user):
    AplikacjaTOTP.objects.filter(user=user).delete()
    _posprzataj(user)


@transaction.atomic
def usun_klucz(user, pk):
    usuniete, _ = KluczSprzetowy.objects.filter(user=user, pk=pk).delete()
    _posprzataj(user)
    return bool(usuniete)


@transaction.atomic
def wylacz(user):
    """Usuwa cały drugi składnik konta. ``False``, gdy konto go nie miało."""
    mial = ma_drugi_skladnik(user)
    for model in (AplikacjaTOTP, KluczSprzetowy, KodZapasowy, LicznikProb):
        model.objects.filter(user=user).delete()
    return mial
