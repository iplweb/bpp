"""Przejście zalogowanego użytkownika na inną uczelnię (inną domenę).

W instalacji wielouczelnianej jedna baza obsługuje kilka uczelni pod różnymi
domenami (``Site`` → ``Uczelnia``). Ciasteczko sesji nie przechodzi między
domenami, więc bez tego modułu redaktor musiałby logować się na każdej
z osobna.

Przebieg (A — domena, na której konto jest zalogowane, B — docelowa):

0. **A, kliknięcie** (``zapisz_inicjacje``) — pozycja menu wysyła POST
   z CSRF. A zapisuje w SWOJEJ sesji jednorazowy nonce inicjacji (dla tej
   uczelni docelowej) i odsyła na B. To dowód, że przejście rozpoczął
   właściciel sesji A.
1. **B, start** (``ustaw_stan``) — B zapisuje w przeglądarce ciasteczko
   stanu (``__Host-``, HttpOnly): losowy stan + nonce inicjacji, i odsyła
   na A z hashem stanu i nonce.
2. **A, token** (``zuzyj_inicjacje`` + ``wystaw_token``) — tylko gdy nonce
   jest w sesji A (zużywany przy każdej próbie). Podpisany token ważny
   ``CZAS_WAZNOSCI`` s, związany z kontem, docelowym ``Site``, odciskiem
   hasła, ``last_login``, hashem stanu z kroku 1 i nonce inicjacji.
3. **B, potwierdzenie i logowanie** (``zrealizuj_token``) — podpis, czas,
   Site, **zgodność stanu i nonce z ciasteczkiem tej przeglądarki**, konto
   i uprawnienia. GET niczego nie loguje: pokazuje stronę „Zalogować jako
   <konto>?”; dopiero POST z CSRF domeny B („Przejdź”) sprawdza wszystko
   jeszcze raz i loguje. Ostatnia linia obrony — wymuszone przejście staje
   na stronie z cudzą nazwą konta. Gdy na B
   jest już zalogowane INNE konto (albo trwa „zaloguj jako”) — odmowa, bez
   podmiany. Token zużywa się atomowym warunkowym ``UPDATE`` ``last_login``
   (sztuczka z tokenów resetu hasła Django; bez tabeli i cache — w dev
   i testach cache to ``DummyCache``) — również wtedy, gdy któraś kontrola
   po poprawnym podpisie odmówi, żeby odrzucony token nie dał się użyć
   później.

Co to zamyka:

- **odnośnik z tokenem podesłany komuś** — jego przeglądarka nie ma
  ciasteczka stanu, z którym token wystawiono (krok 3), a próba zużywa token;
- **podesłany link startowy lub link do kroku 2** — sesja A odbiorcy nie ma
  nonce inicjacji, więc A nie wystawi tokenu (krok 2);
- **podejrzany hash stanu ofiary** — napastnik może wziąć na A token dla
  siebie z tym hashem, ale z WŁASNYM nonce; ciasteczko ofiary ma nonce
  ofiary, którego napastnik nie użyje (działa tylko w sesji ofiary na A);
- **link startowy z nonce napastnika** (ciasteczko ofiary dostaje nonce
  napastnika) — A odmawia, bo sesja ofiary nie ma tego nonce, i od razu
  odsyła przeglądarkę na B do ``przejscie_anuluj``, które kasuje ciasteczko
  stanu. Zanim ktoś zdąży użyć podejrzanego hasha, nie ma już do czego go
  dopasować. Tak samo przy każdej innej odmowie kroku 2 (także gdy ofiara
  nie jest zalogowana na A — wtedy hash nie zostaje w adresie logowania);
- **podmiana konta na B** (np. wspólny komputer) — krok 3 nie wylogowuje
  innego konta;
- **podrzucenie ciasteczka stanu z subdomeny** — prefiks ``__Host-``;
- **domeny spoza instalacji** — źródło i cel muszą być w ``ALLOWED_HOSTS``.

Parametr z tokenem nazywa się ``token`` — tę nazwę zamazują już listy pól
wrażliwych Sentry/GlitchTip i Rollbara. Ścieżka powrotu jedzie jako
``powrot`` (nie ``next`` — zagnieżdżone ``?next=`` blokuje
``MaliciousRequestBlockingMiddleware``). Reguła dostępu jest jedna
(``uczelnie_do_przejscia``) — korzystają z niej widoki i template tag menu.
"""

