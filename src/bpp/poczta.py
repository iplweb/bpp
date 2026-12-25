"""Wysyłka maili w imieniu konkretnej uczelni (FD#672).

W instalacji wielouczelnianej każda uczelnia może mieć własnego nadawcę
(``DEFAULT_FROM_EMAIL_<SKROT>``), własny adres dla maili do administratorów
(``SERVER_EMAIL_<SKROT>``) i własny serwer SMTP (``EMAIL_URL_<SKROT>``).
Gdy zmiennej z sufiksem nie ma, obowiązuje ustawienie ogólne
(``DEFAULT_FROM_EMAIL``, ``SERVER_EMAIL``, ``EMAIL_URL``).

Serwer i nadawca muszą do siebie pasować: np. konektor Microsoft 365
uczelni przyjmie tylko nadawcę z jej domeny, a relay Google Workspace
iplweb — tylko z domeny iplweb.pl. Dlatego ``EMAIL_URL_<SKROT>`` ustawia
się razem z ``DEFAULT_FROM_EMAIL_<SKROT>``.

Funkcje przyjmują ``uczelnia=None`` (brak kontekstu uczelni — zadanie
w tle, polecenie CLI) i wtedy używają ustawień ogólnych.
"""

import logging
from email.utils import parseaddr

from django.conf import settings
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends import smtp
from templated_email import get_connection as templated_get_connection

from django_bpp.poczta_env import sufiks_dla_skrotu

logger = logging.getLogger(__name__)


def _poczta_uczelni():
    return getattr(settings, "POCZTA_UCZELNI", {})


def _sufiks_uczelni(uczelnia):
    """Sufiks zmiennych uczelni albo ``None``.

    Dwa różne skróty mogą dać ten sam sufiks (``UL-LEK`` i ``UL LEK``).
    Wtedy żadna z tych uczelni nie dostaje ustawień z sufiksem — inaczej
    jedna wysyłałaby maile (także linki resetu hasła) z nadawcą i przez
    serwer drugiej.
    """
    if uczelnia is None:
        return None
    sufiks = sufiks_dla_skrotu(uczelnia.skrot)
    if sufiks is None or sufiks not in _poczta_uczelni():
        return None

    from bpp.models import Uczelnia

    skroty = Uczelnia.global_objects.values_list("skrot", flat=True)
    if sum(1 for s in skroty if sufiks_dla_skrotu(s) == sufiks) > 1:
        logger.error(
            "FD#672: kilka uczelni ma skrót dający sufiks %s — ustawienia "
            "poczty z tym sufiksem są pomijane, obowiązują ogólne.",
            sufiks,
        )
        return None
    return sufiks


def _ustawienia_uczelni(uczelnia):
    sufiks = _sufiks_uczelni(uczelnia)
    return {} if sufiks is None else _poczta_uczelni()[sufiks]


def nadawca(uczelnia):
    """Adres nadawcy maili do użytkowników (``DEFAULT_FROM_EMAIL[_<SKROT>]``)."""
    return _ustawienia_uczelni(uczelnia).get(
        "DEFAULT_FROM_EMAIL", settings.DEFAULT_FROM_EMAIL
    )


def adres_administratora_oai(uczelnia):
    """Publiczny adres administratora dla ``Identify`` (OAI-PMH go wymaga).

    Wspólny dla ``/oai/`` i ``/cerif-oai/``. Sam adres, bez nazwy nadawcy:
    schemat OAI-PMH nie dopuszcza postaci ``BPP <bpp@example.org>``.
    """
    kandydaci = [
        getattr(settings, "CERIF_EXPORT_ADMIN_EMAIL", ""),
        *(adres for _, adres in settings.ADMINS),
        # FD#672: nadawca tej uczelni (``DEFAULT_FROM_EMAIL_<SKROT>``), gdy jest.
        nadawca(uczelnia),
    ]
    return next(filter(None, (parseaddr(k)[1] for k in kandydaci)), "")


def nadawca_serwera(uczelnia):
    """Adres nadawcy maili do administratorów (``SERVER_EMAIL[_<SKROT>]``)."""
    return _ustawienia_uczelni(uczelnia).get("SERVER_EMAIL", settings.SERVER_EMAIL)


