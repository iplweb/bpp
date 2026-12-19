import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext

# Limity uploadu formularza zgłaszania publikacji (finding #2 z review
# bezpieczeństwa: anonimowy DoS przez uploady). Egzekwowane w walidacji
# formularza (dobre UX błędu) oraz defensywnie w warstwie utrwalania.
MAX_ROZMIAR_PLIKU = 20 * 1024 * 1024  # 20 MB / plik
MAX_LICZBA_PLIKOW = 5  # max plików w jednym żądaniu


def validate_file_extension_pdf(value):
    ext = os.path.splitext(value.name)[1]  # [0] returns path+filename
    valid_extensions = [
        ".pdf",
    ]
    if ext.lower() not in valid_extensions:
        raise ValidationError(
            gettext("Nieobsługiwany format pliku. Prosimy o pliki w formacie PDF.")
        )


def validate_file_size(value):
    """Odrzuć pojedynczy plik przekraczający MAX_ROZMIAR_PLIKU."""
    if value.size > MAX_ROZMIAR_PLIKU:
        raise ValidationError(
            gettext("Plik jest za duży (maksymalny rozmiar to %(mb)s MB).")
            % {"mb": MAX_ROZMIAR_PLIKU // (1024 * 1024)}
        )


def max_laczny_rozmiar_plikow():
    """Łączny limit rozmiaru załączników jednego zgłoszenia (bajty).

    Czytany w runtime z ``settings.ZGLOS_MAX_LACZNY_ROZMIAR_MB`` (env), żeby
    ``@override_settings`` działał w testach.
    """
    return getattr(settings, "ZGLOS_MAX_LACZNY_ROZMIAR_MB", 50) * 1024 * 1024


def validate_laczny_rozmiar(pliki):
    """Odrzuć listę plików, której łączny rozmiar przekracza limit."""
    limit = max_laczny_rozmiar_plikow()
    if sum(getattr(f, "size", 0) or 0 for f in pliki) > limit:
        raise ValidationError(
            gettext(
                "Łączny rozmiar plików jest za duży (maksymalnie "
                "%(mb)s MB na jedno zgłoszenie)."
            )
            % {"mb": limit // (1024 * 1024)}
        )