import hashlib
import logging
import re
import secrets
import time
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, SESSION_KEY, get_user
from django.core import signing
from django.http.request import validate_host
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.dateparse import parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme

logger = logging.getLogger(__name__)

SALT = "bpp.przejscie_miedzy_uczelniami"

#: Ważność tokenu w sekundach — wystarczy na jedno przekierowanie.
CZAS_WAZNOSCI = 60

#: Ważność stanu (ciasteczko na B) i inicjacji (sesja A): kroki 0 → 3 to
#: kilka automatycznych przekierowań, więc wystarczy krótki czas. Gdy sesja na
#: A wygasła w trakcie, przejście jest anulowane — trzeba kliknąć ponownie.
CZAS_WAZNOSCI_STANU = 120

#: Ile czasu (od wystawienia tokenu) jest na kliknięcie „Przejdź” na
#: stronie potwierdzenia. Nie dłużej niż ciasteczko stanu, bez którego i tak
#: nie przejdzie.
CZAS_NA_POTWIERDZENIE = 120

DOMYSLNY_BACKEND = "django.contrib.auth.backends.ModelBackend"

#: Parametr GET z tokenem (krok 2 → 3). Nazwa ``token`` jest zamazywana
#: w raportach błędów (``POLA_WRAZLIWE``, ``ROLLBAR["scrub_fields"]``).
PARAMETR_TOKENU = "token"
#: Parametr GET z hashem stanu (krok 1 → 2).
PARAMETR_STANU = "stan"
#: Parametr GET z nonce inicjacji (krok 0 → 1 → 2).
PARAMETR_INICJACJI = "inicjacja"
#: Parametr ze ścieżką powrotu (POST kroku 0 i GET kroków 1–2).
PARAMETR_POWROTU = "powrot"

#: Ciasteczko stanu na domenie docelowej. ``__Host-`` (tylko HTTPS): bez
#: ``Domain``, ``Path=/``, ``Secure`` — subdomena nie może go podrzucić.
CIASTECZKO_STANU = "__Host-bpp_przejscie"
#: To samo bez HTTPS (serwer deweloperski) — przeglądarka odrzuciłaby
#: ``__Host-`` bez ``Secure``.
CIASTECZKO_STANU_HTTP = "bpp_przejscie"

#: Klucz sesji A z rozpoczętymi przejściami: ``{nonce: [uczelnia_pk, czas]}``.
SESJA_INICJACJE = "bpp_przejscie_inicjacje"
#: Najwięcej naraz rozpoczętych przejść w jednej sesji (kilka kart).
MAKS_INICJACJI = 10

#: Dłuższej ścieżki powrotu nie przenosimy — wracamy wtedy na samą ścieżkę.
MAKS_DLUGOSC_POWROTU = 1000

#: ``Site.domain`` przyjmujemy tylko jako sam host (opcjonalnie z portem) —
#: walidowany jest dokładnie ten napis, który trafia do adresu przekierowania.
#: Bez portu: ``SiteResolutionMiddleware`` szuka ``Site`` po samym hoście,
#: więc domena z portem i tak nie rozwiązałaby się na tę uczelnię.
_DOMENA_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$", re.I)
_NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{20,100}$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


class OdmowaPrzejscia(Exception):
    """Przejście odrzucone; ``str(e)`` to powód do logów (nie dla UI)."""


