"""Ustawienia wyszukiwania AI obowiązujące w bieżącym żądaniu.

Instalacja może obsługiwać wiele uczelni. Każda albo korzysta z konfiguracji
serwera (zmienne ``BPP_AI_*``), albo ma własnego dostawcę i klucz
(``ai_search.models.UstawieniaAI``), albo ma funkcję wyłączoną.

Tych dwóch źródeł nie mieszamy: uczelnia z własnym dostawcą nie dziedziczy po
serwerze ani klucza, ani adresu, ani cen. Inaczej klucz jednego dostawcy
trafiłby do drugiego.

Widok ustala uczelnię raz (``dla_uczelni``), a ``backends``, ``pricing``,
``budget`` i ``config`` czytają wynik przez ``biezace()``. Poza blokiem
``dla_uczelni`` obowiązuje konfiguracja serwera.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from decimal import Decimal

from django.conf import settings


@dataclass(frozen=True)
class Ustawienia:
    wlaczone: bool
    backend: str
    model: str
    base_url: str
    #: ``repr=False``: klucz nie może trafić do logu ani raportu błędu.
    api_key: str = ""
    price_input: str = ""
    price_output: str = ""
    uczelnia_id: int | None = None
    wlasny_klucz: bool = False
    #: Uczelnia sama wyłączyła funkcję (choć serwer może ją mieć włączoną).
    wylaczone_przez_uczelnie: bool = False
    #: Które funkcje uczelnia udostępnia; wyłączonej nie ma w menu ani pod adresem.
    wyszukiwanie: bool = True
    czat: bool = True
    #: Limity uczelni w PLN; ``None`` = nie ustawiła.
    limit_dzienny: Decimal | None = None
    limit_miesieczny: Decimal | None = None
    #: Dzienny limit jednej osoby.
    limit_osoby: Decimal | None = None

    def __repr__(self):
        return (
            f"<Ustawienia backend={self.backend!r} model={self.model!r} "
            f"uczelnia_id={self.uczelnia_id} wlasny_klucz={self.wlasny_klucz}>"
        )


_biezace: ContextVar[Ustawienia | None] = ContextVar(
    "ai_search_ustawienia", default=None
)


def z_serwera() -> Ustawienia:
    return Ustawienia(
        wlaczone=bool(settings.BPP_AI_SEARCH_ENABLED),
        backend=settings.BPP_AI_BACKEND,
        model=settings.BPP_AI_MODEL,
        base_url=settings.BPP_AI_BASE_URL,
        api_key=settings.BPP_AI_API_KEY,
        price_input=settings.BPP_AI_PRICE_INPUT,
        price_output=settings.BPP_AI_PRICE_OUTPUT,
    )


def oblicz(uczelnia) -> Ustawienia:
    """Ustawienia obowiązujące w danej uczelni (``None`` = tylko serwer)."""
    from ai_search.models import UstawieniaAI

    if uczelnia is None:
        return z_serwera()
    wlasne = UstawieniaAI.objects.filter(uczelnia=uczelnia).first()
    if wlasne is None:
        return replace(z_serwera(), uczelnia_id=uczelnia.pk)
    wspolne = {
        "uczelnia_id": uczelnia.pk,
        "wyszukiwanie": wlasne.wyszukiwanie,
        "czat": wlasne.czat,
        "limit_dzienny": wlasne.limit_dzienny_pln,
        "limit_miesieczny": wlasne.limit_miesieczny_pln,
        "limit_osoby": wlasne.limit_osoby_pln,
    }
    if wlasne.tryb == UstawieniaAI.Tryb.WLASNY:
        return Ustawienia(
            wlaczone=True,
            api_key=wlasne.klucz_api,
            **wlasne.polaczenie(),
            wlasny_klucz=True,
            **wspolne,
        )
    ustawienia = replace(z_serwera(), **wspolne)
    if wlasne.tryb == UstawieniaAI.Tryb.WYLACZONE:
        return replace(ustawienia, wlaczone=False, wylaczone_przez_uczelnie=True)
    return ustawienia


def biezace() -> Ustawienia:
    return _biezace.get() or z_serwera()


@contextmanager
def dla_uczelni(uczelnia):
    znacznik = _biezace.set(oblicz(uczelnia))
    try:
        yield
    finally:
        _biezace.reset(znacznik)
