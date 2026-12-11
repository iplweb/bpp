"""E-maile o zgłoszeniach osiągnięć artystycznych."""

import logging
import smtplib

from django.urls import reverse

from bpp.core import zgloszenia_publikacji_emails
from bpp.models import Uczelnia
from bpp.poczta import wyslij_szablon

logger = logging.getLogger(__name__)

#: Błędy wysyłki, przy których zgłoszenie i tak zostaje zapisane.
BLEDY_POCZTY = (smtplib.SMTPException, OSError)


def _adres(request, sciezka):
    return request.build_absolute_uri(sciezka)


def powiadom_redakcje(request, obj):
    """Nowe (albo poprawione) zgłoszenie — do obsługi zgłoszeń publikacji
    (grupa „zgłoszenia publikacji”, a gdy pusta — redaktorzy).

    Zwraca ``False``, gdy wysyłka się nie udała (błąd jest w logu)."""
    odbiorcy = list(zgloszenia_publikacji_emails())
    if not odbiorcy:
        return True
    try:
        wyslij_szablon(
            Uczelnia.objects.get_for_request(request),
            "nowe_osiagniecie_artystyczne",
            odbiorcy,
            {
                "object": obj,
                "url_redakcji": _adres(
                    request,
                    reverse(
                        "admin:osiagniecia_artystyczne_osiagniecie_artystyczne_change",
                        args=(obj.pk,),
                    ),
                ),
            },
            headers={"reply-to": obj.zglosil.email} if obj.zglosil else None,
        )
    except BLEDY_POCZTY:
        logger.exception("Nie wysłano powiadomienia o zgłoszeniu osiągnięcia")
        return False
    return True


def powiadom_zglaszajacego(request, obj, szablon):
    """Zgłoszenie zaakceptowane / zwrócone / odrzucone — do zgłaszającego.

    Zwraca ``True`` (wysłano), ``False`` (błąd wysyłki, jest w logu) albo
    ``None`` (zgłaszający nie ma adresu e-mail)."""
    if obj.zglosil is None or not obj.zglosil.email:
        return None
    try:
        wyslij_szablon(
            Uczelnia.objects.get_for_request(request),
            szablon,
            [obj.zglosil.email],
            {
                "object": obj,
                "url_rekordu": _adres(request, obj.get_absolute_url()),
                "url_edycji": _adres(
                    request,
                    reverse("osiagniecia_artystyczne:edycja", args=(obj.pk,)),
                ),
            },
        )
    except BLEDY_POCZTY:
        logger.exception("Nie wysłano wiadomości do zgłaszającego osiągnięcie")
        return False
    return True