class InneKontoZalogowane(OdmowaPrzejscia):
    """Na domenie docelowej jest już zalogowane inne konto — nie podmieniamy."""

    def __init__(self, powod, zalogowany):
        super().__init__(powod)
        self.zalogowany = zalogowany


def jest_sesja_loginas(request) -> bool:
    """Czy sesja to „zaloguj jako inny użytkownik” (django-loginas)."""
    from loginas.utils import is_impersonated_session

    return is_impersonated_session(request)


def jest_na_domenie_uczelni(request, uczelnia) -> bool:
    """Czy żądanie przyszło na domenę ``Site`` tej uczelni.

    Alias (np. host z ``DJANGO_BPP_HOSTNAMES`` bez własnego ``Site``,
    uczelnia z ``SITE_ID``) ma inne ciasteczko sesji niż domena z ``Site``,
    na którą wraca krok 2 — przejście z niego by się nie udało."""
    domena = getattr(getattr(uczelnia, "site", None), "domain", "") or ""
    host = request.get_host().split(":")[0]
    return bool(domena) and host == domena.split(":")[0]


def domena_dozwolona(site) -> bool:
    """Czy domena ``Site`` należy do tej instalacji (``ALLOWED_HOSTS``).

    Rekord uczelni z domeną spoza instalacji (literówka, wygasła domena)
    nie może być ani celem, ani źródłem przejścia."""
    domena = getattr(site, "domain", "") or ""
    if not _DOMENA_RE.fullmatch(domena):
        return False
    return validate_host(domena, settings.ALLOWED_HOSTS)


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
    - bez uczelni bieżącej (przy jednej uczelni lista jest więc pusta)
      i bez uczelni z domeną spoza ``ALLOWED_HOSTS``.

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
    return [u for u in qs if domena_dozwolona(u.site)]


def bezpieczna_sciezka(sciezka):
    """Ścieżka powrotu — tylko względna w obrębie domeny, inaczej ``/``.

    Odrzuca adresy bezwzględne, ``//host`` (protocol-relative), ``/\\host``,
    znaki sterujące i zbyt długie adresy.
    """
    if not sciezka or not isinstance(sciezka, str):
        return "/"
    if len(sciezka) > MAKS_DLUGOSC_POWROTU:
        return "/"
    if not sciezka.startswith("/") or sciezka.startswith(("//", "/\\")):
        return "/"
    if any(ord(znak) < 32 for znak in sciezka):
        return "/"
    if not url_has_allowed_host_and_scheme(sciezka, allowed_hosts=set()):
        return "/"
    return sciezka


def sciezka_powrotu(request):
    """Ścieżka powrotu z bieżącej strony dla menu: cały adres, a gdy za
    długi — sama ścieżka (bez parametrów)."""
    pelna = request.get_full_path()
    if len(pelna) <= MAKS_DLUGOSC_POWROTU:
        return pelna
    return bezpieczna_sciezka(request.path)


def _backend_z_sesji(request):
    backend = request.session.get(BACKEND_SESSION_KEY) or DOMYSLNY_BACKEND
    if backend not in settings.AUTHENTICATION_BACKENDS:
        return DOMYSLNY_BACKEND
    return backend


# --- Krok 0 i 2 (A): inicjacja w sesji ---


def zapisz_inicjacje(request, uczelnia_docelowa):
    """Krok 0 (A, po POST z CSRF): zapamiętaj w sesji jednorazowy nonce."""
    teraz = time.time()
    inicjacje = {
        nonce: wpis
        for nonce, wpis in request.session.get(SESJA_INICJACJE, {}).items()
        if teraz - wpis[1] <= CZAS_WAZNOSCI_STANU
    }
    # Najstarsze wypadają, gdy ktoś otworzył bardzo wiele kart naraz.
    while len(inicjacje) >= MAKS_INICJACJI:
        del inicjacje[min(inicjacje, key=lambda n: inicjacje[n][1])]
    nonce = secrets.token_urlsafe(32)
    inicjacje[nonce] = [uczelnia_docelowa.pk, teraz]
    request.session[SESJA_INICJACJE] = inicjacje
    return nonce


