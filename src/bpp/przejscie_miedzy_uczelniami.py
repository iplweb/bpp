"""Przejście zalogowanego użytkownika na inną uczelnię (inną domenę).

W instalacji wielouczelnianej jedna baza obsługuje kilka uczelni pod różnymi
domenami (``Site`` → ``Uczelnia``). Ciasteczko sesji nie przechodzi między
domenami, więc bez tego modułu redaktor musiałby logować się na każdej
z osobna.

Przebieg:

1. Domena A (``wystaw_token``) — podpisany token ważny ``CZAS_WAZNOSCI``
   sekund, związany z kontem, docelowym ``Site``, hashem sesji (hasłem) i
   ``last_login`` konta.
2. Domena B (``zrealizuj_token``) — weryfikacja podpisu, czasu, Site, konta
   i uprawnień, a na końcu atomowe „zużycie” tokenu: warunkowy ``UPDATE``
   ``last_login`` udaje się tylko raz (ta sama sztuczka, co w tokenach
   resetu hasła Django). Nie trzeba tabeli ani cache — w dev/testach
   ``CACHES["default"]`` to ``DummyCache``.

Reguła dostępu jest jedna (``uczelnie_do_przejscia``) — korzystają z niej
widoki i template tag menu.
"""

import logging

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY
from django.core import signing
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.dateparse import parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme

logger = logging.getLogger(__name__)

SALT = "bpp.przejscie_miedzy_uczelniami"

#: Ważność tokenu w sekundach — wystarczy na jedno przekierowanie.
CZAS_WAZNOSCI = 60

DOMYSLNY_BACKEND = "django.contrib.auth.backends.ModelBackend"

#: Parametr GET z tokenem na endpoincie domeny docelowej.
PARAMETR_TOKENU = "t"


class OdmowaPrzejscia(Exception):
    """Przejście odrzucone; ``str(e)`` to powód do logów (nie dla UI)."""


def jest_sesja_loginas(request) -> bool:
    """Czy sesja to „zaloguj jako inny użytkownik” (django-loginas)."""
    from loginas.utils import is_impersonated_session

    return is_impersonated_session(request)


def uczelnie_do_przejscia(user, biezaca_uczelnia=None):
    """Uczelnie, na które ``user`` może przejść bez ponownego logowania.

    - tylko aktywne konta redakcyjne (``is_staff``) i superużytkownicy —
      zwykłe konta (autorzy) nie dostają tej funkcji;
    - superużytkownik: wszystkie uczelnie;
    - konto z ``accessible_uczelnie``: tylko te uczelnie;
    - konto staff bez przypisanych uczelni: wszystkie — ta sama zasada co
      ``SiteResolutionMiddleware`` / ``ma_dostep_do_uczelni`` (konta są
      wspólne, więc taka osoba i tak zaloguje się na innej domenie tym
      samym hasłem);
    - bez uczelni bieżącej (przy jednej uczelni lista jest więc pusta).

    Uczelnie w koszu pomija manager ``Uczelnia.objects``.
    """
    from bpp.models import Uczelnia

    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return []
    if not (user.is_staff or user.is_superuser):
        return []

    qs = Uczelnia.objects.select_related("site").order_by("nazwa")
    if biezaca_uczelnia is not None:
        qs = qs.exclude(pk=biezaca_uczelnia.pk)
    if not user.is_superuser:
        dostepne = list(user.accessible_uczelnie.values_list("pk", flat=True))
        if dostepne:
            qs = qs.filter(pk__in=dostepne)
    return list(qs)


def bezpieczna_sciezka(sciezka):
    """Ścieżka powrotu — tylko względna w obrębie domeny, inaczej ``/``.

    Odrzuca adresy bezwzględne, ``//host`` (protocol-relative), ``/\\host``
    i znaki sterujące — w tokenie i tak nie ma żadnej domeny poza ``Site``.
    """
    if not sciezka or not isinstance(sciezka, str):
        return "/"
    if not sciezka.startswith("/") or sciezka.startswith(("//", "/\\")):
        return "/"
    if any(ord(znak) < 32 for znak in sciezka):
        return "/"
    if not url_has_allowed_host_and_scheme(sciezka, allowed_hosts=set()):
        return "/"
    return sciezka


def _backend_z_sesji(request):
    backend = request.session.get(BACKEND_SESSION_KEY) or DOMYSLNY_BACKEND
    if backend not in settings.AUTHENTICATION_BACKENDS:
        return DOMYSLNY_BACKEND
    return backend


