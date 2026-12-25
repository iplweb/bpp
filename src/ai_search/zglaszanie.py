"""Pytania bez odpowiedzi → monitoring (GlitchTip/Rollbar).

Każde takie pytanie ktoś ocenia: czy źle zapytano, czy w BPP brakuje pola,
funkcji albo wskazówki dla modelu. Awarie usługi AI i wyczerpany limit kosztów
to inna sprawa i tu nie trafiają.
"""

from django.urls import reverse

from bpp.zglaszanie_bledow import (
    capture_message,
    rollbar_skonfigurowany,
    sentry_skonfigurowany,
)

#: Model uznał, że pytania nie da się zamienić na zapytanie.
ODMOWA = "odmowa"
#: Model napisał zapytanie, ale BPP odrzuciło je mimo poprawek.
BLEDNE_ZAPYTANIE = "błędne zapytanie"
#: Model wybrał gotową stronę, a BPP nie mogło jej otworzyć (np. nie ma
#: takiej jednostki).
STRONA = "nieotwarta strona"


def wlaczone() -> bool:
    return sentry_skonfigurowany() or rollbar_skonfigurowany()


def _rodzaj(wpis) -> str:
    if wpis.funkcja:
        return STRONA
    if wpis.odpowiedzi and "odrzucono" in wpis.odpowiedzi[-1]:
        return BLEDNE_ZAPYTANIE
    return ODMOWA


def zglos_brak_odpowiedzi(request, wpis) -> None:
    """``wpis``: nieudane pytanie z dziennika (``AISearchQuery``).

    To samo pytanie, choćby inną wielkością liter, to jedno zgłoszenie."""
    rodzaj = _rodzaj(wpis)
    adres = reverse("admin:ai_search_aisearchquery_change", args=[wpis.pk])
    capture_message(
        f"Pytanie do AI bez odpowiedzi ({rodzaj}): {wpis.pytanie}",
        level="warning",
        extra={
            "pytanie": wpis.pytanie,
            "powod": wpis.error,
            "odpowiedzi_modelu": [o.get("odpowiedz") for o in wpis.odpowiedzi],
            "odrzucono": [o.get("odrzucono") for o in wpis.odpowiedzi],
            "dziennik": request.build_absolute_uri(adres),
        },
        tags={"ai_search": rodzaj, "ai_model": wpis.model},
        request=request,
        fingerprint=["ai-search", rodzaj, " ".join(wpis.pytanie.lower().split())],
    )