def poprawny_nonce(wartosc):
    return isinstance(wartosc, str) and bool(_NONCE_RE.fullmatch(wartosc))


def zuzyj_inicjacje(request, nonce, uczelnia_docelowa):
    """Krok 2 (A): czy ``nonce`` rozpoczęto w TEJ sesji dla tej uczelni.

    Nonce jest usuwany z sesji przy każdej próbie (także nieudanej)."""
    if not poprawny_nonce(nonce):
        return False
    inicjacje = dict(request.session.get(SESJA_INICJACJE, {}))
    wpis = inicjacje.pop(nonce, None)
    request.session[SESJA_INICJACJE] = inicjacje
    if wpis is None:
        return False
    uczelnia_pk, czas = wpis
    return (
        uczelnia_pk == uczelnia_docelowa.pk
        and time.time() - czas <= CZAS_WAZNOSCI_STANU
    )


# --- Krok 1 i 3 (B): stan w ciasteczku ---


def nazwa_ciasteczka_stanu(request):
    return CIASTECZKO_STANU if request.is_secure() else CIASTECZKO_STANU_HTTP


def hash_stanu(stan):
    return hashlib.sha256(stan.encode()).hexdigest()


def ustaw_stan(request, response, nonce):
    """Krok 1 (B): zapisz w ciasteczku losowy stan i nonce inicjacji;
    zwróć hash stanu."""
    stan = secrets.token_urlsafe(32)
    response.set_cookie(
        nazwa_ciasteczka_stanu(request),
        f"{stan}.{nonce}",
        max_age=CZAS_WAZNOSCI_STANU,
        path="/",
        secure=request.is_secure(),
        httponly=True,
        # Lax: ciasteczko wraca przy przekierowaniu z A (nawigacja GET).
        samesite="Lax",
    )
    return hash_stanu(stan)


def poprawny_hash_stanu(wartosc):
    return isinstance(wartosc, str) and bool(_HASH_RE.fullmatch(wartosc))


# --- Adresy ---


def adres_na_uczelni(request, uczelnia, sciezka, parametry):
    """Bezwzględny URL ``sciezka?parametry`` na domenie ``uczelnia``.

    Domena pochodzi wyłącznie z ``Site`` uczelni. Port bieżącego żądania
    przenosimy tylko przy ``DEBUG`` (serwer deweloperski) — na produkcji
    nagłówek Host nie współtworzy adresu, pod który jedzie token.
    """
    if not domena_dozwolona(uczelnia.site):
        raise OdmowaPrzejscia(f"domena spoza instalacji: {uczelnia.site.domain!r}")
    domena = uczelnia.site.domain
    if settings.DEBUG:
        host = request.get_host()
        if ":" in host and ":" not in domena:
            domena = f"{domena}:{host.rsplit(':', 1)[1]}"
    return f"{request.scheme}://{domena}{sciezka}?{urlencode(parametry)}"


# --- Token ---


def _odcisk_hasla(user):
    """Odcisk hasła konta do tokenu — nie sam hash sesji (token bywa
    widoczny w logach serwera WWW, jego treść nie jest szyfrowana)."""
    return salted_hmac(SALT, user.get_session_auth_hash()).hexdigest()


def wystaw_token(request, uczelnia_docelowa, sciezka, stan_hash, nonce):
    """Krok 2 (A): podpisany token dla ``request.user`` na
    ``uczelnia_docelowa``, związany ze stanem przeglądarki i inicjacją."""
    user = request.user
    payload = {
        "u": user.pk,
        "s": uczelnia_docelowa.site_id,
        "b": _backend_z_sesji(request),
        "h": _odcisk_hasla(user),
        "ll": user.last_login.isoformat() if user.last_login else None,
        "st": stan_hash,
        "i": nonce,
        "n": bezpieczna_sciezka(sciezka),
    }
    return signing.dumps(payload, salt=SALT)


