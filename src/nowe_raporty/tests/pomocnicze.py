"""Pomocnicze funkcje testów raportów."""

from nowe_raporty.models import DefinicjaRaportu
from nowe_raporty.seeding import seed_default_reports


def seed_raporty_bez_weryfikacji():
    """Domyślne raporty, ale publiczne dostępne bez weryfikacji (captcha).

    Seed zakłada raport publiczny za weryfikacją; testy samej treści raportu
    pobierają go jako anonim jednym żądaniem GET, więc weryfikację wyłączają.
    """
    seed_default_reports()
    DefinicjaRaportu.objects.filter(
        poziom_dostepu=DefinicjaRaportu.DOSTEP_WSZYSCY_CAPTCHA
    ).update(poziom_dostepu=DefinicjaRaportu.DOSTEP_WSZYSCY)
