"""Cache HTTP publicznych stron przeglądania — wyłącznie dla anonimów.

DLACZEGO NIE ``django.views.decorators.cache.cache_page``
=========================================================

BPP jest systemem WIELO-UCZELNIANYM (multi-hosted): jeden proces Django
obsługuje wiele domen. ``bpp.middleware.SiteResolutionMiddleware``
rozstrzyga ``Host`` → ``Site`` → ``Uczelnia`` i ustawia
``request._uczelnia``, a każdy publiczny widok przeglądania filtruje
dane przez tę uczelnię (``scope_rekord_do_uczelni``,
``scope_jednostki_do_uczelni``). Innymi słowy: TA SAMA ścieżka URL daje
RÓŻNE treści pod różnymi domenami.

Klucz ``cache_page`` powstaje z metody, pełnej ścieżki URL i nagłówków
wymienionych w ``Vary``. ``Host`` NIE trafia tam domyślnie. Bez jawnego
``Vary: Host`` cache zaserwowałby treść uczelni A pod domeną uczelni B —
wyciek danych między instytucjami.

Ten dekorator wstawia hosta do klucza JAWNIE (patrz ``_klucz``), a nie
przez ``Vary``. Dzięki temu izolacja nie zależy od tego, czy jakiś inny
dekorator, middleware albo reverse proxy po drodze nadpisze ``Vary``.

DLACZEGO NIE ``Vary: Cookie``
=============================

Standardowa recepta na „nie serwuj zalogowanemu cache'a anonima" to
``Vary: Cookie``. W BPP byłaby bezużyteczna: praktycznie każdy
odwiedzający dostaje jakieś ciasteczko (``cookielaw``, sesja,
``csrftoken``), więc każdy miałby własny klucz i hit-rate spadłby do
zera. Zamiast tego bramkujemy JAWNIE na ``request.user.is_anonymous`` —
zalogowany nigdy z tego cache'a nie czyta i nigdy do niego nie pisze.

BEZPIECZNIKI
============

* tylko ``GET``/``HEAD``, tylko odpowiedzi ``200``, tylko nie-streaming,
* nie zapisujemy odpowiedzi ustawiającej ciasteczka — zamrożony w
  cache'u ``Set-Cookie`` byłby współdzielony przez wszystkich,
* nie zapisujemy treści zawierającej token CSRF (``_ZAWIERA_CSRF``);
  współdzielony token to realna dziura. Strony ``browse/autor.html``,
  ``browse/jednostka.html``, ``browse/zrodlo.html`` i
  ``browse/uczelnia.html`` SĄ objęte cache'em — ich formularz „szukaj
  publikacji" celuje w ``BuildSearch``; token CSRF dla niego dosyła
  w locie skrypt ``token-wyszukiwania.js`` (endpoint
  ``token_build_search``, ``never_cache`` — patrz docstring
  ``BuildSearch``), więc szablony nie renderują ``{% csrf_token %}`` i nie
  niosą sekretu. Bezpiecznik zostaje jako defense-in-depth: gdyby ktoś
  dodał do któregoś cache'owanego szablonu formularz stanowego widoku z
  tokenem, ta strona po cichu wypadnie z cache'a zamiast współdzielić
  cudzy sekret,
* ``Cache-Control: private, no-cache`` na wyjściu, żeby nginx/CDN nie
  zrobiły drugiej, niebramkowanej kopii.

INWALIDACJA I TTL
=================

Klucz zawiera numer generacji (``_generacja``) trzymany w cache'u.
``bpp.apps.BppConfig.ready`` podpina ``uniewaznij_cache_publiczny`` pod
``post_save``/``post_delete`` modeli redagowanych w adminie, więc zapis
publikacji unieważnia cache NATYCHMIAST (bez enumerowania kluczy).

``DOMYSLNY_TTL`` jest tylko siatką bezpieczeństwa na zmiany, których
sygnały nie łapią: ``QuerySet.update()``, ``bulk_create``, importery
masowe i triggery SQL. Stąd 10 minut, a nie doba z
``CACHE_MIDDLEWARE_SECONDS``.

STATYSTYKI
==========

Każde trafienie i chybienie zwiększa dzienny licznik w cache'u (per host),
a każde unieważnienie — licznik z nazwą modelu, który je wywołał. Podgląd:
``manage.py cache_publiczny_statystyki``. Odpowiada na pytanie, czy cache
w ogóle trafia i co go najczęściej kasuje (generacja jest wspólna dla
wszystkich uczelni na serwerze).
"""

