"""Pytania bez odpowiedzi → monitoring (GlitchTip/Rollbar).

Każde takie pytanie ktoś ocenia: czy źle zapytano, czy w BPP brakuje pola,
funkcji albo wskazówki dla modelu. Awarie usługi AI i wyczerpany limit kosztów
to inna sprawa i tu nie trafiają.
"""

from email.utils import formataddr, parseaddr

from django.conf import settings
from django.core.mail import EmailMessage
from django.urls import reverse

from bpp import poczta
from bpp.zglaszanie_bledow import (
    capture_message,
    rollbar_skonfigurowany,
    sentry_skonfigurowany,
)

#: Model uznał, że pytania nie da się zamienić na zapytanie.
ODMOWA = "odmowa"
#: Model napisał zapytanie, ale BPP je odrzuciło, a poprawka nie pomogła.
BLEDNE_ZAPYTANIE = "błędne zapytanie"
#: Odpowiedzi modelu nie dało się odczytać: zły JSON albo ucięta.
NIECZYTELNA = "nieczytelna odpowiedź"
#: Model wybrał gotową stronę, a BPP nie mogło jej otworzyć (np. nie ma
#: takiej jednostki).
STRONA = "nieotwarta strona"


#: AI odmówiło w czacie, bo wiadomość była wulgarna albo nie na temat.
NADUZYCIE = "nadużycie czatu"


def wlaczone() -> bool:
    return sentry_skonfigurowany() or rollbar_skonfigurowany()


def _rodzaj(wpis) -> str:
    """Stały kod przyczyny: od niego zależy, do którego zgłoszenia trafi pytanie."""
    if wpis.funkcja:
        return STRONA
    if wpis.odpowiedzi and wpis.odpowiedzi[-1].get("nieczytelna"):
        return NIECZYTELNA
    # Także gdy po odrzuconym zapytaniu model się poddał: zaczęło się od błędu.
    if any("odrzucono" in odpowiedz for odpowiedz in wpis.odpowiedzi):
        return BLEDNE_ZAPYTANIE
    return ODMOWA


def _kanal(wpis) -> str:
    return "czat" if wpis.rozmowa_id else "formularz"


def zglos_brak_odpowiedzi(request, wpis) -> None:
    """``wpis``: nieudane pytanie z dziennika (``AISearchQuery``).

    Jedno zgłoszenie na rodzaj niepowodzenia, a nie na pytanie: treść pytania
    jest w danych zdarzenia, więc kolejne pytania dopisują się do tego samego
    zgłoszenia, zamiast otwierać nowe."""
    rodzaj = _rodzaj(wpis)
    adres = reverse("admin:ai_search_aisearchquery_change", args=[wpis.pk])
    capture_message(
        f"Pytanie do AI bez odpowiedzi ({rodzaj})",
        level="warning",
        extra={
            "pytanie": wpis.pytanie,
            "powod": wpis.error,
            "odpowiedzi_modelu": [o.get("odpowiedz") for o in wpis.odpowiedzi],
            "odrzucono": [o.get("odrzucono") for o in wpis.odpowiedzi],
            "dziennik": request.build_absolute_uri(adres),
        },
        tags={"ai_search": rodzaj, "ai_model": wpis.model, "ai_kanal": _kanal(wpis)},
        request=request,
        fingerprint=["ai-search", rodzaj],
    )


def _adres_rozmowy(request, rozmowa) -> str:
    """Podgląd w adminie: czat otwiera rozmowę tylko jej autorowi."""
    return request.build_absolute_uri(
        reverse("admin:ai_search_rozmowa_change", args=[rozmowa.pk])
    )


def zglos_naduzycie(request, rozmowa, wpis) -> None:
    """Alert o rozmowie oznaczonej przez AI; jedna rozmowa to jedno zgłoszenie."""
    capture_message(
        f"Nadużycie czatu z bazą ({wpis.naduzycie}): {request.user}",
        level="warning",
        extra={
            "wiadomosc": wpis.pytanie,
            "rozmowa": _adres_rozmowy(request, rozmowa),
        },
        tags={"ai_search": NADUZYCIE, "ai_model": wpis.model},
        request=request,
        fingerprint=["ai-search", NADUZYCIE, str(rozmowa.pk)],
    )


def wyslij_do_pomocy(request, rozmowa, tura, tresc) -> None:
    """Zgłoszenie użytkownika mailem do pomocy BPP.

    Nadawcą jest serwer, z nazwiskiem użytkownika: maile „z” jego adresu
    odrzucałyby zabezpieczenia poczty (SPF, DMARC). Odpowiedź trafia do niego."""
    user = request.user
    kto = " ".join((user.get_full_name() or user.get_username()).split())
    uczelnia = rozmowa.uczelnia
    linie = [
        tresc,
        "",
        "---",
        f"Zgłoszenie z czatu z bazą (BETA), {uczelnia or 'BPP'}",
        f"Użytkownik: {kto} (login: {user.get_username()}, "
        f"e-mail: {user.email or 'brak w BPP'})",
        f"Wiadomość: {tura['pytanie']}",
    ]
    if tura.get("query"):
        linie.append(f"Zapytanie: {tura['query']}")
    linie.append(f"Rozmowa: {_adres_rozmowy(request, rozmowa)}")
    EmailMessage(
        subject=f"Czat z bazą: zgłoszenie ({kto})",
        body="\n".join(linie),
        from_email=formataddr((kto, parseaddr(poczta.nadawca(uczelnia))[1])),
        to=[settings.BPP_AI_ZGLOSZENIA_EMAIL],
        reply_to=[user.email] if user.email else None,
        connection=poczta.polaczenie(uczelnia),
    ).send()
