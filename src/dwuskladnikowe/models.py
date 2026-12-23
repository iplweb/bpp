"""Drugi składnik logowania: aplikacja (TOTP), klucze FIDO2, kody zapasowe.

Konto „ma 2FA”, gdy ma aplikację albo co najmniej jeden klucz. Same kody
zapasowe nie włączają 2FA. Cała logika: ``dwuskladnikowe.logika``.
"""

from django.conf import settings
from django.db import models

from bpp.fields import EncryptedTextField


class AplikacjaTOTP(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="aplikacja_totp",
    )
    sekret = EncryptedTextField("sekret (base32)")
    # Krok czasu ostatnio przyjętego kodu — ten sam kod nie zadziała drugi raz.
    ostatni_krok = models.BigIntegerField(default=0)
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "aplikacja uwierzytelniająca"
        verbose_name_plural = "aplikacje uwierzytelniające"

    def __str__(self):
        return f"aplikacja uwierzytelniająca: {self.user}"


class KluczSprzetowy(models.Model):
    """Klucz FIDO2/WebAuthn. Działa tylko w domenie, w której go dodano
    (``rp_id``) — to cecha standardu; istotne przy wielu uczelniach."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="klucze_sprzetowe",
    )
    nazwa = models.CharField(max_length=100)
    rp_id = models.CharField("domena", max_length=253)
    # base64url; specyfikacja dopuszcza identyfikator do 1023 bajtów.
    identyfikator = models.CharField(max_length=1400, unique=True)
    # AttestedCredentialData: identyfikator i klucz PUBLICZNY.
    dane = models.BinaryField()
    licznik = models.BigIntegerField(default=0)
    utworzono = models.DateTimeField(auto_now_add=True)
    ostatnio_uzyty = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "klucz sprzętowy"
        verbose_name_plural = "klucze sprzętowe"
        ordering = ["utworzono"]

    def __str__(self):
        return f"{self.nazwa} ({self.rp_id})"


class KodZapasowy(models.Model):
    """Jednorazowy kod; w bazie tylko skrót. Zużyty kod jest kasowany."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="kody_zapasowe",
    )
    skrot = models.CharField(max_length=64)

    class Meta:
        verbose_name = "kod zapasowy"
        verbose_name_plural = "kody zapasowe"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "skrot"], name="uniq_kod_zapasowy_konta"
            )
        ]

    def __str__(self):
        return f"kod zapasowy: {self.user}"


class LicznikProb(models.Model):
    """Nieudane próby wpisania kodu — w bazie, nie w cache'u, żeby limit
    działał w każdej konfiguracji. Wiersz służy też za blokadę
    (``select_for_update``) szeregującą równoległe próby."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="+",
    )
    nieudane = models.PositiveIntegerField(default=0)
    zablokowane_do = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "licznik prób drugiego składnika"
        verbose_name_plural = "liczniki prób drugiego składnika"

    def __str__(self):
        return f"{self.user}: {self.nieudane}"