def _odczytaj_payload(token, max_age):
    if not token or not isinstance(token, str):
        raise OdmowaPrzejscia("brak tokenu")
    try:
        payload = signing.loads(token, salt=SALT, max_age=max_age)
    except signing.SignatureExpired as e:
        raise OdmowaPrzejscia("token wygasł") from e
    except signing.BadSignature as e:
        raise OdmowaPrzejscia("nieprawidłowy podpis tokenu") from e
    if not isinstance(payload, dict):
        raise OdmowaPrzejscia("nieprawidłowa treść tokenu")
    return payload


def _sprawdz_stan(request, payload):
    stan, _, nonce = request.COOKIES.get(nazwa_ciasteczka_stanu(request), "").partition(
        "."
    )
    if not stan or not nonce:
        raise OdmowaPrzejscia(
            "brak ciasteczka stanu — odnośnik otwarty w innej przeglądarce "
            "niż ta, która rozpoczęła przejście"
        )
    zgodny_stan = constant_time_compare(hash_stanu(stan), payload.get("st") or "")
    zgodny_nonce = constant_time_compare(nonce, payload.get("i") or "")
    if not (zgodny_stan and zgodny_nonce):
        raise OdmowaPrzejscia(
            "token nie pasuje do stanu tej przeglądarki (odnośnik wystawiony "
            "w innej przeglądarce)"
        )


def _sprawdz_konto(request, payload):
    """Konto z tokenu — istnieje, aktywne, to samo hasło, ma dostęp do
    uczelni z tego żądania."""
    from bpp.models import BppUser

    user = BppUser.objects.filter(pk=payload.get("u")).first()
    if user is None:
        raise OdmowaPrzejscia(f"konto {payload.get('u')} nie istnieje")
    if not user.is_active:
        raise OdmowaPrzejscia(f"konto {user.username} jest nieaktywne")
    if not constant_time_compare(_odcisk_hasla(user), payload.get("h") or ""):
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


def _konto_w_sesji(request):
    """Konto zalogowane w sesji tego żądania — z SAMEJ sesji, nie
    z ``request.user`` (podgląd „jako gość” podmienia ``request.user`` na
    anonimowego, a sesja dalej należy do konta).

    ``get_user`` czyta sesję tak jak middleware uwierzytelniania: sesja
    konta zablokowanego, usuniętego albo po zmianie hasła jest martwa
    i nie blokuje przejścia."""
    if request.session.get(SESSION_KEY) is None:
        return None
    konto = get_user(request)
    return str(konto.pk) if konto.is_authenticated else None


def _sprawdz_sesje_docelowa(request, user):
    """Nie podmieniamy konta już zalogowanego na B ani sesji „zaloguj jako”."""
    from bpp.models import BppUser

    if jest_sesja_loginas(request):
        raise InneKontoZalogowane(
            "na domenie docelowej trwa sesja „zaloguj jako”",
            BppUser.objects.filter(pk=_konto_w_sesji(request)).first(),
        )
    w_sesji = _konto_w_sesji(request)
    if w_sesji is not None and w_sesji != str(user.pk):
        obecny = BppUser.objects.filter(pk=w_sesji).first()
        raise InneKontoZalogowane(
            f"na domenie docelowej zalogowane inne konto "
            f"({getattr(obecny, 'username', w_sesji)}), przejście dla "
            f"{user.username}",
            obecny,
        )


def _zuzyj_token(payload) -> bool:
    """Jednorazowość: warunkowy UPDATE przejdzie tylko dla pierwszego użycia.

    Każde zalogowanie (także to po przejściu, przez ``update_last_login``)
    zmienia ``last_login``, więc ten sam token drugi raz już nie pasuje —
    także przy dwóch równoległych żądaniach (UPDATE jest atomowy).
    """
    konto = _konto_z_niezuzytym_tokenem(payload)
    return konto is not None and konto.update(last_login=timezone.now()) == 1