import contextvars
import datetime
import hashlib
import logging
from contextlib import contextmanager
from functools import partial, wraps
from uuid import uuid4

from django.conf import settings
from django.contrib.messages import get_messages
from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse, HttpResponseNotModified
from django.utils.cache import patch_cache_control

from bpp.okolicznosci import do_klucza_cache as okolicznosc_do_klucza_cache
from django_bpp.csp import NAGLOWEK_DODATKOW
from django_bpp.jezyk import jezyk_do_klucza_cache
from django_bpp.minifikacja import ZMINIFIKOWANA, minifikuj_odpowiedz

logger = logging.getLogger(__name__)

#: Górna granica nieświeżości dla zmian, których sygnały nie widzą
#: (``QuerySet.update``, ``bulk_create``, importery, triggery SQL).
DOMYSLNY_TTL = 600

PREFIKS = "bpp-pub-cache:v1"

_KLUCZ_GENERACJI = f"{PREFIKS}:generacja"

#: Prefiks dziennych liczników (patrz ``zlicz``).
PREFIKS_STATYSTYK = f"{PREFIKS}:stat"

#: Jak długo trzymamy dzienne liczniki.
TTL_STATYSTYK = 35 * 24 * 3600

HIT = "hit"
MISS = "miss"

#: Nagłówki, których nigdy nie zapamiętujemy ani nie odtwarzamy.
_NAGLOWKI_POMIJANE = frozenset({"set-cookie", "vary", "cache-control", "expires"})

#: Obecność tego ciągu (bez rozróżniania wielkości liter) oznacza token
#: CSRF związany z sekretem JEDNEGO odwiedzającego — takiej odpowiedzi nie
#: wolno współdzielić. Celowo szukamy samego „csrf", a nie
#: ``csrfmiddlewaretoken``: gołe ``{{ csrf_token }}`` (``<meta
#: name="csrf-token">``, globalna zmienna JS, atrybut ``data-``) nie
#: zawiera nazwy pola formularza, a jest równie wrażliwe. Wolimy fałszywie
#: odmówić zapisu stronie, która tylko wspomina o CSRF, niż współdzielić
#: cudzy token — bezpiecznik ma zawodzić w stronę bezpieczną.
_ZAWIERA_CSRF = b"csrf"


def _generacja():
    """Bieżący znacznik generacji cache'a (część klucza).

    Znacznik jest LOSOWY, nie licznikiem. Licznik dałoby się COFNĄĆ:
    seed z zegara plus ``incr`` na każdy zapis sprawia, że masowy import
    (>1 zapis/s) wyprzedza zegar, a eksmisja klucza przez ``maxmemory``
    Redisa cofnęłaby generację do ``int(time.time())`` — czyli PONIŻEJ
    ostatnio używanej wartości, wskrzeszając każdy wpis z okna TTL.
    Losowy znacznik nie ma porządku, więc nie ma czego cofać.
    """
    wartosc = cache.get(_KLUCZ_GENERACJI)
    if wartosc is None:
        wartosc = uuid4().hex
        cache.set(_KLUCZ_GENERACJI, wartosc, None)
    return wartosc


def generacja():
    """Bieżąca generacja danych publicznych — do kluczy innych cache'y.

    Zmienia się przy każdym unieważnieniu (zapis/usunięcie modelu
    redagowanego w adminie, akcje masowe), więc wpis z tą generacją
    w kluczu przestaje być czytany od razu po zmianie danych. Używają jej
    np. agregaty wyników multiseeka (``bpp.views.mymultiseek``).
    """
    return _generacja()


