import ipaddress
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from django.conf import settings

from ai_search import backends, ustawienia

_MILLION = Decimal("1000000")


_ZERO = Decimal("0")
_FREE = {
    "input": "0",
    "output": "0",
    "cache_read_mult": "1",
    "cache_write_mult": "1",
}


class UnknownPriceError(Exception):
    """Nie wiadomo, ile kosztuje model — nie wolno uznać go za darmowy."""


def is_local_url(url: str) -> bool:
    """Czy adres wskazuje serwer własny: ``localhost``, adres prywatny albo
    nazwa bez kropki (np. kontener ``ollama`` w sieci Dockera)."""
    try:
        host = (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:  # np. niedomknięty nawias w adresie IPv6
        return False
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(
            (".localhost", ".local", ".internal", ".lan")
        )
    return ip.is_private or ip.is_loopback


def _prices_from_env() -> dict | None:
    raw = {
        "BPP_AI_PRICE_INPUT": ustawienia.biezace().price_input.strip(),
        "BPP_AI_PRICE_OUTPUT": ustawienia.biezace().price_output.strip(),
    }
    if not any(raw.values()):
        return None
    for name, value in raw.items():
        try:
            price = Decimal(value)
        except InvalidOperation:
            price = None
        if price is None or not price.is_finite() or price < 0:
            raise UnknownPriceError(
                f"{name} musi być liczbą nieujemną z kropką dziesiętną "
                "(dolary za milion tokenów); ustaw obie ceny: "
                "BPP_AI_PRICE_INPUT i BPP_AI_PRICE_OUTPUT."
            )
    # Zniżki na cache nie znamy, więc liczymy bez niej (raczej za dużo niż za
    # mało). Zapis do cache nalicza osobno tylko Anthropic: 1,25 ceny wejścia.
    return {
        "input": raw["BPP_AI_PRICE_INPUT"],
        "output": raw["BPP_AI_PRICE_OUTPUT"],
        "cache_read_mult": "1",
        "cache_write_mult": "1.25",
    }


def active_prices() -> dict:
    """Cennik aktywnego modelu: ceny podane w konfiguracji, potem serwer
    lokalny (darmowy), potem ``BPP_AI_PRICING``.

    Podnosi ``UnknownPriceError``, gdy ceny nie da się ustalić."""
    prices = _prices_from_env()
    if prices is not None:
        return prices
    if backends.active_backend_name() == "openai" and is_local_url(
        ustawienia.biezace().base_url
    ):
        return _FREE
    model = backends.active_model()
    try:
        return settings.BPP_AI_PRICING[model]
    except KeyError:
        raise UnknownPriceError(
            f"Nieznana cena modelu „{model}” — bez niej nie da się pilnować "
            "limitu kosztów. Ustaw BPP_AI_PRICE_INPUT i BPP_AI_PRICE_OUTPUT "
            "(dolary za milion tokenów; 0 i 0 = model darmowy)."
        ) from None


def is_free() -> bool:
    """Czy aktywny model jest darmowy (wtedy budżet i kurs są zbędne)."""
    prices = active_prices()
    return Decimal(prices["input"]) == _ZERO and Decimal(prices["output"]) == _ZERO


#: Typowe pytanie (zmierzone 24.12.2026 na bazie klienta, Mistral 5 Flash).
#: Opis bazy zajmuje prawie całe wejście i zwykle jest w cache dostawcy.
TYPOWE_WEJSCIE = 28_800
TYPOWE_WEJSCIE_POZA_CACHE = 200
TYPOWE_WYJSCIE = 160
#: Claude dzieli ten sam tekst na ok. 1,5 raza więcej tokenów.
MNOZNIK_TOKENOW_CLAUDE = Decimal("1.5")


def ile_pytan(model: str, limit_pln: Decimal, kurs: Decimal) -> tuple[int, int]:
    """Na ile pytań wystarczy limit: (bez cache, z cache). Szacunek."""
    ceny = settings.BPP_AI_PRICING[model]
    mnoznik = MNOZNIK_TOKENOW_CLAUDE if model.startswith("claude-") else Decimal(1)
    z_cache = TYPOWE_WEJSCIE - TYPOWE_WEJSCIE_POZA_CACHE
    bez = {"output_tokens": TYPOWE_WYJSCIE}
    # Anthropic osobno liczy zapis do cache, pozostali mają mnożnik 1.
    bez["cache_write_tokens"] = TYPOWE_WEJSCIE
    zwykle = {
        "input_tokens": TYPOWE_WEJSCIE_POZA_CACHE,
        "cache_read_tokens": z_cache,
        "output_tokens": TYPOWE_WYJSCIE,
    }
    dzis = date.today()
    return tuple(
        int(limit_pln / (cost_usd_from_usage(zuzycie, ceny, dzis) * mnoznik * kurs))
        for zuzycie in (bez, zwykle)
    )


def _price(cfg: dict, key: str, at_date: date) -> Decimal:
    """Cena input/output per 1M tokenów, z uwzględnieniem intro-pricingu."""
    intro_until = cfg.get("intro_until")
    if intro_until and at_date <= date.fromisoformat(intro_until):
        return Decimal(cfg[f"intro_{key}"])
    return Decimal(cfg[key])


def cost_usd_from_usage(usage: dict, prices: dict, at_date: date) -> Decimal:
    """Koszt (USD, Decimal) danego wywołania na podstawie usage i cennika.

    ``usage`` klucze: input_tokens, output_tokens, cache_read_tokens,
    cache_write_tokens; ``prices`` — cennik z ``active_prices()``.
    """
    in_price = _price(prices, "input", at_date)
    out_price = _price(prices, "output", at_date)
    read_mult = Decimal(prices["cache_read_mult"])
    write_mult = Decimal(prices["cache_write_mult"])

    total = (
        Decimal(usage.get("input_tokens", 0)) * in_price
        + Decimal(usage.get("output_tokens", 0)) * out_price
        + Decimal(usage.get("cache_read_tokens", 0)) * in_price * read_mult
        + Decimal(usage.get("cache_write_tokens", 0)) * in_price * write_mult
    ) / _MILLION
    return total.quantize(Decimal("0.000001"))