def _konto_z_niezuzytym_tokenem(payload):
    """QuerySet konta z tokenu, o ile ``last_login`` jest wciąż ten sam co
    przy wystawieniu (token niezużyty); ``None`` przy złym formacie."""
    from bpp.models import BppUser

    ll = payload.get("ll")
    konto = BppUser.objects.filter(pk=payload.get("u"))
    if ll is None:
        return konto.filter(last_login__isnull=True)
    data = parse_datetime(ll) if isinstance(ll, str) else None
    if data is None:
        return None
    return konto.filter(last_login=data)


def _juz_zalogowany_tym_kontem(request, payload) -> bool:
    return _konto_w_sesji(request) == str(payload.get("u")) and not (
        jest_sesja_loginas(request)
    )


def zrealizuj_token(request, token, zuzyj=True):
    """Krok 3 (B): sprawdź (i zużyj) token na domenie docelowej.

    ``zuzyj=False`` — tylko sprawdzenie przed stroną potwierdzenia (token
    musi być świeży: ``CZAS_WAZNOSCI``); ``zuzyj=True`` — po kliknięciu
    „Przejdź” (``CZAS_NA_POTWIERDZENIE``), z atomowym zużyciem.

    Zwraca ``(user, backend, sciezka)``; ``user is None`` znaczy, że ta
    przeglądarka jest już zalogowana na B tym kontem (np. odświeżenie,
    przycisk „wstecz”) — wystarczy przekierować. Przy każdej niezgodności
    rzuca ``OdmowaPrzejscia``; token z poprawnym podpisem i Site jest wtedy
    i tak zużywany, żeby odrzucony odnośnik nie zadziałał później.
    """
    payload = _odczytaj_payload(
        token, CZAS_NA_POTWIERDZENIE if zuzyj else CZAS_WAZNOSCI
    )
    sciezka = bezpieczna_sciezka(payload.get("n"))

    site = getattr(request, "site", None)
    if site is None or site.pk != payload.get("s"):
        raise OdmowaPrzejscia(
            f"token wystawiono dla Site {payload.get('s')}, "
            f"użyto na {getattr(site, 'pk', None)}"
        )

    uczelnia = getattr(request, "_uczelnia", None)
    if uczelnia is None or not jest_na_domenie_uczelni(request, uczelnia):
        raise OdmowaPrzejscia(
            f"token użyty pod adresem {request.get_host()!r} spoza domeny uczelni"
        )

    if _juz_zalogowany_tym_kontem(request, payload):
        _zuzyj_token(payload)
        return None, None, sciezka

    try:
        _sprawdz_stan(request, payload)
        user = _sprawdz_konto(request, payload)
        _sprawdz_sesje_docelowa(request, user)
    except OdmowaPrzejscia:
        _zuzyj_token(payload)
        raise

    backend = payload.get("b") or DOMYSLNY_BACKEND
    if backend not in settings.AUTHENTICATION_BACKENDS:
        backend = DOMYSLNY_BACKEND

    if not zuzyj:
        konto = _konto_z_niezuzytym_tokenem(payload)
        if konto is None or not konto.exists():
            raise OdmowaPrzejscia(f"konto {user.username}: token już użyty")
    elif not _zuzyj_token(payload):
        raise OdmowaPrzejscia(
            f"konto {user.username}: token już użyty albo konto zalogowało "
            "się w międzyczasie"
        )
    return user, backend, sciezka


def odrzuc_token(request, token):
    """„Anuluj” na stronie potwierdzenia: zużyj token (jeśli ma poprawny
    podpis i jest dla tej domeny), nikogo nie logując."""
    try:
        payload = _odczytaj_payload(token, CZAS_NA_POTWIERDZENIE)
    except OdmowaPrzejscia:
        return  # nieważny token — nie ma czego zużywać
    site = getattr(request, "site", None)
    if site is not None and site.pk == payload.get("s"):
        _zuzyj_token(payload)