def klucz_statystyki(dzien, *czesci):
    """Klucz dziennego licznika, np. ``(dzien, "host", "bpp.umlub.pl", "hit")``."""
    return ":".join([PREFIKS_STATYSTYK, dzien.isoformat(), *czesci])


def zlicz(*czesci):
    """Zwiększ dzisiejszy licznik o 1. Gubi pojedyncze zliczenia przy wyścigu
    tworzenia klucza — to statystyka, nie księgowość."""
    klucz = klucz_statystyki(datetime.date.today(), *czesci)
    try:
        cache.incr(klucz)
    except ValueError:
        # Pierwsze zliczenie dzisiaj — klucza jeszcze nie ma.
        cache.add(klucz, 1, TTL_STATYSTYK)


def _wykonaj_bump(przyczyna="inne"):
    """Ustaw nową, nigdy wcześniej nieużytą generację.

    ``przyczyna`` (etykieta modelu) trafia tylko do statystyk.
    """
    cache.set(_KLUCZ_GENERACJI, uuid4().hex, None)
    zlicz("bump", przyczyna)


def _to_bump(callback):
    """Czy callback z ``run_on_commit`` to nasze unieważnienie (także w
    ``functools.partial`` z przyczyną)?"""
    return getattr(callback, "func", callback) is _wykonaj_bump


def _bump_juz_zaplanowany(polaczenie):
    """Czy w tej transakcji zaplanowano już unieważnienie?

    Skanujemy ``run_on_commit`` zamiast trzymać własną flagę, bo tę listę
    Django czyści przy rollbacku. Własna flaga przetrwałaby wycofaną
    transakcję i wyciszyła wszystkie kolejne unieważnienia.
    """
    return any(_to_bump(el) for wpis in polaczenie.run_on_commit for el in wpis)


#: Stan wstrzymania unieważnień (patrz ``wstrzymaj_uniewaznianie``);
#: ``None`` = unieważniamy normalnie.
_wstrzymanie = contextvars.ContextVar("cache_publiczny_wstrzymanie", default=None)


@contextmanager
def wstrzymaj_uniewaznianie():
    """Wstrzymaj unieważnienia cache'a na czas masowej operacji.

    Dla przebiegów, które zapisują rekordy POJEDYNCZO, każdy we własnej
    transakcji (np. nocne ``rebuild_autor_jednostka``): każda transakcja
    to osobne unieważnienie całego cache'a. Na produkcji było to prawie
    89 tys. unieważnień w jednym przebiegu.

    Sygnały w tym bloku są tylko ZLICZANE (``stan["pominiete"]``).
    Wywołujący odpowiada za to, żeby po zakończeniu unieważnić cache sam,
    jeśli dane widoczne publicznie faktycznie się zmieniły — menedżer tego
    NIE robi, bo nie wie, czy pusty zapis cokolwiek zmienił.
    """
    stan = {"pominiete": 0}
    token = _wstrzymanie.set(stan)
    try:
        yield stan
    finally:
        _wstrzymanie.reset(token)


def uniewaznij_cache_publiczny(sender=None, **kwargs):
    """Unieważnij CAŁY publiczny cache HTTP (nowa generacja).

    Receiver ``post_save``/``post_delete``. Stare wpisy zostają w
    backendzie, ale ich klucz zawiera poprzednią generację, więc nikt ich
    już nie trafi; wygasną same po TTL.

    Unieważniamy dopiero PO zatwierdzeniu transakcji i tylko raz na
    transakcję. Dwa powody:

    * poprawność — ``post_save`` leci przed ``COMMIT``, więc równoległe
      żądanie mogłoby jeszcze nie widzieć nowych danych, zapamiętać stan
      sprzed zapisu już pod NOWĄ generacją i utrwalić go na cały TTL;
    * koszt — importer zapisujący 100 tys. wierszy w jednym bloku
      ``atomic`` robi jedno unieważnienie, a nie 100 tys. round-tripów.
    """
    wstrzymanie = _wstrzymanie.get()
    if wstrzymanie is not None:
        wstrzymanie["pominiete"] += 1
        return

    polaczenie = transaction.get_connection()
    if _bump_juz_zaplanowany(polaczenie):
        return
    # Poza blokiem ``atomic`` ``on_commit`` wykonuje się natychmiast.
    # Przyczyna do statystyk: przy kilku modelach w jednej transakcji liczy
    # się pierwszy — bump i tak jest jeden.
    przyczyna = sender._meta.label if hasattr(sender, "_meta") else "inne"
    transaction.on_commit(partial(_wykonaj_bump, przyczyna))


