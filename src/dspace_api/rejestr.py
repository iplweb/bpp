"""Lista pól z rejestru metadanych DSpace uczelni, zapisana w bazie
(``Rejestr_Pol_DSpace``).

Pobieramy ją raz — po zmianie danych połączenia z DSpace w ustawieniach
uczelni albo przyciskiem „Autoryzuj ponownie” — i trzymamy, dopóki ktoś jej
nie odświeży. Podpowiedzi i sprawdzanie pól przy mapowaniu czytają ją
z bazy, bez zapytań do DSpace."""

import logging

import requests
from django.utils import timezone

from dspace_api.client import (
    BLEDY_DSPACE,
    DSpaceApiError,
    DSpaceAuthError,
    DSpaceClient,
)
from dspace_api.models import Rejestr_Pol_DSpace

logger = logging.getLogger(__name__)

#: Limit czasu jednego zapytania HTTP przy pobieraniu rejestru (sekundy).
TIMEOUT_REJESTRU = 10


def adres_api(uczelnia):
    return (uczelnia.dspace_api_endpoint or "").strip().rstrip("/")


def zapisany_rejestr(uczelnia):
    """Zapisany rejestr pól uczelni albo ``None`` — także wtedy, gdy
    pobrano go z innego adresu API niż obecny."""
    if uczelnia.pk is None:
        return None
    rejestr = Rejestr_Pol_DSpace.objects.filter(uczelnia_id=uczelnia.pk).first()
    if rejestr is None or rejestr.adres_api != adres_api(uczelnia):
        return None
    return rejestr


def pobierz_rejestr(uczelnia):
    """Zaloguj się do DSpace danymi uczelni (gdy ma login API), pobierz
    rejestr metadanych i zapisz go w bazie.

    Zwraca ``(rejestr, blad_logowania)``. Odrzucone logowanie nie przekreśla
    pobrania: rejestr jest w DSpace zwykle publiczny, więc wtedy pobieramy
    go bez logowania, a błąd logowania (``DSpaceAuthError``) oddajemy
    wywołującemu do pokazania. Inne wyjątki z ``BLEDY_DSPACE`` lecą dalej;
    pusty rejestr to ``DSpaceApiError`` (nie zapisujemy go, bo zablokowałby
    każde mapowanie)."""
    blad_logowania = None
    try:
        pola = DSpaceClient(uczelnia).fetch_metadata_fields(
            timeout=TIMEOUT_REJESTRU, zaloguj=True
        )
    except DSpaceAuthError as e:
        blad_logowania = e
        pola = DSpaceClient(uczelnia).fetch_metadata_fields(timeout=TIMEOUT_REJESTRU)
    if not pola:
        raise DSpaceApiError("DSpace zwrócił pusty rejestr metadanych")
    rejestr, _ = Rejestr_Pol_DSpace.objects.update_or_create(
        uczelnia_id=uczelnia.pk,
        defaults={
            "adres_api": adres_api(uczelnia),
            "pola": sorted(pola),
            "pobrano": timezone.now(),
        },
    )
    return rejestr, blad_logowania


def rejestr_uczelni(uczelnia):
    """Zapisany rejestr pól; gdy go nie ma (np. instalacja sprzed tej
    funkcji) — pobrany z DSpace i zapisany."""
    return zapisany_rejestr(uczelnia) or pobierz_rejestr(uczelnia)[0]


def odswiez_z_komunikatem(request, uczelnia):
    """Pobierz rejestr na nowo i powiedz administratorowi, jak poszło
    (``messages``). Zwraca rejestr albo ``None``."""
    from django.contrib import messages

    try:
        rejestr, blad_logowania = pobierz_rejestr(uczelnia)
    except BLEDY_DSPACE as e:
        logger.warning(
            "DSpace: nie udało się pobrać rejestru metadanych uczelni %s",
            uczelnia.pk,
            exc_info=True,
        )
        messages.warning(
            request,
            f"Nie udało się pobrać rejestru pól z DSpace: {opis_bledu(e)}. "
            "Spróbuj ponownie przyciskiem „Autoryzuj ponownie” w zakładce DSpace.",
        )
        return None
    if blad_logowania is not None:
        messages.warning(
            request,
            f"{opis_bledu(blad_logowania)}. Rejestr metadanych jest publiczny, "
            f"więc pobrano go bez logowania ({liczba_pol(len(rejestr.pola))}), ale "
            "wysyłka prac do DSpace nie zadziała bez poprawnego logowania.",
        )
    elif uczelnia.dspace_api_username:
        messages.success(
            request,
            f"Zalogowano do DSpace, pobrano {liczba_pol(len(rejestr.pola))} "
            "z rejestru metadanych.",
        )
    else:
        messages.success(
            request,
            f"Połączono z DSpace, pobrano {liczba_pol(len(rejestr.pola))} "
            "z rejestru metadanych (bez logowania — nie podano loginu API).",
        )
    return rejestr


def opis_bledu(e):
    """Krótki, zrozumiały dla administratora powód nieudanej rozmowy
    z DSpace."""
    if isinstance(e, DSpaceAuthError):
        return "DSpace odrzucił logowanie — sprawdź login i hasło API"
    if isinstance(e, requests.Timeout):
        return "DSpace nie odpowiedział w wyznaczonym czasie"
    if isinstance(e, requests.ConnectionError):
        return "nie udało się połączyć z serwerem DSpace"
    if isinstance(e, requests.RequestException):
        return f"błąd połączenia z DSpace ({type(e).__name__})"
    return str(e)


def liczba_pol(n):
    """„1 pole”, „3 pola”, „444 pola”, „5 pól”."""
    if n == 1:
        return "1 pole"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} pola"
    return f"{n} pól"


def kiedy(rejestr):
    return timezone.localtime(rejestr.pobrano).strftime("%d.%m.%Y %H:%M")
