"""Postęp odpowiedzi na pytanie, pokazywany na żywo przez websocket.

Każde wyświetlenie formularza dostaje losowy identyfikator strony i własny
kanał gniazda powiadomień (``extraChannels`` w ``base.html``). Pytanie wysłane
z tej strony niesie ten identyfikator, a serwer w trakcie pracy wysyła na jej
kanał kolejne etapy i liczbę odebranych tokenów. Pokazuje je
``ai_search/js/postep.js``.
"""

import logging
import time
import uuid

import redis
from channels_broadcast.core import _send
from django.utils import timezone
from pydantic_core import from_json

from ai_search import fx, pricing

logger = logging.getLogger(__name__)

#: Przybliżenie do licznika na żywo: dokładną liczbę tokenów dostawca podaje
#: dopiero na końcu odpowiedzi.
ZNAKOW_NA_TOKEN = 4
#: Tokeny przychodzą po kilkadziesiąt na sekundę; tyle wiadomości nie trzeba.
ODSTEP_LICZNIKA_S = 0.2


def nazwa_kanalu(user, strona) -> str:
    """Kanał strony. Numer użytkownika w nazwie: patrz ``authorize_ai_channel``."""
    return f"ai_search.{user.pk}.{strona}"


def _koszt(usage: dict) -> dict:
    """Koszt odpowiedzi w złotych albo nic, gdy cena modelu jest nieznana."""
    try:
        if pricing.is_free():
            return {"koszt": "0"}
        usd = pricing.cost_usd_from_usage(
            usage, pricing.active_prices(), timezone.localdate()
        )
    except pricing.UnknownPriceError:
        return {}  # licznik to dodatek; brak ceny zgłasza kontrola limitów
    return {"koszt": str(usd * fx.usd_to_pln_rate())}


def authorize_ai_channel(user, channel_name) -> bool:
    """Użytkownik może słuchać tylko kanałów swoich stron."""
    return (
        user is not None
        and user.is_authenticated
        and str(channel_name).startswith(f"ai_search.{user.pk}.")
    )


def _tekst(wartosc) -> str:
    return wartosc.strip() if isinstance(wartosc, str) else ""


def kierunek(tresc: str) -> dict:
    """Do czego zmierza odpowiedź modelu, odczytane z urwanego jeszcze JSON-a.

    ``kierunek``: ``rekord`` albo ``autor`` (układa zapytanie o prace lub osoby),
    ``strona`` (otwiera ranking lub tabelę), ``pytanie`` (dopytuje) albo ``odmowa``; ``tekst``: dotychczas
    napisane zapytanie lub wyjaśnienie. Pusty słownik = jeszcze nie wiadomo."""
    try:
        dane = from_json(tresc, allow_partial="trailing-strings")
    except ValueError:
        return {}  # jeszcze nic nie ma albo to nie JSON — oceni to backend
    if not isinstance(dane, dict):
        return {}
    # Kolejność jak w ``translator``: zapytanie i strona BPP wygrywają
    # ze wskazówką i z dokumentacją.
    if zapytanie := _tekst(dane.get("query")):
        # Pominięty model danych to rekord, jak w ``translator.do_sprawdzenia``.
        model = "autor" if dane.get("model") == "autor" else "rekord"
        return {"kierunek": model, "tekst": zapytanie}
    if isinstance(funkcja := dane.get("funkcja"), dict):
        return {"kierunek": "strona", "tekst": _tekst(funkcja.get("warunek"))}
    if pytanie := _tekst(dane.get("dopytaj")):  # tylko w czacie
        return {"kierunek": "pytanie", "tekst": pytanie}
    if isinstance(prosba := dane.get("pomoc"), dict):
        return {"kierunek": "dokumentacja", "tekst": _tekst(prosba.get("hasla"))}
    wskazowka = dane.get("wskazowka")
    # Samo ``tekst``: odpowiedź ułożona z dokumentacji (``dokumentacja.Porada``).
    porada = (
        wskazowka.get("tekst") if isinstance(wskazowka, dict) else dane.get("tekst")
    )
    if porada := _tekst(porada):
        return {"kierunek": "pomoc", "tekst": porada}
    if blad := _tekst(dane.get("error")):
        return {"kierunek": "odmowa", "tekst": blad}
    return {}


class Postep:
    """Nadawca postępu; bez kanału (przeglądarka bez JavaScriptu) milczy."""

    def __init__(self, kanal=None, pytanie: str = "", pokaz_koszt=False):
        #: Numer pytania na stronie: po „Anuluj” i zadaniu następnego stare jeszcze
        #: chwilę pracuje, a jego wiadomości nie mogą się mieszać z nowymi.
        self.pytanie = pytanie
        #: Pytanie wysłał nasz skrypt (oczekuje JSON-a, nie przekierowania).
        self.ze_skryptu = kanal is not None
        self.kanal = kanal
        #: Koszt widzi tylko superużytkownik.
        self.pokaz_koszt = pokaz_koszt
        self._zeruj()

    def _zeruj(self):
        self._znaki = 0
        self._tresc = ""
        self._ostatnio = 0.0

    @classmethod
    def z_zadania(cls, request) -> "Postep":
        try:
            strona = uuid.UUID(request.headers.get("X-BPP-AI-Strona", ""))
        except ValueError:
            return cls()  # zwykłe wysłanie formularza, bez skryptu
        numer = request.headers.get("X-BPP-AI-Pytanie", "")[:10]
        return cls(
            nazwa_kanalu(request.user, strona),
            numer,
            pokaz_koszt=request.user.is_superuser,
        )

    def _wyslij(self, **dane):
        if self.kanal is None:
            return
        try:
            _send(self.kanal, {"ai_postep": {"pytanie": self.pytanie, **dane}})
        except (redis.RedisError, OSError):
            # Licznik to dodatek: jego awaria nie może przerwać płatnego pytania.
            logger.exception("Nie udało się wysłać postępu pytania do AI")
            self.kanal = None

    def etap(self, nazwa: str, tekst: str = ""):
        self._zeruj()
        self._wyslij(etap=nazwa, tekst=tekst)

    def proba(self, powod: str | None):
        """Kolejne pytanie do modelu; ``powod`` odrzucenia poprzedniej próby."""
        if powod:
            self.etap("poprawianie", tekst=powod)
        else:
            self.etap("czekanie")

    def odebrano(self, znaki: int, tresc: str = ""):
        """Kolejny kawałek odpowiedzi modelu: ile znaków (razem z rozumowaniem)
        i sama treść odpowiedzi (bez rozumowania)."""
        if not znaki:
            return
        self._znaki += znaki
        self._tresc += tresc
        teraz = time.monotonic()
        if teraz - self._ostatnio < ODSTEP_LICZNIKA_S:
            return
        self._ostatnio = teraz
        self._wyslij(
            etap="odbieranie",
            tokeny=max(1, self._znaki // ZNAKOW_NA_TOKEN),
            **kierunek(self._tresc),
        )

    def koniec_odpowiedzi(self, usage: dict, tresc: str):
        """Cała odpowiedź i dokładne liczby od dostawcy."""
        if self.kanal is None:
            return
        self._wyslij(
            etap="odbieranie",
            tokeny=usage.get("output_tokens", 0),
            wyslane=sum(
                usage.get(k, 0)
                for k in ("input_tokens", "cache_read_tokens", "cache_write_tokens")
            ),
            **(_koszt(usage) if self.pokaz_koszt else {}),
            **kierunek(tresc),
        )