#: Nazwa ciasteczka zgody na ciasteczka (pakiet ``cookielaw``).
_CIASTECZKO_ZGODY = "cookielaw_accepted"


def _stan_zgody(request):
    """Stan zgody na ciasteczka, sprowadzony do TRZECH wartości.

    ``base.html`` renderuje baner cookielaw i snippet Google Analytics
    warunkowo, na podstawie ``request.COOKIES['cookielaw_accepted']``
    (patrz ``cookielaw.context_processors``). Treść strony ZALEŻY więc od
    tego ciasteczka, mimo że wszystkie trzy warianty są anonimowe —
    bramkowanie na ``is_anonymous`` nic tu nie daje. Bez tego składnika
    klucza strona rozgrzana przez osobę, która wyraziła zgodę, niosłaby
    znacznik Google Analytics do WSZYSTKICH, także do tych, którzy zgody
    odmówili (i odwrotnie: analityka znikałaby akceptującym na czas TTL).

    NORMALIZACJA JEST OBOWIĄZKOWA. Wartość ciasteczka pochodzi od
    klienta, więc wpuszczenie jej surowej do klucza pozwoliłoby zalać
    cache nieograniczoną liczbą wariantów tej samej strony — trywialny
    DoS na pamięć Redisa. Mapujemy na trzy kubełki i nic poza nimi.

    Koszt dla ruchu, który ten cache ma odciążyć, jest bliski zeru:
    roboty indeksujące nie wykonują JavaScriptu i nigdy nie ustawiają
    tego ciasteczka, więc wszystkie lądują w kubełku „brak".

    KUBEŁKI ODWZOROWUJĄ RENDEROWANIE, NIE SUROWE WARTOŚCI. Context
    processor rozróżnia cztery stany surowe (``None`` / ``"1"`` / ``"0"``
    / wartość nieznana), ale ``base.html`` czyta wyłącznie
    ``cookielaw.notset`` (baner) i ``cookielaw.accepted`` (snippet GA) —
    ``cookielaw.rejected`` nie jest używane nigdzie w szablonach. Wartość
    NIEZNANA renderuje się więc identycznie jak ``"0"``: bez banera i bez
    GA. Musi trafiać do kubełka „odmowa", nie „brak". Wrzucenie jej do
    „brak" pozwalało spreparowanym ciasteczkiem rozgrzać cache stroną BEZ
    banera zgody i podawać ją świeżym odwiedzającym, tłumiąc im komunikat
    prawny na czas TTL.
    """
    wartosc = request.COOKIES.get(_CIASTECZKO_ZGODY)
    if wartosc is None:
        return "brak"
    if wartosc == "1":
        return "zgoda"
    # Każda inna wartość, także śmieciowa, renderuje się jak ``"0"``.
    return "odmowa"


