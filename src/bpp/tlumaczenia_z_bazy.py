"""Tłumaczenia z panelu (``bpp.Tlumaczenie``) przed katalogiem ``.po`` (FD 669).

Jak to działa:

- Do katalogu tłumaczeń Django dla ``en`` (obiekt ``DjangoTranslation``,
  domeny ``django`` i ``djangojs``) wstawiamy NA POCZĄTEK listy katalogów
  nakładkę (``NakladkaKatalogu``). ``TranslationCatalog`` szuka po kolei,
  więc wpis z bazy wygrywa z ``.po``, a brak wpisu przechodzi do ``.po``.
  Dzięki temu działa wszystko, co idzie przez gettext: ``{% translate %}``,
  ``{% blocktranslate %}`` (ze zmiennymi i liczbą), ``gettext``/``ngettext``
  /``pgettext`` w Pythonie i widok katalogu JS.
- Nakładka sama NIE czyta bazy — czyta słownik trzymany w procesie
  (``_stan.slownik``). Odświeża go ``odswiez()``, wołane przez middleware
  języka na początku żądania w wersji angielskiej, co najwyżej raz na
  ``INTERWAL_SPRAWDZANIA`` sekund. Sprawdzenie to odczyt numeru wersji
  z cache (Redis), nie zapytanie SQL; słownik ładuje się z cache, a z bazy
  tylko wtedy, gdy w cache go nie ma.
- Zapis lub usunięcie wpisu (sygnały) zmienia numer wersji w cache — inne
  procesy i serwery wczytają nowy słownik przy najbliższym sprawdzeniu,
  bieżący proces od razu.

Poza żądaniem (Celery, polecenia) słownik jest taki, jaki był ostatnio
wczytany w danym procesie (zwykle pusty) — tłumaczenia z panelu dotyczą
strony WWW.
"""

import logging
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError, transaction
from django.utils.html import escape
from django.utils.translation import trans_real

logger = logging.getLogger(__name__)

JEZYK = "en"
KLUCZ_WERSJI = "bpp:tlumaczenia-z-panelu:wersja"
KLUCZ_DANYCH = "bpp:tlumaczenia-z-panelu:dane:{}"
CZAS_DANYCH = 24 * 60 * 60
#: Co ile sekund proces sprawdza w cache, czy tłumaczenia się zmieniły.
INTERWAL_SPRAWDZANIA = 2.0


class _Stan:
    def __init__(self):
        self.slownik = None  # None = do wczytania
        self.wersja = None
        self.sprawdzono = 0.0


_stan = _Stan()
_blokada = threading.Lock()


def _liczba_mnoga_en(n):
    return int(n != 1)


class NakladkaKatalogu:
    """Słownik-nakładka na katalog ``TranslationCatalog`` (tylko odczyt).

    Klucze jak w katalogu gettext: ``msgid``, ``"kontekst\\x04msgid"``
    i ``(msgid, indeks_formy)`` dla liczby mnogiej."""

    @staticmethod
    def _dane():
        return _stan.slownik or {}

    def __getitem__(self, klucz):
        return self._dane()[klucz]

    def __contains__(self, klucz):
        return klucz in self._dane()

    def __setitem__(self, klucz, wartosc):
        raise TypeError("Nakładka tłumaczeń z panelu jest tylko do odczytu.")

    def get(self, klucz, domyslna=None):
        return self._dane().get(klucz, domyslna)

    def items(self):
        return self._dane().items()

    def keys(self):
        return self._dane().keys()

    def copy(self):
        return dict(self._dane())


def _wstaw_nakladke(tlumaczenie):
    if getattr(tlumaczenie, "_bpp_nakladka", False):
        return
    if tlumaczenie._catalog is None:
        tlumaczenie._catalog = trans_real.TranslationCatalog()
    katalog = tlumaczenie._catalog
    katalog._catalogs.insert(0, NakladkaKatalogu())
    katalog._plurals.insert(0, _liczba_mnoga_en)
    tlumaczenie._bpp_nakladka = True