class SMTPUczelniBackend(smtp.EmailBackend):
    """Backend SMTP, który parametry serwera uczelni czyta z ``settings``.

    Do backendu (a na produkcji — do argumentów zadania Celery) trafia tylko
    ``bpp_sufiks``, nie login ani hasło: argumenty zadań Celery widać
    w zdarzeniach monitoringu (``task-received``, Flower).
    """

    def __init__(self, bpp_sufiks=None, **kwargs):
        if bpp_sufiks:
            ustawienia = _poczta_uczelni().get(bpp_sufiks, {})
            if "POLACZENIE" not in ustawienia:
                # Proces wysyłający ma inne środowisko niż ten, który
                # zlecił wysyłkę — nie wysyłamy przez serwer ogólny z nadawcą
                # uczelni (i tak zostałby odrzucony).
                raise ImproperlyConfigured(
                    f"Brak EMAIL_URL_{bpp_sufiks} w procesie wysyłającym pocztę"
                )
            kwargs.update(ustawienia["POLACZENIE"])
        super().__init__(**kwargs)
        # Przez serwer uczelni idą maile z jej własnym nadawcą: ogólny adres
        # odpowiedzi mógłby należeć do innej uczelni.
        self.odpowiedz_do = "" if bpp_sufiks else settings.EMAIL_REPLY_TO

    def send_messages(self, email_messages):
        """Dopisuje ``EMAIL_REPLY_TO`` mailom bez własnego adresu odpowiedzi.

        Tutaj, bo tędy przechodzą wszystkie maile: z kolejki Celery i te,
        które ją omijają (reset hasła).
        """
        if self.odpowiedz_do:
            for wiadomosc in email_messages:
                naglowki = {nazwa.lower() for nazwa in wiadomosc.extra_headers}
                if not wiadomosc.reply_to and "reply-to" not in naglowki:
                    wiadomosc.reply_to = [self.odpowiedz_do]
        return super().send_messages(email_messages)


def polaczenie(uczelnia, fail_silently=False):
    """Połączenie z serwerem SMTP uczelni albo ``None`` (= połączenie
    domyślne z ``EMAIL_URL``).

    Klasa backendu zostaje ogólna (``EMAIL_BACKEND``; na produkcji kolejka
    Celery, która przekazuje ``bpp_sufiks`` do ``SMTPUczelniBackend``).
    """
    sufiks = _sufiks_uczelni(uczelnia)
    if sufiks is None or "POLACZENIE" not in _poczta_uczelni()[sufiks]:
        return None
    return mail.get_connection(fail_silently=fail_silently, bpp_sufiks=sufiks)


KOLEJKA_POCZTY = "bpp.poczta_kolejka.KolejkaPocztyBackend"


def kolejka_poczty_wlaczona():
    """Czy maile idą przez kolejkę Celery (``djcelery_email``, produkcja).

    Treść wiadomości trafia wtedy do argumentów zadania — widać ją w brokerze,
    zdarzeniach monitoringu (Flower) i przy ponowieniach zadania.
    """
    return settings.EMAIL_BACKEND == KOLEJKA_POCZTY


def polaczenie_bez_kolejki(uczelnia):
    """Połączenie wysyłające od razu, z pominięciem kolejki Celery.

    Dla maili z sekretami w treści (link resetu hasła) wysyłanych z workera:
    zwykłe ``polaczenie`` na produkcji wrzuciłoby całą treść z powrotem do
    kolejki. Serwer i nadawca — jak w ``polaczenie`` (``bpp_sufiks``).
    """
    backend = settings.CELERY_EMAIL_BACKEND if kolejka_poczty_wlaczona() else None
    kwargs = {}
    sufiks = _sufiks_uczelni(uczelnia)
    if sufiks is not None and "POLACZENIE" in _poczta_uczelni()[sufiks]:
        kwargs["bpp_sufiks"] = sufiks
    return mail.get_connection(backend=backend, **kwargs)


def wyslij_szablon(uczelnia, template_name, recipient_list, context, headers=None):
    """``send_templated_mail`` z nadawcą i serwerem uczelni."""
    return templated_get_connection().send(
        template_name,
        nadawca(uczelnia),
        recipient_list,
        context,
        headers=headers,
        connection=polaczenie(uczelnia),
    )


def _adresy(lista):
    # ``ADMINS`` w BPP to lista par (imię, adres) z ``getaddresses``;
    # Django 6 dopuszcza też same adresy.
    return [a if isinstance(a, str) else a[1] for a in lista]


def mail_admins_uczelni(uczelnia, subject, message, fail_silently=False):
    """``django.core.mail.mail_admins`` z nadawcą i serwerem uczelni."""
    if not settings.ADMINS:
        return
    wlasne_polaczenie = polaczenie(uczelnia, fail_silently=fail_silently)
    wiadomosc = mail.EmailMultiAlternatives(
        f"{settings.EMAIL_SUBJECT_PREFIX}{subject}",
        message,
        nadawca_serwera(uczelnia),
        _adresy(settings.ADMINS),
        connection=wlasne_polaczenie,
    )
    # Django 6.1: ``fail_silently`` razem z ``connection`` to TypeError —
    # połączenie uczelni dostało tę flagę już przy tworzeniu.
    wiadomosc.send(fail_silently=fail_silently and wlasne_polaczenie is None)