def _klucz(request):
    """Klucz cache'a: generacja + HOST + zgoda + język + nakładka + metoda
    + ścieżka.

    ``request.get_host()`` jest tu składnikiem KRYTYCZNYM — to on
    izoluje uczelnie od siebie (patrz docstring modułu). Nie usuwaj go
    bez przeczytania ``test_izolacja_multi_host_*``.

    ``_stan_zgody`` jest krytyczny z innego powodu — patrz
    ``test_cache_nie_przenosi_zgody_miedzy_odwiedzajacymi``.
    """
    surowy = "|".join(
        [
            str(_generacja()),
            # Nazwy hostów są case-insensitive — bez ``lower()``
            # ``Uczelnia1.localhost`` i ``uczelnia1.localhost`` robiłyby
            # dwa wpisy na tę samą stronę (marnotrawstwo, nie wyciek).
            request.get_host().lower(),
            _stan_zgody(request),
            # Język; dla „en” z wersją tłumaczeń z panelu (FD 669).
            jezyk_do_klucza_cache(),
            # Nakładka okolicznościowa pojawia się i znika o północy, bez
            # zapisu w bazie — więc bez zmiany generacji.
            okolicznosc_do_klucza_cache(request),
            request.method,
            request.get_full_path(),
        ]
    )
    return f"{PREFIKS}:{hashlib.sha256(surowy.encode('utf-8')).hexdigest()}"


def _mozna_cachowac_zadanie(request):
    uzytkownik = getattr(request, "user", None)
    if uzytkownik is None:
        # Brak ``AuthenticationMiddleware`` (np. surowy RequestFactory) —
        # nie wiemy, kto pyta, więc nie ryzykujemy.
        return False
    if not uzytkownik.is_anonymous:
        return False
    return request.method in ("GET", "HEAD")


def _czekaja_komunikaty(request):
    """Czy ten odwiedzający ma do zobaczenia komunikat (``messages``)?

    Np. „Prawidłowo wylogowano” po przekierowaniu na stronę główną. Strona
    z cache'a by go nie pokazała, a zapisana do cache'a pokazałaby go obcym.
    Sprawdzamy na WEJŚCIU: ciasteczko komunikatów kasuje ``MessageMiddleware``
    już po tym dekoratorze, więc ``odpowiedz.cookies`` tego nie wykryje.
    """
    return len(get_messages(request)) > 0


def _mozna_cachowac_odpowiedz(odpowiedz):
    if odpowiedz.status_code != 200:
        return False
    if getattr(odpowiedz, "streaming", False):
        return False
    if odpowiedz.cookies:
        # UWAGA przy ewentualnym usuwaniu tego warunku: chroni nie tylko
        # przed zamrożeniem cudzego ``Set-Cookie``, ale i przed innymi
        # treściami zależnymi od odwiedzającego. Komunikatów ``messages``
        # NIE wyłapuje — od tego jest ``_czekaja_komunikaty``.
        logger.debug("cache_publiczny: pomijam odpowiedź ustawiającą ciasteczka")
        return False
    # ``lower()`` bo ``window.CSRF``/``X-CSRFToken`` też są tokenami —
    # dopasowanie z rozróżnianiem wielkości liter przepuściłoby je.
    if _ZAWIERA_CSRF in odpowiedz.content.lower():
        logger.warning(
            "cache_publiczny: odpowiedź zawiera token CSRF — NIE zapamiętuję. "
            "Ten widok nie nadaje się do współdzielonego cache'a."
        )
        return False
    return True


def _zapisz(klucz, odpowiedz, ttl):
    if not _mozna_cachowac_odpowiedz(odpowiedz):
        return
    naglowki = {
        nazwa: wartosc
        for nazwa, wartosc in odpowiedz.items()
        if nazwa.lower() not in _NAGLOWKI_POMIJANE
    }
    # Czwarty element: czy treść jest już zminifikowana. Wpisy sprzed tej
    # zmiany mają trzy elementy — ``_odtworz`` traktuje je jak niezminifikowane.
    zminifikowana = getattr(odpowiedz, ZMINIFIKOWANA, False)
    cache.set(
        klucz,
        (odpowiedz.status_code, naglowki, odpowiedz.content, zminifikowana),
        ttl,
    )


def _etag(tresc):
    """Słaby ETag z treści — pozwala odpowiedzieć 304 zamiast całym ciałem."""
    return f'W/"{hashlib.sha256(tresc).hexdigest()[:32]}"'