_oryginalny_init = trans_real.DjangoTranslation.__init__


def _init_z_nakladka(self, language, domain=None, localedirs=None):
    _oryginalny_init(self, language, domain=domain, localedirs=localedirs)
    if trans_real.to_language(language) == JEZYK:
        _wstaw_nakladke(self)


def zainstaluj():
    """Podpina nakładkę (``BppConfig.ready``). Idempotentne."""
    if trans_real.DjangoTranslation.__init__ is not _init_z_nakladka:
        # Łatka na klasę Django: jedyny punkt, w którym powstaje katalog
        # języka — także dla katalogu JS (``JavaScriptCatalog``), który
        # tworzy własny obiekt dla domeny ``djangojs``.
        trans_real.DjangoTranslation.__init__ = _init_z_nakladka
    for jezyk, tlumaczenie in list(trans_real._translations.items()):
        if trans_real.to_language(jezyk) == JEZYK:
            _wstaw_nakladke(tlumaczenie)


def _klucz_katalogu(tekst, kontekst):
    if kontekst:
        return f"{kontekst}{trans_real.CONTEXT_SEPARATOR}{tekst}"
    return tekst


def _bezpieczne(tekst, zrodlo):
    """Tłumaczenie do katalogu. Katalog gettext jest zaufany (Django nie
    escapuje ``{% translate %}`` z napisem w szablonie), więc znacznik HTML,
    którego nie ma w tekście źródłowym (wpis z pominięciem walidacji
    formularza), zamienia całe tłumaczenie na zwykły tekst (escape)."""
    from bpp.models.tlumaczenie import _znaczniki

    if _znaczniki(tekst) - _znaczniki(zrodlo):
        return escape(tekst)
    return tekst


def _z_bazy():
    from bpp.models import Tlumaczenie

    slownik = {}
    wiersze = Tlumaczenie.objects.filter(aktywne=True).values_list(
        "tekst_zrodlowy", "kontekst", "tlumaczenie_en", "tlumaczenie_en_mnoga"
    )
    for tekst, kontekst, jedna, mnoga in wiersze:
        klucz = _klucz_katalogu(tekst, kontekst)
        jedna = _bezpieczne(jedna, tekst)
        slownik[klucz] = jedna
        slownik[(klucz, 0)] = jedna
        if mnoga:
            slownik[(klucz, 1)] = _bezpieczne(mnoga, tekst)
    return slownik


def odswiez(wymus=False):
    """Wczytaj słownik, jeśli zmienił się w cache albo jeszcze go nie ma.

    Co najwyżej raz na ``INTERWAL_SPRAWDZANIA`` sekund (chyba że
    ``wymus``). Zwraca aktualny słownik."""
    teraz = time.monotonic()
    if (
        not wymus
        and _stan.slownik is not None
        and teraz - _stan.sprawdzono < INTERWAL_SPRAWDZANIA
    ):
        return _stan.slownik
    with _blokada:
        wersja = cache.get(KLUCZ_WERSJI)
        _stan.sprawdzono = teraz
        if _stan.slownik is not None and (wersja is None or wersja == _stan.wersja):
            # Bez wersji w cache (wygasła albo cache dummy) zostaje słownik
            # procesu; bieżący proces po zmianie i tak czyści go sygnałem.
            return _stan.slownik
        dane = cache.get(KLUCZ_DANYCH.format(wersja)) if wersja else None
        if dane is None:
            try:
                dane = _z_bazy()
            except DatabaseError:
                # Np. przed migracją tworzącą tabelę: bez tłumaczeń z panelu.
                logger.warning("Tłumaczenia z panelu niedostępne (baza)", exc_info=True)
                _stan.slownik, _stan.wersja = {}, None
                return _stan.slownik
            if wersja is None:
                wersja = uuid.uuid4().hex
                if not cache.add(KLUCZ_WERSJI, wersja, None):
                    wersja = cache.get(KLUCZ_WERSJI) or wersja
            cache.set(KLUCZ_DANYCH.format(wersja), dane, CZAS_DANYCH)
        _stan.slownik, _stan.wersja = dane, wersja
        return dane