def wystaw_token(request, uczelnia_docelowa, sciezka):
    """Podpisany token przejścia dla ``request.user`` na ``uczelnia_docelowa``."""
    user = request.user
    zrodlo = getattr(request, "site", None)
    payload = {
        "u": user.pk,
        "s": uczelnia_docelowa.site_id,
        "z": getattr(zrodlo, "pk", None),
        "b": _backend_z_sesji(request),
        "h": user.get_session_auth_hash(),
        "ll": user.last_login.isoformat() if user.last_login else None,
        "n": bezpieczna_sciezka(sciezka),
    }
    return signing.dumps(payload, salt=SALT)


def adres_docelowy(request, uczelnia_docelowa, token):
    """Bezwzględny URL endpointu przejścia na domenie uczelni docelowej.

    Domena pochodzi wyłącznie z ``Site`` uczelni docelowej. Port bieżącego
    żądania (np. serwer deweloperski) jest przenoszony, gdy ``Site.domain``
    nie ma własnego.
    """
    from urllib.parse import urlencode

    from django.urls import reverse

    domena = uczelnia_docelowa.site.domain
    host = request.get_host()
    if ":" in host and ":" not in domena:
        domena = f"{domena}:{host.rsplit(':', 1)[1]}"
    sciezka = reverse("przejscie_z_uczelni")
    zapytanie = urlencode({PARAMETR_TOKENU: token})
    return f"{request.scheme}://{domena}{sciezka}?{zapytanie}"


def _odczytaj_payload(token):
    if not token:
        raise OdmowaPrzejscia("brak tokenu")
    try:
        return signing.loads(token, salt=SALT, max_age=CZAS_WAZNOSCI)
    except signing.SignatureExpired as e:
        raise OdmowaPrzejscia("token wygasł") from e
    except signing.BadSignature as e:
        raise OdmowaPrzejscia("nieprawidłowy podpis tokenu") from e


def _sprawdz_konto(request, payload):
    """Konto z tokenu — istnieje, aktywne, to samo hasło, ma dostęp do
    uczelni z tego żądania."""
    from bpp.models import BppUser

    user = BppUser.objects.filter(pk=payload.get("u")).first()
    if user is None:
        raise OdmowaPrzejscia(f"konto {payload.get('u')} nie istnieje")
    if not user.is_active:
        raise OdmowaPrzejscia(f"konto {user.username} jest nieaktywne")
    if not constant_time_compare(user.get_session_auth_hash(), payload.get("h", "")):
        raise OdmowaPrzejscia(
            f"konto {user.username}: zmieniono hasło po wystawieniu tokenu"
        )

    uczelnia = getattr(request, "_uczelnia", None)
    dostepne = {u.pk for u in uczelnie_do_przejscia(user)}
    if uczelnia is None or uczelnia.pk not in dostepne:
        raise OdmowaPrzejscia(
            f"konto {user.username} nie ma dostępu do uczelni "
            f"{getattr(uczelnia, 'skrot', None)}"
        )
    return user


def _zuzyj_token(user, payload):
    """Jednorazowość: warunkowy UPDATE przejdzie tylko dla pierwszego użycia.

    Każde zalogowanie (także to po przejściu, przez ``update_last_login``)
    zmienia ``last_login``, więc ten sam token drugi raz już nie pasuje —
    także przy dwóch równoległych żądaniach (UPDATE jest atomowy).
    """
    from bpp.models import BppUser

    ll = payload.get("ll")
    konto = BppUser.objects.filter(pk=user.pk)
    if ll is None:
        konto = konto.filter(last_login__isnull=True)
    else:
        konto = konto.filter(last_login=parse_datetime(ll))
    if konto.update(last_login=timezone.now()) != 1:
        raise OdmowaPrzejscia(
            f"konto {user.username}: token już użyty albo konto zalogowało "
            "się w międzyczasie"
        )


def zrealizuj_token(request, token):
    """Sprawdź i zużyj token na domenie docelowej.

    Zwraca ``(user, backend, sciezka)``; przy każdej niezgodności rzuca
    ``OdmowaPrzejscia``. Token zużywa się dopiero po przejściu wszystkich
    kontroli.
    """
    payload = _odczytaj_payload(token)

    site = getattr(request, "site", None)
    if site is None or site.pk != payload.get("s"):
        raise OdmowaPrzejscia(
            f"token wystawiono dla Site {payload.get('s')}, "
            f"użyto na {getattr(site, 'pk', None)}"
        )

    user = _sprawdz_konto(request, payload)

    backend = payload.get("b") or DOMYSLNY_BACKEND
    if backend not in settings.AUTHENTICATION_BACKENDS:
        backend = DOMYSLNY_BACKEND

    _zuzyj_token(user, payload)
    return user, backend, bezpieczna_sciezka(payload.get("n"))