def _odtworz(request, zapamietane):
    status, naglowki, tresc, *reszta = zapamietane
    zminifikowana = bool(reszta and reszta[0])
    etag = _etag(tresc)

    if request.headers.get("If-None-Match") == etag:
        # Przeglądarka ma już tę wersję — oszczędzamy całe ciało odpowiedzi.
        niezmieniona = HttpResponseNotModified()
        niezmieniona["ETag"] = etag
        # Przeglądarka nadpisuje zapamiętane nagłówki tymi z 304, w tym CSP.
        # Bez dodatków (np. domen Altmetric) strona z jej cache'a straciłaby
        # je przy wymuszającej polityce.
        if NAGLOWEK_DODATKOW in naglowki:
            niezmieniona[NAGLOWEK_DODATKOW] = naglowki[NAGLOWEK_DODATKOW]
        niezmieniona["X-BPP-Cache"] = "HIT"
        return niezmieniona

    odpowiedz = HttpResponse(tresc, status=status)
    for nazwa, wartosc in naglowki.items():
        odpowiedz[nazwa] = wartosc
    odpowiedz["ETag"] = etag
    odpowiedz["X-BPP-Cache"] = "HIT"
    if zminifikowana:
        setattr(odpowiedz, ZMINIFIKOWANA, True)
    return odpowiedz


def cache_publiczny(ttl=DOMYSLNY_TTL):
    """Zapamiętaj odpowiedź publicznego widoku przeglądania dla anonima.

    Używaj TYLKO na widokach, których wyrenderowana dla anonima treść
    zależy wyłącznie od (host, ścieżka, query string, język) — czyli na
    deterministycznych stronach przeglądania. Zalogowani przechodzą obok
    cache'a w obie strony.

    Na widokach klasowych::

        @method_decorator(cache_publiczny(), name="dispatch")
        class RokView(ListView):
            ...
    """

    def dekorator(view_func):
        @wraps(view_func)
        def _opakowany(request, *args, **kwargs):
            if not _mozna_cachowac_zadanie(request):
                return view_func(request, *args, **kwargs)

            if _czekaja_komunikaty(request):
                odpowiedz = view_func(request, *args, **kwargs)
                patch_cache_control(odpowiedz, private=True, no_store=True)
                return odpowiedz

            klucz = _klucz(request)
            host = request.get_host().lower()
            zapamietane = cache.get(klucz)
            if zapamietane is not None:
                zlicz("host", host, HIT)
                odpowiedz = _odtworz(request, zapamietane)
                patch_cache_control(
                    odpowiedz, private=True, max_age=0, must_revalidate=True
                )
                return odpowiedz

            zlicz("host", host, MISS)
            odpowiedz = view_func(request, *args, **kwargs)
            odpowiedz["X-BPP-Cache"] = "MISS"

            def _po_renderze(wyrenderowana):
                if getattr(settings, "BPP_MINIFIKACJA_HTML", False):
                    # Raz, przed zapisem: trafienia dostaną gotowy wynik,
                    # a middleware minifikujące je pominie.
                    minifikuj_odpowiedz(request, wyrenderowana)
                _zapisz(klucz, wyrenderowana, ttl)
                if _mozna_cachowac_odpowiedz(wyrenderowana):
                    # Ten sam ETag, który wyliczy ``_odtworz`` — dzięki temu
                    # kolejna wizyta może dostać 304 zamiast całego ciała.
                    wyrenderowana["ETag"] = _etag(wyrenderowana.content)

            if hasattr(odpowiedz, "render") and callable(odpowiedz.render):
                # ``TemplateResponse`` nie ma jeszcze ``content`` — zapis
                # musi poczekać na wyrenderowanie.
                odpowiedz.add_post_render_callback(_po_renderze)
            else:
                _po_renderze(odpowiedz)

            patch_cache_control(
                odpowiedz, private=True, max_age=0, must_revalidate=True
            )
            return odpowiedz

        return _opakowany

    return dekorator