def wersja():
    """Wersja tłumaczeń widziana przez ten proces (do kluczy cache stron)."""
    return _stan.wersja or "0"


def _nowa_wersja():
    cache.set(KLUCZ_WERSJI, uuid.uuid4().hex, None)
    wyczysc_stan_procesu()


def uniewaznij(**kwargs):
    """Receiver ``post_save``/``post_delete`` ``Tlumaczenie``: nowa wersja
    w cache i wyczyszczenie słownika tego procesu.

    Od razu (bieżący proces widzi zmianę natychmiast) i jeszcze raz po
    zatwierdzeniu transakcji — inny proces mógł w międzyczasie wczytać
    z bazy stan sprzed zapisu i odłożyć go pod nową wersją."""
    _nowa_wersja()
    transaction.on_commit(_nowa_wersja)


def wyczysc_stan_procesu():
    """Dla testów: zapomnij słownik procesu (cache zostaje)."""
    with _blokada:
        _stan.slownik = None
        _stan.wersja = None
        _stan.sprawdzono = 0.0


# --- Katalog .po (podpowiedzi w panelu) -----------------------------------


@dataclass(frozen=True)
class WpisKatalogu:
    tekst: str
    kontekst: str
    tlumaczenie: str
    mnoga: str
    domena: str

    @property
    def przetlumaczony(self):
        return bool(self.tlumaczenie)


_wpisy_cache = {}


def _pliki_po():
    for katalog in settings.LOCALE_PATHS:
        for domena in ("django", "djangojs"):
            plik = Path(katalog) / JEZYK / "LC_MESSAGES" / f"{domena}.po"
            if plik.exists():
                yield domena, plik


def wpisy_katalogu():
    """Wpisy angielskich plików ``.po`` projektu (także bez tłumaczenia).

    Tylko dla panelu: czytane z dysku, zapamiętane do zmiany plików."""
    from babel.messages.pofile import read_po

    pliki = list(_pliki_po())
    klucz = tuple((str(p), p.stat().st_mtime) for _d, p in pliki)
    if klucz in _wpisy_cache:
        return _wpisy_cache[klucz]
    wpisy = []
    for domena, plik in pliki:
        with plik.open("rb") as f:
            katalog = read_po(f)
        for wiadomosc in katalog:
            if not wiadomosc.id:
                continue
            if isinstance(wiadomosc.id, (tuple, list)):
                tekst = wiadomosc.id[0]
                formy = list(wiadomosc.string or ())
                jedna = formy[0] if formy else ""
                mnoga = formy[1] if len(formy) > 1 else ""
            else:
                tekst, jedna, mnoga = wiadomosc.id, wiadomosc.string or "", ""
            if wiadomosc.fuzzy:
                # Tłumaczenie „fuzzy” nie trafia do skompilowanego katalogu.
                jedna = mnoga = ""
            wpisy.append(
                WpisKatalogu(tekst, wiadomosc.context or "", jedna, mnoga, domena)
            )
    _wpisy_cache.clear()
    _wpisy_cache[klucz] = wpisy
    return wpisy


def tlumaczenie_z_katalogu(tekst, kontekst=""):
    """Obecne tłumaczenie z ``.po`` (bez tłumaczeń z panelu) albo ``None``."""
    for wpis in wpisy_katalogu():
        if wpis.tekst == tekst and wpis.kontekst == (kontekst or ""):
            return wpis.tlumaczenie or None
    return None


def tekst_mnogi_z_katalogu(tekst, kontekst=""):
    """Forma mnoga z ``.po`` — źródło dozwolonych zmiennych formy mnogiej."""
    for wpis in wpisy_katalogu():
        if wpis.tekst == tekst and wpis.kontekst == (kontekst or ""):
            return wpis.mnoga
    return ""
